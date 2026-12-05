"""O mapa do site, derivado das navegações (docs/specs/cms/mapa-do-site.md).

- ``ItemDoMapa``, ``BlocoDoMapa`` e ``MapaPronto`` (Value Objects): os dados já prontos
  para o template.
- ``MontadorDoMapa`` (Builder): junta as navegações que o usuário lê. A base é o menu
  geral; a navegação cuja raiz um item aponta fica pendurada nele; a que sobra entra
  como bloco a mais, se trouxer link que o mapa ainda não tem.

Nada aqui recebe a requisição.
"""

from dataclasses import dataclass

from cmj.cms.services.s_navegacao import (
    ATALHO,
    CABECALHO,
    GRUPO,
    SEPARADOR,
    MontadorDeNavegacao,
)


@dataclass(frozen=True)
class ItemDoMapa:
    """Um link, um título sem link (grupo) ou um subtítulo (cabeçalho), com os itens
    de baixo."""

    rotulo: str
    url: str = ""
    externo: bool = False
    subtitulo: bool = False
    filhos: tuple = ()

    def urls(self):
        if self.url:
            yield self.url
        for filho in self.filhos:
            yield from filho.urls()


@dataclass(frozen=True)
class BlocoDoMapa:
    titulo: str
    url: str = ""
    externo: bool = False
    itens: tuple = ()

    def urls(self):
        if self.url:
            yield self.url
        for item in self.itens:
            yield from item.urls()


@dataclass(frozen=True)
class MapaPronto:
    blocos: tuple = ()

    def urls(self):
        for bloco in self.blocos:
            yield from bloco.urls()


class MontadorDoMapa:
    """Monta o mapa para um usuário, sem marcação própria: só o que as navegações já
    entregam a ele (CMS-MAP-001 a 005). Não consulta o banco além do que o montador de
    navegação consulta."""

    BASE = "menu"
    # o painel de Acesso à Informação repete a Transparência: não vira bloco
    # (docs/specs/cms/acesso-informacao.md, CMS-AIN-004)
    FORA = frozenset({"acesso-a-informacao"})

    def __init__(self, montador=None):
        self.montador = montador or MontadorDeNavegacao()

    def montar(self, usuario):
        prontas = {
            chave: navegacao
            for chave, navegacao in self.montador.prontas(usuario).items()
            if chave not in self.FORA
        }
        # a navegação que tem raiz com endereço pode ser pendurada no item que a aponta
        raizes = {
            navegacao.raiz.url: navegacao
            for chave, navegacao in prontas.items()
            if chave != self.BASE and navegacao.raiz and navegacao.raiz.url
        }
        penduradas = set()
        blocos = []
        base = prontas.get(self.BASE)
        for item in base.itens if base else ():
            bloco = self._bloco(item, raizes, penduradas)
            if bloco is not None:
                blocos.append(bloco)
        no_mapa = {url for bloco in blocos for url in bloco.urls()}
        for chave, navegacao in prontas.items():
            if chave == self.BASE or chave in penduradas:
                continue
            links = {item.url for item in navegacao.todos() if item.url}
            if not links or links <= no_mapa:
                # nada a acrescentar: os links dela já estão todos no mapa
                continue
            raiz = navegacao.raiz
            bloco = BlocoDoMapa(
                titulo=navegacao.titulo,
                url=raiz.url if raiz else "",
                externo=bool(raiz and raiz.externo),
                itens=self._itens(navegacao.itens, {}, penduradas),
            )
            blocos.append(bloco)
            no_mapa |= set(bloco.urls())
        return MapaPronto(tuple(blocos))

    def _bloco(self, item, raizes, penduradas):
        if item.tipo in (SEPARADOR, CABECALHO):
            return None
        itens = self._abaixo(item, raizes, penduradas)
        if item.tipo == GRUPO and not itens:
            return None
        if item.tipo == ATALHO and not item.url and not itens:
            return None
        return BlocoDoMapa(
            titulo=item.rotulo, url=item.url, externo=item.externo, itens=itens
        )

    def _abaixo(self, item, raizes, penduradas):
        """Os itens de baixo e, se o item aponta a raiz de outra navegação ainda não
        pendurada, os itens dela."""
        itens = self._itens(item.filhos, raizes, penduradas)
        pendurada = raizes.get(item.url) if item.tipo == ATALHO and item.url else None
        if pendurada is not None and pendurada.chave not in penduradas:
            penduradas.add(pendurada.chave)
            itens += self._itens(pendurada.itens, raizes, penduradas)
        return itens

    def _itens(self, itens, raizes, penduradas):
        prontos = []
        for item in itens:
            if item.tipo == SEPARADOR:
                continue
            if item.tipo == CABECALHO:
                prontos.append(ItemDoMapa(rotulo=item.rotulo, subtitulo=True))
                continue
            filhos = self._abaixo(item, raizes, penduradas)
            if item.tipo == GRUPO and not filhos:
                continue
            if item.tipo == ATALHO and not item.url and not filhos:
                continue
            prontos.append(
                ItemDoMapa(
                    rotulo=item.rotulo,
                    url=item.url if item.tipo == ATALHO else "",
                    externo=item.externo,
                    filhos=filhos,
                )
            )
        return tuple(prontos)
