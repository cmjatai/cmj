"""Os vídeos: a lista da seção e a página de vídeo (docs/specs/cms/videos.md).

- ``MiniaturasAceitas`` (Specification): a lista fechada de hosts de miniatura.
- ``DadosDoVideo`` (Value Object): o que a tela mostra do registro do vídeo.
- ``LeitorDoVideo`` (Adapter): dos dados guardados pelo app de vídeos para
  ``DadosDoVideo``, cada valor conferido antes de sair.
- ``VideosDoCanal`` (Repository): os dados dos registros de vídeo pedidos, numa consulta.
- ``RetratosDeVideo`` (Repository): por página, a miniatura e os dados do vídeo.
- ``ListaDeVideosDaSecao`` (Query Object): as páginas de vídeo da seção que o usuário
  lê, na ordem.
- ``VizinhosDoVideo`` (Query Object): a anterior e a próxima, na mesma seção.
- ``CartaoDeVideo``, ``VideosProntos`` e ``VideoPronto`` (Value Objects): os dados
  prontos para os templates.
- ``MontadorDeVideos`` e ``MontadorDoVideo`` (Builders): a página pedida da lista e a
  página de vídeo, com um número fixo de consultas.

Nada aqui recebe a requisição nem chama serviço de fora: os dados do vídeo são os já
guardados no banco.
"""

import re
from dataclasses import dataclass, replace
from urllib.parse import urlsplit

from django.core.paginator import EmptyPage, Paginator
from django.db.models import F
from django.utils.dateparse import parse_datetime

from cmj.cms.models import Bloco, Caminho, Pagina, Visibilidade
from cmj.cms.services.s_html import PoliticaDeHtml
from cmj.cms.services.s_listagem import (
    ElosDaPaginacao,
    FaixaDePaginas,
    MontadorDaListagem,
    NumeroDaPagina,
    PaginaInexistente,
)
from cmj.cms.services.s_noticia import (
    LigacoesDaPagina,
    NoticiaPronta,
    NoticiaVizinha,
    PrimeiraImagem,
)
from cmj.cms.services.s_pagina_tela import MontadorDaPagina
from cmj.videos.models import Video


class MiniaturasAceitas:
    """O endereço de miniatura só serve se for ``https`` e de um host da lista fechada
    (CMS-VID-032)."""

    HOSTS = frozenset({"i.ytimg.com"})
    TAMANHO_MAXIMO = 300

    def __init__(self, hosts=None):
        self.hosts = frozenset(self.HOSTS if hosts is None else hosts)

    def aceita(self, endereco):
        if (
            not isinstance(endereco, str)
            or not 0 < len(endereco) <= self.TAMANHO_MAXIMO
        ):
            return False
        if any(ord(letra) < 33 for letra in endereco):
            return False
        try:
            partes = urlsplit(endereco)
        except ValueError:
            return False
        return partes.scheme == "https" and partes.netloc.lower() in self.hosts


@dataclass(frozen=True)
class DadosDoVideo:
    """Só o que sai do registro do vídeo (CMS-VID-031). O que não passou na conferência
    fica vazio."""

    GRAVADO = "gravado"
    AO_VIVO = "ao_vivo"
    AGENDADO = "agendado"

    identificador: str = ""
    duracao: str = ""
    visualizacoes: int = None
    curtidas: int = None
    miniatura: str = ""
    estado: str = GRAVADO
    estreia: object = None


class LeitorDoVideo:
    """Converte os dados guardados do vídeo. A duração só sai se for uma duração, e as
    contagens, se forem números; o vídeo em transmissão ou agendado não tem nenhuma das
    duas (CMS-VID-022 e 033)."""

    DURACAO = re.compile(r"PT(?:(\d{1,3})H)?(?:(\d{1,2})M)?(?:(\d{1,2})S)?")
    IDENTIFICADOR = re.compile(r"[A-Za-z0-9_-]{6,20}")
    ESTADOS = {
        "none": DadosDoVideo.GRAVADO,
        "live": DadosDoVideo.AO_VIVO,
        "upcoming": DadosDoVideo.AGENDADO,
    }
    # a primeira que existir e for aceita
    MINIATURAS = ("high", "medium", "standard", "default")
    MAIOR_CONTAGEM = 12

    def __init__(self, miniaturas=None):
        self.miniaturas = miniaturas or MiniaturasAceitas()

    def ler(
        self,
        identificador,
        miniaturas=None,
        estado=None,
        duracao=None,
        visualizacoes=None,
        curtidas=None,
        estreia=None,
    ):
        estado = self.ESTADOS.get(estado, DadosDoVideo.GRAVADO)
        gravado = estado == DadosDoVideo.GRAVADO
        return DadosDoVideo(
            identificador=self.identificador(identificador),
            duracao=self.duracao(duracao) if gravado else "",
            visualizacoes=self.contagem(visualizacoes) if gravado else None,
            curtidas=self.contagem(curtidas) if gravado else None,
            miniatura=self.miniatura(miniaturas),
            estado=estado,
            estreia=(
                self.momento(estreia) if estado == DadosDoVideo.AGENDADO else None
            ),
        )

    def identificador(self, valor):
        if isinstance(valor, str) and self.IDENTIFICADOR.fullmatch(valor):
            return valor
        return ""

    def duracao(self, valor):
        """De ``PT1H2M3S`` para ``1:02:03``; o que não tem esse formato não sai."""
        achado = self.DURACAO.fullmatch(valor) if isinstance(valor, str) else None
        if achado is None or not any(achado.groups()):
            return ""
        horas, minutos, segundos = (int(parte or 0) for parte in achado.groups())
        if horas:
            return f"{horas}:{minutos:02d}:{segundos:02d}"
        return f"{minutos}:{segundos:02d}"

    def contagem(self, valor):
        if isinstance(valor, bool):
            return None
        if isinstance(valor, int):
            return valor if valor >= 0 else None
        if (
            isinstance(valor, str)
            and valor.isascii()
            and valor.isdigit()
            and len(valor) <= self.MAIOR_CONTAGEM
        ):
            return int(valor)
        return None

    def miniatura(self, miniaturas):
        if not isinstance(miniaturas, dict):
            return ""
        for nome in self.MINIATURAS:
            dados = miniaturas.get(nome)
            endereco = dados.get("url") if isinstance(dados, dict) else None
            if self.miniaturas.aceita(endereco):
                return endereco
        return ""

    def momento(self, valor):
        if not isinstance(valor, str):
            return None
        try:
            return parse_datetime(valor)
        except ValueError:
            return None


class VideosDoCanal:
    """Lê, numa consulta, só as partes do registro do vídeo que a tela mostra. Quem
    criou ou alterou o registro, a execução da coleta e o resto dos dados guardados não
    são lidos (CMS-VID-031)."""

    CAMPOS = (
        "pk",
        "vid",
        "json__snippet__thumbnails",
        "json__snippet__liveBroadcastContent",
        "json__contentDetails__duration",
        "json__statistics__viewCount",
        "json__statistics__likeCount",
        "json__liveStreamingDetails__scheduledStartTime",
    )

    def __init__(self, leitor=None):
        self.leitor = leitor or LeitorDoVideo()

    def dos(self, ids):
        """Por id do registro, os dados dele. Os ids vêm de páginas que o usuário lê."""
        ids = {pk for pk in ids if pk}
        if not ids:
            return {}
        return {
            pk: self.leitor.ler(*linha)
            for pk, *linha in Video.objects.filter(pk__in=ids).values_list(*self.CAMPOS)
        }


class RetratosDeVideo:
    """Por página, a miniatura e os dados do vídeo. A miniatura é a primeira imagem da
    página ou, sem ela, a do registro do vídeo; sem nenhuma, fica vazia
    (CMS-VID-021)."""

    LARGURA_DA_IMAGEM = 512
    SEM_DADOS = DadosDoVideo()

    def __init__(self, imagens=None, canal=None):
        self.imagens = imagens or PrimeiraImagem()
        self.canal = canal or VideosDoCanal()

    def de(self, paginas):
        """``{id da página: (miniatura, dados)}`` para as páginas dadas."""
        paginas = list(paginas)
        if not paginas:
            return {}
        imagens = self.imagens.de(
            [pagina.pk for pagina in paginas], self.LARGURA_DA_IMAGEM
        )
        dados = self.canal.dos(pagina.video_id for pagina in paginas)
        retratos = {}
        for pagina in paginas:
            do_video = dados.get(pagina.video_id, self.SEM_DADOS)
            retratos[pagina.pk] = (
                imagens.get(pagina.pk) or do_video.miniatura,
                do_video,
            )
        return retratos


class ListaDeVideosDaSecao:
    """As páginas do tipo vídeo da própria seção que o usuário lê e que têm a marca de
    aparecer nas listagens, da publicação mais nova para a mais antiga (CMS-VID-020)."""

    def da(self, secao, usuario):
        return (
            Pagina.service.visiveis(
                usuario,
                Pagina.objects.filter(
                    secao=secao,
                    tipo=Pagina.Tipo.VIDEO,
                    listar=True,
                    caminhos__canonico=True,
                ),
            )
            .order_by(F("inicio").desc(nulls_last=True), "-created", "-id")
            .only("titulo", "inicio", "visibilidade", "created", "video_id")
        )


@dataclass(frozen=True)
class CartaoDeVideo:
    titulo: str
    url: str
    publicada_em: object = None
    imagem: str = ""
    dados: DadosDoVideo = RetratosDeVideo.SEM_DADOS
    restrita: bool = False


@dataclass(frozen=True)
class VideosProntos:
    titulo: str
    descricao: str
    cartoes: tuple
    paginacao: ElosDaPaginacao
    subsecoes: tuple = ()
    endereco: str = ""


@dataclass(frozen=True)
class VideoPronto:
    """O que a página de vídeo mostra além da página: os dados do registro, quando ela
    aponta um, e a descrição como texto sem marcação."""

    dados: DadosDoVideo = RetratosDeVideo.SEM_DADOS
    descricao: str = ""


class MontadorDeVideos:
    """Monta a página pedida da lista de vídeos. O tamanho da página é fixo, e os
    registros de vídeo lidos são só os das páginas dela (CMS-VID-035)."""

    POR_PAGINA = 24

    def __init__(self, lista=None, retratos=None, faixa=None, subsecoes=None):
        self.lista = lista or ListaDeVideosDaSecao()
        self.retratos = retratos or RetratosDeVideo()
        self.faixa = faixa or FaixaDePaginas()
        self.subsecoes = subsecoes or MontadorDaListagem()

    def montar(self, secao, usuario, numero=None, endereco=""):
        numero = numero or NumeroDaPagina()
        paginador = Paginator(self.lista.da(secao, usuario), self.POR_PAGINA)
        try:
            pagina = paginador.page(numero.valor)
        except EmptyPage as erro:
            raise PaginaInexistente(numero.valor) from erro
        return VideosProntos(
            titulo=secao.titulo,
            descricao=secao.descricao,
            cartoes=self.cartoes(list(pagina.object_list)),
            paginacao=ElosDaPaginacao(
                atual=pagina.number,
                total=paginador.num_pages,
                numeros=self.faixa.numeros(pagina.number, paginador.num_pages),
            ),
            subsecoes=self.subsecoes.subsecoes(secao, usuario),
            endereco=endereco,
        )

    def cartoes(self, videos):
        """Consultas fixas para a página inteira: os endereços, as imagens próprias e
        os registros de vídeo."""
        ids = [video.pk for video in videos]
        if not ids:
            return ()
        enderecos = dict(
            Caminho.objects.filter(canonico=True, pagina_id__in=ids).values_list(
                "pagina_id", "endereco"
            )
        )
        retratos = self.retratos.de(videos)
        return tuple(
            CartaoDeVideo(
                titulo=video.titulo,
                url=f"/{enderecos[video.pk]}",
                publicada_em=video.inicio,
                imagem=retratos[video.pk][0],
                dados=retratos[video.pk][1],
                restrita=video.visibilidade != Visibilidade.PUBLICA,
            )
            for video in videos
            if video.pk in enderecos
        )


class VizinhosDoVideo:
    """A anterior e a próxima, pela data de publicação, entre as páginas de vídeo da
    mesma seção que o usuário lê e que têm a marca de aparecer nas listagens. A página
    sem data de publicação não tem as duas (CMS-VID-012). ``TIPO`` é o tipo de página
    entre as quais se procura."""

    TIPO = Pagina.Tipo.VIDEO

    def __init__(self, retratos=None):
        self.retratos = retratos or RetratosDeVideo()

    def de(self, pagina, usuario):
        if pagina.inicio is None:
            return None, None
        da_secao = Pagina.service.visiveis(
            usuario,
            Pagina.objects.filter(
                secao_id=pagina.secao_id,
                tipo=self.TIPO,
                listar=True,
                caminhos__canonico=True,
            ),
        ).exclude(pk=pagina.pk)
        anterior = (
            da_secao.filter(inicio__lte=pagina.inicio)
            .order_by("-inicio", "-id")
            .first()
        )
        proxima = (
            da_secao.filter(inicio__gte=pagina.inicio).order_by("inicio", "id").first()
        )
        prontas = self._prontas([p for p in (anterior, proxima) if p])
        return (
            prontas.get(anterior.pk) if anterior else None,
            prontas.get(proxima.pk) if proxima else None,
        )

    def _prontas(self, paginas):
        if not paginas:
            return {}
        enderecos = dict(
            Caminho.objects.filter(
                canonico=True, pagina_id__in=[pagina.pk for pagina in paginas]
            ).values_list("pagina_id", "endereco")
        )
        retratos = self.retratos.de(paginas)
        return {
            pagina.pk: NoticiaVizinha(
                titulo=pagina.titulo,
                url=f"/{enderecos[pagina.pk]}",
                publicada_em=pagina.inicio,
                imagem=retratos[pagina.pk][0],
            )
            for pagina in paginas
            if pagina.pk in enderecos
        }


class MontadorDoVideo:
    """A página de vídeo: a página pronta, os parlamentares ligados, a anterior e a
    próxima e, quando ela aponta um registro de vídeo, os dados dele. Não tem
    relacionadas. A imagem própria da página é só a miniatura dela nas listas: o bloco
    de imagem não é exibido (CMS-VID-010 a 012)."""

    SEM_EXIBIR = frozenset({Bloco.Tipo.IMAGEM})

    def __init__(
        self, da_pagina=None, ligacoes=None, vizinhos=None, canal=None, politica=None
    ):
        self.da_pagina = da_pagina or MontadorDaPagina()
        self.ligacoes = ligacoes or LigacoesDaPagina()
        self.vizinhos = vizinhos or VizinhosDoVideo()
        self.canal = canal or VideosDoCanal()
        self.politica = politica or PoliticaDeHtml.from_settings()

    def montar(self, pagina, usuario):
        anterior, proxima = self.vizinhos.de(pagina, usuario)
        dados = self.canal.dos([pagina.video_id]).get(
            pagina.video_id, RetratosDeVideo.SEM_DADOS
        )
        pronta = self.da_pagina.montar(pagina, usuario, com_trilha=False)
        return NoticiaPronta(
            pagina=replace(
                pronta,
                blocos=tuple(
                    bloco
                    for bloco in pronta.blocos
                    if bloco.tipo not in self.SEM_EXIBIR
                ),
            ),
            parlamentares=self.ligacoes.parlamentares(pagina, usuario),
            anterior=anterior,
            proxima=proxima,
            video=VideoPronto(
                dados=dados, descricao=self.politica.texto(pagina.descricao).strip()
            ),
        )
