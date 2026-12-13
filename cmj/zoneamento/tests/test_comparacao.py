"""O que mudou entre dois desenhos, a legenda e a leitura do arquivo enviado
(docs/specs/zoneamento/atualizacao.md)."""

import json
import math

import pytest
from shapely.geometry import Polygon, box
from shapely.ops import unary_union

from cmj.zoneamento.importacao.cad import FalhaDoCad, LeitorDeDxf
from cmj.zoneamento.importacao.comparacao import (
    AreasPorTipo,
    ComparadorDeDesenhos,
    Limpeza,
    MapaPublicado,
    MedidorDeDeslocamento,
    ZonaNoMapa,
)
from cmj.zoneamento.importacao.geometria import ConversorGeoJson, Poligonos
from cmj.zoneamento.importacao.legenda import Amostra, SiglaDoTipo, TiposDasHachuras
from cmj.zoneamento.importacao.leitura import (
    AreaDoArquivo,
    ArquivoRecusado,
    HachuraLida,
    LeitorDeGeoJson,
    LeitorDoDesenho,
    TetoDoArquivo,
)
from cmj.zoneamento.tests.amostras import LESTE, NORTE, DxfDeTeste, quadrado

pytestmark = pytest.mark.django_db

SIGLAS = ("ZR-01", "ZR-02", "ZR-03", "ZE", "ZES", "ZI")


def area(x, y, largura, altura=None):
    x, y = LESTE + x, NORTE + y
    return box(x, y, x + largura, y + (altura or largura))


def desenho(**tipos):
    """Um desenho pelos tipos, com ``_`` no lugar do hífen da sigla."""
    return AreasPorTipo(
        (tipo.replace("_", "-"), geometria)
        for tipo, geometrias in tipos.items()
        for geometria in (geometrias if isinstance(geometrias, list) else [geometrias])
    )


def resumo(comparacao):
    return [
        (m.de, m.para, round(m.geometria.area / 10000, 2)) for m in comparacao.mudancas
    ]


def mapa(desenho):
    """Um mapa em que cada tipo é uma zona recortável."""
    return MapaPublicado(
        [ZonaNoMapa(tipo, tipo, desenho.de(tipo), True) for tipo in desenho.tipos]
    )


def outra_ze():
    return ZonaNoMapa("ze", "ZE", area(5000, 0, 100), True)


def hachura(x, y, lado):
    return HachuraLida("ANSI31|1", area(x, y, lado))


@pytest.fixture
def comparador():
    return ComparadorDeDesenhos()


# --- Comparação ------------------------------------------------------------------------


@pytest.mark.spec("ZON-ATU-020")
def test_o_mesmo_desenho_nao_muda_nada(comparador):
    # até com áreas que se sobrepõem, como há no desenho da Prefeitura
    um = desenho(ZR_01=area(0, 0, 400), ZE=area(300, 0, 400))
    outro = desenho(ZE=area(300, 0, 400), ZR_01=area(0, 0, 400))
    resultado = comparador.comparar(um, outro, mapa(um))
    assert (resultado.mudancas, resultado.no_mapa) == ([], [])


@pytest.mark.spec("ZON-ATU-020")
def test_cada_area_que_trocou_entrou_ou_saiu_e_uma_mudanca(comparador):
    antes = desenho(ZR_01=area(0, 0, 400), ZI=area(1000, 0, 200))
    faixa = area(0, 100, 400, 50)
    depois = desenho(
        ZR_01=area(0, 0, 400).difference(faixa), ZE=faixa, ZR_03=area(2000, 0, 300)
    )
    resultado = comparador.comparar(antes, depois, mapa(antes))
    assert resumo(resultado) == [
        ("", "ZR-03", 9.0),
        ("ZI", "", 4.0),
        ("ZR-01", "ZE", 2.0),
    ]


@pytest.mark.spec("ZON-ATU-020")
def test_onde_duas_areas_do_arquivo_se_sobrepoem_vale_a_menor(comparador):
    # a ZR-03 está desenhada dentro da ZR-01, sem recorte
    grande, interna = area(0, 0, 400), area(100, 100, 150)
    antes = desenho(ZR_01=grande, ZR_03=interna)
    apagada = comparador.comparar(antes, desenho(ZR_01=grande), mapa(antes))
    assert resumo(apagada) == [("ZR-03", "ZR-01", 2.25)]
    trocada = comparador.comparar(antes, desenho(ZR_01=grande, ZE=interna), mapa(antes))
    assert resumo(trocada) == [("ZR-03", "ZE", 2.25)]
    # duas áreas novas, uma dentro da outra: cada ponto muda uma vez só
    aninhadas = desenho(ZR_01=grande, ZE=interna, ZI=area(150, 150, 50))
    resultado = comparador.comparar(desenho(ZR_01=grande), aninhadas, mapa(antes))
    partes = [m.geometria for m in resultado.mudancas]
    assert unary_union(partes).area == pytest.approx(sum(p.area for p in partes))


@pytest.mark.spec("ZON-ATU-020")
def test_area_que_pega_dois_tipos_vira_duas_mudancas_sem_lasca(comparador):
    antes = desenho(ZR_01=area(0, 0, 200), ZR_02=area(200, 0, 200))
    nova = area(100, 0, 205, 200)
    depois = desenho(ZR_01=area(0, 0, 100, 200), ZR_02=area(305, 0, 95, 200), ZE=nova)
    resultado = comparador.comparar(antes, depois, mapa(antes))
    assert {(m.de, m.para) for m in resultado.mudancas} == {
        ("ZR-01", "ZE"),
        ("ZR-02", "ZE"),
    }
    # juntas, são a área exata do arquivo
    junta = unary_union([m.geometria for m in resultado.mudancas])
    assert junta.symmetric_difference(nova).area < 1


@pytest.mark.spec("ZON-ATU-020")
def test_tipo_inteiro_trocado_em_areas_vizinhas_nao_quebra(comparador):
    # contornos tortos, em que a quina viva da limpeza cruza a si mesma
    dentes = [(x, (40 if x % 2 else 0) + x * 7 % 13) for x in range(0, 60)]
    torta = Polygon(
        [(LESTE + x * 9, NORTE + y) for x, y in dentes]
        + [(LESTE + 531, NORTE + 300), (LESTE, NORTE + 300)]
    )
    antes = desenho(ZR_02=torta.buffer(0), ZR_01=area(0, 300, 600, 200))
    depois = desenho(ZE=torta.buffer(0), ZR_01=area(0, 300, 600, 200))
    resultado = comparador.comparar(antes, depois, mapa(antes))
    assert [(m.de, m.para) for m in resultado.mudancas] == [("ZR-02", "ZE")]


@pytest.mark.spec("ZON-ATU-023")
def test_diferenca_de_traco_nao_e_mudanca_e_sai_contada(comparador):
    antes = desenho(ZR_01=area(0, 0, 400), ZE=area(400, 0, 400))
    # a divisa andou oito metros, e há uma área nova pequena demais
    depois = desenho(
        ZR_01=area(0, 0, 408, 400), ZE=[area(408, 0, 392, 400), area(2000, 0, 25)]
    )
    resultado = comparador.comparar(antes, depois, mapa(antes))
    assert resultado.mudancas == []
    assert resultado.descartadas == 2


@pytest.mark.spec("ZON-ATU-023")
def test_a_area_aplicada_e_a_exata_do_arquivo(comparador):
    # um triângulo, com quinas que a limpeza arredondaria
    triangulo = Polygon([(LESTE, NORTE), (LESTE + 300, NORTE), (LESTE, NORTE + 300)])
    antes = desenho(ZR_01=area(0, 0, 400))
    depois = desenho(ZR_01=area(0, 0, 400).difference(triangulo), ZE=triangulo)
    (mudanca,) = comparador.comparar(antes, depois, mapa(antes)).mudancas
    assert mudanca.geometria.area == pytest.approx(triangulo.area, rel=0.01)
    assert mudanca.geometria.difference(triangulo.buffer(0.01)).is_empty


@pytest.mark.spec("ZON-ATU-024")
def test_o_que_o_mapa_ja_tem_nao_pede_decisao(comparador):
    antes = desenho(ZR_01=area(0, 0, 400))
    faixa = area(0, 100, 400, 100)
    depois = desenho(ZR_01=area(0, 0, 400).difference(faixa), ZE=faixa)
    # a lei já foi aplicada ao mapa
    resultado = comparador.comparar(antes, depois, mapa(depois))
    assert resultado.mudancas == []
    assert [(m.de, m.para) for m in resultado.no_mapa] == [("ZR-01", "ZE")]
    # só metade foi aplicada: a decisão é sobre a outra metade
    metade = area(0, 100, 200, 100)
    aplicada = desenho(ZR_01=area(0, 0, 400).difference(metade), ZE=metade)
    resultado = comparador.comparar(antes, depois, mapa(aplicada))
    assert resumo(resultado) == [("ZR-01", "ZE", 2.0)]


@pytest.mark.spec("ZON-ATU-024")
def test_zona_desenhada_por_cima_conta_pelo_que_pinta(comparador):
    cidade = area(0, 0, 400)
    antes = desenho(ZR_01=cidade)
    de_cima = area(0, 0, 200)
    depois = desenho(ZR_01=cidade.difference(de_cima), ZE=de_cima)
    base = [ZonaNoMapa("zr1", "ZR-01", cidade, True), outra_ze()]

    def comparar(pintada):
        zona = ZonaNoMapa("faixa", "ZE", de_cima, False, pintada)
        return comparador.comparar(antes, depois, MapaPublicado([*base, zona]))

    # pinta a área: o mapa já mostra a ZE ali
    assert comparar(None).mudancas == []
    # está por baixo de outra e não pinta nada: é mudança
    assert resumo(comparar(area(0, 0, 0))) == [("ZR-01", "ZE", 4.0)]


@pytest.mark.spec("ZON-ATU-024")
def test_tipo_que_so_existe_por_cima_conta_inteiro(comparador):
    cidade, parque = area(0, 0, 400), area(300, 0, 200)
    antes = desenho(ZR_01=cidade)
    # o arquivo passa a trazer a área ambiental, que o mapa já tem por cima das outras
    depois = desenho(ZR_01=cidade, ZES=parque)
    zonas = [
        ZonaNoMapa("zr1", "ZR-01", cidade, True),
        ZonaNoMapa("parque", "ZES", parque, False, area(400, 0, 100, 200)),
    ]
    assert comparador.comparar(antes, depois, MapaPublicado(zonas)).mudancas == []


@pytest.mark.spec("ZON-ATU-024")
def test_o_que_saiu_do_arquivo_e_do_mapa_nao_e_mudanca(comparador):
    antes = desenho(ZR_01=area(0, 0, 400), ZI=area(1000, 0, 200))
    depois = desenho(ZR_01=area(0, 0, 400))
    assert comparador.comparar(antes, depois, mapa(depois)).mudancas == []


@pytest.mark.spec("ZON-ATU-026")
def test_onde_o_mapa_segue_lei_posterior_a_mudanca_sai_a_parte(comparador):
    cidade, faixa = area(0, 0, 400), area(0, 100, 400, 50)
    antes = desenho(ZR_01=cidade)
    # uma lei já tinha passado a faixa a ZE, e o arquivo novo muda o bairro inteiro
    publicado = desenho(ZR_01=cidade.difference(faixa), ZE=faixa)
    resultado = comparador.comparar(antes, desenho(ZR_02=cidade), mapa(publicado))
    assert sorted(
        (m.diverge, round(m.geometria.area / 10000, 2)) for m in resultado.mudancas
    ) == [(False, 4.0), (False, 10.0), (True, 2.0)]


@pytest.mark.spec("ZON-ATU-026")
def test_sob_zona_desenhada_por_cima_a_mudanca_tambem_sai_a_parte(comparador):
    cidade, parque = area(0, 0, 400), area(0, 0, 200)
    publicado = MapaPublicado(
        [
            ZonaNoMapa("zr1", "ZR-01", cidade, True),
            ZonaNoMapa("parque", "ZES", parque, False),
        ]
    )
    resultado = comparador.comparar(
        desenho(ZR_01=cidade), desenho(ZR_02=cidade), publicado
    )
    # aceita ali, a mudança não apareceria no mapa: o parque continua por cima
    assert sorted(
        (m.diverge, round(m.geometria.area / 10000, 2)) for m in resultado.mudancas
    ) == [(False, 12.0), (True, 4.0)]


@pytest.mark.spec("ZON-ATU-022")
def test_areas_sobrepostas_do_arquivo_parcial_vale_a_menor(comparador):
    cidade = area(0, 0, 400)
    publicado = mapa(desenho(ZR_01=cidade))
    grande, pequena = area(0, 0, 300), area(100, 100, 100)
    for ordem in (1, -1):
        lidas = [
            AreaDoArquivo("ZE", "", grande),
            AreaDoArquivo("ZI", "", pequena),
        ][::ordem]
        resultado = comparador.sobrepor(lidas, publicado)
        assert resumo(resultado) == [("ZR-01", "ZE", 8.0), ("ZR-01", "ZI", 1.0)]


@pytest.mark.spec("ZON-ATU-020", "ZON-ATU-024")
def test_reduzir_zona_desenhada_por_cima_e_mudanca(comparador):
    cidade, parque = area(0, 0, 400), area(0, 0, 200)
    fora = area(600, 0, 200)
    publicado = MapaPublicado(
        [
            # a cidade vai também por baixo do parque
            ZonaNoMapa("zr1", "ZR-01", cidade, True, cidade.difference(parque)),
            ZonaNoMapa("parque", "ZES", unary_union([parque, fora]), False),
        ]
    )
    antes = desenho(ZR_01=cidade.difference(parque), ZES=[parque, fora])
    # o arquivo novo devolve o parque à cidade e tira do desenho a parte de fora
    resultado = comparador.comparar(antes, desenho(ZR_01=cidade), publicado)
    assert resumo(resultado) == [("ZES", "ZR-01", 4.0), ("ZES", "", 4.0)]
    # o mapa mostra ali o tipo que o desenho de antes tinha: não há lei no meio
    assert not any(mudanca.diverge for mudanca in resultado.mudancas)
    assert resultado.no_mapa == []


@pytest.mark.spec("ZON-ATU-020")
def test_borda_de_zona_por_cima_que_encosta_em_linha_e_em_ponto(comparador):
    parque = area(0, 0, 400)
    # a vizinha, também por cima, encosta no pedaço que sai por uma linha e por um ponto
    cantos = [(400, 0), (600, 0), (600, 400), (400, 400), (500, 300), (400, 200)]
    vizinha = Polygon([(LESTE + x, NORTE + y) for x, y in cantos])
    publicado = MapaPublicado(
        [
            ZonaNoMapa("parque", "ZES", parque, False),
            ZonaNoMapa("vizinha", "ZI", vizinha, False),
            outra_ze(),
        ]
    )
    antes = desenho(ZES=parque, ZI=vizinha, ZE=area(5000, 0, 100))
    depois = desenho(ZES=area(0, 0, 250, 400), ZI=vizinha, ZE=area(5000, 0, 100))
    resultado = comparador.comparar(antes, depois, publicado)
    assert resumo(resultado) == [("ZES", "", 6.0)]


@pytest.mark.spec("ZON-ATU-022")
def test_arquivo_parcial_so_vale_dentro_das_areas_dele(comparador):
    publicado = mapa(desenho(ZR_01=area(0, 0, 400), ZI=area(1000, 0, 200)))
    parcial = [AreaDoArquivo("ZE", "", area(300, 0, 200, 100))]
    resultado = comparador.sobrepor(parcial, publicado)
    # metade sobre a ZR-01, metade onde não havia zona; a ZI nem é citada
    assert sorted(resumo(resultado)) == [("", "ZE", 1.0), ("ZR-01", "ZE", 1.0)]


@pytest.mark.spec("ZON-ATU-022")
def test_arquivo_parcial_muda_a_divisa_entre_zonas_do_mesmo_tipo(comparador):
    publicado = MapaPublicado(
        [
            ZonaNoMapa("parte-1", "ZR-01", area(0, 0, 400), True),
            ZonaNoMapa("parte-2", "ZR-01", area(400, 0, 400), True),
        ]
    )
    pedida = area(300, 0, 500, 400)
    resultado = comparador.sobrepor(
        [AreaDoArquivo("ZR-01", "parte-2", pedida)], publicado
    )
    assert resumo(resultado) == [("ZR-01", "ZR-01", 4.0)]
    assert resultado.mudancas[0].zona == "parte-2"
    # sem dizer a zona, não há o que mudar: o tipo é o mesmo
    sem_zona = [AreaDoArquivo("ZR-01", "", pedida)]
    assert comparador.sobrepor(sem_zona, publicado).mudancas == []


@pytest.mark.spec("ZON-ATU-027")
def test_desenho_com_areas_devolvidas_ao_tipo_de_antes():
    faixa = area(0, 0, 100, 400)
    atual = desenho(ZE=faixa, ZR_01=area(100, 0, 300, 400))
    devolvido = atual.com([("ZR-01", faixa)])
    assert devolvido.tipos == ["ZR-01"]
    assert devolvido.de("ZR-01").area == pytest.approx(160000)
    assert atual.com([("", faixa)]).toda.area == pytest.approx(120000)


def test_limpeza_guarda_as_partes_boas_e_conta_as_finas():
    boas, finas = Limpeza().partes(
        unary_union([area(0, 0, 100), area(500, 0, 5, 400), area(700, 0, 20)])
    )
    assert [round(parte.area) for parte in boas] == [10000]
    assert finas == 2


@pytest.mark.spec("ZON-ATU-016")
def test_desenho_fora_do_lugar_e_medido_pelas_hachuras_que_nao_mudaram():
    medir = MedidorDeDeslocamento().medir
    antes = [hachura(1000 * n, 0, 100 + 10 * n) for n in range(5)]

    def movidas(dx, dy, quantas=5):
        return [
            hachura(1000 * n + (dx if n < quantas else 0), dy if n < quantas else 0, l)
            for n, l in enumerate(range(100, 150, 10))
        ]

    assert medir(antes, movidas(0, 0)) == 0
    assert medir(antes, movidas(1, 1)) == 0
    assert medir(antes, movidas(-50, -43)) == pytest.approx(65.9, abs=0.1)
    # uma zona que mudou de lugar não é o desenho inteiro fora do lugar
    assert medir(antes, movidas(80, 0, quantas=1)) == 0
    # poucas áreas em comum não bastam para dizer
    assert medir(antes[:2], movidas(-50, -43)[:2]) == 0


# --- Legenda e tipos -------------------------------------------------------------------


@pytest.mark.spec("ZON-ATU-012")
@pytest.mark.parametrize(
    "texto, sigla",
    [
        ("ZR-01", "ZR-01"),
        ("zr 1", "ZR-01"),
        ("ZR II", "ZR-02"),
        ("ZES-02", "ZES"),
        ("ZE", "ZE"),
        ("ZR-09", ""),
        ("ZR I - Parte I", ""),
        ("Zona", ""),
        ("", ""),
        (None, ""),
    ],
)
def test_sigla_escrita_de_varios_jeitos(texto, sigla):
    assert SiglaDoTipo(SIGLAS).ler(texto) == sigla


class DesenhoComLegenda(DxfDeTeste):
    """Três zonas, com um rótulo no meio de uma, e a legenda longe, num lugar qualquer."""

    def __init__(self, camada="zoneamentos"):
        super().__init__()
        self.hachura("ANSI31", 1, quadrado(0, 0, 400), camada=camada)
        self.hachura("ANSI31", 2, quadrado(500, 0, 300), camada=camada)
        self.hachura("ANSI37", 3, quadrado(900, 0, 200), camada=camada)
        self.texto("ZE", LESTE + 250, NORTE + 200, camada="ROTULO")
        for linha, (padrao, cor, sigla) in enumerate(
            (("ANSI31", 1, "ZR-01"), ("ANSI31", 2, "ZE"), ("ANSI33", 4, "ZI"))
        ):
            self.hachura(padrao, cor, quadrado(-3000, 100 * linha, 50), camada=camada)
            self.texto(sigla, LESTE - 2940, NORTE + 100 * linha + 20, camada="LEGENDA")


@pytest.fixture
def leitor():
    return LeitorDoDesenho.para_os_tipos(SIGLAS)


@pytest.mark.spec("ZON-ATU-012")
def test_legenda_e_achada_em_qualquer_lugar_do_desenho(leitor, tmp_path):
    lido = leitor.ler(DesenhoComLegenda().gravar(tmp_path / "a.dxf"), ["zoneamentos"])
    assert {(a.hachura.combinacao, a.tipo) for a in lido.amostras} == {
        ("ANSI31|1", "ZR-01"),
        ("ANSI31|2", "ZE"),
        ("ANSI33|4", "ZI"),
    }
    # as amostras não são zonas
    assert [h.combinacao for h in lido.hachuras] == ["ANSI31|1", "ANSI31|2", "ANSI37|3"]


@pytest.mark.spec("ZON-ATU-012", "ZON-ATU-013")
def test_legenda_vale_mais_que_o_ja_sabido_e_o_resto_fica_sem_tipo(leitor, tmp_path):
    lido = leitor.ler(DesenhoComLegenda().gravar(tmp_path / "a.dxf"), ["zoneamentos"])
    resolver = TiposDasHachuras({"ANSI31|1": "ZI"}).resolver
    tipos = resolver(lido.hachuras, lido.amostras)
    assert tipos == {"ANSI31|1": "ZR-01", "ANSI31|2": "ZE"}
    # o que já foi decidido antes completa o que a legenda não diz, até para ignorar
    conhecidos = {"ANSI37|3": None}
    tipos = TiposDasHachuras(conhecidos).resolver(lido.hachuras, lido.amostras)
    assert tipos["ANSI37|3"] is None


@pytest.mark.spec("ZON-ATU-011")
def test_camada_ausente_devolve_as_que_tem_hachura(leitor, tmp_path):
    arquivo = DesenhoComLegenda(camada="ZONEAMENTO 2026").hachura(
        "SOLID", 9, quadrado(0, 2000), camada="MATA"
    )
    lido = leitor.ler(arquivo.gravar(tmp_path / "a.dxf"), ["zoneamentos"])
    assert lido.camadas == {"ZONEAMENTO 2026": 6, "MATA": 1}
    assert lido.hachuras == []


@pytest.mark.spec("ZON-ATU-014")
def test_desenho_sem_hachura_e_recusado(leitor, tmp_path):
    vazio = DxfDeTeste().texto("ZE", LESTE, NORTE).gravar(tmp_path / "a.dxf")
    with pytest.raises(ArquivoRecusado, match="hachurada"):
        leitor.ler(vazio, ["zoneamentos"])


@pytest.mark.spec("ZON-ATU-011")
def test_zoneamento_em_mais_de_uma_camada(leitor, tmp_path):
    arquivo = DesenhoComLegenda().hachura(
        "ANSI31", 1, quadrado(0, 2000), camada="ZONAS NOVAS"
    )
    arquivo = arquivo.gravar(tmp_path / "a.dxf")
    lido = leitor.ler(arquivo, ["zoneamentos", "ZONAS NOVAS", "sumiu"])
    assert lido.usadas == ["zoneamentos", "ZONAS NOVAS"]
    assert len(lido.hachuras) == 4


class BordaDeTeste:
    """Uma hachura com as bordas escritas à mão, código por código."""

    def __init__(self, *bordas):
        self.bordas = bordas

    def gravar(self, pasta):
        arquivo = DxfDeTeste()
        arquivo.par(0, "HATCH").par(8, "zoneamentos").par(62, 1).par(2, "ANSI31")
        arquivo.par(91, 1).par(92, 1).par(93, len(self.bordas))
        for borda in self.bordas:
            for codigo, valor in borda:
                arquivo.par(codigo, valor)
        return arquivo.par(97, 0).gravar(pasta / "a.dxf")


@pytest.mark.spec("ZON-ATU-017")
def test_contorno_em_elipse(leitor, tmp_path):
    elipse = [(72, 3), (10, LESTE), (20, NORTE), (11, 200.0), (21, 0.0), (40, 0.5)]
    elipse += [(50, 0.0), (51, 360.0), (73, 1)]
    lido = leitor.ler(BordaDeTeste(elipse).gravar(tmp_path), ["zoneamentos"])
    (unica,) = lido.hachuras
    assert unica.geometria.area == pytest.approx(math.pi * 200 * 100, rel=0.02)
    assert unica.geometria.bounds[0] == pytest.approx(LESTE - 200, abs=1)


@pytest.mark.spec("ZON-ATU-017")
def test_contorno_em_curva(leitor, tmp_path):
    # um círculo de 100 m, como curva racional de segundo grau
    w = math.sqrt(2) / 2
    pontos = [(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)]
    curva = [(72, 4), (94, 2), (73, 1), (74, 0), (95, 12), (96, 9)]
    curva += [(40, no) for no in (0, 0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 4)]
    for indice, (x, y) in enumerate([*pontos, (1, 0)]):
        curva += [(10, LESTE + 100 * x), (20, NORTE + 100 * y)]
        curva += [(42, w if indice % 2 else 1.0)]
    lido = leitor.ler(BordaDeTeste(curva).gravar(tmp_path), ["zoneamentos"])
    assert lido.hachuras[0].geometria.area == pytest.approx(math.pi * 1e4, rel=0.01)


@pytest.mark.spec("ZON-ATU-017", "ZON-ATU-087")
@pytest.mark.parametrize(
    "borda",
    [
        [(72, 9), (10, 1.0)],
        [(72, 1), (10, "nan"), (20, 0), (11, 1), (21, 1)],
        [(72, 1), (10, "1e999"), (20, 0), (11, 1), (21, 1)],
        [(72, 4), (94, 2), (73, 0), (74, 0), (95, 99), (96, 3), (40, 0)],
        [(72, 4), (94, 0), (73, 0), (74, 0), (95, 2), (96, 1), (40, 0), (40, 1)]
        + [(10, 1), (20, 1)],
    ],
)
def test_contorno_que_o_leitor_nao_entende_recusa_o_arquivo(leitor, tmp_path, borda):
    with pytest.raises(ArquivoRecusado, match="1 área"):
        leitor.ler(BordaDeTeste(borda).gravar(tmp_path), ["zoneamentos"])


@pytest.mark.spec("ZON-ATU-002")
def test_dxf_com_marca_de_ordem_no_comeco(leitor, tmp_path):
    arquivo = DesenhoComLegenda()
    caminho = arquivo.gravar(tmp_path / "a.dxf")
    texto = "\n".join([*arquivo.linhas, "  0", "ENDSEC", "  0", "EOF", ""])
    caminho.write_bytes(b"\xef\xbb\xbf" + texto.encode())
    assert len(leitor.ler(caminho, ["zoneamentos"]).hachuras) == 3


@pytest.mark.spec("ZON-ATU-087")
def test_texto_sem_posicao_e_caractere_nulo_nao_quebram(leitor, tmp_path):
    arquivo = DesenhoComLegenda()
    arquivo.par(0, "TEXT").par(8, "LEGENDA").par(1, "ZE")
    arquivo.hachura("SO\0LID", 7, quadrado(0, 3000), camada="zoneamentos")
    lido = leitor.ler(arquivo.gravar(tmp_path / "a.dxf"), ["zoneamentos"])
    assert "SOLID|7" in {hachura.combinacao for hachura in lido.hachuras}


@pytest.mark.spec("ZON-ATU-087")
def test_teto_de_areas_e_de_pontos(tmp_path):
    arquivo = DesenhoComLegenda().gravar(tmp_path / "a.dxf")
    for teto in (TetoDoArquivo(areas=3), TetoDoArquivo(vertices=10)):
        leitor = LeitorDoDesenho.para_os_tipos(SIGLAS)
        leitor.teto = teto
        with pytest.raises(ArquivoRecusado):
            leitor.ler(arquivo, ["zoneamentos"])


@pytest.mark.spec("ZON-ATU-087")
def test_aneis_demais_sao_recusados_antes_de_montar(leitor, tmp_path, monkeypatch):
    montadas = []
    monkeypatch.setattr(
        Poligonos, "de_aneis", classmethod(lambda cls, aneis: montadas.append(aneis))
    )
    aneis = [quadrado(20 * n, 0, 10) for n in range(301)]
    arquivo = DxfDeTeste().hachura("ANSI31", 1, *aneis).gravar(tmp_path / "a.dxf")
    with pytest.raises(ArquivoRecusado):
        leitor.ler(arquivo, ["zoneamentos"])
    assert montadas == []


@pytest.mark.spec("ZON-ATU-017")
@pytest.mark.parametrize("linhas", [2, 6, 40])
def test_desenho_cortado_no_meio_e_recusado(leitor, tmp_path, linhas):
    arquivo = DesenhoComLegenda().gravar(tmp_path / "a.dxf")
    inteiro = arquivo.read_text().splitlines()
    arquivo.write_text("\n".join(inteiro[:-linhas]) + "\n")
    # sem a recusa, o que falta pareceria retirado do mapa
    with pytest.raises(FalhaDoCad, match="foi cortado"):
        leitor.ler(arquivo, ["zoneamentos"])


class BlocoComHachura(DxfDeTeste):
    """As entidades de um bloco com uma área de zoneamento."""

    def __init__(self, camada="zoneamentos"):
        super().__init__()
        self.hachura("ANSI31", 2, quadrado(100, 100, 150), camada=camada)


@pytest.mark.spec("ZON-ATU-019")
def test_bloco_que_ninguem_inseriu_e_prancha_nao_sao_o_desenho(leitor, tmp_path):
    arquivo = DesenhoComLegenda().bloco("SOBRA", BlocoComHachura())
    arquivo.hachura("ANSI31", 2, [(0, 0), (20, 0), (20, 10), (0, 10)], prancha=True)
    lido = leitor.ler(arquivo.gravar(tmp_path / "a.dxf"), ["zoneamentos"])
    assert [round(h.geometria.area) for h in lido.hachuras] == [160000, 90000, 40000]


@pytest.mark.spec("ZON-ATU-019")
@pytest.mark.parametrize("por_dentro, camada", [("zoneamentos", "0"), ("0", None)])
def test_zoneamento_dentro_de_bloco_inserido_e_recusado(
    leitor, tmp_path, por_dentro, camada
):
    # direto, ou herdando a camada de onde o bloco foi inserido, com outro bloco no meio
    arquivo = DesenhoComLegenda().bloco("ZONAS", BlocoComHachura(por_dentro))
    arquivo.bloco("FOLHA", DxfDeTeste().inserir("ZONAS", camada or "0"))
    arquivo.inserir("FOLHA", camada or "zoneamentos")
    with pytest.raises(ArquivoRecusado, match="explodam o bloco"):
        leitor.ler(arquivo.gravar(tmp_path / "a.dxf"), ["zoneamentos"])
    # em outra camada, não atrapalha
    outro = DesenhoComLegenda().bloco("LAGO", BlocoComHachura("LAGO")).inserir("LAGO")
    assert leitor.ler(outro.gravar(tmp_path / "b.dxf"), ["zoneamentos"]).hachuras


@pytest.mark.spec("ZON-ATU-012")
def test_cores_diferentes_no_mesmo_indice_sao_combinacoes_diferentes(leitor, tmp_path):
    arquivo = DxfDeTeste()
    cores = (("ZR-03", 16436150), ("ZI", 16763296))
    for linha, (sigla, exata) in enumerate(cores):
        arquivo.hachura("ANSI31", 31, quadrado(500 * linha, 0, 300), exata=exata)
        arquivo.hachura("ANSI31", 31, quadrado(-900, 200 * linha), exata=exata)
        arquivo.texto(sigla, LESTE - 780, NORTE + 200 * linha + 40, camada="LEGENDA")
    arquivo.hachura("ANSI31", 4, quadrado(-900, 400), exata=255)
    arquivo.texto("ZE", LESTE - 780, NORTE + 440, camada="LEGENDA")
    lido = leitor.ler(arquivo.gravar(tmp_path / "a.dxf"), ["zoneamentos"])
    anterior = {"ANSI31|31": "ZR-03"}
    tipos = TiposDasHachuras(anterior).resolver(lido.hachuras, lido.amostras)
    assert tipos == {"ANSI31|31|16436150": "ZR-03", "ANSI31|31|16763296": "ZI"}
    # a combinação com uma cor só continua a mesma de um desenho para o seguinte
    assert "ANSI31|4" in {a.hachura.combinacao for a in lido.amostras}


@pytest.mark.spec("ZON-ATU-012", "ZON-ATU-013")
def test_combinacao_com_dois_tipos_na_legenda_fica_para_a_pessoa():
    uma = hachura(0, 0, 100)
    legenda = [Amostra(hachura(0, 500, 50), "ZE"), Amostra(hachura(0, 600, 50), "ZI")]
    assert TiposDasHachuras({uma.combinacao: "ZR-03"}).resolver([uma], legenda) == {}


@pytest.mark.spec("ZON-ATU-087")
def test_teto_de_camadas_e_de_textos(leitor, tmp_path, monkeypatch):
    arquivo = DesenhoComLegenda().gravar(tmp_path / "a.dxf")
    for teto in ("MAXIMO_DE_CAMADAS", "MAXIMO_DE_SIGLAS"):
        with monkeypatch.context() as troca:
            troca.setattr(LeitorDoDesenho, teto, 0)
            with pytest.raises(ArquivoRecusado, match="demais"):
                leitor.ler(arquivo, ["zoneamentos"])


@pytest.mark.spec("ZON-ATU-087")
def test_contorno_que_cruza_a_si_mesmo_vira_area_valida(leitor, tmp_path):
    (xa, ya), (xb, _), (_, yc), _ = quadrado(0, 0, 200)
    laco = [(xa, ya), (xb, yc), (xb, ya), (xa, yc)]
    arquivo = DxfDeTeste().hachura("ANSI31", 1, laco).gravar(tmp_path / "a.dxf")
    (unica,) = leitor.ler(arquivo, ["zoneamentos"]).hachuras
    geojson = ConversorGeoJson.from_settings()
    # o arredondamento das coordenadas não pode quebrar a geometria guardada
    voltou = geojson.para_utm(geojson.para_geojson(unica.geometria))
    assert voltou.is_valid and voltou.area == pytest.approx(20000, rel=0.01)


@pytest.mark.spec("ZON-ATU-087")
def test_contorno_grande_demais_para_a_memoria_e_recusado(tmp_path):
    arquivo = DesenhoComLegenda().gravar(tmp_path / "a.dxf")
    with pytest.raises(FalhaDoCad, match="grande demais"):
        list(LeitorDeDxf(arquivo, 10).entidades({"HATCH"}, {"zoneamentos"}))


# --- GeoJSON ---------------------------------------------------------------------------


class GeoJsonDeTeste:
    """Escreve um GeoJSON com as áreas pedidas."""

    def __init__(self, pasta):
        self.pasta = pasta
        self.conversor = ConversorGeoJson.from_settings()

    def feicao(self, propriedades, geometria=None):
        geometria = self.conversor.para_geojson(geometria or area(0, 0, 100))
        return {"type": "Feature", "properties": propriedades, "geometry": geometria}

    def gravar(self, *feicoes):
        colecao = {"type": "FeatureCollection", "features": list(feicoes)}
        return self.bruto(json.dumps(colecao))

    def bruto(self, texto):
        caminho = self.pasta / "areas.geojson"
        caminho.write_text(texto, "utf-8")
        return caminho

    def ler(self, caminho):
        leitor = LeitorDeGeoJson(self.conversor, SIGLAS, {"ze-parte-1": "ZE"})
        return leitor.ler(caminho)


@pytest.fixture
def geojson(tmp_path):
    return GeoJsonDeTeste(tmp_path)


@pytest.mark.spec("ZON-ATU-015")
def test_geojson_diz_o_tipo_ou_a_zona(geojson):
    poligono = geojson.feicao({"tipo": "ZR-01"})
    poligono["geometry"] = {
        "type": "Polygon",
        "coordinates": poligono["geometry"]["coordinates"][0],
    }
    arquivo = geojson.gravar(
        geojson.feicao({"tipo": "zr i", "nome": "<b>x</b>"}),
        geojson.feicao({"zona": "ze-parte-1"}),
        poligono,
    )
    areas = geojson.ler(arquivo)
    assert [(a.tipo, a.zona) for a in areas] == [
        ("ZR-01", ""),
        ("ZE", "ze-parte-1"),
        ("ZR-01", ""),
    ]
    assert areas[0].geometria.area == pytest.approx(10000, rel=0.001)


@pytest.mark.spec("ZON-ATU-015")
def test_partes_sobrepostas_de_uma_area_se_somam(geojson):
    feicao = geojson.feicao({"tipo": "ZE"})
    partes = [area(0, 0, 200), area(100, 100, 200), area(50, 50, 20)]
    feicao["geometry"]["coordinates"] = [
        geojson.conversor.para_geojson(parte)["coordinates"][0] for parte in partes
    ]
    (unica,) = geojson.ler(geojson.gravar(feicao))
    assert unica.geometria.area == pytest.approx(70000, rel=0.001)


@pytest.mark.spec("ZON-ATU-015")
def test_geojson_com_marca_de_ordem_no_comeco(geojson):
    caminho = geojson.gravar(geojson.feicao({"tipo": "ZE"}))
    caminho.write_bytes(b"\xef\xbb\xbf" + caminho.read_bytes())
    assert len(geojson.ler(caminho)) == 1


@pytest.mark.spec("ZON-ATU-014", "ZON-ATU-015", "ZON-ATU-087")
def test_geojson_que_nao_serve_e_recusado_com_a_area(geojson):
    longe = geojson.feicao({"tipo": "ZE"})
    longe["geometry"]["coordinates"] = [[[[0, 0], [1, 0], [1, 1], [0, 0]]]]
    torto = geojson.feicao({"tipo": "ZE"})
    torto["geometry"]["coordinates"] = [["x"]]
    ponto = geojson.feicao({"tipo": "ZE"})
    ponto["geometry"] = {"type": "Point", "coordinates": [-51.7, -17.8]}
    for feicao, motivo in (
        (geojson.feicao({}), "diga o tipo"),
        (geojson.feicao({"tipo": "ZX"}), "diga o tipo"),
        (geojson.feicao({"zona": "outra"}), "não há zona"),
        (longe, "fora do município"),
        (torto, "contorno está errado"),
        (ponto, "não é um polígono"),
        ({"type": "Feature"}, "faltam as propriedades"),
        ("x", "faltam as propriedades"),
    ):
        with pytest.raises(ArquivoRecusado, match=f"Área 1: .*{motivo}"):
            geojson.ler(geojson.gravar(feicao))


@pytest.mark.spec("ZON-ATU-087")
@pytest.mark.parametrize(
    "texto", ["", "{", "[]", "{}", '{"features": []}', '{"features": 3}', "[" * 100000]
)
def test_geojson_sem_o_formato_e_recusado(geojson, texto):
    with pytest.raises(ArquivoRecusado):
        geojson.ler(geojson.bruto(texto))
