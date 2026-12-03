"""Fundação do app cms (docs/specs/cms/fundacao.md)."""

from types import SimpleNamespace

import pytest
from django.apps import apps
from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import ValidationError
from django.template import Context, Template
from django.utils.safestring import SafeString

from cmj.cms.services.s_base import ServicoDoCms
from cmj.cms.services.s_html import (
    CAMPOS_DE_TEXTO,
    PoliticaDeHtml,
    RegistroDeCamposDeTexto,
)
from cmj.cms.services.s_virada import EstadoDaVirada
from cmj.cms.tests.varredura import ModulosDoPacote, VarreduraDoCodigo
from cmj.core.services.s_model import CmjServicoDoModel
from sapl import sanitize
from sapl.base.models import CasaLegislativa

pytestmark = pytest.mark.django_db

ABERTO = EstadoDaVirada(somente_leitura=False)
FECHADO = EstadoDaVirada(somente_leitura=True)
ACOES_DE_GRAVACAO = ("create", "update", "delete")
ACOES_DE_LEITURA = ("list", "detail")

PERIGOSOS = [
    "<p>antes</p><script>alert(1)</script>",
    '<p onclick="alert(1)">clique</p>',
    '<a href="javascript:alert(1)">link</a>',
    '<img src="data:text/html;base64,PHNjcmlwdD4=">',
    '<iframe src="https://exemplo.org/"></iframe>',
    "<style>body{display:none}</style><p>texto</p>",
    "<p>texto<!-- comentario --></p>",
    '<p onmouseover="x()" style="background:url(javascript:x)">a</p>',
]
MARCAS_PERIGOSAS = (
    "<script",
    "onclick",
    "onmouseover",
    "javascript:",
    "data:",
    "<iframe",
    "<style",
    "<!--",
    "alert(",
    "display:none",
)


@pytest.fixture
def politica():
    return PoliticaDeHtml.from_settings()


class ServicoComRegra(ServicoDoCms):
    """Serviço de um model com regra própria, para conferir a ordem das regras."""

    def pode_no_model(self, usuario, acao, obj=None):
        return acao != "delete"

    def validar_no_model(self, usuario, obj, relacoes, criando):
        raise ValidationError({"titulo": "regra do model"})


class ServicoProprio(ServicoDoCms):
    proprio_do_cms = True


# --- App ---------------------------------------------------------------------------


@pytest.mark.spec("CMS-FUN-001")
def test_app_esta_registrado_e_nao_tem_rotas_proprias(settings):
    config = apps.get_app_config("cms")
    assert config.name == "cmj.cms"
    assert "cmj.cms" in settings.CMJ_APPS
    assert settings.CMJ_APPS.index("cmj.cms") > settings.CMJ_APPS.index("cmj.v8")
    # os models chegaram com a página institucional; as rotas são as do despachante
    assert not (ModulosDoPacote("cmj/cms").pasta / "urls.py").exists()


@pytest.mark.spec("CMS-FUN-002")
def test_codigo_fica_em_pacotes_por_papel():
    pasta = ModulosDoPacote("cmj/cms").pasta
    for pacote in ("services", "templatetags", "tests", "views", "models", "migrador"):
        assert (pasta / pacote / "__init__.py").exists()
    soltos = {caminho.name for caminho in pasta.glob("*.py")}
    assert soltos == {"__init__.py", "apps.py"}


# --- Política de HTML --------------------------------------------------------------


@pytest.mark.spec("CMS-FUN-010")
def test_politica_mantem_a_marcacao_de_texto_e_so_o_alinhamento_do_estilo(politica):
    origem = (
        '<p class="western" style="text-align: center; font-size: 20px; color: red">'
        '<strong>Título</strong> e <a href="https://exemplo.org/a">link</a></p>'
        '<table class="table"><tr><td style="font-size:9px">célula</td></tr></table>'
    )
    saida = politica.html(origem)
    assert "text-align:center" in saida.replace(" ", "")
    assert "<strong>Título</strong>" in saida
    assert 'href="https://exemplo.org/a"' in saida
    assert "<table>" in saida and "<td>célula</td>" in saida
    for recusado in ("class=", "font-size", "color", 'style=""'):
        assert recusado not in saida


@pytest.mark.spec("CMS-FUN-011")
@pytest.mark.spec("CMS-FUN-050")
@pytest.mark.parametrize("origem", PERIGOSOS)
def test_politica_tira_o_que_executa_ou_incorpora(politica, origem):
    for saida in (politica.html(origem), politica.texto(origem)):
        for marca in MARCAS_PERIGOSAS:
            assert marca not in saida


@pytest.mark.spec("CMS-FUN-011")
def test_politica_aceita_so_os_esquemas_de_endereco_previstos(politica):
    saida = politica.html(
        '<a href="https://a.org/">a</a><a href="mailto:x@a.org">b</a>'
        '<a href="tel:+556400000000">c</a><a href="ftp://a.org/">d</a>'
        '<a href="vbscript:x">e</a>'
    )
    assert saida.count("href=") == 3
    assert "ftp:" not in saida and "vbscript:" not in saida


@pytest.mark.spec("CMS-FUN-012")
@pytest.mark.parametrize(
    "origem",
    PERIGOSOS
    + [
        '<p style="text-align:right;margin:0" class="x">a &amp; b &lt; c</p>',
        "<ul><li>um<li>dois</ul><p>sem fechar",
        "texto solto com <b>negrito",
    ],
)
def test_politica_e_idempotente(politica, origem):
    uma_vez = politica.html(origem)
    assert politica.html(uma_vez) == uma_vez
    texto = politica.texto(origem)
    assert politica.texto(texto) == texto


@pytest.mark.spec("CMS-FUN-013")
def test_modo_de_texto_puro_tira_toda_a_marcacao(politica):
    assert politica.texto("<h1>Sessão &amp; <em>pauta</em></h1>") == "Sessão & pauta"
    assert politica.texto(None) == ""
    assert politica.html(None) == ""


@pytest.mark.spec("CMS-FUN-014")
@pytest.mark.spec("CMS-FUN-051")
def test_tag_saneia_de_novo_o_valor_antes_de_exibir():
    gravado_por_fora = (
        '<p class="x" style="position:fixed">ok</p><script>alert(1)</script>'
    )
    saida = Template("{% load cms_tags %}{% cms_html valor %}").render(
        Context({"valor": gravado_por_fora})
    )
    assert saida == "<p>ok</p>"


@pytest.mark.spec("CMS-FUN-014")
def test_tag_entrega_html_e_nao_texto_escapado():
    saida = Template("{% load cms_tags %}{% cms_html valor %}").render(
        Context({"valor": "<p>a <strong>b</strong></p>"})
    )
    assert saida == "<p>a <strong>b</strong></p>"


@pytest.mark.spec("CMS-FUN-015")
def test_so_a_politica_marca_texto_como_seguro(politica):
    assert isinstance(politica.seguro("<p>a</p>"), SafeString)
    assert not isinstance(politica.html("<p>a</p>"), SafeString)
    assert not isinstance(politica.texto("<p>a</p>"), SafeString)


@pytest.mark.spec("CMS-FUN-053")
@pytest.mark.parametrize(
    "estilo",
    [
        "position:fixed;top:0;left:0;width:100%;height:100%",
        "display:none",
        "font-size:200px",
        "color:white;background:white",
        "opacity:0",
        "z-index:99999",
        "margin-top:-500px",
    ],
)
def test_estilo_embutido_nao_muda_a_pagina(politica, estilo):
    saida = politica.html(f'<div style="{estilo};text-align:left">a</div>')
    assert saida == '<div style="text-align:left">a</div>'


# --- Estado de somente leitura -----------------------------------------------------


@pytest.mark.spec("CMS-FUN-020")
@pytest.mark.spec("CMS-FUN-052")
def test_estado_nasce_em_somente_leitura(settings):
    assert settings.CMS_SOMENTE_LEITURA is True
    assert EstadoDaVirada().somente_leitura is True
    del settings.CMS_SOMENTE_LEITURA
    assert EstadoDaVirada.from_settings().somente_leitura is True


@pytest.mark.spec("CMS-FUN-020")
@pytest.mark.spec("CMS-FUN-052")
@pytest.mark.parametrize(
    "valor,somente_leitura",
    [
        ("false", False),
        ("False", False),
        ("0", False),
        ("off", False),
        ("true", True),
        ("1", True),
        ("", True),
        ("talvez", True),
        ("  FALSE  ", False),
    ],
)
def test_so_valor_explicito_de_falso_abre_a_gravacao(
    monkeypatch, valor, somente_leitura
):
    import importlib

    from cmj.settings import cms as settings_do_cms

    monkeypatch.setenv("CMS_SOMENTE_LEITURA", valor)
    try:
        assert importlib.reload(settings_do_cms).CMS_SOMENTE_LEITURA is somente_leitura
    finally:
        monkeypatch.delenv("CMS_SOMENTE_LEITURA")
        importlib.reload(settings_do_cms)


@pytest.mark.spec("CMS-FUN-021")
def test_servico_recebe_o_estado_e_so_uma_peca_le_a_configuracao(settings):
    assert ServicoDoCms(FECHADO).gravacao_fechada() is True
    assert ServicoDoCms(ABERTO).gravacao_fechada() is False
    settings.CMS_SOMENTE_LEITURA = False
    assert ServicoDoCms().gravacao_fechada() is False
    settings.CMS_SOMENTE_LEITURA = True
    assert ServicoDoCms().gravacao_fechada() is True
    leitores = [
        ModulosDoPacote("cmj/cms").relativo(caminho)
        for caminho in ModulosDoPacote("cmj/cms").arquivos()
        if "CMS_SOMENTE_LEITURA" in caminho.read_text(encoding="utf-8")
    ]
    assert leitores == ["services/s_virada.py"]


# --- Base dos serviços -------------------------------------------------------------


@pytest.mark.spec("CMS-FUN-030")
def test_base_herda_da_camada_de_servico_do_projeto():
    assert issubclass(ServicoDoCms, CmjServicoDoModel)
    assert ServicoDoCms(FECHADO).sobrescreve("pode")


@pytest.mark.spec("CMS-FUN-030")
@pytest.mark.parametrize("acao", ACOES_DE_GRAVACAO)
def test_em_somente_leitura_ninguem_grava(django_user_model, acao):
    servico = ServicoDoCms(FECHADO)
    superusuario = django_user_model.objects.create_superuser(
        email="super@cms.teste", password="x"
    )
    for usuario in (AnonymousUser(), superusuario, None):
        assert servico.pode(usuario, acao) is False
        assert servico.pode(usuario, acao, object()) is False


@pytest.mark.spec("CMS-FUN-030")
def test_em_somente_leitura_a_leitura_segue_a_regra_do_model():
    servico = ServicoDoCms(FECHADO)
    for acao in ACOES_DE_LEITURA:
        assert servico.pode(AnonymousUser(), acao) is True


@pytest.mark.spec("CMS-FUN-030")
def test_em_somente_leitura_validar_salvar_e_excluir_recusam():
    class Registro:
        # sem campos: a camada do projeto procura os de auditoria antes de validar
        _meta = SimpleNamespace(concrete_fields=())
        salvo = excluido = False

        def save(self):
            self.salvo = True

        def delete(self):
            self.excluido = True

    servico, registro = ServicoComRegra(FECHADO), Registro()
    with pytest.raises(ValidationError) as recusa:
        servico.validar(None, registro, {}, True)
    assert recusa.value.messages == [ServicoDoCms.MENSAGEM_SOMENTE_LEITURA]
    with pytest.raises(ValidationError):
        servico.salvar(None, registro, {}, True)
    with pytest.raises(ValidationError):
        servico.excluir(None, registro)
    assert registro.salvo is False and registro.excluido is False


@pytest.mark.spec("CMS-FUN-031")
def test_registro_proprio_do_cms_nao_e_alcancado_pelo_estado():
    servico = ServicoProprio(FECHADO)
    assert servico.gravacao_fechada() is False
    for acao in ACOES_DE_GRAVACAO:
        assert servico.pode(None, acao) is True
    servico.validar(None, object(), {}, True)


@pytest.mark.spec("CMS-FUN-032")
def test_com_o_estado_desligado_vale_a_regra_de_cada_servico():
    padrao, com_regra = ServicoDoCms(ABERTO), ServicoComRegra(ABERTO)
    for acao in ACOES_DE_GRAVACAO + ACOES_DE_LEITURA:
        assert padrao.pode(None, acao) is True
    padrao.validar(None, object(), {}, True)
    assert com_regra.pode(None, "update") is True
    assert com_regra.pode(None, "delete") is False
    with pytest.raises(ValidationError) as recusa:
        com_regra.validar(None, object(), {}, False)
    assert recusa.value.message_dict == {"titulo": ["regra do model"]}


# --- Arquitetura -------------------------------------------------------------------


@pytest.mark.spec("CMS-FUN-040")
def test_so_o_migrador_e_a_conferencia_importam_o_sigad():
    modulos = ModulosDoPacote("cmj/cms")
    culpados = [
        modulos.relativo(caminho)
        for caminho in modulos.arquivos(fora=("migrador", "conferencia"))
        if VarreduraDoCodigo.do_arquivo(caminho).importa("cmj.sigad")
    ]
    assert culpados == []


@pytest.mark.spec("CMS-FUN-041")
def test_app_do_v8_nao_importa_o_cms():
    modulos = ModulosDoPacote("cmj/v8")
    culpados = [
        modulos.relativo(caminho)
        for caminho in modulos.arquivos()
        if modulos.relativo(caminho) != "urls_raiz.py"
        and VarreduraDoCodigo.do_arquivo(caminho).importa("cmj.cms")
    ]
    assert culpados == []


@pytest.mark.spec("CMS-FUN-042")
def test_fora_dos_servicos_ninguem_consulta_model_direto():
    modulos = ModulosDoPacote("cmj/cms")
    culpados = {
        modulos.relativo(caminho): linhas
        for caminho in modulos.arquivos(fora=("services", "migrador", "conferencia"))
        if (linhas := VarreduraDoCodigo.do_arquivo(caminho).acessos_a_manager)
    }
    assert culpados == {}


@pytest.mark.spec("CMS-FUN-043")
def test_marca_de_seguro_so_na_politica_e_servico_sem_requisicao():
    modulos = ModulosDoPacote("cmj/cms")
    marcas, requisicoes = {}, {}
    for caminho in modulos.arquivos():
        relativo = modulos.relativo(caminho)
        varredura = VarreduraDoCodigo.do_arquivo(caminho)
        if varredura.marcas_de_seguro and relativo != "services/s_html.py":
            marcas[relativo] = varredura.marcas_de_seguro
        if relativo.startswith("services/") and varredura.funcoes_com_requisicao:
            requisicoes[relativo] = varredura.funcoes_com_requisicao
    assert marcas == {}
    assert requisicoes == {}
    templates = modulos.RAIZ / "_templates" / "v8" / "v8" / "cms"
    for template in templates.rglob("*.html") if templates.exists() else ():
        assert "|safe" not in template.read_text(encoding="utf-8")


@pytest.mark.spec("CMS-FUN-040")
@pytest.mark.spec("CMS-FUN-041")
@pytest.mark.spec("CMS-FUN-042")
@pytest.mark.spec("CMS-FUN-043")
def test_varredura_acha_o_que_os_testes_de_arquitetura_vigiam():
    varredura = VarreduraDoCodigo.do_codigo(
        "import cmj.sigad.models\n"
        "from cmj.cms.services import s_html\n"
        "from django.utils.safestring import mark_safe\n"
        "class Servico:\n"
        "    def listar(self, request):\n"
        "        return mark_safe(Pagina.objects.all())\n"
        "    async def outra(self, *, requisicao):\n"
        "        return Pagina._base_manager.count()\n"
    )
    assert varredura.importa("cmj.sigad")
    assert varredura.importa("cmj.cms")
    assert not varredura.importa("cmj.sig")
    assert varredura.marcas_de_seguro == [6]
    assert varredura.acessos_a_manager == [6, 8]
    assert varredura.funcoes_com_requisicao == ["listar", "outra"]


@pytest.mark.spec("CMS-FUN-044")
def test_todo_campo_de_texto_do_cms_esta_declarado_e_registrado():
    models = list(apps.get_app_config("cms").get_models())
    assert CAMPOS_DE_TEXTO.pendencias(models, sanitize.RICH_TEXT_FIELDS) == []


@pytest.mark.spec("CMS-FUN-044")
def test_registro_aponta_campo_nao_declarado_e_html_fora_do_saneamento_global():
    chave = sanitize.model_key(CasaLegislativa)
    campos = [
        campo.name
        for campo in CasaLegislativa._meta.fields
        if campo.get_internal_type() == "TextField"
    ]
    assert "informacao_geral" in campos

    vazio = RegistroDeCamposDeTexto()
    assert vazio.pendencias([CasaLegislativa], {}) == [
        f"{chave}.{campo}: campo de texto não declarado" for campo in campos
    ]

    declarado = RegistroDeCamposDeTexto().declarar(chave, html=campos)
    assert declarado.modo(chave, "informacao_geral") == RegistroDeCamposDeTexto.HTML
    assert declarado.pendencias([CasaLegislativa], {}) == [
        f"{chave}.{campo}: falta em sapl.sanitize.RICH_TEXT_FIELDS" for campo in campos
    ]
    assert declarado.pendencias([CasaLegislativa], {chave: set(campos)}) == []

    como_texto = RegistroDeCamposDeTexto().declarar(chave, texto=campos)
    assert como_texto.pendencias([CasaLegislativa], {}) == []
