"""O que um arquivo enviado traz, em DXF ou GeoJSON
(docs/specs/zoneamento/atualizacao.md, ZON-ATU-010 a 015, 019 e 087).

O conteúdo é dado não confiável: camada, texto e propriedade só são comparados com o que o
sistema conhece, e há teto de áreas e de vértices.
"""

import json
import math
from collections import Counter, defaultdict
from dataclasses import dataclass, field, replace

from shapely import make_valid
from shapely.errors import ShapelyError
from shapely.geometry import shape
from shapely.ops import unary_union

from cmj.zoneamento.importacao.cad import ContornoDeHachura, FalhaDoCad, LeitorDeDxf
from cmj.zoneamento.importacao.geometria import GeometriaRecusada, Poligonos
from cmj.zoneamento.importacao.legenda import LegendaDoDesenho, SiglaDoTipo


class ArquivoRecusado(ValueError):
    """O arquivo não serve, com a explicação para quem o enviou."""


class TodasAsCamadas:
    """Null Object do filtro de camadas do leitor de DXF."""

    def __contains__(self, camada):
        return True


class TetoDoArquivo:
    """Os limites do que se lê de um arquivo (ZON-ATU-087), contados antes de montar a
    geometria, que é a parte cara."""

    AREAS = 2000
    VERTICES = 400_000

    def __init__(self, areas=AREAS, vertices=VERTICES):
        self.areas = areas
        self.vertices = vertices
        self.zerar()

    def zerar(self):
        self.total_de_areas = 0
        self.total_de_vertices = 0

    def somar(self, vertices):
        """Conta mais uma área, com a quantidade de pontos dela."""
        self.total_de_areas += 1
        self.total_de_vertices += vertices
        if self.total_de_areas > self.areas:
            raise ArquivoRecusado(
                f"O arquivo tem mais de {self.areas} áreas de zoneamento."
            )
        if self.total_de_vertices > self.vertices:
            raise ArquivoRecusado("O contorno das áreas tem pontos demais.")


@dataclass(frozen=True)
class HachuraLida:
    """Uma hachura da camada do zoneamento. ``combinacao``: o padrão e a cor; ``exata``: a
    cor sem arredondar, quando o desenho a traz."""

    combinacao: str
    geometria: object
    exata: str = ""


@dataclass
class SumarioDoDesenho:
    """A primeira passada: quantas hachuras cada camada tem, as siglas escritas e as camadas
    com hachura dentro de bloco inserido no desenho."""

    camadas: dict = field(default_factory=dict)
    textos: list = field(default_factory=list)
    em_blocos: set = field(default_factory=set)


class BlocosDoDesenho:
    """Que camadas têm hachura dentro de bloco que aparece no desenho, direto ou dentro de
    outro bloco. O bloco que ninguém inseriu é sobra, e não conta (ZON-ATU-019)."""

    MAXIMO = 50_000
    # o que está nesta camada dentro do bloco aparece na camada em que ele foi inserido
    HERDADA = "0"

    def __init__(self):
        self.hachuras = defaultdict(set)
        self.inseridos = defaultdict(set)
        self.tamanho = 0

    def somar(self, entidade):
        if entidade.tipo == "HATCH":
            nomes, nome = self.hachuras[entidade.bloco], entidade.camada
        else:
            nomes = self.inseridos[entidade.bloco]
            nome = (entidade.primeiro(2, padrao="") or "").strip(), entidade.camada
        if nome not in nomes:
            nomes.add(nome)
            self.contar()

    def contar(self):
        self.tamanho += 1
        if self.tamanho > self.MAXIMO:
            raise ArquivoRecusado("O desenho tem blocos demais.")

    def camadas(self):
        achadas, vistos, fila = set(), set(), list(self.inseridos.get("", ()))
        while fila:
            bloco, onde = fila.pop()
            if (bloco, onde) in vistos:
                continue
            vistos.add((bloco, onde))
            self.contar()
            achadas |= {self.real(c, onde) for c in self.hachuras.get(bloco, ())}
            fila.extend(
                (nome, self.real(camada, onde))
                for nome, camada in self.inseridos.get(bloco, ())
            )
        return achadas

    def real(self, camada, onde):
        return onde if camada == self.HERDADA else camada


@dataclass
class DesenhoLido:
    """O que se leu de um DXF: as camadas com hachura, as hachuras do mapa e a legenda."""

    camadas: dict = field(default_factory=dict)
    usadas: list = field(default_factory=list)
    hachuras: list = field(default_factory=list)
    amostras: list = field(default_factory=list)


class LeitorDoDesenho:
    """Lê um DXF em duas passadas: a primeira conta as hachuras de cada camada e guarda as
    siglas escritas; a segunda monta as hachuras da camada do zoneamento."""

    # o índice da paleta e, na falta dele, a cor exata
    CORES = (62, 420)
    MAXIMO_DE_CAMADAS = 1000
    MAXIMO_DE_SIGLAS = 10_000

    def __init__(self, contorno, siglas, legenda, teto):
        self.contorno = contorno
        self.siglas = siglas
        self.legenda = legenda
        self.teto = teto

    @classmethod
    def para_os_tipos(cls, siglas):
        sigla = SiglaDoTipo(siglas)
        return cls(
            contorno=ContornoDeHachura(),
            siglas=sigla,
            legenda=LegendaDoDesenho(sigla),
            teto=TetoDoArquivo(),
        )

    def ler(self, dxf, pedidas):
        """``pedidas``: as camadas do zoneamento. Nenhuma delas no desenho: volta só com a
        lista das que têm hachura (ZON-ATU-011)."""
        return self.montar(dxf, self.sumario(dxf), pedidas)

    def montar(self, dxf, sumario, pedidas):
        """A segunda passada, com o que a primeira contou."""
        lido = DesenhoLido(
            camadas=sumario.camadas,
            usadas=[camada for camada in pedidas if camada in sumario.camadas],
        )
        if sumario.em_blocos & set(pedidas):
            raise ArquivoRecusado(
                "Há zoneamento dentro de um bloco do desenho. Peça que explodam o bloco, "
                "para as hachuras ficarem soltas na camada, e salvem de novo."
            )
        if not sumario.camadas:
            raise ArquivoRecusado(
                "O desenho não tem nenhuma área hachurada. O zoneamento precisa estar em "
                "hachuras, como no mapa da Prefeitura."
            )
        if not lido.usadas:
            return lido
        hachuras = self.hachuras(dxf, set(lido.usadas))
        lido.amostras = self.legenda.achar(hachuras, sumario.textos)
        da_legenda = {id(amostra.hachura) for amostra in lido.amostras}
        lido.hachuras = [h for h in hachuras if id(h) not in da_legenda]
        return lido

    def sumario(self, dxf):
        camadas, textos, blocos = Counter(), [], BlocosDoDesenho()
        for entidade in LeitorDeDxf(dxf).entidades(
            {"HATCH", "TEXT", "MTEXT", "INSERT"}, TodasAsCamadas(), blocos=True
        ):
            if entidade.tipo == "INSERT" or (
                entidade.bloco and entidade.tipo == "HATCH"
            ):
                blocos.somar(entidade)
            elif entidade.bloco:
                continue
            elif entidade.tipo == "HATCH":
                camadas[entidade.camada] += 1
            elif self.siglas.ler(entidade.texto) and entidade.ponto is not None:
                textos.append((entidade.ponto, entidade.texto))
            if (
                len(camadas) > self.MAXIMO_DE_CAMADAS
                or len(textos) > self.MAXIMO_DE_SIGLAS
            ):
                raise ArquivoRecusado("O desenho tem camadas ou textos demais.")
        return SumarioDoDesenho(dict(camadas.most_common()), textos, blocos.camadas())

    def hachuras(self, dxf, camadas):
        """Contorno que o leitor não entende recusa o arquivo: se a hachura só ficasse de
        fora, a área dela pareceria retirada do desenho (ZON-ATU-017)."""
        lidas, ilegiveis = [], 0
        self.teto.zerar()
        for entidade in LeitorDeDxf(dxf).entidades({"HATCH"}, camadas):
            try:
                aneis = self.contorno.aneis(entidade)
                self.conferir(aneis)
                self.teto.somar(sum(len(anel) for anel in aneis))
                geometria = Poligonos.de_aneis(aneis)
            except GeometriaRecusada:
                # hachura sem contorno nenhum: não é área
                continue
            except (FalhaDoCad, ShapelyError):
                ilegiveis += 1
                continue
            if not geometria.is_empty:
                exata = (entidade.primeiro(420, padrao="") or "").strip()
                lidas.append(HachuraLida(self.combinacao(entidade), geometria, exata))
        if ilegiveis:
            raise ArquivoRecusado(
                f"O contorno de {ilegiveis} área(s) do zoneamento não pôde ser lido. "
                "Peça o desenho com o contorno das hachuras em linhas e arcos."
            )
        return self.separadas_pela_cor(lidas)

    @classmethod
    def separadas_pela_cor(cls, hachuras):
        """Duas cores parecidas podem cair no mesmo índice da paleta. Só nesse caso a cor
        exata entra na combinação, que nos outros continua a mesma de um desenho para o
        seguinte (ZON-ATU-012)."""
        exatas = defaultdict(set)
        for hachura in hachuras:
            exatas[hachura.combinacao].add(hachura.exata)
        return [
            (
                replace(hachura, combinacao=f"{hachura.combinacao}|{hachura.exata}")
                if len(exatas[hachura.combinacao]) > 1
                else hachura
            )
            for hachura in hachuras
        ]

    @classmethod
    def conferir(cls, aneis):
        for anel in aneis:
            for x, y in anel:
                if not (math.isfinite(x) and math.isfinite(y)):
                    raise FalhaDoCad("Hachura com coordenada que não é número.")

    def combinacao(self, entidade):
        padrao = (entidade.primeiro(2, padrao="") or "").strip()
        cor = (entidade.primeiro(*self.CORES, padrao="") or "").strip()
        return f"{padrao}|{cor}"


@dataclass(frozen=True)
class AreaDoArquivo:
    """Uma área de um GeoJSON: o tipo ou a zona que ela diz ser."""

    tipo: str
    zona: str
    geometria: object


class LeitorDeGeoJson:
    """Lê o arquivo parcial: uma coleção de áreas em longitude e latitude, cada uma com a
    sigla do tipo ou o endereço curto da zona (ZON-ATU-015)."""

    FORMAS = ("Polygon", "MultiPolygon")

    def __init__(self, geojson, siglas, zonas, teto=None):
        """``geojson``: o conversor para UTM; ``zonas``: sigla do tipo por endereço
        curto."""
        self.geojson = geojson
        self.siglas = SiglaDoTipo(siglas)
        self.zonas = zonas
        self.teto = teto or TetoDoArquivo()

    def ler(self, caminho):
        try:
            # com ou sem a marca de ordem de bytes no começo
            with open(caminho, encoding="utf-8-sig") as arquivo:
                colecao = json.load(arquivo)
        except (UnicodeDecodeError, ValueError, RecursionError) as erro:
            raise ArquivoRecusado("O arquivo não é um GeoJSON válido.") from erro
        feicoes = colecao.get("features") if isinstance(colecao, dict) else None
        if not isinstance(feicoes, list) or not feicoes:
            raise ArquivoRecusado("O GeoJSON não traz nenhuma área.")
        self.teto.zerar()
        return [self.area(n, feicao) for n, feicao in enumerate(feicoes, 1)]

    def area(self, numero, feicao):
        propriedades = feicao.get("properties") if isinstance(feicao, dict) else None
        if not isinstance(propriedades, dict):
            raise ArquivoRecusado(f"Área {numero}: faltam as propriedades.")
        zona = str(propriedades.get("zona") or "").strip()
        tipo = self.siglas.ler(str(propriedades.get("tipo") or ""))
        if zona:
            if zona not in self.zonas:
                raise ArquivoRecusado(f"Área {numero}: não há zona com esse endereço.")
            tipo = self.zonas[zona]
        if not tipo:
            raise ArquivoRecusado(
                f"Área {numero}: diga o tipo pela sigla, em “tipo”, ou a zona, em “zona”."
            )
        return AreaDoArquivo(tipo, zona, self.geometria(numero, feicao))

    @classmethod
    def poligono(cls, aneis):
        """Cada parte validada em separado: juntas, o trecho em que duas se sobrepõem viraria
        vazio."""
        return make_valid(shape({"type": "Polygon", "coordinates": aneis}))

    def geometria(self, numero, feicao):
        bruta = feicao.get("geometry")
        if not isinstance(bruta, dict) or bruta.get("type") not in self.FORMAS:
            raise ArquivoRecusado(f"Área {numero}: o contorno não é um polígono.")
        try:
            coordenadas = bruta["coordinates"]
            if bruta["type"] == "Polygon":
                coordenadas = [coordenadas]
            self.teto.somar(
                sum(len(anel) for poligono in coordenadas for anel in poligono)
            )
            valida = Poligonos.de(
                unary_union([self.poligono(aneis) for aneis in coordenadas]),
                area_minima=0,
            )
            self.geojson.conferir_limites(valida)
            return self.geojson.para_utm_de(valida)
        except ArquivoRecusado:
            raise
        except GeometriaRecusada as erro:
            raise ArquivoRecusado(f"Área {numero}: {erro}") from erro
        except (
            TypeError,
            ValueError,
            KeyError,
            IndexError,
            AttributeError,
            ShapelyError,
        ) as erro:
            raise ArquivoRecusado(f"Área {numero}: o contorno está errado.") from erro
