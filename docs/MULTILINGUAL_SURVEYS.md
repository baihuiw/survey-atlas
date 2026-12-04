# Multilingual survey: all conditions

All 11 languages in the supplied folder have fixed vocal, written and Likert configurations: Spanish (LatAm/Mexican), Arabic (Egyptian/MSA), Russian, Kazakh, Brazilian Portuguese, Czech, French, Indonesian, Japanese, Turkish and Ukrainian. Each recruitment room has 2,000 preallocated participant slots. These are total session slots, not a concurrency or completed-response guarantee.

## Links and existing sessions

Recruitment and preview links are kept out of this public repository. Regenerate them locally with `python scripts/render_room_directory.py` (writes `docs/LANGUAGE_LINKS.md` and `docs/language-room-links.html`, both git-ignored), or ask the PI. The original English `survey_main` room, its session, app, data and completion URL are unchanged. The four existing language voice rooms retain their links and active sessions. Preview sessions are explicitly labelled `PREVIEW ONLY` and are separate from recruitment; exclude them when analyzing an all-session export.

New rooms have blank completion URLs and finish on a translated thank-you page. Configure each recruitment project's completion URL in its session before using a platform that requires a completion redirect.

## Safe routing and data

`voice_i18n` keeps its deployed ten-page sequence, model fields, table names and fixed vocal assignment. Its recordings remain in `voice_i18n.1.player.audio_json`. No existing participant page index is shifted.

The separate `survey_i18n` app provides written and Likert conditions with separate tables. Its fixed condition comes from the session configuration and is stored on the participant's Player at consent; no random assignment or historical audio scan is performed. Its answers are in `survey_i18n.1.player.*`, including `dilemma_text`, `likert_c_1` through `likert_c_11`, `reflection_text`, experience, values and demographics. Both apps persist `survey_language` and `condition`. Answer codes remain identical to the English survey.

Voice flow: bot check → consent → instructions → recording → experience → written reflection → 21 values items → demographics → completion.

Written flow: bot check → consent → instructions → writing → experience → written reflection → 21 values items → demographics → completion.

Likert flow: bot check → consent → 11 dilemma judgments → experience → 21 values items → demographics → completion. There is no added written reflection in this condition, matching the current English flow.

The first bot check and consent remain gates. Recording limits remain 40–300 seconds with pause, resume, playback and re-recording. Writing remains 100–3,000 words; reflection remains 1–2,000 words. Instructions retain 5–8 sentences and approximately one minute. Japanese uses TinySegmenter for word boundaries on both client and server; spaces are not required. Punctuation-only tokens are excluded. It does not change the original English word counter. Arabic is RTL while numerical scale coding is preserved. Likert options are vertical on mobile, with only the two endpoint anchors, and horizontal on desktop.

## Source alignment and translation review

Original files are preserved byte-for-byte in `translation_sources/` with SHA-256 hashes and encodings in `manifest.json`. Each language maps to 452 segments: 347 shared + 30 vocal + 25 written + 50 Likert. Repeated text can reuse a translation; dynamic word counters and status messages use localized UI strings.

[Translation comparison](translation-comparison.html) lists every English segment, supplied translation, final wording and recorded adjustment. [Import notes](../translation_sources/import-notes.json) document alignment issues.

- French common file contains two alternatives for the procedures heading; only “Procédures et tâches” is shown. Its Likert file uses Windows-1252; it is decoded correctly to Unicode.
- Japanese files interleave English and Japanese; only Japanese is displayed. The humility/modesty translation (PVQ item 9) was placed beneath item 10’s English text. It is restored to item 9. The missing translation is item 10 (“Having a good time is important to them. They like to ‘spoil’ themselves.”); a supplemental translation is supplied and marked for native-speaker review. The initial deployment note incorrectly identified item 9 as missing; this mapping was corrected.
- Consent payment is aligned to the current English US$2.00, replacing the older US$3.48 in source files.
- General experience degree anchors and mental-effort anchors are kept separate. Recorded corrections remove construct-specific wording that would not fit all three general questions; Japanese effort wording is aligned with effort rather than concentration. Existing four-language corrections are retained.
- Recorder buttons, validation, placeholders, room entry and status/error messages absent from the supplied files were translated during implementation.

This is a content-completeness and implementation review, not an independent native-speaker certification. Demographic questions and categories follow the English source without country-specific redesign.

## Verification

- Full local HTTP flows for all 33 language/condition combinations on oTree 6.0.15.
- Exact dynamic question text, all 11 scenarios, 21 values items, 153 country choices, condition-specific experience stems and correct flow after experience.
- Screening/consent branches, invalid recording durations (including NaN), written/reflection minimum and maximum bounds.
- Saved language/condition codes, written responses, 11 Likert values, experience/values JSON and audio byte-for-byte export round-trips.
- Chrome mobile viewport at 390px for all 33 combinations, Arabic desktop at 1440px, synthetic microphones, pause/resume, playback, paste blocking, submission and Japanese client/server word-count parity across 458 text fixtures.
- Screenshots reviewed; no horizontal overflow or browser JavaScript errors. Physical iPhone/Android microphone testing was not performed.
- Existing English `interview/` files unchanged; separate preview sessions used for production checks.

The existing download/cleaning and transcription tools continue to handle all vocal languages. All-apps wide exports include both new-condition data and voice data. For this larger room setup, use session-scoped exports: `/api/export_wide?session_code=SESSION_CODE&format=csv_bom`. Session IDs are in the link directory. This avoids loading every historical session and all preallocated empty slots into the web dyno for one combined export. Custom `voice_i18n` export is audio-only. Do not use custom audio exports as the only backup of written/Likert answers.

## Maintenance

`survey_languages.py` is the shared registry. Config and room suffix for Brazilian Portuguese is `pt_br`; the stored BCP-47 language code is `pt-br`. The original four voice config names remain compatible with older sessions that lack `survey_condition`.

Run `python scripts/import_translations.py /path/to/translations`, `python scripts/build_translation_templates.py`, then `python scripts/audit_translations.py` to rebuild and verify content. Review explicit corrections in `voice_i18n/corrections.json`. Source imports fail on alignment changes instead of silently shifting text between questions.

Before this deployment, PostgreSQL backup `b004` completed at 2026-09-15 21:35:57 UTC (186.99 MB database; 120.27 MB backup). No database reset or record deletion is part of this work. Provisioning is idempotent and preserves any already-attached room session.

Final production verification: all 33 attached sessions have 2,000 slots. The English row count, assigned-condition count and stored audio byte lengths match the pre-deployment baseline exactly; the original four-language voice row count and stored audio byte lengths also match. All five pre-existing room-to-session assignments are unchanged. Live preview entry was verified for every combination; production checks stopped at the experimental task without uploading audio.

Japanese PVQ correction: release v50 (`c025afe`) restores the supplied humility wording to item 9 and supplies the missing pleasure wording for item 10. Before the correction, a read-only database check found zero `hv_10` responses in all three Japanese recruitment sessions (preview sessions excluded). Existing responses were not modified.
