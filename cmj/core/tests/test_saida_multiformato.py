"""Exportação em CSV, XLSX, JSON e PDF pelo ``MultiFormatOutputMixin``
(docs/specs/core/saida-multiformato.md, CORE-MFO).

As telas de teste ficam em ``cmj/core/tests/urls_exportacao.py``. Nenhum teste
consulta o Google: a confirmação do reCAPTCHA é trocada por um mock.
"""

import datetime
import io
import json
import xml.etree.ElementTree as ET
import zipfile
from decimal import Decimal
from types import SimpleNamespace
from unittest import mock

import pytest
from django import forms
from django.contrib.auth.models import AnonymousUser
from django.contrib.messages import get_messages
from django.contrib.messages.storage.fallback import FallbackStorage
from django.contrib.sessions.backends.db import SessionStore
from django.template import Context, Template
from django.template.loader import render_to_string
from django.urls import resolve, reverse
from django.utils.html import format_html
from model_mommy import mommy

from cmj.core.services.s_exportacao import (
    Cabecalho,
    Celula,
    GeradorCsv,
    GeradorXlsx,
    MontadorDoRelatorio,
    PedidoDeExportacao,
    Planilha,
    Relatorio,
)
from cmj.mixins import MultiFormatOutputMixin
from cmj.search.views import MateriaSearchView, NormaSearchView
from sapl.base.models import Autor
from sapl.materia.models import Autoria, MateriaLegislativa

pytestmark = [
    pytest.mark.django_db,
    pytest.mark.urls("cmj.core.tests.urls_exportacao"),
]

URL = "/teste-exportacao/materias"
ESCOLHA = "/teste-exportacao/escolha"
ROTULOS = "/teste-exportacao/rotulos"
BUSCA = "/pesquisar/materia"
NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"


# ------------------------------------------------------------------ apoio


@pytest.fixture
def materias():
    """Três matérias: a primeira com dois autores, a terceira sem autor."""
    lista = [mommy.make(MateriaLegislativa, ano=2024, numero=n) for n in (1, 2, 3)]
    for materia, nome in ((lista[0], "Ana"), (lista[0], "Bia"), (lista[1], "Caio")):
        mommy.make(Autoria, materia=materia, autor=mommy.make(Autor, nome=nome))
    return lista


def recaptcha(confirmado=True):
    return mock.patch("cmj.mixins.recaptcha_confirmado", return_value=confirmado)


def sem_pdf():
    return mock.patch("cmj.mixins.make_pdf", return_value=b"%PDF-teste")


def nomes_dos_templates(response):
    return [t.name for t in response.templates]


def mensagens(response):
    return [str(m) for m in get_messages(response.wsgi_request)]


def requisicao(rf, metodo="get", dados=None, query="", user=None):
    """Requisição da pesquisa de matérias do Haystack, com sessão e
    mensagens, para chamar a view sem o cliente de teste."""
    url = BUSCA + (f"?{query}" if query else "")
    request = getattr(rf, metodo)(url, dados or {})
    request.resolver_match = resolve(BUSCA)
    request.user = user or AnonymousUser()
    request.session = SessionStore()
    request._messages = FallbackStorage(request)
    return request


def ler_xlsx(conteudo, numero=1):
    """Células da planilha ``numero`` (a primeira, por padrão): valor, se é
    fórmula e o formato de número, lidos do XML do arquivo; e os nomes das
    abas."""
    with zipfile.ZipFile(io.BytesIO(conteudo)) as z:
        nomes = z.namelist()
        compartilhados = []
        if "xl/sharedStrings.xml" in nomes:
            raiz = ET.fromstring(z.read("xl/sharedStrings.xml"))
            compartilhados = ["".join(si.itertext()) for si in raiz.iter(f"{NS}si")]
        planilha = ET.fromstring(z.read(f"xl/worksheets/sheet{numero}.xml"))
        livro = ET.fromstring(z.read("xl/workbook.xml"))
        estilos = ET.fromstring(z.read("xl/styles.xml"))
        planilhas = [n for n in nomes if n.startswith("xl/worksheets/sheet")]

    formatos = {
        int(f.get("numFmtId")): f.get("formatCode") for f in estilos.iter(f"{NS}numFmt")
    }
    xfs = estilos.find(f"{NS}cellXfs").findall(f"{NS}xf")

    celulas = {}
    for c in planilha.iter(f"{NS}c"):
        v = c.find(f"{NS}v")
        valor = None if v is None else v.text
        if c.get("t") == "s":
            valor = compartilhados[int(valor)]
        xf = xfs[int(c.get("s", 0))]
        celulas[c.get("r")] = SimpleNamespace(
            valor=valor,
            numero=c.get("t") is None and v is not None,
            formula=c.find(f"{NS}f") is not None,
            formato=formatos.get(int(xf.get("numFmtId", 0))),
            negrito=xf.get("fontId", "0") != "0",
        )
    abas = [aba.get("name") for aba in livro.iter(f"{NS}sheet")]
    return SimpleNamespace(celulas=celulas, planilhas=planilhas, abas=abas)


class FormDaBusca(forms.Form):
    q = forms.CharField(label="Pesquisar", required=False)


class Ganchos:
    """Ganchos de uma view de teste para o montador."""

    def hook_tupla(self, obj):
        return ("valor", "/link", "classe")

    def hook_lista(self, obj):
        return ["um", "dois"]

    def hook_texto(self, obj):
        return "simples"

    def hook_header_tupla(self):
        return ("Tupla", "l3cm")

    def hook_header_texto(self):
        return "Rótulo inteiro do gancho"


# ------------------------------------------------- formato e pedido (002, 003)


@pytest.mark.spec("CORE-MFO-002")
def test_formato_vem_do_post_e_depois_da_query_string(rf):
    no_post = PedidoDeExportacao.da_requisicao(
        rf.post("/x?format=csv&ano=2024", {"format": "pdf"})
    )
    na_query = PedidoDeExportacao.da_requisicao(rf.post("/x?format=csv&ano=2024"))
    sem_formato = PedidoDeExportacao.da_requisicao(rf.get("/x?ano=2024"))

    assert no_post.formato == "pdf"
    assert na_query.formato == "csv"
    assert sem_formato.formato == ""
    assert no_post.url_de_retorno == "/x?ano=2024"


@pytest.mark.spec("CORE-MFO-003")
def test_formato_invalido_volta_a_tela_com_mensagem(admin_client, materias):
    response = admin_client.get(f"{URL}?format=docx&ano=2024")

    assert response.status_code == 302
    assert response["Location"] == f"{URL}?ano=2024"
    assert "Formato de exportação inválido." in mensagens(response)


# ----------------------------------------------------- verificação (025 a 027)


@pytest.mark.spec("CORE-MFO-025")
def test_anonimo_recebe_a_pagina_de_verificacao(client, materias):
    with sem_pdf() as gerar:
        response = client.get(f"{URL}?format=csv&ano=2024")

    assert response.status_code == 200
    assert "crud/gate.html" in nomes_dos_templates(response)
    assert response.context["form_action"] == f"{URL}?format=csv&ano=2024"
    gerar.assert_not_called()


@pytest.mark.spec("CORE-MFO-025")
def test_anonimo_com_recaptcha_recusado_volta_a_pagina_com_erro(client, materias):
    with recaptcha(False):
        response = client.post(f"{URL}?format=csv", {"g-recaptcha-response": "x"})
    sem_resposta = client.post(f"{URL}?format=csv")

    assert "crud/gate.html" in nomes_dos_templates(response)
    assert response.context["error"] == "Ocorreu um erro na validação do reCAPTCHA."
    assert sem_resposta.context["error"] == "Verificação do reCAPTCHA não efetuada."


@pytest.mark.spec("CORE-MFO-025")
def test_anonimo_com_recaptcha_aceito_recebe_o_arquivo(client, materias):
    with recaptcha(True) as confirmar:
        response = client.post(f"{URL}?format=csv", {"g-recaptcha-response": "tok"})

    assert response.status_code == 200
    assert response["Content-Type"] == "text/csv"
    confirmar.assert_called_once_with("tok")


@pytest.mark.spec("CORE-MFO-025")
def test_quem_pode_listar_o_model_exporta_sem_verificacao(admin_client, materias):
    with recaptcha() as confirmar:
        response = admin_client.get(f"{URL}?format=csv")

    assert response["Content-Type"] == "text/csv"
    confirmar.assert_not_called()


@pytest.mark.spec("CORE-MFO-025")
def test_em_desenvolvimento_a_verificacao_e_dispensada(client, materias, settings):
    settings.DEBUG = True

    response = client.get(f"{URL}?format=csv")

    assert response["Content-Type"] == "text/csv"


@pytest.mark.spec("CORE-MFO-025")
def test_busca_do_haystack_tambem_passa_pela_verificacao(rf):
    view = MultiFormatOutputMixin()
    view.model = MateriaLegislativa
    view.request = requisicao(rf, query="format=csv&q=lei")

    response = view.create_response()

    assert b"g-recaptcha" in response.content
    assert b'action="/pesquisar/materia?format=csv&amp;q=lei"' in response.content


@pytest.mark.spec("CORE-MFO-026")
def test_pagina_de_verificacao_nomeia_o_formato_e_volta_a_tela(client, materias):
    response = client.get(f"{URL}?format=xlsx&ano=2024")

    assert response.context["recaptcha_gate_title"] == (
        "Exportar Matérias Legislativas em XLSX"
    )
    assert response.context["recaptcha_gate_button"] == "Baixar XLSX"
    assert response.context["recaptcha_return_url"] == f"{URL}?ano=2024"
    assert response.context["recaptcha_gate_download"] is True
    assert b"grecaptcha.reset()" in response.content


@pytest.mark.spec("CORE-MFO-027")
def test_exportacao_verificada_passa_pelo_get_da_view(client, materias):
    with recaptcha(True):
        response = client.post(
            "/teste-exportacao/get-proprio?format=json",
            {"g-recaptcha-response": "tok"},
        )

    assert response["Content-Type"] == "application/json"
    assert response["X-Get-Da-View"] == "sim"


@pytest.mark.spec("CORE-MFO-027")
def test_exportacao_verificada_nao_pula_a_permissao_da_view(client, materias):
    with recaptcha(True):
        response = client.post(
            "/teste-exportacao/negada?format=csv", {"g-recaptcha-response": "tok"}
        )

    assert response.status_code == 403


@pytest.mark.spec("CORE-MFO-027")
def test_post_sem_formato_numa_view_sem_post_responde_405(client):
    assert client.post(URL).status_code == 405


# --------------------------------------------------- conjunto exportado


@pytest.mark.spec("CORE-MFO-006")
def test_exportacao_desfaz_a_paginacao(admin_client, materias):
    response = admin_client.get(f"{URL}?format=json")

    ids = [linha[0][0] for linha in json.loads(response.content)["results"]]
    assert ids == [m.id for m in materias]


@pytest.mark.spec("CORE-MFO-006")
@pytest.mark.spec("CORE-MFO-029")
def test_pagina_ja_lida_exporta_tudo_e_conta_tudo_no_teto(
    client, admin_client, materias, settings
):
    url = "/teste-exportacao/pagina-lida"

    response = admin_client.get(f"{url}?format=json")
    tela = admin_client.get(url)

    ids = [linha[0][0] for linha in json.loads(response.content)["results"]]
    assert ids == [m.id for m in materias]
    assert len(tela.context["object_list"]) == 2

    settings.EXPORTACAO_PDF_MAX_ITEMS = 2
    with recaptcha(True), sem_pdf() as gerar:
        response = client.post(f"{url}?format=pdf", {"g-recaptcha-response": "t"})

    assert response.status_code == 302
    gerar.assert_not_called()


@pytest.mark.spec("CORE-MFO-029")
def test_pdf_acima_do_teto_volta_a_tela_com_aviso(client, materias, settings):
    settings.EXPORTACAO_PDF_MAX_ITEMS = 2

    with recaptcha(True), sem_pdf() as gerar:
        response = client.post(
            f"{URL}?format=pdf&ano=2024", {"g-recaptcha-response": "tok"}
        )

    assert response.status_code == 302
    assert response["Location"] == f"{URL}?ano=2024"
    assert any("passa de 2 registros" in m for m in mensagens(response))
    gerar.assert_not_called()


@pytest.mark.spec("CORE-MFO-029")
def test_teto_vale_so_para_o_pdf_e_para_quem_nao_pode_listar(
    client, admin_client, materias, settings
):
    settings.EXPORTACAO_PDF_MAX_ITEMS = 2

    with recaptcha(True):
        csv_anonimo = client.post(f"{URL}?format=csv", {"g-recaptcha-response": "t"})
    with sem_pdf():
        pdf_admin = admin_client.get(f"{URL}?format=pdf")

    assert csv_anonimo["Content-Type"] == "text/csv"
    assert pdf_admin["Content-Type"] == "application/pdf"


@pytest.mark.spec("CORE-MFO-008")
def test_busca_do_haystack_exporta_na_ordem_dos_resultados(rf, admin_user, materias):
    ordem = [materias[2].id, materias[0].id, materias[1].id]

    class Resultados:
        query = SimpleNamespace(highlight=True)

        def result_class(self, classe):
            return self

        def values_list(self, *campos, flat=False):
            return self

        def __iter__(self):
            return iter(ordem)

    view = MultiFormatOutputMixin()
    view.model = MateriaLegislativa
    view.formats_export = ("json",)
    view.fields_report = {"json": ["id"]}
    view.results = Resultados()
    view.request = requisicao(rf, query="format=json", user=admin_user)

    response = view.create_response()

    ids = [linha[0][0] for linha in json.loads(response.content)["results"]]
    assert ids == ordem


# ------------------------------------------------------- células e colunas


@pytest.mark.spec("CORE-MFO-010")
def test_gancho_tupla_lista_ou_valor_e_caminho_de_atributos():
    montador = MontadorDoRelatorio(
        MateriaLegislativa,
        ["tupla", "lista", "texto", "tipo__sigla", "autores"],
        ganchos=Ganchos(),
        usar_values=False,
    )
    autores = SimpleNamespace(all=lambda: ["Ana", "Bia"])
    obj = SimpleNamespace(pk=1, tipo=SimpleNamespace(sigla="PLO"), autores=autores)

    (linha,) = montador.linhas([obj])

    assert linha == (
        Celula("valor", "/link", "classe"),
        Celula(["um", "dois"]),
        Celula("simples"),
        Celula("PLO"),
        Celula("Ana - Bia"),
    )


@pytest.mark.spec("CORE-MFO-023")
def test_passo_vazio_no_caminho_da_celula_vazia():
    montador = MontadorDoRelatorio(
        MateriaLegislativa, ["tipo__sigla"], ganchos=None, usar_values=False
    )

    (linha,) = montador.linhas([SimpleNamespace(pk=1, tipo=None)])

    assert linha == (Celula(None),)


@pytest.mark.spec("CORE-MFO-011")
def test_cabecalho_do_gancho_e_do_model():
    montador = MontadorDoRelatorio(
        MateriaLegislativa, ["tupla", "texto", "ano", "tipo__sigla"], ganchos=Ganchos()
    )

    assert list(montador.cabecalhos()) == [
        Cabecalho("tupla", "Tupla", "l3cm"),
        Cabecalho("texto", "Rótulo inteiro do gancho"),
        Cabecalho("ano", "Ano"),
        Cabecalho("tipo__sigla", "Tipo de Matéria Legislativa/Sigla"),
    ]


@pytest.mark.spec("CORE-MFO-021")
def test_cabecalho_em_texto_sai_inteiro_no_xlsx(admin_client, materias):
    response = admin_client.get(f"{URL}?format=xlsx")

    assert ler_xlsx(response.content).celulas["D1"].valor == "Link"


@pytest.mark.spec("CORE-MFO-015")
def test_linhas_do_mesmo_registro_viram_uma_em_qualquer_posicao():
    chave = MontadorDoRelatorio.CHAVE
    linhas = [
        {chave: 1, "id": 1, "autor": "Ana"},
        {chave: 2, "id": 2, "autor": "Caio"},
        {chave: 1, "id": 1, "autor": "Bia"},
        {chave: 1, "id": 1, "autor": None},
        {chave: 2, "id": 2, "autor": "Caio"},
    ]
    montador = MontadorDoRelatorio(
        MateriaLegislativa, ["id", "autor"], ganchos=None, usar_values=False
    )

    assert montador.linhas(linhas) == [
        (Celula(1), Celula(["Ana", "Bia"])),
        (Celula(2), Celula("Caio")),
    ]


@pytest.mark.spec("CORE-MFO-015")
def test_relacao_multipla_sai_numa_celula_em_todos_os_formatos(admin_client, materias):
    planilha = ler_xlsx(admin_client.get(f"{URL}?format=xlsx").content).celulas
    texto_csv = admin_client.get(f"{URL}?format=csv").content.decode()
    dados = json.loads(admin_client.get(f"{URL}?format=json").content)

    assert planilha["C2"].valor == "Ana\nBia"
    assert '"Ana\nBia"' in texto_csv
    assert len(dados["results"]) == 3
    assert dados["results"][0][2] == [["Ana", "Bia"], "", ""]


@pytest.mark.spec("CORE-MFO-016")
def test_relatorio_de_uma_coluna_sai_com_uma_coluna():
    relatorio = Relatorio((Cabecalho("id", "ID"),), ((Celula(1),), (Celula(2),)))

    texto = GeradorCsv().conteudo(relatorio).decode()
    planilha = ler_xlsx(GeradorXlsx().conteudo(relatorio)).celulas

    assert texto.splitlines() == ['"ID"', "1", "2"]
    assert sorted(planilha) == ["A1", "A2", "A3"]


# ------------------------------------------------------------- geradores


@pytest.mark.spec("CORE-MFO-012")
def test_json_traz_cabecalhos_e_celulas(admin_client, materias):
    response = admin_client.get(f"{URL}?format=json")
    dados = json.loads(response.content)

    assert response["Content-Disposition"] == (
        'attachment; filename="portalcmj_teste_exportacao.json"'
    )
    assert dados["headers"]["ano"] == ["Ano", ""]
    assert dados["headers"]["texto_original"] == ["Link", ""]
    assert dados["results"][1] == [
        [materias[1].id, "", ""],
        [2024, "", ""],
        ["Caio", "", ""],
        [f"/materia/{materias[1].id}", "", ""],
    ]


@pytest.mark.spec("CORE-MFO-013")
def test_csv_neutraliza_formula_e_mantem_numeros():
    relatorio = Relatorio(
        (Cabecalho("a", "A"), Cabecalho("b", "B"), Cabecalho("c", "C")),
        ((Celula("=1+1"), Celula(-5), Celula("@soma")),),
    )

    texto = GeradorCsv().conteudo(relatorio).decode()

    assert texto.splitlines()[1] == '"\'=1+1";-5;"\'@soma"'


@pytest.mark.spec("CORE-MFO-014")
def test_xlsx_grava_texto_como_texto_numa_planilha_so(admin_client, materias):
    relatorio = Relatorio(
        (Cabecalho("a", "A"), Cabecalho("b", "B")), ((Celula("=1+1"), Celula(7)),)
    )

    planilha = ler_xlsx(GeradorXlsx().conteudo(relatorio))
    response = admin_client.get(f"{URL}?format=xlsx")

    assert planilha.planilhas == ["xl/worksheets/sheet1.xml"]
    assert planilha.celulas["A1"].negrito
    assert planilha.celulas["A2"].valor == "=1+1"
    assert not planilha.celulas["A2"].formula
    assert planilha.celulas["B2"].valor == "7"
    assert response["Content-Disposition"] == (
        'attachment; filename="portalcmj_teste_exportacao.xlsx"'
    )


@pytest.mark.spec("CORE-MFO-022")
def test_xlsx_formata_datas_e_grava_tipo_desconhecido_como_texto(settings):
    settings.TIME_ZONE = "America/Sao_Paulo"
    momento = datetime.datetime(2026, 1, 2, 13, 30, tzinfo=datetime.timezone.utc)
    relatorio = Relatorio(
        tuple(Cabecalho(c, c) for c in "abcde"),
        (
            (
                Celula(datetime.date(2026, 1, 2)),
                Celula(momento),
                Celula(Decimal("10.50")),
                Celula(SimpleNamespace(nome="x")),
                Celula(None),
            ),
        ),
    )

    celulas = ler_xlsx(GeradorXlsx().conteudo(relatorio)).celulas

    assert (celulas["A2"].valor, celulas["A2"].formato) == ("46024", "dd/mm/yyyy")
    assert celulas["B2"].formato == "dd/mm/yyyy hh:mm"
    assert celulas["B2"].valor.startswith("46024.4375")  # 10h30 no horário local
    assert celulas["C2"].valor == "10.50"
    assert celulas["D2"].valor.startswith("namespace(")
    assert "E2" not in celulas


@pytest.mark.spec("CORE-MFO-017")
def test_pdf_abre_no_navegador_com_o_nome_da_rota(admin_client, materias):
    with sem_pdf() as gerar:
        response = admin_client.get(f"{URL}?format=pdf")

    assert response["Content-Type"] == "application/pdf"
    assert response["Content-Disposition"] == (
        'inline; filename="portalcmj_teste_exportacao.pdf"'
    )
    assert "<table>" in gerar.call_args.kwargs["main_template"]


@pytest.mark.spec("CORE-MFO-017")
def test_pdf_usa_o_template_proprio_da_view_antes_do_generico():
    assert MultiFormatOutputMixin().get_template_pdf() == [
        "relatorios/pdf/MultiFormatOutputMixin_pdf.html",
        "relatorios/pdf/json_to_pdf.html",
    ]


@pytest.mark.spec("CORE-MFO-018")
def test_pdf_generico_escapa_os_valores_e_aceita_marcacao_do_gancho():
    relatorio = Relatorio(
        (Cabecalho("a", "A"), Cabecalho("b", "B"), Cabecalho("c", "C")),
        (
            (
                Celula("<b>texto</b>"),
                Celula(format_html("<i>{}</i>", "<b>do gancho</b>")),
                Celula(["<u>item</u>", None]),
            ),
        ),
    )

    html = render_to_string(
        "relatorios/pdf/json_to_pdf.html", {"json_results": relatorio.como_json()}
    )

    assert "&lt;b&gt;texto&lt;/b&gt;" in html
    assert "<i>&lt;b&gt;do gancho&lt;/b&gt;</i>" in html
    assert "<li>&lt;u&gt;item&lt;/u&gt;</li>" in html
    assert "<b>" not in html and "None" not in html


@pytest.mark.spec("CORE-MFO-019")
@pytest.mark.parametrize("formato", ["csv", "xlsx", "json", "pdf"])
def test_arquivo_exportado_nao_vai_para_cache(admin_client, materias, formato):
    with sem_pdf():
        response = admin_client.get(f"{URL}?format={formato}")

    assert response["Cache-Control"] == "no-cache"
    assert response["Pragma"] == "no-cache"
    assert response["Expires"] == "0"


@pytest.mark.spec("CORE-MFO-020")
def test_botoes_de_exportacao_nao_sao_seguidos_por_robos():
    html = Template('{% include "crud/format_options.html" %}').render(
        Context(
            {
                "formats_export": ("csv", "xlsx", "json", "pdf"),
                "url_reverse": "teste_exportacao",
                "filter_url": "&ano=2024",
            }
        )
    )

    assert html.count('rel="nofollow"') == 4
    assert f'href="{URL}?format=xlsx&amp;ano=2024"' in html


# ------------------------------------------------------- telas que usam


@pytest.mark.spec("CORE-MFO-024")
@pytest.mark.parametrize("view", [MateriaSearchView, NormaSearchView])
def test_ganchos_do_pdf_da_busca_escapam_os_textos(view):
    obj = SimpleNamespace(id=1, epigrafe="<b>PLO 1</b>", ementa="<i>Ementa</i>")

    html = view.hook_epigrafe_ementa(view.__new__(view), obj)

    assert "&lt;b&gt;PLO 1&lt;/b&gt;" in html
    assert "&lt;i&gt;Ementa&lt;/i&gt;" in html
    assert html.startswith('<a href="')


@pytest.mark.spec("CORE-MFO-024")
def test_autores_do_pdf_da_busca_de_materias_saem_escapados():
    obj = SimpleNamespace(
        autores=SimpleNamespace(values_list=lambda *a, **k: ["<b>Ana</b>"])
    )

    (autor,) = MateriaSearchView.hook_autores_for_pdf(None, obj)

    assert autor == '<span class="whitespace">&lt;b&gt;Ana&lt;/b&gt;</span>'


@pytest.mark.spec("CORE-MFO-030")
def test_filtros_do_pdf_da_busca_de_materias_saem_escapados(rf):
    view = MateriaSearchView()
    view.request = requisicao(rf, query="format=pdf&q=%3Cb%3Emarca%3C/b%3E")
    # o formulário real consulta views SQL que não existem no banco de teste;
    # o que importa aqui é o texto da busca
    view.form = FormDaBusca(view.request.GET)

    with sem_pdf() as gerar:
        view.render_to_pdf({"object_list": MateriaLegislativa.objects.none()})

    html = gerar.call_args.kwargs["main_template"]
    assert "&lt;b&gt;marca&lt;/b&gt;" in html
    assert "<b>marca</b>" not in html


@pytest.mark.spec("CORE-MFO-028")
def test_pdf_de_votacoes_exige_ano_tambem_depois_da_verificacao(client):
    url = reverse("sapl.sessao:votacoes_pesquisa")

    with recaptcha(True), sem_pdf() as gerar:
        response = client.post(f"{url}?format=pdf", {"g-recaptcha-response": "tok"})

    assert response.status_code == 302
    assert response["Location"] == url
    gerar.assert_not_called()


# ------------------------------------------- apelidos do formato (CORE-MFO-031)


@pytest.mark.spec("CORE-MFO-031")
def test_apelido_pede_o_formato_e_sai_do_endereco_de_retorno(rf):
    apelidos = {"pdf": "pdf"}

    pelo_apelido = PedidoDeExportacao.da_requisicao(
        rf.get("/x?pdf=Gerar&ano=2024"), apelidos=apelidos
    )
    format_primeiro = PedidoDeExportacao.da_requisicao(
        rf.get("/x?pdf&format=csv"), apelidos=apelidos
    )
    sem_apelido = PedidoDeExportacao.da_requisicao(rf.get("/x?pdf&ano=2024"))

    assert pelo_apelido.formato == "pdf"
    assert pelo_apelido.url_de_retorno == "/x?ano=2024"
    assert format_primeiro.formato == "csv"
    assert sem_apelido.formato == ""


@pytest.mark.spec("CORE-MFO-031")
def test_apelido_passa_pela_verificacao_como_o_formato(client, materias):
    with sem_pdf() as gerar:
        response = client.get(f"{ESCOLHA}?pdf&ano=2024")

    assert "crud/gate.html" in nomes_dos_templates(response)
    assert response.context["form_action"] == f"{ESCOLHA}?pdf&ano=2024"
    gerar.assert_not_called()

    with recaptcha(), sem_pdf():
        response = client.post(
            f"{ESCOLHA}?pdf&ano=2024", {"g-recaptcha-response": "token"}
        )

    assert response["Content-Type"] == "application/pdf"


# -------------------------------------------- página de escolha (CORE-MFO-032)


@pytest.mark.spec("CORE-MFO-032")
def test_pagina_de_escolha_tem_um_botao_por_formato_e_o_recaptcha(client, materias):
    response = client.get(f"{ESCOLHA}?exportar=Exportar&ano=2024")

    assert response.status_code == 200
    assert "crud/gate.html" in nomes_dos_templates(response)
    assert response.context["exportacao_botoes"] == [
        ("csv", "CSV"),
        ("xlsx", "XLSX"),
        ("json", "JSON"),
        ("pdf", "PDF"),
    ]
    assert response.context["recaptcha_return_url"] == f"{ESCOLHA}?ano=2024"
    assert response.context["form_action"] == f"{ESCOLHA}?exportar=Exportar&ano=2024"
    html = response.content.decode()
    assert 'name="format" value="xlsx"' in html
    assert "g-recaptcha" in html
    assert response.context["recaptcha_gate_title"] == (
        f"Exportar {MateriaLegislativa._meta.verbose_name_plural}"
    )


@pytest.mark.spec("CORE-MFO-034")
def test_rotulo_do_botao_e_o_da_tela_ou_o_formato_em_maiusculas(client, materias):
    response = client.get(f"{ROTULOS}?exportar&ano=2024")

    assert response.context["exportacao_botoes"] == [
        ("csv", "Planilha simples"),
        ("xlsx", "XLSX"),
        ("json", "JSON"),
        ("pdf", "Documento"),
    ]
    html = response.content.decode()
    assert "Planilha simples" in html
    assert 'name="format" value="pdf"' in html

    # a tela sem rótulos continua com o formato em maiúsculas
    padrao = client.get(f"{ESCOLHA}?exportar&ano=2024")
    assert [r for _f, r in padrao.context["exportacao_botoes"]] == [
        "CSV",
        "XLSX",
        "JSON",
        "PDF",
    ]


@pytest.mark.spec("CORE-MFO-036")
def test_botao_de_formato_que_troca_a_pagina_nao_avisa_de_download(client, materias):
    html = client.get(f"{ROTULOS}?exportar&ano=2024").content.decode()

    assert 'value="pdf" data-pagina="1"' in html
    assert 'value="csv">' in html
    # o aviso de download e o reinício do reCAPTCHA pulam esse botão
    assert "getAttribute('data-pagina')" in html

    # a tela que não declara formatos de página não marca nenhum botão
    padrao = client.get(f"{ESCOLHA}?exportar&ano=2024").content.decode()
    assert "data-pagina=" not in padrao


@pytest.mark.spec("CORE-MFO-035")
def test_titulo_da_pagina_de_escolha_vem_de_get_exportacao_titulo(client, materias):
    personalizada = client.get(f"{ROTULOS}?exportar&ano=2024")
    padrao = client.get(f"{ESCOLHA}?exportar&ano=2024")

    assert personalizada.context["recaptcha_gate_title"] == "Baixar as matérias"
    assert "Baixar as matérias" in personalizada.content.decode()
    assert padrao.context["recaptcha_gate_title"] == (
        f"Exportar {MateriaLegislativa._meta.verbose_name_plural}"
    )


@pytest.mark.spec("CORE-MFO-032")
def test_pagina_de_escolha_sem_recaptcha_para_quem_pode_listar(admin_client, materias):
    response = admin_client.get(f"{ESCOLHA}?exportar&ano=2024")

    assert "crud/gate.html" in nomes_dos_templates(response)
    assert response.context["exportacao_sem_verificacao"] is True
    html = response.content.decode()
    assert "g-recaptcha" not in html
    assert "recaptcha/api.js" not in html
    assert 'name="format" value="pdf"' in html

    response = admin_client.post(f"{ESCOLHA}?exportar&ano=2024", {"format": "csv"})

    assert response["Content-Type"] == "text/csv"


@pytest.mark.spec("CORE-MFO-032")
def test_escolha_com_recaptcha_aceito_gera_o_formato_do_botao(client, materias):
    with recaptcha():
        response = client.post(
            f"{ESCOLHA}?exportar&ano=2024",
            {"format": "xlsx", "g-recaptcha-response": "token"},
        )

    assert response["Content-Type"] == GeradorXlsx.content_type
    assert response["Content-Disposition"] == (
        'attachment; filename="portalcmj_teste_exportacao_escolha.xlsx"'
    )


@pytest.mark.spec("CORE-MFO-032")
def test_escolha_com_recaptcha_recusado_volta_a_escolha_com_erro(client, materias):
    with recaptcha(False):
        response = client.post(
            f"{ESCOLHA}?exportar&ano=2024",
            {"format": "xlsx", "g-recaptcha-response": "token"},
        )

    assert "crud/gate.html" in nomes_dos_templates(response)
    assert response.context["error"]
    assert len(response.context["exportacao_botoes"]) == 4


@pytest.mark.spec("CORE-MFO-032")
def test_tela_sem_escolha_ignora_o_parametro_exportar(client, materias):
    response = client.get(f"{URL}?exportar")

    assert response.status_code == 200
    assert "crud/gate.html" not in nomes_dos_templates(response)


# ------------------------------------ várias planilhas no XLSX (CORE-MFO-033)


@pytest.mark.spec("CORE-MFO-033")
def test_xlsx_com_varias_planilhas_e_formato_de_numero_por_coluna():
    cabecalhos = (Cabecalho("nome", "Nome"), Cabecalho("valor", "Valor"))
    primeira = Planilha(
        "Grupos",
        Relatorio(cabecalhos, ((Celula("A"), Celula(Decimal("1234.5"))),)),
        {"valor": "#,##0.00"},
    )
    segunda = Planilha("Itens", Relatorio(cabecalhos, ((Celula("=1+1"), Celula(7)),)))

    conteudo = GeradorXlsx().conteudo([primeira, segunda])
    grupos = ler_xlsx(conteudo, 1)
    itens = ler_xlsx(conteudo, 2)

    assert grupos.abas == ["Grupos", "Itens"]
    assert grupos.celulas["B2"].valor == "1234.5"
    assert grupos.celulas["B2"].formato == "#,##0.00"
    assert itens.celulas["A2"].valor == "=1+1"
    assert not itens.celulas["A2"].formula
    assert itens.celulas["B2"].formato is None


def hiperlinks_do_xlsx(conteudo, numero=1):
    """Os hiperlinks da planilha ``numero``: célula -> destino."""
    rel = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
    with zipfile.ZipFile(io.BytesIO(conteudo)) as z:
        planilha = ET.fromstring(z.read(f"xl/worksheets/sheet{numero}.xml"))
        caminho = f"xl/worksheets/_rels/sheet{numero}.xml.rels"
        relacoes = ET.fromstring(z.read(caminho)) if caminho in z.namelist() else None
    destinos = {}
    if relacoes is not None:
        destinos = {r.get("Id"): r.get("Target") for r in relacoes}
    return {
        h.get("ref"): destinos.get(h.get(rel)) for h in planilha.iter(f"{NS}hyperlink")
    }


@pytest.mark.spec("CORE-MFO-037")
def test_xlsx_grava_hiperlink_so_nos_campos_da_planilha_e_so_http():
    cabecalhos = (Cabecalho("nome", "Nome"), Cabecalho("url", "URL"))
    linhas = (
        (
            Celula("A", "https://portal/a"),
            Celula("https://portal/a", "https://portal/a"),
        ),
        (Celula("B"), Celula("javascript:alert(1)", "javascript:alert(1)")),
        (Celula("C"), Celula("")),
    )
    com_link = Planilha(
        "Com", Relatorio(cabecalhos, linhas), hiperlinks=frozenset({"url"})
    )
    sem_link = Planilha("Sem", Relatorio(cabecalhos, linhas))

    conteudo = GeradorXlsx().conteudo([com_link, sem_link])

    # só o campo declarado, e só com http ou https; o texto é o valor
    assert hiperlinks_do_xlsx(conteudo, 1) == {"B2": "https://portal/a"}
    celulas = ler_xlsx(conteudo, 1).celulas
    assert celulas["B2"].valor == "https://portal/a"
    assert celulas["B3"].valor == "javascript:alert(1)"
    assert "B4" not in celulas or celulas["B4"].valor is None
    # sem hiperlinks declarados, nada muda (CORE-MFO-033)
    assert hiperlinks_do_xlsx(conteudo, 2) == {}
