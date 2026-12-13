"""Conferência entre o desenho, o texto e o mapa da Prefeitura
(docs/specs/zoneamento/dados.md, ZON-DAD-065)."""

import re
from collections import defaultdict
from dataclasses import dataclass, field


class ViasCitadas:
    """Acha no texto da lei os nomes de vias e córregos."""

    NOME = (
        r"(?:(?:[A-ZÀ-Ý][\wÀ-ÿ]*\.?|\d+[A-Z]?|d[aeo]s?|[A-Z]\.)"
        r"(?:\s?-\s?(?=[\dA-Z]))?\s?)+"
    )
    VIA = re.compile(
        rf"\b(?:Rua|Avenida|Av\.|Alameda|Al\.|Praça|Viela|Corredor dos|Córrego)\s+{NOME}"
    )
    FIM = re.compile(
        r"\s(?:(?:do|da|no|na)\s)?(?:Setor|Residencial|Bairro|Conjunto|Vila|S\.)\b.*$"
    )
    LIGACAO = re.compile(r"\s(?:d[aeo]s?)$")

    def em(self, texto):
        texto = re.sub(r"\b(rua|avenida|setor)\b", self.maiuscula, texto)
        nomes = []
        for achado in self.VIA.finditer(texto):
            nome = self.FIM.sub("", achado.group(0).strip(" -."))
            nome = self.LIGACAO.sub("", nome).strip()
            if nome and nome not in nomes:
                nomes.append(nome)
        return nomes

    @classmethod
    def maiuscula(cls, achado):
        return achado.group(0).capitalize()


@dataclass
class ConferenciaDaZona:
    """O que a conferência de uma zona achou."""

    zona: object
    hectares: float
    encostam: list = field(default_factory=list)
    longe: list = field(default_factory=list)
    desconhecidas: list = field(default_factory=list)
    no_mapa: list = field(default_factory=list)
    sobre: list = field(default_factory=list)
    avisos: list = field(default_factory=list)


class ConferenteDoDesenho:
    """Compara cada zona com as vias do texto dela, com o mapa da Prefeitura e com as outras
    zonas. Só aponta: quem decide é uma pessoa (ZON-DAD-064)."""

    ENCOSTA = 40.0
    AREA_RELATADA = 5000.0
    # a mesma cor serve a mais de um tipo no mapa
    EQUIVALENTES = {
        "ZR-02": {"ZR-02", "ZES"},
        "ZR-04": {"ZR-04", "ZES"},
        "ZEU": {"ZEU", "ZIUP"},
    }

    def __init__(self, malha, areas, geojson, leitor, vias):
        self.malha = malha
        self.areas = areas
        self.geojson = geojson
        self.leitor = leitor
        self.vias = vias

    def conferir(self, desenhos):
        """``desenhos``: os publicados, com a zona e o tipo."""
        geometrias = [(d, self.geojson.para_utm(d.geometria)) for d in desenhos]
        return [self.zona(d, g, geometrias) for d, g in geometrias]

    def zona(self, desenho, geometria, todas):
        zona = desenho.zona
        texto = self.leitor.da_zona(zona)
        conferencia = ConferenciaDaZona(zona, round(geometria.area / 10000, 1))
        conferencia.avisos.extend(texto.avisos)
        if type(desenho).service.desatualizado(desenho, texto):
            conferencia.avisos.append("O texto mudou depois do desenho.")
        self.comparar_vias(texto, zona, geometria, conferencia)
        conferencia.no_mapa = self.comparar_mapa(zona.tipo.sigla, geometria)
        conferencia.sobre = self.sobreposicoes(desenho, geometria, todas)
        return conferencia

    def comparar_vias(self, texto, zona, geometria, conferencia):
        trechos = texto.trechos or tuple(i.texto for i in texto.memorial)
        contorno = geometria if zona.faixa else geometria.boundary
        for nome in self.vias.em(" ".join(trechos)):
            if not self.malha.tem(nome):
                conferencia.desconhecidas.append(nome)
            elif self.malha.eixo(nome).distance(contorno) <= self.ENCOSTA:
                conferencia.encostam.append(nome)
            else:
                conferencia.longe.append(nome)

    def comparar_mapa(self, tipo, geometria):
        soma = defaultdict(float)
        for area in self.areas:
            if not area.tipo or tipo in self.EQUIVALENTES.get(area.tipo, {area.tipo}):
                continue
            soma[area.tipo] += area.geometria.intersection(geometria).area
        return self.relatadas(soma)

    def sobreposicoes(self, desenho, geometria, todas):
        soma = defaultdict(float)
        for outro, area in todas:
            if outro.zona_id != desenho.zona_id:
                soma[outro.zona.slug] += area.intersection(geometria).area
        return self.relatadas(soma)

    @classmethod
    def relatadas(cls, soma):
        return [
            (nome, round(area / 10000, 1))
            for nome, area in sorted(soma.items(), key=cls.area, reverse=True)
            if area >= cls.AREA_RELATADA
        ]

    @classmethod
    def area(cls, item):
        return item[1]


class RelatorioDaConferencia:
    """O relatório em Markdown, uma seção por zona."""

    def __init__(self, conferencias):
        self.conferencias = conferencias

    def texto(self):
        linhas = ["# Conferência do zoneamento", ""]
        for c in self.conferencias:
            linhas += [f"## {c.zona.nome}", "", f"- Área: {c.hectares} ha"]
            linhas += [f"- Aviso: {aviso}" for aviso in c.avisos]
            linhas += self.lista("Vias do texto que encostam no desenho", c.encostam)
            linhas += self.lista("Vias do texto longe do desenho", c.longe)
            linhas += self.lista("Vias do texto que não estão no mapa", c.desconhecidas)
            linhas += self.areas("No mapa da Prefeitura de 2023 é", c.no_mapa)
            linhas += self.areas("Sobrepõe-se a", c.sobre)
            linhas.append("")
        return "\n".join(linhas)

    @classmethod
    def lista(cls, titulo, nomes):
        return [f"- {titulo}: {', '.join(nomes)}"] if nomes else []

    @classmethod
    def areas(cls, titulo, areas):
        if not areas:
            return []
        return [f"- {titulo}: {', '.join(f'{n} ({a} ha)' for n, a in areas)}"]
