"""Os polígonos do desenho em CAD, com o tipo pela legenda (docs/specs/zoneamento/dados.md,
ZON-DAD-031 e 032)."""

from dataclasses import dataclass

from cmj.zoneamento.importacao.cad import LeitorDeDxf
from cmj.zoneamento.importacao.geometria import Poligonos


@dataclass(frozen=True)
class PoligonoDaBase:
    """Um polígono do desenho. ``tipo`` vazio: a hachura não está na legenda."""

    tipo: str
    geometria: object


class DesenhoBase:
    """Lê as hachuras da camada de zoneamento e aprende, na legenda do próprio arquivo, o que
    cada combinação de padrão e cor quer dizer."""

    CORES = (420, 62)

    def __init__(self, contorno, camada, camada_da_legenda, legenda_a_partir_de):
        self.contorno = contorno
        self.camada = camada
        self.camada_da_legenda = camada_da_legenda
        self.legenda_a_partir_de = legenda_a_partir_de

    def ler(self, dxf):
        hachuras = [
            (self.assinatura(entidade), self.geometria(entidade))
            for entidade in LeitorDeDxf(dxf).entidades({"HATCH"}, {self.camada})
        ]
        legenda = self.legenda(dxf, hachuras)
        return [
            PoligonoDaBase(legenda.get(assinatura, ""), geometria)
            for assinatura, geometria in hachuras
            if not self.na_legenda(geometria.centroid.x)
        ]

    def assinatura(self, entidade):
        cor = (entidade.primeiro(*self.CORES, padrao="") or "").strip()
        return entidade.primeiro(2, padrao=""), cor

    def geometria(self, entidade):
        return Poligonos.de_aneis(self.contorno.aneis(entidade))

    def na_legenda(self, leste):
        return leste >= self.legenda_a_partir_de

    def legenda(self, dxf, hachuras):
        """Cada amostra da legenda fica na altura do texto que lhe dá o nome."""
        textos = [
            (entidade.ponto, entidade.texto)
            for entidade in LeitorDeDxf(dxf).entidades(
                {"TEXT"}, {self.camada_da_legenda}
            )
            if entidade.texto
            and entidade.ponto is not None
            and self.na_legenda(entidade.ponto[0])
        ]
        legenda = {}
        for assinatura, geometria in hachuras:
            if not textos or not self.na_legenda(geometria.centroid.x):
                continue
            norte = geometria.centroid.y
            distancias = [(abs(p[1] - norte), nome) for p, nome in textos]
            legenda[assinatura] = min(distancias)[1]
        return legenda
