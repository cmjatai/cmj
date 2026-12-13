"""Que tipo cada hachura quer dizer, pela legenda do próprio desenho
(docs/specs/zoneamento/atualizacao.md, ZON-ATU-012)."""

import re
from collections import defaultdict
from dataclasses import dataclass


@dataclass(frozen=True)
class Amostra:
    """Um quadro da legenda: a hachura e o tipo escrito ao lado."""

    hachura: object
    tipo: str


class SiglaDoTipo:
    """Reconhece, num texto do desenho, a sigla de um tipo cadastrado: "ZR-01", "ZR I" e
    "ZR 1" são a mesma, e "ZES-02" é a ZES, porque a lei não a divide em tipos."""

    FORMATO = re.compile(r"^\s*(Z[A-Z]{1,4})[\s.\-–—]*(\d{1,2}|[IVX]{1,4})?\s*$", re.I)
    ROMANOS = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6, "VII": 7}

    def __init__(self, siglas):
        self.siglas = {sigla.upper() for sigla in siglas}

    def ler(self, texto):
        """A sigla cadastrada, ou vazio quando o texto não é só uma sigla."""
        achado = self.FORMATO.match(texto or "")
        if achado is None:
            return ""
        prefixo, numero = achado.group(1).upper(), (achado.group(2) or "").upper()
        if not numero:
            return prefixo if prefixo in self.siglas else ""
        valor = int(numero) if numero.isdigit() else self.ROMANOS.get(numero, 0)
        com_numero = f"{prefixo}-{valor:02d}"
        if com_numero in self.siglas:
            return com_numero
        return prefixo if prefixo in self.siglas else ""


class LegendaDoDesenho:
    """Acha a legenda em qualquer lugar do desenho: quadros do mesmo tamanho, cada um com uma
    sigla escrita à direita. O rótulo de uma zona no meio do mapa não se confunde com ela,
    porque as zonas não têm todas a mesma área."""

    MINIMO_DE_TIPOS = 3
    # a distância do texto ao quadro, em larguras do quadro
    ALCANCE = 2.0
    IGUALDADE = 0.02

    def __init__(self, siglas):
        self.siglas = siglas

    def achar(self, hachuras, textos):
        """As amostras da legenda, ou nenhuma. ``textos``: pares de ponto e texto."""
        candidatas = [
            Amostra(hachura, tipo)
            for hachura in hachuras
            for tipo in [self.ao_lado(hachura, textos)]
            if tipo
        ]
        grupos = [self.do_mesmo_tamanho(amostra, candidatas) for amostra in candidatas]
        melhor = max(grupos, key=self.variedade, default=[])
        return melhor if self.variedade(melhor) >= self.MINIMO_DE_TIPOS else []

    def ao_lado(self, hachura, textos):
        oeste, sul, leste, norte = hachura.geometria.bounds
        limite = leste + (leste - oeste) * self.ALCANCE
        proximos = []
        for (x, y), texto in textos:
            if leste - (leste - oeste) * 0.1 <= x <= limite and sul <= y <= norte:
                tipo = self.siglas.ler(texto)
                if tipo:
                    proximos.append((x, tipo))
        return min(proximos)[1] if proximos else ""

    def do_mesmo_tamanho(self, amostra, candidatas):
        area = amostra.hachura.geometria.area
        return [
            outra
            for outra in candidatas
            if abs(outra.hachura.geometria.area - area) <= area * self.IGUALDADE
        ]

    @classmethod
    def variedade(cls, grupo):
        return len({amostra.tipo for amostra in grupo})


class TiposDasHachuras:
    """Junta o que se sabe de cada combinação de padrão e cor: a legenda primeiro, depois o
    que já foi decidido em arquivos anteriores (ZON-ATU-012 e 013)."""

    def __init__(self, conhecidos):
        """``conhecidos``: sigla por combinação; ``None`` é a combinação a ignorar."""
        self.conhecidos = conhecidos

    def resolver(self, hachuras, amostras):
        """A sigla de cada combinação usada no mapa. Fica de fora a que ninguém sabe e a que
        a legenda usa para mais de um tipo."""
        da_legenda = defaultdict(set)
        for amostra in amostras:
            da_legenda[amostra.hachura.combinacao].add(amostra.tipo)
        tipos = {}
        for combinacao in {hachura.combinacao for hachura in hachuras}:
            na_legenda = da_legenda.get(combinacao, set())
            if len(na_legenda) == 1:
                tipos[combinacao] = next(iter(na_legenda))
            elif not na_legenda and combinacao in self.conhecidos:
                tipos[combinacao] = self.conhecidos[combinacao]
        return tipos
