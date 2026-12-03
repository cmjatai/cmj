"""Despachante do endereço de conteúdo (docs/specs/cms/despachante.md)."""

from unittest import mock

import pytest
from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import PermissionDenied
from django.db import connection
from django.http import Http404, HttpResponse
from django.template.response import TemplateResponse
from django.test import RequestFactory
from django.test.utils import CaptureQueriesContext
from django.urls import URLPattern, URLResolver, get_resolver, resolve, reverse
from prometheus_client import CollectorRegistry, Counter

import cmj.sigad.urls
import cmj.urls
from cmj.cms.services.s_despacho import (
    TIPOS_LIGADOS,
    Alvo,
    Decisao,
    Despacho,
    MedidorDeDespacho,
    ResolvedorDeEndereco,
    RotasComDespachante,
    TiposLigados,
)
from cmj.cms.tests.varredura import ModulosDoPacote, VarreduraDoCodigo
from cmj.cms.views import v_despachante
from cmj.cms.views.v_despachante import DespachanteDoPortal
from cmj.sigad.views import PathParlamentarView, PathView
from cmj.v8 import urls_raiz

pytestmark = pytest.mark.django_db

CAMINHOS_DE_CONTEUDO = (
    "/noticias/uma-noticia",
    "/institucional",
    "/parlamentar/fulano",
    "/parlamentar/fulano/noticias",
    "/galerias/imagens/album.512.midia",
)


class NomesDeRota:
    """Todos os nomes de rota de um conjunto de rotas, com o namespace."""

    def __init__(self, urlconf):
        self.resolvedor = get_resolver(urlconf)

    def nomes(self):
        return self._andar(self.resolvedor, "")

    def _andar(self, resolvedor, prefixo):
        achados = set()
        for rota in resolvedor.url_patterns:
            if isinstance(rota, URLResolver):
                espaco = f"{prefixo}{rota.namespace}:" if rota.namespace else prefixo
                achados |= self._andar(rota, espaco)
            elif rota.name:
                achados.add(prefixo + rota.name)
        return achados


class ResolvedorFixo(ResolvedorDeEndereco):
    """Acha sempre o mesmo alvo, e guarda o que lhe perguntaram."""

    def __init__(self, alvo):
        self.alvo = alvo
        self.perguntas = []

    def resolver(self, caminho, usuario):
        self.perguntas.append((caminho, usuario))
        return self.alvo


class Medidor(MedidorDeDespacho):
    """Medidor com contador próprio, fora do registro do processo."""

    def __init__(self):
        self.registro = CollectorRegistry()
        super().__init__(
            Counter(
                "cmj_cms_despacho_de_teste",
                "teste",
                ["destino", "motivo"],
                registry=self.registro,
            )
        )

    def valor(self, destino, motivo):
        return (
            self.registro.get_sample_value(
                "cmj_cms_despacho_de_teste_total",
                {"destino": destino, "motivo": motivo},
            )
            or 0
        )

    def series(self):
        return {
            (amostra.labels["destino"], amostra.labels["motivo"])
            for metrica in self.registro.collect()
            for amostra in metrica.samples
            if amostra.name.endswith("_total")
        }


class Cena:
    """Um despachante montado com colaboradoras de teste e uma view do portal atual
    que só registra a chamada."""

    def __init__(self, tipos=None, alvo=None):
        self.chamadas = []
        self.medidor = Medidor()
        self.resolvedor = ResolvedorFixo(alvo)
        self.view = DespachanteDoPortal.as_view(
            legado=self.legado,
            despacho=Despacho(tipos or TiposLigados(), self.resolvedor),
            medidor=self.medidor,
        )

    def legado(self, request, *args, **kwargs):
        self.chamadas.append((request.method, args, kwargs))
        return HttpResponse("portal atual")

    def pedir(self, caminho="/noticias/uma", metodo="get", **kwargs):
        request = getattr(RequestFactory(), metodo)(caminho)
        request.user = AnonymousUser()
        return self.view(request, **kwargs)


@pytest.fixture
def decidir():
    return Despacho(TiposLigados(), ResolvedorDeEndereco()).decidir


# --- Montagem das rotas ------------------------------------------------------------


@pytest.mark.spec("CMS-DSP-001")
def test_portal_expoe_a_lista_sem_o_cms_e_a_completa_continua_igual():
    assert cmj.urls.urlpatterns[:-1] == cmj.urls.urlpatterns_sem_cms
    ultima = cmj.urls.urlpatterns[-1]
    assert isinstance(ultima, URLResolver)
    assert ultima.urlconf_module is cmj.sigad.urls
    for rota in cmj.urls.urlpatterns_sem_cms:
        assert getattr(rota, "urlconf_module", None) is not cmj.sigad.urls


@pytest.mark.spec("CMS-DSP-002")
def test_rotas_de_conteudo_mantem_padrao_e_nome_e_apontam_para_o_despachante():
    originais = cmj.sigad.urls.urlpatterns
    trocadas = urls_raiz.conteudo
    assert len(trocadas) == len(originais)
    de_conteudo = 0
    for original, trocada in zip(originais, trocadas):
        classe = getattr(getattr(original, "callback", None), "view_class", None)
        if classe in (PathView, PathParlamentarView):
            de_conteudo += 1
            assert str(trocada.pattern) == str(original.pattern)
            assert trocada.name == original.name
            assert trocada.callback.view_class is DespachanteDoPortal
            assert trocada.callback.view_initkwargs == {"legado": original.callback}
        else:
            assert trocada is original
    assert de_conteudo == 2


@pytest.mark.spec("CMS-DSP-003")
def test_nomes_de_rota_e_caminhos_sao_os_mesmos_nos_dois_conjuntos():
    nomes = NomesDeRota(cmj.urls).nomes()
    assert nomes - NomesDeRota(urls_raiz).nomes() == set()
    for nome in ("cmj.sigad:path_view", "cmj.sigad:path_parlamentar_view"):
        assert nome in nomes
    assert reverse(
        "cmj.sigad:path_view", kwargs={"slug": "noticias/uma"}, urlconf=urls_raiz
    ) == reverse(
        "cmj.sigad:path_view", kwargs={"slug": "noticias/uma"}, urlconf=cmj.urls
    )
    assert reverse(
        "cmj.sigad:path_parlamentar_view", args=[""] * 5, urlconf=urls_raiz
    ) == reverse("cmj.sigad:path_parlamentar_view", args=[""] * 5, urlconf=cmj.urls)
    for caminho in CAMINHOS_DE_CONTEUDO + ("/classe", "/documento/1/delete", "/j1Ab"):
        padrao = resolve(caminho, urlconf=cmj.urls)
        raiz = resolve(caminho, urlconf=urls_raiz)
        assert raiz.view_name == padrao.view_name, caminho
        assert raiz.kwargs == padrao.kwargs, caminho


@pytest.mark.spec("CMS-DSP-004")
def test_sem_o_cookie_o_despachante_nao_esta_no_caminho():
    for caminho in CAMINHOS_DE_CONTEUDO:
        classe = resolve(caminho, urlconf=cmj.urls).func.view_class
        assert classe in (PathView, PathParlamentarView), caminho
    for caminho in ("/classe", "/documento/1/delete", "/j1Ab", "/materia/1"):
        padrao = resolve(caminho, urlconf=cmj.urls)
        raiz = resolve(caminho, urlconf=urls_raiz)
        assert raiz.func == padrao.func, caminho


@pytest.mark.spec("CMS-DSP-005")
def test_cms_monta_rotas_sem_importar_o_portal_atual():
    modulos = ModulosDoPacote("cmj/cms")
    for relativo in ("services/s_despacho.py", "views/v_despachante.py"):
        varredura = VarreduraDoCodigo.do_arquivo(modulos.pasta / relativo)
        assert not varredura.importa("cmj.sigad")
        assert not varredura.importa("cmj.urls")

    class Outra:
        pass

    rota = cmj.sigad.urls.urlpatterns[-1]
    assert RotasComDespachante([rota], (Outra,), DespachanteDoPortal).rotas() == [rota]
    assert isinstance(
        RotasComDespachante([rota], (PathView,), DespachanteDoPortal).rotas()[0],
        URLPattern,
    )


# --- Decisão -----------------------------------------------------------------------


@pytest.mark.spec("CMS-DSP-010")
@pytest.mark.spec("CMS-DSP-031")
@pytest.mark.parametrize(
    "metodo,caminho,motivo",
    [
        ("POST", "/galerias/imagens/album", Decisao.METODO),
        ("PUT", "/noticias/uma", Decisao.METODO),
        ("DELETE", "/noticias/uma", Decisao.METODO),
        ("POST", "/noticias/uma.512.midia", Decisao.METODO),
        ("GET", "/noticias/uma.512.midia", Decisao.PONTO),
        ("GET", "/noticias/uma.page", Decisao.PONTO),
        ("HEAD", "/j1Ab", Decisao.ENDERECO_CURTO),
        ("GET", "/jornal/edicao", Decisao.ENDERECO_CURTO),
        ("GET", "/noticias/uma", Decisao.NADA_LIGADO),
        ("get", "/noticias/uma", Decisao.NADA_LIGADO),
        ("HEAD", "/parlamentar/fulano", Decisao.NADA_LIGADO),
    ],
)
def test_condicoes_que_entregam_ao_portal_atual_na_ordem(
    decidir, metodo, caminho, motivo
):
    decisao = decidir(metodo, caminho, AnonymousUser())
    assert (decisao.destino, decisao.motivo) == (Decisao.LEGADO, motivo)
    assert decisao.e_do_cms is False


@pytest.mark.spec("CMS-DSP-010")
def test_com_tipo_ligado_decide_pelo_endereco_e_pelo_tipo():
    tela = object()
    tipos = TiposLigados().registrar("pagina", tela)
    usuario = AnonymousUser()

    sem_registro = Despacho(tipos, ResolvedorFixo(None))
    assert sem_registro.decidir("GET", "/x", usuario).motivo == Decisao.NAO_ENCONTRADO

    outro_tipo = Despacho(tipos, ResolvedorFixo(Alvo("galeria")))
    assert outro_tipo.decidir("GET", "/x", usuario).motivo == Decisao.TIPO_NAO_LIGADO

    alvo = Alvo("pagina", registro="p")
    resolvedor = ResolvedorFixo(alvo)
    decisao = Despacho(tipos, resolvedor).decidir("GET", "/secao/pagina", usuario)
    assert decisao.e_do_cms and decisao.motivo == Decisao.ATENDIDO
    assert decisao.tela is tela and decisao.alvo is alvo
    assert resolvedor.perguntas == [("secao/pagina", usuario)]


@pytest.mark.spec("CMS-DSP-011")
@pytest.mark.spec("CMS-DSP-035")
def test_lista_de_tipos_nasce_vazia_e_vazia_nao_consulta_o_banco():
    assert not TIPOS_LIGADOS
    assert TIPOS_LIGADOS.telas == {}
    resolvedor = ResolvedorFixo(Alvo("pagina"))
    despacho = Despacho(TiposLigados(), resolvedor)
    cena = Cena()
    with CaptureQueriesContext(connection) as consultas:
        for caminho in ("/noticias/uma", "/" + "a/" * 400 + "fim"):
            assert despacho.decidir("GET", caminho, None).motivo == Decisao.NADA_LIGADO
            cena.pedir(caminho)
    assert resolvedor.perguntas == []
    assert cena.resolvedor.perguntas == []
    assert len(consultas) == 0


@pytest.mark.spec("CMS-DSP-012")
def test_resolvedor_desta_parte_nao_acha_nada():
    assert ResolvedorDeEndereco().resolver("noticias/uma", AnonymousUser()) is None
    padrao = Despacho.from_settings()
    assert padrao.tipos is TIPOS_LIGADOS
    assert type(padrao.resolvedor) is ResolvedorDeEndereco


@pytest.mark.spec("CMS-DSP-013")
def test_quando_o_cms_atende_a_resposta_e_a_da_tela_dele():
    alvo = Alvo("pagina", registro="p")
    recebido = []

    def tela(request, alvo_recebido):
        recebido.append(alvo_recebido)
        return HttpResponse("do cms")

    cena = Cena(TiposLigados().registrar("pagina", tela), alvo)
    resposta = cena.pedir("/secao/pagina", slug="secao/pagina")
    assert resposta.content == b"do cms"
    assert recebido == [alvo]
    assert cena.chamadas == []
    assert cena.medidor.valor(Decisao.CMS, Decisao.ATENDIDO) == 1


@pytest.mark.spec("CMS-DSP-013")
@pytest.mark.spec("CMS-DSP-014")
@pytest.mark.parametrize("recusa", [Http404, PermissionDenied])
def test_recusa_da_tela_do_cms_nao_volta_ao_portal_atual(recusa):
    def tela(request, alvo):
        raise recusa()

    cena = Cena(TiposLigados().registrar("pagina", tela), Alvo("pagina"))
    with mock.patch.object(v_despachante.logger, "error") as registro:
        with pytest.raises(recusa):
            cena.pedir()
    assert cena.chamadas == []
    registro.assert_not_called()
    assert cena.medidor.valor(Decisao.LEGADO, Decisao.FALHA) == 0


@pytest.mark.spec("CMS-DSP-014")
@pytest.mark.spec("CMS-DSP-032")
@pytest.mark.spec("CMS-DSP-033")
def test_falha_do_cms_e_registrada_e_o_portal_atual_atende():
    def tela(request, alvo):
        raise RuntimeError("segredo do erro: senha=123")

    cena = Cena(TiposLigados().registrar("pagina", tela), Alvo("pagina"))
    request = RequestFactory().get(
        "/secao/pagina?token=abc", HTTP_COOKIE="sessionid=xyz", HTTP_X_SEGREDO="cab"
    )
    request.user = AnonymousUser()
    with mock.patch.object(v_despachante.logger, "error") as registro:
        resposta = cena.view(request, slug="secao/pagina")
    assert resposta.content == b"portal atual"
    assert cena.chamadas == [("GET", (), {"slug": "secao/pagina"})]
    assert cena.medidor.valor(Decisao.LEGADO, Decisao.FALHA) == 1
    assert cena.medidor.valor(Decisao.CMS, Decisao.ATENDIDO) == 0
    registro.assert_called_once()
    formato, *argumentos = registro.call_args.args
    mensagem = formato % tuple(argumentos)
    assert "/secao/pagina" in mensagem and "RuntimeError" in mensagem
    for vazamento in ("token", "abc", "sessionid", "xyz", "cab", "senha", "segredo"):
        assert vazamento not in mensagem


@pytest.mark.spec("CMS-DSP-014")
def test_falha_ao_montar_o_template_da_tela_tambem_vai_ao_portal_atual():
    def tela(request, alvo):
        return TemplateResponse(request, "cms/template_que_nao_existe.html", {})

    cena = Cena(TiposLigados().registrar("pagina", tela), Alvo("pagina"))
    assert cena.pedir().content == b"portal atual"
    assert cena.medidor.valor(Decisao.LEGADO, Decisao.FALHA) == 1


@pytest.mark.spec("CMS-DSP-015")
def test_decisao_fica_no_servico_que_nao_recebe_a_requisicao():
    varredura = VarreduraDoCodigo.do_arquivo(
        ModulosDoPacote("cmj/cms").pasta / "services" / "s_despacho.py"
    )
    assert varredura.funcoes_com_requisicao == []
    cena = Cena()
    cena.pedir("/noticias/uma", slug="noticias/uma", resize=None)
    assert cena.chamadas == [("GET", (), {"slug": "noticias/uma", "resize": None})]


@pytest.mark.spec("CMS-DSP-030")
@pytest.mark.spec("CMS-DSP-031")
@pytest.mark.spec("CMS-DSP-032")
@pytest.mark.parametrize("metodo", ["post", "put", "patch", "delete"])
def test_escrita_vai_sempre_ao_portal_atual_mesmo_com_tipo_ligado(metodo):
    def tela(request, alvo):
        raise AssertionError("a tela do cms não atende escrita")

    cena = Cena(TiposLigados().registrar("pagina", tela), Alvo("pagina"))
    assert cena.pedir(metodo=metodo, slug="x").content == b"portal atual"
    assert cena.chamadas == [(metodo.upper(), (), {"slug": "x"})]
    assert cena.resolvedor.perguntas == []


# --- Medição -----------------------------------------------------------------------


@pytest.mark.spec("CMS-DSP-020")
def test_cada_decisao_soma_um_ao_contador():
    cena = Cena()
    cena.pedir("/noticias/uma")
    cena.pedir("/noticias/uma")
    cena.pedir("/noticias/uma.512.midia")
    cena.pedir("/j1Ab")
    cena.pedir("/noticias/uma", metodo="post")
    assert cena.medidor.valor(Decisao.LEGADO, Decisao.NADA_LIGADO) == 2
    assert cena.medidor.valor(Decisao.LEGADO, Decisao.PONTO) == 1
    assert cena.medidor.valor(Decisao.LEGADO, Decisao.ENDERECO_CURTO) == 1
    assert cena.medidor.valor(Decisao.LEGADO, Decisao.METODO) == 1
    assert len(cena.chamadas) == 5


@pytest.mark.spec("CMS-DSP-020")
def test_contador_do_portal_tem_o_nome_e_os_rotulos_previstos():
    contador = MedidorDeDespacho.CONTADOR
    assert contador._name == "cmj_cms_despacho"
    assert contador._labelnames == ("destino", "motivo")
    assert MedidorDeDespacho().contador is contador


@pytest.mark.spec("CMS-DSP-021")
@pytest.mark.spec("CMS-DSP-034")
def test_rotulos_saem_de_listas_fechadas():
    medidor = Medidor()
    for destino, motivo in (
        ("/noticias/uma", Decisao.ATENDIDO),
        (Decisao.CMS, "/noticias/uma"),
        ("usuario@exemplo.org", "x"),
    ):
        with pytest.raises(ValueError):
            medidor.contar(destino, motivo)
    assert medidor.series() == set()

    cena = Cena()
    for caminho in ("/a", "/b/c", "/d.png", "/j9", "/" + "x" * 500):
        cena.pedir(caminho + "?q=1")
    assert cena.medidor.series() <= {
        (destino, motivo) for destino in Decisao.DESTINOS for motivo in Decisao.MOTIVOS
    }
    assert len(Decisao.DESTINOS) * len(Decisao.MOTIVOS) == 16
