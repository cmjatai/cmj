"""A tela das seções de Transparência (docs/specs/cms/transparencia.md).

A Transparência, os Serviços, o Acesso Rápido, o Institucional e as categorias deles são
seções de apresentação Transparência. A árvore de cada tela vem da navegação pronta do
usuário: nada aqui consulta a navegação por outro caminho.

- ``TextoDaBusca`` (Value Object): o parâmetro ``search`` já conferido e as palavras dele.
- ``CartaoDaTransparencia``, ``GrupoDaTransparencia``, ``CategoriaDoMenu``,
  ``ResultadoDaBusca`` e ``TransparenciaPronta`` (Value Objects): os dados prontos para o
  template.
- ``RaizDaTransparencia`` (Strategy): acha, na navegação pronta, a raiz da tela de uma
  seção.
- ``ItemComAsPalavras`` (Specification): diz se um item final tem todas as palavras.
- ``ConteudoEmArvore`` (Strategy) e ``ConteudosDaTransparencia`` (Registry): o conteúdo
  principal da tela, por navegação.
- ``MontadorDaTransparencia`` (Builder): junta o menu, o conteúdo e a busca.

Nada aqui recebe a requisição.
"""

from dataclasses import dataclass

from cmj.cms.services.s_html import PoliticaDeHtml
from cmj.cms.services.s_navegacao import ATALHO, MontadorDeNavegacao
from cmj.mixins import BuscaTextual
from cmj.v8.services.s_fontawesome import IconesFontAwesome


@dataclass(frozen=True)
class TextoDaBusca:
    """O texto buscado, conferido antes de qualquer uso: até ``MAIOR_TAMANHO``
    caracteres, sem caractere de controle e sem espaço nas pontas. As palavras vêm sem
    acento e em maiúsculas (CMS-TRA-033). Nenhum texto é recusado."""

    texto: str = ""
    palavras: tuple = ()

    MAIOR_TAMANHO = 100

    @classmethod
    def de(cls, valor, busca=None):
        busca = busca or BuscaTextual()
        texto = "".join(
            letra if letra.isprintable() else " " for letra in str(valor or "")
        )
        texto = texto.strip()[: cls.MAIOR_TAMANHO].strip()
        return cls(
            texto=texto,
            palavras=tuple(palavra.upper() for palavra in busca.palavras(texto)),
        )

    @property
    def vazia(self):
        return not self.palavras


@dataclass(frozen=True)
class CartaoDaTransparencia:
    rotulo: str
    url: str = ""
    externo: bool = False
    codigo: str = ""
    subtitulo: str = ""
    descricao: str = ""
    # a categoria do item, só no resultado da busca
    categoria: str = ""
    # o ícone do atalho, já resolvido (docs/specs/v8/fontawesome.md, V8-FA-010)
    icone: object = None


@dataclass(frozen=True)
class GrupoDaTransparencia:
    """Os itens finais de uma categoria. O grupo dos itens logo abaixo da raiz não tem
    título."""

    cartoes: tuple
    titulo: str = ""
    url: str = ""
    externo: bool = False


@dataclass(frozen=True)
class CategoriaDoMenu:
    rotulo: str
    url: str = ""
    externo: bool = False
    atual: bool = False
    filhas: tuple = ()


@dataclass(frozen=True)
class ResultadoDaBusca:
    texto: str
    cartoes: tuple = ()

    @property
    def total(self):
        return len(self.cartoes)


@dataclass(frozen=True)
class TransparenciaPronta:
    """``conteudo`` é o que o conteúdo principal da tela montou, e ``parcial``, o
    template que o lê; o padrão são os grupos da árvore (CMS-TRA-017)."""

    titulo: str
    menu: tuple = ()
    conteudo: object = ()
    parcial: str = ""
    busca: ResultadoDaBusca = None
    texto_buscado: str = ""
    endereco: str = ""

    @property
    def vazia(self):
        return not self.conteudo


@dataclass(frozen=True)
class RaizDaTela:
    """De onde vem a árvore da tela: a navegação e, fora da raiz dela, o item."""

    navegacao: object
    item: object = None

    @property
    def na_raiz(self):
        return self.item is None

    @property
    def itens(self):
        return self.navegacao.itens if self.item is None else self.item.filhos


class RaizDaTransparencia:
    """Se a seção é a raiz de uma navegação, a árvore é a navegação inteira. Se não é,
    vale o primeiro item que aponta a seção e tem itens abaixo, procurado fora do menu
    geral, na ordem das navegações e da árvore (CMS-TRA-010)."""

    FORA = frozenset({"menu"})

    def de(self, secao_id, prontas):
        navegacoes = [
            navegacao for chave, navegacao in prontas.items() if chave not in self.FORA
        ]
        for navegacao in navegacoes:
            if navegacao.raiz is not None and navegacao.raiz.secao_id == secao_id:
                return RaizDaTela(navegacao)
        for navegacao in navegacoes:
            for item in navegacao.todos():
                if item.secao_id == secao_id and item.filhos:
                    return RaizDaTela(navegacao, item)
        return None


class ItemComAsPalavras:
    """O item final tem todas as palavras no rótulo, no subtítulo, na descrição sem
    marcação ou no código de transparência, sem acento e sem diferença de maiúsculas
    (CMS-TRA-031). A comparação é em memória: o texto buscado nunca vai ao banco."""

    def __init__(self, politica=None, busca=None):
        self.politica = politica or PoliticaDeHtml.from_settings()
        self.busca = busca or BuscaTextual()

    def atende(self, item, palavras):
        campos = " ".join(
            (
                item.rotulo,
                self.politica.texto(item.subtitulo),
                self.politica.texto(item.descricao),
                item.codigo_de_transparencia,
            )
        )
        normalizado = " ".join(self.busca.palavras(campos)).upper()
        return all(palavra in normalizado for palavra in palavras)


class ConteudoEmArvore:
    """O conteúdo padrão: os itens finais agrupados pela categoria mais próxima, com os
    que estão logo abaixo da raiz primeiro, sem título (CMS-TRA-012 e 013)."""

    PARCIAL = "v8/partials/cms/transparencia_grupos.html"

    def de(self, raiz, cartao):
        return self.grupos(raiz.itens, cartao)

    def grupos(self, itens, cartao):
        soltos = tuple(cartao(item) for item in itens if self.final(item))
        grupos = [GrupoDaTransparencia(soltos)] if soltos else []
        for categoria in self.categorias(itens):
            cartoes = tuple(
                cartao(item) for item in categoria.filhos if self.final(item)
            )
            if cartoes:
                grupos.append(
                    GrupoDaTransparencia(
                        cartoes,
                        titulo=categoria.rotulo,
                        url=categoria.url,
                        externo=categoria.externo,
                    )
                )
        return tuple(grupos)

    def categorias(self, itens):
        """As categorias na ordem da árvore, as de dentro logo depois da de fora."""
        for item in itens:
            if item.filhos:
                yield item
                yield from self.categorias(item.filhos)

    def final(self, item):
        return item.tipo == ATALHO and not item.filhos


class ConteudosDaTransparencia:
    """O conteúdo principal da tela da raiz de cada navegação. O padrão é a árvore; uma
    parte pode registrar outro para a raiz de uma navegação, como a D17 faz com o
    Acesso Rápido (CMS-TRA-017). O conteúdo tem ``PARCIAL`` e ``de(raiz, cartao)``, que
    devolve o que o parcial lê, falso quando não há nada a mostrar."""

    def __init__(self, padrao=None, por_raiz=None):
        self.padrao = padrao or ConteudoEmArvore()
        self.por_raiz = dict(por_raiz or {})

    def registrar(self, chave, conteudo):
        self.por_raiz[chave] = conteudo
        return self

    def da(self, raiz):
        if raiz.na_raiz:
            return self.por_raiz.get(raiz.navegacao.chave, self.padrao)
        return self.padrao


class MontadorDaTransparencia:
    """Monta a tela de uma seção de Transparência para um usuário, com o número fixo de
    consultas da navegação pronta, com ou sem busca (CMS-TRA-065)."""

    AVISO = "Não há itens nesta seção."

    def __init__(
        self, navegacao=None, raiz=None, palavras=None, conteudos=None, icones=None
    ):
        self.navegacao = navegacao or MontadorDeNavegacao()
        self.raiz = raiz or RaizDaTransparencia()
        self.palavras = palavras or ItemComAsPalavras()
        self.conteudos = conteudos or ConteudosDaTransparencia()
        self.icones = icones or IconesFontAwesome()

    def montar(self, secao, usuario, busca=None, endereco=""):
        busca = busca or TextoDaBusca()
        raiz = self.raiz.de(secao.pk, self.navegacao.prontas(usuario))
        if raiz is None:
            return TransparenciaPronta(
                titulo=secao.titulo, texto_buscado=busca.texto, endereco=endereco
            )
        conteudo = self.conteudos.da(raiz)
        return TransparenciaPronta(
            titulo=secao.titulo,
            menu=self.menu(raiz),
            conteudo=conteudo.de(raiz, self.cartao),
            parcial=conteudo.PARCIAL,
            busca=None if busca.vazia else self.buscar(raiz, busca),
            texto_buscado=busca.texto,
            endereco=endereco,
        )

    def menu(self, raiz):
        """A raiz e as categorias da navegação, aninhadas; a da tela atual marcada
        (CMS-TRA-014)."""
        navegacao = raiz.navegacao
        categorias = self._categorias(navegacao.itens, raiz.item)
        if navegacao.raiz is None:
            return categorias
        return (
            CategoriaDoMenu(
                rotulo=navegacao.raiz.rotulo,
                url=navegacao.raiz.url,
                externo=navegacao.raiz.externo,
                atual=raiz.na_raiz,
                filhas=categorias,
            ),
        )

    def _categorias(self, itens, atual):
        return tuple(
            CategoriaDoMenu(
                rotulo=item.rotulo,
                url=item.url,
                externo=item.externo,
                atual=atual is not None and item.id == atual.id,
                filhas=self._categorias(item.filhos, atual),
            )
            for item in itens
            if item.filhos
        )

    def buscar(self, raiz, busca):
        """Os itens finais da árvore da tela que têm as palavras, na ordem da árvore,
        cada um com a sua categoria; o atalho que está em duas sai uma vez só
        (CMS-TRA-031 e 032)."""
        cartoes, vistos = [], set()
        for item, categoria in self._finais(raiz.itens, None):
            chave = item.atalho_id or ("item", item.id)
            if chave in vistos or not self.palavras.atende(item, busca.palavras):
                continue
            vistos.add(chave)
            cartoes.append(
                self.cartao(item, categoria.rotulo if categoria is not None else "")
            )
        return ResultadoDaBusca(texto=busca.texto, cartoes=tuple(cartoes))

    def _finais(self, itens, categoria):
        for item in itens:
            if item.filhos:
                yield from self._finais(item.filhos, item)
            elif item.tipo == ATALHO:
                yield item, categoria

    def cartao(self, item, categoria=""):
        """O ícone do atalho, do Font Awesome, vem resolvido (CMS-TRA-020; D7, revista
        com docs/specs/v8/fontawesome.md)."""
        return CartaoDaTransparencia(
            rotulo=item.rotulo,
            url=item.url,
            externo=item.externo,
            codigo=item.codigo_de_transparencia,
            subtitulo=item.subtitulo,
            descricao=item.descricao,
            categoria=categoria,
            icone=self.icones.icone(item.icone),
        )
