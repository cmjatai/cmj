"""Task periódica (docs/specs/transferegov/coleta.md, TGV-COL-080 a 082 e 100)."""

import inspect

import pytest
from django.urls import get_resolver

from cmj.transferegov.coleta.cliente import ClienteTransferegov
from cmj.transferegov.coleta.configuracao import AgendaDaColeta, ConfiguracaoDaColeta
from cmj.transferegov.models import ExecucaoDaColeta
from cmj.transferegov.tasks import task_transferegov_coletar
from cmj.transferegov.tasks.t_coleta import ExecucaoPelaTask
from cmj.transferegov.tests.conftest import JATAI

pytestmark = pytest.mark.django_db


class FabricaQueNaoDeveSerChamada:
    def __init__(self):
        self.chamada = False

    def __call__(self):
        self.chamada = True
        raise AssertionError("o serviço não devia ser montado")


@pytest.mark.spec("TGV-COL-080", "TGV-ROT-020")
def test_task_na_fila_cq_base_chama_o_mesmo_servico(
    settings, monkeypatch, fabrica_de_cliente, municipios, cenario
):
    settings.TRANSFEREGOV_ABRANGENCIA_INICIAL = "5211909:UFJ"
    settings.TRANSFEREGOV_COLETA_INTERVALO = "3600"
    monkeypatch.setattr(ClienteTransferegov, "from_configuracao", fabrica_de_cliente)
    cenario.municipio_completo(JATAI, "Jataí", "GO", sigla="UFJ")

    situacao = task_transferegov_coletar()

    assert task_transferegov_coletar.name == AgendaDaColeta.TASK
    assert task_transferegov_coletar.queue == "cq_base"
    assert situacao == ExecucaoDaColeta.Resultado.CONCLUIDA
    assert ExecucaoDaColeta.objects.get().pedida_por == ExecucaoDaColeta.PedidaPor.TASK


@pytest.mark.spec("TGV-COL-081")
def test_task_desligada_nao_monta_o_servico():
    fabrica = FabricaQueNaoDeveSerChamada()

    situacao = ExecucaoPelaTask(ConfiguracaoDaColeta(intervalo=0), fabrica).executar()

    assert situacao == ExecucaoPelaTask.DESLIGADA
    assert not fabrica.chamada


@pytest.mark.spec("TGV-COL-082")
def test_task_sem_resultado_guardado_e_com_limite_de_tempo():
    assert task_transferegov_coletar.ignore_result is True
    assert (
        task_transferegov_coletar.soft_time_limit
        == ConfiguracaoDaColeta.LIMITE_DE_TEMPO
    )
    assert (
        task_transferegov_coletar.time_limit > task_transferegov_coletar.soft_time_limit
    )


@pytest.mark.spec("TGV-COL-100", "TGV-ROT-021")
def test_task_sem_argumento_e_app_sem_rota_http_nem_api():
    assert list(inspect.signature(task_transferegov_coletar.run).parameters) == []

    padroes = []
    pendentes = list(get_resolver().url_patterns)
    while pendentes:
        padrao = pendentes.pop()
        padroes.append(str(padrao.pattern))
        pendentes.extend(getattr(padrao, "url_patterns", []))
    assert padroes
    assert not [p for p in padroes if "transferegov" in p]
