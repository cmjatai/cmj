"""O menu do site: a navegação ``menu`` como fonte do menu principal do v8
(docs/specs/cms/menu-do-site.md).

- ``GrupoDeLeitura`` (Strategy): a parte da chave de cache do menu, com a geração do
  conteúdo e o grupo de leitura do usuário.
- ``FonteDoMenuDoSite`` (Adapter): da navegação pronta para os itens do menu do v8. É a
  fonte que o cms registra na porta de menu do v8.

Nada aqui recebe a requisição.
"""

from django.apps import apps

from cmj.cms.services.s_acesso import RepositorioDeAcesso
from cmj.cms.services.s_acesso_informacao import PainelDoAcessoAInformacao
from cmj.cms.services.s_migrador import GeracaoDoConteudo
from cmj.cms.services.s_navegacao import (
    ATALHO,
    CABECALHO,
    GRUPO,
    SEPARADOR,
    MontadorDeNavegacao,
)
from cmj.v8.services.s_menu import FonteDeMenuPadrao
from cmj.v8.services.s_menu_item import ItemMenu


class GrupoDeLeitura:
    """Quem lê o mesmo conteúdo divide a entrada do cache: o público, os leitores de
    restritos, e cada usuário que tem regra de acesso, sozinho (CMS-MEN-020 e 021)."""

    PUBLICO = "p"
    RESTRITOS = "r"

    def __init__(self, acesso=None, geracao=None):
        self.acesso = acesso or RepositorioDeAcesso()
        self._geracao = geracao

    @property
    def geracao(self):
        if self._geracao is None:
            self._geracao = GeracaoDoConteudo.from_settings()
        return self._geracao

    def de(self, usuario):
        leitor = self.acesso.leitor(usuario)
        if leitor.de_restritos:
            return self.RESTRITOS
        if leitor.autenticado and not self.acesso.mapa(leitor).vazio:
            return f"u{usuario.pk}"
        return self.PUBLICO

    def chave(self, usuario):
        return f"{self.geracao.atual()}:{self.de(usuario)}"


class FonteDoMenuDoSite:
    """Entrega ao v8 o "Início" e, depois dele, os itens da navegação ``menu`` que o
    usuário lê, na ordem dela (CMS-MEN-002 e 010 a 015)."""

    NAVEGACAO = "menu"
    PREFIXO = "nav-"
    SUFIXO_DE_GRUPO = "-grupo"

    def __init__(self, montador=None, grupo=None, fixos=None, painel=None):
        self.montador = montador or MontadorDeNavegacao()
        self.grupo = grupo or GrupoDeLeitura()
        self.fixos = FonteDeMenuPadrao() if fixos is None else fixos
        self._painel = painel

    @classmethod
    def from_settings(cls):
        return cls()

    def itens(self, usuario):
        navegacao = self.montador.montar(self.NAVEGACAO, usuario)
        return (
            *self.fixos.itens(usuario),
            *self._convertidos(navegacao.itens, na_raiz=True),
        )

    def chave(self, usuario):
        return self.grupo.chave(usuario)

    def painel(self, usuario):
        """O painel de Acesso à Informação da faixa da marca
        (docs/specs/cms/acesso-informacao.md, CMS-AIN-030)."""
        if self._painel is None:
            self._painel = PainelDoAcessoAInformacao(montador=self.montador)
        return self._painel.montar(usuario)

    ROTULO_DO_ACERVO = "Banco de Imagens"

    def do_usuario(self, usuario):
        """O item do acervo de imagens no menu do usuário, só para quem o consulta e
        lê a entrada dele (docs/specs/cms/acervo.md, CMS-ACV-013)."""
        from cmj.cms.services.s_acervo import EntradaDoAcervo

        endereco = EntradaDoAcervo().endereco(usuario)
        if not endereco:
            return ()
        return (
            ItemMenu("acervo", self.ROTULO_DO_ACERVO, f"/{endereco}", icone="pasta"),
        )

    def ativo(self, ancora):
        """O ``id`` do item do menu de um item de navegação; ``None`` quando a âncora
        é de outra navegação, para não multiplicar as entradas do cache."""
        if ancora is None:
            return None
        do_menu = (
            apps.get_model("cms", "ItemDeNavegacao")
            ._base_manager.filter(pk=ancora, navegacao__chave=self.NAVEGACAO)
            .exists()
        )
        return self._id(ancora) if do_menu else None

    def _id(self, item_id):
        return f"{self.PREFIXO}{item_id}"

    def _convertidos(self, itens, na_raiz=False):
        convertidos = []
        for item in itens:
            convertido = self._item(item, na_raiz)
            if convertido is not None:
                convertidos.append(convertido)
        return tuple(convertidos)

    def _item(self, item, na_raiz):
        if item.tipo == SEPARADOR:
            # título e linha só fazem sentido dentro de um grupo
            return None if na_raiz else ItemMenu(self._id(item.id), "", tipo=SEPARADOR)
        if item.tipo == CABECALHO:
            if na_raiz:
                return None
            return ItemMenu(self._id(item.id), item.rotulo, tipo=CABECALHO)
        filhos = self._convertidos(item.filhos)
        if item.tipo == GRUPO:
            if not filhos:
                return None
            return ItemMenu(self._id(item.id), item.rotulo, filhos=filhos)
        if item.tipo != ATALHO:
            return None
        proprio = (
            ItemMenu(self._id(item.id), item.rotulo, url=item.url, externo=item.externo)
            if item.url
            else None
        )
        if not filhos:
            return proprio
        # o atalho com itens abaixo vira grupo, e o endereço dele, o primeiro link
        return ItemMenu(
            f"{self._id(item.id)}{self.SUFIXO_DE_GRUPO}",
            item.rotulo,
            filhos=((proprio, *filhos) if proprio else filhos),
        )
