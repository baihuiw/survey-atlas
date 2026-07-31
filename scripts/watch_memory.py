"""
watch_memory.py — Watch the Heroku dyno for memory pressure and restart it
only when doing so will not interrupt a participant.
"""

from __future__ import annotations

import argparse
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


def heroku(args: list, timeout: int = 60):
    """Run a heroku command. Returns (stdout, ok).

    ok is False when the command could not produce usable output — expired
    login, network trouble, timeout. Callers must not read silence as good
    news: a monitor that reports "healthy" because it failed to look is
    worse than no monitor at all.
    """
    try:
        out = subprocess.run(
            ["heroku"] + args, capture_output=True, text=True, timeout=timeout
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
    }


BELL = "\a"  # audible terminal bell, so an unattended run still gets noticed


# A single 5xx over a 5-minute window is normal internet noise (a dropped
# mobile connection, a closed tab mid-request). Alarming on one of those
# trains the operator to ignore the alert. Require a cluster.
CRITICAL_ERROR_COUNT = 4


def severity(s: dict) -> str:
    """blind | critical | pressure | ok"""
    if not s.get("ok"):
        return "blind"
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
    counts = f"{mem}  R14={s['r14']} R15={s['r15']} 5xx/timeouts={s['errors']}"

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

    while True:
        s = snapshot(args.app)
        print(describe(s, args.app))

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
