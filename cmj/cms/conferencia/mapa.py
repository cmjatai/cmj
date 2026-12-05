"""Conferência do mapa do site (docs/specs/cms/mapa-do-site.md).

- ``RotulosDoMapa`` (Strategy): os rótulos que uma resposta mostra no mapa.
- ``ConferidorDeMapa``: compara os rótulos do mapa do portal atual com os do v8. O que
  o v8 tem a mais é o esperado da derivação; o que falta nele é diferença, menos o
  item que não está em navegação nenhuma.

Não grava nada.
"""

from bs4 import BeautifulSoup
from django.db.models import Q

from cmj.cms.models import Atalho, Caminho, ItemDeNavegacao, Secao
from cmj.cms.services.s_mapa import MontadorDoMapa


class RotulosDoMapa:
    def __init__(self, seletor):
        self.seletor = seletor

    @classmethod
    def do_portal_atual(cls):
        return cls(".container-mapa-site a, .container-mapa-site span.title")

    @classmethod
    def do_v8(cls):
        return cls(
            "[data-cms=mapa-bloco] h2, [data-cms=mapa-bloco] li > a, "
            "[data-cms=mapa-bloco] li > span, [data-cms=mapa-subtitulo]"
        )

    def extrair(self, html):
        """Rótulo para o endereço dele, quando é link."""
        sopa = BeautifulSoup(html, "html.parser")
        rotulos = {}
        for no in sopa.select(self.seletor):
            link = no if no.name == "a" else no.find("a")
            rotulo = " ".join(no.get_text(" ").split())
            if rotulo:
                rotulos.setdefault(rotulo, link.get("href", "") if link else "")
        return rotulos


class ConferidorDeMapa:
    CAMADA = "mapa"
    REGRA = "CMS-MAP-001"

    def __init__(self, coletor):
        self.coletor = coletor
        self.atual = RotulosDoMapa.do_portal_atual()
        self.v8 = RotulosDoMapa.do_v8()

    def enderecos(self):
        return (
            Caminho.objects.filter(
                canonico=True, secao__apresentacao=Secao.Apresentacao.MAPA
            )
            .order_by("endereco")
            .values_list("endereco", flat=True)
        )

    def comparar(self, resultado):
        for endereco in self.enderecos():
            self._mapa(endereco, resultado)

    def _mapa(self, endereco, resultado):
        atual, v8 = (self.coletor.pedir(endereco, v8=modo) for modo in (False, True))
        resultado.contar("mapas_comparados")
        if atual.status_code != v8.status_code:
            resultado.diferir(
                self.CAMADA,
                endereco,
                "codigo",
                f"{atual.status_code} e {v8.status_code}",
            )
            return
        do_atual, do_v8 = self.atual.extrair(atual.text), self.v8.extrair(v8.text)
        resultado.contar("mapa_rotulos_no_portal_atual", len(do_atual))
        resultado.contar("mapa_rotulos_no_v8", len(do_v8))
        resultado.contar("mapa_rotulos_so_no_v8", len(set(do_v8) - set(do_atual)))
        for rotulo in sorted(set(do_atual) - set(do_v8)):
            alvo = f"{endereco}#{rotulo}"
            if self._fora_das_navegacoes(do_atual[rotulo]):
                from cmj.cms.conferencia.conferencia import DiferencaEsperada

                resultado.aceitas.aceitar(
                    alvo,
                    DiferencaEsperada(
                        self.CAMADA,
                        "so_no_portal_atual",
                        self.REGRA,
                        "o item não está em navegação nenhuma: o mapa é derivado delas",
                    ),
                )
            resultado.diferir(self.CAMADA, alvo, "so_no_portal_atual")

    def _fora_das_navegacoes(self, href):
        """O link do mapa de hoje leva a uma seção ou página do cms que nenhum atalho
        das navegações do mapa aponta: as que ele deixa de fora não contam
        (docs/specs/cms/acesso-informacao.md, CMS-AIN-004)."""
        caminho = (
            Caminho.objects.filter(endereco__iexact=(href or "").lstrip("/"))
            .values_list("secao_id", "pagina_id")
            .first()
        )
        if caminho is None:
            return False
        secao_id, pagina_id = caminho
        # o atalho de raiz não tem item; o de item conta se está numa navegação do mapa
        atalhos = Atalho.objects.filter(
            Q(itens__isnull=True)
            | Q(
                itens__in=ItemDeNavegacao.objects.exclude(
                    navegacao__chave__in=MontadorDoMapa.FORA
                )
            )
        ).distinct()
        if secao_id:
            return not atalhos.filter(secao_id=secao_id).exists()
        if pagina_id:
            return not atalhos.filter(pagina_id=pagina_id).exists()
        return False
