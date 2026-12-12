"""Traçado de um perímetro pelas vias de um memorial (docs/specs/zoneamento/dados.md,
ZON-DAD-041 e 053)."""

from shapely import make_valid
from shapely.geometry import Point, Polygon

from cmj.zoneamento.importacao.geometria import Poligonos


class Tracador:
    """Segue um roteiro de vias de esquina em esquina e fecha o perímetro.

    Cada passo do roteiro é uma via, com os nomes que ela tem no mapa, ou um ponto em UTM,
    para o trecho que a lei descreve sem via ("contornando a praça", "pela divisa")."""

    def __init__(self, malha):
        self.malha = malha

    def perimetro(self, roteiro):
        passos = [self.passo(item) for item in roteiro]
        if passos[0] != passos[-1]:
            passos.append(passos[0])
        esquinas = self.esquinas(passos)
        pontos = []
        for via, inicio, fim in zip(passos[1:], esquinas, [*esquinas[1:], esquinas[0]]):
            if isinstance(via, Point):
                pontos.append(inicio.coords[0])
                continue
            pontos.extend(self.malha.caminho(inicio, fim, via))
        return Poligonos.de(make_valid(Polygon(pontos)))

    @classmethod
    def passo(cls, item):
        if isinstance(item, str):
            return tuple(nome.strip() for nome in item.split("|"))
        return Point(item)

    def esquinas(self, passos):
        """O começo de cada passo, a partir do segundo: o encontro com o anterior."""
        encontros, perto = [], self.referencia(passos)
        for anterior, seguinte in zip(passos, passos[1:]):
            if isinstance(seguinte, Point):
                perto = seguinte
            elif isinstance(anterior, Point):
                perto = anterior
            else:
                perto = self.malha.esquina(anterior, seguinte, perto)
            encontros.append(perto)
        return encontros

    def referencia(self, passos):
        """Um ponto da região do roteiro, para escolher entre ruas de mesmo nome: o primeiro
        encontro único entre duas vias seguidas, ou o primeiro ponto dado."""
        for passo in passos:
            if isinstance(passo, Point):
                return passo
        for a, b in zip(passos, passos[1:]):
            pontos = self.malha.pontos(
                self.malha.eixo(*a).intersection(self.malha.eixo(*b))
            )
            if len(pontos) == 1:
                return pontos[0]
        return None
