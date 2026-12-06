"""O acervo de imagens: a lista de álbuns de uma seção e a página do álbum
(docs/specs/cms/acervo.md).

- ``ConsultaAoAcervo`` (Specification): quem consulta o acervo.
- ``EntradaDoAcervo`` (Service): o endereço da porta de entrada do acervo, para o menu
  do usuário.
- ``AlbunsDaSecao`` e ``MidiasDoAlbum`` (Query Objects): os álbuns da seção e as
  mídias do álbum que o usuário consulta, na ordem.
- ``LocalizadorDeAlbum`` (Service): o álbum de um caminho, para quem o consulta e lê a
  seção dele.
- ``ImagemDoAcervo``, ``AcervoPronto`` e ``AlbumPronto`` (Value Objects): os dados
  prontos para os templates.
- ``MontadorDoAcervo`` e ``MontadorDoAlbum`` (Builders): a página pedida da lista e a
  do álbum, com um número fixo de consultas.

Nada aqui recebe a requisição, abre arquivo ou gera miniatura.
"""

from dataclasses import dataclass

from django.core.paginator import EmptyPage, Paginator
from django.db.models import Count, F

from cmj.cms.models import Album, Caminho, Midia, Secao
from cmj.cms.services.s_acesso import RepositorioDeAcesso
from cmj.cms.services.s_albuns import CartaoDeAlbum
from cmj.cms.services.s_html import PoliticaDeHtml
from cmj.cms.services.s_listagem import (
    ElosDaPaginacao,
    FaixaDePaginas,
    MontadorDaListagem,
    NumeroDaPagina,
    PaginaInexistente,
)


class ConsultaAoAcervo:
    """Consulta o acervo o superusuário e quem tem a permissão de listar álbuns. Ler
    conteúdo restrito não dá o acervo, e o acervo não dá conteúdo restrito
    (CMS-ACV-010 e 042)."""

    def __init__(self, acesso=None):
        self.acesso = acesso or RepositorioDeAcesso()

    def permite(self, usuario):
        return self.acesso.le_estrutura(usuario, Album)


class EntradaDoAcervo:
    """O endereço por onde quem consulta o acervo entra nele: a seção acima das seções
    de acervo que ele lê ou, sem ela, a primeira seção de acervo. Quem não consulta o
    acervo, ou não lê seção nenhuma dele, não tem entrada (CMS-ACV-013)."""

    def __init__(self, consulta=None):
        self.consulta = consulta or ConsultaAoAcervo()

    def endereco(self, usuario):
        if not self.consulta.permite(usuario):
            return None
        lidas = Secao.service.visiveis(usuario, Secao.objects.all())
        de_acervo = lidas.filter(apresentacao=Secao.Apresentacao.ACERVO)
        caminhos = Caminho.objects.filter(canonico=True).order_by("endereco")
        return (
            caminhos.filter(secao__in=lidas, secao__filhas__in=de_acervo)
            .values_list("endereco", flat=True)
            .first()
            or caminhos.filter(secao__in=de_acervo)
            .values_list("endereco", flat=True)
            .first()
        )


class AlbunsDaSecao:
    """Os álbuns da seção que o usuário consulta e que têm endereço, do mais novo para
    o mais antigo pela data do álbum; no empate, do criado por último para o primeiro
    (CMS-ACV-020)."""

    def da(self, secao, usuario):
        return Album.service.visiveis(
            usuario, Album.objects.filter(secao=secao, caminhos__canonico=True)
        ).order_by(F("data").desc(nulls_last=True), "-created", "-id")


class MidiasDoAlbum:
    """As mídias do álbum que o usuário consulta e que têm endereço, na ordem do
    álbum (CMS-ACV-030)."""

    def do(self, album, usuario):
        return Midia.service.visiveis(
            usuario, Midia.objects.filter(album=album, caminhos__canonico=True)
        ).order_by("ordem", "id")


class LocalizadorDeAlbum:
    """Acha o álbum de um caminho só para quem consulta o acervo e lê a seção dele
    (CMS-ACV-011 e 040)."""

    def __init__(self, consulta=None):
        self.consulta = consulta or ConsultaAoAcervo()

    def album_de(self, caminho, usuario):
        if not caminho.album_id or not self.consulta.permite(usuario):
            return None
        album = (
            Album.service.visiveis(usuario, Album.objects.filter(pk=caminho.album_id))
            .select_related("secao")
            .first()
        )
        if album is None or album.secao_id is None:
            return None
        le_a_secao = Secao.service.visiveis(
            usuario, Secao.objects.filter(pk=album.secao_id)
        ).exists()
        return album if le_a_secao else None

    def endereco_de(self, album):
        return (
            Caminho.objects.filter(canonico=True, album=album)
            .values_list("endereco", flat=True)
            .first()
        )


@dataclass(frozen=True)
class ImagemDoAcervo:
    """Uma imagem da grade do álbum: a miniatura, a imagem grande e o que a tela diz
    dela. Não leva quem enviou, a data de envio nem o caminho do arquivo."""

    miniatura: str
    grande: str
    titulo: str = ""
    descricao: str = ""
    credito: str = ""


@dataclass(frozen=True)
class AcervoPronto:
    titulo: str
    descricao: str
    cartoes: tuple
    paginacao: ElosDaPaginacao
    subsecoes: tuple = ()
    endereco: str = ""


@dataclass(frozen=True)
class AlbumPronto:
    titulo: str
    descricao: str
    data: object
    fotos: int
    imagens: tuple
    paginacao: ElosDaPaginacao
    endereco: str = ""


class MontadorDoAcervo:
    """Monta a página pedida da lista de álbuns de uma seção do acervo. O tamanho da
    página é fixo, e as fotos são contadas no banco, de uma vez (CMS-ACV-049)."""

    POR_PAGINA = 24
    LARGURA_DA_IMAGEM = 512

    def __init__(self, albuns=None, faixa=None, politica=None, subsecoes=None):
        self.albuns = albuns or AlbunsDaSecao()
        self.faixa = faixa or FaixaDePaginas()
        self.politica = politica or PoliticaDeHtml.from_settings()
        self.subsecoes = subsecoes or MontadorDaListagem()

    def montar(self, secao, usuario, numero=None, endereco=""):
        numero = numero or NumeroDaPagina()
        paginador = Paginator(self.albuns.da(secao, usuario), self.POR_PAGINA)
        try:
            pagina = paginador.page(numero.valor)
        except EmptyPage as erro:
            raise PaginaInexistente(numero.valor) from erro
        return AcervoPronto(
            titulo=secao.titulo,
            descricao=secao.descricao,
            cartoes=self.cartoes(list(pagina.object_list), usuario),
            paginacao=ElosDaPaginacao(
                atual=pagina.number,
                total=paginador.num_pages,
                numeros=self.faixa.numeros(pagina.number, paginador.num_pages),
            ),
            subsecoes=self.subsecoes.subsecoes(secao, usuario),
            endereco=endereco,
        )

    def cartoes(self, albuns, usuario):
        """Três consultas para a página inteira: os endereços dos álbuns, a contagem
        de fotos e a primeira imagem de cada um."""
        ids = [album.pk for album in albuns]
        if not ids:
            return ()
        enderecos = dict(
            Caminho.objects.filter(canonico=True, album_id__in=ids).values_list(
                "album_id", "endereco"
            )
        )
        do_usuario = Midia.service.visiveis(
            usuario, Midia.objects.filter(album_id__in=ids)
        )
        fotos = dict(
            do_usuario.values("album_id")
            .annotate(fotos=Count("pk"))
            .values_list("album_id", "fotos")
        )
        imagens = dict(
            do_usuario.filter(caminhos__canonico=True)
            .order_by("album_id", "ordem", "id")
            .distinct("album_id")
            .values_list("album_id", "caminhos__endereco")
        )
        return tuple(
            CartaoDeAlbum(
                titulo=album.titulo,
                url=f"/{enderecos[album.pk]}",
                descricao=self.politica.texto(album.descricao),
                publicada_em=album.data,
                imagem=(
                    f"/{imagens[album.pk]}.{self.LARGURA_DA_IMAGEM}"
                    if album.pk in imagens
                    else ""
                ),
                fotos=fotos.get(album.pk, 0),
            )
            for album in albuns
            if album.pk in enderecos
        )


class MontadorDoAlbum:
    """Monta a página pedida da grade de um álbum. As larguras saem de uma lista
    fechada, e o endereço da imagem, do caminho gravado da mídia (CMS-ACV-030 a 032)."""

    POR_PAGINA = 48
    LARGURA_DA_MINIATURA = 256
    LARGURA_DA_IMAGEM = 1024

    def __init__(self, midias=None, faixa=None):
        self.midias = midias or MidiasDoAlbum()
        self.faixa = faixa or FaixaDePaginas()

    def montar(self, album, usuario, numero=None, endereco=""):
        numero = numero or NumeroDaPagina()
        paginador = Paginator(self.midias.do(album, usuario), self.POR_PAGINA)
        try:
            pagina = paginador.page(numero.valor)
        except EmptyPage as erro:
            raise PaginaInexistente(numero.valor) from erro
        return AlbumPronto(
            titulo=album.titulo,
            descricao=album.descricao,
            data=album.data,
            fotos=paginador.count,
            imagens=self.imagens(list(pagina.object_list)),
            paginacao=ElosDaPaginacao(
                atual=pagina.number,
                total=paginador.num_pages,
                numeros=self.faixa.numeros(pagina.number, paginador.num_pages),
            ),
            endereco=endereco,
        )

    def imagens(self, midias):
        """Uma consulta para os endereços das mídias da página."""
        enderecos = dict(
            Caminho.objects.filter(
                canonico=True, midia_id__in=[midia.pk for midia in midias]
            ).values_list("midia_id", "endereco")
        )
        return tuple(
            ImagemDoAcervo(
                miniatura=f"/{enderecos[midia.pk]}.{self.LARGURA_DA_MINIATURA}",
                grande=f"/{enderecos[midia.pk]}.{self.LARGURA_DA_IMAGEM}",
                titulo=midia.titulo,
                descricao=midia.descricao,
                credito=midia.credito,
            )
            for midia in midias
            if midia.pk in enderecos
        )
