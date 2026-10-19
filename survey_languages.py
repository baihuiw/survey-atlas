"""Language registry shared by settings and localized apps (no oTree imports)."""
LANGUAGES = {
    # English is the source language. Listing it here gives it the same
    # fixed-condition rooms as every translation; the original mixed-condition
    # room (survey_main, the `interview` app) is unaffected and still running.
    "en": "English",
    "es": "Español (Latinoamérica / México)", "ar": "العربية (مصر / الفصحى)",
    "ru": "Русский", "kk": "Қазақша", "pt-br": "Português (Brasil)",
    "cs": "Čeština", "fr": "Français", "id": "Bahasa Indonesia",
    "ja": "日本語", "tr": "Türkçe", "uk": "Українська",
}
