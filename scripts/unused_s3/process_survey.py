"""
Stage 2: process_survey.py
==========================
Pull raw data from S3, transcribe vocal responses with Whisper,
and produce a clean analysis-ready CSV.

Usage:
    python process_survey.py --bucket <bucket_name> --session <code> [--output clean_data.csv]

    # Process all sessions:
    python process_survey.py --bucket <bucket_name> --all --output clean_data.csv

    # Use local CSV instead of pulling from S3:
    python process_survey.py --local <path_to_csv> --audio-dir <path_to_audio_dir> --output clean_data.csv

Requirements:
    pip install boto3 openai pandas

Output CSV columns:
    participant_code, session_code, condition, age, gender, country,
    dilemma_response,  ← transcribed text (vocal), typed text (written), or "likert" (likert)
    likert_c_1..11,    ← Likert condition responses (blank for vocal/written)
    pred_1..11,        ← prediction question responses (all participants)
    exp_1..4,          ← experience ratings (all participants)
    dilemma_input_mode, dilemma_time_submitted
"""

import argparse
import base64
import csv
import json
import os
import sys
import tempfile
from pathlib import Path

import boto3
import pandas as pd

csv.field_size_limit(10**8)

# ─── Whisper transcription ───────────────────────────────────────────


def transcribe_audio_file(audio_path, language=None):
    """Transcribe a single audio file using OpenAI Whisper API."""
    try:
        from openai import OpenAI
    except ImportError:
        print("  [ERROR] openai package not installed. Run: pip install openai")
        return "[transcription failed: openai not installed]"

    client = OpenAI()  # uses OPENAI_API_KEY env var

    try:
        with open(audio_path, "rb") as f:
            kwargs = {"model": "whisper-1", "file": f}
            if language:
                kwargs["language"] = language
            transcript = client.audio.transcriptions.create(**kwargs)
        return transcript.text
    except Exception as e:
        print(f"  [ERROR] Whisper transcription failed: {e}")
        return f"[transcription failed: {e}]"


def transcribe_base64_audio(b64_data, mime_type="audio/webm", language=None):
    """Decode base64 audio, write to temp file, transcribe."""
    ext = "webm"
    if "ogg" in mime_type:
        ext = "ogg"
    elif "mp4" in mime_type or "m4a" in mime_type:
        ext = "m4a"
    elif "wav" in mime_type:
        ext = "wav"

    audio_bytes = base64.b64decode(b64_data)

    with tempfile.NamedTemporaryFile(suffix=f".{ext}", delete=False) as tmp:
        tmp.write(audio_bytes)
        tmp_path = tmp.name

    try:
        text = transcribe_audio_file(tmp_path, language=language)
    finally:
        os.unlink(tmp_path)

    return text


# ─── S3 helpers ──────────────────────────────────────────────────────


def download_session_from_s3(bucket, session_code, prefix="surveys"):
    """Download raw CSV and audio files from S3 for a session."""
    s3 = boto3.client("s3")
    s3_prefix = f"{prefix}/{session_code}"

    # Create temp directory
    tmp_dir = tempfile.mkdtemp(prefix=f"survey_{session_code}_")
    audio_dir = os.path.join(tmp_dir, "audio")
    os.makedirs(audio_dir, exist_ok=True)

    # Download CSV
    csv_key = f"{s3_prefix}/raw/all_apps_wide.csv"
    csv_path = os.path.join(tmp_dir, "all_apps_wide.csv")
    print(f"  Downloading {csv_key}...")
    s3.download_file(bucket, csv_key, csv_path)

    # List and download audio files
    paginator = s3.get_paginator("list_objects_v2")
    audio_prefix = f"{s3_prefix}/audio/"
    audio_files = []

    for page in paginator.paginate(Bucket=bucket, Prefix=audio_prefix):
        for obj in page.get("Contents", []):
            key = obj["Key"]
            filename = key.split("/")[-1]
            local_path = os.path.join(audio_dir, filename)
            print(f"  Downloading {key}...")
            s3.download_file(bucket, key, local_path)
            audio_files.append(local_path)

    print(f"  Downloaded {len(audio_files)} audio files")
    return csv_path, audio_dir


def list_sessions_in_s3(bucket, prefix="surveys"):
    """List all session codes available in the S3 bucket."""
    s3 = boto3.client("s3")
    paginator = s3.get_paginator("list_objects_v2")

    sessions = set()
    for page in paginator.paginate(Bucket=bucket, Prefix=f"{prefix}/", Delimiter="/"):
        for cp in page.get("CommonPrefixes", []):
            # e.g. "surveys/abc123/" → "abc123"
            session_code = cp["Prefix"].rstrip("/").split("/")[-1]
            sessions.add(session_code)

    return sorted(sessions)


# ─── Core processing ────────────────────────────────────────────────


def process_csv(csv_path, audio_dir=None, language=None):
    """
    Parse oTree CSV and produce clean rows.
    
    For vocal participants:
      - Try audio files from audio_dir first (S3-downloaded .webm files)
      - Fall back to base64 in CSV if no audio file found
      - Transcribe with Whisper
    """

    with open(csv_path, encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        rows = list(reader)

    clean_rows = []

    for row in rows:
        pcode = row.get("participant.code", "")
        scode = row.get("session.code", "")
        condition = row.get("interview.1.player.condition", "")

        # Skip incomplete participants (no condition assigned)
        if not condition:
            continue

        # Demographics
        age = row.get("interview.1.player.age", "")
        gender = row.get("interview.1.player.gender", "")
        country = row.get("interview.1.player.country", "")
        input_mode = row.get("interview.1.player.dilemma_input_mode", "")
        time_submitted = row.get("interview.1.player.dilemma_time_submitted", "")

        # ── Determine dilemma_response based on condition ──
        dilemma_response = ""

        if condition == "vocal":
            print(f"  Transcribing audio for {pcode}...")

            # Try audio file from S3 download first
            transcribed = False
            if audio_dir:
                for ext in ["webm", "ogg", "m4a", "wav"]:
                    audio_path = os.path.join(audio_dir, f"{pcode}.{ext}")
                    if os.path.exists(audio_path):
                        dilemma_response = transcribe_audio_file(audio_path, language=language)
                        transcribed = True
                        break

            # Fall back to base64 in CSV
            if not transcribed:
                audio_json_str = row.get("interview.1.player.audio_json", "[]")
                try:
                    audio_entries = json.loads(audio_json_str)
                    if isinstance(audio_entries, list) and audio_entries:
                        entry = audio_entries[0]
                        b64 = entry.get("base64_data", "")
                        mime = entry.get("mime_type", "audio/webm")
                        if b64:
                            dilemma_response = transcribe_base64_audio(b64, mime, language=language)
                            transcribed = True
                except json.JSONDecodeError:
                    pass

            if not transcribed:
                dilemma_response = "[no audio found]"

        elif condition == "written":
            dilemma_response = row.get("interview.1.player.dilemma_text", "").strip()

        elif condition == "likert":
            dilemma_response = "[likert condition - see likert_c columns]"

        # ── Likert condition responses ──
        likert_c = {}
        for i in range(1, 12):
            likert_c[f"likert_c_{i}"] = row.get(f"interview.1.player.likert_c_{i}", "")

        # ── Prediction responses (all participants) ──
        pred = {}
        for i in range(1, 12):
            pred[f"pred_{i}"] = row.get(f"interview.1.player.pred_{i}", "")

        # ── Experience responses (all participants) ──
        exp = {}
        for i in range(1, 5):
            exp[f"exp_{i}"] = row.get(f"interview.1.player.exp_{i}", "")

        # Build clean row
        clean_row = {
            "participant_code": pcode,
            "session_code": scode,
            "condition": condition,
            "age": age,
            "gender": gender,
            "country": country,
            "dilemma_response": dilemma_response,
            "dilemma_input_mode": input_mode,
            "dilemma_time_submitted": time_submitted,
            **likert_c,
            **pred,
            **exp,
        }
        clean_rows.append(clean_row)

    return clean_rows


def save_clean_csv(clean_rows, output_path):
    """Save clean rows to CSV."""
    if not clean_rows:
        print("No data to save.")
        return

    df = pd.DataFrame(clean_rows)

    # Reorder columns nicely
    id_cols = ["participant_code", "session_code", "condition",
               "age", "gender", "country"]
    dilemma_cols = ["dilemma_response", "dilemma_input_mode", "dilemma_time_submitted"]
    likert_cols = [f"likert_c_{i}" for i in range(1, 12)]
    pred_cols = [f"pred_{i}" for i in range(1, 12)]
    exp_cols = [f"exp_{i}" for i in range(1, 5)]

    col_order = id_cols + dilemma_cols + likert_cols + pred_cols + exp_cols
    # Only include columns that exist
    col_order = [c for c in col_order if c in df.columns]
    df = df[col_order]

    df.to_csv(output_path, index=False)
    print(f"\nClean dataset saved: {output_path}")
    print(f"  {len(df)} participants")
    print(f"  Conditions: {df['condition'].value_counts().to_dict()}")
    return df


# ─── CLI ─────────────────────────────────────────────────────────────


def main():
    parser = argparse.ArgumentParser(description="Process survey data: transcribe + clean")
    
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--session", help="S3 session code to process")
    group.add_argument("--all", action="store_true", help="Process all sessions in S3")
    group.add_argument("--local", help="Path to local CSV (skip S3)")

    parser.add_argument("--bucket", help="S3 bucket name (required for --session/--all)")
    parser.add_argument("--audio-dir", help="Local audio directory (for --local mode)")
    parser.add_argument("--output", default="clean_survey_data.csv", help="Output CSV path")
    parser.add_argument("--prefix", default="surveys", help="S3 key prefix")
    parser.add_argument("--language", default=None,
                        help="Language hint for Whisper (e.g. 'en', 'zh', 'es')")
    parser.add_argument("--skip-transcription", action="store_true",
                        help="Skip Whisper transcription (useful for testing)")

    args = parser.parse_args()

    all_clean_rows = []

    if args.local:
        # Local mode — process CSV directly
        print(f"Processing local CSV: {args.local}")
        if args.skip_transcription:
            print("  (Skipping transcription)")
        clean_rows = process_csv(args.local, args.audio_dir, args.language)
        all_clean_rows.extend(clean_rows)

    elif args.session:
        # Single session from S3
        if not args.bucket:
            print("--bucket is required with --session")
            sys.exit(1)
        print(f"Processing session: {args.session}")
        csv_path, audio_dir = download_session_from_s3(args.bucket, args.session, args.prefix)
        clean_rows = process_csv(csv_path, audio_dir, args.language)
        all_clean_rows.extend(clean_rows)

    elif args.all:
        # All sessions from S3
        if not args.bucket:
            print("--bucket is required with --all")
            sys.exit(1)
        sessions = list_sessions_in_s3(args.bucket, args.prefix)
        print(f"Found {len(sessions)} sessions: {sessions}")
        for sc in sessions:
            print(f"\nProcessing session: {sc}")
            csv_path, audio_dir = download_session_from_s3(args.bucket, sc, args.prefix)
            clean_rows = process_csv(csv_path, audio_dir, args.language)
            all_clean_rows.extend(clean_rows)

    # Deduplicate by participant_code (raw CSV may appear in multiple session folders)
    seen = set()
    unique_rows = []
    for row in all_clean_rows:
        pcode = row.get("participant_code", "")
        if pcode and pcode not in seen:
            seen.add(pcode)
            unique_rows.append(row)
    
    if len(unique_rows) < len(all_clean_rows):
        print(f"\n  Removed {len(all_clean_rows) - len(unique_rows)} duplicate rows")
    
    save_clean_csv(unique_rows, args.output)


if __name__ == "__main__":
    main()
