from .perfil import PERFIL
from .zenv import DEBUG, config

# Credencial de serviço de fora do servidor: vazia no perfil que não tem saída externa,
# mesmo que o ambiente a traga (docs/specs/infra/perfis.md, INFRA-PRF-046)
_chave_externa = PERFIL.saidas_externas.chave

AUTH_USER_MODEL = "core.User"
SOCIAL_AUTH_JSONFIELD_ENABLED = True

str_pv = "django.contrib.auth.password_validation"
AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": str_pv + ".MinimumLengthValidator",
        "OPTIONS": {
            "min_length": 6,
        },
    },
    {
        "NAME": str_pv + ".UserAttributeSimilarityValidator",
    },
    {
        "NAME": str_pv + ".CommonPasswordValidator",
    },
    {
        "NAME": str_pv + ".NumericPasswordValidator",
    },
]

TELEGRAM_CMJATAI_BOT_KEY = _chave_externa("TELEGRAM_CMJATAI_BOT_KEY")
TELEGRAM_API_ID = _chave_externa("TELEGRAM_API_ID")
TELEGRAM_API_HASH = _chave_externa("TELEGRAM_API_HASH")
TELEGRAM_CHAT_ID = _chave_externa("TELEGRAM_CHAT_ID")
TELEGRAM_CHAT_DEV_ID = _chave_externa("TELEGRAM_CHAT_DEV_ID")
TELEGRAM_SESSION_STRING = _chave_externa("TELEGRAM_SESSION_STRING")
# As redes em que o portal publica: as que têm chave (cmj/core/tasks.py;
# docs/specs/infra/perfis.md, INFRA-PRF-048)
REDES_SOCIAIS = tuple(
    rede for rede, chave in (("telegram", TELEGRAM_CMJATAI_BOT_KEY),) if chave
)

GOOGLE_URL_SHORTENER_KEY = _chave_externa("GOOGLE_URL_SHORTENER_KEY")
GOOGLE_URL_API_KEY = _chave_externa("GOOGLE_URL_API_KEY")
GOOGLE_URL_API_NEW_KEY = _chave_externa("GOOGLE_URL_API_NEW_KEY")


GOOGLE_RECAPTCHA_SITE_KEY = _chave_externa("GOOGLE_RECAPTCHA_SITE_KEY")
GOOGLE_RECAPTCHA_SECRET_KEY = _chave_externa("GOOGLE_RECAPTCHA_SECRET_KEY")

GEMINI_API_KEY = _chave_externa("GEMINI_API_KEY")
# Estratégia de chunking do chat RAG: "v1" (janela por dispositivo) ou "v2" (por artigo)
RAG_CHUNK_STRATEGY = config("RAG_CHUNK_STRATEGY", cast=str, default="v1")
HUGGINGFACEHUB_API_TOKEN = _chave_externa("HUGGINGFACEHUB_API_TOKEN")

SOCIAL_AUTH_JSONFIELD_ENABLED = True

AUTHENTICATION_BACKENDS = (
    "django.contrib.auth.backends.ModelBackend",
    "social_core.backends.google.GoogleOAuth2",
)
# O que vale neste servidor (docs/specs/infra/perfis.md)
AUTHENTICATION_BACKENDS = PERFIL.backends_de_login.aplicar(AUTHENTICATION_BACKENDS)

""" 'social.backends.twitter.TwitterOAuth' """

if DEBUG:
    SOCIAL_AUTH_FACEBOOK_KEY = _chave_externa("SOCIAL_AUTH_FACEBOOK_KEY_TEST")
    SOCIAL_AUTH_FACEBOOK_SECRET = _chave_externa("SOCIAL_AUTH_FACEBOOK_SECRET_TEST")
else:
    SOCIAL_AUTH_FACEBOOK_KEY = _chave_externa("SOCIAL_AUTH_FACEBOOK_KEY")
    SOCIAL_AUTH_FACEBOOK_SECRET = _chave_externa("SOCIAL_AUTH_FACEBOOK_SECRET")


SOCIAL_AUTH_FACEBOOK_API_VERSION = "6.0"

SOCIAL_AUTH_GOOGLE_OAUTH2_KEY = _chave_externa("SOCIAL_AUTH_GOOGLE_OAUTH2_KEY")
SOCIAL_AUTH_GOOGLE_OAUTH2_SECRET = _chave_externa("SOCIAL_AUTH_GOOGLE_OAUTH2_SECRET")

SOCIAL_AUTH_TWITTER_KEY = _chave_externa("SOCIAL_AUTH_TWITTER_KEY")
SOCIAL_AUTH_TWITTER_SECRET = _chave_externa("SOCIAL_AUTH_TWITTER_SECRET")

USER_FIELDS = ("email",)

SOCIAL_AUTH_FACEBOOK_SCOPE = ["email"]

REDIRECT_IS_HTTPS = not DEBUG
SOCIAL_AUTH_REDIRECT_IS_HTTPS = not DEBUG


SOCIAL_AUTH_FACEBOOK_PROFILE_EXTRA_PARAMS = {
    "locale": "pt_BR",
    "fields": "id, name, first_name, last_name, email",
}

SOCIAL_BACKEND_INFO = {
    #'facebook': {
    #    'title': 'Facebook',
    #    'icon': 'fa-facebook',
    # },
    "google-oauth2": {
        "title": "Google",
        "icon": "fa-google",
    },
}

SOCIAL_AUTH_PIPELINE = (
    # Get the information we can about the user and return it in a simple
    # format to create the user instance later. On some cases the details are
    # already part of the auth response from the provider, but sometimes this
    # could hit a provider API.
    "social_core.pipeline.social_auth.social_details",
    # Get the social uid from whichever service we're authing thru. The uid is
    # the unique identifier of the given user in the provider.
    "social_core.pipeline.social_auth.social_uid",
    # Verifies that the current auth process is valid within the current
    # project, this is where emails and domains whitelists are applied (if
    # defined).
    "social_core.pipeline.social_auth.auth_allowed",
    # Checks if the current social-account is already associated in the site.
    "social_core.pipeline.social_auth.social_user",
    # Make up a username for this person, appends a random string at the end if
    # there's any collision.
    "social_core.pipeline.user.get_username",
    # Send a validation email to the user to verify its email address.
    # 'social_core.pipeline.mail.mail_validation',
    # Associates the current social details with another user account with
    # a similar email address.
    "social_core.pipeline.social_auth.associate_by_email",
    # Create a user account if we haven't found one yet.
    "social_core.pipeline.user.create_user",
    # Create the record that associated the social account with this user.
    "social_core.pipeline.social_auth.associate_user",
    # Populate the extra_data field in the social record with the values
    # specified by settings (and the default ones like access_token, etc).
    "social_core.pipeline.social_auth.load_extra_data",
    # Update the user record with any changed info from the auth service.
    "social_core.pipeline.user.user_details",
)

# AWS
AWS_ACCESS_KEY_ID = _chave_externa("AWS_ACCESS_KEY_ID")
AWS_SECRET_ACCESS_KEY = _chave_externa("AWS_SECRET_ACCESS_KEY")

ABSOLUTE_PATH_BACKUP = config("ABSOLUTE_PATH_BACKUP", cast=str, default="")

# S3 CMJ
S3_CMJ_ACCESS_KEY_ID = _chave_externa("S3_CMJ_ACCESS_KEY_ID")
S3_CMJ_SECRET_ACCESS_KEY = _chave_externa("S3_CMJ_SECRET_ACCESS_KEY")
S3_CMJ_ENDPOINT_URL = _chave_externa("S3_CMJ_ENDPOINT_URL")

# cert_public
CERT_PRIVATE_KEY_NAME = config("CERT_PRIVATE_KEY_NAME", cast=str, default="")
CERT_PRIVATE_KEY_ID = config("CERT_PRIVATE_KEY_ID", cast=str, default="")
CERT_PRIVATE_KEY_ACCESS = config("CERT_PRIVATE_KEY_ACCESS", cast=str, default="")
