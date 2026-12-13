"""Montagem das zonas pelo manifesto e conferência (ZON-DAD-034, 035, 040, 041, 043, 044,
053, 054, 060, 065 e 084)."""

import json

import pytest
from shapely.geometry import Polygon

from cmj.zoneamento.importacao.conferencia import ViasCitadas
from cmj.zoneamento.importacao.geometria import Poligonos
from cmj.zoneamento.importacao.malha import MalhaViaria, ViaNaoEncontrada
from cmj.zoneamento.importacao.montagem import (
    FontesDoDesenho,
    MontadorDeZonas,
    MontagemInterrompida,
)
from cmj.zoneamento.importacao.pdf import AreaDoMapa
from cmj.zoneamento.importacao.tracado import Tracador
from cmj.zoneamento.services.s_dados import DadosVersionados
from cmj.zoneamento.tests.amostras import LESTE, NORTE, ViasDeTeste, quadrado

pytestmark = pytest.mark.django_db


class MapaFalso:
    def __init__(self, *areas):
        self._areas = [AreaDoMapa(t, Polygon(p)) for t, p in areas]

    def areas(self):
        return self._areas

    def coberta(self, tipo, espacamento):
        return Poligonos.unir(a.geometria for a in self._areas if a.tipo == tipo)


def ponto(x, y):
    return [LESTE + x, NORTE + y]


class Cenario:
    """Uma base com uma zona grande e uma faixa que invade dois metros dela."""

    def __init__(self):
        vias = ViasDeTeste.quarteirao()
        self.base = [Polygon(quadrado(0, 0, 400)), Polygon(quadrado(398, 0, 100))]
        self.mapa = MapaFalso(("ZE", quadrado(100, 100, 50)), ("ZIA", quadrado(900, 0)))
        self.malha = MalhaViaria.do_osm(vias.elementos, vias.utm)

    def montar(self, *manifesto):
        fontes = FontesDoDesenho(
            base=[Poligonos.de(p) for p in self.base],
            mapa=self.mapa,
            tracador=Tracador(self.malha),
            perimetros=lambda dispositivo: [],
            espacamentos={"ZIA": 10},
        )
        zonas = MontadorDeZonas(fontes).montar(manifesto)
        return {zona.slug: zona for zona in zonas}


GRANDE = {"slug": "grande", "partes": [{"fonte": "base", "ponto": ponto(50, 50)}]}
FAIXA = {
    "slug": "faixa",
    "faixa": True,
    "partes": [{"fonte": "base", "ponto": ponto(450, 50)}],
}


@pytest.fixture
def cenario():
    return Cenario()


@pytest.mark.spec("ZON-DAD-035")
def test_faixa_corta_a_zona(cenario):
    zonas = cenario.montar(GRANDE, FAIXA)
    assert zonas["faixa"].geometria.area == pytest.approx(10000)
    assert zonas["grande"].geometria.area == pytest.approx(160000 - 200)
    # corte de 200 metros quadrados é traço: não sai no relatório
    assert zonas["grande"].cortes == []


@pytest.mark.spec("ZON-DAD-034")
def test_poligono_da_base_sem_zona_interrompe(cenario):
    with pytest.raises(MontagemInterrompida, match="sem zona em: 4234"):
        cenario.montar(GRANDE)


@pytest.mark.spec("ZON-DAD-034", "ZON-DAD-043")
@pytest.mark.parametrize(
    "parte",
    [
        {"fonte": "base", "ponto": ponto(-500, -500)},
        {"fonte": "mapa", "ponto": ponto(-500, -500)},
        {"fonte": "coordenadas", "dispositivo": 1, "perimetros": ["Área 1"]},
        {"fonte": "outra"},
    ],
)
def test_parte_que_nao_casa_com_a_fonte_interrompe(cenario, parte):
    with pytest.raises(MontagemInterrompida):
        cenario.montar(GRANDE, FAIXA, {"slug": "x", "partes": [parte]})


@pytest.mark.spec("ZON-DAD-040", "ZON-DAD-041")
def test_ajuste_de_lei_posterior_tira_a_area_da_zona(cenario):
    ajuste = {
        "slug": "ajuste",
        "faixa": True,
        "prioridade": 0,
        "partes": [{"fonte": "mapa", "ponto": ponto(120, 120)}],
    }
    zonas = cenario.montar(GRANDE, FAIXA, ajuste)
    assert zonas["ajuste"].geometria.area == pytest.approx(2500)
    assert zonas["grande"].geometria.area == pytest.approx(160000 - 200 - 2500)
    assert zonas["grande"].cortes == [("ajuste", 0.25)]


@pytest.mark.spec("ZON-DAD-040")
def test_perimetro_reescrito_substitui_o_da_base(cenario):
    novo = {
        "slug": "nova",
        "partes": [{"fonte": "mapa", "ponto": ponto(120, 120)}],
        "substitui": [ponto(450, 50)],
    }
    zonas = cenario.montar(GRANDE, novo)
    assert zonas["nova"].geometria.area == pytest.approx(2500)


@pytest.mark.spec("ZON-DAD-009", "ZON-DAD-053")
def test_zona_fora_do_mosaico_nao_corta_nem_e_cortada(cenario):
    sobre = {
        "slug": "sobre",
        "mosaico": False,
        "partes": [
            {
                "fonte": "memorial",
                "vias": ["Rua Um", "Rua Dois", "Rua Três", "Rua Dom Pedro II"],
            }
        ],
    }
    zonas = cenario.montar(GRANDE, FAIXA, sobre)
    assert zonas["sobre"].geometria.area == pytest.approx(10000, rel=0.001)
    assert zonas["grande"].geometria.area == pytest.approx(160000 - 200)


@pytest.mark.spec("ZON-DAD-041")
def test_faixa_ao_longo_da_via_dentro_de_outra_zona(cenario):
    via = {
        "slug": "via",
        "faixa": True,
        "prioridade": 0,
        "dentro_de": "grande",
        "partes": [{"fonte": "via", "vias": ["Rua Três"], "distancia": 10}],
    }
    area = cenario.montar(GRANDE, FAIXA, via)["via"].geometria
    # da divisa da zona ao fim da via, com a ponta arredondada
    assert area.area == pytest.approx(150 * 20 + 157, rel=0.02)
    via["partes"][0]["vias"] = ["Rua Nenhuma"]
    with pytest.raises(ViaNaoEncontrada):
        cenario.montar(GRANDE, FAIXA, via)


@pytest.mark.spec("ZON-DAD-053")
def test_zona_que_o_mapa_nao_contorna_vem_da_hachura(cenario):
    zia = {"slug": "zia", "partes": [{"fonte": "hachura", "tipo": "ZIA"}]}
    assert cenario.montar(GRANDE, FAIXA, zia)["zia"].geometria.area == 10000


# os dados versionados


@pytest.fixture(scope="module")
def dados():
    return DadosVersionados.from_settings()


@pytest.mark.spec("ZON-DAD-060", "ZON-DAD-084")
def test_geojson_versionado_so_tem_o_previsto(dados):
    colecao = dados.desenhos
    assert set(colecao) == {"type", "features"}
    for feicao in colecao["features"]:
        assert set(feicao) == {"type", "properties", "geometry"}
        assert set(feicao["properties"]) == {"slug", "origem", "hectares"}
    slugs = [f["properties"]["slug"] for f in colecao["features"]]
    assert slugs == [zona["slug"] for zona in dados.zonas]
    assert len(slugs) == len(set(slugs))


@pytest.mark.spec("ZON-DAD-005", "ZON-DAD-010")
def test_nome_traz_o_paragrafo_e_faixa_traz_a_citacao(dados):
    nomes = [zona["nome"] for zona in dados.zonas]
    assert len(nomes) == len(set(nomes))
    for zona in dados.zonas:
        if zona["dispositivo"] and zona["tipo"] not in ("ZIPQ",):
            assert "(§ " in zona["nome"], zona["slug"]
        assert bool(zona.get("citacao")) == zona.get("faixa", False)


@pytest.mark.spec("ZON-DAD-040", "ZON-DAD-044")
def test_ajuste_diz_a_lei_e_corta_antes_da_base(dados):
    ajustes = [zona for zona in dados.zonas if zona.get("leis")]
    assert len(ajustes) >= 14
    for zona in ajustes:
        assert all(lei.startswith("Lei Ordinária nº ") for lei in zona["leis"])
        # corta as outras, ou é desenhada por cima sem cortar nenhuma
        assert zona.get("mosaico") is False or zona["prioridade"] == 0


@pytest.mark.spec("ZON-DAD-054")
def test_area_sem_amparo_no_texto_e_divergente_e_explicada(dados):
    sem_texto = [zona for zona in dados.zonas if zona["dispositivo"] is None]
    assert len(sem_texto) == 4
    for zona in sem_texto:
        assert zona["conferencia"] == "divergente"
        assert zona["observacao"]


@pytest.mark.spec("ZON-DAD-050", "ZON-DAD-052")
def test_zeia_diz_de_que_redacao_vem_as_coordenadas(dados):
    (zeia,) = [zona for zona in dados.zonas if zona["tipo"] == "ZEIA"]
    (parte,) = zeia["partes"]
    assert parte["fonte"] == "coordenadas"
    # a Área 2 saiu na redação vigente
    assert parte["perimetros"] == ["Área 1", *(f"Área {n}" for n in range(3, 8))]
    assert "redação de 2014" in zeia["observacao"]


@pytest.mark.spec("ZON-DAD-003")
def test_todo_tipo_usado_existe_uma_vez(dados):
    siglas = [tipo["sigla"] for tipo in dados.tipos]
    assert len(siglas) == len(set(siglas))
    assert {zona["tipo"] for zona in dados.zonas} == set(siglas)
    grupos = {tipo["sigla"]: tipo["grupo"] for tipo in dados.tipos}
    assert [s for s, g in grupos.items() if g == "outras"] == ["ZIPQ"]


@pytest.mark.spec("ZON-DAD-060")
def test_gravar_deixa_uma_zona_por_linha(tmp_path):
    feicao = {"type": "Feature", "properties": {"slug": "a"}, "geometry": None}
    DadosVersionados(tmp_path).gravar_desenhos(
        {"type": "FeatureCollection", "features": [feicao, feicao]}
    )
    texto = (tmp_path / "zonas.geojson").read_text("utf-8")
    assert len(texto.splitlines()) == 3
    assert json.loads(texto)["features"] == [feicao, feicao]


@pytest.mark.spec("ZON-DAD-065")
def test_vias_citadas_no_texto():
    texto = (
        "começa no alinhamento da Rua Dep. Manoel da Costa Lima e segue pela rua 107 do "
        "Setor Cordeiro até a Av. 7 de Setembro, daí ao Córrego Jataí, virando na Rua W-5 "
        "até a Rua 107"
    )
    assert ViasCitadas().em(texto) == [
        "Rua Dep. Manoel da Costa Lima",
        "Rua 107",
        "Av. 7 de Setembro",
        "Córrego Jataí",
        "Rua W-5",
    ]
