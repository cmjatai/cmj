"""Orquestra a importação: das fontes ao GeoJSON versionado (docs/specs/zoneamento/dados.md,
ZON-DAD-030 a 060 e 084)."""

import hashlib
import json
from pathlib import Path

from cmj.zoneamento.importacao.base import DesenhoBase
from cmj.zoneamento.importacao.cad import ContornoDeHachura, ConversorDeDwg
from cmj.zoneamento.importacao.coordenadas import (
    ConferenteDePerimetro,
    LeitorDePerimetros,
)
from cmj.zoneamento.importacao.geodesia import ConversorUtm
from cmj.zoneamento.importacao.geometria import ConversorGeoJson
from cmj.zoneamento.importacao.malha import MalhaViaria
from cmj.zoneamento.importacao.montagem import FontesDoDesenho, MontadorDeZonas
from cmj.zoneamento.importacao.pdf import Encaixe, MapaEmPdf
from cmj.zoneamento.importacao.tracado import Tracador
from cmj.zoneamento.services.s_dados import DadosVersionados
from cmj.zoneamento.services.s_lei import TextoPuro
from sapl.compilacao.models import Dispositivo


class PerimetrosDaLei:
    """Os perímetros por coordenadas do texto de um dispositivo, já conferidos."""

    def __init__(self, leitor, conferente, dispositivos=None):
        self.leitor = leitor
        self.conferente = conferente
        self.dispositivos = dispositivos or Dispositivo.objects

    def __call__(self, dispositivo):
        texto = TextoPuro.de(self.dispositivos.get(pk=dispositivo).texto)
        return [self.conferente.conferir(p) for p in self.leitor.ler(texto)]


class Importador:
    """Facade da importação: lê as fontes, monta as zonas e devolve o GeoJSON."""

    ORIGENS = {
        "base": "base",
        "mapa": "mapa",
        "hachura": "mapa",
        "memorial": "memorial",
        "via": "memorial",
        "coordenadas": "coordenadas",
    }

    def __init__(self, dados, conversor, perimetros, geojson, utm):
        self.dados = dados
        self.conversor = conversor
        self.perimetros = perimetros
        self.geojson = geojson
        self.utm = utm

    @classmethod
    def from_settings(cls):
        return cls(
            dados=DadosVersionados.from_settings(),
            conversor=ConversorDeDwg(),
            perimetros=PerimetrosDaLei(LeitorDePerimetros(), ConferenteDePerimetro()),
            geojson=ConversorGeoJson.from_settings(),
            utm=ConversorUtm(),
        )

    def montar(self, base, mapa, vias):
        """As zonas montadas e as áreas do mapa, para o GeoJSON e para a conferência."""
        fontes = self.dados.fontes
        malha = MalhaViaria.do_osm(
            json.loads(Path(vias).read_text("utf-8"))["elements"], self.utm
        )
        pdf = self.mapa(mapa, fontes["mapa"])
        desenho = FontesDoDesenho(
            base=[p.geometria for p in self.base(base, fontes["base"])],
            mapa=pdf,
            tracador=Tracador(malha),
            perimetros=self.perimetros,
            espacamentos=fontes["mapa"]["espacamentos"],
        )
        return MontadorDeZonas(desenho).montar(self.dados.zonas), desenho, malha

    def base(self, caminho, fonte):
        leitor = DesenhoBase(
            contorno=ContornoDeHachura(),
            camada=fonte["camada"],
            camada_da_legenda=fonte["camada_da_legenda"],
            legenda_a_partir_de=fonte["legenda_a_partir_de"],
        )
        with self.conversor.dxf(caminho) as dxf:
            return leitor.ler(dxf)

    @classmethod
    def mapa(cls, caminho, fonte):
        return MapaEmPdf(
            caminho,
            encaixe=Encaixe(**fonte["encaixe"]),
            cores={tuple(cor): tipo for cor, tipo in fonte["cores"]},
            camada=fonte["camada"],
            limite_da_legenda=fonte["limite_da_legenda"],
        )

    def colecao(self, zonas):
        """O GeoJSON versionado: só as propriedades previstas (ZON-DAD-060 e 084)."""
        return {
            "type": "FeatureCollection",
            "features": [self.feicao(zona) for zona in zonas],
        }

    def feicao(self, zona):
        origens = [self.ORIGENS[parte["fonte"]] for parte in zona.dados["partes"]]
        return {
            "type": "Feature",
            "properties": {
                "slug": zona.slug,
                "origem": origens[0],
                "hectares": round(zona.geometria.area / 10000, 1),
            },
            "geometry": self.geojson.para_geojson(zona.geometria),
        }

    @classmethod
    def sha256(cls, caminho):
        resumo = hashlib.sha256()
        with open(caminho, "rb") as arquivo:
            while bloco := arquivo.read(1 << 20):
                resumo.update(bloco)
        return resumo.hexdigest()
