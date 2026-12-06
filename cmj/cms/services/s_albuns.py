"""A lista de álbuns (docs/specs/cms/albuns.md).

- ``CartaoDeAlbum`` e ``AlbunsProntos`` (Value Objects): os dados prontos para o
  template.
- ``AlbunsQueOUsuarioLe`` (Query Object): os blocos de galeria, com imagem, das páginas
  que o usuário lê, de qualquer seção e tipo, na ordem.
- ``MontadorDeAlbuns`` (Builder): a página pedida da lista, com a primeira imagem e o
  número de fotos de cada álbum, num número fixo de consultas.

Nada aqui recebe a requisição.
"""

from dataclasses import dataclass

from django.core.paginator import EmptyPage, Paginator
from django.db.models import Count, Exists, F, OuterRef

from cmj.cms.models import Bloco, Caminho, ItemDeGaleria, Pagina, Visibilidade
from cmj.cms.services.s_html import PoliticaDeHtml
from cmj.cms.services.s_listagem import (
    ElosDaPaginacao,
    FaixaDePaginas,
    NumeroDaPagina,
    PaginaInexistente,
)
from cmj.cms.services.s_pagina_tela import MontadorDaPagina


@dataclass(frozen=True)
class CartaoDeAlbum:
    titulo: str
    url: str
    descricao: str = ""
    publicada_em: object = None
    imagem: str = ""
    fotos: int = 0
    restrita: bool = False


@dataclass(frozen=True)
class AlbunsProntos:
    titulo: str
    descricao: str
    cartoes: tuple
    paginacao: ElosDaPaginacao
    endereco: str = ""


class AlbunsQueOUsuarioLe:
    """Um álbum é um bloco de galeria com pelo menos uma imagem, numa página que o
    usuário lê, que tem endereço e a marca de aparecer nas listagens. A ordem é a da
    publicação da página, da mais nova para a mais antiga (CMS-ALB-020 e 021)."""

    def do(self, usuario):
        paginas = Pagina.service.visiveis(
            usuario, Pagina.objects.filter(listar=True, caminhos__canonico=True)
        )
        return (
            Bloco.objects.filter(tipo=Bloco.Tipo.GALERIA, pagina__in=paginas)
            .filter(Exists(ItemDeGaleria.objects.filter(bloco_id=OuterRef("pk"))))
            .select_related("pagina")
            .order_by(
                F("pagina__inicio").desc(nulls_last=True),
                "-pagina__created",
                "-pagina_id",
                "ordem",
            )
        )


class MontadorDeAlbuns:
    """Monta a página pedida da lista de álbuns. O tamanho da página é fixo, e as
    fotos são contadas no banco, de uma vez (CMS-ALB-034)."""

    POR_PAGINA = 24
    LARGURA_DA_IMAGEM = 512
    PAPEL_DA_CITACAO = MontadorDaPagina.PAPEL_DA_CITACAO

    def __init__(self, albuns=None, faixa=None, politica=None):
        self.albuns = albuns or AlbunsQueOUsuarioLe()
        self.faixa = faixa or FaixaDePaginas()
        self.politica = politica or PoliticaDeHtml.from_settings()

    def montar(self, secao, usuario, numero=None, endereco=""):
        numero = numero or NumeroDaPagina()
        paginador = Paginator(self.albuns.do(usuario), self.POR_PAGINA)
        try:
            pagina = paginador.page(numero.valor)
        except EmptyPage as erro:
            raise PaginaInexistente(numero.valor) from erro
        return AlbunsProntos(
            titulo=secao.titulo,
            descricao=secao.descricao,
            cartoes=self.cartoes(list(pagina.object_list)),
            paginacao=ElosDaPaginacao(
                atual=pagina.number,
                total=paginador.num_pages,
                numeros=self.faixa.numeros(pagina.number, paginador.num_pages),
            ),
            endereco=endereco,
        )

    def cartoes(self, blocos):
        """Quatro consultas para a página inteira: os endereços das páginas, a
        contagem de fotos, o primeiro item de cada galeria e os endereços das imagens.
        """
        ids = [bloco.pk for bloco in blocos]
        if not ids:
            return ()
        enderecos = dict(
            Caminho.objects.filter(
                canonico=True, pagina_id__in={bloco.pagina_id for bloco in blocos}
            ).values_list("pagina_id", "endereco")
        )
        fotos = dict(
            ItemDeGaleria.objects.filter(bloco_id__in=ids)
            .values("bloco_id")
            .annotate(fotos=Count("pk"))
            .values_list("bloco_id", "fotos")
        )
        imagens = self._primeiras_imagens(ids)
        return tuple(
            CartaoDeAlbum(
                titulo=bloco.pagina.titulo,
                url=(
                    f"/{enderecos[bloco.pagina_id]}"
                    f"#{MontadorDaPagina.ancora_da_galeria(bloco.pk)}"
                ),
                descricao=self.politica.texto(bloco.pagina.descricao),
                publicada_em=bloco.pagina.inicio,
                imagem=imagens.get(bloco.pk, ""),
                fotos=fotos.get(bloco.pk, 0),
                restrita=bloco.pagina.visibilidade != Visibilidade.PUBLICA,
            )
            for bloco in blocos
            if bloco.pagina_id in enderecos
        )

    def _primeiras_imagens(self, blocos):
        """Por bloco, o endereço da primeira imagem que tem endereço: o da citação ou,
        sem ele, o canônico da mídia. Só o primeiro item de cada galeria é lido."""
        primeiros = {}
        for bloco_id, origem_id, midia_id in (
            ItemDeGaleria.objects.filter(bloco_id__in=blocos)
            .order_by("bloco_id", "ordem", "id")
            .distinct("bloco_id")
            .values_list("bloco_id", "origem_id", "midia_id")
        ):
            primeiros[bloco_id] = (origem_id, midia_id)
        da_citacao, da_midia = {}, {}
        for origem_papel, origem_id, midia_id, canonico, endereco in (
            Caminho.objects.filter(midia_id__in={m for _, m in primeiros.values()})
            .order_by("id")
            .values_list(
                "origem_papel", "origem_id", "midia_id", "canonico", "endereco"
            )
        ):
            if origem_papel == self.PAPEL_DA_CITACAO:
                da_citacao[origem_id] = endereco
            elif canonico:
                da_midia[midia_id] = endereco
        imagens = {}
        for bloco_id, (origem_id, midia_id) in primeiros.items():
            endereco = da_citacao.get(origem_id) or da_midia.get(midia_id)
            if endereco:
                imagens[bloco_id] = f"/{endereco}.{self.LARGURA_DA_IMAGEM}"
        return imagens
