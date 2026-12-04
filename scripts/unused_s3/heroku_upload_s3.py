"""
heroku_upload_s3.py
===================
Run ON Heroku to export oTree data and upload to S3.
Uses oTree's admin login + export endpoints (no Django import needed).

Usage:
    heroku run python scripts/heroku_upload_s3.py --app your-app-name

Required Heroku config vars:
    AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY, S3_BUCKET_NAME
    OTREE_ADMIN_PASSWORD
    HEROKU_APP_NAME  (or OTREE_BASE_URL)
"""

import base64
import csv
import io
import json
import os
import sys
import http.cookiejar
import urllib.request
import urllib.parse
import urllib.error

import boto3


def login_and_fetch_csv(base_url, admin_pass):
    """
    Login to oTree admin via cookie-based session auth,
    then download the wide CSV export.
    """
    # Set up cookie jar to persist login session
    cookie_jar = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(
        urllib.request.HTTPCookieProcessor(cookie_jar)
    )

    # Step 1: GET the login page to get the CSRF token
    login_url = f"{base_url}/accounts/login/"
    print(f"Logging in at {login_url}...")

    try:
        resp = opener.open(login_url, timeout=30)
        html = resp.read().decode("utf-8")
    except urllib.error.URLError as e:
        print(f"  Cannot reach {login_url}: {e}")
        sys.exit(1)

    # Extract CSRF token from the page
    csrf_token = ""
    for line in html.split("\n"):
        if "csrfmiddlewaretoken" in line and 'value="' in line:
            csrf_token = line.split('value="')[1].split('"')[0]
            break

    if not csrf_token:
        # Try cookie-based CSRF
        for cookie in cookie_jar:
            if cookie.name == "csrftoken":
                csrf_token = cookie.value
                break

    # Step 2: POST login credentials
    login_data = urllib.parse.urlencode({
        "username": "admin",
        "password": admin_pass,
        "csrfmiddlewaretoken": csrf_token,
    }).encode("utf-8")

    req = urllib.request.Request(
        login_url,
        data=login_data,
        headers={
            "Referer": login_url,
            "Content-Type": "application/x-www-form-urlencoded",
        },
    )

    try:
        resp = opener.open(req, timeout=30)
        print("  Login successful.")
    except urllib.error.HTTPError as e:
        if e.code in (301, 302, 303):
            # Redirect after login = success
            print("  Login successful (redirect).")
        else:
            print(f"  Login failed: HTTP {e.code}")
            sys.exit(1)

    # Step 3: Download the wide CSV
    # oTree export URLs: /ExportWide/ or /ExportApp/<app_name>/
    export_url = f"{base_url}/ExportWide/"
    print(f"Fetching CSV from {export_url}...")

    try:
        resp = opener.open(export_url, timeout=300)
        csv_bytes = resp.read()
        csv_text = csv_bytes.decode("utf-8-sig")
        print(f"  Downloaded {len(csv_text):,} bytes")
        return csv_text
    except urllib.error.HTTPError as e:
        print(f"  Export failed: HTTP {e.code} {e.reason}")
        # Try alternative path
        alt_url = f"{base_url}/export/"
        print(f"  Trying {alt_url}...")
        try:
            resp = opener.open(alt_url, timeout=30)
            html = resp.read().decode("utf-8")
            print("  Got export page. Check available download links.")
            # Look for CSV download links in the HTML
            for line in html.split("\n"):
                if "ExportWide" in line or "ExportApp" in line:
                    print(f"    Found: {line.strip()[:120]}")
        except Exception:
            pass
        sys.exit(1)


def parse_and_upload(csv_text, s3, bucket, prefix="surveys"):
    """Parse CSV, extract audio blobs, upload clean data + audio to S3."""

    reader = csv.DictReader(io.StringIO(csv_text))
    rows = list(reader)

    if not rows:
        print("No data found in export.")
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

        # Build clean CSV (strip voice_answer and audio_json blobs)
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

            # Parse audio
            audio_json_str = row.get("interview.1.player.audio_json", "[]")
            has_audio = False
            audio_entries = []
            try:
                audio_entries = json.loads(audio_json_str)
                if isinstance(audio_entries, list) and audio_entries:
                    has_audio = any(e.get("base64_data") for e in audio_entries)
            except (json.JSONDecodeError, TypeError):
                pass

            # Write clean row
            clean_row = [row.get(k, "") for k in clean_keys]
            clean_row.append(has_audio)
            writer.writerow(clean_row)

            # Upload audio files
            if condition == "vocal" and has_audio:
                for idx, entry in enumerate(audio_entries):
                    b64_data = entry.get("base64_data", "")
                    mime_type = entry.get("mime_type", "audio/webm")
                    if not b64_data:
                        continue

                    ext = "webm"
                    if "ogg" in mime_type: ext = "ogg"
                    elif "mp4" in mime_type or "m4a" in mime_type: ext = "m4a"

                    fname = (f"{pcode}.{ext}" if len(audio_entries) == 1
                             else f"{pcode}_{idx}.{ext}")
                    audio_key = f"{s3_prefix}/audio/{fname}"

                    try:
                        audio_bytes = base64.b64decode(b64_data)
                    except Exception as e:
                        print(f"  [WARN] Bad base64 for {pcode}: {e}")
                        continue

                    s3.put_object(
                        Bucket=bucket, Key=audio_key,
                        Body=audio_bytes, ContentType=mime_type,
                    )
                    size_kb = len(audio_bytes) / 1024
                    print(f"  Audio: {pcode} -> {audio_key} ({size_kb:.0f} KB)")
                    audio_count += 1

        # Upload clean CSV
        csv_key = f"{s3_prefix}/data/participants.csv"
        s3.put_object(
            Bucket=bucket, Key=csv_key,
            Body=clean_csv.getvalue().encode("utf-8"),
            ContentType="text/csv",
        )

        # Upload raw CSV (with blobs) for archival
        raw_key = f"{s3_prefix}/raw/all_apps_wide.csv"
        raw_csv = io.StringIO()
        raw_writer = csv.DictWriter(raw_csv, fieldnames=all_keys)
        raw_writer.writeheader()
        for row in session_rows:
            raw_writer.writerow(row)
        s3.put_object(
            Bucket=bucket, Key=raw_key,
            Body=raw_csv.getvalue().encode("utf-8"),
            ContentType="text/csv",
        )

        completed = sum(1 for r in session_rows
                        if r.get("interview.1.player.condition"))
        print(f"  Clean CSV -> {csv_key} ({completed} participants)")
        print(f"  Raw CSV -> {raw_key}")
        print(f"  Audio files: {audio_count}")


def main():
    # Validate config
    bucket = os.environ.get("S3_BUCKET_NAME")
    admin_pass = os.environ.get("OTREE_ADMIN_PASSWORD", "")
    heroku_app = os.environ.get("HEROKU_APP_NAME", "")
    base_url = os.environ.get("OTREE_BASE_URL", "")

    if not bucket:
        print("ERROR: Set S3_BUCKET_NAME config var.")
        sys.exit(1)
    if not admin_pass:
        print("ERROR: Set OTREE_ADMIN_PASSWORD config var.")
        sys.exit(1)
    if not base_url:
        if heroku_app:
            base_url = f"https://{heroku_app}.herokuapp.com"
        else:
            print("ERROR: Set HEROKU_APP_NAME or OTREE_BASE_URL config var.")
            sys.exit(1)

    prefix = os.environ.get("S3_PREFIX", "surveys")

    s3 = boto3.client(
        "s3",
        aws_access_key_id=os.environ.get("AWS_ACCESS_KEY_ID"),
        aws_secret_access_key=os.environ.get("AWS_SECRET_ACCESS_KEY"),
        region_name=os.environ.get("AWS_REGION", "us-east-1"),
    )

    csv.field_size_limit(10**8)
    csv_text = login_and_fetch_csv(base_url, admin_pass)
    parse_and_upload(csv_text, s3, bucket, prefix)
    print(f"\nDone. Data uploaded to s3://{bucket}/{prefix}/")


if __name__ == "__main__":
    main()