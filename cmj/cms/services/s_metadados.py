"""Metadados das telas do cms: descrição, canônico, Open Graph e robots
(docs/specs/cms/apelidos-erros.md, CMS-APE-020 a 024 e 053).

- ``ValoresDoPortal`` (Registry): os valores fixos do portal, num lugar só.
- ``EnderecoBase`` (Value Object): o endereço base do portal, lido da configuração, nunca
  do cabeçalho ``Host``.
- ``MetadadosDaTela`` (Value Object): o que o parcial escreve, já pronto.
- ``MontadorDeMetadados`` (Builder): monta os metadados de uma página ou de uma seção, a
  partir do que a tela já montou, com consultas fixas.

Nada aqui recebe a requisição.
"""

from dataclasses import dataclass

from django.conf import settings
from django.templatetags.static import static

from cmj.cms.models import Pagina
from cmj.cms.services.s_apelidos import LeituraPublica
from cmj.cms.services.s_html import PoliticaDeHtml
from cmj.cms.services.s_noticia import PrimeiraImagem


class ValoresDoPortal:
    """Os valores fixos que o portal atual já publica nas metatags."""

    SITE = "Portal da Câmara Municipal de Jataí - Goiás"
    IDIOMA = "pt_BR"
    CONTA = "@cmjatai"
    # a imagem de rede social do portal atual, nos assets do v8 (D6)
    IMAGEM_PADRAO = "v8/imgs/redesocial/logo_cmj_redesocial.jpg"
    # o título e a descrição que a capa atual publica (capa-destaques.md, CMS-CAP-037)
    TITULO_DA_CAPA = "Portal CMJ - Câmara Municipal de Jataí"
    DESCRICAO_DA_CAPA = (
        "Portal CMJ - Fonte de informações a respeito dos atos do poder legislativo do "
        "município de Jataí, na microrregião Sudoeste do Estado de Goiás."
    )

    def imagem_padrao(self):
        return static(self.IMAGEM_PADRAO)


@dataclass(frozen=True)
class EnderecoBase:
    url: str

    @classmethod
    def from_settings(cls):
        return cls(str(getattr(settings, "BASE_URL", "") or "").rstrip("/"))

    def absoluto(self, caminho):
        """O endereço completo de um caminho do portal; o que já é completo fica."""
        if not caminho or caminho.startswith(("http://", "https://")):
            return caminho
        return f"{self.url}/{caminho.lstrip('/')}"


@dataclass(frozen=True)
class MetadadosDaTela:
    """``publico`` falso: a tela emite ``noindex`` e não emite Open Graph nem imagem
    (CMS-APE-023)."""

    titulo: str
    canonico: str
    descricao: str = ""
    tipo: str = "website"
    imagem: str = ""
    publico: bool = True
    site: str = ValoresDoPortal.SITE
    idioma: str = ValoresDoPortal.IDIOMA
    conta: str = ValoresDoPortal.CONTA

    ROBOTS_DO_RESTRITO = "noindex, nofollow"

    @property
    def robots(self):
        return "" if self.publico else self.ROBOTS_DO_RESTRITO


class MontadorDeMetadados:
    """A descrição é o resumo da página, ou a descrição da seção em texto puro, no
    tamanho do resumo; a imagem é a que representa a página na lista, na largura 1024,
    ou a padrão do portal; o canônico é o endereço base com o caminho canônico, sem
    consulta, menos o número da página da lista (CMS-APE-020 a 022)."""

    TIPOS_DE_ARTIGO = frozenset(
        {Pagina.Tipo.NOTICIA, Pagina.Tipo.VIDEO, Pagina.Tipo.AUDIO}
    )
    LARGURA_DA_IMAGEM = 1024
    TAMANHO_DA_DESCRICAO = 300
    PARAMETRO_DA_PAGINA = "page"

    def __init__(
        self, base=None, valores=None, imagens=None, leitura=None, politica=None
    ):
        self.base = base or EnderecoBase.from_settings()
        self.valores = valores or ValoresDoPortal()
        self.imagens = imagens or PrimeiraImagem()
        self.leitura = leitura or LeituraPublica()
        self.politica = politica or PoliticaDeHtml.from_settings()

    def da_pagina(self, pagina, pronta, endereco):
        publico = self.leitura.da_pagina(pagina)
        imagem = ""
        if publico:
            imagem = (
                self.imagens.de([pagina.pk], self.LARGURA_DA_IMAGEM).get(pagina.pk)
                or self.valores.imagem_padrao()
            )
        return MetadadosDaTela(
            titulo=pronta.titulo,
            canonico=self.base.absoluto(endereco),
            descricao=self._texto(pronta.resumo),
            tipo="article" if pagina.tipo in self.TIPOS_DE_ARTIGO else "website",
            imagem=self.base.absoluto(imagem),
            publico=publico,
        )

    def da_secao(self, secao, endereco, numero=1, descricao=None):
        publico = self.leitura.da_secao(secao)
        sufixo = f"?{self.PARAMETRO_DA_PAGINA}={numero}" if numero > 1 else ""
        return MetadadosDaTela(
            titulo=secao.titulo,
            canonico=f"{self.base.absoluto(endereco)}{sufixo}",
            descricao=self._texto(secao.descricao if descricao is None else descricao),
            imagem=(
                self.base.absoluto(self.valores.imagem_padrao()) if publico else ""
            ),
            publico=publico,
        )

    def da_capa(self):
        """Os valores da capa de hoje, no canônico do endereço base
        (docs/specs/cms/capa-destaques.md, CMS-CAP-037)."""
        return MetadadosDaTela(
            titulo=self.valores.TITULO_DA_CAPA,
            canonico=self.base.absoluto("/"),
            descricao=self.valores.DESCRICAO_DA_CAPA,
            imagem=self.base.absoluto(self.valores.imagem_padrao()),
        )

    def do_album_do_acervo(self, album, endereco):
        """O acervo é tela interna: nunca é público para os buscadores
        (docs/specs/cms/acervo.md)."""
        return MetadadosDaTela(
            titulo=album.titulo,
            canonico=self.base.absoluto(endereco),
            descricao=self._texto(getattr(album, "descricao", "")),
            publico=False,
        )

    def _texto(self, valor):
        return " ".join(self.politica.texto(valor or "").split())[
            : self.TAMANHO_DA_DESCRICAO
        ]
