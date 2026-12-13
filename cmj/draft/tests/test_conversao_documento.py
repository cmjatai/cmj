"""Conversão de documento e planilha em PDF (docs/specs/draft/draft.md)."""

import io
import shutil
import subprocess
import zipfile
from xml.sax.saxutils import quoteattr

import pymupdf
import pytest

from cmj.draft.services.s_conversao_documento import (
    ConversorDeDocumento,
    ErroDeConversao,
)
from cmj.utils.processo_isolado import IsolamentoIndisponivel
from cmj.utils.tests.test_processo_isolado import precisa_de_isolamento

MAGENTA = (255, 0, 255)
ODF = "urn:oasis:names:tc:opendocument:xmlns"

precisa_do_libreoffice = pytest.mark.skipif(
    not shutil.which("soffice"), reason="sem o LibreOffice"
)


def _imagem():
    pixmap = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 40, 40))
    pixmap.set_rect(pixmap.irect, MAGENTA)
    return pixmap.tobytes("png")


def _odf(tipo, corpo, estilos="", partes=()):
    """Um ODT ou ODS mínimo."""
    mime = {
        "odt": "application/vnd.oasis.opendocument.text",
        "ods": "application/vnd.oasis.opendocument.spreadsheet",
    }[tipo]
    espacos = " ".join(
        f'xmlns:{prefixo}="{ODF}:{nome}:1.0"'
        for prefixo, nome in (
            ("office", "office"),
            ("text", "text"),
            ("table", "table"),
            ("draw", "drawing"),
            ("style", "style"),
            ("svg", "svg-compatible"),
        )
    )
    entradas = "".join(
        f'<manifest:file-entry manifest:full-path="{nome}" manifest:media-type="{m}"/>'
        for nome, m in (
            ("/", mime),
            ("content.xml", "text/xml"),
            *((nome, "image/png") for nome, _ in partes),
        )
    )
    arquivo = io.BytesIO()
    with zipfile.ZipFile(arquivo, "w") as z:
        z.writestr("mimetype", mime)
        z.writestr(
            "META-INF/manifest.xml",
            f'<manifest:manifest xmlns:manifest="{ODF}:manifest:1.0">{entradas}'
            "</manifest:manifest>",
        )
        z.writestr(
            "content.xml",
            f"<office:document-content {espacos} "
            'xmlns:xlink="http://www.w3.org/1999/xlink" office:version="1.2">'
            f"<office:automatic-styles>{estilos}</office:automatic-styles>"
            f"<office:body>{corpo}</office:body></office:document-content>",
        )
        for nome, conteudo in partes:
            z.writestr(nome, conteudo)
    return arquivo.getvalue()


def _quadro(href, posicao='text:anchor-type="as-char"'):
    return (
        f'<draw:frame svg:width="3cm" svg:height="3cm" {posicao}>'
        f"<draw:image xlink:href={quoteattr(href)} xlink:type='simple'/></draw:frame>"
    )


def _texto(href, **kwargs):
    return _odf(
        "odt",
        f"<office:text><text:p>Corpo {_quadro(href)}</text:p></office:text>",
        **kwargs,
    )


def _fundo(href):
    return _odf(
        "odt",
        '<office:text><text:p text:style-name="P1">Corpo</text:p></office:text>',
        estilos=(
            '<style:style style:name="P1" style:family="paragraph">'
            f"<style:paragraph-properties><style:background-image "
            f"xlink:href={quoteattr(href)}/></style:paragraph-properties></style:style>"
        ),
    )


def _planilha(href=None):
    desenho = (
        f"<table:shapes>{_quadro(href, 'svg:x=\"1cm\" svg:y=\"2cm\"')}</table:shapes>"
        if href
        else ""
    )
    return _odf(
        "ods",
        f'<office:spreadsheet><table:table table:name="A">{desenho}<table:table-row>'
        '<table:table-cell office:value-type="string"><text:p>Corpo</text:p>'
        "</table:table-cell></table:table-row></table:table></office:spreadsheet>",
    )


def _tem_magenta(doc):
    for pagina in doc:
        pixmap = pagina.get_pixmap()
        for x in range(0, pixmap.width, 8):
            for y in range(0, pixmap.height, 8):
                r, g, b = pixmap.pixel(x, y)[:3]
                if r > 230 and g < 40 and b > 230:
                    return True
    return False


@pytest.fixture
def converter(tmp_path):
    def converte(conteudo, tipo):
        origem, destino = tmp_path / f"000000012.{tipo}", tmp_path / "000000012.pdf"
        origem.write_bytes(conteudo)
        ConversorDeDocumento().converter(origem, tipo, destino)
        assert origem.read_bytes() == conteudo
        return pymupdf.open(destino)

    return converte


@precisa_do_libreoffice
@precisa_de_isolamento
@pytest.mark.django_db
@pytest.mark.spec("ARQ-DFT-036")
def test_texto_e_planilha_viram_pdf_com_o_conteudo_do_documento(converter):
    imagem = ("Pictures/a.png", _imagem())
    texto = converter(_texto(imagem[0], partes=[imagem]), "odt")

    assert "Corpo" in texto[0].get_text()
    assert _tem_magenta(texto)
    assert "Corpo" in converter(_planilha(), "ods")[0].get_text()


@precisa_do_libreoffice
@precisa_de_isolamento
@pytest.mark.django_db
@pytest.mark.spec("ARQ-DFT-043")
@pytest.mark.parametrize(
    "tipo, monta", [("odt", _texto), ("odt", _fundo), ("ods", _planilha)]
)
def test_pdf_traz_so_o_que_esta_dentro_do_documento(converter, tmp_path, tipo, monta):
    imagem = tmp_path / "imagem.png"
    imagem.write_bytes(_imagem())

    doc = converter(monta(imagem.as_uri()), tipo)

    assert "Corpo" in doc[0].get_text()
    assert not _tem_magenta(doc)


class _Isolado:
    """Faz o papel do LibreOffice: grava, ou não, o PDF na pasta da conversão."""

    def __init__(self, pdf=None, codigo=0, erro=None):
        self.pdf, self.codigo, self.erro = pdf, codigo, erro

    def __call__(self, leitura, escrita, soquete):
        self.pasta = escrita[0]
        return self

    def rodar(self, comando, ambiente, tempo_limite):
        self.comando = comando
        if self.erro:
            raise self.erro
        if self.pdf is not None:
            (self.pasta / "documento.pdf").write_bytes(self.pdf)
        return subprocess.CompletedProcess(comando, self.codigo, "saída")


@pytest.mark.django_db
@pytest.mark.spec("ARQ-DFT-037", "ARQ-DFT-038")
@pytest.mark.parametrize(
    "isolado, mensagem",
    [
        (_Isolado(codigo=1), "Não foi possível converter"),
        (_Isolado(), "Não foi possível converter"),
        (_Isolado(pdf=b""), "Não foi possível converter"),
        (_Isolado(pdf=b"texto"), "Não foi possível converter"),
        (_Isolado(erro=subprocess.TimeoutExpired("soffice", 120)), "demorou demais"),
        (_Isolado(erro=IsolamentoIndisponivel("sem suporte")), "indisponível"),
    ],
)
def test_conversao_que_falha_nao_grava_o_destino(tmp_path, isolado, mensagem):
    origem, destino = tmp_path / "a.docx", tmp_path / "a.pdf"
    origem.write_bytes(b"documento")

    with pytest.raises(ErroDeConversao, match=mensagem):
        ConversorDeDocumento(isolado=isolado).converter(origem, "docx", destino)

    assert origem.read_bytes() == b"documento"
    assert not destino.exists()


@pytest.mark.django_db
@pytest.mark.spec("ARQ-DFT-038")
def test_cada_conversao_tem_pasta_e_perfil_proprios_e_descartaveis(tmp_path):
    origem = tmp_path / "a.rtf"
    origem.write_bytes(b"documento")
    doc = pymupdf.open()
    doc.new_page()
    isolado = _Isolado(pdf=doc.tobytes())
    pastas, perfis = [], []

    for _ in range(2):
        ConversorDeDocumento(isolado=isolado).converter(
            origem, "doc", tmp_path / "a.pdf"
        )
        pastas.append(isolado.pasta)
        perfis.append(isolado.comando[1])
        assert isolado.comando[-1] == str(isolado.pasta / "documento.doc")

    assert pastas[0] != pastas[1]
    assert perfis == [
        f"-env:UserInstallation={(p / 'perfil').as_uri()}" for p in pastas
    ]
    assert not any(p.exists() for p in pastas)


@pytest.mark.django_db
@pytest.mark.spec("ARQ-DFT-043")
def test_resultado_que_nao_e_arquivo_comum_e_recusado(tmp_path):
    origem, destino = tmp_path / "a.doc", tmp_path / "a.pdf"
    origem.write_bytes(b"documento")
    outro = tmp_path / "outro.pdf"
    doc = pymupdf.open()
    doc.new_page()
    doc.save(outro)

    class Vinculo(_Isolado):
        def rodar(self, comando, ambiente, tempo_limite):
            (self.pasta / "documento.pdf").symlink_to(outro)
            return subprocess.CompletedProcess(comando, 0, "")

    with pytest.raises(ErroDeConversao):
        ConversorDeDocumento(isolado=Vinculo()).converter(origem, "doc", destino)

    assert not destino.exists()


@pytest.mark.django_db
@pytest.mark.spec("ARQ-DFT-036")
def test_documento_e_convertido_no_fuso_da_aplicacao(tmp_path, settings):
    origem = tmp_path / "a.doc"
    origem.write_bytes(b"documento")
    ambientes = []

    class Ambiente(_Isolado):
        def rodar(self, comando, ambiente, tempo_limite):
            ambientes.append(ambiente)
            return super().rodar(comando, ambiente, tempo_limite)

    with pytest.raises(ErroDeConversao):
        ConversorDeDocumento(isolado=Ambiente()).converter(
            origem, "doc", tmp_path / "a.pdf"
        )

    assert ambientes[0]["TZ"] == settings.TIME_ZONE == "America/Sao_Paulo"
