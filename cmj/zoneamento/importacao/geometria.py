"""Peças de geometria da importação e a ida e volta do GeoJSON
(docs/specs/zoneamento/dados.md, ZON-DAD-008)."""

import re
import unicodedata

import numpy
from shapely import make_valid, set_precision, transform
from shapely.errors import GEOSException
from shapely.geometry import MultiPolygon, Polygon, mapping, shape
from shapely.ops import unary_union

from cmj.zoneamento.importacao.geodesia import ConversorUtm


class GeometriaRecusada(ValueError):
    """A geometria não cumpre as regras do desenho."""


class Poligonos:
    """Operações que devolvem só área: descartam ponto, linha e lasca."""

    AREA_MINIMA = 5.0

    @classmethod
    def de(cls, geometria, area_minima=None):
        minima = cls.AREA_MINIMA if area_minima is None else area_minima
        partes = [p for p in cls.partes(geometria) if p.area >= minima]
        return MultiPolygon(partes)

    @classmethod
    def partes(cls, geometria):
        if geometria.is_empty:
            return []
        if isinstance(geometria, Polygon):
            return [geometria]
        return [
            p for parte in getattr(geometria, "geoms", ()) for p in cls.partes(parte)
        ]

    @classmethod
    def comum(cls, uma, outra):
        """Só a área em comum. Duas que encostam têm também linha e ponto em comum, e essa
        mistura quebra a operação seguinte."""
        return cls.de(uma.intersection(outra), area_minima=0)

    @classmethod
    def unir(cls, geometrias):
        return cls.de(unary_union(list(geometrias)))

    @classmethod
    def de_aneis(cls, aneis):
        """O polígono de uma hachura: os anéis seguintes ao primeiro são vazios dele ou áreas
        à parte, conforme estejam dentro ou fora."""
        resultado = None
        for anel in aneis:
            if len(anel) < 3:
                continue
            parte = make_valid(Polygon(anel))
            resultado = (
                parte if resultado is None else resultado.symmetric_difference(parte)
            )
        if resultado is None:
            raise GeometriaRecusada("Hachura sem contorno.")
        return cls.de(resultado)


class NomeDeVia:
    """Reduz o nome de uma via a uma chave comparável: sem acento, com as abreviações da lei
    e do desenho por extenso."""

    TIPOS = {
        "av": "avenida",
        "r": "rua",
        "al": "alameda",
        "vl": "viela",
        "trav": "travessa",
    }
    ABREVIACOES = {
        "dep": "deputado",
        "prof": "professor",
        "profa": "professora",
        "dr": "doutor",
        # "D." tanto é Dom como Dona
        "dom": "d",
        "dona": "d",
        "pres": "presidente",
        "cap": "capitao",
        "cel": "coronel",
        "eng": "engenheiro",
    }
    LIGACOES = {"de", "da", "do", "das", "dos", "e"}

    @classmethod
    def chave(cls, nome):
        texto = unicodedata.normalize("NFKD", nome.casefold())
        texto = "".join(c for c in texto if not unicodedata.combining(c))
        texto = re.sub(r"\b([a-z]{1,2})[\s-]+0*(\d)", r"\1\2", texto)
        palavras = re.findall(r"[a-z]+\d*[a-z]?|\d+[a-z]?", texto)
        if not palavras:
            return ""
        primeira, *resto = palavras
        resto = [cls.ABREVIACOES.get(p, p) for p in resto if p not in cls.LIGACOES]
        resto = [p.lstrip("0") if p.isdigit() else p for p in resto]
        return " ".join([cls.TIPOS.get(primeira, primeira), *resto])


class ConversorGeoJson:
    """Entre a geometria em UTM e o ``MultiPolygon`` em longitude e latitude."""

    CASAS = 7
    # o município de Jataí, com folga: fora disto o desenho está no lugar errado
    LIMITES = (-52.6, -18.6, -51.0, -17.2)

    def __init__(self, utm):
        self.utm = utm

    @classmethod
    def from_settings(cls):
        return cls(utm=ConversorUtm())

    def para_geojson(self, geometria):
        geografica = transform(Poligonos.de(geometria), self.geografica)
        bruto = mapping(
            Poligonos.de(make_valid(self.arredondada(geografica)), area_minima=0)
        )
        return self.conferir(
            {"type": "MultiPolygon", "coordinates": self.listas(bruto["coordinates"])}
        )

    def arredondada(self, geometria):
        try:
            return set_precision(geometria, 10**-self.CASAS)
        except GEOSException:
            # a lasca de um centímetro, válida em metros, pode cruzar a si mesma em graus. Só
            # ela é acertada antes: o acerto muda a ordem dos pontos
            return set_precision(make_valid(geometria), 10**-self.CASAS)

    def para_utm(self, geojson):
        return self.para_utm_de(shape(geojson))

    def para_utm_de(self, geometria):
        return transform(geometria, self.plana)

    def geografica(self, pontos):
        return numpy.array([self.utm.para_geografica(x, y) for x, y in pontos])

    def plana(self, pontos):
        return numpy.array([self.utm.para_utm(x, y) for x, y in pontos])

    def listas(self, valor):
        if isinstance(valor, (list, tuple)):
            return [self.listas(item) for item in valor]
        return round(valor, self.CASAS)

    @classmethod
    def conferir(cls, geojson):
        """Devolve o GeoJSON que cumpre as regras, ou recusa com o motivo (ZON-DAD-008)."""
        if not isinstance(geojson, dict) or geojson.get("type") != "MultiPolygon":
            raise GeometriaRecusada("A geometria não é um MultiPolygon.")
        try:
            geometria = shape(geojson)
        except (TypeError, ValueError, KeyError, IndexError, AttributeError) as erro:
            raise GeometriaRecusada("As coordenadas estão fora do formato.") from erro
        if geometria.is_empty:
            raise GeometriaRecusada("A geometria está vazia.")
        for poligono in geojson["coordinates"]:
            for anel in poligono:
                if tuple(anel[0]) != tuple(anel[-1]):
                    raise GeometriaRecusada("Há contorno aberto.")
        if not geometria.is_valid:
            raise GeometriaRecusada("O contorno cruza a si mesmo.")
        cls.conferir_limites(geometria)
        return geojson

    @classmethod
    def conferir_limites(cls, geometria):
        if geometria.is_empty:
            raise GeometriaRecusada("A geometria está vazia.")
        oeste, sul, leste, norte = geometria.bounds
        if (
            oeste < cls.LIMITES[0]
            or sul < cls.LIMITES[1]
            or leste > cls.LIMITES[2]
            or norte > cls.LIMITES[3]
        ):
            raise GeometriaRecusada("A geometria está fora do município.")
