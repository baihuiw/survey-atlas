"""
heroku_upload_s3.py
===================
Run ON Heroku to export oTree data via its REST API and upload to S3.
No Django or oTree imports needed — uses HTTP to oTree's export endpoints.

Usage:
    heroku run python scripts/heroku_upload_s3.py --app your-app-name

Required Heroku config vars:
    AWS_ACCESS_KEY_ID
    AWS_SECRET_ACCESS_KEY
    S3_BUCKET_NAME
    OTREE_ADMIN_PASSWORD

Optional:
    S3_PREFIX             (default: "surveys")
    AWS_REGION            (default: "us-east-1")
"""

import base64
import csv
import io
import json
import os
import sys
import urllib.request
import urllib.error

import boto3


def get_otree_csv(app_name="interview"):
    """
    Fetch the wide CSV from oTree's admin export endpoint.
    On Heroku one-off dynos, the web process is at localhost:8000
    but isn't running in this dyno. So we call the public URL instead.
    """
    # Build the public Heroku URL from the HEROKU_APP_NAME or prompt
    heroku_app = os.environ.get("HEROKU_APP_NAME", "")
    base_url = os.environ.get("OTREE_BASE_URL", "")

    if not base_url:
        if heroku_app:
            base_url = f"https://{heroku_app}.herokuapp.com"
        else:
            # Try to figure it out from DATABASE_URL or ask user
            print("WARNING: Cannot determine app URL.")
            print("Set HEROKU_APP_NAME or OTREE_BASE_URL config var.")
            print("Trying common Heroku URL patterns...")
            sys.exit(1)

    admin_user = os.environ.get("OTREE_ADMIN_USERNAME", "admin")
    admin_pass = os.environ.get("OTREE_ADMIN_PASSWORD", "")

    if not admin_pass:
        print("ERROR: OTREE_ADMIN_PASSWORD not set.")
        sys.exit(1)

    export_url = f"{base_url}/ExportWide/{app_name}"
    print(f"Fetching data from {export_url}...")

    # Set up basic auth
    password_mgr = urllib.request.HTTPPasswordMgrWithDefaultRealm()
    password_mgr.add_password(None, base_url, admin_user, admin_pass)
    auth_handler = urllib.request.HTTPBasicAuthHandler(password_mgr)
    opener = urllib.request.build_opener(auth_handler)

    try:
        response = opener.open(export_url, timeout=300)
        csv_text = response.read().decode("utf-8-sig")
        print(f"  Downloaded {len(csv_text):,} bytes")
        return csv_text
    except urllib.error.HTTPError as e:
        print(f"  HTTP Error {e.code}: {e.reason}")
        if e.code == 401:
            print("  Check OTREE_ADMIN_PASSWORD is correct.")
        sys.exit(1)
    except urllib.error.URLError as e:
        print(f"  Connection error: {e.reason}")
        print(f"  Is the app running at {base_url}?")
        sys.exit(1)


def parse_and_upload(csv_text, s3, bucket, prefix="surveys"):
    """Parse the CSV, extract audio, upload everything to S3."""

    reader = csv.DictReader(io.StringIO(csv_text))
    rows = list(reader)

    if not rows:
        print("No data found.")
        return

    # Group by session
    sessions = {}
    for row in rows:
        scode = row.get("session.code", "unknown")
        sessions.setdefault(scode, []).append(row)

    for session_code, session_rows in sessions.items():
        print(f"\n{'='*50}")
        print(f"Session: {session_code} ({len(session_rows)} participants)")
        print(f"{'='*50}")

        s3_prefix = f"{prefix}/{session_code}"

        # 1) Build a clean CSV (without huge base64 blobs)
        all_keys = list(session_rows[0].keys())
        clean_keys = [k for k in all_keys
                      if "voice_answer" not in k and "audio_json" not in k]

        clean_csv = io.StringIO()
        writer = csv.writer(clean_csv)
        writer.writerow(clean_keys + ["has_audio"])

        audio_count = 0

        for row in session_rows:
            condition = row.get("interview.1.player.condition", "")
            pcode = row.get("participant.code", "unknown")

            # Check for audio
            audio_json_str = row.get("interview.1.player.audio_json", "[]")
            has_audio = False
            audio_entries = []

            try:
                audio_entries = json.loads(audio_json_str)
                if isinstance(audio_entries, list) and audio_entries:
                    has_audio = any(e.get("base64_data") for e in audio_entries)
            except (json.JSONDecodeError, TypeError):
                pass

            # Write clean row (no blobs)
            clean_row = [row.get(k, "") for k in clean_keys]
            clean_row.append(has_audio)
            writer.writerow(clean_row)

            # 2) Extract and upload audio files
            if condition == "vocal" and has_audio:
                for idx, entry in enumerate(audio_entries):
                    b64_data = entry.get("base64_data", "")
                    mime_type = entry.get("mime_type", "audio/webm")

                    if not b64_data:
                        continue

                    ext = "webm"
                    if "ogg" in mime_type:
                        ext = "ogg"
                    elif "mp4" in mime_type or "m4a" in mime_type:
                        ext = "m4a"

                    fname = (f"{pcode}.{ext}" if len(audio_entries) == 1
                             else f"{pcode}_{idx}.{ext}")
                    audio_key = f"{s3_prefix}/audio/{fname}"

                    try:
                        audio_bytes = base64.b64decode(b64_data)
                    except Exception as e:
                        print(f"  [WARN] Bad base64 for {pcode}: {e}")
                        continue

                    s3.put_object(
                        Bucket=bucket,
                        Key=audio_key,
                        Body=audio_bytes,
                        ContentType=mime_type,
                    )
                    size_kb = len(audio_bytes) / 1024
                    print(f"  Audio: {pcode} → {audio_key} ({size_kb:.0f} KB)")
                    audio_count += 1

        # Upload clean CSV
        csv_key = f"{s3_prefix}/data/participants.csv"
        s3.put_object(
            Bucket=bucket,
            Key=csv_key,
            Body=clean_csv.getvalue().encode("utf-8"),
            ContentType="text/csv",
        )

        # Upload full raw CSV for archival
        raw_key = f"{s3_prefix}/raw/all_apps_wide.csv"
        raw_csv = io.StringIO()
        raw_writer = csv.DictWriter(raw_csv, fieldnames=all_keys)
        raw_writer.writeheader()
        for row in session_rows:
            raw_writer.writerow(row)

        s3.put_object(
            Bucket=bucket,
            Key=raw_key,
            Body=raw_csv.getvalue().encode("utf-8"),
            ContentType="text/csv",
        )

        completed = sum(1 for r in session_rows
                        if r.get("interview.1.player.condition"))
        print(f"  Clean CSV → {csv_key} ({completed} participants)")
        print(f"  Raw CSV → {raw_key}")
        print(f"  Audio files: {audio_count}")


def main():
    bucket = os.environ.get("S3_BUCKET_NAME")
    if not bucket:
        print("ERROR: Set S3_BUCKET_NAME config var.")
        print("  heroku config:set S3_BUCKET_NAME=your-bucket --app your-app")
        sys.exit(1)

    prefix = os.environ.get("S3_PREFIX", "surveys")

    s3 = boto3.client(
        "s3",
        aws_access_key_id=os.environ.get("AWS_ACCESS_KEY_ID"),
        aws_secret_access_key=os.environ.get("AWS_SECRET_ACCESS_KEY"),
        region_name=os.environ.get("AWS_REGION", "us-east-1"),
    )

    csv.field_size_limit(10**8)
    csv_text = get_otree_csv("interview")
    parse_and_upload(csv_text, s3, bucket, prefix)
    print(f"\nDone. Data uploaded to s3://{bucket}/{prefix}/")


if __name__ == "__main__":
    main()