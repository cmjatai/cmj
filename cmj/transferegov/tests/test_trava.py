"""Trava da coleta (docs/specs/transferegov/coleta.md, TGV-COL-063)."""

import pytest
from django.db import connection

from cmj.transferegov.coleta.trava import TravaDaColeta
from cmj.transferegov.models import ExecucaoDaColeta
from cmj.transferegov.services.s_coleta import PedidoDaColeta, RelatoDaExecucao

pytestmark = pytest.mark.django_db


class OutraSessao:
    """Uma segunda conexão ao banco, que segura a trava como outra execução faria."""

    def __enter__(self):
        self.conexao = connection.get_new_connection(connection.get_connection_params())
        with self.conexao.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_lock(%s)", [TravaDaColeta.CHAVE])
        return self

    def __exit__(self, *erro):
        with self.conexao.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_unlock(%s)", [TravaDaColeta.CHAVE])
        self.conexao.close()
        return False


@pytest.mark.spec("TGV-COL-063")
def test_quem_nao_consegue_a_trava_nao_le_nem_grava(montador, api, cenario):
    cenario.municipio_completo(5211909, "Jataí", "GO", sigla="UFJ")

    with OutraSessao():
        relato = montador.montar().executar(PedidoDaColeta())

    assert relato.situacao == RelatoDaExecucao.SEM_TRAVA
    assert api.chamadas == []
    assert not ExecucaoDaColeta.objects.exists()


@pytest.mark.spec("TGV-COL-063")
def test_trava_e_solta_depois_da_execucao(montador, cenario):
    cenario.propostas(5211909)

    montador.montar().executar(PedidoDaColeta(modulo="discricionarias"))

    with TravaDaColeta() as obtida:
        assert obtida
    with TravaDaColeta() as obtida:
        assert obtida
