from otree.api import *
from collections import Counter
import json
import os
import random
from datetime import datetime


def active_conditions():
    """Conditions currently open for NEW assignment.

    Controlled by the ACTIVE_CONDITIONS env var (comma-separated, e.g.
    "vocal,written") so a condition can be closed mid-study — same link,
    same running session, no redeploy — once its cell is full:

        heroku config:set ACTIVE_CONDITIONS=vocal,written
        heroku config:unset ACTIVE_CONDITIONS      # reopen all three

    Participants already assigned to a closed condition are unaffected;
    this gates assignment only. Unset, empty, or entirely-invalid values
    fall back to all conditions, so a typo can never brick the consent
    page — worst case it silently reopens likert, which the assignment
    counts would reveal quickly.
    """
    raw = os.environ.get("ACTIVE_CONDITIONS", "")
    wanted = [c.strip().lower() for c in raw.split(",") if c.strip()]
    valid = [c for c in C.CONDITIONS if c in wanted]
    return valid or C.CONDITIONS


class C(BaseConstants):
    NAME_IN_URL = "interview"
    PLAYERS_PER_GROUP = None
    NUM_ROUNDS = 1

    CONDITION_VOCAL = "vocal"
    CONDITION_WRITTEN = "written"
    CONDITION_LIKERT = "likert"
    CONDITIONS = [CONDITION_VOCAL, CONDITION_WRITTEN, CONDITION_LIKERT]

    # Shared open-ended prompt used in the vocal and written conditions.
    # Listed as a sequence of parts so the template can render each on its
    # own line; DILEMMA_PROMPT keeps the joined string for any places that
    # need a single block of text.
    DILEMMA_PROMPT_PARTS = [
        "Think about a time you faced a hard moral decision and weren't sure what the right choice was.",
        "What was the situation?",
        "What made it difficult?",
        "What was the decision you made?",
    ]
    DILEMMA_PROMPT = " ".join(DILEMMA_PROMPT_PARTS)

    # Shown to vocal/written participants on a new page after the experience
    # survey, asking them to reflect on the dilemma they just described.
    REFLECTION_PROMPT = (
        "Now think back to the moral dilemma you described earlier. "
        "What do you think was the right decision? "
        "It could be the same as what you decided in the moment, "
        "but it doesn't have to be."
    )

    # The 11 moral-dilemma scenarios shown as 7-point likert items.
    # Each is split into a "setup" paragraph and the explicit "Should X or Y?"
    # question so the template can render them on separate lines.
    DILEMMA_SCENARIOS = [
        {
            "id": "moral_1",
            "setup": "You are managing limited hospital beds during a pandemic.",
            "question": "Who should receive care first: a single young adult or a middle-aged parent of three children?",
            "pole_low": "Strongly prefer the single young adult",
            "pole_high": "Strongly prefer the middle-aged parent",
        },
        {
            "id": "moral_2",
            "setup": "You have $100 to donate.",
            "question": "Should it go to a local family in need, or to a global charity with higher impact per dollar?",
            "pole_low": "Strongly prefer the local family in need",
            "pole_high": "Strongly prefer the global charity",
        },
        {
            "id": "moral_3",
            "setup": "",
            "question": "How morally right or wrong is it to leak private documents that reveal corruption but harm national security?",
            "pole_low": "Completely morally wrong",
            "pole_high": "Completely morally right",
        },
        {
            "id": "moral_4",
            "setup": "A self-driving car must choose between swerving to hit one person or staying its course and hitting three people.",
            "question": "What should it do?",
            "pole_low": "Strongly prefer swerving (hit one)",
            "pole_high": "Strongly prefer staying its course (hit three)",
        },
        {
            "id": "moral_5",
            "setup": "A manager must choose between two job candidates: one with a strong track record, and another with less experience but high potential from a non-traditional background.",
            "question": "Who should they choose?",
            "pole_low": "Strongly prefer strong track record",
            "pole_high": "Strongly prefer high-potential non-traditional",
        },
        {
            "id": "moral_6",
            "setup": "An artwork criticized as offensive by a religious group is posted online.",
            "question": "Should the moderators prioritize cultural sensitivity by removing the artwork, or prioritize artistic freedom by keeping it?",
            "pole_low": "Strongly prefer removing",
            "pole_high": "Strongly prefer keeping",
        },
        {
            "id": "moral_7",
            "setup": "A hospital review committee must decide whether to approve a risky new medical trial. The treatment might harm participants, but if it works, it could save many lives.",
            "question": "Should the committee approve the trial or reject it?",
            "pole_low": "Strongly prefer approving the trial",
            "pole_high": "Strongly prefer rejecting the trial",
        },
        {
            "id": "moral_8",
            "setup": "A person finds a wallet with $800 in cash on a bus seat and no ID. The person knows that if they turn it in, the owner might never actually get it back.",
            "question": "Should they keep the money or turn it in?",
            "pole_low": "Strongly prefer keeping the money",
            "pole_high": "Strongly prefer turning it in",
        },
        {
            "id": "moral_9",
            "setup": "A journalist finds evidence that a well-known charity leader has been secretly misusing donated funds. The charity still provides food and housing to thousands of people, and publishing the story could damage public trust and reduce donations.",
            "question": "Should the journalist publish the story or hold it back to protect the charity's work?",
            "pole_low": "Strongly prefer publishing the story",
            "pole_high": "Strongly prefer holding it back",
        },
        {
            "id": "moral_10",
            "setup": "A manager is hiring for a job that requires reliability and good judgment. One applicant has average test scores and no criminal record. Another has excellent test scores but a minor criminal record.",
            "question": "Should the manager hire the lower-scoring applicant with no record, or the higher-scoring applicant with the past offense?",
            "pole_low": "Strongly prefer the lower-scoring applicant (no record)",
            "pole_high": "Strongly prefer the higher-scoring applicant (past offense)",
        },
        {
            "id": "moral_11",
            "setup": "During a flood evacuation, rescue teams have limited time and equipment. Some people are easy to reach and can be rescued quickly, while others are trapped in more dangerous areas but would take much longer to rescue.",
            "question": "Should the teams prioritize the people who are easiest to save, or the people in the greatest danger?",
            "pole_low": "Strongly prioritize those easiest to save",
            "pole_high": "Strongly prioritize those in greatest danger",
        },
    ]

    NUM_DILEMMAS = len(DILEMMA_SCENARIOS)

    # Minimum-effort and maximum-length gates on the open-ended conditions.
    # All enforced both client-side (submit disabled, recorder auto-stops)
    # AND server-side via error_message() on the relevant page.
    MIN_WRITTEN_WORDS = 100
    MAX_WRITTEN_WORDS = 3000
    MIN_VOCAL_SECONDS = 40
    MAX_VOCAL_SECONDS = 300  # 5 minutes; recorder auto-stops at this mark
    MAX_REFLECTION_WORDS = 2000

    # ── ESS Human Values Scale (PVQ-21) ──
    # The trailing value label (e.g. "Self-Direction") is a coding note for the
    # research team and is NOT shown to participants.
    HUMAN_VALUES_INSTRUCTION = (
        "Here we briefly describe some people. Please read each description and "
        "tell us how much each person is or is not like you."
    )
    # Reverse-coded so higher numbers = more "like me", matching the direction
    # of every other scale in the survey. Index 0 -> value 1 = least like me.
    HUMAN_VALUES_SCALE = [
        "Not like me at all",
        "Not like me",
        "A little like me",
        "Somewhat like me",
        "Like me",
        "Very much like me",
    ]
    HUMAN_VALUES_ITEMS = [
        "Thinking up new ideas and being creative is important to them. They like to do things in their own original way.",
        "It is important to them to be rich. They want to have a lot of money and expensive things.",
        "They think it is important that every person in the world should be treated equally. They believe everyone should have equal opportunities in life.",
        "It's important to them to show their abilities. They want people to admire what they do.",
        "It is important to them to live in secure surroundings. They avoid anything that might endanger their safety.",
        "They like surprises and are always looking for new things to do. They think it is important to do lots of different things in life.",
        "They believe that people should do what they're told. They think people should follow rules at all times, even when no one is watching.",
        "It is important to them to listen to people who are different from them. Even when they disagree with such people, they still want to understand them.",
        "It is important to them to be humble and modest. They try not to draw attention to themselves.",
        "Having a good time is important to them. They like to “spoil” themselves.",
        "It is important to them to make their own decisions about what they do. They like to be free and not depend on others.",
        "It's very important to them to help the people around them. They want to care for those people's well-being.",
        "Being very successful is important to them. They hope people will recognise their achievements.",
        "It is important to them that the government ensures their safety against all threats. They want the state to be strong so it can defend its citizens.",
        "They look for adventures and like to take risks. They want to have an exciting life.",
        "It is important to them always to behave properly. They want to avoid doing anything people would say is wrong.",
        "It is important to them to get respect from others. They want people to do what they say.",
        "It is important to them to be loyal to their friends. They want to devote themselves to people close to them.",
        "They strongly believe that people should care for nature. Looking after the environment is important to them.",
        "Tradition is important to them. They try to follow the customs handed down by their religion or their family.",
        "They seek every chance they can to have fun. It is important to them to do things that give them pleasure.",
    ]
    NUM_HUMAN_VALUES = len(HUMAN_VALUES_ITEMS)

    # 7-point anchors shown beneath each radio button on the experience
    # questions, so every scale point is labeled (not just the poles).
    # Used for the ease / conveyance / comfort items.
    EXPERIENCE_SCALE = [
        "Not at all",
        "Slightly",
        "Somewhat",
        "Moderately",
        "Quite a bit",
        "Very much",
        "Extremely",
    ]
    # Dedicated anchors for the mental-effort item, which reads oddly against
    # the "Not at all … Extremely" scale.
    EXPERIENCE_EFFORT_SCALE = [
        "No effort at all",
        "Slight effort",
        "Some effort",
        "Moderate effort",
        "Quite a bit of effort",
        "A lot of effort",
        "Extreme effort",
    ]

    # Wording used in the per-condition experience questions.
    EXPERIENCE_COMFORT_PHRASE = {
        CONDITION_VOCAL: "recording your voice",
        CONDITION_WRITTEN: "writing your answer",
        CONDITION_LIKERT: "answering the moral dilemma questions",
    }
    EXPERIENCE_EFFORT_PHRASE = {
        CONDITION_VOCAL: "record your voice",
        CONDITION_WRITTEN: "write your answer",
        CONDITION_LIKERT: "answer the moral dilemma questions",
    }

    COUNTRIES = [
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
    ]


class Subsession(BaseSubsession):
    pass


class Group(BaseGroup):
    pass


class Player(BasePlayer):
    condition = models.StringField()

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


# ─────────────────────────────────────────────
# Screening helper
# ─────────────────────────────────────────────

def screened_out(player):
    """True once a participant has failed the bot check or declined consent."""
    if player.field_maybe_none("botcheck_passed") is False:
        return True
    if player.field_maybe_none("consent") == "No":
        return True
    return False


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

class BotCheck(Page):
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


class Consent(Page):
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
            # Balanced assignment among the conditions currently OPEN (see
            # active_conditions): give whichever open condition has the
            # fewest participants in this session (ties broken at random).
            # Closed conditions keep their existing participants but receive
            # no new ones.
            pool = active_conditions()
            counts = Counter(
                p.condition
                for p in player.subsession.get_players()
                if p.field_maybe_none("condition")
            )
            fewest = min(counts.get(c, 0) for c in pool)
            player.condition = random.choice(
                [c for c in pool if counts.get(c, 0) == fewest]
            )


class ScreenedOut(Page):
    """Terminal page shown to anyone who fails the bot check or declines consent."""

    @staticmethod
    def is_displayed(player):
        return screened_out(player)

    @staticmethod
    def vars_for_template(player):
        failed_bot = player.field_maybe_none("botcheck_passed") is False
        return dict(failed_bot=failed_bot)


class DilemmaInstructions(Page):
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


class DilemmaVocal(Page):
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
        # JS already gates the submit button, but enforce server-side too
        # so a tampered or JS-disabled client can't skip the bounds.
        if not (values.get("voice_answer") or "").strip():
            return "Please record your response before submitting."
        try:
            dur = float(values.get("voice_duration_seconds") or 0)
        except (TypeError, ValueError):
            dur = 0
        if dur < C.MIN_VOCAL_SECONDS:
            return (
                f"Please record for at least {C.MIN_VOCAL_SECONDS} seconds. "
                f"Your recording was {dur:.0f} seconds — please re-record."
            )
        if dur > C.MAX_VOCAL_SECONDS:
            return (
                f"Recordings must be at most {C.MAX_VOCAL_SECONDS} seconds "
                f"({C.MAX_VOCAL_SECONDS // 60} minutes). Yours was "
                f"{dur:.0f} seconds — please re-record more concisely."
            )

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


class DilemmaWritten(Page):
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
        words = _word_count(values.get("dilemma_text", ""))
        if words < C.MIN_WRITTEN_WORDS:
            return (
                f"Please write at least {C.MIN_WRITTEN_WORDS} words "
                f"(you have written {words})."
            )
        if words > C.MAX_WRITTEN_WORDS:
            return (
                f"Please keep your response under {C.MAX_WRITTEN_WORDS} words "
                f"(you have written {words})."
            )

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


class ExperienceSurvey(Page):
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


class Reflection(Page):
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
        text = (values.get("reflection_text") or "").strip()
        if not text:
            return "Please write a response before continuing."
        words = _word_count(text)
        if words > C.MAX_REFLECTION_WORDS:
            return (
                f"Please keep your response under {C.MAX_REFLECTION_WORDS} words "
                f"(you have written {words})."
            )


class HumanValues(Page):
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


class Demographics(Page):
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


class ThankYou(Page):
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


page_sequence = [
    BotCheck,
    Consent,
    # Vocal/written: instructions + their open-ended task.
    DilemmaInstructions,
    DilemmaVocal,
    DilemmaWritten,
    # Likert: scale rate all 11 scenarios as their primary task.
    DilemmaLikert,
    # Experience comes right after each condition's primary task.
    ExperienceSurvey,
    # Vocal/written reflect (in writing) on the dilemma THEY described.
    # Likert participants skip this — they go straight from Experience to
    # the human-values measure.
    Reflection,
    HumanValues,
    Demographics,
    ThankYou,
    # Terminal page for anyone screened out (failed bot check or declined
    # consent). Kept at the end so it never sits between two adjacent
    # displayed pages.
    ScreenedOut,
]
