"""Perímetros escritos na lei por coordenadas (docs/specs/zoneamento/dados.md, ZON-DAD-050 a
052)."""

import math
import re
from dataclasses import dataclass, field

from shapely import make_valid
from shapely.geometry import Polygon

from cmj.zoneamento.importacao.geometria import Poligonos


@dataclass(frozen=True)
class Vertice:
    """Um vértice do perímetro, em UTM, com o lado que chega a ele."""

    nome: str
    leste: float
    norte: float
    azimute: float | None = None
    distancia: float | None = None

    @property
    def ponto(self):
        return self.leste, self.norte


@dataclass
class PerimetroDaLei:
    """Um perímetro fechado, com a área declarada e as diferenças achadas na conferência."""

    nome: str
    vertices: list
    area_declarada: float | None = None
    diferencas: list = field(default_factory=list)

    @property
    def geometria(self):
        return Poligonos.de(make_valid(Polygon([v.ponto for v in self.vertices])))

    @property
    def hectares(self):
        return self.geometria.area / 10000


class LeitorDePerimetros:
    """Lê do texto os perímetros descritos vértice a vértice: azimute, distância e
    coordenadas."""

    AREA = re.compile(r"ÁREA\s+0?(\d+)\s*[-–]", re.I)
    NUMERO = r"\d[\d.]*,\d+"
    COORDENADAS = re.compile(
        rf"v[ée]rtice\s+(?P<nome>[A-Z][\w-]*)\s*,\s*de coordenadas\s*"
        rf"N\s*(?P<norte>{NUMERO})\s*m?\.*\s*e\s*E\s*(?P<leste>{NUMERO})",
        re.I,
    )
    LADO = re.compile(
        r"azimute de\s*(?P<g>\d+)\s*[°º]\s*(?P<m>\d+)\s*['’′]\s*(?P<s>\d+)\s*[\"”″]*"
        rf"[^;]*?dist[âa]ncia de\s*(?P<d>{NUMERO})",
        re.I,
    )
    DECLARADA = re.compile(rf"[áa]rea total de\s*(?P<a>{NUMERO})\s*h[aá]", re.I)

    def ler(self, texto):
        partes = self.AREA.split(texto)
        if len(partes) == 1:
            return [self.perimetro("Perímetro", texto)]
        return [
            self.perimetro(f"Área {numero}", trecho)
            for numero, trecho in zip(partes[1::2], partes[2::2])
        ]

    def perimetro(self, nome, texto):
        vertices, anterior = [], 0
        for achado in self.COORDENADAS.finditer(texto):
            lados = list(self.LADO.finditer(texto, anterior, achado.start()))
            lado = lados[-1] if lados else None
            vertices.append(
                Vertice(
                    nome=achado["nome"],
                    leste=self.numero(achado["leste"]),
                    norte=self.numero(achado["norte"]),
                    azimute=self.azimute(lado) if lado else None,
                    distancia=self.numero(lado["d"]) if lado else None,
                )
            )
            anterior = achado.end()
        declarada = self.DECLARADA.search(texto)
        return PerimetroDaLei(
            nome=nome,
            vertices=vertices,
            area_declarada=self.numero(declarada["a"]) if declarada else None,
        )

    @classmethod
    def numero(cls, texto):
        return float(texto.replace(".", "").replace(",", "."))

    @classmethod
    def azimute(cls, achado):
        return int(achado["g"]) + int(achado["m"]) / 60 + int(achado["s"]) / 3600


class ConferenteDePerimetro:
    """Compara cada lado com o azimute e a distância do próprio texto, e a área com a
    declarada (ZON-DAD-051)."""

    TOLERANCIA = 1.0
    TOLERANCIA_DA_AREA = 0.01

    def conferir(self, perimetro):
        perimetro.diferencas = [*self.lados(perimetro), *self.area(perimetro)]
        return perimetro

    def lados(self, perimetro):
        for anterior, vertice in zip(perimetro.vertices, perimetro.vertices[1:]):
            if vertice.azimute is None or vertice.distancia is None:
                yield f"{vertice.nome}: o lado não traz azimute e distância legíveis"
                continue
            angulo = math.radians(vertice.azimute)
            esperado = (
                anterior.leste + vertice.distancia * math.sin(angulo),
                anterior.norte + vertice.distancia * math.cos(angulo),
            )
            erro = math.dist(esperado, vertice.ponto)
            if erro > self.TOLERANCIA:
                yield f"{vertice.nome}: {erro:.1f} m entre a coordenada e o lado descrito"

    def area(self, perimetro):
        declarada = perimetro.area_declarada
        if declarada is None:
            yield "a área declarada não está legível"
        elif abs(perimetro.hectares - declarada) > declarada * self.TOLERANCIA_DA_AREA:
            yield (
                f"área de {perimetro.hectares:.3f} ha pelas coordenadas e de "
                f"{declarada:.4f} ha no texto"
            )
