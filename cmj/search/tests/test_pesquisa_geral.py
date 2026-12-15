import re
import sys
from pathlib import Path

import pytest
from django.apps import apps
from django.conf import settings
from django.template import Context, Template

from cmj.core.services.s_referencia_de_model import ReferenciaDeModel
from cmj.search.forms import CmjSearchForm

pytestmark = pytest.mark.django_db

ROTA = "/pesquisar/"


@pytest.fixture
def sem_solr(monkeypatch):
    monkeypatch.setattr(CmjSearchForm, "search", lambda form: [])


@pytest.fixture
def modulo_fora_da_memoria():
    anterior = sys.modules.pop("colorsys", None)
    yield "colorsys"
    if anterior:
        sys.modules["colorsys"] = anterior


class Titulo:

    def __init__(self, resposta):
        html = resposta.content.decode()
        titulo = re.search(r"<h1[^>]*container-search[^>]*>(.*?)<a ", html, re.S)
        self.texto = " ".join(titulo.group(1).split())


@pytest.mark.spec("CORE-PSQ-001")
@pytest.mark.parametrize("metodo", ["get", "post"])
@pytest.mark.parametrize(
    "pedido", ["materia.materialegislativa", "norma.normajuridica"]
)
def test_titulo_nomeia_o_conteudo_indexado(client, sem_solr, metodo, pedido):
    resposta = getattr(client, metodo)(ROTA, {"fix_model": "1", "models": pedido})

    plural = apps.get_model(pedido)._meta.verbose_name_plural
    assert resposta.status_code == 200
    assert Titulo(resposta).texto == f"Pesquisa Geral em {plural}"


@pytest.mark.spec("CORE-PSQ-001")
@pytest.mark.parametrize("metodo", ["get", "post"])
@pytest.mark.parametrize(
    "pedido",
    [None, "", "semponto", "core.user", "nao.existe"],
)
def test_titulo_sem_nome_para_o_que_nao_e_indexado(client, sem_solr, metodo, pedido):
    dados = {"fix_model": "1"}
    if pedido is not None:
        dados["models"] = pedido

    resposta = getattr(client, metodo)(ROTA, dados)

    assert resposta.status_code == 200
    assert Titulo(resposta).texto == "Pesquisa Geral"


@pytest.mark.spec("CORE-PSQ-002")
@pytest.mark.parametrize(
    "referencia, label",
    [
        ("core.Trecho", "core.trecho"),
        ("cmj.core.models.Trecho", "core.trecho"),
        ("sapl.parlamentares.models.Partido", "parlamentares.partido"),
    ],
)
def test_referencia_registrada(referencia, label):
    model = ReferenciaDeModel.from_settings().model(referencia)

    assert model._meta.label_lower == label


@pytest.mark.spec("CORE-PSQ-002")
@pytest.mark.parametrize(
    "referencia",
    ["", "semponto", "core.", "core.Inexistente", "colorsys.rgb_to_hsv", "os.sep"],
)
def test_referencia_fora_do_registro(modulo_fora_da_memoria, referencia):
    assert ReferenciaDeModel.from_settings().model(referencia) is None
    assert modulo_fora_da_memoria not in sys.modules


@pytest.mark.spec("CORE-PSQ-002")
@pytest.mark.parametrize("biblioteca", ["common_cmj_tags", "common_tags"])
def test_tag_de_nome_de_model(biblioteca):
    html = Template(
        "{% load " + biblioteca + " %}"
        "{% model_verbose_name_plural 'cmj.core.models.Trecho' %}"
    ).render(Context())

    assert html == str(apps.get_model("core", "Trecho")._meta.verbose_name_plural)


@pytest.mark.spec("CORE-PSQ-002")
@pytest.mark.parametrize("biblioteca", ["common_cmj_tags", "common_tags"])
def test_tag_so_usa_o_registro(modulo_fora_da_memoria, biblioteca):
    html = Template(
        "{% load " + biblioteca + " %}"
        "{% model_verbose_name_plural 'colorsys.rgb_to_hsv' %}"
    ).render(Context())

    assert html == ""
    assert modulo_fora_da_memoria not in sys.modules


@pytest.mark.spec("CORE-PSQ-002")
def test_toda_referencia_escrita_nos_templates_existe():
    if "arq" not in [modulo.nome for modulo in settings.MODULOS_ATIVOS]:
        pytest.skip("há templates que citam models do módulo opcional")

    chamada = re.compile(
        r"(?:model_verbose_name(?:_plural)?|fieldclass_verbose_name)\s+"
        r"['\"]([^'\"]+)['\"]"
    )
    citadas = {
        referencia
        for pasta in settings.TEMPLATES[0]["DIRS"]
        for arquivo in Path(pasta).rglob("*.html")
        for referencia in chamada.findall(arquivo.read_text(errors="ignore"))
    }
    resolvedor = ReferenciaDeModel.from_settings()

    assert citadas
    assert [r for r in sorted(citadas) if resolvedor.model(r) is None] == []
