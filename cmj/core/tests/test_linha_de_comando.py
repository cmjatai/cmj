"""Linha de comando do plugin de assinatura no log (docs/specs/sessao/selo-votacao.md)."""

import pytest

from cmj.core.services.s_linha_de_comando import LinhaDeComandoParaLog

pytestmark = [pytest.mark.django_db, pytest.mark.spec("SESSAO-SELO-022")]


def test_linha_para_log_troca_cada_segredo_pela_mascara():
    linha = LinhaDeComandoParaLog('java -jar "p.jar" "a.pdf" "chave-x"', ["chave-x"])

    assert linha.texto() == 'java -jar "p.jar" "a.pdf" "***"'


def test_segredo_vazio_nao_altera_a_linha():
    linha = LinhaDeComandoParaLog('java -jar "p.jar"', ["", None])

    assert str(linha) == 'java -jar "p.jar"'
