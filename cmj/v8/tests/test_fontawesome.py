"""Ícones do Font Awesome no v8 (docs/specs/v8/fontawesome.md)."""

import json
from pathlib import Path

import pytest
from django.template import Context, Template

from cmj.v8.services import s_fontawesome
from cmj.v8.services.s_fontawesome import (
    ArquivosDeIcones,
    IconePronto,
    IconesFontAwesome,
    TradutorDeNomes,
)

pytestmark = pytest.mark.django_db

RAIZ = Path(__file__).resolve().parents[3]

# Uma amostra pequena no formato que o build gera (_frontend/v8/build/fontawesome.mjs).
NOMES = {
    "versao": "7.3.1",
    "licenca": "CC BY 4.0, https://fontawesome.com/license/free",
    "apelidos": {"balance-scale": "scale-balanced", "info-circle": "circle-info"},
    "antigos": {
        "file-o": ["file", "regular"],
        "automobile": ["car", None],
        # no pacote, o nome antigo pode ser também um nome de hoje, de outro desenho
        "trash": ["trash-can", None],
    },
}
FAMILIAS = {
    "solid": {
        "gear": [512, 512, "M1 1h10v10H1z"],
        "scale-balanced": [640, 512, "M2 2h10v10H2z"],
        "circle-info": [512, 512, "M3 3h10v10H3z"],
        "bullhorn": [512, 512, "M4 4h10v10H4z"],
        "gavel": [576, 512, "M5 5h10v10H5z"],
        "sitemap": [576, 512, "M6 6h10v10H6z"],
        "file": [384, 512, "M7 7h10v10H7z"],
        "car": [512, 512, "M8 8h10v10H8z"],
        "trash": [448, 512, "M1 9z"],
        "trash-can": [448, 512, "M2 9z"],
    },
    "regular": {"file": [384, 512, "M9 9h10v10H9z"], "newspaper": [512, 512, "M0 1z"]},
    "brands": {"searchengin": [460, 512, "M1 2h3z"]},
}


def gravar_icones(pasta):
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / "nomes.json").write_text(json.dumps(NOMES))
    for familia, icones in FAMILIAS.items():
        (pasta / f"{familia}.json").write_text(json.dumps(icones))
    return pasta


@pytest.fixture
def icones_fa(tmp_path, settings):
    """Os arquivos de ícones de teste no lugar dos do build, para qualquer teste que
    desenhe um ícone."""
    settings.V8_FONTAWESOME_DIR = str(gravar_icones(tmp_path / "fontawesome"))
    ArquivosDeIcones._compartilhados.clear()
    yield settings.V8_FONTAWESOME_DIR
    ArquivosDeIcones._compartilhados.clear()


def icone(texto, icones_fa):
    return IconesFontAwesome(ArquivosDeIcones(icones_fa)).icone(texto)


def render(texto, **contexto):
    return Template("{% load v8_tags %}" + texto).render(Context(contexto))


# --- Ícones --------------------------------------------------------------------------


@pytest.mark.spec("V8-FA-001")
@pytest.mark.spec("V8-FA-002")
def test_build_gera_os_arquivos_do_pacote_oficial():
    """O passo do build e a dependência existem; o gerador tem o teste dele no vitest
    (_frontend/v8/tests/build/fontawesome.spec.js)."""
    pacote = json.loads((RAIZ / "_frontend/v8/package.json").read_text())
    assert pacote["dependencies"]["@fortawesome/fontawesome-free"].startswith("^7.")
    config = (RAIZ / "_frontend/v8/vite.config.js").read_text()
    assert "iconesFontAwesome(" in config
    # sem fonte de ícones nem biblioteca no JavaScript do v8
    fontes = "\n".join(
        arquivo.read_text()
        for arquivo in (RAIZ / "_frontend/v8/src").rglob("*")
        if arquivo.suffix in (".js", ".vue", ".css")
    )
    assert "@fortawesome" not in fontes


@pytest.mark.spec("V8-FA-004")
def test_nome_aceita_as_formas_gravadas_hoje(icones_fa):
    casos = {
        "fa-solid fa-gear": (512, "M1 1h10v10H1z"),
        "fas fa-gear": (512, "M1 1h10v10H1z"),
        "fa-gear": (512, "M1 1h10v10H1z"),
        "fa fa-gear": (512, "M1 1h10v10H1z"),
        "fas fa-sitemap fa-fw": (576, "M6 6h10v10H6z"),
        "fa-lg fa-solid fa-sitemap": (576, "M6 6h10v10H6z"),
        # apelido e nome do Font Awesome 4
        "fas fa-balance-scale": (640, "M2 2h10v10H2z"),
        "fas fa-info-circle": (512, "M3 3h10v10H3z"),
        "fa fa-file-o": (384, "M9 9h10v10H9z"),
        "fa fa-automobile": (512, "M8 8h10v10H8z"),
        # família dita e família achada quando o sólido não tem o ícone
        "fa-regular fa-newspaper": (512, "M0 1z"),
        "fa-brands fa-searchengin": (460, "M1 2h3z"),
        "fa-searchengin": (460, "M1 2h3z"),
        "FA-SOLID   FA-GEAR": (512, "M1 1h10v10H1z"),
        # o nome de hoje vem antes do nome do Font Awesome 4, como no CSS do pacote
        "fa-solid fa-trash": (448, "M1 9z"),
        "fa fa-trash": (448, "M1 9z"),
        # modificadores novos e o primeiro nome que existe
        "fa-2xs fa-gear": (512, "M1 1h10v10H1z"),
        "fa-classic fa-solid fa-gear": (512, "M1 1h10v10H1z"),
        "fa-float fa-spin-snap-4 fa-gear": (512, "M1 1h10v10H1z"),
        "fa-nada fa-gear": (512, "M1 1h10v10H1z"),
    }
    for texto, (largura, desenho) in casos.items():
        pronto = icone(texto, icones_fa)
        assert (pronto.largura, pronto.desenho) == (largura, desenho), texto
    # a família dita manda, mesmo quando outra tem o ícone; com ela, o nome do
    # Font Awesome 4 não vale
    assert icone("fa-regular fa-gear", icones_fa) is None
    assert icone("fa-regular fa-file-o", icones_fa) is None
    assert TradutorDeNomes().ler("fa-solid fa-fw") is None


@pytest.mark.spec("V8-FA-005")
@pytest.mark.spec("V8-FA-040")
def test_nome_desconhecido_ou_invalido_e_arquivo_ausente_nao_desenham(
    icones_fa, tmp_path, monkeypatch
):
    for texto in (
        "",
        None,
        "fa-solid",
        "fa-nao-existe",
        "fa-gear<script>",
        'fa-gear" onload="x',
        "fa-Gear_1",
        "fa-solid fa-../../etc",
    ):
        assert icone(texto, icones_fa) is None, texto
    avisos = []

    class Registro:
        def warning(self, mensagem, *argumentos):
            avisos.append(mensagem % argumentos)

        info = warning

    monkeypatch.setattr(s_fontawesome, "logger", Registro())
    vazio = IconesFontAwesome(ArquivosDeIcones(tmp_path / "vazio"))
    assert vazio.icone("fa-gear") is None
    assert icone("fa-nao-existe", icones_fa) is None
    assert any("indisponível" in aviso for aviso in avisos)
    assert not any("gear" in aviso or "nao-existe" in aviso for aviso in avisos)


@pytest.mark.spec("V8-FA-042")
def test_familia_e_lida_uma_vez_e_so_quando_pedida(icones_fa, monkeypatch):
    arquivos = ArquivosDeIcones(icones_fa)
    lidos = []
    original = ArquivosDeIcones._ler
    monkeypatch.setattr(
        ArquivosDeIcones,
        "_ler",
        lambda self, nome: lidos.append(nome) or original(self, nome),
    )
    icones = IconesFontAwesome(arquivos)
    icones.icone("fas fa-gear")
    icones.icone("fa-solid fa-gavel")
    assert lidos == ["nomes.json", "solid.json"]
    icones.icone("fab fa-searchengin")
    assert lidos == ["nomes.json", "solid.json", "brands.json"]
    # o repositório do processo é um só por pasta
    assert ArquivosDeIcones.from_settings() is ArquivosDeIcones.from_settings()


@pytest.mark.spec("V8-FA-003")
@pytest.mark.spec("V8-FA-041")
def test_tag_escreve_o_svg_decorativo_com_atribuicao(icones_fa):
    html = render('{% v8_fa "fas fa-balance-scale" %}')
    assert html == (
        '<svg class="v8-icone" viewBox="0 0 640 512" aria-hidden="true" focusable="false">'
        "<!-- Font Awesome Free 7.3.1 CC BY 4.0 -->"
        '<path fill="currentColor" d="M2 2h10v10H2z"/></svg>'
    )
    # com rótulo, é imagem com nome; o rótulo sai com escape
    rotulado = render('{% v8_fa "fa-gear" rotulo=r %}', r="Configurar <b>")
    assert 'role="img" aria-label="Configurar &lt;b&gt;"' in rotulado
    assert "aria-hidden" not in rotulado
    # o ícone já resolvido pelo serviço passa direto; o desconhecido não desenha nada
    pronto = IconePronto(largura=10, altura=20, desenho="M0 0z", versao="7.3.1")
    assert 'viewBox="0 0 10 20"' in render("{% v8_fa i %}", i=pronto)
    assert render('{% v8_fa "fa-nada" %}') == ""
    assert render("{% v8_fa i %}", i=None) == ""
    # nada de script, fonte ou endereço de outra origem
    assert "<script" not in html and "http" not in html.replace("fontawesome", "")


@pytest.mark.spec("V8-FA-006")
def test_dados_da_ilha_sao_o_desenho_e_nao_html(icones_fa):
    dados = icone("fas fa-gavel", icones_fa).dados()
    assert dados == {"largura": 576, "altura": 512, "desenho": "M5 5h10v10H5z"}
    componente = (RAIZ / "_frontend/v8/src/core/IconeFa.vue").read_text()
    assert "v-html" not in componente and "fetch" not in componente


@pytest.mark.spec("V8-FA-007")
def test_sprite_do_v8_continua_no_shell():
    sprite = (RAIZ / "_templates/v8/v8/shell/icones.html").read_text()
    assert sprite.count("<symbol") >= 28
    shell = (RAIZ / "_templates/v8/v8/layouts/_shell.html").read_text()
    assert "v8_fa" not in shell
