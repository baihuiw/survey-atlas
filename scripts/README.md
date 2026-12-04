# Operations scripts

Each script prints `--help`. None of them needs to run on Heroku except where
noted; they use the Heroku CLI (`heroku login` first) to read what they need
and never write credentials to disk.

## Getting the data out (the workflow in use)

1. **Export.** In the oTree admin (`/`, user `admin`, password = the
   `OTREE_ADMIN_PASSWORD` config var) open *Data* and download the
   all-apps-wide CSV. For the large multilingual sessions export one session
   at a time: `/api/export_wide?session_code=CODE&format=csv_bom` (codes in
   `docs/LANGUAGE_LINKS.md`, generated locally; see below). Voice recordings are embedded as base64 in the
   `*.player.audio_json` columns, so the file is large and unreadable in Excel.
2. **Split the audio out.** `python scripts/download_audio.py EXPORT.csv -o audio/ --data-csv data.csv`
   writes one file per recording (named by participant code) and a copy of the
   CSV without the audio columns. Handles `interview` and `voice_i18n`.
3. **Transcribe.** `OPENAI_API_KEY=... python scripts/transcribe.py EXPORT.csv -o transcribed.csv`
   adds `vocal_transcription` and `vocal_language` columns (Whisper). Safe to
   re-run; `--dry-run` shows the count and cost first.
4. **Store** the export, the audio folder and the transcribed CSV where the PI
   keeps participant data. Never commit them.

There is no automatic export and no cloud copy. `unused_s3/` holds an
abandoned plan to upload to Amazon S3; see its README.

## Running the survey

| Script | Use |
|---|---|
| `new_room_session.py` | The English room (`survey_main`) says "Session is full": create a fresh 2,000-slot session in the room. The link does not change. |
| `provision_language_rooms.py` | Create any missing language/condition room session; never replaces an existing one. |
| `render_room_directory.py` | Write the link directory (`docs/LANGUAGE_LINKS.md`, `docs/language-room-links.html`). Both are git-ignored: the links stay private. |
| `watch_memory.py` | During a voice wave: tail the log for memory pressure (R14) and restart the dyno only when no upload is in flight. |

## Translations

`import_translations.py` (translators' files -> app strings),
`build_translation_templates.py`, `audit_translations.py` (verify alignment).
See `docs/MULTILINGUAL_SURVEYS.md`.
