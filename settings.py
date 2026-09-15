from os import environ

SESSION_CONFIGS = [
    dict(
        name='moral_survey',
        display_name='Moral Dilemma Survey',
        app_sequence=['interview'],
        num_demo_participants=3,
        # Where finishing participants are sent so the recruitment platform
        # credits their submission. Editable per session in the admin
        # "configure session" panel, so a future project can use a different
        # completion URL without redeploying. Set to '' to disable.
        completion_url='https://connect.cloudresearch.com/participant/project/29BBF52892/complete',
    ),
]

SESSION_CONFIG_DEFAULTS = dict(
    real_world_currency_per_point=1.00,
    participation_fee=0.00,
    doc="",
)

ROOMS = [
    dict(
        name='survey_main',
        display_name='Moral Dilemma Survey',
    ),
]

LANGUAGE_CODE = 'en'
REAL_WORLD_CURRENCY_CODE = 'USD'
USE_POINTS = True

ADMIN_USERNAME = 'admin'
ADMIN_PASSWORD = environ.get('OTREE_ADMIN_PASSWORD', 'admin')

DEMO_PAGE_INTRO_HTML = '<p>Moral dilemma alignment survey — pilot.</p>'

SECRET_KEY = environ.get('OTREE_SECRET_KEY', 'temporary-key-change-me')

INSTALLED_APPS = ['otree']


# Every translated language has fixed-condition recruitment rooms.
# Retain existing voice config/room names and the voice app page sequence.
from survey_languages import LANGUAGES
for _code, _label in LANGUAGES.items():
    _slug = _code.replace("-", "_")
    for _kind, _condition in [("voice", "vocal"), ("written", "written"), ("likert", "likert")]:
        SESSION_CONFIGS.append(dict(
            name=_kind + "_" + _slug,
            display_name=_kind.title() + " survey — " + _label,
            app_sequence=["voice_i18n" if _kind == "voice" else "survey_i18n"],
            num_demo_participants=2,
            survey_language=_code,
            survey_condition=_condition,
            completion_url="",
        ))
        ROOMS.append(dict(
            name="survey_" + _kind + "_" + _slug,
            display_name=_kind.title() + " survey — " + _label,
            welcome_page="voice_i18n/Welcome_" + _code + ".html",
        ))
