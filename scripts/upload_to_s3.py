"""
Stage 1: upload_to_s3.py
========================
Run after each oTree session to safely store raw data in S3.

Reads the oTree all_apps_wide CSV, extracts audio blobs as .webm files,
and uploads everything to S3 organized by session.

Usage:
    python upload_to_s3.py <path_to_csv> --bucket <bucket_name> [--session-code <code>]

S3 structure:
    s3://bucket/surveys/
        <session_code>/
            raw/all_apps_wide.csv          ← full raw CSV
            audio/<participant_code>.webm   ← extracted audio files
"""

import argparse
import base64
import csv
import json
import os
import sys
import tempfile
from datetime import datetime

import boto3

csv.field_size_limit(10**8)  # audio base64 can be very large


def extract_and_upload(csv_path, bucket, session_filter=None, prefix="surveys"):
    """Parse the oTree CSV, extract audio, and upload to S3."""

    s3 = boto3.client("s3")

    with open(csv_path, encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        rows = list(reader)

    if not rows:
        print("No data found in CSV.")
        return

    # Filter to specific session if requested
    if session_filter:
        rows = [r for r in rows if r.get("session.code") == session_filter]
        if not rows:
            print(f"No rows found for session '{session_filter}'.")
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

        # 1) Upload the raw CSV (full file, not filtered)
        csv_key = f"{s3_prefix}/raw/all_apps_wide.csv"
        print(f"  Uploading raw CSV → {csv_key}")
        s3.upload_file(csv_path, bucket, csv_key)

        # 2) Extract and upload audio for vocal-condition participants
        audio_count = 0
        for row in session_rows:
            pcode = row.get("participant.code", "unknown")
            condition = row.get("interview.1.player.condition", "")
            audio_json_str = row.get("interview.1.player.audio_json", "[]")

            if condition != "vocal":
                continue

            try:
                audio_entries = json.loads(audio_json_str)
            except json.JSONDecodeError:
                print(f"  [WARN] Bad audio JSON for {pcode}, skipping")
                continue

            if not isinstance(audio_entries, list) or not audio_entries:
                continue

            for i, entry in enumerate(audio_entries):
                b64 = entry.get("base64_data", "")
                mime = entry.get("mime_type", "audio/webm")

                if not b64:
                    continue

                # Determine file extension from MIME type
                ext = "webm"
                if "ogg" in mime:
                    ext = "ogg"
                elif "mp4" in mime or "m4a" in mime:
                    ext = "m4a"
                elif "wav" in mime:
                    ext = "wav"

                filename = f"{pcode}.{ext}" if len(audio_entries) == 1 else f"{pcode}_{i}.{ext}"
                audio_key = f"{s3_prefix}/audio/{filename}"

                # Decode base64 and upload
                try:
                    audio_bytes = base64.b64decode(b64)
                except Exception as e:
                    print(f"  [WARN] Failed to decode audio for {pcode}: {e}")
                    continue

                with tempfile.NamedTemporaryFile(suffix=f".{ext}", delete=False) as tmp:
                    tmp.write(audio_bytes)
                    tmp_path = tmp.name

                s3.upload_file(
                    tmp_path, bucket, audio_key,
                    ExtraArgs={"ContentType": mime}
                )
                os.unlink(tmp_path)
                audio_count += 1
                size_kb = len(audio_bytes) / 1024
                print(f"  Audio: {pcode} → {audio_key} ({size_kb:.0f} KB)")

        print(f"  Total audio files uploaded: {audio_count}")
        print(f"  Done with session {session_code}")


def main():
    parser = argparse.ArgumentParser(description="Upload oTree survey data to S3")
    parser.add_argument("csv_path", help="Path to all_apps_wide CSV")
    parser.add_argument("--bucket", required=True, help="S3 bucket name")
    parser.add_argument("--session-code", default=None, help="Filter to specific session")
    parser.add_argument("--prefix", default="surveys", help="S3 key prefix (default: surveys)")
    args = parser.parse_args()

    if not os.path.exists(args.csv_path):
        print(f"File not found: {args.csv_path}")
        sys.exit(1)

    extract_and_upload(args.csv_path, args.bucket, args.session_code, args.prefix)
    print("\nUpload complete.")


if __name__ == "__main__":
    main()
