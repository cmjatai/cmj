import re
import socket

from decouple import Csv
from dj_database_url import parse as db_url
from unipath import Path

from .apps import *
from .auth import *
from .cms import *
from .draft import *
from .drf import *
from .email import *
from .frontend import *
from .languages import *
from .logs import *
from .medias import *
from .middleware import *
from .perfil import PERFIL
from .transferegov import *
from .zenv import DEBUG, config

host = socket.gethostbyname_ex(socket.gethostname())[0]

BASE_DIR = Path(__file__).ancestor(2)
PROJECT_DIR = Path(__file__).ancestor(3)
FONTS_DIR = Path(__file__).ancestor(3).child("fonts")

SECRET_KEY = config("SECRET_KEY", default="insecure-secret-key")

FOLDER_DEBUG_CONTAINER = Path(
    config("FOLDER_DEBUG_CONTAINER", default=__file__, cast=str)
)

ALLOWED_HOSTS = ["localhost:5173", "localhost:5174", "*"]
# O que vale neste servidor e os hosts do ambiente (docs/specs/infra/perfis.md, INFRA-PRF-038)
ALLOWED_HOSTS = PERFIL.hosts_aceitos.aplicar(ALLOWED_HOSTS) + config(
    "ALLOWED_HOSTS", default="", cast=Csv()
)

# BASE_URL = 'http://localhost'
BASE_URL = config("BASE_URL", default="https://www.jatai.go.leg.br", cast=str)
CSRF_TRUSTED_ORIGINS = [BASE_URL, "https://cmjatai.1doc.com.br"]
CSRF_TRUSTED_ORIGINS = PERFIL.origens_confiaveis.aplicar(CSRF_TRUSTED_ORIGINS)

# Teto de linhas do PDF exportado por quem não tem a permissão list_ do model
# (docs/specs/core/saida-multiformato.md, CORE-MFO-029)
EXPORTACAO_PDF_MAX_ITEMS = config("EXPORTACAO_PDF_MAX_ITEMS", cast=int, default=1000)

SESSION_COOKIE_SECURE = not DEBUG

# https, colocar no nginx-> proxy_set_header X-Forwarded-Proto $scheme;

LOGIN_REDIRECT_URL = "/"
LOGOUT_REDIRECT_URL = PERFIL.depois_de_sair
LOGIN_URL = "/login/?next="

INITIAL_VALUE_FORMS_UF = config("INITIAL_VALUE_FORMS_UF", default="")
INITIAL_VALUE_FORMS_MUNICIPIO = config("INITIAL_VALUE_FORMS_MUNICIPIO", default="")
INITIAL_VALUE_FORMS_CEP = config("INITIAL_VALUE_FORMS_CEP", default="")

SESSION_SERIALIZER = "django.contrib.sessions.serializers.JSONSerializer"

# Um por perfil de implantação (docs/specs/infra/perfis.md)
ROOT_URLCONF = PERFIL.urlconf

WSGI_APPLICATION = "cmj.wsgi.application"
ASGI_APPLICATION = "cmj.asgi.application"

DEFAULT_AUTO_FIELD = "django.db.models.AutoField"


DATABASE_URL_PRD = config("DATABASE_URL_PRD", cast=str, default="")
DATABASE_URL_DEV = config("DATABASE_URL_DEV", cast=str, default="")
DATABASE_URL_BLOCK = config("DATABASE_URL_BLOCK", cast=str, default=DATABASE_URL_PRD)

DATABASES = {
    "default": config(
        "DATABASE_URL_DEV" if DEBUG else "DATABASE_URL_PRD",
        cast=db_url,
    )
}

if not DEBUG:
    DATABASES["default"]["OPTIONS"] = {
        "pool": {
            "min_size": 1,  # Mínimo de conexões mantidas vivas por worker
            "max_size": 5,  # Máximo de conexões que esse worker pode abrir
            "max_idle": 300,  # Fecha conexões ociosas (acima do min_size) após 5 min
            "max_lifetime": 600,  # Tempo máximo de vida total de uma conexão (substitui o CONN_MAX_AGE)
            "timeout": 30,  # Tempo de espera se o pool esgotar antes de dar erro
        }
    }

if DEBUG and FOLDER_DEBUG_CONTAINER != PROJECT_DIR:
    host = DATABASES["default"]["HOST"]
    port = DATABASES["default"]["PORT"]
    DATABASES["default"]["HOST"] = "localhost" if host == "cmjdb18" else host
    DATABASES["default"]["PORT"] = 5433 if host == "cmjdb18" else port

# Banco de teste por checkout: o principal (pasta "cmj") usa test_cmj e cada worktree em
# cmj.worktrees/<nome> usa test_cmj_<nome>, para que execuções paralelas não apaguem o banco
# umas das outras. DATABASE_TEST_NAME no .env sobrescreve. O perfil que não é o completo
# acrescenta o nome dele, também ao do .env.
_checkout = re.sub(r"\W+", "_", PROJECT_DIR.name.lower()).strip("_")
DATABASES["default"]["TEST"] = {
    "NAME": PERFIL.banco_de_teste(
        config(
            "DATABASE_TEST_NAME",
            default="test_cmj" if _checkout == "cmj" else f"test_cmj_{_checkout}",
        )
    )
}

# Versão de produção (docs/specs/infra/versionamento.md): na imagem vem do argumento de build;
# no host, do git; sem os dois, "master".
PORTALCMJ_VERSION = config("PORTALCMJ_VERSION", default="")
if not PORTALCMJ_VERSION:
    try:
        from cmj.core.services.s_versao import calcular_versao

        PORTALCMJ_VERSION = calcular_versao(repo=PROJECT_DIR)
    except Exception:
        PORTALCMJ_VERSION = "master"

USE_SOLR = True
# O mesmo SOLR_URL do ambiente com que o start.sh cria as coleções (INFRA-CEL-015)
SOLR_URL = config("SOLR_URL", cast=str, default="http://solr:solr@cmjsolr:8983")
SOLR_COLLECTION = "portalcmj_cmj"
HAYSTACK_SIGNAL_PROCESSOR = "cmj.haystack.CelerySignalProcessor"
CELERY_HAYSTACK_DEFAULT_TASK = "celery_haystack.tasks.haystack_signal"

REDIS_HOST = config("REDIS_HOST", cast=str, default="cmjredis")
REDIS_PORT = config("REDIS_PORT", cast=int, default=6379)

if DEBUG:
    if FOLDER_DEBUG_CONTAINER != PROJECT_DIR:
        # HAYSTACK_SIGNAL_PROCESSOR = 'haystack.signals.RealtimeSignalProcessor'
        SOLR_URL = "http://solr:solr@localhost:8983"
        REDIS_HOST = "localhost"

# As conexões levam a URL sem usuário e senha, e a credencial em KWARGS: o pysolr e o
# haystack gravam a URL no log quando o Solr falha (INFRA-CEL-016)
from cmj.core.services.s_endereco_solr import EnderecoDoSolr

SOLR_ENDERECO = EnderecoDoSolr.da_url(SOLR_URL)
SEARCH_BACKEND = "haystack.backends.solr_backend.SolrEngine"
SEARCH_URL = ("URL", SOLR_ENDERECO.colecao(SOLR_COLLECTION))
HAYSTACK_ROUTERS = ["cmj.haystack.CmjDefaultRouter"]
HAYSTACK_ITERATOR_LOAD_PER_QUERY = 100
HAYSTACK_CONNECTIONS = {
    "default": {
        "ENGINE": SEARCH_BACKEND,
        SEARCH_URL[0]: SEARCH_URL[1],
        "KWARGS": SOLR_ENDERECO.kwargs,
        "BATCH_SIZE": 1000,
        "TIMEOUT": 600,
        "EXCLUDED_INDEXES": [
            "cmj.arq.search_indexes.ArqDocIndex",
        ],
    },
    "cmjarq": {
        "ENGINE": SEARCH_BACKEND,
        "URL": SOLR_ENDERECO.colecao("portalcmj_arq"),
        "KWARGS": SOLR_ENDERECO.kwargs,
        "BATCH_SIZE": 1000,
        "TIMEOUT": 600,
        "EXCLUDED_INDEXES": [
            "cmj.search.search_indexes.DiarioOficialIndex",
            "cmj.search.search_indexes.NormaJuridicaIndex",
            "cmj.search.search_indexes.DocumentoAcessorioIndex",
            "cmj.search.search_indexes.MateriaLegislativaIndex",
            "cmj.search.search_indexes.SessaoPlenariaIndex",
            "cmj.search.search_indexes.DocumentoAdministrativoIndex",
            "cmj.search.search_indexes.DocumentoIndex",
        ],
    },
}
# O que vale neste servidor (docs/specs/infra/perfis.md)
HAYSTACK_CONNECTIONS = PERFIL.conexoes_do_solr.aplicar(HAYSTACK_CONNECTIONS)

CHANNEL_LAYERS = {
    "default": {
        "BACKEND": "channels_redis.core.RedisChannelLayer",
        "CONFIG": {
            "hosts": [(REDIS_HOST, REDIS_PORT)],
        },
    },
}

CELERY_BROKER_URL = "redis://{}:{}".format(REDIS_HOST, REDIS_PORT)
CELERY_RESULT_BACKEND = "django-db"
CELERY_RESULT_EXTENDED = True

CELERY_CACHE_BACKEND = "default"
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_SERIALIZER = "json"
CELERY_TIMEZONE = "America/Sao_Paulo"
CELERY_BEAT_SCHEDULER = "django_celery_beat.schedulers:DatabaseScheduler"
# Eventos de tarefa para o celery-exporter (docker/docker-compose-monitoring.yaml)
CELERY_WORKER_SEND_TASK_EVENTS = True
CELERY_TASK_SEND_SENT_EVENT = True
# Tarefas que o portal agenda sozinho ao subir, fora do beat (cmj/videos/apps.py;
# docs/specs/infra/perfis.md, INFRA-PRF-043)
TAREFAS_DA_SUBIDA = PERFIL.tarefas_da_subida.aplicar(
    ("cmj.videos.tasks.task_pull_youtube",)
)
# Se este servidor alcança serviços de fora dele; os commands que os usam a consultam
# (cmj/core/services/s_saidas_externas.py; docs/specs/infra/perfis.md, INFRA-PRF-050)
SAIDAS_EXTERNAS = PERFIL.saidas_externas.ligadas
# Se o command conta_habilitar roda neste servidor (cmj/core/services/s_habilitacao_conta.py;
# docs/specs/infra/perfis.md, INFRA-PRF-070)
CONTAS_POR_COMANDO = PERFIL.contas_por_comando


CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": f"redis://{REDIS_HOST}:{REDIS_PORT}",
    }
}

if DEBUG:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.dummy.DummyCache",
            # "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "unique-snowflake",
        }
    }
    # 'default': {
    #    'BACKEND': 'django.core.cache.backends.filebased.FileBasedCache',
    #    'LOCATION': '/var/tmp/django_cache',
    # }
    #'cache-for-ratelimiting': {}, # Use default cache


APPEND_SLASH = False


if DEBUG:
    NOTEBOOK_ARGUMENTS = [
        "--notebook-dir",
        "__notebooks",
    ]


DEBUG_TOOLBAR_ACTIVE = config("DEBUG_TOOLBAR_ACTIVE", default=False, cast=bool)
if DEBUG_TOOLBAR_ACTIVE:
    DEBUG_TOOLBAR_INTERNAL_IPS = config(
        "DEBUG_TOOLBAR_INTERNAL_IPS", default="127.0.0.1,localhost", cast=str
    ).split(",")
    INTERNAL_IPS = DEBUG_TOOLBAR_INTERNAL_IPS

    SILKY_PYTHON_PROFILER = True
    SILKY_PYTHON_PROFILER_BINARY = True
    SILKY_AUTHENTICATION = True  # User must login
    SILKY_AUTHORISATION = True  # User must have permissions
    SILKY_PERMISSIONS = lambda user: user.is_superuser
    SILKY_META = True

    INSTALLED_APPS += (
        "debug_toolbar",
        "silk",
    )

    MIDDLEWARE = (
        MIDDLEWARE[:1]
        + (
            "debug_toolbar.middleware.DebugToolbarMiddleware",
            "silk.middleware.SilkyMiddleware",
        )
        + MIDDLEWARE[1:]
    )

RATELIMIT_ENABLE = True  # default is True, but we want to be sure that it's enabled
RATELIMIT_USE_CACHE = "default"
RATELIMIT_IP_META_KEY = lambda r: r.META.get(
    "HTTP_X_REAL_IP", r.META.get("HTTP_X_FORWARDED_FOR", r.META.get("REMOTE_ADDR", ""))
)

RATE_LIMITER_RATE = config("RATE_LIMITER_RATE", default="10/m", cast=str)
RATELIMIT_RETRY_AFTER = config("RATELIMIT_RETRY_AFTER", default="60", cast=str)
