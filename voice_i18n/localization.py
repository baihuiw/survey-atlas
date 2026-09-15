"""Per-session translations. Answer codes are always the original English codes.

Catalogs cNNN/vNNN correspond to the numbered, nonempty lines of the supplied
shared/voice files. UI strings were absent from that static-text extraction.
Never change global locale state: different language rooms run concurrently.
"""
import json
from functools import lru_cache
from pathlib import Path

from survey_languages import LANGUAGES

ROOT = Path(__file__).parent


@lru_cache(maxsize=16)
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
        raise ValueError("Unsupported survey language")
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
    condition = player.field_maybe_none("condition") or "vocal"
    prefix = "w" if condition == "written" else "v"
    if "prompt_parts" in context:
        context["prompt_parts"] = [t[f"{prefix}{i:03}"] for i in range(4, 8)]
    if "condition" in context:
        context["condition_instruction"] = t[prefix + "008"]
    if "prompt" in context:
        context["prompt"] = t["w019" if condition == "written" else "v024"]
    if "questions" in context:
        keys = {
            "vocal": ["v027", "c051", "v028", "v029"],
            "written": ["w022", "c051", "w023", "w024"],
            "likert": ["l047", "c051", "l048", "l049"],
        }[condition]
        for index, question in enumerate(context["questions"]):
            question["text"] = t[keys[index]]
            question["scale"] = scale(t, 59 if index == 3 else 52, 7)
    if "scenarios" in context:
        # One judgment item has no setup paragraph; all 11 retain their English order.
        indices = [(3,4,5,6),(7,8,9,10),(None,11,12,13),(14,15,16,17),
                   (18,19,20,21),(22,23,24,25),(26,27,28,29),(30,31,32,33),
                   (34,35,36,37),(38,39,40,41),(42,43,44,45)]
        for scenario, parts in zip(context["scenarios"], indices):
            for field, index in zip(["setup", "question", "pole_low", "pole_high"], parts):
                scenario[field] = t[f"l{index:03}"] if index is not None else ""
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
