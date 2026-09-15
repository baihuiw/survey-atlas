> Expanded to all 11 supplied languages and all three conditions. See [current implementation and validation](MULTILINGUAL_SURVEYS.md) and [room links](LANGUAGE_LINKS.md). The voice-only notes below document the original four-language release.

# Translated voice survey

Four fixed-language, voice-only room links are added to the existing Heroku app:

| Language | Room | Session configuration |
| --- | --- | --- |
| Spanish | `/room/survey_voice_es` | `voice_es` |
| Arabic | `/room/survey_voice_ar` | `voice_ar` |
| Russian | `/room/survey_voice_ru` | `voice_ru` |
| Kazakh | `/room/survey_voice_kk` | `voice_kk` |

The original `/room/survey_main` and `moral_survey` configuration remain unchanged. The original `interview` app is unchanged. The new `voice_i18n` app uses separate database tables, fixed vocal assignment and a saved `survey_language` per participant. Its assignment does not load other participants' audio. No database reset or historical-data deletion is part of this deployment.

## Content and review

The supplied `survey_common_all-conditions` and `survey_condition_voice-recording` files contain 347 and 30 nonempty segments respectively for each language. Unmodified source copies and hashes are in `translation_sources/`. All source segments are accounted for, including repeated labels. `docs/translation-comparison.html` and `.csv` show the English source, supplied translation, final text and every adjustment.

The following adjustments align the translations with the current English version:

- Consent payment: $2.00, replacing the older $3.48 in all supplied files.
- Spanish values anchors: corrected the order of “a little like me” and “somewhat like me”.
- Spanish, Russian and Kazakh experience anchors: use general degree labels that fit ease, conveyance and comfort, instead of labels that only describe conveying reasoning.
- Russian effort anchor: “no effort” rather than “minimum effort”. The consent retains the qualification that suspected fraudulent responses do not receive *immediate* payment.
- Added translations for recorder controls, status messages, validation, optional placeholders, room entry, screening and optional completion redirects. These were absent from the static-text translation files.

The comparison is an implementation and content-completeness check, not independent certification of the translations. Country options, demographic categories and research design match English; no country-specific redesign was made.

## Survey flow

Bot check → consent → voice instructions → recording → experience → written reflection → 21 values questions → demographics → completion. There are no written-condition or Likert-condition pages. The reflection after the experience page remains a text response, as in the English vocal condition.

Recording: 40–300 seconds, with pause, resume, playback and re-recording. Prompt asks participants to aim for about one minute. Reflection: 1–2000 words. Values coding: 1 = not like me at all, 6 = very much like me. Experience coding: 1–7, with its separate effort anchors. Option values are stored using the original English codes for cross-language analysis. Arabic text is RTL; numeric scale coding remains unchanged.

Each new session has a blank `completion_url`. Set it in the session configuration when the matching recruitment project is known. The English project's completion redirect is preserved and is not reused for other languages.

## Data and audio

Translated recordings are stored in `voice_i18n.1.player.audio_json`, and language in `voice_i18n.1.player.survey_language`. The transport field is cleared after audio is saved, as in the English app. Use the standard all-apps wide export for both English and translated data, or `/api/export_app_custom?app=voice_i18n` for translated audio only. The translated custom export includes `survey_language` and `voice_duration_seconds`.

The updated `scripts/download_audio.py` decodes both apps and removes both apps' audio columns when `--data-csv` is supplied. `scripts/transcribe.py` recognizes mixed English/translated wide exports and custom audio exports. Omit `--language` for mixed-language batches or set it only when the whole input uses that language. This patch does not send any participant audio to a transcription service.

## Validation

- Full HTTP survey flows for all four languages on oTree 6.0.15, matching the deployed version.
- Required fields, both screening paths, consent decline, recording bounds, invalid duration, reflection word limit, all 21 values items and 153 country options.
- Audio export round-trip: decoded bytes equal the submitted synthetic WAV.
- Chrome with a synthetic microphone: real 40-second minimum, pause/resume timer, playback, submit and subsequent pages in every language.
- Mobile viewport 390px; Arabic RTL; no horizontal page overflow; no JavaScript errors. Arabic desktop layout also checked.
- Static source coverage, all form-control IDs and answer values preserved.
- Mixed English/translated data-cleaning and transcription dry-run tests.

A physical iPhone/Android microphone test was not performed. The working English recorder MIME selection and controls are retained. Browser tests use synthetic audio and local test databases only.

## Maintenance

English survey templates remain the source of layout. To rebuild the translated text substitutions after intentional English layout changes, run `python scripts/build_translation_templates.py`, then `python scripts/audit_translations.py` and the tests. If English wording changes, provide a corresponding translation before rebuilding: unmapped static text causes the build to fail. Changing JSON catalogs requires restarting the app because translations are cached per language.

Do not reset the production database. When a language room runs out of slots, create a new session with its matching `voice_*` configuration and attach it to the same room. Completed and ongoing participants remain in the prior session.
