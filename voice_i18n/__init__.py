from otree.api import *
from datetime import datetime
import json
import math
from interview import C as EnglishConstants
from .localization import catalog, language_for, translate_context, text


class C(EnglishConstants):
    NAME_IN_URL = "voice_i18n"


class LocalizedPage(Page):
    def get_context_data(self, **context):
        return translate_context(self.player, super().get_context_data(**context))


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


def screened_out(player):
    """True once a participant has failed the bot check or declined consent."""
    if player.field_maybe_none("botcheck_passed") is False:
        return True
    if player.field_maybe_none("consent") == "No":
        return True
    return False


class BotCheck(LocalizedPage):
    form_model = "player"
    form_fields = ["botcheck_answer"]

    @staticmethod
    def before_next_page(player, timeout_happened):
        # Idempotent: once a participant has passed the bot check, going
        # back and re-submitting must not downgrade them. (And anyone who
        # failed is already on ScreenedOut and can't navigate back here.)
        if player.field_maybe_none("botcheck_passed"):
            return
        player.botcheck_passed = player.botcheck_answer == "Blue line"


class Consent(LocalizedPage):
    form_model = "player"
    form_fields = ["consent"]

    @staticmethod
    def is_displayed(player):
        # Skip if they already failed the bot check.
        return player.field_maybe_none("botcheck_passed") is not False

    @staticmethod
    def before_next_page(player, timeout_happened):
        # Idempotent: if a condition is already assigned (i.e. they have
        # navigated back here after consenting), don't re-randomize.
        if player.field_maybe_none("condition"):
            return
        if player.consent == "Yes":
            # This app is voice-only, independent of the English condition gate.
            # No population scan: historic audio is never loaded for assignment.
            player.condition = C.CONDITION_VOCAL



class ScreenedOut(LocalizedPage):
    """Terminal page shown to anyone who fails the bot check or declines consent."""

    @staticmethod
    def is_displayed(player):
        return screened_out(player)

    @staticmethod
    def vars_for_template(player):
        failed_bot = player.field_maybe_none("botcheck_passed") is False
        return dict(failed_bot=failed_bot)


class DilemmaInstructions(LocalizedPage):
    @staticmethod
    def is_displayed(player):
        return (not screened_out(player)) and player.condition in [
            C.CONDITION_VOCAL, C.CONDITION_WRITTEN
        ]

    @staticmethod
    def vars_for_template(player):
        return dict(
            condition=player.condition,
            prompt_parts=C.DILEMMA_PROMPT_PARTS,
            min_words=C.MIN_WRITTEN_WORDS,
            max_words=C.MAX_WRITTEN_WORDS,
            min_seconds=C.MIN_VOCAL_SECONDS,
            max_seconds=C.MAX_VOCAL_SECONDS,
        )


class DilemmaVocal(LocalizedPage):
    form_model = "player"
    form_fields = ["voice_answer", "voice_duration_seconds", "voice_mime"]

    @staticmethod
    def is_displayed(player):
        return (not screened_out(player)) and player.condition == C.CONDITION_VOCAL

    @staticmethod
    def vars_for_template(player):
        return dict(
            prompt_parts=C.DILEMMA_PROMPT_PARTS,
            min_seconds=C.MIN_VOCAL_SECONDS,
            max_seconds=C.MAX_VOCAL_SECONDS,
        )

    @staticmethod
    def error_message(player, values):
        if not (values.get("voice_answer") or "").strip():
            return text(player, "ui_record_required")
        try:
            duration = float(values.get("voice_duration_seconds") or 0)
        except (TypeError, ValueError):
            duration = 0
        if not math.isfinite(duration) or duration < C.MIN_VOCAL_SECONDS:
            return text(player, "ui_short_recording", duration=f"{duration:.0f}", minimum=C.MIN_VOCAL_SECONDS)
        if duration > C.MAX_VOCAL_SECONDS:
            return text(player, "ui_long_recording", duration=f"{duration:.0f}", maximum=C.MAX_VOCAL_SECONDS, minutes=C.MAX_VOCAL_SECONDS // 60)

    @staticmethod
    def before_next_page(player, timeout_happened):
        voice_resp = (player.voice_answer or "").strip()
        player.dilemma_input_mode = "voice"
        player.dilemma_time_submitted = datetime.utcnow().isoformat()

        if voice_resp:
            try:
                audio_list = json.loads(player.audio_json or "[]")
            except json.JSONDecodeError:
                audio_list = []
            audio_list.append({
                "mime_type": (player.voice_mime or "audio/webm"),
                "base64_data": voice_resp,
            })
            player.audio_json = json.dumps(audio_list)

            # Release the upload field now that the recording is safely in
            # audio_json. voice_answer is only ever a transport buffer — the
            # validator reads the submitted value, and every export reads
            # audio_json — so keeping it meant carrying a second copy of a
            # multi-megabyte base64 blob in both the row and in memory on
            # every subsequent load of this player. Dropping it roughly
            # halves per-participant memory and database growth, which is
            # what pushed the dyno past its limit.
            player.voice_answer = ""


def _word_count(text):
    return len([w for w in (text or "").split() if w.strip()])


class ExperienceSurvey(LocalizedPage):
    form_model = "player"
    form_fields = ["exp_1", "exp_2", "exp_3", "exp_4", "exp_open"]

    @staticmethod
    def is_displayed(player):
        return not screened_out(player)

    @staticmethod
    def vars_for_template(player):
        comfort = C.EXPERIENCE_COMFORT_PHRASE.get(player.condition, "your response")
        effort = C.EXPERIENCE_EFFORT_PHRASE.get(player.condition, "give your response")
        # Plural "questions" for the likert condition (11 scenarios),
        # singular for vocal/written (one prompt).
        prev_q = (
            "previous moral dilemma questions"
            if player.condition == C.CONDITION_LIKERT
            else "previous moral dilemma question"
        )

        def scale_of(labels):
            return [{"value": i + 1, "label": lb} for i, lb in enumerate(labels)]

        std_scale = scale_of(C.EXPERIENCE_SCALE)
        effort_scale = scale_of(C.EXPERIENCE_EFFORT_SCALE)

        # (text, scale) per question — the mental-effort item gets its own
        # effort-worded anchors.
        items = [
            (f"How easy was it to express your moral views in the {prev_q}?", std_scale),
            ("How much did you feel you were able to convey your moral reasoning?", std_scale),
            (f"How comfortable were you with {comfort}?", std_scale),
            (f"How much mental effort did it take to {effort}?", effort_scale),
        ]
        questions = [
            {"index": i + 1, "field_name": f"exp_{i + 1}", "text": t, "scale": sc}
            for i, (t, sc) in enumerate(items)
        ]
        return dict(questions=questions)

    @staticmethod
    def before_next_page(player, timeout_happened):
        result = {}
        for i in range(1, 5):
            val = getattr(player, f"exp_{i}", None)
            if val is not None:
                result[f"exp_{i}"] = val
        player.experience_json = json.dumps(result)


class Reflection(LocalizedPage):
    """Vocal & written participants reflect on the dilemma THEY described.

    Asks the "what do you think was the right decision?" question that was
    deliberately dropped from the initial prompt, now posed *after* the
    experience survey. Free-text answer up to MAX_REFLECTION_WORDS.
    """

    form_model = "player"
    form_fields = ["reflection_text"]

    @staticmethod
    def is_displayed(player):
        return (not screened_out(player)) and player.condition in [
            C.CONDITION_VOCAL, C.CONDITION_WRITTEN
        ]

    @staticmethod
    def vars_for_template(player):
        return dict(
            prompt=C.REFLECTION_PROMPT,
            max_words=C.MAX_REFLECTION_WORDS,
        )

    @staticmethod
    def error_message(player, values):
        response = (values.get("reflection_text") or "").strip()
        if not response:
            return text(player, "ui_response_required")
        count = _word_count(response)
        if count > C.MAX_REFLECTION_WORDS:
            return text(player, "ui_too_many_words", maximum=C.MAX_REFLECTION_WORDS, count=count)



class HumanValues(LocalizedPage):
    form_model = "player"
    form_fields = [f"hv_{i}" for i in range(1, C.NUM_HUMAN_VALUES + 1)]

    @staticmethod
    def is_displayed(player):
        return not screened_out(player)

    @staticmethod
    def vars_for_template(player):
        items = [
            {"index": i + 1, "field_name": f"hv_{i + 1}", "text": text}
            for i, text in enumerate(C.HUMAN_VALUES_ITEMS)
        ]
        scale = [
            {"value": i + 1, "label": label}
            for i, label in enumerate(C.HUMAN_VALUES_SCALE)
        ]
        return dict(
            items=items,
            scale=scale,
            instruction=C.HUMAN_VALUES_INSTRUCTION,
        )

    @staticmethod
    def before_next_page(player, timeout_happened):
        result = {}
        for i in range(1, C.NUM_HUMAN_VALUES + 1):
            val = getattr(player, f"hv_{i}", None)
            if val is not None:
                result[f"hv_{i}"] = val
        player.human_values_json = json.dumps(result)


class Demographics(LocalizedPage):
    form_model = "player"
    form_fields = [
        "gender", "gender_other", "age",
        "race", "race_other_text", "ethnic_cultural_background",
        "pop_size", "which_rel", "which_rel_other",
        "religiosity_1", "religiosity_2", "degree", "degree_other",
        "politics", "income", "social_class", "country",
        "botcatch_cafewall", "recs",
    ]

    @staticmethod
    def is_displayed(player):
        return not screened_out(player)

    @staticmethod
    def vars_for_template(player):
        return dict(countries=C.COUNTRIES)


class ThankYou(LocalizedPage):
    @staticmethod
    def is_displayed(player):
        return not screened_out(player)

    @staticmethod
    def vars_for_template(player):
        # Recruitment-platform completion link. Only participants who
        # actually finish reach this page (screened-out participants land on
        # ScreenedOut instead and are deliberately not credited).
        return dict(
            completion_url=player.session.config.get("completion_url", "")
        )


def creating_session(subsession):
    for player in subsession.get_players():
        player.survey_language = language_for(player)


def custom_export(players):
    """Audio-only export; same flat audio columns as the original interview app."""
    yield ["session_code", "participant_code", "condition", "survey_language",
           "voice_duration_seconds", "mime_type", "base64_data"]
    for player in players:
        if player.field_maybe_none("condition") != C.CONDITION_VOCAL:
            continue
        for entry in json.loads(player.audio_json or "[]"):
            yield [player.session.code, player.participant.code, player.condition,
                   player.survey_language, player.voice_duration_seconds,
                   entry.get("mime_type", "audio/webm"), entry.get("base64_data", "")]


page_sequence = [BotCheck, Consent, DilemmaInstructions, DilemmaVocal,
                 ExperienceSurvey, Reflection, HumanValues, Demographics,
                 ThankYou, ScreenedOut]
