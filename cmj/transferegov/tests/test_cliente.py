"""Cliente da API (docs/specs/transferegov/coleta.md, TGV-COL-010 a 014, 022, 026, 101,
102 e 104)."""

import pytest
import requests

from cmj.transferegov.coleta.alcance import Consulta, MunicipioDaAbrangencia
from cmj.transferegov.coleta.catalogo import CatalogoDeFontes
from cmj.transferegov.coleta.cliente import (
    ClienteTransferegov,
    FalhaDaFonte,
    FiltroNaoPermitido,
    OrcamentoEsgotado,
)
from cmj.transferegov.tests.conftest import JATAI
from cmj.transferegov.tests.dubles import RespostaFalsa

pytestmark = pytest.mark.django_db

URL = "https://api-publica.transferegov.gestao.gov.br"
PROPOSTAS = "discricionarias/propostas"


@pytest.fixture
def cliente(api, relogio):
    return ClienteTransferegov(URL, 50, api, relogio)


@pytest.fixture
def consulta():
    fonte = CatalogoDeFontes.padrao().fonte(PROPOSTAS)
    municipio = MunicipioDaAbrangencia(JATAI, "Jataí", "GO")
    (consulta,) = fonte.alcance.consultas(fonte, municipio)
    return consulta


@pytest.mark.spec("TGV-COL-010", "TGV-COL-101")
def test_so_get_https_no_host_configurado_sem_redirecionamento(
    cliente, consulta, api, cenario
):
    cenario.propostas(JATAI)

    envelope = cliente.pagina(consulta, 1)

    (chamada,) = api.chamadas
    assert chamada.url == f"{URL}/{PROPOSTAS}"
    assert chamada.allow_redirects is False
    assert chamada.timeout == ClienteTransferegov.TEMPO_LIMITE
    assert chamada.params["cod_munic_ibge"] == str(JATAI)
    assert envelope.total_items == 1


@pytest.mark.parametrize("corpo", [b"[1, 2]", b"nao e json", b"\xff\xfe"])
@pytest.mark.spec("TGV-COL-010")
def test_resposta_que_nao_e_objeto_json_falha(cliente, api, corpo):
    api.responder_antes(PROPOSTAS, RespostaFalsa(200, corpo))

    with pytest.raises(FalhaDaFonte):
        cliente.obter(PROPOSTAS)


@pytest.mark.spec("TGV-COL-011")
def test_5xx_e_tentado_ate_tres_vezes_com_espera_crescente(cliente, api, relogio):
    api.responder_antes(PROPOSTAS, 503, 502)

    assert cliente.obter(PROPOSTAS)["total_items"] == 0

    assert len(api.chamadas) == 3
    assert [e for e in relogio.esperas if e >= 1] == [1.0, 2.0]


@pytest.mark.spec("TGV-COL-011")
def test_tres_falhas_de_servidor_ou_conexao_desistem(cliente, api):
    api.responder_antes(PROPOSTAS, 500, requests.ConnectionError(), requests.Timeout())

    with pytest.raises(FalhaDaFonte) as erro:
        cliente.obter(PROPOSTAS)

    assert len(api.chamadas) == 3
    assert "sem resposta" in erro.value.mensagem


@pytest.mark.parametrize("status", [404, 400, 302, 301])
@pytest.mark.spec("TGV-COL-011", "TGV-COL-101")
def test_4xx_e_redirecionamento_nao_sao_tentados_de_novo(cliente, api, status):
    api.responder_antes(PROPOSTAS, status)

    with pytest.raises(FalhaDaFonte) as erro:
        cliente.obter(PROPOSTAS)

    assert len(api.chamadas) == 1
    assert erro.value.codigo == status


@pytest.mark.parametrize(
    "dados",
    [
        {"total_pages": 1, "total_items": 1, "page_number": 1, "page_size": 200},
        {
            "data": {},
            "total_pages": 1,
            "total_items": 1,
            "page_number": 1,
            "page_size": 1,
        },
        {
            "data": [1],
            "total_pages": 1,
            "total_items": 1,
            "page_number": 1,
            "page_size": 1,
        },
        {
            "data": [],
            "total_pages": 1,
            "total_items": "1",
            "page_number": 1,
            "page_size": 1,
        },
        {"data": [], "total_pages": 1, "page_number": 1, "page_size": 1},
    ],
)
@pytest.mark.spec("TGV-COL-012")
def test_envelope_fora_do_esperado_falha(cliente, consulta, api, dados):
    api.responder_antes(PROPOSTAS, RespostaFalsa.json(dados))

    with pytest.raises(FalhaDaFonte):
        cliente.pagina(consulta, 1)


@pytest.mark.spec("TGV-COL-012")
def test_paginas_sao_lidas_de_200_em_200(cliente, consulta, api):
    cliente.pagina(consulta, 3)

    (chamada,) = api.chamadas
    assert chamada.params["tamanho_da_pagina"] == 200
    assert chamada.params["pagina"] == 3


@pytest.mark.spec("TGV-COL-013", "TGV-COL-104")
def test_pausa_entre_as_chamadas(cliente, relogio):
    cliente.obter(PROPOSTAS)
    cliente.obter(PROPOSTAS)

    assert relogio.esperas == [ClienteTransferegov.PAUSA]


@pytest.mark.spec("TGV-COL-013", "TGV-COL-104")
def test_resposta_acima_do_tamanho_maximo_e_recusada(cliente, api):
    cliente.TAMANHO_MAXIMO = 10
    api.responder_antes(PROPOSTAS, RespostaFalsa(200, b'{"data": [], "x": "123456"}'))

    with pytest.raises(FalhaDaFonte) as erro:
        cliente.obter(PROPOSTAS)

    assert "tamanho máximo" in erro.value.mensagem


@pytest.mark.spec("TGV-COL-014")
def test_user_agent_fixo_sem_dado_de_pessoa(cliente, api):
    cliente.obter(PROPOSTAS)

    (chamada,) = api.chamadas
    assert chamada.headers["User-Agent"] == ClienteTransferegov.USER_AGENT
    assert "@" not in chamada.headers["User-Agent"]


@pytest.mark.spec("TGV-COL-022")
def test_filtro_fora_do_catalogo_e_recusado_antes_da_chamada(cliente, consulta, api):
    errada = Consulta(consulta.fonte, (("codmunicibge", str(JATAI)),))

    with pytest.raises(FiltroNaoPermitido) as erro:
        cliente.pagina(errada, 1)

    assert "codmunicibge" in erro.value.mensagem
    assert api.chamadas == []


@pytest.mark.spec("TGV-COL-026", "TGV-COL-104")
def test_cliente_recusa_a_chamada_que_passaria_do_teto(api, relogio):
    cliente = ClienteTransferegov(URL, 2, api, relogio)
    cliente.obter(PROPOSTAS)
    cliente.obter(PROPOSTAS)

    with pytest.raises(OrcamentoEsgotado):
        cliente.obter(PROPOSTAS)

    assert len(api.chamadas) == 2


@pytest.mark.parametrize(
    "caminho",
    [
        "../etc/passwd",
        "discricionarias/propostas?cod_munic_ibge=1",
        "https://outro.exemplo.invalid/x",
        "//outro.exemplo.invalid/x",
        "Discricionarias/propostas",
        "discricionarias",
    ],
)
@pytest.mark.spec("TGV-COL-101")
def test_caminho_fora_do_formato_nao_sai(cliente, api, caminho):
    with pytest.raises(FalhaDaFonte):
        cliente.obter(caminho)

    assert api.chamadas == []


@pytest.mark.spec("TGV-COL-102")
def test_falha_nao_traz_o_conteudo_da_resposta(cliente, api):
    corpo = b'{"segredo": "conteudo-da-fonte"}'
    api.responder_antes(
        PROPOSTAS,
        RespostaFalsa(500, corpo),
        RespostaFalsa(500, corpo),
        RespostaFalsa(500, corpo),
    )

    with pytest.raises(FalhaDaFonte) as erro:
        cliente.obter(PROPOSTAS, pagina=2)

    assert "conteudo-da-fonte" not in str(erro.value)
    assert (
        erro.value.mensagem == f"{PROPOSTAS} página 2: resposta inesperada (HTTP 500)"
    )
