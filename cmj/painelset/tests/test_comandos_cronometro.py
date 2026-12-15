"""Comandos de cronômetro pelo WebSocket (docs/specs/api/acesso.md)."""

import json
from unittest import mock

import pytest
from asgiref.sync import async_to_sync
from django.contrib.auth.models import AnonymousUser

from cmj.painelset.consumers import SyncRefreshConsumer
from cmj.painelset.cronometro_manager import CronometroManager
from cmj.painelset.routing import websocket_urlpatterns

pytestmark = [pytest.mark.django_db, pytest.mark.spec("API-ACS-052")]

COMANDOS = ["start", "pause", "resume", "stop", "add_time"]


@pytest.fixture
def usuario(django_user_model):
    return django_user_model.objects.create_user(
        email="usuario-do-painel@exemplo.invalid", password="senha-de-teste-123"
    )


def _envia(user, comando):
    """O que o consumer responde ao comando, e as chamadas ao cronômetro."""
    respostas = []

    async def send(text_data=None, **kwargs):
        respostas.append(json.loads(text_data))

    consumer = SyncRefreshConsumer()
    consumer.scope = {"user": user}
    consumer.send = send
    consumer.cronometro_manager = mock.Mock(spec=CronometroManager)
    async_to_sync(consumer.receive)(
        json.dumps(
            {
                "type": "command",
                "app": "painelset",
                "model": "cronometro",
                "command": comando,
                "params": {"id": 1, "seconds": 5},
            }
        )
    )
    return respostas, consumer.cronometro_manager.method_calls


def test_o_canal_de_sincronizacao_e_a_unica_rota_do_painel():
    assert [str(rota.pattern) for rota in websocket_urlpatterns] == ["^ws/sync/$"]


@pytest.mark.parametrize("comando", COMANDOS)
def test_comando_exige_a_permissao_de_alterar_cronometro(usuario, comando):
    for user in (AnonymousUser(), usuario):
        respostas, chamadas = _envia(user, comando)

        assert [r["type"] for r in respostas] == ["command_result"]
        assert respostas[0]["error"]
        assert chamadas == []


@pytest.mark.parametrize("comando", COMANDOS)
def test_operador_comanda_o_cronometro(usuario, comando):
    usuario._perm_cache = {"painelset.change_cronometro"}

    respostas, chamadas = _envia(usuario, comando)

    assert respostas == []
    assert [chamada[0] for chamada in chamadas] == [f"{comando}_cronometro"]
