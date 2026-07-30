"""
download_audio.py — Turn oTree's base64 audio column into playable files.

Voice recordings are stored inside the database as base64 text (there are no
files on disk), so "downloading the audio" means exporting a CSV and decoding
that column. This script does the decoding and writes one audio file per
recording, named by participant code.

It accepts either oTree export format:

  1. all-apps wide  (/api/export_wide)
     audio lives JSON-wrapped in `interview.1.player.audio_json`
  2. custom audio    (/api/export_app_custom?app=interview)
     audio lives in flat `base64_data` + `mime_type` columns

The format is detected automatically, so the only thing that changes between
the two is which URL you download.

Option A — everything at once (recommended)
-------------------------------------------
One CSV holding all survey responses *and* the audio. The same file feeds
the audio decoder and the transcriber, so you only download once.

    curl -H "otree-rest-key: YOUR_REST_KEY" \
      "https://YOUR-APP.herokuapp.com/api/export_wide?format=csv_bom" \
      -o ~/Downloads/atlas-all.csv

    python download_audio.py ~/Downloads/atlas-all.csv -o ~/Downloads/atlas-audio
    python transcribe.py     ~/Downloads/atlas-all.csv -o ~/Downloads/atlas-transcribed.csv

Option B — audio only
---------------------
Smaller and faster to download when you just want the recordings and don't
need the survey responses in the same file.

    curl -H "otree-rest-key: YOUR_REST_KEY" \
      "https://YOUR-APP.herokuapp.com/api/export_app_custom?app=interview" \
      -o ~/Downloads/atlas-audio.csv

    python download_audio.py ~/Downloads/atlas-audio.csv -o ~/Downloads/atlas-audio

Add --dry-run to either to preview what would be written without writing it.

File naming
-----------
    <participant_code>.webm      (Chrome / Firefox / Android recordings)
    <participant_code>.m4a       (iOS Safari recordings)
    <participant_code>_2.webm    second clip from the same participant, if any

Both formats play in VLC / QuickTime and are accepted by Whisper, so you can
point transcribe.py at the same CSV without converting anything.
"""

from __future__ import annotations

import argparse
import base64
import csv
import json
import sys
from pathlib import Path

csv.field_size_limit(200_000_000)  # base64 audio cells are large

WIDE_AUDIO = "interview.1.player.audio_json"
WIDE_PCODE = "participant.code"
WIDE_COND = "interview.1.player.condition"
WIDE_DURATION = "interview.1.player.voice_duration_seconds"

CUSTOM_B64 = "base64_data"
CUSTOM_MIME = "mime_type"
CUSTOM_PCODE = "participant_code"


def ext_for(mime: str) -> str:
    m = (mime or "").lower()
    if "mp4" in m or "m4a" in m or "aac" in m:
        return "m4a"
    if "ogg" in m:
        return "ogg"
    if "wav" in m:
        return "wav"
    if "mpeg" in m or "mp3" in m:
        return "mp3"
    return "webm"


def clips_from_row(row: dict) -> list[tuple[str, str]]:
    """Return [(base64, mime), ...] for one CSV row, in either export format."""
    if CUSTOM_B64 in row:  # custom audio export — one clip per row
        b64 = (row.get(CUSTOM_B64) or "").strip()
        return [(b64, row.get(CUSTOM_MIME) or "audio/webm")] if b64 else []

    raw = row.get(WIDE_AUDIO) or "[]"  # wide export — JSON list per row
    try:
        entries = json.loads(raw)
    except Exception:
        return []
    if not isinstance(entries, list):
        return []
    out = []
    for e in entries:
        if not isinstance(e, dict):
            continue
        b64 = (e.get("base64_data") or "").strip()
        if b64:
            out.append((b64, e.get("mime_type") or "audio/webm"))
    return out


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("input", type=Path, help="Path to an oTree CSV export")
    ap.add_argument("-o", "--outdir", type=Path, required=True,
                    help="Folder to write audio files into (created if needed)")
    ap.add_argument("--dry-run", action="store_true",
                    help="List what would be written, without writing files")
    args = ap.parse_args()

    if not args.input.exists():
        print(f"Input not found: {args.input}", file=sys.stderr)
        return 2

    with open(args.input, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))

    fmt = "custom audio" if (rows and CUSTOM_B64 in rows[0]) else "all-apps wide"
    print(f"Loaded {len(rows)} rows from {args.input}  (format: {fmt})")

    if not args.dry_run:
        args.outdir.mkdir(parents=True, exist_ok=True)

    seen: dict[str, int] = {}
    written = total_bytes = 0

    for row in rows:
        pcode = (row.get(WIDE_PCODE) or row.get(CUSTOM_PCODE) or "unknown").strip()
        for b64, mime in clips_from_row(row):
            try:
                audio = base64.b64decode(b64)
            except Exception as e:
                print(f"  !! {pcode}: could not decode base64 ({e})")
                continue
            if not audio:
                continue

            seen[pcode] = seen.get(pcode, 0) + 1
            suffix = "" if seen[pcode] == 1 else f"_{seen[pcode]}"
            path = args.outdir / f"{pcode}{suffix}.{ext_for(mime)}"

            dur = (row.get(WIDE_DURATION) or "").strip()
            dur_note = f", ~{float(dur):.0f}s" if dur.replace(".", "", 1).isdigit() else ""
            print(f"  {path.name:28} {len(audio)/1024:8.1f} KB{dur_note}  [{mime}]")

            if not args.dry_run:
                path.write_bytes(audio)
            written += 1
            total_bytes += len(audio)

    verb = "Would write" if args.dry_run else "Wrote"
    print(f"\n{verb} {written} audio file(s), {total_bytes/1_048_576:.1f} MB total")
    if written and not args.dry_run:
        print(f"Folder: {args.outdir}")
    if not written:
        print("No audio found. Vocal-condition participants are the only ones "
              "with recordings — check that the export contains completed sessions.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
