"""A malha em que os traçados e os recortes se apoiam: as vias e os córregos com nome
(docs/specs/zoneamento/dados.md, ZON-DAD-041, 053 e 065)."""

import heapq
import math
from collections import defaultdict
from functools import partial

from shapely.geometry import LineString, MultiLineString, Point
from shapely.ops import nearest_points

from cmj.zoneamento.importacao.geometria import NomeDeVia


class ViaNaoEncontrada(LookupError):
    """A via citada não existe na malha, ou não encosta na seguinte."""


class MalhaViaria:
    """Repository das vias e córregos com nome, em UTM, com o caminho entre duas esquinas."""

    DISTANCIA_DE_ESQUINA = 60.0
    # percorrer uma via que não é a citada custa mais: só para vencer uma falha do mapa
    DESVIO = 8.0

    def __init__(self, vias):
        """``vias``: pares ``(nome, pontos em UTM)``."""
        self.por_nome = defaultdict(list)
        self.vizinhos = defaultdict(list)
        for nome, pontos in vias:
            pontos = [(round(x, 2), round(y, 2)) for x, y in pontos]
            if len(pontos) < 2:
                continue
            chave = NomeDeVia.chave(nome)
            self.por_nome[chave].append(LineString(pontos))
            for a, b in zip(pontos, pontos[1:]):
                distancia = math.dist(a, b)
                self.vizinhos[a].append((b, distancia, chave))
                self.vizinhos[b].append((a, distancia, chave))

    @classmethod
    def do_osm(cls, elementos, utm):
        """Das vias e cursos d'água de uma resposta do Overpass, com a geometria."""
        vias = []
        for elemento in elementos:
            marcas = elemento.get("tags", {})
            pontos = [
                utm.para_utm(p["lon"], p["lat"]) for p in elemento.get("geometry", ())
            ]
            for marca in ("name", "alt_name", "old_name"):
                for nome in marcas.get(marca, "").split(";"):
                    if nome.strip():
                        vias.append((nome.strip(), pontos))
        return cls(vias)

    def tem(self, nome):
        return NomeDeVia.chave(nome) in self.por_nome

    def eixo(self, *nomes):
        """O eixo de uma via, que pode ter mais de um nome no mapa."""
        linhas = [
            linha for nome in nomes for linha in self.por_nome[NomeDeVia.chave(nome)]
        ]
        if not linhas:
            raise ViaNaoEncontrada(f"Via sem eixo na malha: {' / '.join(nomes)}")
        return MultiLineString(linhas)

    def esquina(self, uma, outra, perto=None):
        """O encontro de duas vias, cada uma como lista de nomes. Com mais de um encontro,
        o mais próximo de ``perto``."""
        a, b = self.eixo(*uma), self.eixo(*outra)
        encontros = self.pontos(a.intersection(b))
        if not encontros:
            p, q = nearest_points(a, b)
            if p.distance(q) > self.DISTANCIA_DE_ESQUINA:
                raise ViaNaoEncontrada(
                    f"{uma[0]} e {outra[0]} não se encontram "
                    f"({p.distance(q):.0f} m de distância)"
                )
            encontros = [p]
        if perto is None:
            return encontros[0]
        return min(encontros, key=perto.distance)

    @classmethod
    def pontos(cls, geometria):
        if geometria.is_empty:
            return []
        if geometria.geom_type == "Point":
            return [geometria]
        if hasattr(geometria, "geoms"):
            return [p for parte in geometria.geoms for p in cls.pontos(parte)]
        return [Point(geometria.coords[0]), Point(geometria.coords[-1])]

    def no(self, ponto, chaves):
        """O nó da malha mais próximo do ponto, entre os das vias dadas."""
        candidatos = [
            coordenada
            for chave in chaves
            for linha in self.por_nome[chave]
            for coordenada in linha.coords
        ]
        return min(candidatos, key=partial(math.dist, ponto.coords[0]))

    def caminho(self, inicio, fim, via):
        """Os pontos de uma esquina à outra seguindo a via: o menor caminho, com a via citada
        a custo menor que as outras. Onde a via está interrompida no mapa, como num córrego, o
        desvio por outras serve só para achar a retomada, e o traçado segue reto até ela.
        """
        chaves = {NomeDeVia.chave(nome) for nome in via}
        origem, destino = self.no(inicio, chaves), self.no(fim, chaves)
        custos, anteriores, fila = {origem: 0.0}, {}, [(0.0, origem)]
        while fila:
            custo, no = heapq.heappop(fila)
            if no == destino:
                break
            if custo > custos[no]:
                continue
            for vizinho, distancia, chave in self.vizinhos[no]:
                novo = custo + distancia * (1 if chave in chaves else self.DESVIO)
                if novo < custos.get(vizinho, math.inf):
                    custos[vizinho] = novo
                    anteriores[vizinho] = (no, chave in chaves)
                    heapq.heappush(fila, (novo, vizinho))
        if destino not in custos:
            return [inicio.coords[0], fim.coords[0]]
        pontos, atual, na_via = [destino], destino, True
        while atual != origem:
            atual, pela_via = anteriores[atual]
            if pela_via and not na_via:
                # fim do desvio: entra o nó em que a via citada foi retomada
                pontos.append(ultimo)
            if pela_via:
                pontos.append(atual)
            ultimo, na_via = atual, pela_via
        pontos.append(origem)
        return [inicio.coords[0], *reversed(pontos), fim.coords[0]]
