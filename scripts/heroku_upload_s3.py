"""
heroku_upload_s3.py
===================
Run this ON Heroku as a one-off dyno to upload survey data directly
from the oTree database to S3. No CSV download needed.

Usage:
    heroku run python scripts/heroku_upload_s3.py --app your-app-name

Required Heroku config vars:
    AWS_ACCESS_KEY_ID
    AWS_SECRET_ACCESS_KEY
    S3_BUCKET_NAME
    S3_PREFIX  (optional, defaults to "surveys")

This script:
  1. Queries all completed sessions from the oTree database
  2. For each session, exports a clean CSV (no base64 blobs)
  3. Extracts audio blobs from vocal participants as .webm files
  4. Uploads both to S3

S3 structure:
    s3://bucket/surveys/<session_code>/
        data/participants.csv      ← clean participant data (no audio blobs)
        audio/<participant_code>.webm  ← individual audio files
"""

import base64
import csv
import io
import json
import os
import sys
import tempfile

import boto3

# ── Bootstrap oTree's Django environment ──
# This lets us import oTree models and query the database directly.
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "settings")

import django
django.setup()

from otree.models import Participant, Session
from interview import C, Player


def get_s3_client():
    return boto3.client(
        "s3",
        aws_access_key_id=os.environ.get("AWS_ACCESS_KEY_ID"),
        aws_secret_access_key=os.environ.get("AWS_SECRET_ACCESS_KEY"),
        region_name=os.environ.get("AWS_REGION", "us-east-1"),
    )


def get_bucket():
    bucket = os.environ.get("S3_BUCKET_NAME")
    if not bucket:
        print("ERROR: Set S3_BUCKET_NAME in Heroku config vars.")
        sys.exit(1)
    return bucket


def upload_session(session_code, s3, bucket, prefix="surveys"):
    """Upload all data for one session to S3."""

    print(f"\n{'='*50}")
    print(f"Session: {session_code}")
    print(f"{'='*50}")

    # Query all players in this session
    try:
        session = Session.objects.get(code=session_code)
    except Session.DoesNotExist:
        print(f"  Session '{session_code}' not found.")
        return

    players = Player.objects.filter(session=session)
    if not players.exists():
        print("  No players found.")
        return

    s3_prefix = f"{prefix}/{session_code}"

    # ── 1. Build and upload clean CSV ──
    csv_buffer = io.StringIO()
    writer = csv.writer(csv_buffer)

    # Header
    header = [
        "participant_code", "session_code", "condition",
        "age", "gender", "country",
        "dilemma_text", "dilemma_input_mode",
        "dilemma_time_submitted", "has_audio",
    ]
    # Likert condition columns
    for i in range(1, C.NUM_DILEMMAS + 1):
        header.append(f"likert_c_{i}")
    # Prediction columns
    for i in range(1, C.NUM_DILEMMAS + 1):
        header.append(f"pred_{i}")
    # Experience columns
    for i in range(1, 5):
        header.append(f"exp_{i}")

    writer.writerow(header)

    audio_count = 0
    participant_count = 0

    for player in players:
        participant = player.participant

        # Skip participants who didn't complete (no condition assigned)
        if not player.condition:
            continue

        participant_count += 1
        pcode = participant.code

        # Check for audio
        has_audio = False
        try:
            audio_entries = json.loads(player.audio_json or "[]")
            if isinstance(audio_entries, list) and audio_entries:
                has_audio = any(e.get("base64_data") for e in audio_entries)
        except json.JSONDecodeError:
            audio_entries = []

        # Build row (NO audio blobs in CSV — those go as separate files)
        row = [
            pcode,
            session_code,
            player.condition,
            player.age,
            player.gender,
            player.country,
            player.dilemma_text or "",
            player.dilemma_input_mode or "",
            player.dilemma_time_submitted or "",
            has_audio,
        ]

        # Likert condition responses
        for i in range(1, C.NUM_DILEMMAS + 1):
            val = getattr(player, f"likert_c_{i}", "")
            row.append(val if val is not None else "")

        # Prediction responses
        for i in range(1, C.NUM_DILEMMAS + 1):
            val = getattr(player, f"pred_{i}", "")
            row.append(val if val is not None else "")

        # Experience responses
        for i in range(1, 5):
            val = getattr(player, f"exp_{i}", "")
            row.append(val if val is not None else "")

        writer.writerow(row)

        # ── 2. Extract and upload audio ──
        if player.condition == C.CONDITION_VOCAL and has_audio:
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

                filename = f"{pcode}.{ext}" if len(audio_entries) == 1 else f"{pcode}_{idx}.{ext}"
                audio_key = f"{s3_prefix}/audio/{filename}"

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

    # Upload the CSV
    csv_key = f"{s3_prefix}/data/participants.csv"
    csv_content = csv_buffer.getvalue()
    s3.put_object(
        Bucket=bucket,
        Key=csv_key,
        Body=csv_content.encode("utf-8"),
        ContentType="text/csv",
    )
    print(f"  CSV: {participant_count} participants → {csv_key}")
    print(f"  Audio files: {audio_count}")


def main():
    s3 = get_s3_client()
    bucket = get_bucket()
    prefix = os.environ.get("S3_PREFIX", "surveys")

    # Get all sessions, or filter by command-line arg
    if len(sys.argv) > 1:
        session_codes = sys.argv[1:]
    else:
        # Upload all sessions
        session_codes = list(
            Session.objects.values_list("code", flat=True)
        )

    if not session_codes:
        print("No sessions found.")
        return

    print(f"Found {len(session_codes)} session(s): {session_codes}")

    for sc in session_codes:
        upload_session(sc, s3, bucket, prefix)

    print(f"\nDone. All data uploaded to s3://{bucket}/{prefix}/")


if __name__ == "__main__":
    main()
