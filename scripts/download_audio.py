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

# Printed on every run so it's obvious whether a copied-around file is the
# current one. Bump when behaviour changes.
SCRIPT_VERSION = "2026-07-30 (adds --data-csv)"

csv.field_size_limit(200_000_000)  # base64 audio cells are large

WIDE_AUDIO = "interview.1.player.audio_json"
WIDE_PCODE = "participant.code"
WIDE_COND = "interview.1.player.condition"
WIDE_DURATION = "interview.1.player.voice_duration_seconds"

CUSTOM_B64 = "base64_data"
CUSTOM_MIME = "mime_type"
CUSTOM_PCODE = "participant_code"

# Columns holding raw base64 audio. A single one of these cells can exceed
# four million characters, which is ~127x Excel's 32,767-per-cell limit, so
# a spreadsheet renders the whole export as garbage. --data-csv drops them.
# (voice_answer is the raw form field and audio_json the stored copy, so the
# same recording is present twice — dropping both also halves the file size.)
AUDIO_COLUMNS = {
    WIDE_AUDIO,
    "interview.1.player.voice_answer",
    CUSTOM_B64,
}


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
    ap.add_argument("--data-csv", type=Path, default=None,
                    help="Also write a copy of the CSV with the base64 audio "
                         "columns removed, so it opens correctly in Excel")
    ap.add_argument("--dry-run", action="store_true",
                    help="List what would be written, without writing files")
    args = ap.parse_args()

    if not args.input.exists():
        print(f"Input not found: {args.input}", file=sys.stderr)
        return 2

    if not args.dry_run:
        args.outdir.mkdir(parents=True, exist_ok=True)

    # Plain assignments, no annotations: this script gets copied between
    # machines running different Python versions, and unannotated locals
    # work identically everywhere back to 3.6.
    seen = {}
    written = total_bytes = n_rows = 0
    data_writer = data_fh = None
    keep_cols = None

    # Stream row by row: these exports reach hundreds of MB once recordings
    # accumulate, and holding them all in memory is needless risk.
    with open(args.input, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames or []
        fmt = "custom audio" if CUSTOM_B64 in fieldnames else "all-apps wide"
        print(f"download_audio.py version {SCRIPT_VERSION}")
        print(f"Reading {args.input}  (format: {fmt})")

        if args.data_csv and not args.dry_run:
            dropped = [c for c in fieldnames if c in AUDIO_COLUMNS]
            keep = [c for c in fieldnames if c not in AUDIO_COLUMNS]
            keep_cols = keep
            data_fh = open(args.data_csv, "w", encoding="utf-8-sig", newline="")
            data_writer = csv.DictWriter(data_fh, fieldnames=keep)
            data_writer.writeheader()
            print(f"  data CSV will drop {len(dropped)} audio column(s): "
                  + ", ".join(dropped))

        for row in reader:
            n_rows += 1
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

            if data_writer is not None:
                data_writer.writerow({k: row.get(k, "") for k in keep_cols})

    if data_fh is not None:
        data_fh.close()

    verb = "Would write" if args.dry_run else "Wrote"
    print(f"\nRead {n_rows} rows.")
    print(f"{verb} {written} audio file(s), {total_bytes/1_048_576:.1f} MB total")
    if written and not args.dry_run:
        print(f"Audio folder: {args.outdir}")
    if args.data_csv and not args.dry_run:
        mb = args.data_csv.stat().st_size / 1_048_576
        print(f"Data CSV:     {args.data_csv}  ({mb:.1f} MB, opens in Excel)")
    if not written:
        print("No audio found. Vocal-condition participants are the only ones "
              "with recordings — check that the export contains completed sessions.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
