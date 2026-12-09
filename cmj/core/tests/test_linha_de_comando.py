"""Linha de comando do plugin de assinatura no log (docs/specs/sessao/selo-votacao.md)."""

import pytest

from cmj.core.services.s_linha_de_comando import LinhaDeComandoParaLog
from cmj.mixins import PluginSignMixin

pytestmark = [pytest.mark.django_db, pytest.mark.spec("SESSAO-SELO-022")]


def test_linha_para_log_troca_cada_segredo_pela_mascara():
    linha = LinhaDeComandoParaLog('java -jar "p.jar" "a.pdf" "chave-x"', ["chave-x"])

    assert linha.texto() == 'java -jar "p.jar" "a.pdf" "***"'


def test_segredo_vazio_nao_altera_a_linha():
    linha = LinhaDeComandoParaLog('java -jar "p.jar"', ["", None])

    assert str(linha) == 'java -jar "p.jar"'


class LogFalso:
    def __init__(self):
        self.linhas = []

    def info(self, msg):
        self.linhas.append(str(msg))

    error = info


def test_log_do_plugin_registra_o_comando_sem_a_senha(settings, monkeypatch, capsys):
    settings.CERT_PRIVATE_KEY_ACCESS = "valor-de-teste"
    recebidos = []

    class ProcessoFalso:
        def __init__(self, cmd, log):
            recebidos.append(cmd)

        def run(self, timeout):
            return 0, "", ""

    monkeypatch.setattr("cmj.mixins.ProcessoExterno", ProcessoFalso)
    cmd = 'java -jar "p.jar" deliberacao_plenario "a.pdf" "id" "valor-de-teste"'

    plugin = PluginSignMixin()
    plugin.logger = LogFalso()

    plugin.run(cmd)

    assert recebidos == [cmd]
    assert plugin.logger.linhas == [cmd.replace("valor-de-teste", "***")]
    assert "valor-de-teste" not in capsys.readouterr().out
