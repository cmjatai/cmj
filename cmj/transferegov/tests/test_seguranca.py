"""Requisitos de segurança e respostas gravadas (docs/specs/transferegov/coleta.md,
TGV-COL-090, 102, 106 e 108)."""

import json
import logging
import re
import socket
from types import SimpleNamespace
from unittest import mock

import pytest

import conftest as raiz
from cmj.transferegov.models import ResultadoDaColeta
from cmj.transferegov.services.s_coleta import PedidoDaColeta
from cmj.transferegov.tests.conftest import JATAI
from cmj.transferegov.tests.dubles import RespostaFalsa, Respostas

pytestmark = pytest.mark.django_db

IP_EXTERNO = "203.0.113.10"
OUTRO_IP = "203.0.113.99"
HOST = "api.exemplo.invalid"


@pytest.mark.spec("TGV-COL-090")
def test_respostas_gravadas_sao_reduzidas_e_servidas_pelo_duble(api, cenario):
    arquivos = sorted(Respostas.PASTA.glob("*.json"))
    # 12 da parte 1, 5 do lote do instrumento, 9 do de metas e etapas, 3 do de emendas,
    # 6 do de justificativas, 4 do de programas, 6 do de execução financeira e 2 dos
    # programas abertos (docs/specs/transferegov/programas-abertos.md, TGV-PAB-003)
    assert len(arquivos) == 47
    for arquivo in arquivos:
        dados = json.loads(arquivo.read_text("utf-8"))
        assert len(dados.get("data", [])) <= 3

    (proposta,) = cenario.propostas(JATAI)
    resposta = api.get(
        "https://api.exemplo.invalid/discricionarias/propostas",
        params={"cod_munic_ibge": JATAI},
    )
    assert json.loads(resposta.corpo)["data"] == [proposta]
    assert (
        api.datas["ted"]
        == Respostas.carregar("ted/data-atualizacao")["data_ultima_atualizacao"]
    )


@pytest.mark.spec("TGV-COL-106")
def test_respostas_gravadas_nao_trazem_contato_real():
    email = re.compile(r"[\w.+-]+@([\w-]+\.)+[\w-]+")
    for arquivo in Respostas.PASTA.glob("*.json"):
        texto = arquivo.read_text("utf-8")
        for achado in email.finditer(texto):
            assert achado.group().endswith("@exemplo.invalid"), arquivo.name
        for registro in json.loads(texto).get("data", []):
            for campo in ("telefone_proponente", "fax_proponente"):
                assert registro.get(campo) in (None, "", "0000000000"), arquivo.name


@pytest.mark.spec("TGV-COL-102", "TGV-ROT-023")
def test_falha_nao_leva_conteudo_da_fonte_ao_log_nem_ao_registro(
    montador, cenario, api, caplog
):
    cenario.propostas(JATAI)
    corpo = b'{"data": "conteudo-da-fonte"}'
    api.responder_antes(
        "discricionarias/propostas",
        RespostaFalsa(500, corpo),
        RespostaFalsa(500, corpo),
        RespostaFalsa(500, corpo),
    )

    with caplog.at_level(logging.DEBUG):
        montador.montar().executar(PedidoDaColeta(modulo="discricionarias"))

    resultado = ResultadoDaColeta.objects.get()
    assert resultado.situacao == ResultadoDaColeta.Situacao.FALHOU
    assert "discricionarias/propostas" in resultado.mensagem
    assert "conteudo-da-fonte" not in resultado.mensagem
    assert "conteudo-da-fonte" not in caplog.text


@pytest.fixture
def originais(vigia_de_rede):
    """As funções verdadeiras de socket, trocadas por mock: o nome da exceção resolve
    para um endereço de documentação."""
    mocks = {chave: mock.Mock() for chave in vigia_de_rede._originais}
    mocks[socket, "getaddrinfo"].return_value = [
        (socket.AF_INET, socket.SOCK_STREAM, 6, "", (IP_EXTERNO, 443))
    ]
    with mock.patch.dict(vigia_de_rede._originais, mocks):
        yield mocks


@pytest.mark.spec("TGV-COL-108")
def test_excecao_do_vigia_so_libera_o_host_e_os_enderecos_dele(
    vigia_de_rede, originais
):
    with socket.socket() as sock:
        with vigia_de_rede.excecao({HOST}):
            socket.getaddrinfo(HOST, 443)
            sock.connect((IP_EXTERNO, 443))
            with pytest.raises(raiz.ConexaoExternaBarrada):
                socket.getaddrinfo("outro.exemplo.invalid", 443)
            with pytest.raises(raiz.ConexaoExternaBarrada):
                sock.connect((OUTRO_IP, 443))
        with pytest.raises(raiz.ConexaoExternaBarrada):
            sock.connect((IP_EXTERNO, 443))
        with pytest.raises(raiz.ConexaoExternaBarrada):
            socket.getaddrinfo(HOST, 443)

    assert originais[socket.socket, "connect"].call_count == 1
    vigia_de_rede.tentativas.clear()


@pytest.mark.spec("TGV-COL-108")
def test_excecao_so_para_o_teste_marcado_e_so_pedida_pelo_m(settings):
    settings.TRANSFEREGOV_URL_BASE = "https://api-publica.transferegov.gestao.gov.br"
    marcado = SimpleNamespace(get_closest_marker=lambda nome: object())
    comum = SimpleNamespace(get_closest_marker=lambda nome: None)

    assert raiz.ExcecaoDoVigia.hosts(marcado) == {
        "api-publica.transferegov.gestao.gov.br"
    }
    assert raiz.ExcecaoDoVigia.hosts(comum) == set()
    assert raiz.ExcecaoDoVigia.pedida(
        SimpleNamespace(getoption=lambda nome: "transferegov_api_real")
    )
    assert not raiz.ExcecaoDoVigia.pedida(SimpleNamespace(getoption=lambda nome: ""))
