"""Diagramação do PDF da ata eletrônica (docs/specs/sessao/ata-pdf.md)."""

import re
from unittest import mock

import pytest
from weasyprint import HTML
from weasyprint.formatting_structure.boxes import LineBox, TextBox

from cmj.core.services.s_html_para_pdf import EspacosJuntoDasTags
from cmj.mixins import PdfOutputMixin
from sapl.sessao.views.resumos import ResumoAtaPdfView

pytestmark = pytest.mark.django_db

# Parágrafo em que o resto do texto, "ff ... mm", enche a segunda linha e só
# passa da largura pelo espaço que vem antes do <strong>.
PARAGRAFO = (
    '<p style="width:60mm;font:12pt monospace;margin:0">'
    "INICIO aa bb cc dd ee ff gg hh ii jj kk ll mm\n\n   "
    "<strong>| XX YY ZZ</strong> fim</p>"
)


class LinhasDoPdf:
    """Texto de cada linha do PDF, lido da diagramação do WeasyPrint."""

    def __init__(self, html):
        self.documento = HTML(string=html).render()

    def linhas(self):
        linhas = []
        for pagina in self.documento.pages:
            self._percorrer(pagina._page_box, linhas)
        return linhas

    def _percorrer(self, caixa, linhas):
        if isinstance(caixa, LineBox):
            linhas.append(" ".join(self._textos(caixa).split()))
            return
        for filha in getattr(caixa, "children", ()):
            self._percorrer(filha, linhas)

    def _textos(self, caixa):
        if isinstance(caixa, TextBox):
            return caixa.text
        return "".join(self._textos(f) for f in getattr(caixa, "children", ()))


class TextoVisivel:
    """Texto que o leitor vê: sem tags, com o espaço juntado e o <br> como quebra."""

    QUEBRA = "\x00"

    def ler(self, html):
        html = re.sub(r"</?br[^>]*>", self.QUEBRA, html)
        html = re.sub(r"<[^>]+>", "", html)
        return [" ".join(linha.split()) for linha in html.split(self.QUEBRA)]


@pytest.mark.spec("SESSAO-ATA-001")
def test_paragrafo_ajustado_nao_interrompe_linha():
    html = EspacosJuntoDasTags().aplicar(PARAGRAFO)

    assert LinhasDoPdf(html).linhas() == [
        "INICIO aa bb cc dd ee",
        "ff gg hh ii jj kk ll mm",
        "| XX YY ZZ fim",
    ]


@pytest.mark.spec("SESSAO-ATA-001")
def test_pdf_da_ata_aplica_o_ajuste():
    ajustes = ResumoAtaPdfView.ajustes_do_html

    assert any(isinstance(ajuste, EspacosJuntoDasTags) for ajuste in ajustes)


@pytest.mark.spec("SESSAO-ATA-001")
def test_pdf_output_mixin_entrega_o_html_ajustado(rf):
    class View(PdfOutputMixin):
        template_name = "qualquer.html"
        kwargs = {}
        ajustes_do_html = (EspacosJuntoDasTags(),)

        def get_context_data(self):
            return {}

    view = View()
    view.request = rf.get("/sessao/1/ata_eletronica.pdf")

    with (
        mock.patch("cmj.mixins.render_to_string", return_value="texto <b>x</b>"),
        mock.patch("cmj.mixins.make_pdf", return_value=b"%PDF") as gerar,
    ):
        view.render_to_response({})

    assert gerar.call_args.kwargs["main_template"] == "texto<b> x</b>"


@pytest.mark.spec("SESSAO-ATA-002")
@pytest.mark.parametrize(
    "entrada, esperado",
    [
        ("texto\n   <strong>| TÍTULO</strong>", "texto<strong> | TÍTULO</strong>"),
        (
            'fim. <b style="font-size: 150%">&bull;</b>',
            'fim.<b style="font-size: 150%"> &bull;</b>',
        ),
        ("<b>Presidente: </b>Nome", "<b>Presidente:</b> Nome"),
        ("texto </b>\n  <b>outro", "texto</b><b> outro"),
        ("linha  <br>seguinte ___ </br>", "linha<br>seguinte ___</br>"),
        ("texto <br/>x", "texto<br/>x"),
        ("a <body> b <div>c", "a <body> b <div>c"),
        ("a&nbsp;<b>b</b>", "a&nbsp;<b>b</b>"),
        ("a <b>b</b>", "a <b>b</b>"),
    ],
)
def test_espaco_passa_para_o_lado_de_dentro_do_texto(entrada, esperado):
    assert EspacosJuntoDasTags().aplicar(entrada) == esperado


@pytest.mark.spec("SESSAO-ATA-002")
def test_ajuste_nao_muda_o_texto_visivel():
    html = (
        "<p><strong>IDENTIFICAÇÃO: </strong> Abertura ; <b>Presidente: </b>"
        " Nome / PL\n  <strong>| MATÉRIAS: </strong>\n  "
        '<b style="font-size: 150%">&bull;</b>\n <b>PLOE 076/2026</b>,'
        " Altera o plano <br> Resultado: Aprovado. <i>fim </i>.</p>"
    )
    leitor = TextoVisivel()

    assert leitor.ler(EspacosJuntoDasTags().aplicar(html)) == leitor.ler(html)
