"""O que mudou de um desenho para outro, por área e por tipo
(docs/specs/zoneamento/atualizacao.md, ZON-ATU-016, 020 a 026).

Nada aqui lê o banco: recebe e devolve geometria em UTM.
"""

import math
import statistics
from collections import defaultdict
from dataclasses import dataclass, field

from shapely import STRtree, make_valid
from shapely.ops import unary_union

from cmj.zoneamento.importacao.geometria import Poligonos

SEM_TIPO = ""


@dataclass(frozen=True)
class AreaMudada:
    """Uma área contínua com um tipo no desenho novo e outro no anterior (Value Object).
    ``diverge``: ali o mapa publicado já não era o do desenho anterior. ``zona``: a que o
    arquivo parcial pede como destino."""

    de: str
    para: str
    geometria: object
    diverge: bool = False
    zona: str = ""


@dataclass
class Comparacao:
    """O resultado: as áreas a decidir, as que o mapa já tem e quantas eram só traço."""

    mudancas: list = field(default_factory=list)
    no_mapa: list = field(default_factory=list)
    descartadas: int = 0


class Limpeza:
    """Separa a área que interessa da diferença de traço: o que tem menos de ``largura``
    metros some, e as quinas voltam ao lugar (ZON-ATU-023)."""

    LARGURA = 12.0
    AREA_MINIMA = 1000.0

    def __init__(self, largura=LARGURA, area_minima=AREA_MINIMA):
        self.raio = largura / 2
        self.area_minima = area_minima

    def aberta(self, geometria):
        """A geometria sem as partes finas, com o contorno exato do que sobrou."""
        if geometria.is_empty:
            return geometria
        nucleo = geometria.buffer(-self.raio, join_style="mitre")
        if nucleo.is_empty:
            return nucleo
        # a quina viva do ``mitre`` às vezes cruza a si mesma
        cheia = make_valid(nucleo.buffer(self.raio, join_style="mitre"))
        return cheia.intersection(geometria)

    def partes(self, geometria):
        """As áreas contínuas que sobram, e quantas foram descartadas."""
        achadas = Poligonos.partes(self.aberta(geometria))
        boas = [parte for parte in achadas if parte.area >= self.area_minima]
        brutas = [p for p in Poligonos.partes(geometria) if p.area >= 1]
        finas = sum(1 for p in brutas if not any(p.intersects(b) for b in boas))
        return boas, finas

    def vazia(self, geometria):
        return not self.partes(geometria)[0]


class AreasPorTipo:
    """Um desenho como um conjunto de áreas sem sobreposição, uma por tipo: onde duas se
    sobrepõem, vale a menor, que é a desenhada por dentro da outra (ZON-ATU-020)."""

    def __init__(self, areas):
        """``areas``: pares de sigla e geometria, em qualquer ordem."""
        por_tipo = defaultdict(list)
        ocupada = Poligonos.unir(())
        for tipo, geometria in sorted(areas, key=self.ordem):
            livre = geometria.difference(ocupada)
            if not livre.is_empty:
                por_tipo[tipo].append(livre)
                ocupada = ocupada.union(geometria)
        self.por_tipo = {t: unary_union(partes) for t, partes in por_tipo.items()}
        self.toda = ocupada

    def de(self, tipo):
        return self.por_tipo.get(tipo) or Poligonos.unir(())

    @property
    def tipos(self):
        return sorted(self.por_tipo)

    def com(self, trocas):
        """Outro desenho, com algumas áreas de outro tipo: ``trocas`` são pares de sigla e
        geometria, e sigla vazia tira a área."""
        mudada = unary_union([geometria for _, geometria in trocas])
        areas = [
            (tipo, geometria.difference(mudada))
            for tipo, geometria in self.por_tipo.items()
        ]
        return AreasPorTipo(areas + [(t, g) for t, g in trocas if t != SEM_TIPO])

    @classmethod
    def ordem(cls, area):
        """A menor primeiro. O empate não pode depender da ordem no arquivo."""
        tipo, geometria = area
        return round(geometria.area, 2), tipo, geometria.bounds


@dataclass(frozen=True)
class ZonaNoMapa:
    """Uma zona publicada, como a comparação a vê."""

    chave: str
    tipo: str
    geometria: object
    recortavel: bool
    # a parte que aparece pintada; ``None`` é a geometria inteira
    pintada: object = None
    # a parte que um arquivo lhe deu, em que ela pinta mesmo sobre redação mais nova
    prevalece: object = None

    @property
    def visivel(self):
        return self.geometria if self.pintada is None else self.pintada


class MapaPublicado:
    """O que o mapa tem de cada tipo (ZON-ATU-024): as zonas recortáveis inteiras e as
    desenhadas por cima. Destas, a do tipo que só existe por cima conta inteira; a de um tipo
    que também reparte a cidade, só no que pinta."""

    def __init__(self, zonas):
        self.zonas = {zona.chave: zona for zona in zonas}
        repartem = [zona for zona in zonas if zona.recortavel]
        self.recortaveis = AreasPorTipo([(z.tipo, z.geometria) for z in repartem])
        tipos = {zona.tipo for zona in repartem}
        por_tipo = defaultdict(list)
        for zona in zonas:
            so_o_pintado = not zona.recortavel and zona.tipo in tipos
            por_tipo[zona.tipo].append(
                zona.pintada
                if so_o_pintado and zona.pintada is not None
                else zona.geometria
            )
        self.por_tipo = {t: unary_union(partes) for t, partes in por_tipo.items()}
        # o que as zonas desenhadas por cima mostram
        self.por_cima = [
            (zona.tipo, zona.visivel) for zona in zonas if not zona.recortavel
        ]

    def de(self, tipo):
        return self.por_tipo.get(tipo) or Poligonos.unir(())

    def coberto_por_outro(self, tipo, area):
        """Onde uma zona desenhada por cima mostra outro tipo no lugar deste."""
        return unary_union(
            [
                Poligonos.comum(geometria, area)
                for outro, geometria in self.por_cima
                if outro != tipo
            ]
        )

    def mostrado_por_cima(self, tipo):
        """O que as zonas desenhadas por cima mostram deste tipo."""
        return unary_union([g for outro, g in self.por_cima if outro == tipo])

    def ainda_do_tipo_de_antes(self, area, anterior, menos=SEM_TIPO):
        """Onde uma zona desenhada por cima continua mostrando o tipo que o desenho anterior
        tinha ali: a área só está em dia quando ela também a deixar."""
        return unary_union(
            [
                Poligonos.comum(Poligonos.comum(geometria, anterior.de(tipo)), area)
                for tipo, geometria in self.por_cima
                if tipo != menos
            ]
        )

    def reparte(self, chave):
        return chave in self.zonas and self.zonas[chave].recortavel

    def da_zona(self, chave):
        """O que a zona já tem. A desenhada por cima só tem o que aparece dela."""
        zona = self.zonas[chave]
        return zona.geometria if zona.recortavel else zona.visivel


class ComparadorDeDesenhos:
    """Compara dois desenhos completos, ou um parcial com o mapa, e tira o que o mapa já
    tem."""

    def __init__(self, limpeza=None):
        self.limpeza = limpeza or Limpeza()

    def comparar(self, anterior, novo, mapa):
        """``anterior`` e ``novo``: ``AreasPorTipo``; ``mapa``: ``MapaPublicado``."""
        resultado = Comparacao()
        for tipo in novo.tipos:
            entrou = novo.de(tipo).difference(anterior.de(tipo))
            self.separar(resultado, entrou, tipo, anterior, mapa, mapa.de(tipo))
        saiu = anterior.toda.difference(novo.toda)
        partes, finas = self.limpeza.partes(saiu)
        resultado.descartadas += finas
        for parte in partes:
            # saiu do desenho: só é mudança onde o mapa ainda tem zona
            no_mapa = unary_union(
                [
                    Poligonos.comum(parte, mapa.recortaveis.toda),
                    mapa.ainda_do_tipo_de_antes(parte, anterior),
                ]
            )
            ainda, _ = self.limpeza.partes(no_mapa)
            for pedaco in ainda:
                resultado.mudancas += self.repartir(pedaco, SEM_TIPO, anterior, mapa)
        resultado.mudancas.sort(key=self.tamanho, reverse=True)
        return resultado

    def sobrepor(self, areas, mapa):
        """O arquivo parcial diante do mapa (ZON-ATU-022). ``areas``: cada uma com ``tipo``,
        ``zona`` e ``geometria``. A que diz a zona é comparada com ela, e não com o tipo.
        """
        resultado = Comparacao()
        for (tipo, zona), geometria in self.alvos(areas, mapa):
            tem = mapa.da_zona(zona) if zona else mapa.de(tipo)
            self.separar(
                resultado, geometria, tipo, mapa.recortaveis, mapa, tem, zona=zona
            )
        resultado.mudancas.sort(key=self.tamanho, reverse=True)
        return resultado

    @classmethod
    def alvos(cls, areas, mapa):
        """Cada tipo e zona do arquivo com a área dele. Onde duas áreas se sobrepõem, vale a
        menor, como no desenho completo. A zona desenhada por cima não disputa o chão.
        """
        no_chao, por_cima = [], []
        for area in areas:
            acima = area.zona and not mapa.reparte(area.zona)
            (por_cima if acima else no_chao).append(area)
        alvos = []
        for grupo in (no_chao, *([area] for area in por_cima)):
            repartidas = AreasPorTipo([((a.tipo, a.zona), a.geometria) for a in grupo])
            alvos += [(alvo, repartidas.de(alvo)) for alvo in repartidas.tipos]
        return alvos

    def separar(self, resultado, geometria, tipo, origem, mapa, ja_tem, zona=""):
        """Reparte uma diferença em áreas contínuas, tira o que o mapa já tem e separa o
        resto pelo tipo de antes."""
        partes, finas = self.limpeza.partes(geometria)
        resultado.descartadas += finas
        for parte in partes:
            # por baixo, o mapa pode já ter o tipo novo, e ainda mostrar o de antes
            tem = ja_tem.difference(mapa.ainda_do_tipo_de_antes(parte, origem, tipo))
            falta, _ = self.limpeza.partes(parte.difference(tem))
            if not falta:
                de = self.predominante(parte, origem)
                resultado.no_mapa.append(AreaMudada(de, tipo, parte))
            for pedaco in falta:
                resultado.mudancas += self.repartir(pedaco, tipo, origem, mapa, zona)

    def repartir(self, area, tipo, origem, mapa, zona=""):
        """Uma mudança por tipo de antes e, dentro dele, uma para onde o mapa já não era o
        do desenho de antes (ZON-ATU-026)."""
        mudancas = []
        for de, pedaco in self.por_classe(area, self.classes_da_origem(area, origem)):
            if de == SEM_TIPO:
                iguais = pedaco.difference(mapa.recortaveis.toda)
            else:
                iguais = unary_union(
                    [
                        mapa.recortaveis.de(de).difference(
                            mapa.coberto_por_outro(de, pedaco)
                        ),
                        mapa.mostrado_por_cima(de),
                    ]
                )
            classes = [
                (False, pedaco.intersection(iguais)),
                (True, pedaco.difference(iguais)),
            ]
            mudancas += [
                AreaMudada(de, tipo, parte, diverge=diverge, zona=zona)
                for diverge, parte in self.por_classe(pedaco, classes)
            ]
        return mudancas

    @classmethod
    def classes_da_origem(cls, area, origem):
        return [
            *((tipo, area.intersection(origem.de(tipo))) for tipo in origem.tipos),
            (SEM_TIPO, area.difference(origem.toda)),
        ]

    def por_classe(self, area, classes):
        """Os pedaços da área, um por classe e por parte contínua. Juntos, são a área
        inteira: a lasca que a limpeza tiraria vai com o pedaço vizinho."""
        pedacos = [
            (classe, parte)
            for classe, comum in classes
            for parte in self.limpeza.partes(comum)[0]
        ]
        if not pedacos:
            maior = max(classes, key=self.da_classe)
            return [(maior[0], area)]
        formas = [parte for _, parte in pedacos]
        sobra = area.difference(unary_union(formas))
        indice = STRtree(formas)
        lascas = defaultdict(list)
        for lasca in Poligonos.partes(sobra):
            lascas[int(indice.nearest(lasca))].append(lasca)
        return [
            (classe, unary_union([forma, *lascas[posicao]]))
            for posicao, (classe, forma) in enumerate(pedacos)
        ]

    @classmethod
    def da_classe(cls, classe):
        return classe[1].area

    @classmethod
    def predominante(cls, area, origem):
        """O tipo que mais ocupa a área no desenho de antes; vazio quando não havia."""
        return max(cls.classes_da_origem(area, origem), key=cls.da_classe)[0]

    @classmethod
    def tamanho(cls, mudanca):
        return mudanca.geometria.area


class MedidorDeDeslocamento:
    """Diz se um desenho está fora do lugar em relação a outro (ZON-ATU-016): as hachuras que
    não mudaram de forma deviam estar no mesmo ponto."""

    TOLERANCIA = 2.0
    MESMA_FORMA = 0.0001
    MINIMO_DE_PARES = 3

    def medir(self, anteriores, novas):
        """O deslocamento em metros, ou zero. Cada lista tem hachuras, com ``combinacao`` e
        ``geometria``."""
        distancias = []
        for nova in novas:
            iguais = [velha for velha in anteriores if self.mesma_forma(velha, nova)]
            if iguais:
                centro = nova.geometria.centroid
                pontos = [velha.geometria.centroid for velha in iguais]
                ponto = min(pontos, key=centro.distance)
                distancias.append((centro.x - ponto.x, centro.y - ponto.y))
        if len(distancias) < self.MINIMO_DE_PARES:
            return 0.0
        leste = statistics.median(dx for dx, _ in distancias)
        norte = statistics.median(dy for _, dy in distancias)
        juntas = sum(
            1 for dx, dy in distancias if math.dist((dx, dy), (leste, norte)) < 1
        )
        tudo_andou = juntas > len(distancias) / 2
        deslocamento = math.hypot(leste, norte)
        return deslocamento if tudo_andou and deslocamento > self.TOLERANCIA else 0.0

    def mesma_forma(self, uma, outra):
        a, b = uma.geometria, outra.geometria
        return (
            uma.combinacao == outra.combinacao
            and abs(a.area - b.area) <= a.area * self.MESMA_FORMA
            and abs(a.length - b.length) <= a.length * self.MESMA_FORMA
        )
