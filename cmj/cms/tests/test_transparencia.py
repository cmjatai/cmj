"""Tela das seções de Transparência (docs/specs/cms/transparencia.md)."""

import re

import pytest
from django.contrib.auth.models import AnonymousUser, Group
from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from rest_framework.test import APIClient

import sapl.api.urls  # noqa: F401  (registra os viewsets)
from cmj.cms.conferencia.conferencia import ResultadoDaConferencia
from cmj.cms.conferencia.navegacao import ConferidorDeNavegacao
from cmj.cms.conferencia.transparencia import (
    ArvoreDoPortalAtual,
    ConferidorDaTransparencia,
)
from cmj.cms.migrador.configuracao import PedidoDeExecucao
from cmj.cms.migrador.migrador import MigradorDoSigad
from cmj.cms.models import (
    Atalho,
    Caminho,
    ItemDeNavegacao,
    Pagina,
    Secao,
    Visibilidade,
)
from cmj.cms.services.s_caminhos import ResolvedorDeCaminhos
from cmj.cms.services.s_transparencia import (
    ConteudosDaTransparencia,
    GrupoDaTransparencia,
    MontadorDaTransparencia,
    TextoDaBusca,
)
from cmj.cms.tests.cenario import CenarioDoSigad
from cmj.cms.views.v_despachante import DespachanteDoPortal
from cmj.cms.views.v_ligados import DespachoDoCms
from cmj.globalrules import GROUP_SIGAD_VIEW_STATUS_RESTRITOS
from cmj.sigad.models import Classe, Documento, RelacionamentoEntreClasses
from cmj.v8.services import s_portal
from cmj.v8.tests.test_fontawesome import icones_fa  # noqa: F401

pytestmark = pytest.mark.django_db

TELA_DE_TRANSPARENCIA = 998
REDIRECIONA = Classe.CLASSE_REDIRECT
RESTRITA = Classe.STATUS_RESTRICT
SUBTITULO_LONGO = (
    "<p>" + "Repasse mensal ao Legislativo. " * 12 + "<strong>Fim do aviso</strong></p>"
)


def migrar():
    return MigradorDoSigad.from_settings(pedido=PedidoDeExecucao()).executar()


def secao_de(classe):
    return Secao.objects.get(origem_papel="sigad.classe", origem_id=classe.id)


def cartoes(html):
    """Rótulo e endereço de cada cartão, na ordem."""
    return re.findall(r'data-cms="rotulo"><a href="([^"]*)"[^>]*>([^<]*)</a>', html)


def rotulos(html):
    return [rotulo for _url, rotulo in cartoes(html)]


def trecho(html, marca, fim):
    inicio = html.index(marca)
    return html[inicio : html.index(fim, inicio)]


class Transparencias:
    """A árvore PNTP da Transparência, com categorias, itens por relação, documento
    marcado, seção restrita e seção com destino."""

    def __init__(self):
        s = self.sigad = CenarioDoSigad()
        pntp = {"pntp": True}
        tela = {"template_classe": TELA_DE_TRANSPARENCIA, **pntp}
        self.raiz = s.classe("Transparencia", codigo=3, **tela)
        self.licitacoes = s.classe(
            "Licitações",
            pai=self.raiz,
            codigo=1,
            perfil=REDIRECIONA,
            url_redirect="https://licita.exemplo.invalid/",
            atricon="5.2",
            icon_classe="fa-gavel",
            **pntp,
        )
        self.receitas = s.classe("Receitas", pai=self.raiz, codigo=2, **tela)
        self.duodecimo = s.classe(
            "Duodécimo",
            pai=self.receitas,
            codigo=1,
            perfil=REDIRECIONA,
            url_redirect="https://portal.exemplo.invalid/duodecimo",
            atricon="1.1",
            subtitle=SUBTITULO_LONGO,
            descricao="<p>Valor <script>alert(1)</script>do duodécimo</p>",
            **pntp,
        )
        self.arrecadacao = s.classe(
            "Arrecadação",
            pai=self.receitas,
            codigo=2,
            perfil=REDIRECIONA,
            url_redirect="/receitas/arrecadacao?ano=2026",
            **pntp,
        )
        self.despesas = s.classe("Despesas", pai=self.raiz, codigo=3, **tela)
        self.diarias = s.classe(
            "Diárias",
            pai=self.despesas,
            codigo=1,
            perfil=REDIRECIONA,
            url_redirect="/diarias",
            **pntp,
        )
        # o duodécimo também está nas despesas, por relação
        RelacionamentoEntreClasses.objects.create(
            referente=self.despesas, referenciada=self.duodecimo, ordem=1
        )
        self.planejamento = s.classe("Planejamento", pai=self.raiz, codigo=4, **tela)
        self.relatorio = s.pagina_simples(
            self.planejamento, "Relatório de Gestão", pntp=True
        )
        self.rascunho = s.pagina_simples(
            self.planejamento,
            "Rascunho",
            pntp=True,
            visibilidade=Documento.STATUS_RESTRICT,
        )
        self.interna = s.classe(
            "Interna", pai=self.raiz, codigo=5, visibilidade=RESTRITA, **tela
        )
        s.classe(
            "Sigilo",
            pai=self.interna,
            codigo=1,
            perfil=REDIRECIONA,
            url_redirect="/sigilo",
            **pntp,
        )
        self.convenios = s.classe(
            "Convênios", pai=self.raiz, codigo=6, url_redirect="/transparencia", **tela
        )
        # seção de Transparência fora de toda navegação
        self.avulsa = s.classe("Avulsa", template_classe=TELA_DE_TRANSPARENCIA)
        assert self.raiz.slug == "transparencia"

    def endereco(self, classe):
        return Caminho.objects.get(canonico=True, secao=secao_de(classe)).endereco


@pytest.fixture
def portal():
    portal = Transparencias()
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


# --- Despacho ------------------------------------------------------------------------


@pytest.mark.spec("CMS-TRA-001")
@pytest.mark.spec("CMS-TRA-002")
@pytest.mark.spec("CMS-TRA-003")
@pytest.mark.spec("CMS-TRA-060")
def test_secoes_de_transparencia_abrem_pela_tela_dela_com_acesso_por_perfil(
    portal, abrir, leitor, django_user_model
):
    resolvedor = ResolvedorDeCaminhos()
    for classe in (portal.raiz, portal.receitas, portal.avulsa):
        alvo = resolvedor.resolver(portal.endereco(classe), AnonymousUser())
        assert alvo.tipo == "secao:transparencia"
        resposta = abrir(portal.endereco(classe))
        assert resposta.status_code == 200
        assert 'data-cms="transparencia"' in resposta.content.decode()
    # a seção com destino leva a ele, como as demais seções
    resposta = abrir(portal.endereco(portal.convenios))
    assert (resposta.status_code, resposta["Location"]) == (302, "/transparencia")
    # a restrita é endereço inexistente para quem não a lê, sem título nem destino
    sem_vinculo = django_user_model.objects.create_user(
        email="c@cms.teste", password="x"
    )
    interna = portal.endereco(portal.interna)
    for usuario in (None, sem_vinculo):
        resposta = abrir(interna, usuario)
        assert resposta.status_code == 404
        assert "Interna" not in resposta.content.decode()
    assert abrir(interna, leitor).status_code == 200
    # a seção com página de capa abre a página de capa, como hoje
    secao = secao_de(portal.despesas)
    secao.capa = Pagina.objects.get(origem_id=portal.relatorio.id)
    secao.save()
    alvo = resolvedor.resolver(portal.endereco(portal.despesas), AnonymousUser())
    assert alvo.tipo == "pagina"


# --- Árvore --------------------------------------------------------------------------


@pytest.mark.spec("CMS-TRA-010")
@pytest.mark.spec("CMS-TRA-012")
@pytest.mark.spec("CMS-TRA-013")
@pytest.mark.spec("CMS-TRA-014")
@pytest.mark.spec("CMS-TRA-016")
def test_raiz_e_categoria_mostram_a_arvore_da_navegacao_agrupada(portal, abrir):
    html = abrir("transparencia").content.decode()
    # os itens logo abaixo da raiz vêm primeiro, sem título; depois cada categoria; o
    # duodécimo, que está em duas categorias, aparece nas duas
    assert rotulos(html) == [
        "Licitações",
        "Convênios",
        "Duodécimo",
        "Arrecadação",
        "Duodécimo",
        "Diárias",
        "Relatório de Gestão",
    ]
    conteudo = html.split('data-cms="transparencia-conteudo"')[1]
    assert re.findall(r"<h2><a href=\"([^\"]+)\">([^<]+)</a></h2>", conteudo) == [
        ("/transparencia/receitas", "Receitas"),
        ("/transparencia/despesas", "Despesas"),
        ("/transparencia/planejamento", "Planejamento"),
    ]
    # o menu: a raiz e as categorias, aninhadas, com a raiz marcada na tela dela
    menu = trecho(html, 'data-cms="categorias"', "</nav>")
    assert re.findall(r'<a href="([^"]+)"( aria-current="page")?>', menu) == [
        ("/transparencia", ' aria-current="page"'),
        ("/transparencia/receitas", ""),
        ("/transparencia/despesas", ""),
        ("/transparencia/planejamento", ""),
    ]
    # na categoria, a árvore são só os itens abaixo dela, e ela sai marcada no menu
    html = abrir("transparencia/despesas").content.decode()
    assert rotulos(html) == ["Duodécimo", "Diárias"]
    menu = trecho(html, 'data-cms="categorias"', "</nav>")
    assert re.findall(r'<a href="([^"]+)" aria-current="page">', menu) == [
        "/transparencia/despesas"
    ]
    # a trilha é a das seções, com o título da seção por último
    trilha = trecho(html, '<nav class="v8-trilha"', "</nav>")
    assert "/transparencia" in trilha and "Despesas" in trilha
    assert "<title>Despesas" in html


@pytest.mark.spec("CMS-TRA-011")
@pytest.mark.spec("CMS-TRA-061")
def test_secao_sem_arvore_mostra_o_aviso_e_o_inativo_nao_aparece(
    portal, abrir, leitor, superusuario
):
    html = abrir(portal.endereco(portal.avulsa)).content.decode()
    assert "Não há itens nesta seção." in html
    assert 'data-cms="categorias"' not in html
    # o item da classe restrita é inativo: nem no menu, nem nos cartões, nem na busca,
    # para nenhum perfil fora das telas de operador
    for usuario in (None, leitor, superusuario):
        html = abrir("transparencia", usuario).content.decode()
        assert "Interna" not in html and "Sigilo" not in html
        html = abrir("transparencia", usuario, search="sigilo").content.decode()
        assert "Nada foi achado" in html
    html = abrir(portal.endereco(portal.interna), leitor).content.decode()
    assert "Não há itens nesta seção." in html


class ConteudoDeTeste:
    """Outro conteúdo, como o bloco de Acesso Rápido que a D17 registra."""

    PARCIAL = "v8/partials/cms/transparencia_grupos.html"

    def de(self, raiz, cartao):
        return (GrupoDaTransparencia((cartao(raiz.itens[0]),), titulo="Só o primeiro"),)


@pytest.mark.spec("CMS-TRA-017")
def test_conteudo_principal_da_raiz_e_trocavel_por_navegacao(portal):
    conteudos = ConteudosDaTransparencia().registrar("transparencia", ConteudoDeTeste())
    montador = MontadorDaTransparencia(conteudos=conteudos)
    raiz = montador.montar(secao_de(portal.raiz), AnonymousUser())
    assert [grupo.titulo for grupo in raiz.conteudo] == ["Só o primeiro"]
    # a categoria segue a regra geral, com a árvore
    categoria = montador.montar(secao_de(portal.despesas), AnonymousUser())
    assert [c.rotulo for grupo in categoria.conteudo for c in grupo.cartoes] == [
        "Duodécimo",
        "Diárias",
    ]
    # sem registro, a raiz mostra a árvore
    padrao = MontadorDaTransparencia().montar(secao_de(portal.raiz), AnonymousUser())
    assert len(padrao.conteudo) == 4


@pytest.mark.spec("CMS-TRA-015")
def test_parametro_categoria_e_ignorado(portal, abrir):
    sem = abrir("transparencia").content.decode()
    com = abrir("transparencia", categoria=str(portal.despesas.id)).content.decode()
    assert cartoes(com) == cartoes(sem)


# --- Cartão --------------------------------------------------------------------------


@pytest.mark.spec("CMS-TRA-020")
@pytest.mark.spec("CMS-TRA-021")
@pytest.mark.spec("CMS-TRA-022")
@pytest.mark.spec("CMS-TRA-023")
@pytest.mark.spec("CMS-TRA-024")
@pytest.mark.spec("CMS-TRA-063")
def test_cartao_mostra_codigo_subtitulo_e_descricao_e_leva_ao_alvo(
    portal, abrir, superusuario, icones_fa
):
    html = abrir("transparencia/receitas", superusuario).content.decode()
    duodecimo = trecho(html, '<li data-cms="cartao-da-transparencia">', "</li>")
    assert '<span data-cms="codigo-de-transparencia">1.1</span>' in duodecimo
    # o subtítulo é HTML saneado e sem corte; a descrição perde o script
    assert "Repasse mensal ao Legislativo. " * 12 in duodecimo
    assert "<strong>Fim do aviso</strong>" in duodecimo
    assert "Valor do duodécimo" in duodecimo and "alert(1)" not in html
    # o link leva direto ao destino, e o de fora abre em outra aba
    assert (
        '<a href="https://portal.exemplo.invalid/duodecimo" target="_blank" '
        'rel="noopener noreferrer">Duodécimo</a>'
    ) in duodecimo
    assert ("/receitas/arrecadacao?ano=2026", "Arrecadação") in cartoes(html)
    assert f"/{portal.arrecadacao.slug}" not in html
    # o ícone do atalho sai como SVG antes do rótulo, sem a classe gravada
    # (docs/specs/v8/fontawesome.md); sem link de operador, nem para o superusuário
    html = abrir("transparencia", superusuario).content.decode()
    assert "fa-gavel" not in html
    licitacoes = trecho(html, 'href="https://licita.exemplo.invalid/"', "</a>")
    assert '<svg class="v8-icone" viewBox="0 0 576 512"' in licitacoes
    assert licitacoes.endswith("</svg>Licitações")
    assert reverse("cmj.sigad:subclasse_list", args=[portal.raiz.id]) not in html
    assert "Adicionar item" not in html


# --- Busca ---------------------------------------------------------------------------


@pytest.mark.spec("CMS-TRA-030")
@pytest.mark.spec("CMS-TRA-031")
@pytest.mark.spec("CMS-TRA-032")
@pytest.mark.spec("CMS-TRA-034")
def test_busca_sem_acento_em_todos_os_campos_com_todas_as_palavras(portal, abrir):
    html = abrir("transparencia").content.decode()
    formulario = trecho(html, '<form data-cms="busca-da-transparencia"', "</form>")
    assert 'method="get" action="/transparencia"' in formulario
    assert 'name="search" value=""' in formulario
    casos = {
        "DIARIAS": ["Diárias"],
        "duodécimo": ["Duodécimo"],
        "1.1": ["Duodécimo"],
        "legislativo aviso": ["Duodécimo"],
        "valor": ["Duodécimo"],
        "arrecadacao 2026": [],
        "gestão": ["Relatório de Gestão"],
    }
    for texto, achados in casos.items():
        html = abrir("transparencia", search=texto).content.decode()
        # o atalho que está em duas categorias sai uma vez só, com a primeira
        assert rotulos(html) == achados, texto
        assert f'name="search" value="{texto}"' in html
        if achados:
            assert f"{len(achados)} item achado para “{texto}”" in html
        else:
            assert f"Nada foi achado para “{texto}”." in html
        # o menu de categorias continua na tela
        assert 'data-cms="categorias"' in html
    html = abrir("transparencia", search="duodecimo").content.decode()
    assert '<p data-cms="categoria-do-cartao">Receitas</p>' in html
    # na tela de uma categoria, a busca fica nela
    html = abrir("transparencia/despesas", search="arrecadacao").content.decode()
    assert "Nada foi achado" in html


@pytest.mark.spec("CMS-TRA-033")
@pytest.mark.spec("CMS-TRA-062")
def test_texto_buscado_e_conferido_e_nunca_vai_ao_banco(portal, abrir):
    assert TextoDaBusca.de(None).vazia and TextoDaBusca.de("   ").vazia
    longo = TextoDaBusca.de("x" * 150 + " y")
    assert longo.texto == "x" * 100
    assert TextoDaBusca.de("di\x00árias\n").texto == "di árias"
    assert TextoDaBusca.de("Diárias").palavras == ("DIARIAS",)
    # texto vazio dá a tela sem busca; nenhum texto faz a tela responder erro
    html = abrir("transparencia", search="   ").content.decode()
    assert 'data-cms="resultado-da-busca"' not in html
    for texto in ("<script>alert(1)</script>", "%' OR 1=1 --", "\x00\x1f", "ç" * 500):
        with CaptureQueriesContext(connection) as consultas:
            resposta = abrir("transparencia", search=texto)
        assert resposta.status_code == 200
        assert "<script>alert(1)" not in resposta.content.decode()
        assert all(
            texto[:20] not in consulta["sql"] for consulta in consultas.captured_queries
        )


# --- Documentos marcados como PNTP ---------------------------------------------------


@pytest.mark.spec("CMS-TRA-040")
@pytest.mark.spec("CMS-TRA-041")
@pytest.mark.spec("CMS-TRA-067")
def test_documento_pntp_vira_item_abaixo_da_classe_dele(portal, abrir):
    pagina = Pagina.objects.get(
        origem_papel="sigad.documento", origem_id=portal.relatorio.id
    )
    item = ItemDeNavegacao.objects.get(
        origem_papel="sigad.documento:transparencia", origem_id=portal.relatorio.id
    )
    assert item.pai.atalho.secao == secao_de(portal.planejamento)
    assert (item.atalho.pagina, item.atalho.caminho, item.atalho.externo) == (
        pagina,
        "",
        "",
    )
    # só o documento público vira item
    assert not ItemDeNavegacao.objects.filter(origem_id=portal.rascunho.id).exists()
    endereco = Caminho.objects.get(canonico=True, pagina=pagina).endereco
    assert (f"/{endereco}", "Relatório de Gestão") in cartoes(
        abrir("transparencia/planejamento").content.decode()
    )
    # a página que o usuário não lê não é entregue: o item sai com ela
    Pagina.objects.filter(pk=pagina.pk).update(visibilidade=Visibilidade.RESTRITA)
    assert "Relatório de Gestão" not in abrir("transparencia").content.decode()
    Pagina.objects.filter(pk=pagina.pk).update(visibilidade=Visibilidade.PUBLICA)
    # a cópia é repetível, e o documento que perde a marca perde o item e o atalho
    assert migrar().gravacoes == 0
    Documento.objects.filter(pk=portal.relatorio.pk).update(pntp=False)
    migrar()
    assert not ItemDeNavegacao.objects.filter(
        origem_papel__startswith="sigad.documento:"
    ).exists()
    assert not Atalho.objects.filter(origem_papel="sigad.documento.atalho").exists()


@pytest.mark.spec("CMS-TRA-021")
def test_subtitulo_do_atalho_e_copiado_como_html_saneado_sem_corte(portal):
    atalho = Atalho.objects.get(
        origem_papel="sigad.classe.atalho", origem_id=portal.duodecimo.id
    )
    assert len(atalho.subtitulo) > 250
    assert atalho.subtitulo.endswith("<strong>Fim do aviso</strong></p>")


# --- Segurança e custo ---------------------------------------------------------------


@pytest.mark.spec("CMS-TRA-064")
def test_resposta_nao_entra_em_cache_compartilhado(portal, abrir, leitor):
    for usuario in (None, leitor):
        resposta = abrir("transparencia", usuario)
        assert "private" in resposta["Cache-Control"]
    assert "private" in abrir(portal.endereco(portal.interna), leitor)["Cache-Control"]


@pytest.mark.spec("CMS-TRA-065")
def test_tela_faz_um_numero_fixo_de_consultas(portal):
    montador = MontadorDaTransparencia()

    def medir(texto=""):
        with CaptureQueriesContext(connection) as consultas:
            montador.montar(
                secao_de(portal.raiz), AnonymousUser(), busca=TextoDaBusca.de(texto)
            )
        return len(consultas)

    antes = (medir(), medir("diarias"))
    for codigo in range(10, 16):
        portal.sigad.classe(
            f"Item {codigo}",
            pai=portal.despesas,
            codigo=codigo,
            perfil=REDIRECIONA,
            url_redirect=f"/item-{codigo}",
            pntp=True,
        )
    migrar()
    assert (medir(), medir("diarias")) == antes
    assert antes[0] == antes[1]


@pytest.mark.spec("CMS-TRA-066")
def test_nenhuma_rota_nova_na_api_e_a_navegacao_segue_fora_do_publico(portal):
    cliente = APIClient()
    for model in ("navegacao", "itemdenavegacao", "atalho"):
        resposta = cliente.get(f"/api/cms/{model}/")
        assert resposta.status_code in (401, 403), model


# --- Conferência ---------------------------------------------------------------------


class ColetorDeTeste:
    """Pede ao servidor de teste em vez do servidor local."""

    def __init__(self, abrir):
        self.abrir = abrir

    def pedir(self, endereco, v8):
        return self.abrir(endereco, v8=v8)


@pytest.mark.spec("CMS-TRA-050")
@pytest.mark.spec("CMS-TRA-051")
@pytest.mark.spec("CMS-TRA-052")
def test_conferencia_compara_os_itens_da_tela_com_a_arvore_do_portal_atual(
    portal, abrir
):
    # a árvore de hoje, sem o cache da página, agrupada como a tela do v8 agrupa
    finais = ArvoreDoPortalAtual().finais(portal.raiz)
    assert [rotulo for rotulo, _url in finais] == [
        "Licitações",
        "Convênios",
        "Duodécimo",
        "Arrecadação",
        "Duodécimo",
        "Diárias",
        "Relatório de Gestão",
    ]
    # o endereço antigo da classe conta pelo destino do caminho de redirecionamento
    assert ("Diárias", "/diarias") in finais
    resultado = ResultadoDaConferencia()
    ConferidorDaTransparencia(ColetorDeTeste(abrir)).comparar(resultado)
    assert resultado.diferencas == []
    assert resultado.contagens["transparencia_restritas"] == 1
    assert resultado.contagens["transparencia_com_destino"] == 1
    # a navegação também confere os documentos (CMS-NAV-060)
    resultado = ResultadoDaConferencia()
    ConferidorDeNavegacao().comparar(resultado)
    assert [
        d for d in resultado.diferencas if d.endereco.startswith("transparencia")
    ] == []
    # a diferença é apontada, com o item
    Classe.objects.filter(pk=portal.diarias.pk).update(apelido="Viagens")
    resultado = ResultadoDaConferencia()
    ConferidorDaTransparencia(ColetorDeTeste(abrir)).comparar(resultado)
    assert {(d.endereco, d.campo) for d in resultado.diferencas} == {
        ("transparencia", "itens"),
        ("transparencia/despesas", "itens"),
    }
