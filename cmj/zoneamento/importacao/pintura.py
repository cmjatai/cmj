"""Que parte de cada zona pinta por cima das outras (docs/specs/zoneamento/tela.md,
ZON-TEL-011; docs/specs/zoneamento/dados.md, ZON-DAD-009)."""

from dataclasses import dataclass
from datetime import date

from shapely.strtree import STRtree

from cmj.zoneamento.importacao.geometria import Poligonos


@dataclass(frozen=True)
class Camada:
    """O desenho de uma zona com o que decide a ordem dela (Value Object)."""

    geometria: dict
    desde: date | None
    faixa: bool


class CalculadorDePintura:
    """Onde há mais de uma zona, pinta a de redação mais recente; na mesma data, a faixa antes
    da zona e a menor antes da maior. As outras ficam só com o contorno ali."""

    # sobreposição menor que isto é borda de traço, e não zona sobre zona
    AREA_MINIMA = 500.0
    VAZIA = {"type": "MultiPolygon", "coordinates": []}

    def __init__(self, geojson):
        self.geojson = geojson

    def calcular(self, camadas):
        """Para cada camada, na ordem recebida: ``None`` se ela pinta inteira, ou a parte
        que pinta, que pode ser vazia."""
        planas = [self.geojson.para_utm(c.geometria) for c in camadas]
        indice = STRtree(planas)
        pinturas = []
        for posicao, (camada, plana) in enumerate(zip(camadas, planas)):
            acima = [
                planas[outra]
                for outra in indice.query(plana, predicate="intersects")
                if outra != posicao
                and self.vence(
                    camadas[outra], planas[outra], camada, plana, outra, posicao
                )
                and planas[outra].intersection(plana).area >= self.AREA_MINIMA
            ]
            pinturas.append(self.restante(plana, acima) if acima else None)
        return pinturas

    @classmethod
    def vence(cls, uma, plana, outra, outra_plana, posicao, outra_posicao):
        return cls.peso(uma, plana, posicao) > cls.peso(
            outra, outra_plana, outra_posicao
        )

    @classmethod
    def peso(cls, camada, plana, posicao):
        return (camada.desde or date.min, camada.faixa, -plana.area, -posicao)

    def restante(self, plana, acima):
        resto = Poligonos.de(
            plana.difference(Poligonos.unir(acima)), area_minima=self.AREA_MINIMA
        )
        return self.VAZIA if resto.is_empty else self.geojson.para_geojson(resto)
