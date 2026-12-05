"""Conferência da listagem de seção (docs/specs/cms/listagem.md).

- ``LinksDaLista`` (Strategy): os links das notícias de uma resposta, na ordem.
- ``ConferidorDeListagem``: pede a primeira, a do meio e a última página de cada seção
  de lista e de subsite, ao portal atual e ao v8, e compara a ordem das notícias. A seção restrita
  tem de responder como inexistente no v8.

Não grava nada.
"""

from bs4 import BeautifulSoup
from django.db.models import Q

from cmj.cms.migrador.transformacao import Acertos
from cmj.cms.models import Caminho, Pagina, Secao
from cmj.cms.services.s_listagem import (
    ListaDaSecao,
    MontadorDaListagem,
    RelacionadasDaSecao,
)
from cmj.cms.services.s_navegacao import AlvosDeAtalho


class LinksDaLista:
    """Os endereços das notícias listadas, na ordem em que aparecem."""

    def __init__(self, seletor):
        self.seletor = seletor

    @classmethod
    def do_portal_atual(cls):
        return cls(".path-item-list h2.titulo a[href]")

    @classmethod
    def do_v8(cls):
        return cls("[data-cms=cartao] h2 a[href]")

    def extrair(self, html):
        sopa = BeautifulSoup(html, "html.parser")
        return [a["href"] for a in sopa.select(self.seletor)]


class ConferidorDeListagem:
    CAMADA = "listagem"
    # o nome da contagem dos itens comparados
    COMPARADOS = "listagem_noticias_comparadas"

    def __init__(self, coletor, listas=None, acertos=None, alvos=None):
        self.coletor = coletor
        # a lista de cada apresentação: no subsite são as notícias relacionadas
        self.listas = listas or {
            Secao.Apresentacao.LISTA: ListaDaSecao(),
            Secao.Apresentacao.AUDIOS: ListaDaSecao(Pagina.Tipo.AUDIO),
            Secao.Apresentacao.SUBSITE: RelacionadasDaSecao(),
        }
        self.acertos = acertos or Acertos()
        self.alvos = alvos or AlvosDeAtalho.from_settings()
        self.atual = LinksDaLista.do_portal_atual()
        self.v8 = LinksDaLista.do_v8()

    def secoes(self):
        """As seções de lista e de áudios sem capa e as de subsite, com o endereço
        canônico."""
        return (
            Caminho.objects.filter(
                Q(
                    secao__apresentacao__in=(
                        Secao.Apresentacao.LISTA,
                        Secao.Apresentacao.AUDIOS,
                    ),
                    secao__capa__isnull=True,
                )
                | Q(secao__apresentacao=Secao.Apresentacao.SUBSITE),
                canonico=True,
            )
            .select_related("secao")
            .order_by("endereco")
        )

    def comparar(self, resultado):
        publicas = set(
            Secao.service.visiveis(None, Secao.objects.all()).values_list(
                "pk", flat=True
            )
        )
        for caminho in self.secoes():
            if self.acertos.secao_publica(caminho.endereco):
                # o portal atual a esconde e o cms a mostra, por decisão
                # (docs/specs/cms/migrador.md, CMS-MIG-053)
                from cmj.cms.conferencia.conferencia import DiferencaEsperada

                resultado.aceitas.aceitar(
                    f"{caminho.endereco}?page=1",
                    DiferencaEsperada(
                        self.CAMADA,
                        "codigo",
                        "CMS-MIG-053",
                        "seção que só agrupa conteúdo público: migra como pública",
                    ),
                )
            if caminho.secao.destino:
                self._com_destino(caminho, resultado)
            elif caminho.secao_id in publicas:
                self._publica(caminho, resultado)
            else:
                self._restrita(caminho, resultado)

    def _com_destino(self, caminho, resultado):
        """A seção que redireciona: os dois portais levam ao mesmo lugar. O endereço
        completo do próprio portal e o caminho dele são o mesmo destino."""
        resultado.contar(f"{self.CAMADA}_secoes_com_destino")
        atual, v8 = (
            self.coletor.pedir(caminho.endereco, v8=modo) for modo in (False, True)
        )
        if atual.status_code != v8.status_code:
            resultado.diferir(
                self.CAMADA,
                caminho.endereco,
                "codigo",
                f"{atual.status_code} e {v8.status_code}",
            )
            return
        destinos = [
            self.alvos.classificar(resposta.headers.get("Location"))
            for resposta in (atual, v8)
        ]
        if destinos[0] != destinos[1]:
            resultado.diferir(self.CAMADA, caminho.endereco, "redirecionamento")

    def _publica(self, caminho, resultado):
        resultado.contar(f"{self.CAMADA}_secoes")
        total = self.listas[caminho.secao.apresentacao].da(caminho.secao, None).count()
        ultima = max(1, -(-total // MontadorDaListagem.POR_PAGINA))
        for numero in sorted({1, (ultima + 1) // 2, ultima}):
            self._pagina(caminho.endereco, numero, resultado)
        self._fora_do_intervalo(caminho.endereco, ultima + 1, resultado)

    def _pagina(self, endereco, numero, resultado):
        """Compara uma página da lista; devolve a resposta do portal atual quando as
        duas foram comparadas."""
        pedido = f"{endereco}?page={numero}"
        atual, v8 = (self.coletor.pedir(pedido, v8=modo) for modo in (False, True))
        resultado.contar(f"{self.CAMADA}_paginas")
        if atual.status_code != v8.status_code:
            resultado.diferir(
                self.CAMADA, pedido, "codigo", f"{atual.status_code} e {v8.status_code}"
            )
            return None
        if v8.status_code != 200:
            return None
        do_atual = self.links_do_portal_atual(endereco).extrair(atual.text)
        do_v8 = self.v8.extrair(v8.text)
        if do_atual != do_v8:
            iguais = sum(1 for a, b in zip(do_atual, do_v8) if a == b)
            resultado.diferir(
                self.CAMADA,
                pedido,
                "ordem",
                f"{len(do_atual)} no portal atual, {len(do_v8)} no v8, "
                f"{iguais} na mesma posição",
            )
        resultado.contar(self.COMPARADOS, len(do_v8))
        return atual

    def links_do_portal_atual(self, endereco):
        """Os links da lista do portal atual na página da seção; a subclasse troca
        quando eles têm outra forma."""
        return self.atual

    def _fora_do_intervalo(self, endereco, numero, resultado):
        pedido = f"{endereco}?page={numero}"
        v8 = self.coletor.pedir(pedido, v8=True)
        if v8.status_code != 404:
            resultado.diferir(self.CAMADA, pedido, "v8", str(v8.status_code))

    def _restrita(self, caminho, resultado):
        resultado.contar(f"{self.CAMADA}_secoes_restritas")
        v8 = self.coletor.pedir(caminho.endereco, v8=True)
        if v8.status_code != 404:
            resultado.diferir(self.CAMADA, caminho.endereco, "v8", str(v8.status_code))
