"""
transcribe.py — Transcribe oTree voice recordings with OpenAI Whisper.

Read the oTree "all apps" CSV export, decode base64 audio from the
audio_json column for vocal participants, transcribe via Whisper, and
write a new CSV that contains every column the input had plus a new
`vocal_transcription` column. Re-running on the same output is safe —
already-transcribed rows are skipped (cheap resume after a failure).

Quick start:
    export OPENAI_API_KEY='sk-...'
    pip install openai pandas
    python transcribe.py /path/to/oTree-export.csv -o /path/to/output.csv

Optional flags:
    --language en        Tell Whisper the language for speed + accuracy.
                         Omit for auto-detect.
    --model whisper-1    Whisper model name. Default: whisper-1 (cheapest,
                         high-quality). You can also try gpt-4o-mini-transcribe.
    --dry-run            List what *would* be transcribed and stop. Useful
                         to estimate cost before hitting the API.

Cost rule-of-thumb (OpenAI as of mid-2025):
    whisper-1 = $0.006 / minute  →  100 ppts × 2 min avg ≈ $1.20

Audio limits: Whisper API caps at 25 MB per file. WebM/Opus from a typical
browser recording is ~0.5-1 MB per minute, so a 3-minute clip is well
under the cap. The script warns and skips if a row exceeds the limit.
"""

from __future__ import annotations

import argparse
import base64
import json
import locale
import os
import sys
import tempfile
import time
import traceback
from pathlib import Path

import pandas as pd

# Force UTF-8 throughout the process — some macOS shells default to ASCII,
# which makes the OpenAI SDK crash when audio bytes happen to contain
# byte sequences the SDK tries to encode as ASCII.
os.environ.setdefault("PYTHONUTF8", "1")
os.environ.setdefault("PYTHONIOENCODING", "utf-8")
if locale.getpreferredencoding(False).lower() not in ("utf-8", "utf8"):
    try:
        locale.setlocale(locale.LC_ALL, "en_US.UTF-8")
    except locale.Error:
        pass

CSV_FIELD_SIZE_BYTES = 200_000_000  # base64 audio can be huge
pd.set_option("display.width", 200)

OUTPUT_COL = "vocal_transcription"
LANG_COL = "vocal_language"  # language Whisper detected for the recording

WHISPER_FILE_LIMIT_BYTES = 25 * 1024 * 1024

# Two oTree export formats we can read:
# ──────────────────────────────────────────────────────────────────────
# 1. "all-apps wide" CSV (every column from every page; audio JSON-wrapped
#    in `interview.1.player.audio_json`). This is what /api/export_wide
#    delivers and what most analyses start from.
ALL_APPS_FMT = "all_apps"
ALL_APPS_COND = "interview.1.player.condition"
ALL_APPS_AUDIO = "interview.1.player.audio_json"
ALL_APPS_DURATION = "interview.1.player.voice_duration_seconds"
ALL_APPS_PCODE = "participant.code"

# 2. Custom audio export (the `custom_export` function defined in
#    interview/__init__.py). One row per audio entry, flat columns:
#    session_code, participant_code, condition, mime_type, base64_data.
#    There is no per-row duration in this format.
CUSTOM_FMT = "custom_audio"
CUSTOM_COND = "condition"
CUSTOM_PCODE = "participant_code"
CUSTOM_MIME = "mime_type"
CUSTOM_B64 = "base64_data"


def _detect_format(df) -> str:
    if ALL_APPS_COND in df.columns or "voice_i18n.1.player.condition" in df.columns:
        return ALL_APPS_FMT
    if CUSTOM_B64 in df.columns and CUSTOM_PCODE in df.columns:
        return CUSTOM_FMT
    return ""


def _wide_prefix(row):
    for prefix in ("interview.1.player.", "voice_i18n.1.player."):
        if row.get(prefix + "condition") == "vocal":
            return prefix
    return "interview.1.player."


def _row_duration(row, fmt):
    column = _wide_prefix(row) + "voice_duration_seconds" if fmt == ALL_APPS_FMT else "voice_duration_seconds"
    try:
        return float(row.get(column) or 0)
    except (TypeError, ValueError):
        return 0


def _transcribe_bytes(audio_bytes: bytes, mime: str, model: str, language: str | None) -> tuple[str, str]:
    """Send audio bytes to the OpenAI transcriptions endpoint.

    Returns (transcription_text, detected_language). detected_language
    will be empty when the chosen model doesn't expose it (e.g. the
    gpt-4o-*-transcribe family) or when the caller forced a language.
    """
    from openai import OpenAI  # imported lazily so --dry-run works without the package

    if len(audio_bytes) > WHISPER_FILE_LIMIT_BYTES:
        return (f"[skipped: audio {len(audio_bytes)/1_048_576:.1f} MB exceeds Whisper 25 MB limit]", "")

    ext = "webm"
    if "ogg" in mime:
        ext = "ogg"
    elif "mp4" in mime or "m4a" in mime:
        ext = "m4a"
    elif "wav" in mime:
        ext = "wav"
    elif "mp3" in mime:
        ext = "mp3"

    # Pass audio as an in-memory (filename, bytes, mime) tuple instead of
    # going through a tempfile. This avoids any path-encoding issue (the
    # SDK was crashing on macOS when the multipart Content-Disposition
    # filename got encoded via the system's ASCII locale).
    client = OpenAI()  # picks up OPENAI_API_KEY from env
    file_tuple = (f"recording.{ext}", audio_bytes, mime or f"audio/{ext}")
    kwargs = {"model": model, "file": file_tuple}
    if language:
        kwargs["language"] = language
    # whisper-1 supports verbose_json which returns the detected language.
    # Newer gpt-4o-* models don't, so we ask for verbose_json only on whisper-1.
    if model == "whisper-1":
        kwargs["response_format"] = "verbose_json"
    resp = client.audio.transcriptions.create(**kwargs)
    text = (getattr(resp, "text", "") or str(resp)).strip()
    detected = getattr(resp, "language", "") or ""
    return text, detected


def _extract_audio(row, fmt: str) -> tuple[bytes | None, str]:
    """Return (audio_bytes, mime_type) for a vocal row, or (None, '').

    Works on both the all-apps export (audio JSON-wrapped in audio_json)
    and the custom audio export (direct base64_data + mime_type columns).
    """
    if fmt == CUSTOM_FMT:
        b64 = (row.get(CUSTOM_B64) or "").strip()
        if not b64:
            return None, ""
        try:
            return base64.b64decode(b64), (row.get(CUSTOM_MIME) or "audio/webm")
        except Exception:
            return None, ""
    # all-apps format: audio is JSON-wrapped
    raw = row.get(_wide_prefix(row) + "audio_json", "") or "[]"
    try:
        entries = json.loads(raw)
    except Exception:
        return None, ""
    if not isinstance(entries, list) or not entries:
        return None, ""
    entry = entries[0]
    b64 = (entry.get("base64_data") or "").strip()
    if not b64:
        return None, ""
    try:
        return base64.b64decode(b64), entry.get("mime_type", "audio/webm")
    except Exception:
        return None, ""


def _estimate_duration_seconds(audio_bytes: bytes, fallback: float = 0) -> float:
    """Rough duration estimate from audio byte size.

    Browser WebM/Opus typically lands around 10-15 KB per second of speech.
    We use 12 KB/s as a middle-of-the-road estimate. Only used when no
    explicit voice_duration_seconds column is present (e.g. the custom
    audio export). Off by 20-30% in either direction is fine for budgeting.
    """
    if not audio_bytes:
        return fallback
    return len(audio_bytes) / 12_000.0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("input", type=Path, help="Path to the oTree CSV export")
    parser.add_argument("-o", "--output", type=Path, required=True,
                        help="Path to write enriched CSV (safe to overwrite an old run)")
    parser.add_argument("--language", default=None,
                        help="Language hint for Whisper (e.g. 'en', 'zh', 'es'). Omit for auto-detect.")
    parser.add_argument("--model", default="whisper-1",
                        help="OpenAI transcription model. Default: whisper-1")
    parser.add_argument("--dry-run", action="store_true",
                        help="List what would be transcribed and stop")
    args = parser.parse_args()

    if not args.input.exists():
        print(f"Input not found: {args.input}", file=sys.stderr)
        return 2

    # Allow large base64 cells.
    import csv as _csv
    _csv.field_size_limit(CSV_FIELD_SIZE_BYTES)

    # Diagnose non-ASCII characters in OpenAI-related env vars so a smart-quote
    # in a copy-pasted key fails loudly with a useful hint instead of a deep
    # httpx encoding error.
    for var in ("OPENAI_API_KEY", "OPENAI_ORG_ID", "OPENAI_ORGANIZATION", "OPENAI_PROJECT"):
        val = os.environ.get(var, "")
        if val and not val.isascii():
            bad = [(i, c, hex(ord(c))) for i, c in enumerate(val) if ord(c) > 127]
            print(
                f"\n!! {var} contains non-ASCII characters that will break the HTTP request.\n"
                f"   Bad positions: {bad[:5]}\n"
                f"   Likely cause: the value was copy-pasted from a document where "
                f"straight quotes were auto-converted to curly quotes (e.g. ' -> {chr(0x2018)}).\n"
                f"   Fix: re-copy the value from the OpenAI dashboard's plain-text copy "
                f"button into a terminal directly, then re-export:\n"
                f"       export {var}='paste-here'\n",
                file=sys.stderr,
            )
            return 4

    df = pd.read_csv(args.input, encoding="utf-8-sig", dtype=str, keep_default_na=False)
    n_total = len(df)
    print(f"Loaded {n_total} rows from {args.input}")

    fmt = _detect_format(df)
    if not fmt:
        print(
            "Could not recognize the input CSV format. Expected either\n"
            "  • the all-apps wide export (has 'interview.1.player.condition'), or\n"
            "  • the custom audio export (has 'participant_code' + 'base64_data').",
            file=sys.stderr,
        )
        return 3
    pcode_col = ALL_APPS_PCODE if fmt == ALL_APPS_FMT else CUSTOM_PCODE
    cond_col = ALL_APPS_COND if fmt == ALL_APPS_FMT else CUSTOM_COND
    print(f"Detected format: {fmt}  (vocal column: {cond_col!r}, id column: {pcode_col!r})")

    # Existing transcriptions (resume mode)
    existing: dict[str, str] = {}
    existing_lang: dict[str, str] = {}
    if args.output.exists():
        old = pd.read_csv(args.output, dtype=str, keep_default_na=False)
        if OUTPUT_COL in old.columns and pcode_col in old.columns:
            for _, r in old.iterrows():
                t = (r.get(OUTPUT_COL) or "").strip()
                pcode = r.get(pcode_col, "")
                if pcode and t and not t.startswith("[error"):
                    existing[pcode] = t
                if LANG_COL in old.columns:
                    lang = (r.get(LANG_COL) or "").strip()
                    if pcode and lang:
                        existing_lang[pcode] = lang
            print(f"Resume: found {len(existing)} already-transcribed rows in {args.output}")

    df[OUTPUT_COL] = ""
    df[LANG_COL] = ""

    todo: list[int] = []
    for idx, row in df.iterrows():
        condition = row.get(_wide_prefix(row) + "condition") if fmt == ALL_APPS_FMT else row.get(cond_col)
        if condition != "vocal":
            continue
        pcode = row.get(pcode_col, "")
        if pcode in existing:
            df.at[idx, OUTPUT_COL] = existing[pcode]
            if pcode in existing_lang:
                df.at[idx, LANG_COL] = existing_lang[pcode]
            continue
        todo.append(idx)

    print(f"Vocal rows to transcribe: {len(todo)}  (skipping {len(existing)} already done)")

    if args.dry_run:
        total_sec = 0.0
        n_with_audio = 0
        for idx in todo:
            r = df.iloc[idx]
            audio_bytes, mime = _extract_audio(r, fmt)
            if audio_bytes:
                n_with_audio += 1
                size_kb = len(audio_bytes) / 1024
                # Duration: explicit column if available, else estimate from byte size.
                dur_val = _row_duration(r, fmt)
                if dur_val <= 0:
                    dur_val = _estimate_duration_seconds(audio_bytes)
                    dur_src = "est"
                else:
                    dur_src = "recorded"
                total_sec += dur_val
                print(f"  - {r.get(pcode_col, '?'):>14}  ({size_kb:>6.1f} KB, ~{dur_val:>5.1f}s {dur_src}, {mime or 'n/a'})")
            else:
                print(f"  - {r.get(pcode_col, '?'):>14}  (no audio)")
        if total_sec:
            print(
                f"\nEst. total audio: {total_sec/60:.1f} min from {n_with_audio} clips"
                f"  →  whisper-1 cost ≈ ${total_sec/60*0.006:.2f}"
            )
            if fmt == CUSTOM_FMT and "voice_duration_seconds" not in df.columns:
                print(
                    "  (duration estimated from base64 byte size — typically ±25%; "
                    "for the exact figure run dry-run against the all-apps export instead.)"
                )
        return 0

    # ---- transcribe ----
    started = time.time()
    for n, idx in enumerate(todo, 1):
        row = df.iloc[idx]
        pcode = row.get(pcode_col, "?")
        audio_bytes, mime = _extract_audio(row, fmt)
        if audio_bytes is None:
            df.at[idx, OUTPUT_COL] = "[no audio]"
            print(f"  [{n}/{len(todo)}] {pcode}: no audio in audio_json")
            continue
        try:
            t0 = time.time()
            text, detected = _transcribe_bytes(audio_bytes, mime, args.model, args.language)
            elapsed = time.time() - t0
        except KeyboardInterrupt:
            print("\nInterrupted. Saving partial results so you can resume later...")
            df.to_csv(args.output, index=False)
            return 130
        except Exception as e:
            # Print full traceback so a transient error is debuggable instead
            # of just leaving a truncated message in the CSV.
            print(f"\n  !! exception while transcribing {pcode}:")
            traceback.print_exc()
            text = f"[error: {type(e).__name__}: {e}]"
            detected = ""
            elapsed = 0
        df.at[idx, OUTPUT_COL] = text
        df.at[idx, LANG_COL] = detected
        preview = (text[:80] + "…") if len(text) > 80 else text
        lang_tag = f" [{detected}]" if detected else ""
        print(f"  [{n}/{len(todo)}] {pcode}: {elapsed:.1f}s{lang_tag}  → {preview}")
        # Save after every row so an interrupt only loses one row's work
        df.to_csv(args.output, index=False)

    total = time.time() - started
    n_done = sum(1 for idx in todo if not df.at[idx, OUTPUT_COL].startswith("[error"))
    print(f"\nFinished {n_done}/{len(todo)} new transcriptions in {total/60:.1f} min")
    print(f"Wrote: {args.output}")
    print(f"Tip: open the file and inspect the new column `{OUTPUT_COL}`")
    return 0


if __name__ == "__main__":
    sys.exit(main())
