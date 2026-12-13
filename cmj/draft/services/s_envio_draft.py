import logging
import tempfile
from dataclasses import dataclass, field
from io import BytesIO
from pathlib import Path

import pymupdf
from django.core.files import File
from django.db import transaction
from django.db.models import Max
from PIL import Image, ImageOps, ImageSequence

from cmj.draft.models import Draft, DraftMidia
from cmj.draft.services.s_conversao_documento import (
    ERROS_DE_PDF,
    ConversorDeDocumento,
    ErroDeConversao,
)
from cmj.draft.services.s_edicao_draft import LimiteDoDraft
from cmj.draft.services.s_paginas_draft import PadronizarEmA4
from cmj.utils.utils_files import TIPOS_MIDIAS_PERMITIDOS

logger = logging.getLogger(__name__)


class ConversorDeImagem:
    """Strategy para JPG, PNG e TIFF: uma página por imagem, no tamanho físico dela."""

    # o conteúdo decide, e não a extensão; MPO é o JPEG de alguns celulares
    FORMATOS = {"JPEG": "jpeg", "MPO": "jpeg", "PNG": "png", "TIFF": "tiff"}

    def converter(self, origem, tipo, destino):
        try:
            with Image.open(origem) as imagem:
                formato = self.FORMATOS[imagem.format]
                if formato != "jpeg" and self._fora_de_pe(imagem):
                    self._converter_em_pe(imagem, destino)
                    return
            with pymupdf.open(origem, filetype=formato) as doc:
                Path(destino).write_bytes(doc.convert_to_pdf())
        except Image.DecompressionBombError as erro:
            raise ErroDeConversao("A imagem é grande demais.") from erro
        except (KeyError, SyntaxError, *ERROS_DE_PDF) as erro:
            logger.info("Envio ao draft: a imagem não abre. %s", erro)
            raise ErroDeConversao("A imagem não pôde ser lida.") from erro

    ORIENTACAO = 0x0112  # marca EXIF e TIFF; 1 é em pé

    def _fora_de_pe(self, imagem):
        return any(
            quadro.getexif().get(self.ORIENTACAO, 1) != 1
            for quadro in ImageSequence.Iterator(imagem)
        )

    @staticmethod
    def _converter_em_pe(imagem, destino):
        """O MuPDF só segue a orientação do JPEG: nos outros, o Pillow a aplica antes."""
        with pymupdf.open() as doc:
            for quadro in ImageSequence.Iterator(imagem):
                em_pe = ImageOps.exif_transpose(quadro)
                dpi = quadro.info.get("dpi")
                if dpi and em_pe.size != quadro.size:
                    dpi = dpi[::-1]
                png = BytesIO()
                em_pe.save(png, "PNG", **({"dpi": dpi} if dpi else {}))
                with pymupdf.open(stream=png.getvalue(), filetype="png") as pagina:
                    doc.insert_pdf(pymupdf.open("pdf", pagina.convert_to_pdf()))
            doc.save(destino, garbage=3, deflate=True)


class ConversorDePdf:
    """Strategy para o que já é PDF: só confere, e guarda o arquivo como veio."""

    def converter(self, origem, tipo, destino):
        try:
            with pymupdf.open(origem, filetype="pdf") as doc:
                e_pdf, com_senha, paginas = doc.is_pdf, doc.needs_pass, len(doc)
                if e_pdf and not com_senha:
                    # abrir não garante que as páginas existam
                    for pagina in doc:
                        pagina.bound()
        except ERROS_DE_PDF as erro:
            logger.info("Envio ao draft: o PDF não abre. %s", erro)
            raise ErroDeConversao("O PDF não pôde ser lido.") from erro
        if com_senha:
            raise ErroDeConversao("O PDF pede senha para abrir. Envie-o sem a senha.")
        if not e_pdf or not paginas:
            raise ErroDeConversao("O arquivo não é um PDF válido.")
        Path(destino).write_bytes(Path(origem).read_bytes())


@dataclass
class ResultadoDoEnvio:
    """As mídias criadas, quais podem ir para A4 e, dos arquivos que ficaram de fora, o nome e o motivo."""

    midias: list = field(default_factory=list)
    grandes: list = field(default_factory=list)  # ids: têm página bem maior que A4
    falhas: list = field(default_factory=list)

    def mensagens(self):
        return [f"{nome}: {motivo}" for nome, motivo in self.falhas]


class EnvioAoDraft:
    """Põe arquivos num draft, sempre como PDF (docs/specs/draft/draft.md).

    Cada arquivo é convertido e conferido fora do draft, e só vira mídia se deu certo. A
    falha de um não impede os outros.
    """

    TIPO_RECUSADO = (
        "tipo não aceito. Envie PDF, JPG, PNG, TIFF, ODT, DOC, DOCX, ODS, XLS ou XLSX."
    )

    def __init__(self, conversores):
        self.conversores = conversores

    @classmethod
    def from_settings(cls):
        imagem, documento = ConversorDeImagem(), ConversorDeDocumento()
        return cls(
            {
                "pdf": ConversorDePdf(),
                **dict.fromkeys(("jpg", "png", "tiff"), imagem),
                **dict.fromkeys(
                    ("doc", "docx", "odt", "xls", "xlsx", "ods"), documento
                ),
            }
        )

    def enviar(self, draft, arquivos):
        resultado = ResultadoDoEnvio()
        for arquivo in sorted(arquivos, key=lambda a: a.name):
            try:
                midia = self._enviar(draft, arquivo)
            except (ErroDeConversao, LimiteDoDraft) as erro:
                resultado.falhas.append((arquivo.name, str(erro)))
                continue
            resultado.midias.append(midia)
            with pymupdf.open(midia.arquivo.path) as doc:
                if PadronizarEmA4.tem_pagina_grande(doc):
                    resultado.grandes.append(midia.pk)
        return resultado

    def _enviar(self, draft, arquivo):
        tipo = TIPOS_MIDIAS_PERMITIDOS.get(arquivo.content_type)
        if tipo not in self.conversores:
            raise ErroDeConversao(self.TIPO_RECUSADO)
        LimiteDoDraft.conferir_arquivo(arquivo.size)
        LimiteDoDraft.conferir_midias(draft, 1)
        with tempfile.TemporaryDirectory(prefix="envio-") as pasta:
            origem, pdf = Path(pasta) / f"origem.{tipo}", Path(pasta) / "midia.pdf"
            with origem.open("wb") as f:
                for pedaco in arquivo.chunks():
                    f.write(pedaco)
            self.conversores[tipo].converter(origem, tipo, pdf)
            return self._gravar(draft, self._nome(arquivo.name, tipo), pdf)

    @staticmethod
    def _nome(nome, tipo):
        """O nome enviado; o do arquivo convertido ganha ``.pdf`` no fim."""
        return nome if tipo == "pdf" else f"{nome}.pdf"

    @staticmethod
    def _gravar(draft, nome, pdf):
        with pymupdf.open(pdf) as doc:
            paginas = len(doc)
        LimiteDoDraft.conferir_paginas(paginas)
        with transaction.atomic(), pdf.open("rb") as f:
            # a trava do draft põe em fila os envios simultâneos
            draft = Draft.objects.select_for_update().filter(pk=draft.pk).first()
            if draft is None:
                raise ErroDeConversao("O draft foi excluído durante o envio.")
            ultima = draft.draftmidia_set.aggregate(ultima=Max("sequencia"))["ultima"]
            midia = DraftMidia(
                draft=draft,
                sequencia=(ultima or 0) + 1,
                arquivo=File(f, name="midia.pdf"),
                metadata={
                    "uploadedfile": {"name": nome, "paginas": paginas},
                    "ocrmypdf": {"pdfa": DraftMidia.METADATA_PDFA_NONE},
                },
            )
            midia.save()
        return midia
