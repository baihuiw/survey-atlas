"""Per-session translations. Answer codes are always the original English codes.

Catalogs cNNN/vNNN correspond to the numbered, nonempty lines of the supplied
shared/voice files. UI strings were absent from that static-text extraction.
Never change global locale state: different language rooms run concurrently.
"""
import json
from functools import lru_cache
from pathlib import Path

LANGUAGES = {"es": "Español", "ar": "العربية", "ru": "Русский", "kk": "Қазақша"}
ROOT = Path(__file__).parent


@lru_cache(maxsize=5)
def catalog(language):
    if language not in (*LANGUAGES, "en"):
        raise ValueError("Unsupported voice survey language")
    result = json.loads((ROOT / "locales" / (language + ".json")).read_text(encoding="utf-8"))
    additions = json.loads((ROOT / "ui.json").read_text(encoding="utf-8"))
    result.update(additions[language])
    corrections = json.loads((ROOT / "corrections.json").read_text(encoding="utf-8"))
    for correction in corrections:
        if correction["language"] == language:
            result[correction["key"]] = correction["text"]
    return result


def language_for(player):
    language = player.field_maybe_none("survey_language") or player.session.config["survey_language"]
    if language not in LANGUAGES:
        raise ValueError("A translated room must use es, ar, ru, or kk")
    return language


def text(player, key, **kwargs):
    value = catalog(language_for(player))[key]
    return value.format(**kwargs) if kwargs else value


def scale(t, start, length):
    return [{"value": i + 1, "label": t[f"c{start + i:03}"]} for i in range(length)]


def translate_context(player, context):
    """Localize the dynamic survey content as well as the static templates."""
    language = language_for(player)
    t = catalog(language)
    ui_json = json.dumps({key: value for key, value in t.items() if key.startswith("ui_")}, ensure_ascii=False)
    ui_json = ui_json.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    context.update(t=t, ui_json=ui_json, survey_language=language, survey_direction="rtl" if language == "ar" else "ltr")
    if "prompt_parts" in context:
        context["prompt_parts"] = [t[f"v{i:03}"] for i in range(4, 8)]
    if "prompt" in context:
        context["prompt"] = t["v024"]
    if "questions" in context:
        keys = ["v027", "c051", "v028", "v029"]
        for index, question in enumerate(context["questions"]):
            question["text"] = t[keys[index]]
            question["scale"] = scale(t, 59 if index == 3 else 52, 7)
    if "items" in context:
        for i, item in enumerate(context["items"]):
            item["text"] = t[f"c{75 + i:03}"]
        context["instruction"] = t["c068"]
        context["scale"] = scale(t, 69, 6)
    if "countries" in context:
        en = catalog("en")
        lookup = {en[key]: t[key] for key in en if key.startswith("c")}
        context["countries"] = [{"value": country, "label": lookup[country]} for country in context["countries"]]
    return context
