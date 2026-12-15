# timer_app/routing.py - Configuração de rotas WebSocket
from django.urls import re_path

from . import consumers

websocket_urlpatterns = [
    re_path(r"^ws/sync/$", consumers.SyncRefreshConsumer.as_asgi()),
]
