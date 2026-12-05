"""O pacote das fotos de uma galeria ou de um álbum do acervo
(docs/specs/cms/pacote-galeria.md).

- ``LimitesDoPacote`` (Value Object): número de imagens por tipo de alvo, tamanho máximo e
  máximo de pendentes, lidos das settings num lugar só.
- ``ItemDoPacote`` e ``ConteudoPronto`` (Value Objects): o que entra no pacote, na ordem.
- ``ConteudoDoPacote`` (Query Object): as mídias de uma página ou de um álbum, sem
  repetição, com a versão em uso, em consultas fixas.
- ``DigitalDoPacote`` (Value Object): a impressão digital da lista de mídias e versões.
- ``NomesNoPacote`` (Strategy): os nomes saneados e únicos dentro do arquivo.
- ``CaminhoDePacote`` (Value Object): o caminho conferido, só no prefixo de pacotes.
- ``FilaDePacotes`` (Gateway): pede a geração, uma por alvo e conteúdo, com teto.
- ``GeradorDePacote`` (Service): confere os limites, monta em blocos num arquivo
  provisório, troca o nome, registra e apaga o anterior.
- ``AlvoDoPacote`` e ``SituacaoDoPacote`` (Value Objects): o alvo de um pedido e o que
  responder a ele.
- ``LocalizadorDePacote`` (Service): o alvo de um endereço com ``.zip``, para quem o lê,
  e a situação do pacote dele.

Só o gerador, chamado pela task, abre arquivo. Nada aqui recebe a requisição.
"""

import hashlib
import logging
import os
import re
import shutil
import unicodedata
import zipfile
from dataclasses import dataclass
from pathlib import Path

from django.core.cache import cache as cache_padrao

from cmj.cms.models import (
    Album,
    Caminho,
    ItemDeGaleria,
    Midia,
    Pacote,
    Pagina,
    VersaoDeMidia,
)
from cmj.cms.services.s_html import PoliticaDeHtml
from cmj.cms.services.s_midia import (
    CaminhoDeArquivo,
    ConfiguracaoDeMidia,
    TiposDeEntrega,
)

logger = logging.getLogger(__name__)

PAGINA, ALBUM = "pagina", "album"


@dataclass(frozen=True)
class LimitesDoPacote:
    """Os limites da geração (D4). Valor que não é número positivo vale o padrão."""

    IMAGENS_DA_PAGINA = 150
    IMAGENS_DO_ALBUM = 600
    BYTES = 1024 * 1024 * 1024
    PENDENTES = 50

    imagens_da_pagina: int = IMAGENS_DA_PAGINA
    imagens_do_album: int = IMAGENS_DO_ALBUM
    maximo_de_bytes: int = BYTES
    maximo_de_pendentes: int = PENDENTES

    @classmethod
    def from_settings(cls):
        inteiro = ConfiguracaoDeMidia.inteiro
        return cls(
            imagens_da_pagina=inteiro(
                "CMS_PACOTE_IMAGENS_DA_PAGINA", cls.IMAGENS_DA_PAGINA
            ),
            imagens_do_album=inteiro(
                "CMS_PACOTE_IMAGENS_DO_ALBUM", cls.IMAGENS_DO_ALBUM
            ),
            maximo_de_bytes=inteiro("CMS_PACOTE_MAXIMO_DE_BYTES", cls.BYTES),
            maximo_de_pendentes=inteiro(
                "CMS_PACOTE_MAXIMO_DE_PENDENTES", cls.PENDENTES
            ),
        )

    def de_imagens(self, tipo):
        return self.imagens_da_pagina if tipo == PAGINA else self.imagens_do_album


@dataclass(frozen=True)
class ItemDoPacote:
    midia_id: int
    versao_id: int
    caminho: CaminhoDeArquivo
    tipo: str
    titulo: str = ""
    descricao: str = ""
    credito: str = ""


@dataclass(frozen=True)
class ConteudoPronto:
    itens: tuple = ()
    # as mídias de outro tipo ou sem arquivo, que ficam de fora (CMS-PAC-011)
    fora: int = 0

    @property
    def total(self):
        return len(self.itens)


class ConteudoDoPacote:
    """As imagens de todas as galerias da página, na ordem dos blocos e dos itens, ou as
    do álbum, na ordem dele; a mídia repetida entra uma vez, na primeira posição. Só
    entram imagens de tipo entregue pelo cms, com versão de arquivo (CMS-PAC-001, 010 e
    011). Duas consultas."""

    def __init__(self, tipos=None):
        self.tipos = tipos or TiposDeEntrega()

    def de(self, tipo, alvo_id):
        if tipo == PAGINA:
            # a citação pode ter título, descrição e autor próprios; sem eles, valem os
            # da mídia
            linhas = (
                (
                    midia_id,
                    titulo or titulo_da_midia,
                    descricao or descricao_da_midia,
                    autor or credito,
                )
                for midia_id, titulo, descricao, autor, titulo_da_midia, descricao_da_midia, credito in (
                    ItemDeGaleria.objects.filter(bloco__pagina_id=alvo_id)
                    .order_by("bloco__ordem", "bloco_id", "ordem", "id")
                    .values_list(
                        "midia_id",
                        "titulo",
                        "descricao",
                        "autor",
                        "midia__titulo",
                        "midia__descricao",
                        "midia__credito",
                    )
                )
            )
        else:
            linhas = (
                Midia.objects.filter(album_id=alvo_id)
                .order_by("ordem", "id")
                .values_list("id", "titulo", "descricao", "credito")
            )
        vistas, ordem = set(), []
        for midia_id, titulo, descricao, credito in linhas:
            if midia_id in vistas:
                continue
            vistas.add(midia_id)
            ordem.append((midia_id, titulo, descricao, credito))
        versoes = {}
        for versao_id, midia_id, arquivo, tipo_do_arquivo in (
            VersaoDeMidia.objects.filter(midia_id__in=vistas)
            .order_by("midia_id", "-created", "-id")
            .values_list("id", "midia_id", "arquivo", "tipo_conteudo")
        ):
            versoes.setdefault(midia_id, (versao_id, arquivo, tipo_do_arquivo))
        itens, fora = [], 0
        for midia_id, titulo, descricao, credito in ordem:
            versao = versoes.get(midia_id)
            caminho = CaminhoDeArquivo.de(versao[1]) if versao else None
            if versao is None or caminho is None or not self.tipos.e_imagem(versao[2]):
                fora += 1
                continue
            itens.append(
                ItemDoPacote(
                    midia_id=midia_id,
                    versao_id=versao[0],
                    caminho=caminho,
                    tipo=versao[2],
                    titulo=titulo or "",
                    descricao=descricao or "",
                    credito=credito or "",
                )
            )
        return ConteudoPronto(itens=tuple(itens), fora=fora)


@dataclass(frozen=True)
class DigitalDoPacote:
    """Formada pela lista ordenada de mídias e versões (CMS-PAC-031)."""

    valor: str

    @classmethod
    def de(cls, conteudo):
        texto = ";".join(f"{item.midia_id}:{item.versao_id}" for item in conteudo.itens)
        return cls(hashlib.sha256(texto.encode()).hexdigest())


class NomesNoPacote:
    """Posição com três algarismos e um trecho saneado do título ou, sem ele, do último
    trecho do arquivo, com a extensão do tipo: só letras sem acento, algarismos, hífen e
    ponto, sem barra nem ``..``, e único no pacote (CMS-PAC-012)."""

    FORA = re.compile(r"[^a-z0-9]+")
    TAMANHO = 60
    PADRAO = "imagem"
    CREDITOS = "creditos.txt"

    def __init__(self, tipos=None):
        self.tipos = tipos or TiposDeEntrega()

    def de(self, itens):
        nomes, usados = [], set()
        for posicao, item in enumerate(itens, start=1):
            base = item.titulo or Path(item.caminho.relativo).stem
            trecho = self._trecho(base)
            nome = f"{posicao:03d}-{trecho}{self.tipos.extensao(item.tipo)}"
            while nome in usados:
                nome = f"{posicao:03d}-{trecho}-{len(usados)}{self.tipos.extensao(item.tipo)}"
            usados.add(nome)
            nomes.append(nome)
        return tuple(nomes)

    def _trecho(self, texto):
        sem_acento = (
            unicodedata.normalize("NFKD", str(texto))
            .encode("ascii", "ignore")
            .decode("ascii")
            .lower()
        )
        trecho = self.FORA.sub("-", sem_acento).strip("-")[: self.TAMANHO].strip("-")
        return trecho or self.PADRAO


@dataclass(frozen=True)
class CaminhoDePacote(CaminhoDeArquivo):
    """O caminho de um pacote: as mesmas conferências da mídia, só no prefixo de pacotes
    do cms (CMS-PAC-035 e 073)."""

    PREFIXOS = ("cms/pacotes/",)

    @classmethod
    def do_alvo(cls, tipo, alvo_id, digital):
        """O nome vem do tipo e do número do alvo e da impressão digital, nunca do
        título nem da requisição."""
        return cls.de(f"cms/pacotes/{tipo}-{int(alvo_id)}-{digital.valor[:16]}.zip")


class FilaDePacotes:
    """Uma geração por alvo e conteúdo enquanto houver uma pendente, e até um máximo de
    pendentes. Acima dele o pedido não é enfileirado (CMS-PAC-032). A falha ao enfileirar
    não derruba o pedido."""

    PREFIXO = "cms:pacote"
    CONTADOR = "cms:pacotes:pendentes"
    PRAZO = 30 * 60

    def __init__(self, maximo, cache=None, enfileirar=None):
        self.maximo = maximo
        self.cache = cache_padrao if cache is None else cache
        self._enfileirar = enfileirar

    @classmethod
    def from_settings(cls):
        return cls(LimitesDoPacote.from_settings().maximo_de_pendentes)

    def chave(self, tipo, alvo_id, digital):
        return f"{self.PREFIXO}:{tipo}:{int(alvo_id)}:{digital.valor[:16]}"

    def pedir(self, tipo, alvo_id, digital):
        chave = self.chave(tipo, alvo_id, digital)
        if not self.cache.add(chave, 1, self.PRAZO):
            return False
        if self._somar(1) > self.maximo:
            self._somar(-1)
            self.cache.delete(chave)
            return False
        try:
            self.enfileirar(tipo, alvo_id)
        except Exception as erro:
            logger.error("cms: a fila de pacotes falhou (%s)", type(erro).__name__)
            self.concluir(tipo, alvo_id, digital)
            return False
        return True

    def concluir(self, tipo, alvo_id, digital):
        self.cache.delete(self.chave(tipo, alvo_id, digital))
        self._somar(-1)

    def enfileirar(self, tipo, alvo_id):
        if self._enfileirar is not None:
            return self._enfileirar(tipo, alvo_id)
        from cmj.cms.tasks.t_pacotes import task_cms_pacote

        return task_cms_pacote.apply_async(args=(tipo, int(alvo_id)))

    def _somar(self, quanto):
        self.cache.add(self.CONTADOR, 0, self.PRAZO)
        try:
            valor = self.cache.incr(self.CONTADOR, quanto)
        except ValueError:
            return 0
        if valor < 0:
            self.cache.set(self.CONTADOR, 0, self.PRAZO)
            return 0
        return valor


class GeradorDePacote:
    """Chamado só pela task (CMS-PAC-033 a 037). Confere os limites antes de montar;
    monta arquivo a arquivo, em blocos, sem comprimir de novo; grava num arquivo
    provisório e troca o nome no fim; registra e apaga o pacote anterior, só no prefixo
    de pacotes. Na falha, o alvo fica sem pacote e o pedido é liberado."""

    BLOCO = 1024 * 1024

    def __init__(
        self,
        configuracao=None,
        limites=None,
        conteudo=None,
        nomes=None,
        fila=None,
        politica=None,
    ):
        self.configuracao = configuracao or ConfiguracaoDeMidia.from_settings()
        self.limites = limites or LimitesDoPacote.from_settings()
        self.conteudo = conteudo or ConteudoDoPacote()
        self.nomes = nomes or NomesNoPacote()
        self.fila = fila or FilaDePacotes(self.limites.maximo_de_pendentes)
        self.politica = politica or PoliticaDeHtml.from_settings()

    @classmethod
    def from_settings(cls):
        return cls()

    def gerar(self, tipo, alvo_id):
        conteudo = self.conteudo.de(tipo, alvo_id)
        digital = DigitalDoPacote.de(conteudo)
        try:
            atual = Pacote.objects.filter(**{tipo: alvo_id}).first()
            if atual is not None and atual.digital == digital.valor:
                return atual.estado
            if conteudo.total > self.limites.de_imagens(tipo):
                return self.registrar(
                    tipo,
                    alvo_id,
                    digital,
                    Pacote.Estado.ACIMA_DO_LIMITE,
                    motivo=f"{conteudo.total} imagens",
                )
            tamanho = self._tamanho(conteudo)
            if tamanho > self.limites.maximo_de_bytes:
                return self.registrar(
                    tipo,
                    alvo_id,
                    digital,
                    Pacote.Estado.ACIMA_DO_LIMITE,
                    motivo=f"{tamanho} bytes",
                )
            caminho = CaminhoDePacote.do_alvo(tipo, alvo_id, digital)
            titulo, endereco = self._identificacao(tipo, alvo_id)
            tamanho_final = self._montar(conteudo, caminho, titulo, endereco)
            return self.registrar(
                tipo,
                alvo_id,
                digital,
                Pacote.Estado.PRONTO,
                caminho=caminho,
                imagens=conteudo.total,
                tamanho=tamanho_final,
            )
        except Exception as erro:
            logger.error("cms: a geração do pacote falhou (%s)", type(erro).__name__)
            return None
        finally:
            self.fila.concluir(tipo, alvo_id, digital)

    def _identificacao(self, tipo, alvo_id):
        """O título e o endereço canônico do alvo, para o texto de créditos."""
        model, campo = (Pagina, "pagina_id") if tipo == PAGINA else (Album, "album_id")
        titulo = (
            model._base_manager.filter(pk=alvo_id)
            .values_list("titulo", flat=True)
            .first()
        )
        endereco = (
            Caminho.objects.filter(canonico=True, **{campo: alvo_id})
            .values_list("endereco", flat=True)
            .first()
        )
        return titulo or "", f"/{endereco}" if endereco else ""

    def _tamanho(self, conteudo):
        """Somado arquivo a arquivo pelo tamanho no armazenamento, sem abrir nenhum."""
        raiz = self.configuracao.raiz
        return sum(os.path.getsize(item.caminho.em(raiz)) for item in conteudo.itens)

    def _montar(self, conteudo, caminho, titulo, endereco):
        raiz = self.configuracao.raiz
        destino = caminho.em(raiz)
        destino.parent.mkdir(parents=True, exist_ok=True)
        provisorio = destino.with_name(f".{destino.name}.parcial")
        nomes = self.nomes.de(conteudo.itens)
        try:
            with zipfile.ZipFile(provisorio, "w", zipfile.ZIP_STORED) as pacote:
                for nome, item in zip(nomes, conteudo.itens):
                    with open(item.caminho.em(raiz), "rb") as origem, pacote.open(
                        nome, "w", force_zip64=True
                    ) as saida:
                        shutil.copyfileobj(origem, saida, self.BLOCO)
                pacote.writestr(
                    self.nomes.CREDITOS,
                    self._creditos(conteudo.itens, nomes, titulo, endereco),
                )
            os.replace(provisorio, destino)
        except Exception:
            if provisorio.exists():
                provisorio.unlink()
            raise
        return destino.stat().st_size

    def _creditos(self, itens, nomes, titulo, endereco):
        """Título e endereço do alvo e, de cada imagem, o nome no pacote, o título, a
        descrição em texto puro e o crédito (CMS-PAC-013)."""
        linhas = [titulo, endereco, ""]
        for nome, item in zip(nomes, itens):
            linhas.append(nome)
            for rotulo, valor in (
                ("Título", item.titulo),
                ("Descrição", self.politica.texto(item.descricao).strip()),
                ("Crédito", item.credito),
            ):
                if valor:
                    linhas.append(f"  {rotulo}: {' '.join(str(valor).split())}")
            linhas.append("")
        return "\n".join(linhas)

    def registrar(
        self,
        tipo,
        alvo_id,
        digital,
        estado,
        motivo="",
        caminho=None,
        imagens=0,
        tamanho=0,
    ):
        anterior = Pacote.objects.filter(**{tipo: alvo_id}).first()
        pacote = anterior or Pacote(**{f"{tipo}_id": alvo_id})
        caminho_anterior = anterior.caminho if anterior is not None else ""
        pacote.digital = digital.valor
        pacote.estado = estado
        pacote.motivo = motivo
        pacote.caminho = caminho.relativo if caminho is not None else ""
        pacote.imagens = imagens
        pacote.tamanho = tamanho
        pacote.save()
        if caminho_anterior and caminho_anterior != pacote.caminho:
            self._apagar(caminho_anterior)
        return estado

    def _apagar(self, relativo):
        """Só dentro do prefixo de pacotes (CMS-PAC-036)."""
        caminho = CaminhoDePacote.de(relativo)
        if caminho is None:
            return
        try:
            caminho.em(self.configuracao.raiz).unlink(missing_ok=True)
        except OSError as erro:
            logger.error("cms: o pacote anterior ficou (%s)", type(erro).__name__)


@dataclass(frozen=True)
class AlvoDoPacote:
    tipo: str
    registro: object
    endereco: str

    @property
    def alvo_id(self):
        return self.registro.pk


@dataclass(frozen=True)
class SituacaoDoPacote:
    """O que responder: o pacote pronto, a espera ou o limite."""

    PRONTO, ESPERA, LIMITE = "pronto", "espera", "limite"

    estado: str
    imagens: int = 0
    tamanho: int = 0
    caminho: CaminhoDePacote = None
    digital: str = ""


class LocalizadorDePacote:
    """A situação do pacote de um alvo, em consultas fixas, sem abrir arquivo e sem gravar
    no banco; o pedido de geração vai à fila (CMS-PAC-030)."""

    def __init__(self, conteudo=None, fila=None):
        self.conteudo = conteudo or ConteudoDoPacote()
        self._fila = fila

    @property
    def fila(self):
        if self._fila is None:
            self._fila = FilaDePacotes.from_settings()
        return self._fila

    def situacao(self, alvo, pedir=True):
        conteudo = self.conteudo.de(alvo.tipo, alvo.alvo_id)
        digital = DigitalDoPacote.de(conteudo)
        pacote = Pacote.objects.filter(**{alvo.tipo: alvo.alvo_id}).first()
        if pacote is not None and pacote.digital == digital.valor:
            if pacote.estado == Pacote.Estado.ACIMA_DO_LIMITE:
                return SituacaoDoPacote(SituacaoDoPacote.LIMITE, conteudo.total)
            caminho = CaminhoDePacote.de(pacote.caminho)
            if caminho is not None:
                return SituacaoDoPacote(
                    SituacaoDoPacote.PRONTO,
                    pacote.imagens,
                    pacote.tamanho,
                    caminho,
                    digital.valor,
                )
        if pedir:
            self.fila.pedir(alvo.tipo, alvo.alvo_id, digital)
        return SituacaoDoPacote(SituacaoDoPacote.ESPERA, conteudo.total)

    def tem_galeria(self, pagina_id):
        return ItemDeGaleria.objects.filter(bloco__pagina_id=pagina_id).exists()


@dataclass(frozen=True)
class BotaoDoPacote:
    """O botão "Baixar as fotos": o endereço do pacote, o número de imagens, o tamanho
    quando o pacote está pronto e, na página, a posição do bloco depois do qual ele
    aparece (CMS-PAC-050 e 051)."""

    url: str
    imagens: int
    tamanho: int = 0
    apos: int = 0


class MontadorDoBotao:
    """O botão aparece uma vez, depois da primeira galeria da página, e no álbum do
    acervo; o alvo acima do limite não o mostra. Não pede geração (CMS-PAC-050 a 052).
    """

    TIPO_DA_GALERIA = "galeria"

    def __init__(self, localizador=None):
        self.localizador = localizador or LocalizadorDePacote()

    def da_pagina(self, pagina, endereco, blocos):
        apos = next(
            (
                posicao
                for posicao, bloco in enumerate(blocos, start=1)
                if bloco.tipo == self.TIPO_DA_GALERIA
            ),
            0,
        )
        if not apos:
            return None
        return self._botao(AlvoDoPacote(PAGINA, pagina, endereco), apos)

    def do_album(self, album, endereco):
        return self._botao(AlvoDoPacote(ALBUM, album, endereco), 0)

    def _botao(self, alvo, apos):
        situacao = self.localizador.situacao(alvo, pedir=False)
        if situacao.estado == SituacaoDoPacote.LIMITE or not situacao.imagens:
            return None
        pronto = situacao.estado == SituacaoDoPacote.PRONTO
        return BotaoDoPacote(
            url=f"/{alvo.endereco}.zip",
            imagens=situacao.imagens,
            tamanho=situacao.tamanho if pronto else 0,
            apos=apos,
        )
