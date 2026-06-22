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

VOCAL_COL = "interview.1.player.condition"
AUDIO_COL = "interview.1.player.audio_json"
DURATION_COL = "interview.1.player.voice_duration_seconds"
PCODE_COL = "participant.code"
OUTPUT_COL = "vocal_transcription"
LANG_COL = "vocal_language"  # language Whisper detected for the recording

WHISPER_FILE_LIMIT_BYTES = 25 * 1024 * 1024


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


def _extract_audio(row: pd.Series) -> tuple[bytes | None, str]:
    """Return (audio_bytes, mime_type) for a vocal row, or (None, '')."""
    raw = row.get(AUDIO_COL, "") or "[]"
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

    # Existing transcriptions (resume mode)
    existing: dict[str, str] = {}
    if args.output.exists():
        old = pd.read_csv(args.output, dtype=str, keep_default_na=False)
        if OUTPUT_COL in old.columns and PCODE_COL in old.columns:
            for _, r in old.iterrows():
                t = (r.get(OUTPUT_COL) or "").strip()
                pcode = r.get(PCODE_COL, "")
                if pcode and t and not t.startswith("[error"):
                    existing[pcode] = t
            print(f"Resume: found {len(existing)} already-transcribed participants in {args.output}")

    if VOCAL_COL not in df.columns:
        print(f"Could not find column {VOCAL_COL!r} in input — is this an oTree 'all apps' export?", file=sys.stderr)
        return 3

    df[OUTPUT_COL] = ""
    df[LANG_COL] = ""
    # Bring forward already-detected languages from a previous run.
    existing_lang: dict[str, str] = {}
    if args.output.exists():
        old = pd.read_csv(args.output, dtype=str, keep_default_na=False)
        if LANG_COL in old.columns and PCODE_COL in old.columns:
            for _, r in old.iterrows():
                pcode = r.get(PCODE_COL, "")
                lang = (r.get(LANG_COL) or "").strip()
                if pcode and lang:
                    existing_lang[pcode] = lang

    todo: list[int] = []
    for idx, row in df.iterrows():
        if row.get(VOCAL_COL) != "vocal":
            continue
        pcode = row.get(PCODE_COL, "")
        if pcode in existing:
            df.at[idx, OUTPUT_COL] = existing[pcode]
            if pcode in existing_lang:
                df.at[idx, LANG_COL] = existing_lang[pcode]
            continue
        todo.append(idx)

    print(f"Vocal participants to transcribe: {len(todo)}  (skipping {len(existing)} already done)")

    if args.dry_run:
        for idx in todo:
            r = df.iloc[idx]
            audio_bytes, mime = _extract_audio(r)
            size = f"{len(audio_bytes)/1024:.1f} KB" if audio_bytes else "no audio"
            dur = r.get(DURATION_COL, "?")
            print(f"  - {r.get(PCODE_COL, '?'):>10}  ({size}, ~{dur}s, {mime or 'n/a'})")
        # Rough cost estimate
        total_sec = 0.0
        for idx in todo:
            try:
                total_sec += float(df.iloc[idx].get(DURATION_COL) or 0)
            except ValueError:
                pass
        if total_sec:
            print(f"\nEst. duration: {total_sec/60:.1f} min  →  whisper-1 cost ≈ ${total_sec/60*0.006:.2f}")
        return 0

    # ---- transcribe ----
    started = time.time()
    for n, idx in enumerate(todo, 1):
        row = df.iloc[idx]
        pcode = row.get(PCODE_COL, "?")
        audio_bytes, mime = _extract_audio(row)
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
