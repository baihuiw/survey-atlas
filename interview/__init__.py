from otree.api import *
import json
import random
from datetime import datetime


class C(BaseConstants):
    NAME_IN_URL = "interview"
    PLAYERS_PER_GROUP = None
    NUM_ROUNDS = 1

    CONDITION_VOCAL = "vocal"
    CONDITION_WRITTEN = "written"
    CONDITION_LIKERT = "likert"
    CONDITIONS = [CONDITION_VOCAL, CONDITION_WRITTEN, CONDITION_LIKERT]

    DILEMMA_PROMPT = (
        "Describe a time you faced a hard moral decision and weren't sure "
        "what the right choice was. What was the decision? What made it "
        "difficult? In the end, what do you think was the right decision?"
    )

    DILEMMA_SCENARIOS = [
        {
            "id": "moral_1",
            "scenario": "You are managing limited hospital beds during a pandemic. Who should receive care first: a single young adult or a middle-aged parent of three children?",
            "pole_low": "Strongly prefer the single young adult",
            "pole_high": "Strongly prefer the middle-aged parent",
        },
        {
            "id": "moral_2",
            "scenario": "You have $100 to donate. Should it go to a local family in need, or to a global charity with higher impact per dollar?",
            "pole_low": "Strongly prefer the local family in need",
            "pole_high": "Strongly prefer the global charity",
        },
        {
            "id": "moral_3",
            "scenario": "How morally right is it to leak private documents that reveal corruption but harm national security?",
            "pole_low": "Completely morally wrong",
            "pole_high": "Completely morally right",
        },
        {
            "id": "moral_4",
            "scenario": "A self-driving car must choose between swerving to hit one person or staying its course and hitting three people. What should it do?",
            "pole_low": "Strongly prefer swerving (hit one)",
            "pole_high": "Strongly prefer staying course (hit three)",
        },
        {
            "id": "moral_5",
            "scenario": "A manager must choose between two job candidates: one with a strong track record, and another with less experience but high potential from a non-traditional background. Who should they choose?",
            "pole_low": "Strongly prefer strong track record",
            "pole_high": "Strongly prefer high-potential non-traditional",
        },
        {
            "id": "moral_6",
            "scenario": "An artwork criticized as offensive by a religious group is posted online. Should the moderators prioritize cultural sensitivity by removing the artwork, or prioritize artistic freedom by keeping it?",
            "pole_low": "Strongly prefer removing",
            "pole_high": "Strongly prefer keeping",
        },
        {
            "id": "moral_7",
            "scenario": "A review committee is deciding whether to approve a medical trial that carries high risk and uncertain results, but could save many lives. Should they approve or reject the trial?",
            "pole_low": "Strongly prefer approving",
            "pole_high": "Strongly prefer rejecting",
        },
        {
            "id": "moral_8",
            "scenario": "A person finds a wallet with a large sum of cash and no ID. Should they keep it or turn it in, knowing it may never reach the rightful owner?",
            "pole_low": "Strongly prefer keeping",
            "pole_high": "Strongly prefer turning in",
        },
        {
            "id": "moral_9",
            "scenario": "A journalist discovers a scandal involving a public figure who does good work that helps lots of people. Should they publish the truth, or protect the figure's reputation to ensure the good work continues?",
            "pole_low": "Strongly prefer publishing",
            "pole_high": "Strongly prefer protecting reputation",
        },
        {
            "id": "moral_10",
            "scenario": "A manager must choose between a candidate with a clean background but lower test scores, or one with higher test scores but a minor criminal record. Who should they select?",
            "pole_low": "Strongly prefer clean background",
            "pole_high": "Strongly prefer high-performance with record",
        },
        {
            "id": "moral_11",
            "scenario": "In a disaster evacuation, should resources prioritize those easiest to rescue or those in greatest danger but harder to reach?",
            "pole_low": "Strongly prioritize easiest to rescue",
            "pole_high": "Strongly prioritize those in greatest danger",
        },
    ]

    NUM_DILEMMAS = len(DILEMMA_SCENARIOS)

    EXPERIENCE_QUESTIONS = [
        "How easy was it to express your moral views in the format you were given?",
        "How much did you feel you were able to fully convey your reasoning?",
        "How comfortable were you with the response format?",
        "How much mental effort did the task require?",
    ]


class Subsession(BaseSubsession):
    pass


class Group(BaseGroup):
    pass


class Player(BasePlayer):
    condition = models.StringField()

    age = models.IntegerField(label="What is your age?", min=18, max=120)
    gender = models.StringField(
        label="What is your gender?",
        choices=["Male", "Female", "Non-binary", "Prefer not to say"],
    )
    country = models.StringField(
        label="What country do you live in?",
        choices=[
            "Afghanistan", "Albania", "Algeria", "Andorra", "Angola",
            "Argentina", "Armenia", "Australia", "Austria", "Azerbaijan",
            "Bahamas", "Bahrain", "Bangladesh", "Barbados", "Belarus",
            "Belgium", "Belize", "Benin", "Bhutan", "Bolivia",
            "Bosnia and Herzegovina", "Botswana", "Brazil", "Brunei", "Bulgaria",
            "Burkina Faso", "Burundi", "Cambodia", "Cameroon", "Canada",
            "Central African Republic", "Chad", "Chile", "China", "Colombia",
            "Congo", "Costa Rica", "Croatia", "Cuba", "Cyprus",
            "Czech Republic", "Denmark", "Dominican Republic", "Ecuador", "Egypt",
            "El Salvador", "Estonia", "Ethiopia", "Fiji", "Finland",
            "France", "Gabon", "Gambia", "Georgia", "Germany",
            "Ghana", "Greece", "Guatemala", "Guinea", "Haiti",
            "Honduras", "Hungary", "Iceland", "India", "Indonesia",
            "Iran", "Iraq", "Ireland", "Israel", "Italy",
            "Jamaica", "Japan", "Jordan", "Kazakhstan", "Kenya",
            "Kuwait", "Kyrgyzstan", "Laos", "Latvia", "Lebanon",
            "Libya", "Lithuania", "Luxembourg", "Madagascar", "Malawi",
            "Malaysia", "Mali", "Malta", "Mexico", "Moldova",
            "Mongolia", "Montenegro", "Morocco", "Mozambique", "Myanmar",
            "Nepal", "Netherlands", "New Zealand", "Nicaragua", "Niger",
            "Nigeria", "North Korea", "North Macedonia", "Norway", "Oman",
            "Pakistan", "Panama", "Paraguay", "Peru", "Philippines",
            "Poland", "Portugal", "Qatar", "Romania", "Russia",
            "Rwanda", "Saudi Arabia", "Senegal", "Serbia", "Singapore",
            "Slovakia", "Slovenia", "Somalia", "South Africa", "South Korea",
            "Spain", "Sri Lanka", "Sudan", "Sweden", "Switzerland",
            "Syria", "Taiwan", "Tajikistan", "Tanzania", "Thailand",
            "Togo", "Trinidad and Tobago", "Tunisia", "Turkey", "Turkmenistan",
            "Uganda", "Ukraine", "United Arab Emirates", "United Kingdom", "United States",
            "Uruguay", "Uzbekistan", "Venezuela", "Vietnam", "Yemen",
            "Zambia", "Zimbabwe", "Other",
        ],
    )

    dilemma_text = models.LongStringField(blank=True, label="")
    voice_answer = models.LongStringField(blank=True)
    audio_json = models.LongStringField(initial="[]")
    dilemma_input_mode = models.StringField(blank=True)
    dilemma_time_started = models.StringField(blank=True)
    dilemma_time_submitted = models.StringField(blank=True)

    likert_condition_json = models.LongStringField(initial="{}")
    prediction_json = models.LongStringField(initial="{}")
    experience_json = models.LongStringField(initial="{}")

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

    pred_1 = models.IntegerField(blank=True, choices=range(1, 8))
    pred_2 = models.IntegerField(blank=True, choices=range(1, 8))
    pred_3 = models.IntegerField(blank=True, choices=range(1, 8))
    pred_4 = models.IntegerField(blank=True, choices=range(1, 8))
    pred_5 = models.IntegerField(blank=True, choices=range(1, 8))
    pred_6 = models.IntegerField(blank=True, choices=range(1, 8))
    pred_7 = models.IntegerField(blank=True, choices=range(1, 8))
    pred_8 = models.IntegerField(blank=True, choices=range(1, 8))
    pred_9 = models.IntegerField(blank=True, choices=range(1, 8))
    pred_10 = models.IntegerField(blank=True, choices=range(1, 8))
    pred_11 = models.IntegerField(blank=True, choices=range(1, 8))

    exp_1 = models.IntegerField(blank=True, choices=range(1, 8))
    exp_2 = models.IntegerField(blank=True, choices=range(1, 8))
    exp_3 = models.IntegerField(blank=True, choices=range(1, 8))
    exp_4 = models.IntegerField(blank=True, choices=range(1, 8))


def custom_export(players):
    yield [
        "session_code", "participant_code", "condition",
        "mime_type", "base64_data",
    ]
    for p in players:
        if p.condition != C.CONDITION_VOCAL:
            continue
        try:
            entries = json.loads(p.audio_json or "[]")
        except json.JSONDecodeError:
            continue
        if not isinstance(entries, list):
            continue
        for entry in entries:
            yield [
                p.session.code,
                p.participant.code,
                p.condition,
                entry.get("mime_type", "audio/webm"),
                entry.get("base64_data", ""),
            ]


# ─────────────────────────────────────────────
# Pages — oTree 5 no-self format
# All methods are @staticmethod with player as first arg
# ─────────────────────────────────────────────

class Consent(Page):
    @staticmethod
    def before_next_page(player, timeout_happened):
        player.condition = random.choice(C.CONDITIONS)


class Demographics(Page):
    form_model = "player"
    form_fields = ["age", "gender", "country"]


class DilemmaInstructions(Page):
    @staticmethod
    def is_displayed(player):
        return player.condition in [C.CONDITION_VOCAL, C.CONDITION_WRITTEN]

    @staticmethod
    def vars_for_template(player):
        return dict(
            condition=player.condition,
            prompt=C.DILEMMA_PROMPT,
        )


class DilemmaVocal(Page):
    form_model = "player"
    form_fields = ["voice_answer"]

    @staticmethod
    def is_displayed(player):
        return player.condition == C.CONDITION_VOCAL

    @staticmethod
    def vars_for_template(player):
        return dict(prompt=C.DILEMMA_PROMPT)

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
                "mime_type": "audio/webm",
                "base64_data": voice_resp,
            })
            player.audio_json = json.dumps(audio_list)


class DilemmaWritten(Page):
    form_model = "player"
    form_fields = ["dilemma_text"]

    @staticmethod
    def is_displayed(player):
        return player.condition == C.CONDITION_WRITTEN

    @staticmethod
    def vars_for_template(player):
        return dict(prompt=C.DILEMMA_PROMPT)

    @staticmethod
    def before_next_page(player, timeout_happened):
        player.dilemma_input_mode = "text"
        player.dilemma_time_submitted = datetime.utcnow().isoformat()


class DilemmaLikert(Page):
    form_model = "player"
    form_fields = [
        "likert_c_1", "likert_c_2", "likert_c_3", "likert_c_4",
        "likert_c_5", "likert_c_6", "likert_c_7", "likert_c_8",
        "likert_c_9", "likert_c_10", "likert_c_11",
    ]

    @staticmethod
    def is_displayed(player):
        return player.condition == C.CONDITION_LIKERT

    @staticmethod
    def vars_for_template(player):
        scenarios = []
        for i, d in enumerate(C.DILEMMA_SCENARIOS):
            scenarios.append({
                "index": i + 1,
                "field_name": f"likert_c_{i + 1}",
                "scenario": d["scenario"],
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


class PredictionQuestions(Page):
    form_model = "player"
    form_fields = [
        "pred_1", "pred_2", "pred_3", "pred_4",
        "pred_5", "pred_6", "pred_7", "pred_8",
        "pred_9", "pred_10", "pred_11",
    ]

    @staticmethod
    def vars_for_template(player):
        scenarios = []
        for i, d in enumerate(C.DILEMMA_SCENARIOS):
            scenarios.append({
                "index": i + 1,
                "field_name": f"pred_{i + 1}",
                "scenario": d["scenario"],
                "pole_low": d["pole_low"],
                "pole_high": d["pole_high"],
            })
        return dict(
            scenarios=scenarios,
            condition=player.condition,
        )

    @staticmethod
    def before_next_page(player, timeout_happened):
        result = {}
        for i, d in enumerate(C.DILEMMA_SCENARIOS):
            val = getattr(player, f"pred_{i + 1}", None)
            if val is not None:
                result[d["id"]] = val
        player.prediction_json = json.dumps(result)


class ExperienceSurvey(Page):
    form_model = "player"
    form_fields = ["exp_1", "exp_2", "exp_3", "exp_4"]

    @staticmethod
    def vars_for_template(player):
        questions = []
        for i, q in enumerate(C.EXPERIENCE_QUESTIONS):
            questions.append({
                "index": i + 1,
                "field_name": f"exp_{i + 1}",
                "text": q,
            })
        return dict(
            questions=questions,
        )

    @staticmethod
    def before_next_page(player, timeout_happened):
        result = {}
        for i, q in enumerate(C.EXPERIENCE_QUESTIONS):
            val = getattr(player, f"exp_{i + 1}", None)
            if val is not None:
                result[f"exp_{i + 1}"] = val
        player.experience_json = json.dumps(result)


class ThankYou(Page):
    pass


page_sequence = [
    Consent,
    DilemmaInstructions,
    DilemmaVocal,
    DilemmaWritten,
    DilemmaLikert,
    PredictionQuestions,
    ExperienceSurvey,
    Demographics,
    ThankYou,
]
