"""A listagem de seção (docs/specs/cms/listagem.md).

- ``CartaoDeNoticia``, ``SecaoAbaixo``, ``ElosDaPaginacao`` e ``ListagemPronta`` (Value
  Objects): os dados já prontos para o template.
- ``PaginaInexistente`` (exceção): a página pedida não existe.
- ``NumeroDaPagina`` (Value Object): o parâmetro ``page`` já conferido.
- ``ListaDaSecao`` e ``RelacionadasDaSecao`` (Query Objects): as notícias da seção, ou
  relacionadas a ela, que o usuário lê, na ordem.
- ``FaixaDePaginas`` (Strategy): os números que a paginação mostra.
- ``LocalizadorDeSecao`` (Service): a seção de um caminho, para quem a lê.
- ``MontadorDaListagem`` (Builder): junta tudo com um número fixo de consultas.

Nada aqui recebe a requisição.
"""

from dataclasses import dataclass

from django.core.paginator import EmptyPage, Paginator
from django.db.models import F, Q

from cmj.cms.models import Caminho, Pagina, Secao, Visibilidade
from cmj.cms.services.s_html import PoliticaDeHtml
from cmj.cms.services.s_noticia import LigacoesDaPagina, PrimeiraImagem


@dataclass(frozen=True)
class CartaoDeNoticia:
    titulo: str
    url: str
    publicada_em: object = None
    descricao: str = ""
    imagem: str = ""
    restrita: bool = False
    parlamentares: tuple = ()


@dataclass(frozen=True)
class SecaoAbaixo:
    rotulo: str
    url: str


@dataclass(frozen=True)
class ElosDaPaginacao:
    """A página atual, o total e os números mostrados; ``None`` é um intervalo
    omitido."""

    atual: int
    total: int
    numeros: tuple = ()

    @property
    def anterior(self):
        return self.atual - 1 if self.atual > 1 else None

    @property
    def proxima(self):
        return self.atual + 1 if self.atual < self.total else None

    @property
    def tem_mais_de_uma(self):
        return self.total > 1


@dataclass(frozen=True)
class ListagemPronta:
    titulo: str
    descricao: str
    cartoes: tuple
    paginacao: ElosDaPaginacao
    subsecoes: tuple = ()
    endereco: str = ""
    # o aviso da seção sem nada a listar; vazio, vale o das notícias
    aviso: str = ""


class PaginaInexistente(Exception):
    """A página pedida não é um inteiro positivo ou passa da última."""


@dataclass(frozen=True)
class NumeroDaPagina:
    """O parâmetro ``page`` convertido antes de qualquer consulta (CMS-LIS-033).
    Sem o parâmetro, é a primeira página."""

    valor: int = 1

    MAIOR_TAMANHO = 6

    @classmethod
    def de(cls, texto):
        if texto is None or texto == "":
            return cls()
        texto = str(texto)
        if not (texto.isascii() and texto.isdigit()) or len(texto) > cls.MAIOR_TAMANHO:
            raise PaginaInexistente(texto[:20])
        valor = int(texto)
        if valor < 1:
            raise PaginaInexistente(texto)
        return cls(valor)


class ListaDaSecao:
    """As páginas de um tipo, as notícias quando ele não é dito, da própria seção, que
    o usuário lê e que têm a marca de aparecer nas listagens, da publicação mais nova
    para a mais antiga (CMS-LIS-010, 011 e 014).

    Template Method: ``criterio`` diz de onde vêm as páginas; a subclasse o troca e
    fica com a leitura, a marca e a ordem."""

    def __init__(self, tipo=Pagina.Tipo.NOTICIA):
        self.tipo = tipo

    def criterio(self, secao):
        return Q(secao=secao)

    def da(self, secao, usuario):
        return (
            Pagina.service.visiveis(
                usuario,
                Pagina.objects.filter(
                    self.criterio(secao),
                    tipo=self.tipo,
                    listar=True,
                    caminhos__canonico=True,
                ),
            )
            .order_by(F("inicio").desc(nulls_last=True), "-created", "-id")
            .only("titulo", "descricao", "inicio", "visibilidade", "created")
        )


class RelacionadasDaSecao:
    """As notícias, de qualquer seção, que têm a seção entre as relacionadas, que o
    usuário lê e que têm a marca de aparecer nas listagens
    (docs/specs/cms/subsite.md, CMS-SUB-013)."""

    def da(self, secao, usuario):
        return (
            Pagina.service.visiveis(
                usuario,
                Pagina.objects.filter(
                    secoes_relacionadas=secao,
                    tipo=Pagina.Tipo.NOTICIA,
                    listar=True,
                    caminhos__canonico=True,
                ),
            )
            .order_by(F("inicio").desc(nulls_last=True), "-created", "-id")
            .only("titulo", "descricao", "inicio", "visibilidade", "created")
        )


class FaixaDePaginas:
    """A primeira, a última e as vizinhas da atual; ``None`` marca o que foi omitido
    (CMS-LIS-023)."""

    def __init__(self, vizinhas=2):
        self.vizinhas = vizinhas

    def numeros(self, atual, total):
        mostrados = sorted(
            {1, total}
            | {
                numero
                for numero in range(atual - self.vizinhas, atual + self.vizinhas + 1)
                if 1 <= numero <= total
            }
        )
        faixa, anterior = [], 0
        for numero in mostrados:
            if numero - anterior > 1:
                faixa.append(None)
            faixa.append(numero)
            anterior = numero
        return tuple(faixa)


class LocalizadorDeSecao:
    """Acha a seção de um caminho só entre as que o usuário lê (CMS-LIS-030), e o
    endereço canônico dela."""

    def secao_de(self, caminho, usuario):
        if not caminho.secao_id:
            return None
        return Secao.service.visiveis(
            usuario, Secao.objects.filter(pk=caminho.secao_id)
        ).first()

    def endereco_de(self, secao):
        return (
            Caminho.objects.filter(canonico=True, secao=secao)
            .values_list("endereco", flat=True)
            .first()
        )


class MontadorDaListagem:
    """Monta a página pedida da lista. O tamanho da página é fixo e nunca vem de fora
    (CMS-LIS-012 e 035)."""

    POR_PAGINA = 24
    LARGURA_DA_IMAGEM = 512

    def __init__(
        self,
        lista=None,
        imagens=None,
        ligacoes=None,
        faixa=None,
        politica=None,
        aviso="",
    ):
        self.aviso = aviso
        self.lista = lista or ListaDaSecao()
        self.imagens = imagens or PrimeiraImagem()
        self.ligacoes = ligacoes or LigacoesDaPagina()
        self.faixa = faixa or FaixaDePaginas()
        self.politica = politica or PoliticaDeHtml.from_settings()

    def montar(self, secao, usuario, numero=None, endereco=""):
        numero = numero or NumeroDaPagina()
        paginador = Paginator(self.lista.da(secao, usuario), self.POR_PAGINA)
        try:
            pagina = paginador.page(numero.valor)
        except EmptyPage as erro:
            raise PaginaInexistente(numero.valor) from erro
        return ListagemPronta(
            titulo=secao.titulo,
            descricao=secao.descricao,
            cartoes=self.cartoes(list(pagina.object_list), usuario),
            paginacao=ElosDaPaginacao(
                atual=pagina.number,
                total=paginador.num_pages,
                numeros=self.faixa.numeros(pagina.number, paginador.num_pages),
            ),
            subsecoes=self.subsecoes(secao, usuario),
            endereco=endereco,
            aviso=self.aviso,
        )

    def cartoes(self, noticias, usuario):
        """Quatro consultas para a página inteira, e mais duas só quando alguma
        notícia não tem bloco de imagem."""
        ids = [noticia.pk for noticia in noticias]
        if not ids:
            return ()
        enderecos = dict(
            Caminho.objects.filter(canonico=True, pagina_id__in=ids).values_list(
                "pagina_id", "endereco"
            )
        )
        imagens = self.imagens.de(ids, self.LARGURA_DA_IMAGEM)
        parlamentares = self.ligacoes.parlamentares_de(ids, usuario)
        return tuple(
            CartaoDeNoticia(
                titulo=noticia.titulo,
                url=f"/{enderecos[noticia.pk]}",
                publicada_em=noticia.inicio,
                descricao=self.politica.texto(noticia.descricao),
                imagem=imagens.get(noticia.pk, ""),
                restrita=noticia.visibilidade != Visibilidade.PUBLICA,
                parlamentares=parlamentares.get(noticia.pk, ()),
            )
            for noticia in noticias
            if noticia.pk in enderecos
        )

    def subsecoes(self, secao, usuario):
        """As seções logo abaixo que o usuário lê, na ordem delas (CMS-LIS-024)."""
        abaixo = Secao.service.visiveis(usuario, Secao.objects.filter(pai=secao))
        return tuple(
            SecaoAbaixo(rotulo=rotulo or titulo, url=f"/{endereco}")
            for rotulo, titulo, endereco in Caminho.objects.filter(
                canonico=True, secao__in=abaixo
            )
            .order_by("secao__ordem", "secao_id")
            .values_list("secao__rotulo", "secao__titulo", "endereco")
        )
