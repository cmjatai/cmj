"""Rota pública de mídia (docs/specs/core/midia-publica.md)."""

from urllib.parse import unquote

import pytest
from django.test import Client, override_settings

pytestmark = pytest.mark.django_db

LOCAL = "/mediaredirect/"


@pytest.fixture
def pede():
    """Pede um endereço como anônimo, fora do DEBUG, como na produção."""

    def _pede(endereco):
        # o cliente de teste decodifica o endereço uma vez, como o servidor WSGI
        with override_settings(DEBUG=False):
            return Client().get(f"/media/{endereco}")

    return _pede


@pytest.mark.portal
@pytest.mark.spec("CORE-MID-001")
@pytest.mark.parametrize(
    "endereco, caminho",
    [
        ("sapl/public/casa/logo.png", "sapl/public/casa/logo.png"),
        (
            # miniatura: a vírgula do nome vem codificada no endereço
            "sapl/public/parlamentar/1/a.jpg.128x128_q85_box-0%2C0%2C64%2C64_crop.jpg",
            "sapl/public/parlamentar/1/a.jpg.128x128_q85_box-0,0,64,64_crop.jpg",
        ),
        ("sapl/public/norma/ata..pdf", "sapl/public/norma/ata..pdf"),
        ("sapl/public/a%20b.pdf", "sapl/public/a b.pdf"),
        ("sapl/public/a%C3%A7%C3%A3o.pdf", "sapl/public/ação.pdf"),
        ("sapl/public/a%3Fb%23c.pdf", "sapl/public/a?b#c.pdf"),
        ("sapl/public/100%25.pdf", "sapl/public/100%.pdf"),
    ],
)
def test_midia_publica_e_entregue_pelo_servidor_web(pede, endereco, caminho):
    resposta = pede(endereco)

    assert resposta.status_code == 200
    entregue = resposta["X-Accel-Redirect"]
    assert entregue.startswith(LOCAL)
    # o servidor web decodifica o cabeçalho e chega ao mesmo caminho conferido
    assert unquote(entregue.removeprefix(LOCAL)) == caminho
    assert entregue.isascii()
    assert "?" not in entregue and "#" not in entregue


@pytest.mark.spec("CORE-MID-002")
@pytest.mark.parametrize(
    "endereco",
    [
        "cmj/private/draftmidia/1/1/000000001.pdf",
        "sapl/private/proposicao/_/1/a.pdf",
        "original__sapl/private/proposicao/_/1/a.pdf",
        "cmj/%70rivate/a.pdf",
    ],
)
def test_midia_privada_nao_sai_pela_rota_publica(pede, endereco):
    resposta = pede(endereco)

    assert resposta.status_code == 404
    assert "X-Accel-Redirect" not in resposta


@pytest.mark.portal
@pytest.mark.spec("CORE-MID-004")
@pytest.mark.parametrize(
    "endereco, status",
    [
        ("original__sapl/public/normajuridica/1/a.pdf", 404),
        ("original__cmj/public/a.pdf", 404),
        ("/original__sapl/public/a.pdf", 404),
        ("./original__sapl/public/a.pdf", 404),
        ("sapl/public/normajuridica/1/a.pdf", 200),
        ("sapl/public/copia_original__a.pdf", 200),
    ],
)
def test_copia_original_nao_sai_pela_rota_publica(pede, endereco, status):
    resposta = pede(endereco)

    assert resposta.status_code == status
    assert ("X-Accel-Redirect" in resposta) == (status == 200)


@pytest.mark.spec("CORE-MID-003")
@pytest.mark.parametrize(
    "endereco",
    [
        "cmj/%2570rivate/a.pdf",
        "cmj/%25%37%30rivate/a.pdf",
        "cmj/%252570rivate/a.pdf",
        "sapl/%2570ublic/casa/logo.png",
        "sapl/public/%252e%252e/a.pdf",
        "sapl/public/../a.pdf",
        "sapl/public/%2E%2E/a.pdf",
        "..",
        "sapl/public/a%0Db.pdf",
        "sapl/public/a%00.pdf",
        "sapl/public%5Ca.pdf",
    ],
)
@pytest.mark.parametrize("debug", [False, True])
def test_caminho_que_admite_mais_de_uma_leitura_e_recusado(endereco, debug):
    with override_settings(DEBUG=debug):
        resposta = Client().get(f"/media/{endereco}")

    assert resposta.status_code == 404
    assert "X-Accel-Redirect" not in resposta
