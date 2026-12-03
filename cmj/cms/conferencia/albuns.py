"""Conferência da lista de álbuns (docs/specs/cms/albuns.md).

- ``LinksDeAlbum`` (Strategy): os endereços dos álbuns de uma resposta, na ordem.
- ``ConferidorDeAlbuns``: lê a lista inteira no portal atual e no v8 e compara a
  sequência dos álbuns. No portal atual o link é o endereço da
  parte de galeria; no v8, o da página que a contém, com a âncora do bloco.

Não grava nada.
"""

from bs4 import BeautifulSoup

from cmj.cms.migrador.transformacao import Acertos
from cmj.cms.models import Caminho, Divergencia, Secao
from cmj.cms.services.s_albuns import AlbunsQueOUsuarioLe
from cmj.sigad.models import Documento


class LinksDeAlbum:
    def __init__(self, seletor):
        self.seletor = seletor

    @classmethod
    def do_portal_atual(cls):
        return cls(".album-item-list .show-contexto > a[href]")

    @classmethod
    def do_v8(cls):
        return cls("[data-cms=cartao-de-album] h2 a[href]")

    def extrair(self, html):
        sopa = BeautifulSoup(html, "html.parser")
        return [a["href"].split("#")[0] for a in sopa.select(self.seletor)]


class ConferidorDeAlbuns:
    """Lê a lista inteira dos dois portais, página a página, e compara a sequência das
    páginas que têm galeria. A galeria sem imagem aparece só no portal atual, e isso é
    esperado: o migrador a registra como divergência."""

    CAMADA = "albuns"
    TETO_DE_PAGINAS = 200
    VAZIA = ("CMS-ALB-020", "galeria sem imagem: não é álbum no cms")
    SOB_RESTRITA = (
        "CMS-MIG-061",
        "página pública sob seção restrita: o portal atual a lista, o cms não",
    )

    def __init__(self, coletor, albuns=None, acertos=None):
        self.coletor = coletor
        self.albuns = albuns or AlbunsQueOUsuarioLe()
        self.acertos = acertos or Acertos()
        self.atual = LinksDeAlbum.do_portal_atual()
        self.v8 = LinksDeAlbum.do_v8()

    def enderecos(self):
        publicas = Secao.service.visiveis(
            None, Secao.objects.filter(apresentacao=Secao.Apresentacao.GALERIAS)
        )
        return (
            Caminho.objects.filter(canonico=True, secao__in=publicas)
            .order_by("endereco")
            .values_list("endereco", flat=True)
        )

    def comparar(self, resultado):
        from cmj.cms.conferencia.conferencia import DiferencaEsperada

        vazias = set(
            Divergencia.objects.filter(tipo="galeria_vazia").values_list(
                "origem_id", flat=True
            )
        )
        # a página pública sob seção restrita: o portal atual a lista, o cms a esconde
        sob_restrita = {
            f"/{slug}"
            for slug in Documento.objects.filter(
                id__in=Divergencia.objects.filter(
                    tipo="pagina_publica_sob_secao_restrita"
                ).values_list("origem_id", flat=True)
            ).values_list("slug", flat=True)
        }
        for endereco in self.enderecos():
            resultado.contar("albuns_listas")
            if self.acertos.secao_publica(endereco):
                resultado.aceitas.aceitar(
                    endereco,
                    DiferencaEsperada(
                        self.CAMADA,
                        "codigo",
                        "CMS-MIG-053",
                        "seção que só agrupa conteúdo público: migra como pública",
                    ),
                )
            do_atual = self._lista(endereco, False, self.atual, resultado)
            do_v8 = self._lista(endereco, True, self.v8, resultado)
            if do_atual is None or do_v8 is None:
                continue
            esperadas, da_origem = [], []
            for href in do_atual:
                parte = href.rstrip("/").rsplit("/", 1)[-1]
                # a parte de galeria fica dois níveis abaixo da página dela
                da_pagina = href.rstrip("/").rsplit("/", 2)[0]
                if parte.isdigit() and int(parte) in vazias:
                    esperadas.append((href, self.VAZIA))
                elif da_pagina in sob_restrita:
                    esperadas.append((href, self.SOB_RESTRITA))
                else:
                    da_origem.append(da_pagina)
            resultado.contar("albuns_no_portal_atual", len(do_atual))
            resultado.contar("albuns_no_v8", len(do_v8))
            for href, (regra, motivo) in esperadas:
                alvo = f"{endereco}#{href}"
                resultado.aceitas.aceitar(
                    alvo,
                    DiferencaEsperada(self.CAMADA, "so_no_portal_atual", regra, motivo),
                )
                resultado.diferir(self.CAMADA, alvo, "so_no_portal_atual")
            if da_origem != do_v8:
                iguais = sum(1 for a, b in zip(da_origem, do_v8) if a == b)
                resultado.diferir(
                    self.CAMADA,
                    endereco,
                    "ordem",
                    f"{len(da_origem)} no portal atual, {len(do_v8)} no v8, "
                    f"{iguais} na mesma posição",
                )

    def _lista(self, endereco, v8, extrator, resultado):
        """Os links de todas as páginas da lista, na ordem; ``None`` quando a primeira
        página não responde."""
        links = []
        for numero in range(1, self.TETO_DE_PAGINAS + 1):
            resposta = self.coletor.pedir(f"{endereco}?page={numero}", v8=v8)
            if resposta.status_code != 200:
                if numero == 1:
                    if not v8:
                        # o v8 é quem tem de responder: registra o par de códigos
                        do_v8 = self.coletor.pedir(endereco, v8=True)
                        resultado.diferir(
                            self.CAMADA,
                            endereco,
                            "codigo",
                            f"{resposta.status_code} e {do_v8.status_code}",
                        )
                    return None
                break
            da_pagina = extrator.extrair(resposta.text)
            if not da_pagina:
                break
            links.extend(da_pagina)
            resultado.contar("albuns_paginas")
        return links
