import importlib.util
import types
from contextlib import contextmanager
from pathlib import Path

import django.db
import pytest
from celery import Celery
from django.test import Client

from cmj.core.services.s_saude import VerificacaoDoBroker

pytestmark = pytest.mark.django_db

GUNICORN_CONF = Path(__file__).resolve().parents[3] / "docker" / "gunicorn.conf.py"


class ConexaoFalsa:
    def __init__(self, erro=None):
        self.erro = erro

    def ensure_connection(self, max_retries=None):
        if self.erro:
            raise self.erro


class AppFalso:
    """Imita o producer_or_acquire do Celery, sem broker."""

    def __init__(self, erro_ao_pegar=None, erro_ao_conectar=None):
        self.erro_ao_pegar = erro_ao_pegar
        self.conexao = ConexaoFalsa(erro_ao_conectar)

    @contextmanager
    def producer_or_acquire(self):
        if self.erro_ao_pegar:
            raise self.erro_ao_pegar
        yield types.SimpleNamespace(connection=self.conexao)


@pytest.fixture
def app_em_memoria():
    from kombu import pools

    from cmj.celery import app as app_do_projeto

    app = Celery("teste_saude", broker="memory://", set_as_current=False)
    yield app
    # o registro de pools é do processo: o app do projeto solta o que guardava dele, ou todo
    # teste seguinte que envia tarefa encontra o pool fechado
    pools.reset()
    app_do_projeto._after_fork()


@pytest.mark.spec("INFRA-OPS-010")
def test_broker_alcancavel():
    ok, erro, ms = VerificacaoDoBroker(AppFalso())()
    assert ok is True
    assert erro is None
    assert ms >= 0


@pytest.mark.spec("INFRA-OPS-010")
@pytest.mark.parametrize(
    "app",
    [
        AppFalso(erro_ao_pegar=RuntimeError("Acquire on closed pool")),
        AppFalso(erro_ao_conectar=ConnectionRefusedError("broker fora do ar")),
    ],
)
def test_broker_indisponivel_sem_detalhe_na_resposta(app):
    ok, erro, _ = VerificacaoDoBroker(app)()
    assert ok is False
    assert erro == VerificacaoDoBroker.ERRO_PUBLICO


@pytest.mark.spec("INFRA-OPS-010")
def test_broker_com_pool_real_em_memoria(app_em_memoria):
    assert VerificacaoDoBroker(app_em_memoria)()[0] is True


@pytest.mark.spec("INFRA-OPS-010")
@pytest.mark.parametrize(
    "broker_ok, status, texto", [(True, 200, "OK\n"), (False, 503, "UNHEALTHY\n")]
)
def test_ready_inclui_o_broker(monkeypatch, broker_ok, status, texto):
    resultado = (
        broker_ok,
        None if broker_ok else VerificacaoDoBroker.ERRO_PUBLICO,
        1.0,
    )
    # Nos testes o cache é o DummyCache, e o check_cache sempre falharia
    monkeypatch.setattr("cmj.api.views_health.check_cache", lambda: (True, None, 1.0))
    monkeypatch.setattr(
        VerificacaoDoBroker, "from_settings", classmethod(lambda cls: lambda: resultado)
    )
    cliente = Client()

    resposta = cliente.get("/ready/", HTTP_X_REAL_IP="172.18.0.5")
    assert resposta.status_code == status
    assert resposta.json()["checks"]["broker"]["ok"] is broker_ok

    resposta = cliente.get("/ready/?fmt=txt", HTTP_X_REAL_IP="172.18.0.5")
    assert resposta.status_code == status
    assert resposta.content.decode() == texto


def test_when_ready_do_gunicorn_deixa_o_pool_utilizavel(monkeypatch, app_em_memoria):
    """Regressão de 2026-11-30: com --preload, o when_ready fechava o pool do Celery,
    que ficava no registro global do kombu, e todo envio de tarefa pelas telas
    falhava com "Acquire on closed pool"."""
    spec = importlib.util.spec_from_file_location("gunicorn_conf", GUNICORN_CONF)
    gunicorn_conf = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gunicorn_conf)
    monkeypatch.setattr("cmj.celery.app", app_em_memoria)
    monkeypatch.setattr(django.db.connections, "close_all", lambda: None)
    verificacao = VerificacaoDoBroker(app_em_memoria)

    # O mestre usa o pool ao carregar a aplicação (o ready() de cmj.videos faz isso)
    assert verificacao()[0] is True
    gunicorn_conf.when_ready(
        types.SimpleNamespace(cfg=types.SimpleNamespace(preload_app=True))
    )

    ok, erro, _ = verificacao()
    assert (ok, erro) == (True, None)
