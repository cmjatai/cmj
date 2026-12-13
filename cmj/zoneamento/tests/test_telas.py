"""A tela do mapa: pintura, serviço, página e JSON (docs/specs/zoneamento/tela.md)."""

import json
from datetime import date

import pytest
from django.contrib.auth.models import AnonymousUser, Group, Permission
from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext
from shapely.geometry import Polygon

from cmj.globalrules import GROUP_V8_TESTADORES
from cmj.v8.services import s_portal
from cmj.zoneamento.importacao.geometria import ConversorGeoJson
from cmj.zoneamento.importacao.pintura import CalculadorDePintura, Camada
from cmj.zoneamento.models import DesenhoDaZona, Zona
from cmj.zoneamento.services.s_carga import ServicoDeCarga
from cmj.zoneamento.services.s_dados import DadosVersionados
from cmj.zoneamento.services.s_lei import LeitorDaLei
from cmj.zoneamento.services.s_telas import ServicoDoMapa
from cmj.zoneamento.tests.amostras import LeiDeTeste, quadrado

pytestmark = pytest.mark.django_db

PAGINA = "/zoneamento"
JSON_DESENHOS = "/v8/zoneamento/desenhos/"
PERIGOSO = '<script>alert("lei")</script>'


class CenarioDoMapa:
    """Uma lei com duas zonas e uma faixa dentro da primeira, carregada como na produção. A
    segunda zona, de redação mais nova, fica por cima de um canto da primeira."""

    def __init__(self, pasta):
        self.lei = LeiDeTeste()
        self.alteradora = self.lei.alteradora("3996", 2018)
        self.manifesto = []
        self.areas = {}
        self.dados = DadosVersionados(pasta)
        um = self.lei.dispositivo("§ 1º", "Zona Residencial I")
        self.lei.dispositivo("1", "Conceituação - área de casas.", um)
        self.memorial = self.lei.dispositivo(
            "2",
            "Memorial descritivo - começa na Rua Goiás. Os lotes da Alameda Azul "
            "pertencem à Zona Estrutural.",
            um,
        )
        dois = self.lei.dispositivo("§ 2º", "Zona Estrutural")
        self.lei.dispositivo(
            "2",
            f"Memorial descritivo - {PERIGOSO} começa na Rua Dois.",
            dois,
            ta_publicado=self.alteradora,
            inicio_vigencia=date(2018, 6, 5),
        )
        self.zona("zr1", "ZR-01", "ZR I (§ 1º)", um, quadrado(0, 0, 400))
        self.zona("ze", "ZE", "ZE (§ 2º)", dois, quadrado(300, 300, 400))
        self.zona(
            "alameda-azul",
            "ZE",
            "Lotes da Alameda Azul (§ 1º)",
            self.memorial,
            quadrado(100, 100, 50),
            faixa=True,
            citacao="Alameda Azul",
        )

    def zona(self, slug, tipo, nome, dispositivo, cantos, **campos):
        self.manifesto.append(
            {
                "slug": slug,
                "tipo": tipo,
                "nome": nome,
                "dispositivo": dispositivo.pk,
                "ordem": len(self.manifesto) + 1,
                **campos,
            }
        )
        self.areas[slug] = cantos

    def carregar(self):
        geojson = ConversorGeoJson.from_settings()
        tipos = [
            {
                "sigla": sigla,
                "nome": f"Zona {sigla}",
                "ordem": ordem,
                "cor": f"zoneamento-{sigla.lower()}",
                "grupo": "art5",
            }
            for ordem, sigla in enumerate(("ZR-01", "ZE"), 1)
        ]
        for nome, conteudo in (
            ("tipos.json", tipos),
            ("fontes.json", DadosVersionados().fontes),
            ("zonas.json", self.manifesto),
        ):
            (self.dados.pasta / nome).write_text(json.dumps(conteudo), "utf-8")
        self.dados.gravar_desenhos(
            {
                "type": "FeatureCollection",
                "features": [
                    {
                        "type": "Feature",
                        "properties": {
                            "slug": slug,
                            "origem": "base",
                            "hectares": round(Polygon(cantos).area / 10000, 1),
                        },
                        "geometry": geojson.para_geojson(Polygon(cantos)),
                    }
                    for slug, cantos in self.areas.items()
                ],
            }
        )
        return ServicoDeCarga(
            self.dados, LeitorDaLei.from_settings(), geojson
        ).carregar()


class Navegador:
    """Pede as telas com o cookie da troca de portal, emitido por um superusuário."""

    def __init__(self, superusuario):
        self.superusuario = superusuario
        self.cookie = s_portal.cookie_ativar(superusuario)["value"]

    def get(self, endereco, usuario=None, cookie=True, **cabecalhos):
        cliente = Client(HTTP_HOST="localhost")
        if usuario is not None:
            cliente.force_login(usuario)
        if cookie:
            cliente.cookies[s_portal.COOKIE_PORTAL] = self.cookie
        return cliente.get(endereco, headers=cabecalhos)

    def do_superusuario(self, endereco, **cabecalhos):
        return self.get(endereco, self.superusuario, **cabecalhos)


@pytest.fixture
def cenario(tmp_path):
    cenario = CenarioDoMapa(tmp_path)
    cenario.carregar()
    return cenario


@pytest.fixture
def superusuario(django_user_model):
    return django_user_model.objects.create_superuser("su-zon@exemplo.invalid", "x")


@pytest.fixture
def comum(django_user_model):
    return django_user_model.objects.create_user("comum-zon@exemplo.invalid", "x")


@pytest.fixture
def testador(django_user_model):
    usuario = django_user_model.objects.create_user("testador-zon@exemplo.invalid", "x")
    usuario.groups.add(Group.objects.get(name=GROUP_V8_TESTADORES))
    # sem o cache de permissões do objeto
    return django_user_model.objects.get(pk=usuario.pk)


@pytest.fixture
def navegador(superusuario):
    return Navegador(superusuario)


@pytest.fixture
def servico():
    return ServicoDoMapa.from_settings()


def por_slug(pagina):
    return {zona["slug"]: zona for tipo in pagina["tipos"] for zona in tipo["zonas"]}


# --- Pintura ---------------------------------------------------------------------------


@pytest.mark.spec("ZON-TEL-011")
def test_pinta_por_cima_a_redacao_mais_recente():
    geojson = ConversorGeoJson.from_settings()
    calculador = CalculadorDePintura(geojson)

    def camada(cantos, desde, faixa=False):
        return Camada(geojson.para_geojson(Polygon(cantos)), desde, faixa)

    antiga = camada(quadrado(0, 0, 400), date(2010, 6, 28))
    nova = camada(quadrado(300, 300, 400), date(2018, 6, 5))
    dentro = camada(quadrado(350, 350, 50), date(2010, 6, 28))
    faixa = camada(quadrado(100, 100, 50), date(2010, 6, 28), faixa=True)
    longe = camada(quadrado(2000, 0, 50), None)
    raspando = camada(quadrado(2049, 0, 50), date(2020, 1, 1))
    pinturas = calculador.calcular([antiga, nova, dentro, faixa, longe, raspando])
    # a mais nova e a faixa pintam inteiras, e a sobreposição de borda de traço não conta
    assert [pinturas[i] for i in (1, 3, 4, 5)] == [None] * 4
    # a antiga perde o canto da nova e a faixa
    area = geojson.para_utm(pinturas[0]).area
    assert area == pytest.approx(400**2 - 100**2 - 50**2, abs=5)
    # a que ficou toda por baixo só tem contorno
    assert pinturas[2] == {"type": "MultiPolygon", "coordinates": []}


@pytest.mark.spec("ZON-ATU-039", "ZON-ATU-047")
def test_a_carga_mantem_o_que_um_arquivo_deu_a_zona(cenario):
    dada = ConversorGeoJson.from_settings().para_geojson(Polygon(quadrado(0, 0, 50)))
    publicados = DesenhoDaZona.objects.filter(situacao="publicado")
    publicados.filter(zona__slug="zr1").update(prevalece=dada)
    cenario.areas["zr1"] = quadrado(0, 0, 420)
    assert "zr1" in cenario.carregar().publicados
    assert publicados.get(zona__slug="zr1").prevalece == dada


@pytest.mark.spec("ZON-TEL-011")
def test_carga_grava_a_pintura_e_a_segunda_nao_muda_nada(cenario):
    pinturas = dict(
        DesenhoDaZona.objects.filter(situacao="publicado").values_list(
            "zona__slug", "pintura"
        )
    )
    assert pinturas["ze"] is None and pinturas["alameda-azul"] is None
    assert len(pinturas["zr1"]["coordinates"][0]) == 2  # o contorno e a faixa, de furo
    assert not cenario.carregar().mudou


# --- Serviço ---------------------------------------------------------------------------


@pytest.mark.spec("ZON-TEL-002", "ZON-TEL-023", "ZON-ROT-004")
def test_pagina_traz_os_tipos_com_as_zonas_e_o_texto_vigente(
    cenario, servico, superusuario
):
    pagina = servico.pagina(superusuario)
    assert [(t["sigla"], t["cor"], len(t["zonas"])) for t in pagina["tipos"]] == [
        ("ZR-01", "--cor-zoneamento-zr-01", 1),
        ("ZE", "--cor-zoneamento-ze", 2),
    ]
    zonas = por_slug(pagina)
    zr1 = zonas["zr1"]
    assert (zr1["hectares"], zr1["conferencia"]["valor"]) == (16.0, "em_conferencia")
    assert [i["papel"] for i in zr1["itens"]] == ["conceituacao", "memorial"]
    memorial = zr1["itens"][1]
    ta = cenario.lei.ta.pk
    assert memorial["endereco"] == f"/ta/{ta}/text#{cenario.memorial.pk}"
    assert (memorial["redacao"], memorial["desde"]) == ("", "2010-06-28")
    assert zonas["ze"]["itens"][0]["redacao"] == str(cenario.alteradora)
    assert zr1["fonte"] and zr1["leis"] == []
    # na faixa, o trecho que a criou
    assert zonas["alameda-azul"]["trechos"] == [
        "Os lotes da Alameda Azul pertencem à Zona Estrutural."
    ]
    assert pagina["enderecos"] == {
        "pagina": PAGINA,
        "desenhos": JSON_DESENHOS,
        "portal": "/",
    }


@pytest.mark.spec("ZON-TEL-013")
def test_precedencia_e_a_mesma_ordem_da_pintura(cenario, servico, superusuario):
    zonas = por_slug(servico.pagina(superusuario))
    ordem = sorted(zonas, key=lambda slug: zonas[slug]["precedencia"])
    assert ordem == ["ze", "alameda-azul", "zr1"]


@pytest.mark.spec("ZON-TEL-024", "ZON-TEL-084")
@pytest.mark.parametrize(
    "pedida, escolhida",
    [("zr1", "zr1"), ("", ""), ("outra", ""), ("' or 1=1", ""), (PERIGOSO, "")],
)
def test_zona_pedida_so_vale_se_estiver_entre_as_lidas(
    cenario, servico, superusuario, pedida, escolhida
):
    assert servico.pagina(superusuario, pedida)["escolhida"] == escolhida


@pytest.mark.spec("ZON-TEL-025")
def test_zona_com_a_lei_alterada_depois_sai_desatualizada(
    cenario, servico, superusuario
):
    assert not por_slug(servico.pagina(superusuario))["zr1"]["desatualizada"]
    cenario.lei.substituir(
        cenario.memorial,
        "Memorial descritivo - começa na Rua Nova.",
        cenario.lei.alteradora("5000", 2025),
        date(2025, 1, 1),
    )
    zona = por_slug(servico.pagina(superusuario))["zr1"]
    assert zona["desatualizada"]
    assert zona["itens"][1]["texto"].endswith("Rua Nova.")


@pytest.mark.spec("ZON-TEL-004")
def test_consultas_nao_crescem_com_o_numero_de_zonas(cenario, servico, superusuario):
    def consultas():
        with CaptureQueriesContext(
            connection,
        ) as capturadas:
            servico.pagina(superusuario)
        return len(capturadas)

    servico.pagina(superusuario)
    poucas = consultas()
    for numero in range(10):
        paragrafo = cenario.lei.dispositivo(f"§ {numero + 10}", "Zona Estrutural")
        cenario.lei.dispositivo(
            "2",
            "Memorial descritivo - outra.",
            paragrafo,
            ta_publicado=cenario.lei.alteradora(str(6000 + numero), 2024),
        )
        cenario.zona(
            f"extra-{numero}",
            "ZE",
            f"Extra {numero}",
            paragrafo,
            quadrado(1000 + 200 * numero, 0),
        )
    cenario.carregar()
    assert len(por_slug(servico.pagina(superusuario))) == 13
    assert consultas() == poucas


# --- Página e JSON ---------------------------------------------------------------------


@pytest.mark.spec("ZON-TEL-001", "ZON-TEL-002", "ZON-TEL-005", "ZON-TEL-006")
def test_pagina_no_layout_minimal_legivel_sem_javascript(cenario, navegador):
    resposta = navegador.do_superusuario(PAGINA)
    assert resposta.status_code == 200
    nomes = [t.name for t in resposta.templates]
    assert "v8/layouts/minimal.html" in nomes
    html = resposta.content.decode()
    assert 'data-vue-island="zoneamento-mapa"' in html
    for parte in (
        "<h1",
        "Zoneamento de Jataí",
        "ZR-01: Zona ZR-01",
        "<summary>ZR I (§ 1º)</summary>",
        "começa na Rua Goiás.",
        f'href="/ta/{cenario.lei.ta.pk}/text#{cenario.memorial.pk}"',
        f"Redação dada pela {cenario.alteradora}",
        "vale o texto da lei",
        '<a class="v8-btn" href="/">Voltar ao portal</a>',
    ):
        assert parte in html, parte
    # a página não leva as geometrias, que vêm do JSON
    assert "MultiPolygon" not in html


@pytest.mark.spec("ZON-TEL-024")
def test_zona_do_endereco_ja_vem_aberta_sem_javascript(cenario, navegador):
    html = navegador.do_superusuario(f"{PAGINA}?zona=ze").content.decode()
    assert '<details id="zona-ze" data-zon-zona="ze" open>' in html
    assert '<details id="zona-zr1" data-zon-zona="zr1">' in html


@pytest.mark.spec("ZON-TEL-003", "ZON-TEL-011", "ZON-ROT-002", "ZON-ROT-010")
def test_json_das_geometrias_com_versao(cenario, navegador):
    resposta = navegador.do_superusuario(JSON_DESENHOS)
    zonas = json.loads(resposta.content)["zonas"]
    assert set(zonas) == {"zr1", "ze", "alameda-azul"}
    assert set(zonas["ze"]) == {"geometria"}
    gravada = DesenhoDaZona.objects.get(zona__slug="ze", situacao="publicado")
    assert zonas["ze"]["geometria"] == gravada.geometria
    assert gravada.geometria["type"] == "MultiPolygon"
    assert set(zonas["zr1"]) == {"geometria", "pintura"}
    etag = resposta["ETag"]
    outra = navegador.do_superusuario(JSON_DESENHOS, **{"if-none-match": etag})
    assert outra.status_code == 304 and outra.content == b""
    # publicar de novo muda a versão
    cenario.areas["ze"] = quadrado(300, 300, 450)
    assert cenario.carregar().publicados
    nova = navegador.do_superusuario(JSON_DESENHOS, **{"if-none-match": etag})
    assert nova.status_code == 200 and nova["ETag"] != etag


@pytest.mark.spec("ZON-TEL-003")
def test_json_sai_comprimido(cenario, navegador):
    resposta = navegador.do_superusuario(JSON_DESENHOS, **{"accept-encoding": "gzip"})
    assert resposta["Content-Encoding"] == "gzip"


@pytest.mark.spec("ZON-TEL-080", "ZON-ROT-011")
def test_acesso_pede_o_cookie_e_a_permissao(cenario, navegador, comum, testador):
    for usuario, pagina, desenhos in (
        (None, 302, 401),
        (comum, 403, 403),
        (testador, 200, 200),
        (navegador.superusuario, 200, 200),
    ):
        resposta = navegador.get(PAGINA, usuario)
        assert resposta.status_code == pagina, usuario
        assert navegador.get(JSON_DESENHOS, usuario).status_code == desenhos, usuario
        if pagina != 200:
            assert "Rua Goiás" not in resposta.content.decode()
    assert "/login" in navegador.get(PAGINA)["Location"]
    # sem a troca de portal, as rotas não existem
    for endereco in (PAGINA, JSON_DESENHOS):
        resposta = navegador.get(endereco, navegador.superusuario, cookie=False)
        assert resposta.status_code == 404


@pytest.mark.spec("ZON-TEL-080")
@pytest.mark.parametrize("metodo", ["post", "put", "patch", "delete"])
def test_telas_so_aceitam_leitura(cenario, navegador, metodo):
    cliente = Client(HTTP_HOST="localhost")
    cliente.force_login(navegador.superusuario)
    cliente.cookies[s_portal.COOKIE_PORTAL] = navegador.cookie
    for endereco in (PAGINA, JSON_DESENHOS):
        assert getattr(cliente, metodo)(endereco).status_code == 405


@pytest.mark.spec("ZON-TEL-081")
def test_servico_nao_entrega_nada_a_quem_nao_le(cenario, servico, comum):
    for usuario in (AnonymousUser(), comum):
        assert servico.pagina(usuario, "zr1")["tipos"] == []
        assert servico.pagina(usuario, "zr1")["escolhida"] == ""
        assert servico.desenhos(usuario) == {"zonas": {}}
    # só a permissão da zona, sem a do desenho, também não basta
    comum.user_permissions.add(
        Permission.objects.get(
            content_type__app_label="zoneamento", codename="list_zona"
        )
    )
    comum = type(comum).objects.get(pk=comum.pk)
    assert Zona.service.visiveis(comum, Zona.objects.all()).exists()
    assert servico.desenhos(comum) == {"zonas": {}}


@pytest.mark.spec("ZON-TEL-082")
def test_respostas_privadas_e_so_com_o_que_a_tela_mostra(cenario, navegador, servico):
    for endereco in (PAGINA, JSON_DESENHOS):
        assert "private" in navegador.do_superusuario(endereco)["Cache-Control"]
    zona = por_slug(servico.pagina(navegador.superusuario))["zr1"]
    assert set(zona) == {
        "slug",
        "nome",
        "faixa",
        "hectares",
        "conferencia",
        "desatualizada",
        "avisos",
        "observacao",
        "trechos",
        "itens",
        "desde",
        "fonte",
        "leis",
        "precedencia",
    }
    # o histórico fica de fora: só o publicado sai
    DesenhoDaZona.objects.filter(zona__slug="ze").update(situacao="substituido")
    assert "ze" not in servico.desenhos(navegador.superusuario)["zonas"]


@pytest.mark.spec("ZON-TEL-083")
def test_texto_da_lei_sai_escapado_na_pagina(cenario, navegador):
    html = navegador.do_superusuario(PAGINA).content.decode()
    assert 'alert("lei")' not in html
    assert "<script>alert" not in html
