from .perfil import PERFIL
from .zenv import DEBUG, PROJECT_DIR, config

if DEBUG:
    DEV_HOST_NAME = config("DEV_HOST_NAME", default="localhost", cast=str)
    DEV_BACKENDPORT = config("DEV_BACKENDPORT", default=8000, cast=int)
    DEV_V2018PORT = config("DEV_V2018PORT", default=8080, cast=int)
    DEV_V6PORT = config("DEV_V6PORT", default=5173, cast=int)
    DEV_V8PORT = config("DEV_V8PORT", default=5174, cast=int)

Fv2018 = "v2018"
Fv6 = "v6"
Fv8 = "v8"


TEMPLATE_MODE = config("TEMPLATE_MODE", default=Fv2018, cast=str)


def front_version():
    return (
        [
            str(PROJECT_DIR.child("_templates").child(Fv6)),
            str(PROJECT_DIR.child("_templates").child(Fv8)),
        ]
        + [
            str(PROJECT_DIR.child("_templates").child(pasta))
            for pasta in PERFIL.pastas_de_templates
        ]
        + (
            [str(PROJECT_DIR.child("_templates").child(TEMPLATE_MODE))]
            if TEMPLATE_MODE != Fv2018
            else []
        )
        + [
            str(PROJECT_DIR.child("_templates").child(Fv2018)),
        ]
    )


FORM_RENDERER = "django.forms.renderers.TemplatesSetting"


TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": front_version(),
        "OPTIONS": {
            "debug": DEBUG,
            # O que vale neste servidor (docs/specs/infra/perfis.md)
            "context_processors": PERFIL.processadores_de_contexto.aplicar(
                [
                    "django.contrib.auth.context_processors.auth",
                    "django.template.context_processors.debug",
                    "django.template.context_processors.request",
                    "django.template.context_processors.media",
                    "django.template.context_processors.static",
                    "django.contrib.messages.context_processors.messages",
                    "social_django.context_processors.backends",
                    "social_django.context_processors.login_redirect",
                    "cmj.context_processors.areatrabalho",
                    "cmj.context_processors.debug",
                    "cmj.context_processors.base_url",
                    "cmj.context_processors.modulos",
                    "cmj.context_processors.nome_do_perfil",
                    "sapl.context_processors.parliament_info",
                    "sapl.context_processors.mail_service_configured",
                    "cmj.dashboard.context_processors.dashboard",
                ]
            ),
            "loaders": [
                "cmj.utils.CmjLoader",
                "django.template.loaders.app_directories.Loader",
            ],
        },
    },
]

DAB_FIELD_RENDERER = "django_admin_bootstrapped.renderers.BootstrapFieldRenderer"
CRISPY_TEMPLATE_PACK = "bootstrap4"
CRISPY_ALLOWED_TEMPLATE_PACKS = "bootstrap4"
CRISPY_FAIL_SILENTLY = not DEBUG

PROJECT_DIR_FRONTEND_2018 = PROJECT_DIR.child("_frontend").child(Fv2018)
PROJECT_DIR_FRONTEND_2026 = PROJECT_DIR.child("_frontend").child(Fv6)
PROJECT_DIR_FRONTEND_V8 = PROJECT_DIR.child("_frontend").child(Fv8)

FRONTEND_BRASAO_PATH = {
    "32": PROJECT_DIR_FRONTEND_2018.child("src")
    .child("assets")
    .child("brasao")
    .child("brasao_32.png"),
    "64": PROJECT_DIR_FRONTEND_2018.child("src")
    .child("assets")
    .child("brasao")
    .child("brasao_64.png"),
    "128": PROJECT_DIR_FRONTEND_2018.child("src")
    .child("assets")
    .child("brasao")
    .child("brasao_128.png"),
    "256": PROJECT_DIR_FRONTEND_2018.child("src")
    .child("assets")
    .child("brasao")
    .child("brasao_256.png"),
    "512": PROJECT_DIR_FRONTEND_2018.child("src")
    .child("assets")
    .child("brasao")
    .child("brasao_512.png"),
    "1024": PROJECT_DIR_FRONTEND_2018.child("src")
    .child("assets")
    .child("brasao")
    .child("brasao_1024.png"),
}

FRONTEND_ESCOLA_PATH = {
    "1024": PROJECT_DIR_FRONTEND_2018.child("src")
    .child("assets")
    .child("brasao")
    .child("escola_1024.png")
}

WEBPACK_LOADER = {
    "DEFAULT": {
        "CACHE": not DEBUG,
        "BUNDLE_DIR_NAME": f"dist/{Fv2018}/",
        "STATS_FILE": PROJECT_DIR_FRONTEND_2018.child(
            f'{"dev-" if DEBUG else ""}webpack-stats.json'
        ),
        "POLL_INTERVAL": 0.1,
        "IGNORE": [r".+\.hot-update.js", r".+\.map"],
    }
}


V6_DJANGO_VITE_ASSETS_PATH = PROJECT_DIR_FRONTEND_2026.child("dist")
V8_DJANGO_VITE_ASSETS_PATH = PROJECT_DIR_FRONTEND_V8.child("dist")
# Arquivos dos ícones do Font Awesome gerados no build do v8 (docs/specs/v8/fontawesome.md).
V8_FONTAWESOME_DIR = V8_DJANGO_VITE_ASSETS_PATH.child("v8", "fontawesome")

V6_DJANGO_VITE_DEV_MODE = config("DJANGO_VITE_DEV_MODE", default=False, cast=bool)
V6_DJANGO_VITE_DEV_MODE = V6_DJANGO_VITE_DEV_MODE and DEBUG

DJANGO_VITE = {
    "default": {
        "dev_mode": V6_DJANGO_VITE_DEV_MODE,
        "manifest_path": V6_DJANGO_VITE_ASSETS_PATH.child(
            Fv6, ".vite", "manifest.json"
        ),
    },
    Fv8: {
        "dev_mode": V6_DJANGO_VITE_DEV_MODE,
        "dev_server_port": DEV_V8PORT if DEBUG else 5174,
        "manifest_path": V8_DJANGO_VITE_ASSETS_PATH.child(
            Fv8, ".vite", "manifest.json"
        ),
    },
}

STATIC_URL = "/static/"

STATIC_ROOT = PROJECT_DIR.child("collected_static")

STATICFILES_DIRS = [
    PROJECT_DIR.child("sapl", "static"),
]

if not DEBUG:
    STATICFILES_DIRS += [
        PROJECT_DIR_FRONTEND_2018.child("dist"),
        PROJECT_DIR_FRONTEND_2026.child("dist"),
        PROJECT_DIR_FRONTEND_V8.child("dist"),
    ]


if DEBUG and not WEBPACK_LOADER["DEFAULT"]["STATS_FILE"].exists():

    WEBPACK_LOADER["DEFAULT"]["STATS_FILE"] = PROJECT_DIR_FRONTEND_2018.child(
        f"webpack-stats.json"
    )

    STATICFILES_DIRS += [
        PROJECT_DIR_FRONTEND_2018.child("dist"),
        PROJECT_DIR_FRONTEND_2026.child("src", "assets"),
        PROJECT_DIR_FRONTEND_V8.child("src", "assets"),
    ]

elif DEBUG:
    STATICFILES_DIRS += [
        PROJECT_DIR_FRONTEND_2018.child("src", "assets"),
        PROJECT_DIR_FRONTEND_2026.child("src", "assets"),
        PROJECT_DIR_FRONTEND_V8.child("src", "assets"),
    ]

if DEBUG and not V6_DJANGO_VITE_DEV_MODE:
    STATICFILES_DIRS += [
        PROJECT_DIR_FRONTEND_2026.child("dist"),
        PROJECT_DIR_FRONTEND_V8.child("dist"),
    ]

# apenas para debug - na produção nginx deve entregar sw
# PWA_SERVICE_WORKER_PATH = PROJECT_DIR.child(
#    '_frontend', Fv2018, 'dist', Fv2018, 'service-worker.js')
# PWA_MANIFEST_PATH = PROJECT_DIR.child(
#    '_frontend', Fv2018, 'dist', Fv2018, 'manifest.json')

STATICFILES_FINDERS = (
    "django.contrib.staticfiles.finders.FileSystemFinder",
    "django.contrib.staticfiles.finders.AppDirectoriesFinder",
)
