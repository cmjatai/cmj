"""Capa do portal no v8 (docs/specs/cms/capa-destaques.md, CMS-CAP-020 a 037).

- ``ItensDoDestaque`` (Query Object): as páginas de um destaque que o usuário lê e que
  têm endereço, na ordem, com teto.
- ``CartaoDeDestaque`` e ``DestaquePronto`` (Value Objects): o que o template mostra.
- ``BlocoDaCapa`` (Strategy, com Template Method nos blocos de destaque): o contrato de
  um bloco, com nome, ordem e os dados dele para o usuário.
- ``BlocosDaCapa`` (Registry): os blocos registrados, na ordem da capa.
- ``BlocoPronto`` e ``CapaPronta`` (Value Objects): a capa para o template.
- ``MontadorDaCapa`` (Builder): junta os blocos; o que falha fica de fora.
"""

import logging
from dataclasses import dataclass

from django.db.models import Exists, OuterRef

from cmj.cms.models import Caminho, ItemDeDestaque
from cmj.cms.services.s_acesso_rapido import BlocoDeAcessoRapido
from cmj.cms.services.s_html import PoliticaDeHtml
from cmj.cms.services.s_noticia import PrimeiraImagem

logger = logging.getLogger(__name__)


class ItensDoDestaque:
    """O teto vale para a consulta: nunca são lidos mais itens (CMS-CAP-021 e 046). O
    destaque que não existe, ou sem item que o usuário leia, é uma lista vazia. A página
    sem a marca de aparecer nas listagens entra: o destaque é escolha da redação (D6).
    """

    TETO = 12

    def __init__(self, teto=TETO):
        self.teto = teto

    def de(self, chave, usuario):
        canonico = Caminho.objects.filter(
            pagina_id=OuterRef("pagina_id"), canonico=True
        )
        itens = ItemDeDestaque.service.visiveis(
            usuario,
            ItemDeDestaque.objects.filter(destaque__chave=chave).filter(
                Exists(canonico)
            ),
        )
        return [
            item.pagina
            for item in itens.select_related("pagina").order_by("ordem", "id")[
                : self.teto
            ]
        ]


@dataclass(frozen=True)
class CartaoDeDestaque:
    titulo: str
    url: str
    descricao: str = ""
    imagem: str = ""
    credito: str = ""


@dataclass(frozen=True)
class DestaquePronto:
    """Falso quando não há cartão para o usuário: o bloco não aparece."""

    titulo: str
    cartoes: tuple = ()

    def __bool__(self):
        return bool(self.cartoes)


class BlocoDaCapa:
    """O contrato de um bloco da capa. O bloco de Acesso Rápido (``acesso-rapido.md``,
    CMS-ARS-021) o segue sem herdar daqui; os das partes E2 a E5 entram do mesmo
    jeito."""

    NOME = ""
    ORDEM = 0

    def dados(self, usuario):
        raise NotImplementedError


class BlocoDeDestaque(BlocoDaCapa):
    """Template Method: um bloco feito dos itens de um destaque. A descrição sai como
    texto, sem marcação, e o endereço da imagem e do link vem dos caminhos gravados
    (CMS-CAP-031 a 033, 043 e 044)."""

    CHAVE = ""
    TITULO = ""
    LARGURA_DA_IMAGEM = 512
    COM_CREDITO = False

    def __init__(self, itens=None, imagens=None, politica=None):
        self.itens = itens or ItensDoDestaque()
        self.imagens = imagens or PrimeiraImagem()
        self.politica = politica or PoliticaDeHtml.from_settings()

    def dados(self, usuario):
        paginas = self.itens.de(self.CHAVE, usuario)
        return DestaquePronto(titulo=self.TITULO, cartoes=self.cartoes(paginas))

    def cartoes(self, paginas):
        if not paginas:
            return ()
        ids = [pagina.pk for pagina in paginas]
        enderecos = dict(
            Caminho.objects.filter(canonico=True, pagina_id__in=ids).values_list(
                "pagina_id", "endereco"
            )
        )
        imagens = self.imagens.com_credito(ids, self.LARGURA_DA_IMAGEM)
        cartoes = []
        for pagina in paginas:
            if pagina.pk not in enderecos:
                continue
            imagem, credito = imagens.get(pagina.pk, ("", ""))
            cartoes.append(
                CartaoDeDestaque(
                    titulo=pagina.titulo,
                    url=f"/{enderecos[pagina.pk]}",
                    descricao=" ".join(
                        self.politica.texto(pagina.descricao or "").split()
                    ),
                    imagem=imagem,
                    credito=(credito or "") if self.COM_CREDITO and imagem else "",
                )
            )
        return tuple(cartoes)


class BlocoDeDestaquesPrincipais(BlocoDeDestaque):
    """O primeiro bloco: imagem grande, crédito, título e descrição (CMS-CAP-031)."""

    NOME = "destaques-principais"
    ORDEM = 10
    CHAVE = "noticias_destaque"
    TITULO = "Destaques"
    LARGURA_DA_IMAGEM = 1024
    COM_CREDITO = True


class BlocoDeNoticiasInstitucionais(BlocoDeDestaque):
    """O cartão da listagem, sem data nem parlamentares, como hoje (CMS-CAP-032)."""

    NOME = "noticias-institucionais"
    ORDEM = 50
    CHAVE = "noticias_secundarias"
    TITULO = "Notícias Institucionais"


class BlocosDaCapa:
    """Os blocos na ordem da capa de hoje (CMS-CAP-034): destaques principais e sessões,
    Acesso Rápido, transmissão ao vivo, vídeos, notícias institucionais e notícias dos
    parlamentares. Só entram os que já existem no cms."""

    def __init__(self, blocos=()):
        self.blocos = tuple(sorted(blocos, key=lambda bloco: bloco.ORDEM))

    @classmethod
    def padrao(cls):
        return cls(
            (
                BlocoDeDestaquesPrincipais(),
                BlocoDeAcessoRapido(),
                BlocoDeNoticiasInstitucionais(),
            )
        )


@dataclass(frozen=True)
class BlocoPronto:
    nome: str
    parcial: str
    dados: object


@dataclass(frozen=True)
class CapaPronta:
    blocos: tuple = ()


class MontadorDaCapa:
    """Cada bloco é desenhado pelo parcial dele, na pasta da capa. O bloco sem dados
    para o usuário não aparece, nem como espaço vazio (D2); o que falha fica de fora,
    com só o nome da classe do erro no registro, e não derruba a capa."""

    PASTA_DOS_PARCIAIS = "v8/partials/cms/capa/"

    def __init__(self, blocos=None):
        self.blocos = blocos or BlocosDaCapa.padrao()

    def montar(self, usuario):
        prontos = []
        for bloco in self.blocos.blocos:
            try:
                dados = bloco.dados(usuario)
            except Exception as erro:
                logger.error(
                    "cms: o bloco %s da capa falhou (%s)",
                    bloco.NOME,
                    type(erro).__name__,
                )
                continue
            if dados:
                prontos.append(
                    BlocoPronto(
                        nome=bloco.NOME,
                        parcial=f"{self.PASTA_DOS_PARCIAIS}{bloco.NOME}.html",
                        dados=dados,
                    )
                )
        return CapaPronta(blocos=tuple(prontos))
