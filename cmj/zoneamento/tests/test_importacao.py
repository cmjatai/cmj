"""Peças da importação: CAD, geodésia, geometria, vias, coordenadas e PDF (ZON-DAD-008, 030 a
033, 041, 050 a 053, 082 e 083)."""

import math
import stat

import pytest
from shapely.geometry import MultiPolygon, Point, Polygon

from cmj.zoneamento.importacao.base import DesenhoBase
from cmj.zoneamento.importacao.cad import (
    ContornoDeHachura,
    ConversorDeDwg,
    FalhaDoCad,
    LeitorDeDxf,
    LimitesDoProcesso,
)
from cmj.zoneamento.importacao.coordenadas import (
    ConferenteDePerimetro,
    LeitorDePerimetros,
)
from cmj.zoneamento.importacao.geodesia import ConversorUtm
from cmj.zoneamento.importacao.geometria import (
    ConversorGeoJson,
    GeometriaRecusada,
    NomeDeVia,
    Poligonos,
)
from cmj.zoneamento.importacao.malha import MalhaViaria, ViaNaoEncontrada
from cmj.zoneamento.importacao.pdf import Encaixe, MapaEmPdf
from cmj.zoneamento.importacao.tracado import Tracador
from cmj.zoneamento.tests.amostras import (
    LESTE,
    NORTE,
    DxfDeTeste,
    MapaDeTeste,
    ViasDeTeste,
    quadrado,
)

pytestmark = pytest.mark.django_db


# geodésia


@pytest.mark.spec("ZON-DAD-033")
@pytest.mark.parametrize(
    "leste, norte, longitude, latitude",
    [
        # referência calculada com o pyproj 3 (EPSG:31982 para EPSG:4674)
        (420854.83, 8022063.90, -51.747133307, -17.887848384),
        (426505.83, 8023081.84, -51.693754907, -17.878845433),
        (405000.00, 8060000.00, -51.895088784, -17.544358385),
    ],
)
def test_conversao_bate_com_a_referencia(leste, norte, longitude, latitude):
    utm = ConversorUtm()
    lon, lat = utm.para_geografica(leste, norte)
    # 1e-8 grau é cerca de um milímetro
    assert lon == pytest.approx(longitude, abs=1e-8)
    assert lat == pytest.approx(latitude, abs=1e-8)
    assert utm.para_utm(lon, lat) == pytest.approx((leste, norte), abs=0.001)


# CAD


@pytest.mark.spec("ZON-DAD-030", "ZON-DAD-083")
def test_leitura_em_fluxo_so_das_camadas_pedidas(tmp_path):
    dxf = (
        DxfDeTeste()
        .texto("ZE", LESTE, NORTE)
        .texto("particular", LESTE, NORTE, camada="OUTRA")
        .gravar(tmp_path / "a.dxf")
    )
    entidades = list(LeitorDeDxf(dxf).entidades({"TEXT"}, {"PTONOTAVEL_TEXTO"}))
    assert [(e.texto, e.ponto) for e in entidades] == [("ZE", (LESTE, NORTE))]


@pytest.mark.spec("ZON-DAD-030")
def test_dxf_passa_sem_conversor(tmp_path):
    dxf = DxfDeTeste().gravar(tmp_path / "a.dxf")
    with ConversorDeDwg(programa="programa-que-nao-existe").dxf(dxf) as caminho:
        assert caminho == dxf


class ConversorFalso:
    """Um programa no lugar do ``dwg2dxf``, para os testes do processo."""

    def __init__(self, pasta, corpo):
        self.programa = pasta / "conversor"
        self.programa.write_text(f"#!/bin/sh\n{corpo}\n")
        self.programa.chmod(self.programa.stat().st_mode | stat.S_IEXEC)
        self.dwg = pasta / "desenho; touch invadido.dwg"
        self.dwg.write_bytes(b"AC1021" + b"\0" * 20)


@pytest.mark.spec("ZON-DAD-030", "ZON-DAD-082")
def test_dwg_vai_ao_conversor_sem_shell_e_a_pasta_some(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    # os dois últimos argumentos são o destino e a origem, e chegam inteiros
    falso = ConversorFalso(tmp_path, 'echo "$5" > "$4"; exit 1')
    with ConversorDeDwg(programa=str(falso.programa)).dxf(falso.dwg) as caminho:
        assert caminho.read_text().strip() == str(falso.dwg)
        pasta = caminho.parent
    assert not pasta.exists()
    assert not (tmp_path / "invadido.dwg").exists()


@pytest.mark.spec("ZON-DAD-082")
@pytest.mark.parametrize(
    "corpo, limite, motivo",
    [("exit 0", 10, "não gerou o DXF"), ("sleep 5", 0.2, "tempo limite")],
)
def test_conversor_que_falha_ou_demora_e_recusado(tmp_path, corpo, limite, motivo):
    falso = ConversorFalso(tmp_path, corpo)
    with pytest.raises(FalhaDoCad, match=motivo):
        with ConversorDeDwg(programa=str(falso.programa), limite=limite).dxf(falso.dwg):
            pass


@pytest.mark.spec("ZON-ATU-086")
def test_conversor_roda_com_limites_e_sem_o_ambiente_da_aplicacao(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("SEGREDO_DE_TESTE", "x")
    corpo = '{ ulimit -t; ulimit -v; ulimit -f; ulimit -c; pwd; env; } > "$4"'
    falso = ConversorFalso(tmp_path, corpo)
    conversor = ConversorDeDwg(programa=str(falso.programa), limite=7)
    with conversor.dxf(falso.dwg) as caminho:
        processador, memoria, saida, despejo, pasta, *ambiente = (
            caminho.read_text().splitlines()
        )
        assert pasta == str(caminho.parent)
    assert (processador, despejo) == ("7", "0")
    assert int(memoria) * 1024 == LimitesDoProcesso.MEMORIA
    # o ``sh`` conta a saída em blocos de 512 bytes
    assert int(saida) * 512 == LimitesDoProcesso.SAIDA
    assert "SEGREDO_DE_TESTE" not in "\n".join(ambiente)
    assert "DATABASE" not in "\n".join(ambiente)


@pytest.mark.spec("ZON-ATU-017", "ZON-ATU-086")
def test_conversor_que_estoura_a_saida_deixa_um_desenho_recusado(tmp_path, monkeypatch):
    monkeypatch.setattr(LimitesDoProcesso.__init__, "__defaults__", (2 * 1024**3, 4096))
    inteiro = DxfDeTeste()
    for posicao in range(200):
        inteiro.hachura("ANSI31", 1, quadrado(200 * posicao, 0))
    caminho = inteiro.gravar(tmp_path / "inteiro.dxf")
    falso = ConversorFalso(tmp_path, f'cat "{caminho}" > "$4"')
    with ConversorDeDwg(programa=str(falso.programa)).dxf(falso.dwg) as dxf:
        assert dxf.stat().st_size == 4096
        with pytest.raises(FalhaDoCad, match="foi cortado"):
            list(LeitorDeDxf(dxf).entidades({"HATCH"}, {"zoneamentos"}))


@pytest.mark.spec("ZON-DAD-082")
def test_sem_conversor_ou_sem_arquivo_a_mensagem_e_clara(tmp_path):
    falso = ConversorFalso(tmp_path, "exit 0")
    with pytest.raises(FalhaDoCad, match="não está instalado"):
        with ConversorDeDwg(programa="programa-que-nao-existe").dxf(falso.dwg):
            pass
    with pytest.raises(FalhaDoCad, match="não encontrado"):
        with ConversorDeDwg().dxf(tmp_path / "nada.dwg"):
            pass


def hachura(tmp_path, *aneis):
    dxf = DxfDeTeste().hachura("ANSI31", 3, *aneis).gravar(tmp_path / "h.dxf")
    entidade = next(LeitorDeDxf(dxf).entidades({"HATCH"}, {"zoneamentos"}))
    return Poligonos.de_aneis(ContornoDeHachura().aneis(entidade))


@pytest.mark.spec("ZON-DAD-031")
def test_hachura_com_linhas_e_vazio_dentro(tmp_path):
    area = hachura(tmp_path, quadrado(0, 0), quadrado(25, 25, 50))
    assert area.area == pytest.approx(10000 - 2500)
    assert not area.contains(Point(LESTE + 50, NORTE + 50))


@pytest.mark.spec("ZON-DAD-031")
def test_hachura_com_curva_de_polilinha(tmp_path):
    # curvatura 1 é meia volta: o lado de baixo vira um semicírculo para fora
    (xa, ya), (xb, yb), (xc, yc), (xd, yd) = quadrado(0, 0)
    vertices = [(xa, ya, 1), (xb, yb, 0), (xc, yc, 0), (xd, yd, 0)]
    area = hachura(tmp_path, {"polilinha": vertices})
    assert area.area == pytest.approx(10000 + math.pi * 50**2 / 2, rel=0.01)


@pytest.mark.spec("ZON-DAD-031")
def test_hachura_com_arco(tmp_path):
    area = hachura(tmp_path, {"circulo": (LESTE, NORTE, 50)})
    assert area.area == pytest.approx(math.pi * 50**2, rel=0.02)


@pytest.mark.spec("ZON-DAD-083")
def test_hachura_fora_do_formato_interrompe_com_mensagem(tmp_path):
    dxf = tmp_path / "ruim.dxf"
    DxfDeTeste().par(0, "HATCH").par(8, "zoneamentos").par(91, 5).gravar(dxf)
    entidade = next(LeitorDeDxf(dxf).entidades({"HATCH"}, {"zoneamentos"}))
    with pytest.raises(FalhaDoCad, match="fora do formato"):
        ContornoDeHachura().aneis(entidade)


@pytest.mark.spec("ZON-DAD-032")
def test_tipo_vem_da_legenda_pelo_padrao_e_pela_cor(tmp_path):
    legenda = LESTE + 5000
    amostra = quadrado(5000, 0, 10), quadrado(5000, 200, 10)
    dxf = (
        DxfDeTeste()
        .texto("ZES", legenda + 50, NORTE + 5)
        .texto("ZR-04", legenda + 50, NORTE + 205)
        .hachura("ANGLE", 3, amostra[0])
        .hachura("ANSI37", 3, amostra[1])
        .hachura("ANGLE", 3, quadrado(0, 0))
        .hachura("ANSI37", 3, quadrado(200, 0))
        .hachura("ANGLE", 30, quadrado(400, 0))
        .gravar(tmp_path / "b.dxf")
    )
    poligonos = DesenhoBase(
        contorno=ContornoDeHachura(),
        camada="zoneamentos",
        camada_da_legenda="PTONOTAVEL_TEXTO",
        legenda_a_partir_de=LESTE + 4000,
    ).ler(dxf)
    # a cor é a mesma nos dois primeiros; a combinação do terceiro não está na legenda
    assert [p.tipo for p in poligonos] == ["ZES", "ZR-04", ""]


# GeoJSON


@pytest.mark.spec("ZON-DAD-008")
def test_lasca_valida_em_metros_e_torta_em_graus_nao_quebra():
    # um vazio a um milímetro da borda: em graus, a borda passa por cima dele
    furo = [(LESTE + x, NORTE + y) for x, y in ((440, 0.001), (560, 0.001), (500, 60))]
    forma = Polygon(quadrado(0, 0, 1000), [furo])
    assert forma.is_valid
    geojson = ConversorGeoJson.from_settings()
    voltou = geojson.para_utm(geojson.para_geojson(forma))
    assert voltou.is_valid and voltou.area == pytest.approx(forma.area, abs=20)


@pytest.mark.spec("ZON-DAD-008")
def test_geojson_vai_e_volta():
    conversor = ConversorGeoJson.from_settings()
    origem = Polygon(quadrado(0, 0))
    geojson = conversor.para_geojson(origem)
    assert geojson["type"] == "MultiPolygon"
    longitude, latitude = geojson["coordinates"][0][0][0]
    assert -51.8 < longitude < -51.6 and -18 < latitude < -17.8
    assert longitude == round(longitude, 7)
    volta = conversor.para_utm(geojson)
    assert volta.symmetric_difference(origem).area < 10


def feicao(*cantos):
    utm = ConversorUtm()
    anel = [list(utm.para_geografica(*canto)) for canto in cantos]
    return {"type": "MultiPolygon", "coordinates": [[anel]]}


@pytest.mark.spec("ZON-DAD-008")
def test_geometria_fora_das_regras_e_recusada():
    a, b, c, d = quadrado(0, 0)
    conferir = ConversorGeoJson.conferir
    assert conferir(feicao(a, b, c, d, a))
    casos = {
        "não é um MultiPolygon": {"type": "Point", "coordinates": [0, 0]},
        "fora do formato": {"type": "MultiPolygon", "coordinates": "x"},
        "vazia": {"type": "MultiPolygon", "coordinates": []},
        "aberto": feicao(a, b, c, d),
        "cruza": feicao(a, c, b, d, a),
        "fora do município": {
            "type": "MultiPolygon",
            "coordinates": [[[[0, 0], [1, 0], [1, 1], [0, 0]]]],
        },
    }
    for motivo, geojson in casos.items():
        with pytest.raises(GeometriaRecusada, match=motivo):
            conferir(geojson)
    with pytest.raises(GeometriaRecusada):
        conferir(None)


# vias e traçado


@pytest.mark.spec("ZON-DAD-053")
@pytest.mark.parametrize(
    "um, outro",
    [
        ("Rua D. Pedro II", "Rua Dom Pedro II"),
        ("Rua D. Maria Angelina", "Rua Dona Maria Angelina"),
        ("Av. Pres. Dutra", "Avenida Presidente Dutra"),
        ("Rua W-07", "RUA W7"),
        ("Rua 02", "Rua 2"),
        ("Rua José de Carvalho", "rua jose carvalho"),
    ],
)
def test_nomes_de_via_comparaveis(um, outro):
    assert NomeDeVia.chave(um) == NomeDeVia.chave(outro)


@pytest.fixture
def malha():
    vias = ViasDeTeste.quarteirao()
    return MalhaViaria.do_osm(vias.elementos, vias.utm)


@pytest.mark.spec("ZON-DAD-041", "ZON-DAD-053")
def test_perimetro_pelas_vias_na_ordem_do_texto(malha):
    area = Tracador(malha).perimetro(
        ["Rua Um", "Rua Dois", "Rua Três", "Rua Dom Pedro II"]
    )
    assert area.area == pytest.approx(10000, rel=0.001)


@pytest.mark.spec("ZON-DAD-053")
def test_ponto_no_roteiro_serve_ao_trecho_sem_via(malha):
    canto = [LESTE + 50, NORTE + 50]
    area = Tracador(malha).perimetro(["Rua Um", "Rua Dois", canto, "Rua Dom Pedro II"])
    # da esquina da Rua Dois com o ponto, reto até a Rua Dom Pedro II
    assert 2000 < area.area < 10000


@pytest.mark.spec("ZON-DAD-053")
def test_via_interrompida_segue_reto_pela_citada():
    vias = (
        ViasDeTeste()
        .via("Rua Um", (0, 0), (40, 0))
        .via("Rua Um", (60, 0), (100, 0))
        .via("Desvio", (40, 0), (40, 30), (60, 30), (60, 0))
    )
    malha = MalhaViaria.do_osm(vias.elementos, vias.utm)
    inicio, fim = Point(LESTE, NORTE), Point(LESTE + 100, NORTE)
    pontos = malha.caminho(inicio, fim, ["Rua Um"])
    assert max(y for _, y in pontos) == pytest.approx(NORTE, abs=0.1)


@pytest.mark.spec("ZON-DAD-043", "ZON-DAD-053")
def test_via_que_nao_existe_ou_nao_encosta_interrompe(malha):
    with pytest.raises(ViaNaoEncontrada, match="Rua Quatro"):
        Tracador(malha).perimetro(["Rua Um", "Rua Quatro", "Rua Dois"])
    longe = ViasDeTeste.quarteirao().via("Rua Longe", (900, 900), (950, 900))
    malha = MalhaViaria.do_osm(longe.elementos, longe.utm)
    with pytest.raises(ViaNaoEncontrada, match="não se encontram"):
        malha.esquina(["Rua Um"], ["Rua Longe"])


# coordenadas


class PerimetroDeTeste:
    """O texto de um perímetro por coordenadas, com os lados conferindo ou não."""

    def __init__(self, cantos, hectares):
        self.cantos = [*cantos, cantos[0]]
        self.hectares = hectares

    @classmethod
    def numero(cls, valor, casas=2):
        inteiro, decimal = f"{valor:,.{casas}f}".split(".")
        return f"{inteiro.replace(',', '.')},{decimal}"

    def texto(self, estraga=None):
        partes = []
        for indice, (x, y) in enumerate(self.cantos):
            if indice:
                xa, ya = self.cantos[indice - 1]
                azimute = math.degrees(math.atan2(x - xa, y - ya)) % 360
                distancia = math.dist((xa, ya), (x, y))
                partes.append(
                    f"deste, segue com azimute de {int(azimute)}°00'00\" e distância de "
                    f"{self.numero(distancia)} m., até o "
                )
            if indice == estraga:
                y += 200
            partes.append(
                f"vértice P{indice % 4 + 1:02d} , de coordenadas N {self.numero(y)} m. "
                f"e E {self.numero(x)} m .; "
            )
        declarada = self.numero(self.hectares, 3)
        return f"{''.join(partes)} perfazendo uma área total de {declarada}ha."


@pytest.mark.spec("ZON-DAD-050", "ZON-DAD-051")
def test_perimetro_por_coordenadas_sem_diferenca():
    texto = "ÁREA 01 - " + PerimetroDeTeste(quadrado(0, 0), 1.0).texto()
    texto += " ÁREA 02 - " + PerimetroDeTeste(quadrado(500, 0, 200), 4.0).texto()
    perimetros = LeitorDePerimetros().ler(texto)
    assert [p.nome for p in perimetros] == ["Área 1", "Área 2"]
    for perimetro, hectares in zip(perimetros, (1.0, 4.0)):
        assert ConferenteDePerimetro().conferir(perimetro).diferencas == []
        assert perimetro.hectares == pytest.approx(hectares)


@pytest.mark.spec("ZON-DAD-051")
def test_vertice_trocado_e_area_errada_saem_na_conferencia():
    texto = PerimetroDeTeste(quadrado(0, 0), 10.0).texto(estraga=2)
    (perimetro,) = LeitorDePerimetros().ler(texto)
    diferencas = ConferenteDePerimetro().conferir(perimetro).diferencas
    assert diferencas[0] == "P03: 200.0 m entre a coordenada e o lado descrito"
    assert diferencas[-1].startswith("área de") and "10.0000 ha" in diferencas[-1]


# PDF


LARANJA, MARROM = (255, 127, 0), (255, 191, 0)


@pytest.fixture
def mapa(tmp_path):
    folha = MapaDeTeste()
    folha.zona(quadrado(0, 100), LARANJA).zona(quadrado(200, 100), MARROM)
    folha.zona(quadrado(400, 100), LARANJA, contorno=(0, 0, 0))
    folha.linha([*quadrado(600, 100), quadrado(600, 100)[0]], (0, 0, 0))
    folha.linha([*quadrado(0, 300), quadrado(0, 300)[0]], LARANJA, camada="outra")
    return MapaEmPdf(
        folha.gravar(tmp_path / "mapa.pdf"),
        encaixe=Encaixe(**folha.encaixe),
        cores={LARANJA: "ZE", MARROM: "ZI"},
        camada="zoneamentos",
        limite_da_legenda=10000,
    )


@pytest.mark.spec("ZON-DAD-041", "ZON-DAD-053")
def test_areas_do_mapa_com_o_tipo_da_hachura(mapa):
    areas = sorted(mapa.areas(), key=lambda a: a.geometria.centroid.x)
    # a camada "outra" fica fora, e o contorno sem hachura sai sem tipo
    assert [a.tipo for a in areas] == ["ZE", "ZI", "ZE", ""]
    for area, x in zip(areas, (0, 200, 400, 600)):
        esperado = Polygon(quadrado(x, 100))
        assert area.geometria.symmetric_difference(esperado).area < 450


@pytest.mark.spec("ZON-DAD-053")
def test_area_refeita_pela_hachura(mapa):
    coberta = mapa.coberta("ZI", 10)
    assert isinstance(coberta, MultiPolygon)
    assert coberta.area == pytest.approx(80 * 96, rel=0.1)
