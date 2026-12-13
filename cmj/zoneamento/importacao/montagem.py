"""Montagem dos desenhos das zonas a partir do manifesto (docs/specs/zoneamento/dados.md,
ZON-DAD-032, 034, 035, 040 a 044, 050 a 054 e 060)."""

from dataclasses import dataclass, field

from shapely.geometry import Point

from cmj.zoneamento.importacao.geometria import Poligonos


class MontagemInterrompida(Exception):
    """O manifesto não casa com as fontes: nada é gerado."""


@dataclass
class ZonaMontada:
    """Uma zona do manifesto com a geometria em UTM e o que se achou ao montá-la."""

    dados: dict
    geometria: object
    cortes: list = field(default_factory=list)
    diferencas: list = field(default_factory=list)

    @property
    def slug(self):
        return self.dados["slug"]

    @property
    def mosaico(self):
        return self.dados.get("mosaico", True)

    @property
    def prioridade(self):
        """Quem corta quem: a faixa antes da zona, e a menor antes da maior
        (ZON-DAD-035)."""
        return (
            self.dados.get("prioridade", 1 if self.dados.get("faixa") else 2),
            self.geometria.area,
        )


class FontesDoDesenho:
    """As fontes de geometria, uma estratégia por nome de parte do manifesto. Cada método
    recebe a parte e devolve a área em UTM."""

    def __init__(self, base, mapa, tracador, perimetros, espacamentos):
        """``base``: polígonos do CAD; ``mapa``: leitor do PDF; ``perimetros``: função do
        dispositivo aos perímetros por coordenadas."""
        self.base = base
        self.mapa = mapa
        self.areas = mapa.areas()
        self.tracador = tracador
        self.perimetros = perimetros
        self.espacamentos = espacamentos
        self.usados = set()

    def obter(self, parte, zona):
        estrategia = getattr(self, f"de_{parte['fonte']}", None)
        if estrategia is None:
            raise MontagemInterrompida(f"{zona.slug}: fonte desconhecida.")
        return estrategia(parte, zona)

    def de_base(self, parte, zona):
        ponto = Point(parte["ponto"])
        candidatos = [
            posicao
            for posicao, poligono in enumerate(self.base)
            if poligono.contains(ponto)
        ]
        if not candidatos:
            raise MontagemInterrompida(
                f"{zona.slug}: não há polígono da base em {parte['ponto']}."
            )
        # há polígono dentro de polígono: vale o menor
        escolhido = min(candidatos, key=self.area_da_base)
        self.usados.add(escolhido)
        return self.base[escolhido]

    def area_da_base(self, posicao):
        return self.base[posicao].area

    def de_mapa(self, parte, zona):
        ponto = Point(parte["ponto"])
        areas = [a.geometria for a in self.areas if a.geometria.contains(ponto)]
        if not areas:
            raise MontagemInterrompida(
                f"{zona.slug}: não há contorno do mapa em {parte['ponto']}."
            )
        return min(areas, key=self.tamanho)

    def de_hachura(self, parte, zona):
        return self.mapa.coberta(parte["tipo"], self.espacamentos[parte["tipo"]])

    def de_memorial(self, parte, zona):
        return self.tracador.perimetro(parte["vias"])

    def de_via(self, parte, zona):
        """A faixa ao longo do eixo de uma via, para o texto que cita a via e não os
        lotes."""
        return self.tracador.malha.eixo(*parte["vias"]).buffer(parte["distancia"])

    def de_coordenadas(self, parte, zona):
        escolhidos = [
            perimetro
            for perimetro in self.perimetros(parte["dispositivo"])
            if perimetro.nome in parte["perimetros"]
        ]
        if len(escolhidos) != len(parte["perimetros"]):
            raise MontagemInterrompida(f"{zona.slug}: perímetro não achado no texto.")
        for perimetro in escolhidos:
            zona.diferencas.extend(
                f"{perimetro.nome}: {diferenca}" for diferenca in perimetro.diferencas
            )
        return Poligonos.unir(p.geometria for p in escolhidos)

    @classmethod
    def tamanho(cls, geometria):
        return geometria.area


class MontadorDeZonas:
    """Builder: monta cada zona pelas partes do manifesto e resolve o mosaico."""

    CORTE_RELATADO = 1000.0

    def __init__(self, fontes):
        self.fontes = fontes

    def montar(self, manifesto):
        zonas = [self.zona(dados) for dados in manifesto]
        self.conferir_base()
        self.excluir(zonas)
        self.mosaico([zona for zona in zonas if zona.mosaico])
        for zona in zonas:
            zona.geometria = Poligonos.de(zona.geometria, area_minima=20)
            if zona.geometria.is_empty:
                raise MontagemInterrompida(f"{zona.slug}: o desenho ficou vazio.")
        return zonas

    def zona(self, dados):
        zona = ZonaMontada(dados=dict(dados), geometria=None)
        zona.geometria = Poligonos.unir(
            [self.fontes.obter(parte, zona) for parte in dados["partes"]]
        )
        for ponto in dados.get("substitui", ()):
            # a lei reescreveu o perímetro: o polígono da base fica só registrado
            self.fontes.de_base({"ponto": ponto}, zona)
        return zona

    def conferir_base(self):
        """Polígono da base que ninguém usou interrompe a importação (ZON-DAD-034)."""
        sobras = [
            poligono.representative_point().coords[0]
            for posicao, poligono in enumerate(self.fontes.base)
            if posicao not in self.fontes.usados
        ]
        if sobras:
            pontos = ", ".join(f"{x:.0f} {y:.0f}" for x, y in sobras)
            raise MontagemInterrompida(f"Polígonos da base sem zona em: {pontos}.")

    def excluir(self, zonas):
        """Tira de uma zona a área de outras, quando o manifesto manda (``menos``), ou a
        limita à área de outra (``dentro_de``)."""
        por_slug = {zona.slug: zona.geometria for zona in zonas}
        for zona in zonas:
            for slug in zona.dados.get("menos", ()):
                zona.geometria = zona.geometria.difference(por_slug[slug])
            if "dentro_de" in zona.dados:
                zona.geometria = zona.geometria.intersection(
                    por_slug[zona.dados["dentro_de"]]
                )

    def mosaico(self, zonas):
        """As zonas do mosaico não se sobrepõem: a de maior prioridade corta as outras."""
        ordenadas = sorted(zonas, key=self.ordem)
        for posicao, zona in enumerate(ordenadas):
            for outra in ordenadas[posicao + 1 :]:
                comum = zona.geometria.intersection(outra.geometria).area
                if not comum:
                    continue
                outra.geometria = outra.geometria.difference(zona.geometria)
                if comum > self.CORTE_RELATADO:
                    outra.cortes.append((zona.slug, round(comum / 10000, 2)))

    @classmethod
    def ordem(cls, zona):
        return zona.prioridade
