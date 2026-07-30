"""
watch_memory.py — Watch the Heroku dyno for memory pressure and restart it
only when doing so will not interrupt a participant.

Why not just auto-restart on R14
--------------------------------
Restarting drops every in-flight request. A voice participant is mid-request
for several seconds while a multi-megabyte recording uploads, so a blind
restart lands on exactly the people it hurts most — they are told to record
their story again. This script therefore refuses to restart while voice
traffic is in flight, and waits for a quiet moment instead.

It reads Heroku's router logs only. It never queries the survey database and
never pulls a data export, because those are themselves memory-expensive on
the dyno we are trying to protect.

Usage
-----
    # Report status once and exit (safe, does nothing else)
    python watch_memory.py

    # Watch continuously, reporting every 60s, still never restarting
    python watch_memory.py --watch

    # Watch and restart automatically, but only during a quiet window
    python watch_memory.py --watch --auto-restart

Options
-------
    --app NAME          Heroku app (default: moral-survey-pilot)
    --interval SECONDS  Poll interval when watching (default: 60)
    --quiet-seconds N   Require N seconds with no voice upload before a
                        restart is considered safe (default: 90)
    --min-gap-minutes N Never restart more often than this (default: 30)

Requires the Heroku CLI, logged in.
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
        if within(l, 300) and re.search(r"status=50[0-9]|H12|H13", l)
    ]
    voice_lines = [l for l in lines if VOICE_PATH_RE.search(l)]
    last_voice = max((parse_ts(l) for l in voice_lines if parse_ts(l)), default=None)
    quiet_for = (now - last_voice).total_seconds() if last_voice else None

    return {
        "ok": True,
        "r14": len(r14_recent),
        "r15": len(r15_recent),
        "errors": len(errors_recent),
        "quiet_for": quiet_for,
        "last_voice": last_voice,
    }


def describe(s: dict) -> str:
    stamp = datetime.now().strftime("%H:%M:%S")
    if not s.get("ok"):
        return (f"[{stamp}] !! CANNOT SEE THE APP — could not read logs "
                f"(expired `heroku login`? network?). Status unknown, NOT healthy. "
                f"Re-run `heroku login`.")
    q = s["quiet_for"]
    quiet = "no voice traffic seen in this window" if q is None else f"{q:.0f}s since last voice request"
    health = "PRESSURE" if (s["r14"] or s["r15"]) else "healthy"
    return (f"[{stamp}] {health}  "
            f"R14={s['r14']} R15={s['r15']} 5xx/timeouts={s['errors']}  ({quiet})")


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
    args = ap.parse_args()

    last_restart = None
    print(f"Watching {args.app}"
          + ("  (auto-restart ON)" if args.auto_restart else "  (report only)"))

    while True:
        s = snapshot(args.app)
        print(describe(s))

        # Never act on a reading we could not actually take.
        under_pressure = bool(s.get("ok") and (s["r14"] or s["r15"] or s["errors"]))
        if args.auto_restart and under_pressure:
            q = s["quiet_for"]
            gap_ok = (
                last_restart is None
                or datetime.now(timezone.utc) - last_restart
                > timedelta(minutes=args.min_gap_minutes)
            )
            quiet_ok = q is None or q >= args.quiet_seconds

            if not gap_ok:
                print("   under pressure, but restarted recently — holding off")
            elif not quiet_ok:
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
