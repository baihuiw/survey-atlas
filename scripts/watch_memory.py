"""
watch_memory.py — Watch the Heroku dyno for memory pressure and restart it
only when doing so will not interrupt a participant.
"""

from __future__ import annotations

import argparse
import base64
import re
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone

DEFAULT_APP = "moral-survey-pilot"

# Router lines for the voice page tell us an upload is in flight or just
# finished. These are the requests we must not interrupt.
VOICE_PATH_RE = re.compile(r'path="[^"]*DilemmaVocal[^"]*"')
TS_RE = re.compile(r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})")

# Actual memory use. Heroku reports it two ways depending on whether
# log-runtime-metrics is active:
#   Process running mem=600M(117.2%)              <- companion to R14
#   sample#memory_total=600.00MB ...              <- periodic, needs the
#                                                    labs feature + a restart
MEM_PCT_RE = re.compile(r"mem=(\d+)M\(([\d.]+)%\)")
MEM_SAMPLE_RE = re.compile(r"sample#memory_total=([\d.]+)MB")
MEM_QUOTA_RE = re.compile(r"sample#memory_quota=([\d.]+)MB")

# The participant link. Pressing Start on the welcome page requests
# /room/<name>?welcome_page_ok=1… and oTree answers 302 (a slot was issued)
# or 404 with the bare text "Session is full." (no slots left). The 404 is
# the exact thing a turned-away participant sees, so it is the one signal
# that cannot be explained away as network noise.
ROOM_START_RE = re.compile(r'path="/room/[^"]*welcome_page_ok')
ROOM_NAME = "survey_main"

# Slot count, read straight from the database on a one-off dyno (the REST
# API does not expose which slots are used). Slow (~15s) but only runs
# every --slots-every seconds.
SLOT_SQL = r"""
import os, psycopg2
c = psycopg2.connect(os.environ['DATABASE_URL']); cur = c.cursor()
cur.execute('''SELECT s.code, count(*) FILTER (WHERE p.visited), count(*)
               FROM otree_participant p
               JOIN otree_session s ON s.id = p.session_id
               JOIN otree_roomtosession r ON r.session_id = s.id
               WHERE r.room_name = %s GROUP BY s.code''', (os.environ['ROOM'],))
for code, used, total in cur.fetchall():
    print('SLOTS', code, used, total)
"""


def heroku(args: list, timeout: int = 60):
    """Run a heroku command. Returns (stdout, ok).

    ok is False when the command could not produce usable output — expired
    login, network trouble, timeout. Callers must not read silence as good
    news: a monitor that reports "healthy" because it failed to look is
    worse than no monitor at all.
    """
    try:
        # stdin closed on purpose: with a piped stdin the Heroku CLI reads it
        # and fails with "Couldn't find that app".
        out = subprocess.run(
            ["heroku"] + args, capture_output=True, text=True, timeout=timeout,
            stdin=subprocess.DEVNULL,
        )
    except FileNotFoundError:
        print("Heroku CLI not found. Install it or run this where `heroku` works.",
              file=sys.stderr)
        sys.exit(2)
    except subprocess.TimeoutExpired:
        return "", False

    combined = (out.stdout or "") + (out.stderr or "")
    if out.returncode != 0 or re.search(r"unauthorized|not logged in|Invalid credentials",
                                        combined, re.I):
        return out.stdout or "", False
    return out.stdout or "", True


def parse_ts(line: str):
    m = TS_RE.match(line)
    if not m:
        return None
    try:
        return datetime.strptime(m.group(1), "%Y-%m-%dT%H:%M:%S").replace(
            tzinfo=timezone.utc
        )
    except ValueError:
        return None


def snapshot(app: str, lookback_lines: int = 400) -> dict:
    """Read recent logs and summarise pressure + activity. Read-only."""
    raw, ok = heroku(["logs", "-a", app, "-n", str(lookback_lines)])
    lines = [l for l in raw.splitlines() if not l.lstrip().startswith("›")]
    if not ok or not lines:
        # We could not see the app. Report that loudly rather than implying
        # everything is fine.
        return {"ok": False, "r14": 0, "r15": 0, "errors": 0,
                "quiet_for": None, "last_voice": None}
    now = datetime.now(timezone.utc)

    def within(line, seconds):
        ts = parse_ts(line)
        return ts is not None and (now - ts).total_seconds() <= seconds

    r14_recent = [l for l in lines if "R14" in l and within(l, 300)]
    r15_recent = [l for l in lines if "R15" in l and within(l, 300)]
    errors_recent = [
        l for l in lines
        if within(l, 300) and re.search(r"status=50[0-9]|code=H1[238]", l)
    ]
    # Record WHICH failure and where. "H12 on DilemmaVocal" (slow upload)
    # and "500 on Demographics" (application bug) demand different responses,
    # and Heroku's log buffer is short enough that the evidence is gone
    # within the hour if it is not captured at the time.
    error_detail = []
    for l in errors_recent:
        code = re.search(r"code=(H\d+)", l)
        st = re.search(r"status=(\d+)", l)
        pth = re.search(r'path="/p/[^/]+/interview/(\w+)', l) or re.search(r'path="([^"?]*)', l)
        error_detail.append("{} {}".format(
            code.group(1) if code else (("status=" + st.group(1)) if st else "?"),
            pth.group(1) if pth else "?"))
    voice_lines = [l for l in lines if VOICE_PATH_RE.search(l)]
    last_voice = max((parse_ts(l) for l in voice_lines if parse_ts(l)), default=None)
    quiet_for = (now - last_voice).total_seconds() if last_voice else None

    # Start-button clicks on the participant link in the last 5 minutes:
    # how many got in (302) and how many were refused "Session is full" (404).
    room_lines = [l for l in lines if ROOM_START_RE.search(l) and within(l, 300)]
    starts = sum(1 for l in room_lines if "status=302" in l)
    full_refusals = sum(1 for l in room_lines if "status=404" in l)

    # Most recent memory reading, whichever format is available.
    mem_pct = mem_mb = None
    for l in reversed(lines):
        m = MEM_PCT_RE.search(l)
        if m:
            mem_mb, mem_pct = int(m.group(1)), float(m.group(2))
            break
        m = MEM_SAMPLE_RE.search(l)
        if m:
            mem_mb = float(m.group(1))
            qm = MEM_QUOTA_RE.search(l)
            quota = float(qm.group(1)) if qm else 512.0
            mem_pct = (mem_mb / quota) * 100 if quota else None
            break

    return {
        "ok": True,
        "r14": len(r14_recent),
        "r15": len(r15_recent),
        "errors": len(errors_recent),
        "quiet_for": quiet_for,
        "last_voice": last_voice,
        "error_detail": error_detail,
        "mem_pct": mem_pct,
        "mem_mb": mem_mb,
        "starts": starts,
        "full": full_refusals,
    }


def slot_counts(app: str, room: str = ROOM_NAME):
    """(session_code, used, total) for the session in the room, or None.

    None means "could not read it" (expired login, no session in the room,
    one-off dyno failed) — never "zero slots".
    """
    b64 = base64.b64encode(SLOT_SQL.encode()).decode()
    out, ok = heroku(["run", "--no-tty", "-a", app, "-e", "ROOM=" + room, "--",
                      "bash", "-c", "echo {} | base64 -d | python".format(b64)],
                     timeout=240)
    if not ok:
        return None
    for line in out.splitlines():
        m = re.search(r"SLOTS (\w+) (\d+) (\d+)", line)
        if m:
            return m.group(1), int(m.group(2)), int(m.group(3))
    return None


def describe_slots(slots, warn_free: int) -> str:
    stamp = datetime.now().strftime("%H:%M:%S")
    if slots is None:
        return (f"[{stamp}]  ~ NOTE       slot count unavailable (no session in the "
                f"room, or `heroku run` failed) — check {ROOM_NAME} in the admin Rooms page")
    code, used, total = slots
    free = total - used
    line = f"[{stamp}]    slots      {code}  {used}/{total} used, {free} free"
    if free <= 0:
        return (f"{BELL}\n{'='*64}\n"
                f"[{stamp}]  *** SESSION {code} IS FULL — every click on the link is refused ***\n"
                f"  Fix (same link, ~1 minute):\n"
                f"    python scripts/new_room_session.py --yes\n"
                f"{'='*64}")
    if free <= warn_free:
        return (f"{BELL}\n{line}\n"
                f"            !! only {free} slots left — add a new session BEFORE it fills:\n"
                f"               python scripts/new_room_session.py --yes")
    return line


BELL = "\a"  # audible terminal bell, so an unattended run still gets noticed


# A single 5xx over a 5-minute window is normal internet noise (a dropped
# mobile connection, a closed tab mid-request). Alarming on one of those
# trains the operator to ignore the alert. Require a cluster.
CRITICAL_ERROR_COUNT = 4


def severity(s: dict) -> str:
    """blind | full | critical | pressure | ok"""
    if not s.get("ok"):
        return "blind"
    # "Session is full." — no memory problem at all, the session simply has
    # no slots left. Every participant is refused until a new session is
    # created in the room.
    if s.get("full"):
        return "full"
    # Participants are actually being turned away in numbers, or the dyno
    # is being killed outright.
    if s["r15"] or s["errors"] >= CRITICAL_ERROR_COUNT:
        return "critical"
    if s["r14"] or s["errors"]:
        return "pressure"
    return "ok"


def describe(s: dict, app: str) -> str:
    stamp = datetime.now().strftime("%H:%M:%S")
    sev = severity(s)

    if sev == "blind":
        return (f"{BELL}\n{'!'*64}\n"
                f"[{stamp}]  CANNOT SEE THE APP — status UNKNOWN, not healthy.\n"
                f"  Could not read logs (expired `heroku login`? network?).\n"
                f"  Fix with:  heroku login\n"
                f"{'!'*64}")

    q = s["quiet_for"]
    quiet = ("no voice traffic visible" if q is None
             else f"{q:.0f}s since last voice request")
    mem = ("mem=?" if s.get("mem_pct") is None
           else f"mem={s['mem_pct']:.0f}%")
    counts = (f"{mem}  R14={s['r14']} R15={s['r15']} 5xx/timeouts={s['errors']}"
              f"  starts(5m)={s.get('starts', 0)}")

    if sev == "full":
        return (f"{BELL}\n{'='*64}\n"
                f"[{stamp}]  *** SESSION IS FULL — {s['full']} participant(s) refused in the last 5 min ***\n"
                f"  {counts}\n"
                f"  Not a memory problem: the session has no participant slots left,\n"
                f"  so every click on the link gets the text \"Session is full.\"\n"
                f"  Fix (keeps the same link, ~1 minute):\n"
                f"    python scripts/new_room_session.py --yes\n"
                f"{'='*64}")

    if sev == "critical":
        return (f"{BELL}\n{'='*64}\n"
                f"[{stamp}]  *** PARTICIPANTS ARE HITTING ERRORS ***\n"
                f"  {counts}   ({quiet})\n"
                f"  failures: {', '.join(s.get('error_detail') or []) or 'no detail'}\n"
                f"  This is the state that turns people away. Consider:\n"
                f"    1. pause recruitment on the recruitment platform\n"
                f"    2. wait for voice uploads to finish, then:\n"
                f"       heroku restart -a {app}\n"
                f"{'='*64}")

    if sev == "pressure":
        if s["errors"] and not s["r14"]:
            det = ", ".join(s.get("error_detail") or []) or "no detail"
            return (f"[{stamp}]  ~ NOTE       {counts}   ({quiet})\n"
                    f"            {s['errors']} isolated failure(s): {det}\n"
                    f"            (H27/H12 = participant connection; "
                    f"H13/500 = server-side, tell Claude)")
        return (f"[{stamp}]  ~ PRESSURE   {counts}   ({quiet})\n"
                f"            (over memory quota but still serving; "
                f"no participant errors yet)")

    return f"[{stamp}]    healthy    {counts}   ({quiet})"


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--app", default=DEFAULT_APP)
    ap.add_argument("--watch", action="store_true", help="Poll continuously")
    ap.add_argument("--auto-restart", action="store_true",
                    help="Restart when under pressure AND traffic is quiet")
    ap.add_argument("--interval", type=int, default=60)
    ap.add_argument("--quiet-seconds", type=int, default=90)
    ap.add_argument("--min-gap-minutes", type=int, default=30)
    ap.add_argument("--restart-at-percent", type=float, default=90.0,
                    help="Memory %% of quota that counts as pressure "
                         "(default: 90). Only meaningful once the dyno has "
                         "headroom to sit below it.")
    ap.add_argument("--min-r14", type=int, default=5,
                    help="Sustained R14 lines required before a restart is "
                         "considered (default: 5). One R14 is noise.")
    ap.add_argument("--slots-every", type=int, default=600,
                    help="Seconds between participant-slot counts (default: "
                         "600). Each count runs a one-off dyno for ~15s.")
    ap.add_argument("--slots-warn", type=int, default=100,
                    help="Ring the bell when this many slots or fewer remain "
                         "(default: 100 — about two busy hours).")
    args = ap.parse_args()

    last_restart = None
    if args.auto_restart:
        print(f"Watching {args.app}  (auto-restart ON)")
        print("  A restart drops in-flight requests. This will only fire on\n"
              f"  sustained pressure (>={args.min_r14} R14) AND a confirmed quiet\n"
              f"  window (>={args.quiet_seconds}s since an observed voice request).\n"
              "  It will NOT restart when it cannot confirm quiet.")
    else:
        print(f"Watching {args.app}  (report only)")
    print(f"  Participant slots are counted every {args.slots_every}s; "
          f"bell at <={args.slots_warn} free.")

    last_slots_check = None
    while True:
        s = snapshot(args.app)
        print(describe(s, args.app))

        # Slot count: slow (one-off dyno), so only every --slots-every seconds,
        # and always on the first pass so a one-shot run shows it too.
        now = time.monotonic()
        if last_slots_check is None or now - last_slots_check >= args.slots_every:
            print(describe_slots(slot_counts(args.app), args.slots_warn))
            last_slots_check = now

        # Never act on a reading we could not actually take.
        under_pressure = bool(s.get("ok") and (s["r14"] or s["r15"] or s["errors"]))
        if args.auto_restart and under_pressure:
            q = s["quiet_for"]
            gap_ok = (
                last_restart is None
                or datetime.now(timezone.utc) - last_restart
                > timedelta(minutes=args.min_gap_minutes)
            )
            # "No voice request seen in the log window" is NOT evidence of
            # quiet — during busy periods the window simply does not reach
            # back far enough. Treating that as safe is how this script
            # restarted the app on top of active participants. Only an
            # observed, old-enough voice request counts as quiet.
            quiet_ok = q is not None and q >= args.quiet_seconds

            # One R14 line is noise, not a crisis. Require sustained pressure.
            over_mem = (s.get("mem_pct") is not None
                        and s["mem_pct"] >= args.restart_at_percent)
            sustained = ((s["r14"] >= args.min_r14) or s["r15"]
                         or s["errors"] or over_mem)

            if not sustained:
                print(f"   pressure seen (R14={s['r14']}) but below the "
                      f"restart threshold of {args.min_r14} — watching")
            elif not gap_ok:
                print("   under pressure, but restarted recently — holding off")
            elif not quiet_ok:
                if q is None:
                    print("   under pressure, but cannot confirm traffic is "
                          "quiet (no voice request visible in the log window) "
                          "— NOT restarting")
                else:
                    print(f"   under pressure, but a voice upload was {q:.0f}s ago "
                          f"(need {args.quiet_seconds}s quiet) — waiting so nobody "
                          f"loses a recording")
            else:
                print("   under pressure and traffic is quiet -> restarting now")
                _, restarted = heroku(["restart", "-a", args.app], timeout=180)
                if restarted:
                    last_restart = datetime.now(timezone.utc)
                    print("   restart issued")
                else:
                    print("   !! RESTART FAILED (check `heroku login`) — "
                          "app still under pressure")

        if not args.watch:
            if not s.get("ok"):
                print("\nCould not read the app's logs, so its health is UNKNOWN.")
                print("Run `heroku login`, then try again.")
                return 3
            if s.get("full"):
                print("\nThe session is FULL. Participants cannot enter until you run:")
                print("  python scripts/new_room_session.py --yes")
                return 4
            if under_pressure:
                print("\nUnder memory pressure. Safe options:")
                print("  * pause recruitment, then restart")
                print("  * run with --watch --auto-restart to restart in a quiet window")
                print("  * upgrade the dyno so this stops happening")
            else:
                print("\nNo memory pressure right now. Nothing to do.")
            return 0

        time.sleep(args.interval)


if __name__ == "__main__":
    sys.exit(main())
