import sys

from .perfil import PERFIL

PYTHON_VERSION = sys.version_info[0:3]
PYTHON_VERSION_MIN_FOR_JWT = 3, 7, 0

INSTALLED_APPS = (
    "daphne",
    "channels",
    # django.contrib.admin, com o site do portal
    "cmj.core.admin_config.AdminDoPortalConfig",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.postgres",
    "django_extensions",
    "django.forms",
    "social_django",
    "crispy_forms",
    "crispy_bootstrap4",
    "crispy_bootstrap5",
    "easy_thumbnails",
    "image_cropping",
    "rest_framework",
    "rest_framework.authtoken",
    "drf_spectacular",
    "django_filters",
    "haystack",
    "django_celery_results",
    "celery_haystack",
    "django_celery_beat",
    "django_prometheus",
)

INSTALLED_APPS += (
    "webpack_loader",
    "django_vite",
)


SAPL_APPS = (
    "sapl",  # não retire, é necessário para os templates centralizados do sapl
    "sapl.audiencia",
    "sapl.base",
    "sapl.crud",
    "sapl.parlamentares",
    "sapl.comissoes",
    "sapl.materia",
    "sapl.norma",
    "sapl.sessao",
    #'sapl.lexml',
    "sapl.painel",
    "sapl.protocoloadm",
    "sapl.redireciona_urls",
    "sapl.compilacao",
    "sapl.api",
)

# CMJ_APPS business apps in dependency order
CMJ_APPS = (
    "cmj.core",
    "cmj.diarios",
    "cmj.loa",
    "cmj.cerimonial",
    "cmj.ouvidoria",
    "cmj.draft",
    "cmj.arq",
    "cmj.agenda",
    "cmj.videos",
    "cmj.sigad",
    "cmj.search",
    "cmj.painelset",
    "cmj.api",
    "cmj.dashboard",
    "cmj.v8",
    "cmj.cms",
    "cmj.transferegov",
    "cmj.zoneamento",
)

# O que vale neste servidor (docs/specs/infra/perfis.md)
CMJ_APPS = PERFIL.apps.aplicar(CMJ_APPS)
MODULOS_ATIVOS = PERFIL.modulos_ativos
NOME_DO_PERFIL = PERFIL.nome

RULES_APPS = (
    "sapl.rules",
    "cmj.globalrules",
)
BUSINESS_APPS = SAPL_APPS + CMJ_APPS + RULES_APPS
INSTALLED_APPS += BUSINESS_APPS
