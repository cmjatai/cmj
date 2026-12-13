"""Que parte de cada zona pinta por cima das outras (docs/specs/zoneamento/tela.md,
ZON-TEL-011; docs/specs/zoneamento/dados.md, ZON-DAD-009;
docs/specs/zoneamento/atualizacao.md, ZON-ATU-039)."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, time, timezone

from shapely.ops import unary_union
from shapely.strtree import STRtree

from cmj.zoneamento.importacao.geometria import Poligonos


@dataclass(frozen=True)
class Camada:
    """O desenho de uma zona com o que decide a ordem dela (Value Object)."""

    geometria: dict
    desde: date | None
    faixa: bool
    # a área que um arquivo publicado deu à zona, e a hora da publicação
    prevalece: dict | None = None
    prevalece_desde: datetime | None = None


@dataclass(frozen=True)
class Plano:
    """Uma área na disputa por quem pinta: a zona inteira ou só o que um arquivo lhe deu, que
    vale pela data em que foi publicado."""

    dona: int
    geometria: object
    desde: datetime
    faixa: bool

    @property
    def peso(self):
        return (self.desde, self.faixa, -self.geometria.area, -self.dona)


class CalculadorDePintura:
    """Onde há mais de uma zona, pinta a de redação mais recente; na mesma data, a faixa antes
    da zona e a menor antes da maior. As outras ficam só com o contorno ali. A área dada por
    um arquivo publicado conta pela data da publicação (ZON-ATU-039)."""

    # sobreposição menor que isto é borda de traço, e não zona sobre zona
    AREA_MINIMA = 500.0
    VAZIA = {"type": "MultiPolygon", "coordinates": []}

    def __init__(self, geojson):
        self.geojson = geojson

    def calcular(self, camadas):
        """Para cada camada, na ordem recebida: ``None`` se ela pinta inteira, ou a parte
        que pinta, que pode ser vazia."""
        planos = [plano for n, c in enumerate(camadas) for plano in self.planos(n, c)]
        indice = STRtree([plano.geometria for plano in planos])
        por_zona = defaultdict(list)
        for plano in planos:
            por_zona[plano.dona].append(plano)
        return [
            self.pintura(por_zona[posicao], planos, indice)
            for posicao in range(len(camadas))
        ]

    def planos(self, posicao, camada):
        """O da zona inteira primeiro."""
        inteira = self.geojson.para_utm(camada.geometria)
        planos = [
            Plano(posicao, inteira, self.instante(camada.desde), camada.faixa),
        ]
        if camada.prevalece:
            dada = self.geojson.para_utm(camada.prevalece)
            planos.append(Plano(posicao, dada, camada.prevalece_desde, camada.faixa))
        return planos

    @classmethod
    def instante(cls, dia):
        """A data da redação na mesma escala da hora da publicação."""
        return datetime.combine(dia or date.min, time.min, tzinfo=timezone.utc)

    def pintura(self, da_zona, planos, indice):
        inteira, *dadas = da_zona
        acima = self.acima(inteira, planos, indice)
        if not acima:
            return None
        visivel = self.restante(inteira, acima)
        for dada in dadas:
            sobra = self.restante(dada, self.acima(dada, planos, indice))
            visivel = unary_union([visivel, sobra])
        pintada = Poligonos.de(visivel, area_minima=self.AREA_MINIMA)
        if pintada.is_empty:
            return self.VAZIA
        if inteira.geometria.area - pintada.area < self.AREA_MINIMA:
            return None
        return self.geojson.para_geojson(pintada)

    def acima(self, plano, planos, indice):
        """O que outras zonas pintam por cima deste plano."""
        return [
            planos[outro].geometria
            for outro in indice.query(plano.geometria, predicate="intersects")
            if planos[outro].dona != plano.dona
            and planos[outro].peso > plano.peso
            and planos[outro].geometria.intersection(plano.geometria).area
            >= self.AREA_MINIMA
        ]

    @classmethod
    def restante(cls, plano, acima):
        return plano.geometria.difference(Poligonos.unir(acima))
