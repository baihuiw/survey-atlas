"""
new_room_session.py — Give the participant link a fresh batch of slots.

Background
----------
Every oTree session is created with a fixed number of participant slots.
Each click on the room link's Start button claims one slot (even if the
person never consents). When the last slot is gone, oTree answers every
further click with the bare text "Session is full." and nobody can enter.
This happened on 2026-08-22 at 18:40 UTC when session 7dtuqdet used its
500th slot.

Because a session's slot count cannot be raised after creation, the fix is
to create a NEW session in the same room. The participant link
(/room/survey_main) does not change, participants already mid-survey are
not affected, and every session's data is included in the exports.

Usage
-----
    python scripts/new_room_session.py            # shows the current state, asks, creates 2000 slots
    python scripts/new_room_session.py --yes      # no confirmation prompt
    python scripts/new_room_session.py --participants 500

Needs a working `heroku login` (used to read the REST key and the slot
count). No other dependencies.
"""

import argparse
import base64
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request

DEFAULT_APP = "moral-survey-pilot"
DEFAULT_ROOM = "survey_main"
DEFAULT_CONFIG = "moral_survey"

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


def heroku(args, timeout=120):
    # stdin must be closed: when it is a pipe (echo y | python …), the Heroku
    # CLI reads it and fails with "Couldn't find that app".
    out = subprocess.run(["heroku"] + args, capture_output=True, text=True,
                         timeout=timeout, stdin=subprocess.DEVNULL)
    if out.returncode != 0:
        sys.exit("heroku {} failed:\n{}".format(" ".join(args[:2]), out.stderr.strip()))
    return out.stdout


def rest_key(app):
    return os.environ.get("OTREE_REST_KEY") or heroku(["config:get", "OTREE_REST_KEY", "-a", app]).strip()


def base_url(app):
    m = re.search(r"web_url=(\S+)", heroku(["info", "-s", "-a", app]))
    if not m:
        sys.exit("Could not find the app's web URL from `heroku info`.")
    return m.group(1).rstrip("/")


def api(base, key, path, body=None):
    req = urllib.request.Request(
        base + path,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"otree-rest-key": key, "Content-Type": "application/json"},
        method="POST" if body is not None else "GET",
    )
    try:
        return json.load(urllib.request.urlopen(req, timeout=120))
    except urllib.error.HTTPError as e:
        sys.exit("{} {} -> HTTP {}: {}".format(req.method, path, e.code, e.read().decode(errors="ignore")[:300]))


def slot_counts(app, room):
    """{session_code: (used, total)} for the session currently in the room."""
    b64 = base64.b64encode(SLOT_SQL.encode()).decode()
    out = heroku(["run", "--no-tty", "-a", app, "-e", "ROOM=" + room, "--",
                  "bash", "-c", "echo {} | base64 -d | python".format(b64)], timeout=240)
    found = {}
    for line in out.splitlines():
        m = re.search(r"SLOTS (\w+) (\d+) (\d+)", line)
        if m:
            found[m.group(1)] = (int(m.group(2)), int(m.group(3)))
    return found


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--app", default=DEFAULT_APP)
    ap.add_argument("--room", default=DEFAULT_ROOM)
    ap.add_argument("--config", default=DEFAULT_CONFIG, help="session config name")
    ap.add_argument("--participants", type=int, default=2000, help="slots in the new session (default 2000)")
    ap.add_argument("--yes", action="store_true", help="create without asking")
    args = ap.parse_args()

    base = base_url(args.app)
    key = rest_key(args.app)

    rooms = {r["name"]: r for r in api(base, key, "/api/rooms")}
    if args.room not in rooms:
        sys.exit("Room {!r} not found. Rooms: {}".format(args.room, ", ".join(rooms) or "none"))
    current = rooms[args.room].get("session_code")
    link = rooms[args.room]["url"]

    print("Room          : {}".format(args.room))
    print("Participant link (unchanged by this script): {}".format(link))
    if current:
        counts = slot_counts(args.app, args.room)
        used, total = counts.get(current, (None, None))
        if used is None:
            print("Current session: {}  (slot count unavailable)".format(current))
        else:
            print("Current session: {}  {}/{} slots used, {} free".format(current, used, total, total - used))
    else:
        print("Current session: none — participants currently see a waiting page")

    print("About to create a new session: config={!r}, {} slots, attached to room {!r}."
          .format(args.config, args.participants, args.room))
    if not args.yes:
        if input("Proceed? [y/N] ").strip().lower() not in ("y", "yes"):
            print("Nothing changed.")
            return 1

    new = api(base, key, "/api/sessions",
              {"session_config_name": args.config, "num_participants": args.participants,
               "room_name": args.room})
    serving = {r["name"]: r for r in api(base, key, "/api/rooms")}[args.room].get("session_code")
    if serving != new["code"]:
        sys.exit("Created {} but the room still serves {}. Check the admin page: {}/rooms"
                 .format(new["code"], serving, base))

    print()
    print("Done. New session {} is live on the same link with {} slots."
          .format(new["code"], args.participants))
    print("  Old session {} keeps its data; anyone mid-survey in it is unaffected.".format(current))
    print("  Tell Danica the new session code so it is NOT added to the exclude list.")
    print("  Admin view: {}/SessionMonitor/{}".format(base, new["code"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
