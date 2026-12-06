"""Entrega da mídia pelo cms: o arquivo e as miniaturas (docs/specs/cms/midia.md).

- ``ConfiguracaoDeMidia`` (Value Object): onde fica o armazenamento, o local interno do
  servidor web e os limites, lidos das settings num lugar só.
- ``LargurasDeMiniatura`` (Value Object): a lista fechada de larguras.
- ``TiposDeEntrega`` (Specification): o que abre no navegador e o que sai para baixar.
- ``CaminhoDeArquivo`` (Value Object): o caminho relativo já conferido.
- ``LargurasRegistradas`` (Value Object): as larguras já examinadas de uma versão.
- ``LocalizadorDeMidia`` (Service): a versão em uso de uma mídia e se o usuário a lê.
- ``FilaDeMiniaturas`` (Gateway): pede a geração, uma por versão e largura, com teto.
- ``EscolhaDeMiniatura`` (Service): miniatura registrada, original, ou original com
  pedido de geração.
- ``GeradorDeMiniatura`` (Service): confere, aplica os limites, gera e registra.
- ``PoliticaDeCache`` (Strategy): o cabeçalho de cache e o validador.
- ``EntregaPeloServidorWeb`` e ``EntregaEmFluxo`` (Strategy): como os bytes saem.
- ``ImagemSubstituta`` (Value Object): o que recebe quem pede imagem que não lê.
- ``RespostaDeMidia`` (Builder): junta tudo na resposta.

Nada aqui recebe a requisição. Só o gerador, chamado pela task, abre arquivo.
"""

import base64
import logging
import os
import re
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from urllib.parse import quote

from django.conf import settings
from django.core.cache import cache as cache_padrao
from django.db import transaction
from django.http import FileResponse, HttpResponse, HttpResponseNotModified

from cmj.cms.models import Midia, VersaoDeMidia

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ConfiguracaoDeMidia:
    """O armazenamento protegido, o local interno do servidor web que o entrega e os
    limites da geração de miniatura (CMS-MID-020, 026, 035 e 061)."""

    LOCAL_INTERNO = "/midiaprotegida/"
    BYTES = 40 * 1024 * 1024
    PONTOS = 60_000_000
    PENDENTES = 200

    raiz: str
    local_interno: str = LOCAL_INTERNO
    em_fluxo: bool = False
    maximo_de_bytes: int = BYTES
    maximo_de_pontos: int = PONTOS
    maximo_de_pendentes: int = PENDENTES

    @classmethod
    def inteiro(cls, nome, padrao):
        """Valor que não é número positivo vale o padrão."""
        try:
            valor = int(getattr(settings, nome, padrao))
        except (TypeError, ValueError):
            return padrao
        return valor if valor > 0 else padrao

    @classmethod
    def from_settings(cls):
        return cls(
            raiz=str(settings.MEDIA_PROTECTED_ROOT),
            # a entrega em fluxo pela aplicação só existe em modo de desenvolvimento
            em_fluxo=bool(settings.DEBUG),
            maximo_de_bytes=cls.inteiro("CMS_MIDIA_MAXIMO_DE_BYTES", cls.BYTES),
            maximo_de_pontos=cls.inteiro("CMS_MIDIA_MAXIMO_DE_PONTOS", cls.PONTOS),
            maximo_de_pendentes=cls.inteiro(
                "CMS_MIDIA_MAXIMO_DE_PENDENTES", cls.PENDENTES
            ),
        )


class LargurasDeMiniatura:
    """As larguras que as telas do cms pedem. Fora delas nada é gerado (CMS-MID-003 e
    030)."""

    LISTA = (256, 512, 1024)

    def aceita(self, largura):
        return largura in self.LISTA

    def mais_proxima(self, largura):
        """A largura da lista mais próxima; no empate, a maior."""
        return min(
            self.LISTA, key=lambda da_lista: (abs(da_lista - largura), -da_lista)
        )


class TiposDeEntrega:
    """JPEG, PNG e PDF abrem no navegador; o resto sai para baixar, como arquivo
    genérico. O tipo vem do registro, e nunca do conteúdo (CMS-MID-022, 023 e 057)."""

    GENERICO = "application/octet-stream"
    NO_NAVEGADOR = {
        "image/jpeg": ".jpg",
        "image/png": ".png",
        "application/pdf": ".pdf",
    }
    IMAGENS = frozenset({"image/jpeg", "image/png"})

    def tipo(self, registrado):
        registrado = (registrado or "").strip().lower()
        return registrado if registrado in self.NO_NAVEGADOR else self.GENERICO

    def abre_no_navegador(self, tipo):
        return tipo in self.NO_NAVEGADOR

    def e_imagem(self, tipo):
        return tipo in self.IMAGENS

    def extensao(self, tipo):
        return self.NO_NAVEGADOR.get(tipo, "")


@dataclass(frozen=True)
class CaminhoDeArquivo:
    """O caminho de um arquivo no armazenamento protegido, relativo e já conferido: sem
    subir de pasta, sem caractere de controle e dentro dos prefixos de mídia do cms
    (CMS-MID-021 e 056)."""

    PREFIXOS = ("sigad/",)
    TAMANHO_MAXIMO = 500

    relativo: str

    @classmethod
    def de(cls, texto):
        """O caminho conferido, ou ``None`` quando não passa."""
        if not isinstance(texto, str) or not 0 < len(texto) <= cls.TAMANHO_MAXIMO:
            return None
        if any(ord(letra) < 32 or ord(letra) == 127 for letra in texto):
            return None
        if "\\" in texto or texto.startswith("/"):
            return None
        # nenhum trecho vazio, de pasta atual ou de pasta acima
        if any(trecho in ("", ".", "..") for trecho in texto.split("/")):
            return None
        if not texto.startswith(cls.PREFIXOS):
            return None
        return cls(texto)

    def miniatura(self, largura):
        """O arquivo da miniatura, ao lado do original, com o nome que o portal atual
        já usa: a largura antes do nome (CMS-MID-031)."""
        caminho = PurePosixPath(self.relativo)
        return CaminhoDeArquivo(str(caminho.parent / f"{int(largura)}.{caminho.name}"))

    def em(self, raiz):
        return Path(raiz) / self.relativo


class LargurasRegistradas:
    """Value Object: as larguras já examinadas de uma versão e o estado de cada uma,
    lidos do texto de formato fechado do registro e escritos nele. O que não está no
    formato é ignorado (CMS-MID-032)."""

    ESTADOS = frozenset({"ok", "original", "sem"})
    ITEM = re.compile(r"([0-9]{1,5})=([a-z]{1,10})", re.ASCII)

    def __init__(self, estados=None):
        self.estados = dict(estados or {})

    @classmethod
    def de(cls, texto):
        estados = {}
        for item in (texto or "").split(";"):
            achado = cls.ITEM.fullmatch(item)
            if achado and achado.group(2) in cls.ESTADOS:
                estados[int(achado.group(1))] = achado.group(2)
        return cls(estados)

    def estado(self, largura):
        return self.estados.get(int(largura))

    def com(self, largura, estado):
        if estado not in self.ESTADOS:
            raise ValueError(estado)
        return LargurasRegistradas({**self.estados, int(largura): estado})

    def texto(self):
        return ";".join(f"{l}={e}" for l, e in sorted(self.estados.items()))


class LocalizadorDeMidia:
    """A versão em uso de uma mídia, que é a mais recente com arquivo, e a conferência
    de leitura pelo serviço da mídia, a cada pedido (CMS-MID-010, 014 e 050). Uma
    consulta cada."""

    def versao_de(self, midia_id):
        return (
            VersaoDeMidia.objects.filter(midia_id=midia_id)
            .exclude(arquivo="")
            .order_by("-created", "-id")
            .first()
        )

    def le(self, midia_id, usuario):
        return Midia.service.visiveis(
            usuario, Midia.objects.filter(pk=midia_id)
        ).exists()


class FilaDeMiniaturas:
    """Pede a geração de uma miniatura: uma por versão e largura enquanto houver uma
    pendente, e até um máximo de pendentes. Acima dele o pedido não é enfileirado
    (CMS-MID-061). A falha ao enfileirar não derruba o pedido da mídia."""

    PREFIXO = "cms:miniatura"
    CONTADOR = "cms:miniaturas:pendentes"
    PRAZO = 15 * 60

    def __init__(self, maximo, cache=None, enfileirar=None):
        self.maximo = maximo
        self.cache = cache_padrao if cache is None else cache
        self._enfileirar = enfileirar

    @classmethod
    def from_settings(cls):
        return cls(ConfiguracaoDeMidia.from_settings().maximo_de_pendentes)

    def chave(self, versao_id, largura):
        return f"{self.PREFIXO}:{int(versao_id)}:{int(largura)}"

    def pedir(self, versao_id, largura):
        """Diz se o pedido entrou na fila."""
        chave = self.chave(versao_id, largura)
        if not self.cache.add(chave, 1, self.PRAZO):
            return False
        if self._somar(1) > self.maximo:
            self._somar(-1)
            self.cache.delete(chave)
            return False
        try:
            self.enfileirar(versao_id, largura)
        except Exception as erro:
            logger.error("cms: a fila de miniaturas falhou (%s)", type(erro).__name__)
            self.concluir(versao_id, largura)
            return False
        return True

    def concluir(self, versao_id, largura):
        self.cache.delete(self.chave(versao_id, largura))
        self._somar(-1)

    def enfileirar(self, versao_id, largura):
        if self._enfileirar is not None:
            return self._enfileirar(versao_id, largura)
        from cmj.cms.tasks.t_miniaturas import task_cms_miniatura

        return task_cms_miniatura.apply_async(args=(int(versao_id), int(largura)))

    def _somar(self, quanto):
        """O número de pendentes depois da soma. Sem cache de verdade, como no modo de
        desenvolvimento, não há contagem."""
        self.cache.add(self.CONTADOR, 0, self.PRAZO)
        try:
            valor = self.cache.incr(self.CONTADOR, quanto)
        except ValueError:
            return 0
        if valor < 0:
            self.cache.set(self.CONTADOR, 0, self.PRAZO)
            return 0
        return valor


class EscolhaDeMiniatura:
    """O arquivo que atende o pedido de uma largura: a miniatura, quando a versão a
    tem registrada; o original, quando a largura não precisa de miniatura ou não pode
    ter; e o original com um pedido de geração, quando ainda não se sabe
    (CMS-MID-032)."""

    COM_MINIATURA = "ok"
    ORIGINAL = "original"
    SEM_MINIATURA = "sem"

    def __init__(self, fila=None):
        self._fila = fila

    @property
    def fila(self):
        if self._fila is None:
            self._fila = FilaDeMiniaturas.from_settings()
        return self._fila

    def escolher(self, versao, largura, original):
        """Devolve o caminho e se a escolha é definitiva."""
        estado = LargurasRegistradas.de(versao.miniaturas).estado(largura)
        if estado == self.COM_MINIATURA:
            return original.miniatura(largura), True
        if estado in (self.ORIGINAL, self.SEM_MINIATURA):
            return original, True
        self.fila.pedir(versao.pk, largura)
        return original, False


class GeradorDeMiniatura:
    """Chamado só pela task. Confere se a miniatura já existe e, existindo, só
    registra. Antes de gerar, recusa o arquivo grande demais e a imagem com pontos
    demais, lendo só o cabeçalho dela. Gera num arquivo provisório e troca o nome no
    fim (CMS-MID-033 a 035)."""

    def __init__(
        self, configuracao=None, larguras=None, tipos=None, fila=None, abrir=None
    ):
        self.configuracao = configuracao or ConfiguracaoDeMidia.from_settings()
        self.larguras = larguras or LargurasDeMiniatura()
        self.tipos = tipos or TiposDeEntrega()
        self.fila = fila or FilaDeMiniaturas(self.configuracao.maximo_de_pendentes)
        self._abrir = abrir

    @classmethod
    def from_settings(cls):
        return cls()

    def abrir(self, caminho):
        if self._abrir is not None:
            return self._abrir(caminho)
        from PIL import Image

        return Image.open(caminho)

    def gerar(self, versao_id, largura):
        """O estado registrado, ou ``None`` quando não havia o que fazer."""
        try:
            if not self.larguras.aceita(largura):
                return None
            versao = VersaoDeMidia._base_manager.filter(pk=versao_id).first()
            if versao is None:
                return None
            if LargurasRegistradas.de(versao.miniaturas).estado(largura):
                return None
            estado = self.estado(versao, largura)
            self.registrar(versao_id, largura, estado)
            return estado
        finally:
            self.fila.concluir(versao_id, largura)

    def estado(self, versao, largura):
        escolha = EscolhaDeMiniatura
        original = CaminhoDeArquivo.de(versao.arquivo)
        tipo = self.tipos.tipo(versao.tipo_conteudo)
        if original is None or not self.tipos.e_imagem(tipo):
            return escolha.SEM_MINIATURA
        origem = original.em(self.configuracao.raiz)
        destino = original.miniatura(largura).em(self.configuracao.raiz)
        try:
            if destino.is_file():
                return escolha.COM_MINIATURA
            if not origem.is_file():
                return escolha.SEM_MINIATURA
            if origem.stat().st_size > self.configuracao.maximo_de_bytes:
                return escolha.SEM_MINIATURA
            return self._gerar(origem, destino, largura)
        except Exception as erro:
            # do erro sai só o nome da classe: a mensagem pode trazer o caminho
            logger.error(
                "cms: a miniatura %s da versão %s falhou (%s)",
                largura,
                versao.pk,
                type(erro).__name__,
            )
            return escolha.SEM_MINIATURA

    def _gerar(self, origem, destino, largura):
        escolha = EscolhaDeMiniatura
        with self.abrir(origem) as imagem:
            # só o cabeçalho foi lido até aqui
            if imagem.width * imagem.height > self.configuracao.maximo_de_pontos:
                return escolha.SEM_MINIATURA
            if imagem.width <= largura:
                return escolha.ORIGINAL
            formato = imagem.format or "JPEG"
            if formato == "JPEG" and imagem.mode not in ("RGB", "L"):
                imagem = imagem.convert("RGB")
            imagem.thumbnail((largura, largura))
            provisorio = destino.with_name(f".{destino.name}.{os.getpid()}.parcial")
            try:
                imagem.save(provisorio, format=formato)
                os.replace(provisorio, destino)
            finally:
                if provisorio.exists():
                    provisorio.unlink()
        return escolha.COM_MINIATURA

    def registrar(self, versao_id, largura, estado):
        """Grava só o campo das larguras, sem disparar sinal."""
        with transaction.atomic():
            versoes = VersaoDeMidia._base_manager.select_for_update().filter(
                pk=versao_id
            )
            versao = versoes.first()
            if versao is None:
                return
            registradas = LargurasRegistradas.de(versao.miniaturas)
            versoes.update(miniaturas=registradas.com(largura, estado).texto())


class PoliticaDeCache:
    """A resposta ao anônimo, de mídia que ele lê, pode ficar em cache por um dia. A
    de quem está autenticado é privada e sempre revalidada. Enquanto a miniatura não
    existe, o original entregue no lugar dela não fica em cache (CMS-MID-040 e 041)."""

    PRAZO = 24 * 60 * 60
    SEM_CACHE = "no-store"

    def cabecalho(self, anonimo, definitiva=True):
        if not definitiva:
            return "private, no-cache" if not anonimo else "no-cache"
        if anonimo:
            return f"public, max-age={self.PRAZO}"
        return "private, no-cache"

    def validador(self, versao, largura, com_miniatura):
        """Formado pela versão, pela largura e por ser ou não a miniatura."""
        marca = "m" if com_miniatura else "o"
        return f'"{versao.pk}-{largura or 0}-{marca}"'

    def confere(self, validador, pedido):
        """Diz se o validador está entre os que o cliente mandou."""
        if not pedido:
            return False
        enviados = {parte.strip() for parte in str(pedido).split(",")}
        return validador in enviados or f"W/{validador}" in enviados


@dataclass(frozen=True)
class ArquivoDeMidia:
    """O que a entrega precisa: o caminho conferido, o tipo, o nome sugerido, o cache
    e o validador. Nada disso vem da requisição."""

    caminho: CaminhoDeArquivo
    tipo: str
    nome: str
    no_navegador: bool
    cache: str
    validador: str = ""
    modificado: object = None


class NomeSugerido:
    """O nome do arquivo na resposta: o último trecho do endereço da mídia, só com
    letras, algarismos, ponto, hífen e sublinhado, mais a extensão do tipo. Nunca o
    caminho do armazenamento (CMS-MID-024 e 058)."""

    FORA = re.compile(r"[^A-Za-z0-9._-]+")
    PADRAO = "arquivo"
    TAMANHO = 120

    def de(self, endereco, extensao=""):
        ultimo = (endereco or "").rstrip("/").rsplit("/", 1)[-1]
        nome = self.FORA.sub("-", ultimo).strip("-.")[: self.TAMANHO] or self.PADRAO
        if extensao and not nome.lower().endswith(extensao):
            nome += extensao
        return nome


class EntregaDeArquivo:
    """Template Method da entrega: os cabeçalhos são os mesmos; muda quem manda os
    bytes."""

    POLITICA_DE_CONTEUDO = "default-src 'none'; sandbox"

    def responder(self, arquivo):
        resposta = self.corpo(arquivo)
        if resposta is None:
            return None
        resposta["Content-Type"] = arquivo.tipo
        # o navegador não adivinha o tipo, e nada do arquivo roda no domínio do portal
        resposta["X-Content-Type-Options"] = "nosniff"
        resposta["Content-Security-Policy"] = self.POLITICA_DE_CONTEUDO
        modo = "inline" if arquivo.no_navegador else "attachment"
        resposta["Content-Disposition"] = f'{modo}; filename="{arquivo.nome}"'
        resposta["Cache-Control"] = arquivo.cache
        if arquivo.validador:
            resposta["ETag"] = arquivo.validador
        return resposta

    def corpo(self, arquivo):
        raise NotImplementedError


class EntregaPeloServidorWeb(EntregaDeArquivo):
    """A aplicação não lê o arquivo: indica o local interno do servidor web, que só
    responde a pedido vindo dela, e ele manda os bytes, inteiros ou em parte
    (CMS-MID-020 e 025)."""

    def __init__(self, local_interno):
        self.local_interno = local_interno

    def corpo(self, arquivo):
        resposta = HttpResponse()
        # codificado: sem quebra de linha nem caractere que o servidor web interprete
        resposta["X-Accel-Redirect"] = self.local_interno + quote(
            arquivo.caminho.relativo, safe="/"
        )
        return resposta


class EntregaEmFluxo(EntregaDeArquivo):
    """Só para o servidor de desenvolvimento, fora do container: a aplicação abre o
    arquivo e o manda em fluxo, sem carregá-lo em memória (CMS-MID-026)."""

    def __init__(self, raiz):
        self.raiz = raiz

    def corpo(self, arquivo):
        try:
            aberto = open(arquivo.caminho.em(self.raiz), "rb")
        except OSError:
            return None
        return FileResponse(aberto)


class ImagemSubstituta:
    """O que recebe quem pede uma imagem que não lê ou que não existe: sempre a mesma
    imagem pequena, sem cache. A resposta não diz se a imagem existe
    (CMS-MID-011, 042 e 052)."""

    TIPO = "image/png"
    # um ponto transparente
    CONTEUDO = base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA"
        "60e6kgAAAABJRU5ErkJggg=="
    )

    def resposta(self):
        resposta = HttpResponse(self.CONTEUDO, content_type=self.TIPO)
        resposta["Cache-Control"] = PoliticaDeCache.SEM_CACHE
        resposta["X-Content-Type-Options"] = "nosniff"
        return resposta


class MidiaInexistente(Exception):
    """O pedido recebe a resposta de endereço inexistente do v8."""


@dataclass(frozen=True)
class Redirecionamento:
    """A largura fora da lista leva ao mesmo endereço com a largura mais próxima."""

    destino: str


class RespostaDeMidia:
    """Monta a resposta de um pedido de mídia, com um número fixo de consultas e sem
    abrir arquivo (CMS-MID-036 e 062). Recebe o caminho já resolvido, a largura já
    convertida, o usuário e o validador que o cliente mandou."""

    def __init__(
        self,
        configuracao=None,
        localizador=None,
        larguras=None,
        tipos=None,
        escolha=None,
        cache=None,
        nomes=None,
        entrega=None,
        substituta=None,
    ):
        self.configuracao = configuracao or ConfiguracaoDeMidia.from_settings()
        self.localizador = localizador or LocalizadorDeMidia()
        self.larguras = larguras or LargurasDeMiniatura()
        self.tipos = tipos or TiposDeEntrega()
        self.escolha = escolha or EscolhaDeMiniatura(
            FilaDeMiniaturas(self.configuracao.maximo_de_pendentes)
        )
        self.cache = cache or PoliticaDeCache()
        self.nomes = nomes or NomeSugerido()
        self.entrega = entrega or (
            EntregaEmFluxo(self.configuracao.raiz)
            if self.configuracao.em_fluxo
            else EntregaPeloServidorWeb(self.configuracao.local_interno)
        )
        self.substituta = substituta or ImagemSubstituta()

    def montar(self, caminho, usuario, largura=None, validador_do_cliente=""):
        midia_id = caminho.midia_id
        versao = self.localizador.versao_de(midia_id)
        tipo = self.tipos.tipo(versao.tipo_conteudo) if versao else ""
        pede_imagem = largura is not None or self.tipos.e_imagem(tipo)
        if versao is None or not self.localizador.le(midia_id, usuario):
            # igual para a mídia que existe e para a largura válida ou inválida dela
            return self._recusar(midia_id, pede_imagem)
        original = CaminhoDeArquivo.de(versao.arquivo)
        if original is None:
            return self._recusar(midia_id, pede_imagem)
        escolhido, definitiva = original, True
        if largura is not None:
            if not self.tipos.e_imagem(tipo):
                return self._recusar(midia_id, False)
            if not self.larguras.aceita(largura):
                self._registrar(midia_id, "largura_redirecionada")
                return Redirecionamento(
                    f"/{caminho.endereco}.{self.larguras.mais_proxima(largura)}"
                )
            escolhido, definitiva = self.escolha.escolher(versao, largura, original)
        anonimo = not (usuario is not None and usuario.is_authenticated)
        validador = self.cache.validador(versao, largura, escolhido != original)
        politica = self.cache.cabecalho(anonimo, definitiva)
        if self.cache.confere(validador, validador_do_cliente):
            # só depois da conferência de leitura
            self._registrar(midia_id, "nao_alterada")
            resposta = HttpResponseNotModified()
            resposta["Cache-Control"], resposta["ETag"] = politica, validador
            return resposta
        resposta = self.entrega.responder(
            ArquivoDeMidia(
                caminho=escolhido,
                tipo=tipo,
                nome=self.nomes.de(caminho.endereco, self.tipos.extensao(tipo)),
                no_navegador=self.tipos.abre_no_navegador(tipo),
                cache=politica,
                validador=validador,
            )
        )
        if resposta is None:
            return self._recusar(midia_id, pede_imagem)
        self._registrar(midia_id, "entregue")
        return resposta

    def _recusar(self, midia_id, pede_imagem):
        if pede_imagem:
            self._registrar(midia_id, "substituta")
            return self.substituta.resposta()
        self._registrar(midia_id, "inexistente")
        raise MidiaInexistente

    def _registrar(self, midia_id, resultado):
        """Só o id da mídia e o resultado: nenhum caminho, título ou usuário."""
        logger.info("cms: mídia %s %s", midia_id, resultado)
