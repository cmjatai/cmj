"""As telas do arquivo de zoneamento: páginas, ações e JSON
(docs/specs/zoneamento/atualizacao.md)."""

import json
from datetime import date, timedelta

import pytest
from django.contrib.auth.models import Group
from django.test import Client
from django.urls import resolve
from django.utils import timezone

from cmj.cms.models import TrilhaDeRota
from cmj.globalrules import GROUP_V8_TESTADORES, GROUP_ZONEAMENTO_GESTAO
from cmj.v8.services import s_portal
from cmj.zoneamento.models import ArquivoDeZoneamento, Zona
from cmj.zoneamento.services.s_revisao import ServicoDaRevisao

# as cenas são as do fluxo do arquivo
from cmj.zoneamento.tests.test_arquivos import (  # noqa: F401
    BASE,
    FAIXA,
    Situacao,
    areas,
    cidade,
    criar_zona,
    fila,
    hectares,
    operador,
    prefeitura,
    quadrado,
    revisao,
    zona_publicada,
)

pytestmark = pytest.mark.django_db

LISTA = "/admin/zoneamento/arquivos"
JSON = "/v8/zoneamento/arquivos"


class Navegador:
    """Um navegador com o v8 ligado, como cada pessoa o teria."""

    def __init__(self, usuario=None, cookie=True, csrf=False):
        self.cliente = Client(HTTP_HOST="localhost", enforce_csrf_checks=csrf)
        if usuario is not None:
            self.cliente.force_login(usuario)
            if cookie:
                ligado = s_portal.cookie_ativar(usuario)
                self.ligar(ligado["value"] if ligado else None)

    def ligar(self, valor):
        if valor:
            self.cliente.cookies[s_portal.COOKIE_PORTAL] = valor
        return self

    def get(self, endereco, **opcoes):
        return self.cliente.get(endereco, **opcoes)

    def html(self, endereco):
        resposta = self.get(endereco)
        assert resposta.status_code == 200, resposta.status_code
        return resposta.content.decode()

    def enviar(self, endereco, corpo):
        return self.cliente.post(
            endereco, json.dumps(corpo), content_type="application/json"
        )


@pytest.fixture
def rui(operador):  # noqa: F811
    return Navegador(operador)


@pytest.mark.spec("ZON-ATU-080", "V8-PORTAL-015")
def test_o_grupo_nasce_vazio_liga_o_v8_e_so_grava_o_que_opera():
    grupo = Group.objects.get(name=GROUP_ZONEAMENTO_GESTAO)
    dadas = {
        f"{p.content_type.app_label}.{p.codename}" for p in grupo.permissions.all()
    }
    assert s_portal.PERMISSAO_ATIVAR in dadas and "core.menu_administracao" in dadas
    gravam = {p for p in dadas if p.split(".")[1].startswith(("add_", "change_"))}
    assert gravam == {
        "zoneamento.add_arquivodezoneamento",
        "zoneamento.change_arquivodezoneamento",
        "zoneamento.change_mudancadoarquivo",
        "zoneamento.add_publicacaodozoneamento",
        # conferir e cuidar do cadastro (ZON-ATU-089)
        "zoneamento.change_desenhodazona",
        "zoneamento.add_tipodezona",
        "zoneamento.change_tipodezona",
        "zoneamento.add_zona",
        "zoneamento.change_zona",
    }
    assert {p for p in dadas if ".delete_" in p} == {
        "zoneamento.delete_tipodezona",
        "zoneamento.delete_zona",
    }
    assert grupo.user_set.count() == 0


@pytest.mark.spec("ZON-ATU-080")
def test_o_grupo_sozinho_chega_a_tudo(rui, prefeitura):  # noqa: F811
    arquivo = prefeitura.enviar(areas())
    for endereco in (
        "/admin",
        LISTA,
        f"{LISTA}/{arquivo.pk}",
        f"{JSON}/{arquivo.pk}/",
        "/zoneamento",
    ):
        assert rui.get(endereco).status_code == 200, endereco
    assert "Arquivos da Prefeitura" in rui.html("/admin")


@pytest.mark.spec("ZON-ATU-080", "ZON-ATU-084")
def test_quem_nao_opera_nao_ve_nem_grava(
    prefeitura, revisao, operador, django_user_model  # noqa: F811
):
    cookie = s_portal.cookie_ativar(operador)["value"]
    comum = django_user_model.objects.create_user("c-tel@exemplo.invalid", "x")
    testador = django_user_model.objects.create_user("t-tel@exemplo.invalid", "x")
    testador.groups.add(Group.objects.get(name=GROUP_V8_TESTADORES))
    pk = revisao.pk
    paginas = [LISTA, f"{LISTA}/{pk}", f"{LISTA}/{pk}/original"]
    acoes = [
        f"{LISTA}/{pk}/{acao}"
        for acao in ("ler-de-novo", "descartar", "desfazer", "corrigir")
    ]
    leituras = [f"{JSON}/{pk}/", f"{JSON}/{pk}/situacao/"]
    gravacoes = [
        f"{JSON}/{pk}/{acao}/"
        for acao in ("escolhas", "decisao", "grupo", "zona", "publicar")
    ]
    for usuario, pagina, dados in (
        (None, 302, 401),
        (comum, 403, 403),
        (testador, 403, 403),
    ):
        navegador = Navegador(usuario, cookie=False).ligar(cookie)
        for endereco in paginas:
            assert navegador.get(endereco).status_code == pagina, endereco
        for endereco in (LISTA, *acoes):
            assert navegador.cliente.post(endereco).status_code == pagina, endereco
        for endereco in leituras:
            assert navegador.get(endereco).status_code == dados, endereco
        for endereco in gravacoes:
            assert navegador.enviar(endereco, {}).status_code == dados, endereco
    # sem a troca de portal, as rotas não existem
    sem_cookie = Navegador(operador, cookie=False)
    for endereco in (*paginas, *leituras):
        assert sem_cookie.get(endereco).status_code == 404, endereco


@pytest.mark.spec("ZON-ATU-081")
def test_acoes_so_por_post_e_com_protecao_contra_falsificacao(
    prefeitura, revisao, operador  # noqa: F811
):
    pk = revisao.pk
    acoes = [
        f"{LISTA}/{pk}/{acao}"
        for acao in ("ler-de-novo", "descartar", "desfazer", "corrigir")
    ]
    acoes += [
        f"{JSON}/{pk}/{acao}/"
        for acao in ("escolhas", "decisao", "grupo", "zona", "publicar")
    ]
    navegador, protegido = Navegador(operador), Navegador(operador, csrf=True)
    for endereco in acoes:
        assert navegador.get(endereco).status_code == 405, endereco
        assert protegido.enviar(endereco, {}).status_code == 403, endereco
    assert protegido.cliente.post(LISTA).status_code == 403
    revisao.refresh_from_db()
    assert revisao.situacao == Situacao.EM_REVISAO


# --- Envio -----------------------------------------------------------------------------


def formulario(prefeitura, conjunto, **campos):  # noqa: F811
    return {
        "titulo": "Mapa <i>novo</i>",
        "data": "2018-03-01",
        "arquivo": prefeitura.upload(conjunto),
        **campos,
    }


@pytest.mark.spec("ZON-ATU-001", "ZON-ATU-007")
def test_envio_pela_tela(rui, prefeitura, fila):  # noqa: F811
    html = rui.html(LISTA)
    assert "tem de ser o de 2018" in html and 'data-zon="confirma"' not in html
    # o primeiro que não é o da base pede a confirmação, sem gravar nada
    resposta = rui.cliente.post(LISTA, formulario(prefeitura, areas()))
    assert resposta.status_code == 400
    assert 'data-zon="confirma"' in resposta.content.decode()
    assert not ArquivoDeZoneamento.objects.exists()
    resposta = rui.cliente.post(LISTA, formulario(prefeitura, areas(), confirma="on"))
    arquivo = ArquivoDeZoneamento.objects.get()
    assert resposta.status_code == 302
    assert resposta["Location"] == f"{LISTA}/{arquivo.pk}"
    assert fila.pedidos == [("ler", arquivo.pk)]
    html = rui.html(LISTA)
    assert "Mapa &lt;i&gt;novo&lt;/i&gt;" in html and "<i>novo" not in html
    assert "Recebido" in html


@pytest.mark.spec("ZON-ATU-003")
def test_arquivo_repetido_mostra_o_link(rui, prefeitura):  # noqa: F811
    arquivo = prefeitura.enviar(areas())
    resposta = rui.cliente.post(
        LISTA, formulario(prefeitura, areas(), data="2030-01-01")
    )
    assert resposta.status_code == 400
    assert f'href="{LISTA}/{arquivo.pk}">Abrir o envio' in resposta.content.decode()


def test_campos_obrigatorios_do_envio(rui, prefeitura):  # noqa: F811
    resposta = rui.cliente.post(LISTA, {"titulo": ""})
    assert resposta.status_code == 400
    assert resposta.content.decode().count('class="v8-erro-campo"') == 3


@pytest.mark.spec("ZON-ATU-003", "ZON-ATU-084")
def test_original_sai_so_para_baixar_com_o_nome_recebido(
    rui, prefeitura, cidade, settings  # noqa: F811
):
    arquivo = prefeitura.enviar(areas())
    resposta = rui.get(f"{LISTA}/{arquivo.pk}/original")
    assert resposta["X-Accel-Redirect"] == f"/midiaprotegida/{arquivo.caminho}"
    assert resposta["Content-Disposition"].startswith("attachment; filename")
    assert resposta["Content-Type"] == "application/octet-stream"
    assert resposta["X-Content-Type-Options"] == "nosniff"
    assert "no-store" in resposta["Cache-Control"]
    settings.DEBUG = True
    resposta = rui.get(f"{LISTA}/{arquivo.pk}/original")
    with open(cidade.local(arquivo.caminho), "rb") as guardado:
        assert b"".join(resposta.streaming_content) == guardado.read()


# --- Página do arquivo -----------------------------------------------------------------


@pytest.mark.spec("ZON-ATU-018", "ZON-ATU-030")
def test_pagina_do_arquivo_legivel_sem_javascript(rui, revisao):  # noqa: F811
    html = rui.html(f"{LISTA}/{revisao.pk}")
    assert 'data-vue-island="zoneamento-revisao"' in html
    for parte in (
        "Situação: <strong>Em revisão</strong>",
        "Comparado com Mapa",
        "ative o JavaScript",
        "<td>1</td><td>ZR-02</td><td>ZE</td><td>1,00</td><td>Sem decisão</td>",
        "Os tipos vieram da legenda do desenho.",
        "Ler de novo",
        "Descartar",
    ):
        assert parte in html, parte
    assert "MultiPolygon" not in html


@pytest.mark.spec("ZON-ATU-027")
def test_arquivo_superado_fica_para_leitura(rui, prefeitura, revisao):  # noqa: F811
    novo = prefeitura.enviar(areas(faixa=FAIXA, mais=("ZI", quadrado(5000, 0))))
    html = rui.html(f"{LISTA}/{revisao.pk}")
    assert 'data-zon="mais-novo"' in html and f"{LISTA}/{novo.pk}" in html
    assert "Descartar</button>" not in html
    dados = rui.get(f"{JSON}/{revisao.pk}/").json()
    assert dados["edita"] is False and dados["dispositivos"] == []


@pytest.mark.spec("ZON-ATU-006", "ZON-ATU-005")
def test_ler_de_novo_e_descartar_pela_pagina(rui, prefeitura, revisao):  # noqa: F811
    pagina = f"{LISTA}/{revisao.pk}"
    resposta = rui.cliente.post(f"{pagina}/ler-de-novo")
    assert (resposta.status_code, resposta["Location"]) == (302, pagina)
    revisao.refresh_from_db()
    assert revisao.situacao == Situacao.RECEBIDO
    # enquanto lê, as ações não valem e a página diz por quê
    rui.cliente.post(f"{pagina}/descartar")
    assert "não pode ser descartado" in rui.html(pagina)
    prefeitura.ler(revisao)
    rui.cliente.post(f"{pagina}/descartar")
    revisao.refresh_from_db()
    assert revisao.situacao == Situacao.DESCARTADO


@pytest.mark.spec("ZON-ATU-006")
def test_publicacao_interrompida_oferece_a_volta_sem_falar_em_apagar(
    rui, prefeitura, revisao  # noqa: F811
):
    prefeitura.aceitar(revisao, destino="ze")
    ArquivoDeZoneamento.objects.filter(pk=revisao.pk).update(
        situacao=Situacao.PUBLICANDO,
        situacao_desde=timezone.now() - timedelta(hours=1),
    )
    pagina = f"{LISTA}/{revisao.pk}"
    html = rui.html(pagina)
    assert "Voltar à revisão" in html and 'data-zon="interrompida"' in html
    assert "serão apagadas" not in html
    resposta = rui.cliente.post(f"{pagina}/ler-de-novo", follow=True)
    assert "com as decisões que tinha" in resposta.content.decode()
    assert revisao.mudancas.get().decisao == "aceita"


@pytest.mark.spec("ZON-ATU-008")
def test_corrigir_pela_pagina(rui, prefeitura, revisao):  # noqa: F811
    pagina = f"{LISTA}/{revisao.pk}"
    assert 'data-zon="corrigir"' in rui.html(pagina)
    for data in ("", "x", "2020-13-45"):
        rui.cliente.post(f"{pagina}/corrigir", {"titulo": "Novo", "data": data})
        assert "Informe a data" in rui.html(pagina)
    rui.cliente.post(
        f"{pagina}/corrigir", {"titulo": "Mapa de 2020", "data": "2020-05-04"}
    )
    revisao.refresh_from_db()
    assert (revisao.titulo, revisao.data) == ("Mapa de 2020", date(2020, 5, 4))
    prefeitura.aceitar(revisao, destino="ze")
    prefeitura.publicar(revisao)
    assert 'data-zon="corrigir"' not in rui.html(pagina)


@pytest.mark.spec("ZON-ATU-018")
def test_resumo_do_geojson_e_o_que_a_ilha_pode_trocar(rui, prefeitura):  # noqa: F811
    parcial = prefeitura.enviar_geojson(({"tipo": "ZE"}, quadrado(0, 0, 25)))
    html = rui.html(f"{LISTA}/{parcial.pk}")
    assert "1 área no arquivo, comparada com o mapa de hoje" in html
    assert "1 diferença de traço" in html and "ficou de fora" in html
    assert "Nenhuma área do arquivo muda o mapa" in html
    assert "em relação ao anterior" not in html
    # só o desenho completo tem camada e tipo a trocar, e só antes de publicar
    servico = ServicoDaRevisao.from_settings()
    usuario = prefeitura.usuario
    assert servico.para_a_ilha(usuario, parcial)["refaz"] is False
    completo = prefeitura.enviar(areas())
    assert servico.para_a_ilha(usuario, completo)["refaz"] is True
    prefeitura.enviar(areas(faixa=FAIXA))
    assert servico.para_a_ilha(usuario, completo)["refaz"] is False


@pytest.mark.spec("ZON-ATU-045", "ZON-ATU-081")
def test_desfazer_pela_pagina_so_a_publicacao_mostrada(
    rui, prefeitura, revisao, fila  # noqa: F811
):
    prefeitura.aceitar(revisao, destino="ze")
    publicacao = prefeitura.publicar(revisao)
    pagina = f"{LISTA}/{revisao.pk}"
    assert f'name="publicacao" value="{publicacao.pk}"' in rui.html(pagina)
    fila.pedidos.clear()
    for valor in ("", "x", str(publicacao.pk + 1), "-1", "²", "1" * 40):
        rui.cliente.post(f"{pagina}/desfazer", {"publicacao": valor})
    assert fila.pedidos == []
    rui.cliente.post(f"{pagina}/desfazer", {"publicacao": publicacao.pk})
    rui.cliente.post(f"{pagina}/desfazer", {"publicacao": publicacao.pk})
    assert fila.pedidos == [("desfazer", publicacao.pk)]


@pytest.mark.spec("ZON-ATU-045")
def test_a_confirmacao_de_desfazer_diz_o_que_se_perde(
    rui, prefeitura, revisao  # noqa: F811
):
    prefeitura.aceitar(revisao, destino="ze")
    prefeitura.publicar(revisao)
    pagina = f"{LISTA}/{revisao.pk}"
    assert "você pode publicar de novo" in rui.html(pagina)
    novo = prefeitura.enviar(areas(faixa=FAIXA, mais=("ZI", quadrado(5000, 0))))
    ArquivoDeZoneamento.objects.filter(pk=novo.pk).update(titulo="Mapa de 2030")
    html = rui.html(pagina)
    assert "Mapa de 2030 contava com ela e terá de ser lido de novo" in html
    assert "você pode publicar de novo" not in html


@pytest.mark.spec("ZON-ATU-045")
def test_desfazer_some_enquanto_o_mapa_e_atualizado(
    rui, prefeitura, revisao  # noqa: F811
):
    prefeitura.aceitar(revisao, destino="ze")
    publicacao = prefeitura.publicar(revisao)
    pagina = f"{LISTA}/{revisao.pk}"
    rui.cliente.post(f"{pagina}/desfazer", {"publicacao": publicacao.pk})
    assert 'name="publicacao"' not in rui.html(pagina)
    resposta = rui.cliente.post(
        f"{pagina}/desfazer", {"publicacao": publicacao.pk}, follow=True
    )
    html = resposta.content.decode()
    assert "Espere terminar" in html and "já não é ela" not in html


# --- JSON da revisão -------------------------------------------------------------------


@pytest.mark.spec("ZON-ATU-025", "ZON-ATU-030", "ZON-ATU-031")
def test_json_da_revisao(rui, revisao):  # noqa: F811
    resposta = rui.get(f"{JSON}/{revisao.pk}/")
    assert "no-store" in resposta["Cache-Control"]
    dados = resposta.json()
    (mudanca,) = dados["mudancas"]
    zr2 = Zona.objects.get(slug="zr2")
    assert mudanca["atingidas"] == [{"zona": zr2.pk, "hectares": 1.0}]
    assert (mudanca["sobrepostas"], mudanca["indicada"]) == ([], None)
    assert mudanca["geometria"]["type"] == "MultiPolygon"
    assert dados["textos"][str(zr2.pk)] == ["Memorial descritivo de zr2."]
    assert dados["decisoes"][str(mudanca["chave"])] == {
        "decisao": "pendente",
        "destino": None,
        "lei": "",
        "publicada": False,
    }
    assert dados["edita"] is True and dados["balanco"]["sem_decisao"] == 1
    # nada de quem enviou, do nome nem do caminho do arquivo
    texto = resposta.content.decode()
    assert "@exemplo.invalid" not in texto and ".dxf" not in texto


@pytest.mark.spec("ZON-ATU-010")
def test_situacao_e_leve(rui, revisao):  # noqa: F811
    dados = rui.get(f"{JSON}/{revisao.pk}/situacao/").json()
    assert dados == {"situacao": "em_revisao", "mensagem": "", "parado": False}


@pytest.mark.spec("ZON-ATU-031", "ZON-ATU-032", "ZON-ATU-034", "ZON-ATU-043")
def test_decidir_e_publicar_pelo_json(rui, prefeitura, revisao, fila):  # noqa: F811
    base = f"{JSON}/{revisao.pk}"
    (mudanca,) = revisao.mudancas.all()
    resposta = rui.enviar(
        f"{base}/decisao/", {"mudanca": mudanca.pk, "decisao": "aceita"}
    )
    assert resposta.status_code == 400
    assert resposta.json()["errors"] == {
        "destino": ["Escolha a zona que recebe a área."]
    }
    # a faixa é quase toda a zona vizinha: ela vai sair do mapa
    ze = Zona.objects.get(slug="ze")
    dados = rui.enviar(
        f"{base}/decisao/",
        {"mudanca": mudanca.pk, "decisao": "aceita", "destino": ze.pk, "lei": "Lei 1"},
    ).json()
    assert dados["decisoes"][str(mudanca.pk)]["destino"] == ze.pk
    assert dados["balanco"] == {
        "aceitas": 1,
        "sem_decisao": 0,
        "sem_lei": 0,
        "saem_do_mapa": 0,
        "mudam": ["Zona ze", "Zona zr2"],
        "saem": [],
    }
    fila.pedidos.clear()
    recusado = rui.enviar(f"{base}/publicar/", {"retrato": "velho"})
    assert recusado.status_code == 400 and fila.pedidos == []
    dados = rui.enviar(f"{base}/publicar/", {"retrato": dados["retrato"]}).json()
    assert dados["situacao"] == "publicando"
    assert fila.pedidos == [("publicar", revisao.pk)]
    # dois cliques: o segundo já não encontra o arquivo em revisão
    assert rui.enviar(f"{base}/publicar/", {"retrato": ""}).status_code == 400


@pytest.mark.spec("ZON-ATU-043", "ZON-ATU-048")
def test_balanco_diz_que_zona_sai_do_mapa(rui, prefeitura):  # noqa: F811
    prefeitura.enviar(areas())
    arquivo = prefeitura.enviar(areas(zi=("ZE", BASE["zi"][1])))
    prefeitura.aceitar(arquivo, destino="ze", lei="")
    balanco = rui.get(f"{JSON}/{arquivo.pk}/").json()["balanco"]
    assert (balanco["mudam"], balanco["saem"]) == (["Zona ze"], ["Zona zi"])
    assert balanco["sem_lei"] == 1


@pytest.mark.spec("ZON-ATU-040", "ZON-ATU-043")
def test_balanco_do_destino_desenhado_por_cima(rui, prefeitura):  # noqa: F811
    zona_publicada("parque", "ZIA", quadrado(0, 0, 100), recortavel=False)
    arquivo = prefeitura.enviar_geojson(({"zona": "parque"}, quadrado(0, 0, 200)))
    prefeitura.aceitar(arquivo, destino="parque")
    dados = rui.get(f"{JSON}/{arquivo.pk}/").json()
    # ninguém perde a área: só o parque muda
    assert (dados["balanco"]["mudam"], dados["balanco"]["saem"]) == (
        ["Zona parque"],
        [],
    )
    assert [z["slug"] for z in dados["zonas"] if z["por_cima"]] == ["parque"]
    antes = {slug: hectares(slug) for slug in BASE}
    prefeitura.publicar(arquivo)
    assert {slug: hectares(slug) for slug in BASE} == antes
    assert hectares("parque") == 4.0


@pytest.mark.spec("ZON-ATU-031", "ZON-ATU-033")
def test_grupo_e_zona_pelo_json(rui, prefeitura, revisao):  # noqa: F811
    base = f"{JSON}/{revisao.pk}"
    opcoes = rui.get(f"{base}/").json()["dispositivos"]
    resposta = rui.enviar(f"{base}/zona/", {"tipo": "ZE", "nome": "ZE nova"})
    assert "dispositivo" in resposta.json()["errors"]
    criada = rui.enviar(
        f"{base}/zona/",
        {"tipo": "ZE", "nome": "ZE nova", "dispositivo": opcoes[0]["chave"]},
    ).json()["criada"]
    dados = rui.enviar(
        f"{base}/grupo/",
        {"de": "ZR-02", "para": "ZE", "decisao": "aceita", "destino": criada},
    ).json()
    assert dados["quantas"] == 1
    assert dados["balanco"]["mudam"] == ["ZE nova", "Zona zr2"]


@pytest.mark.spec("ZON-ATU-081", "ZON-ATU-087")
@pytest.mark.parametrize(
    "acao, corpo",
    [
        ("decisao", {"mudanca": "1 or 1=1", "decisao": "aceita"}),
        ("decisao", {"mudanca": True, "decisao": "aceita"}),
        ("decisao", {"mudanca": 10**30, "decisao": "recusada"}),
        ("grupo", {"de": [], "para": {}, "decisao": None}),
        ("zona", {"tipo": 1, "nome": ["x"], "dispositivo": "1"}),
        ("escolhas", {"camadas": "x"}),
        ("escolhas", {"tipos": {"a": 1}}),
        ("escolhas", {"camadas": ["../../etc"]}),
        ("publicar", {"retrato": 1}),
        ("zona", {"tipo": "ZE", "nome": "ZE\0"}),
        ("grupo", {"de": "\ud800", "para": "ZE", "decisao": "recusada"}),
        ("escolhas", {"camadas": ["\0"]}),
    ],
)
def test_corpo_fora_do_formato_e_recusado(rui, revisao, acao, corpo):  # noqa: F811
    resposta = rui.enviar(f"{JSON}/{revisao.pk}/{acao}/", corpo)
    assert resposta.status_code in (400, 404)
    revisao.refresh_from_db()
    assert revisao.situacao == Situacao.EM_REVISAO
    assert revisao.mudancas.get().decisao == "pendente"


def test_corpo_que_nao_e_objeto(rui, revisao):  # noqa: F811
    assert rui.enviar(f"{JSON}/{revisao.pk}/decisao/", [1]).status_code == 400
    assert rui.enviar(f"{JSON}/0/decisao/", {}).status_code == 404


@pytest.mark.spec("ZON-ATU-011", "ZON-ATU-013")
def test_completar_pela_tela(rui, prefeitura, fila):  # noqa: F811
    arquivo = prefeitura.enviar(areas(), fora_da_legenda=("ZI",))
    dados = rui.get(f"{JSON}/{arquivo.pk}/").json()
    (falta,) = [c for c in dados["combinacoes"] if "geometria" in c]
    assert falta["sugestao"] == "ZI"
    assert dados["camadas"] == [{"nome": "zoneamentos", "areas": 8, "usada": True}]
    fila.pedidos.clear()
    rui.enviar(
        f"{JSON}/{arquivo.pk}/escolhas/",
        {"tipos": {falta["combinacao"]: None}, "confirma": True},
    )
    assert fila.pedidos == [("ler", arquivo.pk)]
    assert prefeitura.ler(arquivo).situacao == Situacao.REFERENCIA


# --- Menu, trilha e mapa público -------------------------------------------------------


@pytest.mark.spec("ZON-ATU-060")
def test_menu_so_para_quem_opera(rui, operador, django_user_model):  # noqa: F811
    assert f'href="{LISTA}"' in rui.html("/admin")
    estrutura = django_user_model.objects.create_user("e@exemplo.invalid", "x")
    estrutura.groups.add(Group.objects.get(name="CMS - Estrutura"))
    cookie = s_portal.cookie_ativar(operador)["value"]
    outro = Navegador(estrutura, cookie=False).ligar(cookie)
    assert f'href="{LISTA}"' not in outro.html("/admin")


@pytest.mark.spec("ZON-ATU-061")
def test_trilhas_das_telas(rui, prefeitura, tmp_path):  # noqa: F811
    from cmj.zoneamento.services.s_carga import ResultadoDaCarga, ServicoDeCarga

    carga = ServicoDeCarga.from_settings()
    enderecos = {
        "zoneamento_arquivos": LISTA,
        "zoneamento_arquivo": f"{LISTA}/1",
        "zoneamento_conferencias": "/admin/zoneamento/conferencia",
        "zoneamento_conferencia": "/admin/zoneamento/conferencia/zr1",
        "autocrud:zoneamento": "/admin/zoneamento/zonas",
    }
    for alcance, nome in carga.TRILHAS:
        rota = resolve(enderecos[nome], urlconf="cmj.v8.urls_raiz")
        assert nome == (rota.view_name if alcance == "rota" else rota.namespace)
    TrilhaDeRota.objects.create(nome="zoneamento_arquivos", rotulo="Desenhos")
    resultado = ResultadoDaCarga()
    carga.trilhas(resultado)
    assert resultado.trilhas == [
        nome for _, nome in carga.TRILHAS if nome != "zoneamento_arquivos"
    ]
    carga.trilhas(ResultadoDaCarga())
    assert TrilhaDeRota.objects.filter(nome__contains="zoneamento").count() == 5
    # o rótulo que a pessoa deu continua valendo, e o arquivo fica sob a lista
    assert "Desenhos" in rui.html(LISTA)
    arquivo = prefeitura.enviar(areas())
    html = rui.html(f"{LISTA}/{arquivo.pk}")
    assert f'href="{LISTA}">Arquivos do zoneamento</a>' in html


@pytest.mark.spec("ZON-ATU-041", "ZON-ATU-083")
def test_mapa_publico_muda_sem_mostrar_quem_nem_o_arquivo(
    rui, prefeitura, revisao  # noqa: F811
):
    prefeitura.aceitar(revisao, destino="ze")
    prefeitura.publicar(revisao)
    html = rui.html("/zoneamento")
    assert "Mapa (" in html  # a fonte do desenho
    for proibido in ("op-zon@exemplo", ".dxf", "Mapa &lt;b&gt;", revisao.caminho):
        assert proibido not in html
    desenhos = rui.get("/v8/zoneamento/desenhos/").content.decode()
    assert "exemplo" not in desenhos and "caminho" not in desenhos


@pytest.mark.spec("ZON-ATU-088")
def test_tarefas_na_fila_que_existe_e_com_limite():
    from cmj.zoneamento import tasks

    for nome in tasks.__all__:
        tarefa = getattr(tasks, nome)
        assert tarefa.queue == "cq_core" and tarefa.ignore_result
        assert 0 < tarefa.soft_time_limit < tarefa.time_limit
        # quem ficou parado além do prazo da tela já não está rodando
        assert (
            tarefa.time_limit + 600 < ArquivoDeZoneamento.service.PRAZO.total_seconds()
        )


@pytest.mark.spec("ZON-ATU-082")
def test_fila_so_recebe_a_chave_e_depois_da_transacao(
    prefeitura, monkeypatch, django_capture_on_commit_callbacks  # noqa: F811
):
    from cmj.zoneamento import tasks
    from cmj.zoneamento.services.s_fila import FilaDoZoneamento

    enviados = []
    for tarefa in (tasks.task_zoneamento_ler, tasks.task_zoneamento_desfazer):
        monkeypatch.setattr(tarefa, "apply_async", lambda **o: enviados.append(o))
    with django_capture_on_commit_callbacks(execute=True):
        FilaDoZoneamento().ler(7)
        FilaDoZoneamento().desfazer(3, 7)
        assert enviados == []
    # se a tarefa for morta à força, outra avisa o arquivo, e só com a chave dele
    assert [envio["args"] for envio in enviados] == [(7,), (3,)]
    for envio in enviados:
        assert envio["link_error"] == tasks.task_zoneamento_interrompida.si(7)
        assert envio["link_error"].immutable

    def quebrada(**_):
        raise ConnectionError("redis")

    # a fila fora do ar não derruba a tela
    monkeypatch.setattr(tasks.task_zoneamento_ler, "apply_async", quebrada)
    with django_capture_on_commit_callbacks(execute=True):
        FilaDoZoneamento().ler(7)


def test_datas_do_envio_em_ordem(rui, prefeitura):  # noqa: F811
    prefeitura.enviar(areas())
    resposta = rui.cliente.post(
        LISTA, formulario(prefeitura, areas(faixa=FAIXA), data=date(2001, 1, 1))
    )
    assert resposta.status_code == 400 and "mais antigo" in resposta.content.decode()
    assert hectares("ze") == 16.0 and criar_zona
