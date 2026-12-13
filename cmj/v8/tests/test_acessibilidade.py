"""Barra de acessibilidade do v8 (docs/specs/v8/barra-acessibilidade.md)."""

import re
from pathlib import Path

import pytest

from cmj.v8.services import s_global
from cmj.v8.tests.conftest import DIR_CSS_OFICIAL, cliente_http, html_de

pytestmark = pytest.mark.django_db

LAYOUTS_COM_SHELL = ("landing", "app_topbar", "app_sidebar")


def pagina(cookies=None, endereco="/v8/", usuario=None):
    cliente = cliente_http(usuario)
    for nome, valor in (cookies or {}).items():
        cliente.cookies[nome] = valor
    return html_de(cliente.get(endereco))


def barra(html):
    inicio = html.index('<nav class="v8-acess"')
    return html[inicio : html.index("</nav>", inicio)]


def tag_html(html):
    return re.search(r"<html[^>]*>", html).group(0)


@pytest.mark.spec("V8-ACE-001")
@pytest.mark.spec("V8-ACE-003")
def test_barra_e_a_primeira_regiao_dos_layouts_com_shell(superusuario):
    for layout in LAYOUTS_COM_SHELL:
        html = pagina(endereco=f"/v8/demo/layouts/{layout}/", usuario=superusuario)
        pular = html.index('class="v8-pular"')
        acessibilidade = html.index('<nav class="v8-acess"')
        faixa = html.index('class="v8-faixa"')
        topbar = html.index('<header class="v8-topbar"')
        # o link de pular continua o primeiro foco; a barra vem antes da faixa
        assert pular < acessibilidade < faixa < topbar, layout
    minimal = pagina(endereco="/v8/demo/layouts/minimal/", usuario=superusuario)
    assert "v8-acess" not in minimal


@pytest.mark.spec("V8-ACE-002")
@pytest.mark.spec("V8-ACE-004")
@pytest.mark.spec("V8-ACE-005")
@pytest.mark.spec("V8-ACE-007")
@pytest.mark.spec("V8-ACE-009")
@pytest.mark.spec("V8-ACE-013")
def test_barra_tem_o_painel_dos_atalhos_e_os_controles_com_as_teclas():
    html = barra(pagina())
    assert 'aria-label="Acessibilidade"' in html
    # o painel dos atalhos chega fechado, num <details>, que abre sem JavaScript
    assert '<details class="v8-acess-grupo">' in html
    painel = html[html.index("<details") : html.index("</details>")]
    controles = html[html.index("</details>") :]
    links = re.findall(
        r'<a class="v8-acess-atalho" href="([^"]+)" data-v8-tecla="(\d)"', painel
    )
    assert links == [
        ("#conteudo", "1"),
        ("/", "2"),
        ("/pesquisar/", "3"),
        ("/mapa-do-site", "4"),
        ("/fale-conosco", "9"),
        ("/acessibilidade", "0"),
    ]
    # os controles ficam fora do painel, sempre à vista, nesta ordem
    botoes = re.findall(
        r'data-v8-acao="([a-z-]+)"(?: data-v8-tecla="(\d)")?', controles
    )
    assert botoes == [
        ("fonte-menor", "5"),
        ("fonte-padrao", ""),
        ("fonte-maior", "6"),
        ("contraste", "8"),
        ("vlibras", "7"),
        ("modo", ""),
    ]
    assert "data-v8-acao" not in painel
    for nome in ("Alto contraste", "VLibras", "Modo escuro"):
        assert f'<span class="v8-acess-rotulo">{nome}</span>' in controles, nome
    for nome in ("Reduzir a letra", "Letra no tamanho padrão", "Aumentar a letra"):
        assert f'aria-label="{nome}"' in controles, nome
    # nenhuma tecla se repete, e o painel diz o número de todas
    teclas = re.findall(r'data-v8-tecla="(\d)"', html)
    assert sorted(teclas) == list("0123456789")
    assert sorted(re.findall(r"<kbd>(\d)</kbd>", painel)) == list("0123456789")
    # os itens que dependem de JavaScript ficam marcados para sumir sem ele
    for acao, _ in botoes:
        trecho = controles[: controles.index(f'data-v8-acao="{acao}"')]
        assert "v8-acess-com-js" in trecho[trecho.rindex("<li") :], acao
    assert "accesskey" not in html


@pytest.mark.spec("V8-ACE-013")
def test_em_tela_estreita_o_nome_do_controle_fica_so_para_o_leitor_de_tela():
    css = (DIR_CSS_OFICIAL / "shell.css").read_text("utf-8")
    regra = re.search(
        r"@media \(width < 64rem\) \{\s*\.v8-acess-itens \.v8-acess-rotulo \{([^}]*)\}",
        css,
    ).group(1)
    assert "clip-path: inset(50%);" in regra and "display: none" not in regra


@pytest.mark.spec("V8-ACE-010")
@pytest.mark.spec("V8-ACE-011")
@pytest.mark.spec("V8-ACE-012")
def test_contraste_ligado_entrega_o_tema_de_contraste_sem_perder_o_tema_escolhido():
    assert 'data-tema="oficial"' in tag_html(pagina())
    cookies = {"v8_tema": "verde", "v8_contraste": "ligado", "v8_modo": "escuro"}
    html = pagina(cookies)
    assert 'data-tema="contraste"' in tag_html(html)
    assert 'data-v8-tema-base="verde"' in barra(html)
    assert 'data-modo="escuro"' in tag_html(html)
    assert 'data-v8-tema-base="verde" aria-pressed="true"' in html

    desligado = pagina({"v8_tema": "verde", "v8_contraste": "desligado"})
    assert 'data-tema="verde"' in tag_html(desligado)
    assert 'data-v8-tema-base="verde" aria-pressed="false"' in desligado

    # a prévia de um tema continua mostrando o tema da prévia
    assert s_global.tema_em_vigor({"v8_contraste": "ligado"}, tema="terracota") == (
        "terracota"
    )
    assert s_global.preferencias({"v8_contraste": "ligado"})["tema_base"] == "oficial"


@pytest.mark.spec("V8-ACE-021")
@pytest.mark.spec("V8-ACE-031")
def test_fonte_e_vlibras_chegam_no_html_pelo_cookie():
    sem_cookie = tag_html(pagina())
    assert "data-fonte" not in sem_cookie and "data-vlibras" not in sem_cookie
    html = pagina({"v8_fonte": "125", "v8_vlibras": "ligado"})
    assert 'data-fonte="125"' in tag_html(html)
    assert 'data-vlibras="ligado"' in tag_html(html)
    assert 'data-v8-acao="vlibras" data-v8-tecla="7" aria-pressed="true"' in html
    # o tamanho padrão não emite o atributo
    assert "data-fonte" not in tag_html(pagina({"v8_fonte": "100"}))
    assert s_global.FONTES == ("87", "100", "112", "125", "150")


@pytest.mark.spec("V8-ACE-030")
@pytest.mark.spec("V8-ACE-051")
def test_html_do_django_nao_traz_o_script_do_vlibras():
    for cookies in ({}, {"v8_vlibras": "ligado"}):
        html = pagina(cookies)
        assert "vlibras.gov.br" not in html
        assert "vlibras-plugin" not in html


@pytest.mark.spec("V8-ACE-050")
def test_valor_fora_da_lista_e_ignorado():
    invalidos = {
        "v8_contraste": 'ligado" onload="alert(1)',
        "v8_fonte": '999"><script>',
        "v8_vlibras": "true",
        "v8_tema": "nao-existe",
    }
    preferencias = s_global.preferencias(invalidos)
    assert (
        preferencias["tema"],
        preferencias["tema_base"],
        preferencias["contraste"],
        preferencias["fonte"],
        preferencias["vlibras"],
    ) == ("oficial", "oficial", False, None, False)
    html = pagina(invalidos)
    marca = tag_html(html)
    assert 'data-tema="oficial"' in marca
    assert 'data-v8-tema-base="oficial"' in barra(html)
    assert "data-fonte" not in marca and "data-vlibras" not in marca
    assert "alert(1)" not in html and "999" not in marca


@pytest.mark.spec("V8-ACE-052")
@pytest.mark.spec("V8-ACE-053")
def test_barra_e_igual_para_todos_e_o_servidor_nao_grava_cookie(comum, superusuario):
    cliente = cliente_http()
    resposta = cliente.get("/v8/")
    assert not {"v8_contraste", "v8_fonte", "v8_vlibras"} & set(resposta.cookies)
    anonimo = barra(html_de(resposta))
    assert barra(pagina(usuario=comum)) == anonimo
    assert barra(pagina(usuario=superusuario)) == anonimo
    assert "comum" not in anonimo and "@" not in anonimo


@pytest.mark.spec("V8-ACE-020")
@pytest.mark.spec("V8-ACE-022")
def test_cada_passo_da_letra_e_um_percentual_do_tamanho_do_navegador():
    raiz = Path(__file__).resolve().parents[3]
    css = (raiz / "_frontend/v8/src/css/temas/oficial/shell.css").read_text()
    passos = dict(
        re.findall(r':root\[data-fonte="(\d+)"\] \{\s*font-size: ([\d.]+%);', css)
    )
    # o padrão não tem regra: vale o tamanho que o navegador informa, com o zoom dele
    assert passos == {"87": "87.5%", "112": "112.5%", "125": "125%", "150": "150%"}
    assert set(passos) | {s_global.FONTE_PADRAO} == set(s_global.FONTES)
    assert "px" not in "".join(passos.values())
