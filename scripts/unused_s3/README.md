# Unused: the S3 pipeline

These three scripts were written on the first day of the project (16 April
2026) for a plan to copy every export to Amazon S3 and process it from there.
The plan was dropped: no AWS credentials were ever set on Heroku, the
`S3_BUCKET_NAME` config var still holds a placeholder, and nothing was ever
uploaded. The scripts also know only the English `interview` app's columns, so
they would not handle the translated `voice_i18n` and `survey_i18n` apps.

The workflow in use is described in `../README.md`: export from the oTree
admin, split the audio out with `download_audio.py`, transcribe with
`transcribe.py`. Kept here for reference only; do not run.

| File | What it was meant to do |
|---|---|
| `upload_to_s3.py` | From a downloaded all-apps-wide CSV: extract audio, upload CSV and audio to `s3://bucket/surveys/<session>/` |
| `heroku_upload_s3.py` | The same, run on a one-off dyno, logging into the oTree admin to fetch the CSV |
| `process_survey.py` | Pull a session back from S3, transcribe with Whisper, write a clean CSV (English columns only) |
