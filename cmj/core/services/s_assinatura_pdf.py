"""Assinatura de PDF pelo plugin java (docs/specs/core/assinatura-pdf.md).

O plugin anexa ao PDF uma revisão com o selo assinado. Ele força o tipo das seções de
referências cruzadas da revisão (``compression``: stream com compressão, tabela clássica
sem), e uma revisão de tipo diferente do arquivo o deixa defeituoso para a próxima
assinatura. Por isso o tipo é lido do próprio arquivo, e o resultado do plugin é
conferido antes de o selo ser dado por feito: assinatura não confirmada devolve ao
arquivo o conteúdo que ele tinha.
"""

import logging
import os
import re
import shlex
import shutil
import subprocess
import tempfile
from dataclasses import dataclass

from django.conf import settings

from cmj.core.services.s_linha_de_comando import LinhaDeComandoParaLog


class SecoesDeReferencia:
    """Value Object: os tipos das seções de referências cruzadas de um PDF.

    As seções são seguidas a partir do último ``startxref``, pelo ``/Prev`` de cada uma
    (CORE-ASS-002). ``tipo`` só existe quando todas são do mesmo tipo e a cadeia se lê
    inteira (CORE-ASS-003).
    """

    TABELA = "tabela"
    STREAM = "stream"
    LIMITE = 10_000

    _STARTXREF = re.compile(rb"startxref\s+(\d+)")
    _OBJETO = re.compile(rb"\d+\s+\d+\s+obj\b")
    _TIPO_XREF = re.compile(rb"/Type\s*/XRef\b")
    _PREV = re.compile(rb"/Prev\s+(\d+)")
    _ESPACOS = b" \t\r\n\f\x00"

    def __init__(self, tipos, legivel=True):
        self.tipos = tuple(tipos)
        self.legivel = legivel

    @classmethod
    def ler(cls, dados):
        inicio = dados.rfind(b"startxref")
        achado = cls._STARTXREF.match(dados, inicio) if inicio >= 0 else None
        if achado is None:
            return cls((), legivel=False)
        tipos, vistas = [], set()
        posicao = int(achado.group(1))
        while posicao is not None:
            if posicao in vistas or posicao >= len(dados) or len(tipos) >= cls.LIMITE:
                return cls(tipos, legivel=False)
            vistas.add(posicao)
            tipo, dicionario = cls._secao(dados, posicao)
            if tipo is None:
                return cls(tipos, legivel=False)
            tipos.append(tipo)
            anterior = cls._PREV.search(dicionario)
            posicao = int(anterior.group(1)) if anterior else None
        return cls(tipos)

    @classmethod
    def _secao(cls, dados, posicao):
        while posicao < len(dados) and dados[posicao] in cls._ESPACOS:
            posicao += 1
        if dados.startswith(b"xref", posicao):
            trailer = dados.find(b"trailer", posicao)
            if trailer < 0:
                return None, b""
            fim = dados.find(b"startxref", trailer)
            return cls.TABELA, dados[trailer : fim if fim > 0 else len(dados)]
        if cls._OBJETO.match(dados, posicao):
            fim = dados.find(b"stream", posicao)
            dicionario = dados[posicao : fim if fim > 0 else len(dados)]
            if cls._TIPO_XREF.search(dicionario):
                return cls.STREAM, dicionario
        return None, b""

    @property
    def quantidade(self):
        return len(self.tipos)

    @property
    def tipo(self):
        if self.legivel and len(set(self.tipos)) == 1:
            return self.tipos[0]
        return None

    @property
    def compressao(self):
        return self.tipo == self.STREAM


class ContadorDePaginas:
    """Strategy: quantas páginas o PDF abre, pelo PyMuPDF; zero se não abre."""

    def __call__(self, dados):
        import pymupdf

        exibia = pymupdf.TOOLS.mupdf_display_errors()
        pymupdf.TOOLS.mupdf_display_errors(False)
        try:
            with pymupdf.open(stream=dados, filetype="pdf") as documento:
                return documento.page_count
        except Exception:
            return 0
        finally:
            pymupdf.TOOLS.mupdf_display_errors(exibia)


class ConferenciaDaAssinatura:
    """Specification: o que o plugin gravou é uma revisão anexada ao arquivo lido.

    O arquivo gravado começa com os bytes do lido, é maior que ele, tem uma seção a
    mais, do mesmo tipo das outras, e abre com o mesmo número de páginas, maior que
    zero (CORE-ASS-004).
    """

    def __init__(self, paginas):
        self.paginas = paginas

    @classmethod
    def from_settings(cls):
        return cls(ContadorDePaginas())

    def motivo_da_recusa(self, lido, gravado):
        if gravado is None:
            return "o arquivo gravado não existe"
        if gravado == lido:
            return "o plugin não gravou a assinatura"
        if not gravado.startswith(lido):
            return "o plugin reescreveu o arquivo em vez de anexar uma revisão"
        antes = SecoesDeReferencia.ler(lido)
        depois = SecoesDeReferencia.ler(gravado)
        if depois.quantidade != antes.quantidade + 1 or depois.tipo != antes.tipo:
            return "a revisão anexada não segue o tipo das seções do arquivo"
        paginas = self.paginas(gravado)
        if paginas == 0 or paginas != self.paginas(lido):
            return "o arquivo gravado não abre com as mesmas páginas"
        return None


class ArquivosDaAssinatura:
    """Repository: leitura e restauração do PDF e limpeza das sobras do plugin.

    A restauração escreve num temporário da mesma pasta, com nome aleatório, e o troca
    pelo arquivo de uma vez (CORE-ASS-005 e CORE-ASS-021).
    """

    SOBRAS = (".new", ".old")

    def ler(self, caminho):
        try:
            with open(caminho, "rb") as arquivo:
                return arquivo.read()
        except FileNotFoundError:
            return None

    def restaurar(self, caminho, conteudo):
        if conteudo is None:
            self._apagar(caminho)
            return
        descritor, temporario = tempfile.mkstemp(
            dir=os.path.dirname(caminho), prefix=".assinatura-", suffix=".tmp"
        )
        try:
            with os.fdopen(descritor, "wb") as arquivo:
                arquivo.write(conteudo)
            if os.path.exists(caminho):
                shutil.copymode(caminho, temporario)
            os.replace(temporario, caminho)
        except BaseException:
            self._apagar(temporario)
            raise

    def apagar_sobras(self, caminho):
        for sufixo in self.SOBRAS:
            self._apagar(caminho + sufixo)

    def _apagar(self, caminho):
        try:
            os.remove(caminho)
        except FileNotFoundError:
            pass


@dataclass(frozen=True)
class SaidaDoPlugin:
    """Value Object: código de saída e texto que o processo do plugin escreveu."""

    codigo: int = None
    texto: str = ""


class ExecutorDoPlugin:
    """Adapter do processo java do plugin de assinatura.

    Os argumentos vão como lista, sem shell e sem divisão de texto (CORE-ASS-022). A
    linha registrada no log e a saída do plugin trazem a senha do certificado trocada
    por ``***`` (CORE-ASS-023 e SESSAO-SELO-022).
    """

    PARAMETROS = (
        "data_ocorrencia",
        "hora_ocorrencia",
        "data_comando",
        "hora_comando",
        "titulopre",
        "titulo",
        "titulopos",
        "x",
        "y",
        "w",
        "h",
        "cor",
        "compression",
    )
    TEMPO_LIMITE = 300  # segundos
    _RUIDO = re.compile(r"(?m)^SLF4J:.*\n?")

    def __init__(
        self,
        plugin,
        certificado,
        senha,
        logger,
        java="java",
        rodar=subprocess.run,
        tempo_limite=TEMPO_LIMITE,
    ):
        self.plugin = str(plugin)
        self.certificado = str(certificado)
        self.senha = str(senha)
        self.logger = logger
        self.java = java
        self.rodar = rodar
        self.tempo_limite = tempo_limite

    @classmethod
    def from_settings(cls, logger):
        from cmj.mixins import PluginSignMixin

        return cls(
            PluginSignMixin.plugin_path,
            getattr(settings, "CERT_PRIVATE_KEY_ID", ""),
            getattr(settings, "CERT_PRIVATE_KEY_ACCESS", ""),
            logger,
        )

    def argumentos(self, comando, entrada, parametros):
        return [
            self.java,
            "-jar",
            self.plugin,
            comando,
            entrada,
            self.certificado,
            self.senha,
            *(str(parametros[nome]) for nome in self.PARAMETROS),
            "False",  # debug
        ]

    def executar(self, comando, entrada, parametros):
        argumentos = self.argumentos(comando, entrada, parametros)
        self.logger.info(self._sem_senha(shlex.join(argumentos)))
        try:
            processo = self.rodar(
                argumentos,
                capture_output=True,
                text=True,
                timeout=self.tempo_limite,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return SaidaDoPlugin(None, "tempo esgotado")
        except OSError as erro:
            return SaidaDoPlugin(None, f"o plugin não iniciou: {erro}")
        texto = self._RUIDO.sub("", (processo.stdout or "") + (processo.stderr or ""))
        return SaidaDoPlugin(processo.returncode, self._sem_senha(texto.strip()))

    def _sem_senha(self, texto):
        return LinhaDeComandoParaLog(texto, [self.senha]).texto()


@dataclass(frozen=True)
class ResultadoDaAssinatura:
    """Value Object: se a assinatura foi confirmada, por que não, e o que foi usado."""

    confirmada: bool
    motivo: str = ""
    compressao: bool = None
    saida: str = ""


class AssinadorDePdf:
    """Facade: assina um PDF pelo plugin e só confirma o que a conferência aceita.

    ``original``, no protocolo refeito, é o arquivo que o plugin lê; ele grava em
    ``caminho`` (CORE-ASS-006). ``parametros`` traz o que o selo mostra
    (``ExecutorDoPlugin.PARAMETROS``, sem ``compression``, que vem do arquivo).
    """

    def __init__(self, executor, arquivos, conferencia, logger):
        self.executor = executor
        self.arquivos = arquivos
        self.conferencia = conferencia
        self.logger = logger

    @classmethod
    def from_settings(cls):
        logger = logging.getLogger(__name__)
        return cls(
            ExecutorDoPlugin.from_settings(logger),
            ArquivosDaAssinatura(),
            ConferenciaDaAssinatura.from_settings(),
            logger,
        )

    def assinar(self, comando, caminho, parametros, original=None):
        lido = self.arquivos.ler(original or caminho)
        if lido is None:
            return self._falha(caminho, "o arquivo a assinar não existe")
        secoes = SecoesDeReferencia.ler(lido)
        if secoes.tipo is None:
            return self._falha(
                caminho,
                "as seções de referências cruzadas do arquivo são de tipos diferentes"
                " ou não se leem; refaça o protocolo a partir do original",
            )
        compressao = secoes.compressao
        anterior = lido if original is None else self.arquivos.ler(caminho)
        entrada = caminho if original is None else f"{original},{caminho}"
        saida = self.executor.executar(
            comando, entrada, {**parametros, "compression": compressao}
        )
        gravado = self.arquivos.ler(caminho)
        motivo = self.conferencia.motivo_da_recusa(lido, gravado)
        self.arquivos.apagar_sobras(caminho)
        if motivo:
            if gravado != anterior:
                self.arquivos.restaurar(caminho, anterior)
            return self._falha(caminho, motivo, compressao, saida.texto)
        return ResultadoDaAssinatura(True, compressao=compressao, saida=saida.texto)

    def _falha(self, caminho, motivo, compressao=None, saida=""):
        self.logger.error(
            "Assinatura de PDF não confirmada em %s: %s. Saída do plugin: %s",
            caminho,
            motivo,
            saida or "(nenhuma)",
        )
        return ResultadoDaAssinatura(False, motivo, compressao, saida)
