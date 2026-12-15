"""
ASGI entrypoint. Configures Django and then runs the application
defined in the ASGI_APPLICATION setting.
"""

import os
from importlib import import_module

import django
from channels.auth import AuthMiddlewareStack
from channels.routing import ProtocolTypeRouter, URLRouter
from django.conf import settings
from django.contrib.staticfiles.handlers import ASGIStaticFilesHandler
from django.core.handlers.asgi import ASGIHandler

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "cmj.settings")

django.setup()

http_handler = ASGIHandler()
if settings.DEBUG:
    http_handler = ASGIStaticFilesHandler(http_handler)

# Os apps com WebSocket que valem neste servidor (docs/specs/infra/perfis.md, INFRA-PRF-034)
ROTAS_DE_WEBSOCKET = settings.PERFIL.rotas_de_websocket.aplicar(
    (
        "cmj.core.routing",
        "cmj.painelset.routing",
        "cmj.search.routing",
    )
)

application = ProtocolTypeRouter(
    {
        "http": http_handler,
        "websocket": AuthMiddlewareStack(
            URLRouter(
                [
                    rota
                    for modulo in ROTAS_DE_WEBSOCKET
                    for rota in import_module(modulo).websocket_urlpatterns
                ]
            )
        ),
        # Just HTTP for now. (We can add other protocols later.)
    }
)
