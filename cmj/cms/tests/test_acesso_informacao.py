"""Painel de Acesso à Informação (docs/specs/cms/acesso-informacao.md)."""

from pathlib import Path
from unittest import mock

import pytest
from django.conf import settings as django_settings
from django.contrib.auth.models import AnonymousUser, Group
from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APIClient

import sapl.api.urls  # noqa: F401  (registra os viewsets)
from cmj.cms.conferencia.conferencia import ResultadoDaConferencia
from cmj.cms.conferencia.mapa import ConferidorDeMapa
from cmj.cms.conferencia.navegacao import ConferidorDeNavegacao
from cmj.cms.migrador.configuracao import PedidoDeExecucao
from cmj.cms.migrador.migrador import MigradorDoSigad
from cmj.cms.models import (
    Atalho,
    Divergencia,
    ExecucaoDoMigrador,
    ItemDeNavegacao,
    Navegacao,
    RegraDeAcesso,
    Secao,
    Visibilidade,
)
from cmj.cms.services.s_acesso_informacao import (
    DistribuicaoEmColunas,
    PainelDoAcessoAInformacao,
)
from cmj.cms.services.s_mapa import MontadorDoMapa
from cmj.cms.services.s_menu_do_site import FonteDoMenuDoSite
from cmj.cms.tests.cenario import CenarioDoSigad
from cmj.globalrules import GROUP_SIGAD_VIEW_STATUS_RESTRITOS
from cmj.sigad.models import Classe
from cmj.v8.services import s_menu
from cmj.v8.services.s_menu import FonteDeMenuPadrao, PainelDeAcesso, PortaDeMenu

pytestmark = pytest.mark.django_db

CACHE_REAL = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
REDIRECIONA = Classe.CLASSE_REDIRECT
RESTRITA = Classe.STATUS_RESTRICT
CSS_DO_SHELL = Path(django_settings.BASE_DIR).parent.joinpath(
    "_frontend/v8/src/css/temas/oficial/shell.css"
)
CHAVE = "acesso-a-informacao"


def migrar():
    return MigradorDoSigad.from_settings(pedido=PedidoDeExecucao()).executar()


def abrir(usuario=None, endereco="/v8/"):
    cliente = Client(HTTP_HOST="localhost")
    if usuario is not None:
        cliente.force_login(usuario)
    return cliente.get(endereco).content.decode()


def painel_no_html(html):
    if '<div class="v8-acesso">' not in html:
        return ""
    inicio = html.index('<div class="v8-acesso">')
    return html[inicio : html.index("</details>", inicio)]


def nova_geracao(numero):
    agora = timezone.now()
    return ExecucaoDoMigrador.objects.bulk_create(
        [
            ExecucaoDoMigrador(
                inicio=agora,
                fim=agora,
                geracao=numero,
                versao_do_transformador=1,
                resultado="concluida",
                pedido_por="task",
            )
        ]
    )[0]


def arvore(usuario=None, inteira=False):
    from cmj.cms.services.s_navegacao import MontadorDeNavegacao

    montador = MontadorDeNavegacao()
    navegacao = (
        montador.inteira(CHAVE, usuario)
        if inteira
        else montador.montar(CHAVE, usuario or AnonymousUser())
    )

    def linhas(itens, nivel):
        for item in itens:
            coluna = f" [{item.coluna}]" if item.coluna else ""
            inativo = "" if item.ativo else " (inativo)"
            yield f"{'  ' * nivel}{item.rotulo}{coluna}{inativo}"
            yield from linhas(item.filhos, nivel + 1)

    return list(linhas(navegacao.itens, 0))


class Painel:
    """As classes marcadas para o Acesso à Informação, com colunas, níveis, item que não
    é público, classe fora da árvore e classe funda demais."""

    def __init__(self):
        s = self.sigad = CenarioDoSigad()
        marca = {"list_in_inf": True}
        self.raiz = s.classe("Transparencia", codigo=3, pntp=True, **marca)

        def categoria(titulo, codigo, coluna, **campos):
            return s.classe(
                titulo,
                pai=self.raiz,
                codigo=codigo,
                col_in_inf=coluna,
                pntp=True,
                **marca,
                **campos,
            )

        def item(titulo, pai, codigo, destino, **campos):
            campos.setdefault("perfil", REDIRECIONA)
            return s.classe(
                titulo,
                pai=pai,
                codigo=codigo,
                url_redirect=destino,
                **marca,
                **campos,
            )

        self.sic = categoria("SIC", 1, 20)
        self.receitas = categoria("Receitas", 2, 12)
        self.despesas = categoria("Despesas", 3, 1)
        self.licitacoes = categoria("Licitações", 4, 2)
        # sem número de coluna: o zero, que vai para a coluna 1, antes das outras dela
        self.ouvidoria = categoria("Ouvidoria", 5, 0)
        self.diarias = item(
            "Diárias",
            self.despesas,
            1,
            "/diarias",
            descricao="<p>Valores <b>pagos</b></p>",
            atricon="7.1",
            icon_classe="fa-solid fa-plane",
        )
        self.tabela = item("Tabela", self.diarias, 1, "/tabela")
        self.fundo = item("Fundo", self.tabela, 1, "/fundo")
        self.interna = item(
            "Interna", self.despesas, 2, "/interna", visibilidade=RESTRITA
        )
        self.empenhos = item(
            "Empenhos", self.despesas, 3, "", perfil=Classe.CLASSE_MISTA
        )
        self.portal = item(
            "Portal de Licitações",
            self.licitacoes,
            1,
            "https://licita.exemplo.invalid/",
        )
        self.duodecimo = item("Duodécimo", self.receitas, 1, "/duodecimo")
        self.esic = item("e-SIC", self.sic, 1, "/sic")
        self.manifestacao = item(
            "Manifestação", self.ouvidoria, 1, "/manifestacao", visibilidade=RESTRITA
        )
        # marcada, mas o pai não é: fica fora, como hoje
        self.solta = item("Solta", s.classe("Sem marca", pai=self.raiz), 1, "/solta")

    def secao(self, classe):
        return Secao.objects.get(origem_papel="sigad.classe", origem_id=classe.id)


@pytest.fixture
def painel():
    painel = Painel()
    migrar()
    return painel


@pytest.fixture
def fonte_do_cms():
    anterior = PortaDeMenu.fonte()
    PortaDeMenu.registrar(FonteDoMenuDoSite.from_settings())
    yield PortaDeMenu.fonte()
    PortaDeMenu.registrar(anterior)


@pytest.fixture
def cache_real(settings):
    from django.core.cache import cache

    settings.CACHES = CACHE_REAL
    cache.clear()
    yield cache
    cache.clear()


@pytest.fixture
def leitor(django_user_model):
    usuario = django_user_model.objects.create_user(email="l@cms.teste", password="x")
    usuario.groups.add(Group.objects.get(name=GROUP_SIGAD_VIEW_STATUS_RESTRITOS))
    return django_user_model.objects.get(pk=usuario.pk)


@pytest.fixture
def superusuario(django_user_model):
    return django_user_model.objects.create_superuser(email="s@cms.teste", password="x")


# --- Fonte e cópia -------------------------------------------------------------------


@pytest.mark.spec("CMS-AIN-001")
@pytest.mark.spec("CMS-AIN-002")
@pytest.mark.spec("CMS-AIN-010")
@pytest.mark.spec("CMS-AIN-011")
@pytest.mark.spec("CMS-AIN-012")
@pytest.mark.spec("CMS-AIN-013")
@pytest.mark.spec("CMS-AIN-014")
def test_navegacao_do_painel_e_copiada_das_marcas(painel, superusuario):
    navegacao = Navegacao.objects.get(chave=CHAVE)
    assert (navegacao.titulo, navegacao.raiz) == ("Acesso à Informação", None)
    # categorias pela coluna e, no empate, pelo código; os outros níveis pelo código;
    # o que passa do terceiro nível fica de fora
    assert arvore(superusuario, inteira=True) == [
        "Ouvidoria [1]",
        "  Manifestação (inativo)",
        "Despesas [1]",
        "  Diárias",
        "    Tabela",
        "  Interna (inativo)",
        "  Empenhos",
        "Licitações [2]",
        "  Portal de Licitações",
        "Receitas [12]",
        "  Duodécimo",
        "SIC [20]",
        "  e-SIC",
    ]
    # o item usa o atalho da classe, o mesmo das outras navegações
    item = ItemDeNavegacao.objects.get(
        navegacao__chave=CHAVE, origem_id=painel.diarias.id
    )
    assert item.atalho == Atalho.objects.get(
        origem_papel="sigad.classe.atalho", origem_id=painel.diarias.id
    )
    assert item.atalho.caminho == "/diarias"
    empenhos = ItemDeNavegacao.objects.get(
        navegacao__chave=CHAVE, origem_id=painel.empenhos.id
    )
    assert empenhos.atalho.secao == painel.secao(painel.empenhos)
    fora = set(
        Divergencia.objects.filter(tipo="fora_da_arvore_do_acesso").values_list(
            "origem_id", flat=True
        )
    )
    assert fora == {painel.solta.id, painel.fundo.id}


@pytest.mark.spec("CMS-AIN-003")
def test_transparencia_nao_guarda_a_coluna(painel):
    assert Navegacao.objects.filter(chave="transparencia").exists()
    assert not ItemDeNavegacao.objects.filter(
        navegacao__chave="transparencia", coluna__isnull=False
    ).exists()


@pytest.mark.spec("CMS-AIN-015")
def test_copia_repetivel_e_o_que_some_e_apagado(painel):
    assert migrar().gravacoes == 0
    Classe.objects.filter(pk=painel.licitacoes.pk).update(list_in_inf=False)
    migrar()
    assert "Licitações [2]" not in arvore(inteira=False)
    assert not ItemDeNavegacao.objects.filter(
        navegacao__chave=CHAVE, origem_id__in=(painel.licitacoes.id, painel.portal.id)
    ).exists()


@pytest.mark.spec("CMS-AIN-004")
def test_painel_nao_entra_no_mapa_do_site(painel):
    blocos = MontadorDoMapa().montar(AnonymousUser()).blocos
    assert "Acesso à Informação" not in [bloco.titulo for bloco in blocos]
    # a conferência do mapa também não conta a navegação do painel: a seção que só está
    # nela fica como fora das navegações do mapa
    conferidor = ConferidorDeMapa(coletor=None)
    assert conferidor._fora_das_navegacoes("/transparencia/despesas/empenhos")
    assert not conferidor._fora_das_navegacoes("/transparencia/despesas")


# --- Painel --------------------------------------------------------------------------


@pytest.mark.spec("CMS-AIN-020")
@pytest.mark.spec("CMS-AIN-021")
@pytest.mark.spec("CMS-AIN-022")
@pytest.mark.spec("CMS-AIN-023")
@pytest.mark.spec("CMS-AIN-024")
def test_painel_em_colunas_so_com_o_que_o_usuario_le(painel, leitor, superusuario):
    def resumo(usuario):
        pronto = PainelDoAcessoAInformacao().montar(usuario)
        return [
            [
                (
                    categoria.rotulo,
                    categoria.url,
                    [
                        (i.rotulo, i.url, i.descricao, [f.rotulo for f in i.filhos])
                        for i in categoria.filhos
                    ],
                )
                for categoria in coluna
            ]
            for coluna in pronto.colunas
        ]

    # a coluna é o algarismo das unidades, e o zero vale como a última; a categoria
    # sem item para o usuário não aparece; a categoria não tem link
    esperado = [
        [
            (
                "Despesas",
                "",
                [
                    ("Diárias", "/diarias", "Valores pagos", ["Tabela"]),
                    ("Empenhos", "/transparencia/despesas/empenhos", "", []),
                ],
            )
        ],
        [
            (
                "Licitações",
                "",
                [("Portal de Licitações", "https://licita.exemplo.invalid/", "", [])],
            ),
            ("Receitas", "", [("Duodécimo", "/duodecimo", "", [])]),
        ],
        [("SIC", "", [("e-SIC", "/sic", "", [])])],
    ]
    assert resumo(AnonymousUser()) == esperado
    # o item inativo não aparece nem para o superusuário (D4)
    assert resumo(superusuario) == esperado
    # o alvo que o usuário não lê some em todos os níveis
    Secao.objects.filter(pk=painel.secao(painel.empenhos).pk).update(
        visibilidade=Visibilidade.RESTRITA, visibilidade_efetiva=Visibilidade.RESTRITA
    )
    assert "Empenhos" not in str(resumo(AnonymousUser()))
    assert "Empenhos" in str(resumo(leitor))
    distribuicao = DistribuicaoEmColunas()
    # sem número, a coluna 1; o zero das unidades, a 10
    assert [distribuicao.coluna(n) for n in (None, 0, 1, 9, 10, 12, 20)] == [
        1,
        1,
        1,
        9,
        10,
        2,
        10,
    ]


# --- No shell do v8 ------------------------------------------------------------------


@pytest.mark.spec("CMS-AIN-025")
@pytest.mark.spec("CMS-AIN-032")
@pytest.mark.spec("CMS-AIN-034")
@pytest.mark.spec("CMS-AIN-035")
@pytest.mark.spec("CMS-AIN-040")
@pytest.mark.spec("CMS-AIN-043")
@pytest.mark.spec("CMS-AIN-075")
def test_painel_na_faixa_da_marca_em_html_sem_vue(painel, fonte_do_cms, superusuario):
    html = abrir()
    faixa = html[
        html.index('<div class="v8-faixa"') : html.index('<header class="v8-topbar"')
    ]
    trecho = painel_no_html(faixa)
    # um <details> fechado, cujo resumo é o botão, com os links no HTML
    assert '<details class="v8-acesso-painel">' in trecho
    assert "<summary" in trecho and "Acesso à Informação</span></summary>" in trecho
    assert '<nav class="v8-acesso-conteudo" aria-label="Acesso à Informação">' in trecho
    assert '<a class="v8-acesso-link" href="/diarias">Diárias</a>' in trecho
    assert (
        'href="https://licita.exemplo.invalid/" target="_blank" '
        'rel="noopener noreferrer">Portal de Licitações</a>'
    ) in trecho
    assert "data-vue-island" not in faixa
    # o título da categoria rotula a lista e não é título da página
    assert '<p class="v8-acesso-categoria-titulo" id="v8-acesso-' in trecho
    assert "<h2" not in trecho and "<h3" not in trecho
    # o selo, fixo no v8, com nome para leitor de tela: ao lado do botão e, em tela
    # estreita, dentro do painel
    assert faixa.count('aria-label="Selo Diamante 2026 do Programa Nacional') == 2
    # o Radar, também fixo, fica uma vez só, no rodapé (D9)
    assert "radardatransparencia" not in faixa
    assert html.count("radardatransparencia") == 1
    assert (
        'href="https://radardatransparencia.atricon.org.br" target="_blank" '
        'rel="noopener noreferrer" aria-label="Radar da Transparência Pública"'
    ) in html[html.index('<footer class="v8-rodape">') :]
    # nos três layouts com shell, e não no minimal
    for layout, tem in (
        ("landing", True),
        ("app_topbar", True),
        ("app_sidebar", True),
        ("minimal", False),
    ):
        pagina = abrir(superusuario, f"/v8/demo/layouts/{layout}/")
        assert ('<div class="v8-acesso">' in pagina) is tem, layout


@pytest.mark.spec("CMS-AIN-030")
@pytest.mark.spec("CMS-AIN-031")
@pytest.mark.spec("CMS-AIN-033")
def test_sem_fonte_ou_na_falha_o_painel_some_com_o_selo(painel):
    class FonteQueFalha(FonteDeMenuPadrao):
        def painel(self, usuario):
            raise RuntimeError("segredo do erro")

    anterior = PortaDeMenu.fonte()
    try:
        PortaDeMenu.registrar(FonteDeMenuPadrao())
        assert not PortaDeMenu.painel(AnonymousUser())
        html = abrir()
        assert "v8-acesso" not in html and "Selo Diamante" not in html
        PortaDeMenu.registrar(FonteQueFalha())
        with mock.patch.object(s_menu.logger, "error") as log:
            assert PortaDeMenu.painel(AnonymousUser()) == PainelDeAcesso()
            html = abrir()
        assert "v8-acesso" not in html
        registrado = " ".join(
            str(chamada.args[0] % chamada.args[1:]) for chamada in log.call_args_list
        )
        assert "RuntimeError" in registrado and "segredo" not in registrado
    finally:
        PortaDeMenu.registrar(anterior)


@pytest.mark.spec("CMS-AIN-042")
def test_css_cobre_a_pagina_e_empilha_em_tela_estreita():
    css = CSS_DO_SHELL.read_text(encoding="utf-8")
    regra = css[css.index(".v8-acesso-conteudo {") :]
    regra = regra[: regra.index("}")]
    assert "position: absolute" in regra and "var(--largura-conteudo)" in regra
    assert "calc(var(--z-sticky) + 1)" in regra
    estreita = css[css.index(".v8-acesso-marcas-no-painel {") :]
    assert "@media (width < 64rem)" in estreita
    assert "minmax(min(100%, 14rem), 1fr)" in css


# --- Segurança, cache e custo --------------------------------------------------------


@pytest.mark.spec("CMS-AIN-050")
@pytest.mark.spec("CMS-AIN-051")
@pytest.mark.spec("CMS-AIN-052")
@pytest.mark.spec("CMS-AIN-070")
@pytest.mark.spec("CMS-AIN-071")
@pytest.mark.spec("CMS-AIN-072")
@pytest.mark.spec("CMS-AIN-076")
def test_cache_separa_os_grupos_de_leitura_e_segue_a_geracao(
    painel, fonte_do_cms, cache_real, leitor, django_user_model
):
    Secao.objects.filter(pk=painel.secao(painel.empenhos).pk).update(
        visibilidade=Visibilidade.RESTRITA, visibilidade_efetiva=Visibilidade.RESTRITA
    )
    comum = django_user_model.objects.create_user(email="c@cms.teste", password="x")
    com_regra = django_user_model.objects.create_user(email="r@cms.teste", password="x")
    RegraDeAcesso.objects.create(
        usuario=com_regra, secao=painel.secao(painel.empenhos), papel="leitor"
    )
    assert "Empenhos" not in painel_no_html(abrir())
    assert "Empenhos" not in painel_no_html(abrir(comum))
    assert "Empenhos" in painel_no_html(abrir(leitor))
    do_usuario = painel_no_html(abrir(com_regra))
    assert "Empenhos" in do_usuario
    # o trecho em cache não identifica o usuário nem depende de permissão
    assert "r@cms.teste" not in do_usuario and f"u{com_regra.pk}" not in do_usuario
    assert "Empenhos" not in painel_no_html(abrir())

    # com o cache preenchido, nem o painel nem o menu leem a navegação, e a parte da
    # chave é calculada uma vez para os dois
    def consultas(usuario=None):
        with CaptureQueriesContext(connection) as capturadas:
            abrir(usuario)
        return [c["sql"] for c in capturadas if '"cms_' in c["sql"]]

    for usuario in (None, comum):
        feitas = consultas(usuario)
        assert not [sql for sql in feitas if "cms_itemdenavegacao" in sql]
        assert len([sql for sql in feitas if "cms_execucaodomigrador" in sql]) <= 1

    # sem cache, montar o painel custa um número fixo de consultas
    def montar():
        with CaptureQueriesContext(connection) as capturadas:
            PainelDoAcessoAInformacao().montar(AnonymousUser())
        return len(capturadas)

    antes = montar()
    for codigo in range(10, 16):
        painel.sigad.classe(
            f"Item {codigo}",
            pai=painel.receitas,
            codigo=codigo,
            perfil=REDIRECIONA,
            url_redirect=f"/item-{codigo}",
            list_in_inf=True,
        )
    migrar()
    assert montar() == antes

    # mudança copiada aparece na requisição seguinte à nova geração
    abrir()
    Atalho.objects.filter(origem_id=painel.duodecimo.id).update(rotulo="Repasse")
    assert "Repasse" not in painel_no_html(abrir())
    nova_geracao(99)
    assert "Repasse" in painel_no_html(abrir())


@pytest.mark.spec("CMS-AIN-073")
def test_rotulo_hostil_sai_com_escape(painel, fonte_do_cms):
    hostil = '<img src=x onerror="alert(1)">'
    Atalho.objects.filter(origem_id=painel.diarias.id).update(
        rotulo=hostil, descricao=f"<p>{hostil}texto</p>"
    )
    trecho = painel_no_html(abrir())
    assert hostil not in trecho
    assert "&lt;img src=x" in trecho


@pytest.mark.spec("CMS-AIN-074")
def test_navegacao_do_painel_segue_fora_do_publico_na_api(painel):
    for model in ("navegacao", "itemdenavegacao", "atalho"):
        assert APIClient().get(f"/api/cms/{model}/").status_code in (401, 403)


# --- Conferência ---------------------------------------------------------------------


@pytest.mark.spec("CMS-AIN-060")
def test_conferencia_compara_o_painel_com_o_do_portal_atual(painel):
    resultado = ResultadoDaConferencia()
    ConferidorDeNavegacao().comparar(resultado)
    assert [d for d in resultado.diferencas if d.endereco.startswith(CHAVE)] == []
    Classe.objects.filter(pk=painel.receitas.pk).update(col_in_inf=3)
    resultado = ResultadoDaConferencia()
    ConferidorDeNavegacao().comparar(resultado)
    assert [
        (d.campo, d.detalhe)
        for d in resultado.diferencas
        if d.endereco.startswith(CHAVE)
    ] == [("coluna", "3 e 12")]
