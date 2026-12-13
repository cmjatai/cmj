"""Amostras pequenas e fictícias para os testes do zoneamento (ZON-ROT-025)."""

import json
from datetime import date

import pymupdf
from model_bakery import baker

from cmj.zoneamento.importacao.geodesia import ConversorUtm
from sapl.compilacao.models import Dispositivo, TextoArticulado

# um canto da cidade, em UTM, para as geometrias caírem dentro do município
LESTE, NORTE = 423000.0, 8021000.0


def quadrado(x, y, lado=100.0):
    """Os cantos de um quadrado, a partir do canto de baixo à esquerda da amostra."""
    x, y = LESTE + x, NORTE + y
    return [(x, y), (x + lado, y), (x + lado, y + lado), (x, y + lado)]


class DxfDeTeste:
    """Escreve um DXF mínimo, com a quebra de linha dentro de texto que o conversor deixa."""

    COMECO = ["  0", "SECTION", "  2", "ENTITIES"]

    def __init__(self):
        self.linhas = [*self.COMECO]
        self.blocos = []

    def par(self, codigo, valor):
        self.linhas += [f"{codigo:>3}", str(valor)]
        return self

    def texto(self, texto, x, y, camada="PTONOTAVEL_TEXTO"):
        self.par(0, "TEXT").par(8, camada).par(10, x).par(20, y).par(1, texto)
        return self

    def bloco(self, nome, conteudo):
        """Define um bloco com as entidades de outro ``DxfDeTeste``."""
        self.blocos += ["  0", "BLOCK", "  8", "0", "  2", nome]
        self.blocos += [*conteudo.linhas[len(self.COMECO) :], "  0", "ENDBLK"]
        return self

    def inserir(self, nome, camada="0"):
        return self.par(0, "INSERT").par(8, camada).par(2, nome).par(10, 0).par(20, 0)

    def hachura(
        self, padrao, cor, *aneis, camada="zoneamentos", exata=None, prancha=False
    ):
        """Cada anel: lista de pontos (linhas) ou ``{"polilinha": [(x, y, curva)]}`` ou
        ``{"circulo": (x, y, raio)}``. ``exata``: a cor sem arredondar."""
        self.par(0, "HATCH")
        if prancha:
            self.par(67, 1)
        self.par(8, camada).par(62, cor)
        if exata is not None:
            self.par(420, exata)
        self.par(2, padrao)
        self.par(91, len(aneis))
        for anel in aneis:
            if isinstance(anel, list):
                self.par(92, 1).par(93, len(anel))
                for (xa, ya), (xb, yb) in zip(anel, anel[1:] + anel[:1]):
                    self.par(72, 1).par(10, xa).par(20, ya).par(11, xb).par(21, yb)
            elif "polilinha" in anel:
                self.par(92, 2).par(72, 1).par(73, 1).par(93, len(anel["polilinha"]))
                for x, y, curva in anel["polilinha"]:
                    self.par(10, x).par(20, y).par(42, curva)
            else:
                x, y, raio = anel["circulo"]
                self.par(92, 1).par(93, 1).par(72, 2).par(10, x).par(20, y)
                self.par(40, raio).par(50, 0).par(51, 360).par(73, 1)
        self.par(97, 0)
        return self

    def gravar(self, caminho):
        blocos = ["  0", "SECTION", "  2", "BLOCKS", *self.blocos, "  0", "ENDSEC"]
        linhas = [
            *blocos,
            *self.linhas,
            "  0",
            "MTEXT",
            "  1",
            "texto",
            "partido em linhas",
        ]
        linhas += ["  0", "ENDSEC", "  0", "EOF"]
        caminho.write_text("\n".join(linhas) + "\n", "utf-8")
        return caminho


class CidadeEmDxf(DxfDeTeste):
    """Um desenho da Prefeitura: as áreas de cada tipo e a legenda, com uma hachura por tipo.
    ``fora_da_legenda``: os tipos que a legenda não explica."""

    LEGENDA = ("ZR-01", "ZR-02", "ZR-03", "ZE", "ZI")

    def __init__(self, areas, fora_da_legenda=(), camada="zoneamentos", legenda=True):
        super().__init__()
        self.camada = camada
        for tipo, cantos in areas:
            self.hachura("ANSI31", self.cor(tipo), cantos, camada=camada)
        for linha, tipo in enumerate(self.LEGENDA if legenda else ()):
            if tipo in fora_da_legenda:
                continue
            y = 5000 + 200 * linha
            self.hachura("ANSI31", self.cor(tipo), quadrado(-900, y), camada=camada)
            self.texto(tipo, LESTE - 780, NORTE + y + 40, camada="LEGENDA")

    @classmethod
    def cor(cls, tipo):
        return cls.LEGENDA.index(tipo) + 1


class MapaDeTeste:
    """Um PDF vetorial com a camada de zoneamento. Um ponto da página é um metro, e a origem
    da página fica no canto de cima à esquerda da amostra."""

    ALTURA = 600.0

    def __init__(self):
        self.documento = pymupdf.open()
        self.pagina = self.documento.new_page(width=800, height=self.ALTURA)
        self.camadas = {
            nome: self.documento.add_ocg(nome) for nome in ("zoneamentos", "outra")
        }

    def ponto(self, x, y):
        return pymupdf.Point(x - LESTE, self.ALTURA - (y - NORTE))

    def linha(self, pontos, cor, camada="zoneamentos"):
        forma = self.pagina.new_shape()
        forma.draw_polyline([self.ponto(*p) for p in pontos])
        forma.finish(
            color=[c / 255 for c in cor],
            width=0.5,
            oc=self.camadas[camada],
            closePath=False,
        )
        forma.commit()
        return self

    def zona(self, cantos, cor, contorno=(255, 0, 255)):
        self.linha([*cantos, cantos[0]], contorno)
        (xa, ya), _, (xb, yb), _ = cantos
        for passo in range(1, 10):
            x = xa + (xb - xa) * passo / 10
            self.linha([(x, ya + 2), (x, yb - 2)], cor)
        return self

    def gravar(self, caminho):
        self.documento.save(caminho)
        return caminho

    @property
    def encaixe(self):
        return {
            "escala": 1.0,
            "rotacao": 0.0,
            "leste": LESTE,
            "norte": NORTE + self.ALTURA,
        }


class ViasDeTeste:
    """Um quarteirão de ruas no formato da resposta do Overpass."""

    def __init__(self):
        self.utm = ConversorUtm()
        self.elementos = []

    def via(self, nome, *pontos, **marcas):
        geometria = []
        for x, y in pontos:
            lon, lat = self.utm.para_geografica(LESTE + x, NORTE + y)
            geometria.append({"lon": lon, "lat": lat})
        self.elementos.append(
            {"tags": {"name": nome, "highway": "x", **marcas}, "geometry": geometria}
        )
        return self

    @classmethod
    def quarteirao(cls):
        return (
            cls()
            .via("Rua Um", (-50, 0), (0, 0), (100, 0), (150, 0))
            .via("Rua Dois", (100, -50), (100, 0), (100, 100), (100, 150))
            .via("Rua Três", (150, 100), (100, 100), (0, 100), (-50, 100))
            .via("Rua Dom Pedro II", (0, 150), (0, 100), (0, 0), (0, -50))
        )

    def gravar(self, caminho):
        caminho.write_text(json.dumps({"elements": self.elementos}), "utf-8")
        return caminho


class LeiDeTeste:
    """Uma lei articulada com parágrafos e itens, como o Art. 5º."""

    INICIO = date(2010, 6, 28)

    def __init__(self, numero="3068", ano=2010):
        self.ta = baker.make(
            TextoArticulado, numero=numero, ano=ano, data=date(ano, 6, 28)
        )
        self.ordem = 0

    def dispositivo(self, rotulo, texto, pai=None, **campos):
        self.ordem += 1000
        padrao = {
            "inicio_vigencia": self.INICIO,
            "inicio_eficacia": self.INICIO,
            "fim_vigencia": None,
            "inconstitucionalidade": False,
            "ta_publicado": None,
            "dispositivo_subsequente": None,
            "dispositivo_substituido": None,
        }
        return baker.make(
            Dispositivo,
            ta=self.ta,
            ordem=self.ordem,
            rotulo=rotulo,
            texto=texto,
            dispositivo_pai=pai,
            **{**padrao, **campos},
        )

    def alteradora(self, numero, ano):
        return baker.make(TextoArticulado, numero=numero, ano=ano, data=date(ano, 1, 1))

    def substituir(self, antigo, texto, lei, inicio, **campos):
        novo = self.dispositivo(
            antigo.rotulo,
            texto,
            antigo.dispositivo_pai,
            ta_publicado=lei,
            inicio_vigencia=inicio,
            dispositivo_substituido=antigo,
            **campos,
        )
        Dispositivo.objects.filter(pk=antigo.pk).update(
            fim_vigencia=inicio, dispositivo_subsequente=novo
        )
        antigo.refresh_from_db()
        return novo
