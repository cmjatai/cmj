"""Bloco de Acesso Rápido (docs/specs/cms/acesso-rapido.md)."""

import json
import re

import pytest
from django.contrib.auth.models import AnonymousUser, Group
from django.db import connection
from django.template.loader import render_to_string
from django.test import Client
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient

import sapl.api.urls  # noqa: F401  (registra os viewsets)
from cmj.cms.conferencia.acesso_rapido import ConferidorDeAcessoRapido
from cmj.cms.conferencia.conferencia import ResultadoDaConferencia
from cmj.cms.migrador.configuracao import PedidoDeExecucao
from cmj.cms.migrador.migrador import MigradorDoSigad
from cmj.cms.models import Atalho, Secao, Visibilidade
from cmj.cms.services.s_acesso_rapido import (
    AcessoRapidoPronto,
    BlocoDeAcessoRapido,
    MontadorDoAcessoRapido,
)
from cmj.cms.services.s_navegacao import (
    ATALHO,
    CABECALHO,
    GRUPO,
    SEPARADOR,
    ItemPronto,
)
from cmj.cms.tests.cenario import CenarioDoSigad
from cmj.cms.views.v_despachante import DespachanteDoPortal
from cmj.cms.views.v_ligados import DespachoDoCms
from cmj.globalrules import GROUP_SIGAD_VIEW_STATUS_RESTRITOS
from cmj.sigad.models import Classe, RelacionamentoEntreClasses
from cmj.v8.services import s_portal
from cmj.v8.tests.test_fontawesome import icones_fa  # noqa: F401

pytestmark = pytest.mark.django_db

TELA_DE_TRANSPARENCIA = 998
REDIRECIONA = Classe.CLASSE_REDIRECT
RESTRITA = Classe.STATUS_RESTRICT


def migrar():
    return MigradorDoSigad.from_settings(pedido=PedidoDeExecucao()).executar()


def secao_de(classe):
    return Secao.objects.get(origem_papel="sigad.classe", origem_id=classe.id)


def trecho(html, marca, fim):
    inicio = html.index(marca)
    return html[inicio : html.index(fim, inicio)]


def bloco_no_html(html):
    """Grupos e cartões do bloco escrito pelo Django, na ordem."""
    grupos = []
    for grupo in html.split('<section data-cms="grupo-de-acesso">')[1:]:
        titulo = re.search(r"<h\d>([^<]*)</h\d>", grupo).group(1)
        cartoes = re.findall(
            r'<li data-cms="cartao-de-acesso"><a href="([^"]*)"', grupo
        )
        grupos.append((titulo, cartoes))
    return grupos


def props_da_ilha(html):
    identificador = re.search(
        r'data-vue-island="cms-acesso-rapido" data-props-id="([^"]+)"', html
    ).group(1)
    corpo = re.search(
        rf'<script id="{identificador}" type="application/json">(.*?)</script>',
        html,
        re.S,
    ).group(1)
    return json.loads(corpo)


class Acessos:
    """O Acesso Rápido como no portal atual: grupos de serviço sob a raiz, com os itens
    por relação a classes da Transparência."""

    def __init__(self):
        s = self.sigad = CenarioDoSigad()
        pntp = {"pntp": True}
        tela = {"template_classe": TELA_DE_TRANSPARENCIA, **pntp}
        self.transparencia = s.classe("Transparencia", codigo=3, **tela)
        self.ouvidoria = s.classe(
            "Ouvidoria",
            pai=self.transparencia,
            codigo=1,
            perfil=REDIRECIONA,
            url_redirect="/ouvidoria",
            icon_classe="fa-solid fa-bullhorn",
            subtitle="Fale com a Câmara",
            **pntp,
        )
        # nível mais fundo: não entra no bloco
        s.classe(
            "Manifestação",
            pai=self.ouvidoria,
            codigo=1,
            perfil=REDIRECIONA,
            url_redirect="/manifestacao",
            **pntp,
        )
        self.webmail = s.classe(
            "Webmail",
            pai=self.transparencia,
            codigo=2,
            perfil=REDIRECIONA,
            url_redirect="https://mail.exemplo.invalid/",
            **pntp,
        )
        self.imprensa = s.classe(
            "Credenciamento",
            pai=self.transparencia,
            codigo=3,
            perfil=REDIRECIONA,
            url_redirect="/imprensa",
            visibilidade=RESTRITA,
            **pntp,
        )
        self.interna = s.classe(
            "Área interna", pai=self.transparencia, codigo=4, **tela
        )
        self.raiz = s.classe("Acesso Rapido", codigo=4, **tela)
        self.cidadaos = s.classe(
            "Cidadãos", pai=self.raiz, codigo=1, pntp_servico=True, **tela
        )
        self.servidores = s.classe(
            "Servidores", pai=self.raiz, codigo=2, pntp_servico=True, **tela
        )
        for grupo, classes in (
            (self.cidadaos, (self.ouvidoria, self.webmail, self.imprensa)),
            (self.servidores, (self.ouvidoria, self.interna)),
        ):
            for ordem, classe in enumerate(classes, 1):
                RelacionamentoEntreClasses.objects.create(
                    referente=grupo, referenciada=classe, ordem=ordem
                )
        assert self.raiz.slug == "acesso-rapido"


@pytest.fixture
def portal():
    portal = Acessos()
    migrar()
    return portal


@pytest.fixture
def leitor(django_user_model):
    usuario = django_user_model.objects.create_user(email="l@cms.teste", password="x")
    usuario.groups.add(Group.objects.get(name=GROUP_SIGAD_VIEW_STATUS_RESTRITOS))
    return django_user_model.objects.get(pk=usuario.pk)


@pytest.fixture
def superusuario(django_user_model):
    return django_user_model.objects.create_superuser(email="s@cms.teste", password="x")


@pytest.fixture
def abrir(superusuario, monkeypatch):
    monkeypatch.setattr(
        DespachanteDoPortal, "_despacho_padrao", DespachoDoCms().despacho()
    )

    def pedir(endereco, usuario=None, v8=True, **parametros):
        cliente = Client(HTTP_HOST="localhost")
        if usuario is not None:
            cliente.force_login(usuario)
        if v8:
            cliente.cookies[s_portal.COOKIE_PORTAL] = s_portal.cookie_ativar(
                superusuario
            )["value"]
        return cliente.get(f"/{endereco}", parametros)

    return pedir


# --- Bloco ---------------------------------------------------------------------------


@pytest.mark.spec("CMS-ARS-001")
@pytest.mark.spec("CMS-ARS-002")
@pytest.mark.spec("CMS-ARS-004")
@pytest.mark.spec("CMS-ARS-005")
@pytest.mark.spec("CMS-ARS-007")
def test_bloco_vem_da_navegacao_em_grupos_e_cartoes(portal):
    pronto = MontadorDoAcessoRapido().montar(AnonymousUser())
    assert pronto.titulo == "Acesso Rápido"
    assert [
        (grupo.rotulo, [(c.rotulo, c.url, c.externo) for c in grupo.cartoes])
        for grupo in pronto.grupos
    ] == [
        (
            "Cidadãos",
            [
                ("Ouvidoria", "/ouvidoria", False),
                ("Webmail", "https://mail.exemplo.invalid/", True),
            ],
        ),
        (
            "Servidores",
            [
                ("Ouvidoria", "/ouvidoria", False),
                ("Área interna", "/transparencia/area-interna", False),
            ],
        ),
    ]
    # o atalho que está nos dois grupos é o mesmo, e cada cartão tem o número do item
    ouvidorias = [grupo.cartoes[0] for grupo in pronto.grupos]
    assert len({cartao.id for cartao in ouvidorias}) == 2
    assert Atalho.objects.filter(origem_id=portal.ouvidoria.id).count() == 1


@pytest.mark.spec("CMS-ARS-002")
@pytest.mark.spec("CMS-ARS-003")
def test_so_atalhos_do_segundo_nivel_e_grupo_vazio_nao_aparece():
    def item(id, tipo=ATALHO, rotulo="", url="", filhos=()):
        return ItemPronto(id=id, tipo=tipo, rotulo=rotulo, url=url, filhos=filhos)

    itens = (
        item(
            1,
            GRUPO,
            "Cidadãos",
            filhos=(
                item(2, rotulo="Ouvidoria", url="/o", filhos=(item(3, url="/fundo"),)),
                item(4, CABECALHO, "Outros"),
                item(5, SEPARADOR),
            ),
        ),
        item(6, GRUPO, "Vazio", filhos=(item(7, CABECALHO, "Só cabeçalho"),)),
        item(8, SEPARADOR),
    )
    grupos = MontadorDoAcessoRapido().grupos(itens)
    assert [(g.rotulo, [c.id for c in g.cartoes]) for g in grupos] == [
        ("Cidadãos", [2])
    ]
    # sem navegação, o bloco é falso e o parcial não escreve nada
    assert not AcessoRapidoPronto(titulo="Acesso Rápido")
    html = render_to_string(
        "v8/partials/cms/acesso_rapido.html",
        {"acesso_rapido": AcessoRapidoPronto(), "com_titulo": True, "nivel": 2},
    )
    assert html.strip() == ""


# --- Onde aparece --------------------------------------------------------------------


@pytest.mark.spec("CMS-ARS-006")
@pytest.mark.spec("CMS-ARS-008")
@pytest.mark.spec("CMS-ARS-010")
@pytest.mark.spec("CMS-ARS-012")
@pytest.mark.spec("CMS-ARS-020")
@pytest.mark.spec("CMS-ARS-025")
@pytest.mark.spec("CMS-ARS-028")
@pytest.mark.spec("CMS-ARS-045")
def test_pagina_do_acesso_rapido_mostra_o_bloco_legivel_sem_javascript(
    portal, abrir, superusuario, icones_fa
):
    html = abrir("acesso-rapido", superusuario).content.decode()
    bloco = trecho(html, '<section data-cms="acesso-rapido"', "</main>")
    # o título é o da página, e o bloco não o repete; os grupos ficam em sequência
    assert re.findall(r"<h1>([^<]*)</h1>", html) == ["Acesso Rapido"]
    assert "<h2>" not in bloco.split('<section data-cms="grupo-de-acesso">')[0]
    assert bloco_no_html(bloco) == [
        ("Cidadãos", ["/ouvidoria", "https://mail.exemplo.invalid/"]),
        ("Servidores", ["/ouvidoria", "/transparencia/area-interna"]),
    ]
    # o que sai do portal leva a seta, com nome, e o sem ícone, o de documento
    # (CMS-ARS-016 e 025)
    assert (
        '<a href="https://mail.exemplo.invalid/" target="_blank" '
        'rel="noopener noreferrer"><svg class="v8-icone" aria-hidden="true">'
        '<use href="#v8-i-documento"></use></svg><span>Webmail'
        '<svg class="v8-icone" data-cms="externo" role="img" '
        'aria-label="abre em outra aba"><use href="#v8-i-externo"></use></svg>'
        "</span></a>"
    ) in bloco
    # sem subtítulo e sem link de operador, nem para o superusuário; o ícone do atalho
    # sai como SVG antes do rótulo, sem a classe gravada (docs/specs/v8/fontawesome.md)
    assert "Fale com a Câmara" not in bloco
    assert "fa-bullhorn" not in html and "subclasse" not in bloco
    assert re.search(
        r'<a href="/ouvidoria"><svg class="v8-icone" viewBox="0 0 512 512" '
        r'aria-hidden="true" focusable="false"><!--[^>]*-->'
        r'<path fill="currentColor" d="M4 4h10v10H4z"/></svg><span>Ouvidoria</span></a>',
        bloco,
    )
    # a ilha recebe os mesmos dados do HTML, nada a mais
    props = props_da_ilha(html)
    assert props["titulo"] == "Acesso Rápido"
    assert [
        (grupo["rotulo"], [cartao["url"] for cartao in grupo["cartoes"]])
        for grupo in props["grupos"]
    ] == bloco_no_html(bloco)
    primeiro = props["grupos"][0]["cartoes"][0]
    assert set(primeiro) == {"id", "rotulo", "url", "externo", "icone"}
    assert primeiro["icone"] == {
        "largura": 512,
        "altura": 512,
        "desenho": "M4 4h10v10H4z",
    }
    assert props["grupos"][0]["cartoes"][1]["icone"] is None
    # as categorias seguem a tela de Transparência, com a árvore
    html = abrir("acesso-rapido/cidadaos").content.decode()
    assert 'data-cms="acesso-rapido"' not in html
    assert 'data-cms="cartao-da-transparencia"' in html


@pytest.mark.spec("CMS-ARS-009")
@pytest.mark.spec("CMS-ARS-021")
@pytest.mark.spec("CMS-ARS-022")
def test_bloco_da_capa_tem_a_interface_de_bloco_e_titulos_no_nivel_recebido(portal):
    bloco = BlocoDeAcessoRapido()
    assert (bloco.NOME, bloco.ORDEM) == ("acesso-rapido", 8)
    dados = bloco.dados(AnonymousUser())
    html = render_to_string(
        bloco.PARCIAL,
        {"acesso_rapido": dados, "com_titulo": True, "nivel": 2, "nivel_do_grupo": 3},
    )
    assert '<h2 id="cms-acesso-rapido-titulo">Acesso Rápido</h2>' in html
    assert re.findall(r"<h3>([^<]*)</h3>", html) == ["Cidadãos", "Servidores"]
    # a página do Acesso Rápido usa o mesmo parcial
    pagina = render_to_string(
        "v8/partials/cms/transparencia_acesso_rapido.html", {"conteudo": dados}
    )
    assert bloco_no_html(pagina) == bloco_no_html(html)


# --- Segurança -----------------------------------------------------------------------


@pytest.mark.spec("CMS-ARS-040")
def test_item_que_o_usuario_nao_le_nao_sai_nem_no_html_nem_na_ilha(
    portal, abrir, leitor, superusuario, django_user_model
):
    Secao.objects.filter(pk=secao_de(portal.interna).pk).update(
        visibilidade=Visibilidade.RESTRITA, visibilidade_efetiva=Visibilidade.RESTRITA
    )
    sem_vinculo = django_user_model.objects.create_user(
        email="c@cms.teste", password="x"
    )
    for usuario, le in (
        (None, False),
        (sem_vinculo, False),
        (leitor, True),
        (superusuario, True),
    ):
        html = abrir("acesso-rapido", usuario).content.decode()
        bloco = trecho(html, '<section data-cms="acesso-rapido"', "</main>")
        assert ("Área interna" in bloco) is le
        assert (
            "Área interna" in json.dumps(props_da_ilha(html), ensure_ascii=False)
        ) is le
        # o item inativo não aparece para ninguém
        assert "Credenciamento" not in html


@pytest.mark.spec("CMS-ARS-041")
def test_nenhuma_rota_nova_e_a_navegacao_segue_fora_do_publico(portal):
    for model in ("navegacao", "itemdenavegacao", "atalho"):
        assert APIClient().get(f"/api/cms/{model}/").status_code in (401, 403)


@pytest.mark.spec("CMS-ARS-042")
@pytest.mark.spec("CMS-ARS-044")
def test_nenhum_parametro_escolhe_o_bloco_e_a_resposta_e_privada(portal, abrir):
    sem = abrir("acesso-rapido")
    com = abrir("acesso-rapido", aba="grupo-1", grupo="Servidores", navegacao="menu")
    assert bloco_no_html(sem.content.decode()) == bloco_no_html(com.content.decode())
    assert "private" in sem["Cache-Control"]


@pytest.mark.spec("CMS-ARS-043")
def test_rotulo_hostil_sai_com_escape_no_html_e_nas_propriedades(portal, abrir):
    hostil = '<img src=x onerror="alert(1)">'
    Atalho.objects.filter(origem_id=portal.webmail.id).update(rotulo=hostil)
    html = abrir("acesso-rapido").content.decode()
    assert hostil not in html
    assert "&lt;img src=x" in html
    assert "\\u003Cimg" in html
    assert any(
        cartao["rotulo"] == hostil
        for grupo in props_da_ilha(html)["grupos"]
        for cartao in grupo["cartoes"]
    )


@pytest.mark.spec("CMS-ARS-046")
def test_montar_o_bloco_custa_um_numero_fixo_de_consultas(portal):
    def medir():
        with CaptureQueriesContext(connection) as consultas:
            MontadorDoAcessoRapido().montar(AnonymousUser())
        return len(consultas)

    antes = medir()
    for codigo in range(10, 16):
        classe = portal.sigad.classe(
            f"Serviço {codigo}",
            pai=portal.transparencia,
            codigo=codigo,
            perfil=REDIRECIONA,
            url_redirect=f"/servico-{codigo}",
            pntp=True,
        )
        RelacionamentoEntreClasses.objects.create(
            referente=portal.cidadaos, referenciada=classe, ordem=codigo
        )
    migrar()
    assert medir() == antes


# --- Conferência ---------------------------------------------------------------------


class RespostaDeTeste:
    def __init__(self, texto, status_code=200):
        self.text, self.status_code = texto, status_code


class ColetorDeTeste:
    """A capa atual é o template do bloco dela, renderizado como ela o renderiza; o
    v8 é pedido ao servidor de teste."""

    def __init__(self, abrir):
        self.abrir = abrir

    def pedir(self, endereco, v8):
        if not v8:
            return RespostaDeTeste(
                render_to_string(
                    "path/pagina_inicial_servicos.html", {"user": AnonymousUser()}
                )
            )
        resposta = self.abrir(endereco)
        return RespostaDeTeste(resposta.content.decode(), resposta.status_code)


@pytest.mark.spec("CMS-ARS-030")
@pytest.mark.spec("CMS-ARS-031")
def test_conferencia_compara_os_dados_e_a_tela_com_a_capa_atual(portal, abrir):
    resultado = ResultadoDaConferencia()
    ConferidorDeAcessoRapido(ColetorDeTeste(abrir)).comparar(resultado)
    assert resultado.diferencas == []
    assert resultado.contagens["acesso_rapido_cartoes_no_cms"] == 4
    assert resultado.contagens["acesso_rapido_cartoes_na_capa_atual"] == 4
    # a diferença é apontada, com o cartão
    Classe.objects.filter(pk=portal.webmail.pk).update(apelido="Correio")
    resultado = ResultadoDaConferencia()
    ConferidorDeAcessoRapido(ColetorDeTeste(abrir)).comparar(resultado)
    assert {(d.campo, d.detalhe) for d in resultado.diferencas} == {
        (
            "dados",
            "Cidadãos, cartão 2: ('Correio', 'https://mail.exemplo.invalid/') e "
            "('Webmail', 'https://mail.exemplo.invalid/')",
        ),
        (
            "tela",
            "Cidadãos, cartão 2: ('Correio', 'https://mail.exemplo.invalid/') e "
            "('Webmail', 'https://mail.exemplo.invalid/')",
        ),
    }
