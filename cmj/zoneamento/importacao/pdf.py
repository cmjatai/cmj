"""Leitura do mapa de zoneamento em PDF (docs/specs/zoneamento/dados.md, ZON-DAD-041, 053 e
065)."""

import math
from collections import defaultdict
from dataclasses import dataclass

import pymupdf
from shapely import set_precision
from shapely.geometry import LineString, Polygon
from shapely.ops import polygonize, unary_union
from shapely.strtree import STRtree

from cmj.zoneamento.importacao.geometria import Poligonos


@dataclass(frozen=True)
class Encaixe:
    """A transformação da página para UTM: escala, rotação e translação (Value Object). Os
    valores vêm do ajuste dos nomes de rua do mapa às ruas do OpenStreetMap."""

    escala: float
    rotacao: float
    leste: float
    norte: float

    def ponto(self, x, y):
        angulo = math.radians(self.rotacao)
        giro = self.escala * complex(math.cos(angulo), math.sin(angulo))
        ponto = giro * complex(x, -y) + complex(self.leste, self.norte)
        return ponto.real, ponto.imag


@dataclass(frozen=True)
class AreaDoMapa:
    """Um contorno fechado do mapa, com o tipo da hachura que o preenche, ou vazio."""

    tipo: str
    geometria: Polygon


class MapaEmPdf:
    """A camada de zoneamento de um PDF vetorial: contornos, refeitos como polígonos, e
    traços de hachura, que dizem o tipo de cada um."""

    MALHA = 1.0
    AREA_MINIMA = 800.0

    def __init__(self, caminho, encaixe, cores, camada, limite_da_legenda):
        self.encaixe = encaixe
        self.cores = cores
        self.contornos, self.tracos = [], []
        with pymupdf.open(caminho, filetype="pdf") as documento:
            for desenho in documento[0].get_drawings():
                if (
                    desenho.get("layer") == camada
                    and desenho["rect"].y0 <= limite_da_legenda
                ):
                    self.separar(desenho)

    def separar(self, desenho):
        pontos = self.pontos(desenho["items"])
        if len(pontos) < 2:
            return
        cor = tuple(round(valor * 255) for valor in desenho["color"])
        linha = LineString([self.encaixe.ponto(p.x, p.y) for p in pontos])
        if len(pontos) == 2 and cor in self.cores:
            if linha.length:
                self.tracos.append((self.cores[cor], linha))
        else:
            self.contornos.append(linha)

    @classmethod
    def pontos(cls, itens):
        """Os pontos de um desenho de linhas; o retângulo vem num item só, e curva não entra
        no zoneamento."""
        if len(itens) == 1 and itens[0][0] in ("re", "qu"):
            quadro = itens[0][1]
            quadro = quadro.quad if itens[0][0] == "re" else quadro
            return [quadro.ul, quadro.ur, quadro.lr, quadro.ll, quadro.ul]
        if any(item[0] != "l" for item in itens):
            return []
        return [itens[0][1], *(item[2] for item in itens)]

    def areas(self):
        """As áreas fechadas pelos contornos, cada uma com o tipo da maior parte da hachura
        dentro dela."""
        linhas = unary_union(set_precision(self.contornos, self.MALHA))
        indice = STRtree([linha.centroid for _, linha in self.tracos])
        areas = []
        for poligono in polygonize(linhas):
            if poligono.area < self.AREA_MINIMA:
                continue
            soma = defaultdict(float)
            for posicao in indice.query(poligono, predicate="contains"):
                tipo, linha = self.tracos[posicao]
                soma[tipo] += linha.length
            tipo = max(soma, key=soma.get) if soma else ""
            areas.append(AreaDoMapa(tipo, poligono))
        return areas

    def coberta(self, tipo, espacamento):
        """A área coberta pela hachura de um tipo, para a zona que o mapa não contorna.
        ``espacamento``: a distância entre os traços, em metros."""
        folga = espacamento * 0.6
        coberta = unary_union(
            [linha.buffer(folga) for nome, linha in self.tracos if nome == tipo]
        )
        return Poligonos.de(
            coberta.buffer(folga).buffer(-2 * folga).simplify(2.0), area_minima=2000
        )
