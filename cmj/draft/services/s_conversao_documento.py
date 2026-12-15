import json
import logging
import os
import shutil
import stat
import subprocess
import tempfile
from pathlib import Path
from xml.sax.saxutils import quoteattr

import pymupdf
from django.conf import settings

from cmj.utils.processo_isolado import IsolamentoIndisponivel, ProcessoIsolado

logger = logging.getLogger(__name__)


# o MuPDF tem erros próprios, que não descendem dos do Python
ERROS_DE_PDF = (
    IndexError,
    OSError,
    RuntimeError,
    ValueError,
    pymupdf.mupdf.FzErrorBase,
)


class ErroDeConversao(Exception):
    """A mensagem é para o usuário; o detalhe técnico vai para o log."""


class PerfilDoLibreOffice:
    """Builder do perfil descartável de uma conversão: sem macros, sem conteúdo ativo,
    sem vínculos externos e sem saída para a rede."""

    _SEGURANCA = "/org.openoffice.Office.Common/Security/Scripting"
    _REDE = "/org.openoffice.Inet/Settings"
    OPCOES = (
        (_SEGURANCA, "BlockUntrustedRefererLinks", "true"),
        (_SEGURANCA, "DisableActiveContent", "true"),
        (_SEGURANCA, "DisableMacrosExecution", "true"),
        (_SEGURANCA, "MacroSecurityLevel", "3"),
        ("/org.openoffice.Office.Writer/Content/Update", "Link", "2"),
        ("/org.openoffice.Office.Calc/Content/Update", "Link", "2"),
        # um proxy que não existe: nenhuma requisição sai
        (_REDE, "ooInetProxyType", "1"),
        (_REDE, "ooInetHTTPProxyName", "127.0.0.1"),
        (_REDE, "ooInetHTTPProxyPort", "9"),
        (_REDE, "ooInetHTTPSProxyName", "127.0.0.1"),
        (_REDE, "ooInetHTTPSProxyPort", "9"),
        (_REDE, "ooInetNoProxy", ""),
    )

    def gravar(self, pasta):
        itens = "".join(
            f"<item oor:path={quoteattr(caminho)}><prop oor:name={quoteattr(nome)} "
            f'oor:op="fuse"><value>{valor}</value></prop></item>'
            for caminho, nome, valor in self.OPCOES
        )
        arquivo = Path(pasta) / "user" / "registrymodifications.xcu"
        arquivo.parent.mkdir(parents=True)
        arquivo.write_text(
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<oor:items xmlns:oor="http://openoffice.org/2001/registry" '
            'xmlns:xs="http://www.w3.org/2001/XMLSchema" '
            'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
            f"{itens}</oor:items>",
            encoding="utf-8",
        )


class ConversorDeDocumento:
    """Converte documento de texto ou planilha em PDF (docs/specs/draft/draft.md).

    O LibreOffice roda isolado: lê os arquivos do sistema de que precisa e grava só na
    pasta temporária da conversão, onde está uma cópia do documento. O PDF só vai para o
    destino depois de conferido, e o documento de origem nunca é alterado.
    """

    TEMPO_LIMITE = 120  # segundos
    LEITURA = (
        "/usr",
        "/lib",
        "/lib64",
        "/bin",
        "/etc/fonts",
        "/etc/libreoffice",
        "/etc/ld.so.cache",
        "/var/cache/fontconfig",
        "/dev/urandom",
    )
    # o LibreOffice cria um soquete em /tmp, e não há como mudar o lugar
    SOQUETE = ("/tmp",)
    FILTRO = {
        "SelectPdfVersion": {"type": "long", "value": "2"},  # PDF/A-2b
        "UseTaggedPDF": {"type": "boolean", "value": "true"},
        "ReduceImageResolution": {"type": "boolean", "value": "true"},
        "MaxImageResolution": {"type": "long", "value": "150"},  # DPI
        "Quality": {"type": "long", "value": "80"},  # JPEG
        "ExportBookmarks": {"type": "boolean", "value": "true"},
    }

    def __init__(self, perfil=None, isolado=ProcessoIsolado, tempo_limite=TEMPO_LIMITE):
        self.perfil = perfil or PerfilDoLibreOffice()
        self.isolado = isolado
        self.tempo_limite = tempo_limite

    def converter(self, origem, tipo, destino):
        """Grava em ``destino`` o PDF do documento. ``tipo`` é a extensão do formato."""
        with tempfile.TemporaryDirectory(prefix="conversao-") as pasta:
            pasta = Path(pasta).resolve()
            documento = pasta / f"documento.{tipo}"
            shutil.copyfile(origem, documento)
            self.perfil.gravar(pasta / "perfil")
            self._executar(pasta, documento)
            self._copiar(documento.with_suffix(".pdf"), destino)
        self._conferir(destino)

    def comando(self, pasta, documento):
        filtro = json.dumps(self.FILTRO, separators=(",", ":"))
        return [
            "soffice",
            f"-env:UserInstallation={(pasta / 'perfil').as_uri()}",
            "--headless",
            "--nologo",
            "--nofirststartwizard",
            "--convert-to",
            f"pdf:writer_pdf_Export:{filtro}",
            "--outdir",
            str(pasta),
            str(documento),
        ]

    def _executar(self, pasta, documento):
        processo = self.isolado(
            leitura=self.LEITURA, escrita=(pasta, "/dev/null"), soquete=self.SOQUETE
        )
        ambiente = {
            "PATH": "/usr/local/bin:/usr/bin:/bin",
            "HOME": str(pasta),
            "TMPDIR": str(pasta),
            "LANG": "C.UTF-8",
            "TZ": settings.TIME_ZONE,  # campos de data e hora do documento
        }
        try:
            fim = processo.rodar(
                self.comando(pasta, documento), ambiente, self.tempo_limite
            )
        except subprocess.TimeoutExpired as erro:
            logger.error("Conversão de documento: passou de %s s", self.tempo_limite)
            raise ErroDeConversao(
                "A conversão do documento demorou demais e foi interrompida."
            ) from erro
        except IsolamentoIndisponivel as erro:
            logger.error("Conversão de documento: %s", erro)
            raise ErroDeConversao(
                "A conversão de documentos está indisponível no momento."
            ) from erro
        if fim.returncode:
            logger.error(
                "Conversão de documento: código %s. %s", fim.returncode, fim.stdout
            )
            raise ErroDeConversao("Não foi possível converter o documento em PDF.")

    @staticmethod
    def _copiar(pdf, destino):
        """Só arquivo comum: um link deixado na pasta não é seguido. A conferência é feita
        na cópia, que o processo da conversão não alcança."""
        try:
            descritor = os.open(pdf, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            with open(descritor, "rb") as origem, open(destino, "wb") as copia:
                if not stat.S_ISREG(os.fstat(descritor).st_mode):
                    raise OSError("o resultado não é um arquivo")
                shutil.copyfileobj(origem, copia)
        except OSError as erro:
            logger.error("Conversão de documento: sem o PDF. %s", erro)
            Path(destino).unlink(missing_ok=True)
            raise ErroDeConversao(
                "Não foi possível converter o documento em PDF."
            ) from erro

    @staticmethod
    def _conferir(pdf):
        try:
            with pymupdf.open(pdf) as doc:
                paginas = len(doc) if doc.is_pdf else 0
        except ERROS_DE_PDF as erro:
            logger.error("Conversão de documento: o PDF não abre. %s", erro)
            paginas = 0
        if not paginas:
            Path(pdf).unlink(missing_ok=True)
            raise ErroDeConversao("Não foi possível converter o documento em PDF.")
