import logging
import math
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import cv2
import pymupdf
from PIL import Image

from cmj.draft.models import Draft, DraftMidia
from cmj.draft.services.s_conversao_documento import ERROS_DE_PDF, ErroDeConversao
from cmj.draft.services.s_edicao_draft import (
    DraftExcluido,
    EdicaoDoDraft,
    SituacaoDaConversao,
    TrocaDeArquivo,
)
from cmj.draft.services.s_paginas_draft import PdfDaMidia, Sumario
from cmj.utils.processo_isolado import ProcessoComPrazo

logger = logging.getLogger(__name__)


class Ocrmypdf:
    """Adapter do ocrmypdf. O prazo vale para a soma das chamadas de uma conversão."""

    SENHA, CONFORMIDADE, SAIDA_INVALIDA, ENTRADA_INVALIDA = 8, 10, 4, 2
    MOTIVOS = {
        SENHA: "O PDF está protegido por senha.",
        CONFORMIDADE: "O resultado não ficou em conformidade com o PDF/A.",
        SAIDA_INVALIDA: "O resultado não é um PDF válido.",
        ENTRADA_INVALIDA: "O arquivo não é um PDF válido.",
    }
    OPCOES = (
        *("-l", "por"),
        *("--optimize", "3"),
        *("--output-type", "pdfa-2"),
        "--invalidate-digital-signatures",
    )

    def __init__(self, jobs, tempo_limite, processo=None, relogio=time.monotonic):
        self.jobs = jobs
        self.processo = processo or ProcessoComPrazo()
        self.relogio = relogio
        self.fim = relogio() + tempo_limite.total_seconds()

    def rodar(self, origem, destino, *opcoes):
        comando = [
            Path(sys.executable).with_name("ocrmypdf"),
            *self.OPCOES,
            *("-j", self.jobs),
            *opcoes,
            origem,
            destino,
        ]
        try:
            fim = self.processo.rodar(comando, max(self.fim - self.relogio(), 1))
        except subprocess.TimeoutExpired as erro:
            raise ErroDeConversao(
                "A conversão demorou demais e foi interrompida."
            ) from erro
        if fim.returncode:
            logger.error("ocrmypdf: código %s. %s", fim.returncode, fim.stdout)
            raise ErroDeConversao(
                self.MOTIVOS.get(
                    fim.returncode, "O conversor não conseguiu processar o arquivo."
                )
            )
        logger.info(fim.stdout)


class PaginaEmImagem:
    """Desenha uma página a 300 DPI, ou a menos quando ela é grande demais."""

    DPI = 300
    MAXIMO_DE_PIXELS = 60_000_000  # um A2 a 300 DPI tem 35 milhões

    @classmethod
    def desenhar(cls, pagina, **opcoes):
        pixels = pagina.rect.width * pagina.rect.height * (cls.DPI / 72) ** 2
        escala = min(1, math.sqrt(cls.MAXIMO_DE_PIXELS / max(pixels, 1)))
        return pagina.get_pixmap(dpi=max(int(cls.DPI * escala), 1), **opcoes)


class PdfDeImagens:
    """Monta em disco um PDF com uma imagem por página, do tamanho da página original.

    Grava a cada poucas páginas e solta a memória: documento de centenas de páginas não
    cabe inteiro nela.
    """

    PAGINAS_POR_VEZ = 8

    def __init__(self, caminho, original):
        self.caminho = str(caminho)
        self.titulo = original.metadata.get("title")
        self.doc = pymupdf.open()
        self.pendentes = 0

    def __enter__(self):
        return self

    def acrescentar(self, pagina, imagem):
        nova = self.doc.new_page(width=pagina.rect.width, height=pagina.rect.height)
        xref = nova.insert_image(nova.rect, stream=imagem)
        # a gravação em partes não comprime: sem isto, o temporário passa de 20 MB por página
        self.doc.update_stream(xref, self.doc.xref_stream(xref), compress=True)
        self.pendentes += 1
        if self.pendentes == self.PAGINAS_POR_VEZ:
            self._gravar()
            self.doc = pymupdf.open(self.caminho)

    def _gravar(self):
        if self.doc.name:
            self.doc.saveIncr()
        else:
            self.doc.set_metadata({"title": self.titulo, "producer": "PortalCMJ"})
            self.doc.save(self.caminho, deflate=True)
        self.doc.close()
        self.pendentes = 0
        pymupdf.TOOLS.store_shrink(100)

    def __exit__(self, tipo, erro, rastro):
        if tipo is None and self.pendentes:
            self._gravar()
        elif not self.doc.is_closed:
            self.doc.close()


class ConversaoRapida:
    """Strategy: só o ocrmypdf, sem reconhecer texto."""

    def gerar(self, origem, pasta, ocrmypdf):
        destino = pasta / "pdfa.pdf"
        ocrmypdf.rodar(origem, destino, "--skip-text", "--tesseract-timeout", "0")
        return destino


class ConversaoBasica:
    """Strategy: refaz o PDF, o que corrige parte dos erros do arquivo, e reconhece texto
    só nas páginas que não o têm."""

    METADADOS = ("title", "author", "subject", "keywords")

    def gerar(self, origem, pasta, ocrmypdf):
        destino = pasta / "pdfa.pdf"
        ocrmypdf.rodar(self._refazer(origem, pasta), destino, "--skip-text")
        return destino

    def _refazer(self, origem, pasta):
        refeito = pasta / "refeito.pdf"
        try:
            with pymupdf.open(origem) as doc, pymupdf.open() as novo:
                if PdfDaMidia.tem_camada_oculta(doc):
                    # refazer a mostraria
                    return origem
                novo.insert_pdf(doc)
                Sumario.levar(doc.get_toc(), novo)
                dados = {k: doc.metadata.get(k) for k in self.METADADOS}
                novo.set_metadata({**dados, "producer": "PortalCMJ"})
                novo.save(
                    refeito, garbage=PdfDaMidia.limpeza(novo), clean=True, deflate=True
                )
        except ERROS_DE_PDF as erro:
            logger.warning("Conversão básica: usa o arquivo como está. %s", erro)
            return origem
        return refeito


class ConversaoForcada:
    """Strategy: cada página vira imagem, do mesmo tamanho, e todas passam pelo OCR."""

    def gerar(self, origem, pasta, ocrmypdf):
        imagens, destino = pasta / "imagens.pdf", pasta / "pdfa.pdf"
        with pymupdf.open(origem) as doc, PdfDeImagens(imagens, doc) as novo:
            for pagina in doc:
                novo.acrescentar(pagina, PaginaEmImagem.desenhar(pagina).tobytes())
        ocrmypdf.rodar(imagens, destino, "--force-ocr")
        return destino


class ConversaoCompacta:
    """Strategy: OCR sobre as páginas em cinza, trocadas depois por preto e branco."""

    QUALIDADE = (
        *("--jpeg-quality", "50"),
        *("--png-quality", "50"),
        *("--pdfa-image-compression", "jpeg"),
    )

    def gerar(self, origem, pasta, ocrmypdf):
        cinza, com_texto = pasta / "cinza.pdf", pasta / "com-texto.pdf"
        pb, destino = pasta / "pb.pdf", pasta / "pdfa.pdf"
        imagens = self._paginas_em_cinza(origem, pasta, cinza)
        ocrmypdf.rodar(cinza, com_texto, "--force-ocr", *self.QUALIDADE)
        self._trocar_por_preto_e_branco(com_texto, imagens, pb)
        ocrmypdf.rodar(pb, destino, "--skip-text", *self.QUALIDADE)
        return destino

    @staticmethod
    def _paginas_em_cinza(origem, pasta, cinza):
        imagens = []
        with pymupdf.open(origem) as doc, PdfDeImagens(cinza, doc) as novo:
            for i, pagina in enumerate(doc):
                imagem = pasta / f"{i:0>6}.png"
                PaginaEmImagem.desenhar(pagina, colorspace=pymupdf.csGRAY).save(imagem)
                novo.acrescentar(pagina, imagem.read_bytes())
                imagens.append(imagem)
        return imagens

    @staticmethod
    def _trocar_por_preto_e_branco(com_texto, imagens, pb):
        with pymupdf.open(com_texto) as doc:
            for pagina, caminho in zip(doc, imagens, strict=True):
                imagem = cv2.imread(str(caminho), cv2.IMREAD_GRAYSCALE)
                imagem = cv2.convertScaleAbs(imagem, alpha=1.4, beta=0)
                _, imagem = cv2.threshold(
                    imagem, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU
                )
                Image.fromarray(imagem).convert("1").save(caminho)
                xref = pagina.get_image_info(xrefs=True)[0]["xref"]
                pagina.delete_image(xref)
                pagina.replace_image(xref=xref, filename=str(caminho))
            doc.save(pb)


class ConversaoParaPdfA:
    """Converte mídias agendadas (docs/specs/draft/draft.md).

    Trabalha numa cópia, fora do draft, e só troca o arquivo no fim, se a mídia ainda
    estiver no mesmo pedido. Sem isso, o resultado é descartado.
    """

    MODOS = {
        "pdf2pdfa_rapida": ConversaoRapida,
        "pdf2pdfa_basica": ConversaoBasica,
        "pdf2pdfa_forcada": ConversaoForcada,
        "pdf2pdfa_compacta": ConversaoCompacta,
    }

    def __init__(self, jobs, conversor=Ocrmypdf):
        self.jobs = jobs
        self.conversor = conversor

    def converter_lista(self, ids, modo):
        for pk in ids:
            self.converter(pk, modo)

    def converter(self, pk, modo):
        midia = None
        try:
            midia = self._iniciar(pk, modo)
            if midia is None:
                return
            with tempfile.TemporaryDirectory(prefix="pdfa-") as pasta:
                pdf = self._gerar(midia, Path(pasta))
                self._entregar(midia, pdf)
        except ErroDeConversao as erro:
            self._falhar(midia, str(erro))
        except Exception:
            logger.exception("Conversão para PDF/A: erro na mídia %s", pk)
            if midia is not None:
                self._falhar(midia, "A conversão falhou por um erro inesperado.")

    def _iniciar(self, pk, modo):
        with _MidiaTravada(pk) as midia:
            if midia is None:
                return None
            situacao = SituacaoDaConversao(midia)
            if situacao.estado != DraftMidia.METADATA_PDFA_AGND:
                return None
            situacao.iniciar(modo)
            return midia

    def _gerar(self, midia, pasta):
        situacao = SituacaoDaConversao(midia)
        origem = pasta / "origem.pdf"
        try:
            midia.marca_do_arquivo = self._marca(midia)
            shutil.copyfile(midia.arquivo.path, origem)
        except (OSError, ValueError) as erro:
            raise ErroDeConversao("O arquivo da mídia não foi encontrado.") from erro
        paginas = self._paginas(origem)
        if not paginas:
            raise ErroDeConversao("O arquivo não é um PDF válido.")
        modo = self.MODOS[situacao.dados["modo"]]()
        pdf = modo.gerar(
            origem, pasta, self.conversor(self.jobs, situacao.tempo_limite())
        )
        if self._paginas(pdf) != paginas:
            raise ErroDeConversao("O resultado não tem as mesmas páginas do original.")
        return pdf

    @staticmethod
    def _paginas(pdf):
        try:
            with pymupdf.open(pdf) as doc:
                if doc.needs_pass:
                    raise ErroDeConversao(Ocrmypdf.MOTIVOS[Ocrmypdf.SENHA])
                return len(doc) if doc.is_pdf else 0
        except ERROS_DE_PDF:
            return 0

    def _entregar(self, pedida, pdf):
        with TrocaDeArquivo(pedida) as troca:
            # a cópia para o volume fica fora da trava do draft
            shutil.copyfile(pdf, troca.novo)
            with _MidiaTravada(pedida.pk) as midia:
                if not self._mesmo_pedido(midia, pedida):
                    logger.info("Conversão para PDF/A descartada: mídia %s", pedida.pk)
                    return
                if self._marca(pedida) != pedida.marca_do_arquivo:
                    raise ErroDeConversao(
                        "O arquivo mudou durante a conversão. Peça de novo."
                    )
                SituacaoDaConversao(midia).concluir()
                troca.aplicar()

    @staticmethod
    def _marca(midia):
        arquivo = os.stat(midia.arquivo.path)
        return arquivo.st_mtime_ns, arquivo.st_size

    def _falhar(self, pedida, motivo):
        with _MidiaTravada(pedida.pk) as midia:
            if self._mesmo_pedido(midia, pedida):
                SituacaoDaConversao(midia).falhar(motivo)

    @staticmethod
    def _mesmo_pedido(midia, pedida):
        if midia is None:
            return False
        atual, inicial = SituacaoDaConversao(midia), SituacaoDaConversao(pedida)
        return (
            atual.estado == DraftMidia.METADATA_PDFA_PROC
            and atual.dados.get("pedido") == inicial.dados["pedido"]
            and midia.arquivo.name == pedida.arquivo.name
        )


class _MidiaTravada:
    """Context manager: a mídia relida com o draft dela travado, ou None se não existe."""

    def __init__(self, pk):
        self.pk = pk
        self._trava = None

    def __enter__(self):
        draft = Draft.objects.filter(draftmidia_set=self.pk).first()
        if draft is None:
            return None
        self._trava = EdicaoDoDraft(draft).travar()
        try:
            self._trava.__enter__()
        except DraftExcluido:
            self._trava = None
            return None
        return DraftMidia.objects.filter(pk=self.pk).first()

    def __exit__(self, *erro):
        return self._trava.__exit__(*erro) if self._trava else None


class PedidosDeConversao:
    """Agenda e cancela as conversões de um draft.

    ``enfileirar(ids, modo)`` roda com o agendamento ainda não confirmado no banco: se
    falhar, nenhuma mídia fica agendada.
    """

    def __init__(self, draft, enfileirar):
        self.edicao = EdicaoDoDraft(draft)
        self.enfileirar = enfileirar

    def agendar_todas(self, modo, confirma=False):
        with self.edicao.travar() as draft:
            midias = [
                m
                for m in draft.draftmidia_set.all()
                if SituacaoDaConversao(m).estado == DraftMidia.METADATA_PDFA_NONE
            ]
            if midias:
                self.edicao.conferir(midias, confirma)
                self._agendar(midias, modo)

    def agendar(self, midia, modo, confirma=False):
        with self.edicao.abrir(midia.pk, confirma=confirma) as midias:
            self._agendar(midias, modo)

    def _agendar(self, midias, modo):
        for midia in midias:
            SituacaoDaConversao(midia).agendar(modo)
        self.enfileirar([midia.pk for midia in midias], modo)

    def cancelar(self):
        """Vale também para a que já começou: o resultado dela é descartado."""
        with self.edicao.travar() as draft:
            for midia in draft.draftmidia_set.all():
                situacao = SituacaoDaConversao(midia)
                if situacao.em_andamento:
                    situacao.zerar()


class ConversoesParadas:
    """Libera as mídias cuja conversão não vai mais terminar, como depois de uma queda."""

    def liberar(self):
        andamento = DraftMidia.objects.filter(
            metadata__ocrmypdf__pdfa__in=(
                DraftMidia.METADATA_PDFA_AGND,
                DraftMidia.METADATA_PDFA_PROC,
            )
        )
        liberadas = 0
        for pk in list(andamento.values_list("pk", flat=True)):
            # uma mídia com problema não impede as outras
            try:
                with _MidiaTravada(pk) as midia:
                    if midia is not None:
                        liberadas += SituacaoDaConversao(midia).liberar_se_parada()
            except Exception:
                logger.exception("Conversão parada: erro na mídia %s", pk)
        return liberadas
