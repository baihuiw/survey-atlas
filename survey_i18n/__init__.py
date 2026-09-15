"""Fixed-condition written/Likert surveys. Separate tables preserve deployed voice sessions."""
from otree.api import *
from datetime import datetime
import json
from voice_i18n import C as VoiceConstants, LocalizedPage, screened_out
from voice_i18n import (
    BotCheck as VoiceBotCheck, ScreenedOut as VoiceScreenedOut,
    DilemmaInstructions as VoiceInstructions, ExperienceSurvey as VoiceExperience,
    Reflection as VoiceReflection, HumanValues as VoiceValues,
    Demographics as VoiceDemographics, ThankYou as VoiceThankYou,
)
from voice_i18n.localization import language_for, text
from voice_i18n.word_count import word_count

class C(VoiceConstants):
    NAME_IN_URL = "survey_i18n"

class Subsession(BaseSubsession):
    pass

class Group(BaseGroup):
    pass

class Player(BasePlayer):
    condition = models.StringField()
    survey_language = models.StringField()

    # ── Screening: optical-illusion bot check (Müller-Lyer) ──
    botcheck_answer = models.StringField(
        choices=["Blue line", "Red line", "None (they are the same size)"],
        widget=widgets.RadioSelect,
    )
    botcheck_passed = models.BooleanField(initial=False)

    # ── Consent ──
    consent = models.StringField(
        choices=["Yes", "No"],
        widget=widgets.RadioSelect,
    )

    # ── Moral dilemma response (vocal / written) ──
    dilemma_text = models.LongStringField(blank=True, label="")
    voice_answer = models.LongStringField(blank=True)
    voice_duration_seconds = models.FloatField(blank=True, initial=0)
    # MediaRecorder MIME type the browser actually recorded with — varies
    # by browser (Chrome/Firefox: audio/webm, iOS Safari: audio/mp4).
    voice_mime = models.StringField(blank=True)
    audio_json = models.LongStringField(initial="[]")
    dilemma_input_mode = models.StringField(blank=True)
    dilemma_time_started = models.StringField(blank=True)
    dilemma_time_submitted = models.StringField(blank=True)

    likert_condition_json = models.LongStringField(initial="{}")
    experience_json = models.LongStringField(initial="{}")
    human_values_json = models.LongStringField(initial="{}")

    # Vocal/written participants' reflection on their own dilemma. Shown
    # on a new page after Experience. blank=True lets Reflection.error_message
    # produce a friendlier "Please write a response..." message than oTree's
    # generic required-field error.
    reflection_text = models.LongStringField(blank=True, label="")

    likert_c_1 = models.IntegerField(blank=True, choices=range(1, 8))
    likert_c_2 = models.IntegerField(blank=True, choices=range(1, 8))
    likert_c_3 = models.IntegerField(blank=True, choices=range(1, 8))
    likert_c_4 = models.IntegerField(blank=True, choices=range(1, 8))
    likert_c_5 = models.IntegerField(blank=True, choices=range(1, 8))
    likert_c_6 = models.IntegerField(blank=True, choices=range(1, 8))
    likert_c_7 = models.IntegerField(blank=True, choices=range(1, 8))
    likert_c_8 = models.IntegerField(blank=True, choices=range(1, 8))
    likert_c_9 = models.IntegerField(blank=True, choices=range(1, 8))
    likert_c_10 = models.IntegerField(blank=True, choices=range(1, 8))
    likert_c_11 = models.IntegerField(blank=True, choices=range(1, 8))


    exp_1 = models.IntegerField(blank=True, choices=range(1, 8))
    exp_2 = models.IntegerField(blank=True, choices=range(1, 8))
    exp_3 = models.IntegerField(blank=True, choices=range(1, 8))
    exp_4 = models.IntegerField(blank=True, choices=range(1, 8))
    exp_open = models.LongStringField(blank=True, label="")

    # ── ESS Human Values Scale (PVQ-21): 1 = very much like me … 6 = not at all ──
    hv_1 = models.IntegerField(choices=range(1, 7))
    hv_2 = models.IntegerField(choices=range(1, 7))
    hv_3 = models.IntegerField(choices=range(1, 7))
    hv_4 = models.IntegerField(choices=range(1, 7))
    hv_5 = models.IntegerField(choices=range(1, 7))
    hv_6 = models.IntegerField(choices=range(1, 7))
    hv_7 = models.IntegerField(choices=range(1, 7))
    hv_8 = models.IntegerField(choices=range(1, 7))
    hv_9 = models.IntegerField(choices=range(1, 7))
    hv_10 = models.IntegerField(choices=range(1, 7))
    hv_11 = models.IntegerField(choices=range(1, 7))
    hv_12 = models.IntegerField(choices=range(1, 7))
    hv_13 = models.IntegerField(choices=range(1, 7))
    hv_14 = models.IntegerField(choices=range(1, 7))
    hv_15 = models.IntegerField(choices=range(1, 7))
    hv_16 = models.IntegerField(choices=range(1, 7))
    hv_17 = models.IntegerField(choices=range(1, 7))
    hv_18 = models.IntegerField(choices=range(1, 7))
    hv_19 = models.IntegerField(choices=range(1, 7))
    hv_20 = models.IntegerField(choices=range(1, 7))
    hv_21 = models.IntegerField(choices=range(1, 7))

    # ── Demographics (ported from the OSU "Survey on Moral Beliefs") ──
    gender = models.StringField(
        label="What is your gender?",
        choices=[
            "Man", "Woman", "Non-binary",
            "Other gender not specified here", "Prefer not to answer",
        ],
        widget=widgets.RadioSelect,
    )
    gender_other = models.StringField(blank=True, label="")

    age = models.IntegerField(label="What is your age?", min=18, max=120)

    # Multi-select ethnicity, stored as a JSON list of selected labels.
    # Options follow the U.S. Census race & Hispanic-origin categories
    # (combined into one question for survey simplicity); MENA included per
    # 2024 OMB guidance.
    race = models.LongStringField(blank=True, label="")
    race_other_text = models.StringField(blank=True, label="")

    # Open-ended follow-up, paired with the multi-select race question.
    ethnic_cultural_background = models.LongStringField(blank=True, label="")

    pop_size = models.StringField(
        label="What is the population size of your current town, or city?",
        choices=[
            "Under 1,000",
            "1,000 to 9,999",
            "10,000 to 49,999",
            "50,000 to 99,999",
            "100,000 to 249,999",
            "250,000 to 499,999",
            "500,000 to 999,999",
            "1 million to 4,999,999",
            "5 million or more",
            "Prefer not to answer",
        ],
        widget=widgets.RadioSelect,
    )

    which_rel = models.StringField(
        label="What is your religious orientation?",
        choices=[
            "Agnostic", "Atheist", "Baha'i", "Buddhist", "Catholic",
            "Christian (non-denominational)", "Eastern Orthodox", "Hindu",
            "Jewish", "Muslim", "Protestant", "Sikh",
            "Spiritual or folk religion", "Other religion", "Prefer not to answer",
        ],
        widget=widgets.RadioSelect,
    )
    which_rel_other = models.StringField(blank=True, label="")

    religiosity_1 = models.IntegerField(
        label="How important is religion in your life?",
        choices=[1, 2, 3, 4, 5, 6, 7, 9999],
    )
    religiosity_2 = models.IntegerField(
        label="How important are religious beliefs to your identity?",
        choices=[1, 2, 3, 4, 5, 6, 7, 9999],
    )

    degree = models.StringField(
        label="What is the highest level of education you have completed?",
        choices=[
            "Less than primary school",
            "Primary school",
            "Some high school",
            "High school diploma or equivalency (GED)",
            "Associate degree (junior college)",
            "Bachelor's degree",
            "Master's degree",
            "Doctorate",
            "Professional (MD, JD, DDS, etc.)",
            "Other",
            "None of the above",
            "Prefer not to answer",
        ],
        widget=widgets.RadioSelect,
    )
    degree_other = models.StringField(blank=True, label="")

    politics = models.IntegerField(
        label="Where would you classify yourself on the political spectrum?",
        choices=[1, 2, 3, 4, 5, 6, 7, 8, 9, 9999],
    )
    income = models.IntegerField(
        label="On a scale from 1 to 10, where 1 indicates the lowest income group and 10 the highest income group in your country, in which group would you place your household?",
        choices=[1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 9999],
    )
    social_class = models.IntegerField(
        label="People sometimes describe themselves as belonging to the working class, the middle class, or the upper or lower class. Which would you describe yourself as belonging to?",
        choices=[1, 2, 3, 4, 5, 9999],
    )

    country = models.StringField(
        label="What country do you live in?",
        choices=C.COUNTRIES,
    )

    # Second optical-illusion bot check (café-wall) embedded in demographics.
    botcatch_cafewall = models.StringField(
        choices=["Straight / horizontal", "Slanted / diagonal"],
        widget=widgets.RadioSelect,
    )

    # Open feedback box (final "anything unclear / recommendations?" question).
    recs = models.LongStringField(blank=True, label="")


class Consent(LocalizedPage):
    template_name = "voice_i18n/Consent.html"
    form_model = "player"
    form_fields = ["consent"]

    @staticmethod
    def is_displayed(player):
        return player.field_maybe_none("botcheck_passed") is not False

    @staticmethod
    def before_next_page(player, timeout_happened):
        if player.consent == "Yes" and not player.field_maybe_none("condition"):
            condition = player.session.config["survey_condition"]
            if condition not in (C.CONDITION_WRITTEN, C.CONDITION_LIKERT):
                raise ValueError("This app requires a written or likert session condition")
            player.condition = condition

class DilemmaWritten(LocalizedPage):
    template_name = "voice_i18n/DilemmaWritten.html"
    form_model = "player"
    form_fields = ["dilemma_text"]

    @staticmethod
    def is_displayed(player):
        return (not screened_out(player)) and player.condition == C.CONDITION_WRITTEN

    @staticmethod
    def vars_for_template(player):
        return dict(
            prompt_parts=C.DILEMMA_PROMPT_PARTS,
            min_words=C.MIN_WRITTEN_WORDS,
            max_words=C.MAX_WRITTEN_WORDS,
        )

    @staticmethod
    def error_message(player, values):
        words = word_count(values.get("dilemma_text", ""), language_for(player))
        if words < C.MIN_WRITTEN_WORDS:
            return text(player, "ui_too_few_words", minimum=C.MIN_WRITTEN_WORDS, count=words)
        if words > C.MAX_WRITTEN_WORDS:
            return text(player, "ui_too_many_words", maximum=C.MAX_WRITTEN_WORDS, count=words)

    @staticmethod
    def before_next_page(player, timeout_happened):
        player.dilemma_input_mode = "text"
        player.dilemma_time_submitted = datetime.utcnow().isoformat()


class DilemmaLikert(LocalizedPage):
    template_name = "voice_i18n/DilemmaLikert.html"
    form_model = "player"
    form_fields = [
        "likert_c_1", "likert_c_2", "likert_c_3", "likert_c_4",
        "likert_c_5", "likert_c_6", "likert_c_7", "likert_c_8",
        "likert_c_9", "likert_c_10", "likert_c_11",
    ]

    @staticmethod
    def is_displayed(player):
        return (not screened_out(player)) and player.condition == C.CONDITION_LIKERT

    @staticmethod
    def vars_for_template(player):
        scenarios = []
        for i, d in enumerate(C.DILEMMA_SCENARIOS):
            scenarios.append({
                "index": i + 1,
                "field_name": f"likert_c_{i + 1}",
                "setup": d["setup"],
                "question": d["question"],
                "pole_low": d["pole_low"],
                "pole_high": d["pole_high"],
            })
        return dict(scenarios=scenarios)

    @staticmethod
    def before_next_page(player, timeout_happened):
        result = {}
        for i, d in enumerate(C.DILEMMA_SCENARIOS):
            val = getattr(player, f"likert_c_{i + 1}", None)
            if val is not None:
                result[d["id"]] = val
        player.likert_condition_json = json.dumps(result)
        player.dilemma_input_mode = "likert"


class BotCheck(VoiceBotCheck):
    template_name = "voice_i18n/BotCheck.html"

class ScreenedOut(VoiceScreenedOut):
    template_name = "voice_i18n/ScreenedOut.html"

class DilemmaInstructions(VoiceInstructions):
    template_name = "voice_i18n/DilemmaInstructions.html"

class ExperienceSurvey(VoiceExperience):
    template_name = "voice_i18n/ExperienceSurvey.html"

class Reflection(VoiceReflection):
    template_name = "voice_i18n/Reflection.html"

class HumanValues(VoiceValues):
    template_name = "voice_i18n/HumanValues.html"

class Demographics(VoiceDemographics):
    template_name = "voice_i18n/Demographics.html"

class ThankYou(VoiceThankYou):
    template_name = "voice_i18n/ThankYou.html"

def creating_session(subsession):
    if subsession.session.config.get("survey_condition") not in ("written", "likert"):
        raise ValueError("Choose a fixed written or likert condition")
    for player in subsession.get_players():
        player.survey_language = language_for(player)

page_sequence = [BotCheck, Consent, DilemmaInstructions, DilemmaWritten,
                 DilemmaLikert, ExperienceSurvey, Reflection, HumanValues,
                 Demographics, ThankYou, ScreenedOut]
