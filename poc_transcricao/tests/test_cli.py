import ipaddress
import socket

import pytest

from transcricao.cli import ErroDeRedeBloqueada, GuardaDeRede, InterfaceDeLinhaDeComando
from transcricao.configuracao import ConfiguracaoPoc, FabricaDaPoc
from transcricao.tempo import FormatadorDeTempo


@pytest.fixture
def guarda(monkeypatch):
    # Registra os originais para o monkeypatch restaurá-los no fim.
    monkeypatch.setattr(socket.socket, "connect", socket.socket.connect)
    monkeypatch.setattr(socket.socket, "connect_ex", socket.socket.connect_ex)
    monkeypatch.setattr(socket, "getaddrinfo", socket.getaddrinfo)
    guarda = GuardaDeRede(socket, ipaddress)
    guarda.ativar()
    return guarda


def test_guarda_bloqueia_destino_externo(guarda):
    with pytest.raises(ErroDeRedeBloqueada):
        socket.getaddrinfo("huggingface.co", 443)
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        with pytest.raises(ErroDeRedeBloqueada):
            s.connect(("8.8.8.8", 53))


def test_guarda_deixa_passar_local(guarda):
    assert socket.getaddrinfo("127.0.0.1", 80)
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as servidor:
        servidor.bind(("127.0.0.1", 0))
        servidor.listen(1)
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as cliente:
            cliente.connect(servidor.getsockname())


def test_configuracao_le_o_ambiente(tmp_path):
    configuracao = ConfiguracaoPoc.from_settings(
        {"POC_DADOS": str(tmp_path), "POC_BATCH_SIZE": "4", "HF_TOKEN": ""}
    )
    assert configuracao.dados == tmp_path
    assert configuracao.batch_size == 4
    assert configuracao.hf_token is None
    assert configuracao.pasta_vozes == tmp_path / "vozes"


def test_cli_avisa_quando_falta_o_original(tmp_path, capsys):
    cli = InterfaceDeLinhaDeComando(
        FabricaDaPoc(ConfiguracaoPoc(dados=tmp_path)), FormatadorDeTempo()
    )
    assert cli.executar(["sincronizar", "semvideo"]) == 1
    assert "Falta o arquivo" in capsys.readouterr().err
