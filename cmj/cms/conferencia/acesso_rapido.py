"""Conferência do bloco de Acesso Rápido (docs/specs/cms/acesso-rapido.md, CMS-ARS-030 e
031).

- ``AcessoRapidoDoPortalAtual`` (Adapter): os grupos e os cartões da capa atual, pela
  mesma função que ela usa, com o endereço da classe trocado pelo destino dela.
- ``BlocoNaTela`` (Strategy): os grupos e os cartões de uma resposta, pelos seletores da
  capa atual ou do bloco do v8.
- ``ConferidorDeAcessoRapido``: compara os dados e as telas, para o anônimo.

Não grava nada.
"""

from bs4 import BeautifulSoup
from django.contrib.auth.models import AnonymousUser

from cmj.cms.conferencia.transparencia import EnderecoNoCms
from cmj.cms.services.s_acesso_rapido import MontadorDoAcessoRapido
from cmj.core.templatetags.menus import app_pntp_content


class AcessoRapidoDoPortalAtual:
    """A árvore que a capa atual lê, pedida pelo endereço, como ela pede: os filhos da
    raiz são os grupos, e os filhos de cada grupo, os cartões."""

    ENDERECO = "acesso-rapido"

    def __init__(self, montador=None, enderecos=None):
        self.montador = montador or app_pntp_content
        self.enderecos = enderecos or EnderecoNoCms()

    def grupos(self):
        dados = self.montador(self.ENDERECO, "")
        if not dados:
            return []
        itens = dados["items"]
        grupos = []
        for grupo_id in dados["root"]["childs"]:
            grupo = itens[grupo_id]
            grupos.append(
                (
                    " ".join(grupo["titulo"].split()),
                    [
                        (
                            " ".join(itens[cartao]["titulo"].split()),
                            self.enderecos.da_classe(itens[cartao]["slug"].strip("/")),
                        )
                        for cartao in grupo["childs"]
                        if cartao in itens
                    ],
                )
            )
        return grupos


class BlocoNaTela:
    """Rótulo de cada grupo e, nele, rótulo e endereço de cada cartão, na ordem."""

    def __init__(self, grupos, titulo, cartoes, enderecos=None):
        self.seletor_dos_grupos = grupos
        self.seletor_do_titulo = titulo
        self.seletor_dos_cartoes = cartoes
        self.enderecos = enderecos

    @classmethod
    def da_capa_atual(cls):
        """A capa atual põe os títulos nas abas e os cartões nos painéis, na mesma
        ordem; o link do cartão é o endereço da classe."""
        return cls(
            "#servicosTabContent .tab-pane",
            "#servicosTabs .nav-link",
            ".link-servico",
            EnderecoNoCms(),
        )

    @classmethod
    def do_v8(cls):
        return cls(
            "[data-cms=grupo-de-acesso]",
            "[data-cms=grupo-de-acesso] > :is(h2, h3, h4)",
            "[data-cms=cartao-de-acesso] > a",
        )

    def extrair(self, html):
        sopa = BeautifulSoup(html, "html.parser")
        titulos = [
            " ".join(no.get_text(" ").split())
            for no in sopa.select(self.seletor_do_titulo)
        ]
        grupos = []
        for titulo, grupo in zip(titulos, sopa.select(self.seletor_dos_grupos)):
            grupos.append(
                (
                    titulo,
                    [
                        (" ".join(link.get_text(" ").split()), self._endereco(link))
                        for link in grupo.select(self.seletor_dos_cartoes)
                    ],
                )
            )
        return grupos

    def _endereco(self, link):
        href = link.get("href", "")
        if self.enderecos is None:
            return href
        return self.enderecos.da_classe(href.strip("/"))


class ConferidorDeAcessoRapido:
    CAMADA = "acesso-rapido"
    CAPA = ""
    PAGINA_DO_BLOCO = "acesso-rapido"

    def __init__(self, coletor, atual=None, montador=None, telas=None):
        self.coletor = coletor
        self.atual = atual or AcessoRapidoDoPortalAtual()
        self.montador = montador or MontadorDoAcessoRapido()
        self.telas = telas or (BlocoNaTela.da_capa_atual(), BlocoNaTela.do_v8())

    def comparar(self, resultado):
        self._dados(resultado)
        self._telas(resultado)

    def _dados(self, resultado):
        """Os grupos e os cartões do cms, lado a lado com a árvore da capa atual."""
        do_cms = [
            (grupo.rotulo, [(cartao.rotulo, cartao.url) for cartao in grupo.cartoes])
            for grupo in self.montador.montar(AnonymousUser()).grupos
        ]
        do_atual = self.atual.grupos()
        resultado.contar(
            "acesso_rapido_cartoes_no_cms", sum(len(c) for _g, c in do_cms)
        )
        self._diferir(resultado, "dados", do_atual, do_cms)

    def _telas(self, resultado):
        """O bloco da capa atual, sem o cookie, e o do v8, na página dele."""
        atual = self.coletor.pedir(self.CAPA, v8=False)
        v8 = self.coletor.pedir(self.PAGINA_DO_BLOCO, v8=True)
        if atual.status_code != 200 or v8.status_code != 200:
            resultado.diferir(
                self.CAMADA,
                self.PAGINA_DO_BLOCO,
                "codigo",
                f"{atual.status_code} e {v8.status_code}",
            )
            return
        capa, tela = (
            bloco.extrair(r.text) for bloco, r in zip(self.telas, (atual, v8))
        )
        resultado.contar(
            "acesso_rapido_cartoes_na_capa_atual", sum(len(c) for _g, c in capa)
        )
        self._diferir(resultado, "tela", capa, tela)

    def _diferir(self, resultado, campo, do_atual, do_cms):
        if do_atual == do_cms:
            return
        resultado.diferir(
            self.CAMADA, self.PAGINA_DO_BLOCO, campo, self._detalhe(do_atual, do_cms)
        )

    def _detalhe(self, do_atual, do_cms):
        if [g for g, _c in do_atual] != [g for g, _c in do_cms]:
            return f"grupos {[g for g, _c in do_atual]} e {[g for g, _c in do_cms]}"
        for (grupo, atual), (_g, cms) in zip(do_atual, do_cms):
            if atual != cms:
                for posicao, par in enumerate(zip(atual, cms), start=1):
                    if par[0] != par[1]:
                        return f"{grupo}, cartão {posicao}: {par[0]} e {par[1]}"
                return f"{grupo}: {len(atual)} e {len(cms)} cartões"
        return ""
