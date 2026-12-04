"""Telas no v8: serviço, páginas e JSON (docs/specs/transferegov/telas.md)."""

import json
from datetime import date, timedelta

import pytest
from django.contrib.auth.models import Group
from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.urls import get_resolver, resolve

from cmj.globalrules import GROUP_V8_TESTADORES
from cmj.transferegov.models import (
    Captura,
    ExecucaoDaColeta,
    MunicipioMonitorado,
    Transferencia,
)
from cmj.transferegov.services.s_coleta import PedidoDaColeta
from cmj.transferegov.services.s_telas import (
    ClassificadorDePrazo,
    FiltrosDaConsulta,
    ServicoDasTelas,
    TomDaSituacao,
)
from cmj.transferegov.tests.conftest import JATAI, MINEIROS
from cmj.transferegov.views import v_telas
from cmj.v8.services import s_portal

pytestmark = pytest.mark.django_db

HOJE = date(2026, 12, 3)
EXPLORADOR = "/transferencias-federais"
JSON_LISTA = "/v8/transferegov/transferencias/"
JSON_LINHA = "/v8/transferegov/linha-do-tempo/"


class Navegador:
    """Pede as telas com o cookie da troca de portal, emitido por um superusuário."""

    def __init__(self, superusuario):
        self.superusuario = superusuario
        self.cookie = s_portal.cookie_ativar(superusuario)["value"]

    def get(self, endereco, usuario=None, cookie=True):
        cliente = Client(HTTP_HOST="localhost")
        if usuario is not None:
            cliente.force_login(usuario)
        if cookie:
            cliente.cookies[s_portal.COOKIE_PORTAL] = self.cookie
        return cliente.get(endereco)

    def do_superusuario(self, endereco):
        return self.get(endereco, self.superusuario)

    def json(self, endereco):
        resposta = self.do_superusuario(endereco)
        assert resposta.status_code == 200, resposta.content[:300]
        return json.loads(resposta.content)


@pytest.fixture
def superusuario(django_user_model):
    return django_user_model.objects.create_superuser("su-tgv@exemplo.invalid", "x")


@pytest.fixture
def comum(django_user_model):
    return django_user_model.objects.create_user("comum-tel@exemplo.invalid", "x")


@pytest.fixture
def testador(django_user_model):
    """Conta comum só no grupo "Testadores do V8" (TGV-TEL-002, D1)."""
    usuario = django_user_model.objects.create_user("testador-tel@exemplo.invalid", "x")
    usuario.groups.add(Group.objects.get(name=GROUP_V8_TESTADORES))
    # sem o cache de permissões do objeto
    return django_user_model.objects.get(pk=usuario.pk)


@pytest.fixture
def navegador(superusuario):
    return Navegador(superusuario)


@pytest.fixture
def hoje(monkeypatch):
    monkeypatch.setattr(ServicoDasTelas, "from_settings", ServicoDasTelasDoTeste.criar)
    # a view guarda a fábrica do serviço na definição da classe: sem trocá-la, as telas
    # usariam a data real
    monkeypatch.setattr(
        v_telas.AcessoDoTransferegov,
        "fabrica_de_servico",
        ServicoDasTelasDoTeste.criar,
    )
    return HOJE


class ServicoDasTelasDoTeste:
    """O serviço das telas com a data de hoje fixa."""

    @classmethod
    def criar(cls):
        from cmj.mixins import BuscaTextual
        from cmj.transferegov.services.s_telas import (
            EnderecosDasTelas,
            FacetasDaConsulta,
            FrescorDaFonte,
        )
        from cmj.transferegov.unificado.eventos import MontadorDeEventos

        return ServicoDasTelas(
            ClassificadorDePrazo(),
            EnderecosDasTelas.from_rotas(),
            FacetasDaConsulta(BuscaTextual()),
            FrescorDaFonte(),
            MontadorDeEventos(),
            hoje=ServicoDasTelasDoTeste.hoje,
        )

    @staticmethod
    def hoje():
        return HOJE


class Carga:
    """Coleta um cenário pela API falsa e devolve as transferências."""

    def __init__(self, montador, cenario):
        self.montador = montador
        self.cenario = cenario

    def coletar(self):
        self.montador.montar().executar(PedidoDaColeta(forcar=True))
        return Transferencia.objects.all()


@pytest.fixture
def carga(montador, cenario, hoje):
    cenario.propostas(
        JATAI,
        nr_proposta="100/2026",
        objeto_proposta="Pavimentação asfáltica do Setor Mauro Bento",
        sit_proposta_grupo="Em Análise pelo Órgão Concedente",
        dia_proposta=str(HOJE - timedelta(days=200)),
        dia_inic_vigencia_proposta=None,
        dia_fim_vigencia_proposta=None,
        data_analise_pb=None,
        data_event_celebracao=None,
        ano_prop="2026",
        vl_repasse_prop=1000.0,
        vl_contrapartida_prop=50.0,
    )
    cenario.propostas(
        JATAI,
        nr_proposta="101/2024",
        objeto_proposta="Aquisição de equipamentos",
        sit_proposta_grupo="Aprovadas",
        dia_proposta="2024-01-10",
        dia_inic_vigencia_proposta="2024-03-01",
        dia_fim_vigencia_proposta=str(HOJE + timedelta(days=30)),
        data_analise_pb=None,
        data_event_celebracao=None,
        ano_prop="2024",
        vl_repasse_prop=2000.0,
        vl_contrapartida_prop=None,
    )
    cenario.propostas(
        JATAI,
        nr_proposta="102/2020",
        objeto_proposta="Reforma de praça",
        sit_proposta_grupo="Aprovadas",
        dia_proposta="2020-05-05",
        dia_inic_vigencia_proposta="2020-06-01",
        dia_fim_vigencia_proposta=str(HOJE - timedelta(days=30)),
        ano_prop="2020",
        vl_repasse_prop=500.0,
    )
    cenario.ted("UFJ")
    Carga(montador, cenario).coletar()
    return {t.numero: t for t in Transferencia.objects.all()}


# --- Acesso e endereços --------------------------------------------------------------


@pytest.mark.spec("TGV-TEL-001", "TGV-TEL-052")
def test_rotas_so_no_conjunto_da_troca_de_portal():
    raiz = {
        padrao.name
        for padrao in get_resolver("cmj.v8.urls_raiz").url_patterns
        if getattr(padrao, "name", "") and "transferegov" in padrao.name
    }
    assert raiz == {
        "transferegov_explorador",
        "transferegov_dossie",
        "transferegov_json_lista",
        "transferegov_json_linha_do_tempo",
        "transferegov_json_dossie",
        "transferegov_coletas",
        # docs/specs/transferegov/paineis.md, TGV-PAI-060
        "transferegov_json_painel",
        # docs/specs/transferegov/programas-abertos.md, TGV-PAB-060
        "transferegov_programas_abertos",
        # docs/specs/transferegov/sala-de-situacao.md, TGV-SAL-060
        "transferegov_sala",
        "transferegov_json_sala",
    }
    assert resolve("/transferencias-federais").view_name != "transferegov_explorador"
    assert resolve(JSON_LISTA).view_name == "cmj.v8:nao_encontrado"


@pytest.mark.parametrize(
    "endereco, json_",
    [
        (EXPLORADOR, False),
        ("/transferencias-federais/{pk}", False),
        ("/admin/transferegov/coletas", False),
        (JSON_LISTA, True),
        (JSON_LINHA, True),
        ("/v8/transferegov/transferencias/{pk}/", True),
    ],
)
@pytest.mark.spec("TGV-TEL-002", "TGV-TEL-004", "TGV-TEL-080", "TGV-ROT-025")
def test_quem_tem_a_leitura_ve_as_telas(
    navegador, comum, testador, carga, endereco, json_
):
    endereco = endereco.format(pk=Transferencia.objects.order_by("pk").first().pk)
    anonimo = navegador.get(endereco)
    assert anonimo.status_code == (401 if json_ else 302)
    assert navegador.get(endereco, comum).status_code == 403
    assert navegador.do_superusuario(endereco).status_code == 200
    # o grupo "Testadores do V8" vê tudo, menos a página das coletas
    coletas = endereco == "/admin/transferegov/coletas"
    assert navegador.get(endereco, testador).status_code == (403 if coletas else 200)
    sem_cookie = navegador.get(endereco, navegador.superusuario, cookie=False)
    assert sem_cookie.status_code == 404 or (
        sem_cookie.resolver_match
        and sem_cookie.resolver_match.view_name
        not in {
            "transferegov_explorador",
            "transferegov_dossie",
            "transferegov_coletas",
        }
    )
    for view in (
        v_telas.ExploradorView,
        v_telas.DossieView,
        v_telas.ListaJsonView,
        v_telas.LinhaDoTempoJsonView,
        v_telas.DossieJsonView,
    ):
        assert view.exige == "transferegov.list_transferencia"
    assert v_telas.ColetasView.exige == "__superusuario__"


@pytest.mark.spec("TGV-TEL-002")
def test_o_grupo_de_testadores_recebe_a_leitura_da_transferencia():
    grupo = Group.objects.get(name=GROUP_V8_TESTADORES)
    permissoes = {
        f"{p.content_type.app_label}.{p.codename}" for p in grupo.permissions.all()
    }
    assert {
        "transferegov.list_transferencia",
        "transferegov.detail_transferencia",
    } <= permissoes
    # nada além da leitura da transferência no app
    assert {p for p in permissoes if p.startswith("transferegov.")} == {
        "transferegov.list_transferencia",
        "transferegov.detail_transferencia",
    }


@pytest.mark.spec("TGV-TEL-003", "TGV-ROT-020")
def test_leitura_passa_pelo_servico_do_model(carga, comum, testador, superusuario):
    servico = ServicoDasTelasDoTeste.criar()
    filtros = FiltrosDaConsulta()
    pk = Transferencia.objects.first().pk

    assert servico.lista(comum, filtros)["totais"]["quantidade"] == 0
    assert servico.lista(superusuario, filtros)["totais"]["quantidade"] == 4
    assert servico.lista(testador, filtros)["totais"]["quantidade"] == 4
    assert servico.dossie(comum, pk) is None
    assert servico.dossie(testador, pk) is not None


# --- Explorador ----------------------------------------------------------------------


@pytest.mark.spec("TGV-TEL-010", "TGV-TEL-016", "TGV-TEL-070", "TGV-ROT-024")
def test_pagina_do_explorador_legivel_sem_javascript(navegador, carga):
    resposta = navegador.do_superusuario(EXPLORADOR)

    html = resposta.content.decode()
    assert resposta.status_code == 200
    assert (
        'data-vue-island="transferegov-explorador"' in html
        or "transferegov-explorador" in html
    )
    assert 'data-tgv="lista"' in html and "100/2026" in html
    assert 'data-tgv="totais"' in html and "4 transferências" in html
    assert 'data-tgv="fonte"' in html and "dados abertos do Transferegov" in html
    assert 'data-tgv="filtros"' in html
    assert 'type="application/json"' in html


@pytest.mark.spec("TGV-TEL-011", "TGV-TEL-050")
def test_pagina_e_json_entendem_o_mesmo_endereco(navegador, carga):
    pagina = navegador.do_superusuario(f"{EXPLORADOR}?modulo=ted")
    dados = navegador.json(f"{JSON_LISTA}?modulo=ted")

    assert pagina.context["dados"]["linhas"] == dados["linhas"]
    assert [linha["modulo"] for linha in dados["linhas"]] == ["ted"]
    assert set(dados) >= {"filtros", "facetas", "totais", "fonte", "linhas", "pagina"}


@pytest.mark.parametrize(
    "parametros",
    [
        "uf=XX",
        "municipio=abc",
        "modulo=foo",
        "tipo=nada",
        "situacao=qualquer",
        "ano=3000",
        "ordem=objeto;drop",
        "pagina=-1",
        "orgao=" + "x" * 400,
        "visao=outra",
        "campo_inventado=1",
    ],
)
@pytest.mark.spec("TGV-TEL-012", "TGV-TEL-081")
def test_valor_desconhecido_e_ignorado(navegador, carga, parametros):
    dados = navegador.json(f"{JSON_LISTA}?{parametros}")

    assert dados["totais"]["quantidade"] == 4
    assert dados["filtros"] == {}


@pytest.mark.spec("TGV-TEL-013")
def test_facetas_com_a_quantidade_no_resultado_dos_outros_filtros(navegador, carga):
    dados = navegador.json(f"{JSON_LISTA}?modulo=ted")

    modulos = {
        opcao["valor"]: opcao["quantidade"] for opcao in dados["facetas"]["modulo"]
    }
    assert modulos == {"discricionarias": 3, "ted": 1}
    situacoes = {opcao["valor"] for opcao in dados["facetas"]["situacao"]}
    assert situacoes == {Transferencia.objects.get(modulo="ted").situacao}
    municipio = dados["facetas"]["municipio"][0]
    assert municipio == {"valor": str(JATAI), "quantidade": 1, "rotulo": "Jataí-GO"}


@pytest.mark.spec("TGV-TEL-014")
def test_ordenacao_por_lista_fechada_com_padrao_envio_decrescente(navegador, carga):
    padrao = navegador.json(JSON_LISTA)
    por_repasse = navegador.json(f"{JSON_LISTA}?ordem=repasse")

    assert padrao["ordem"] == "-envio"
    numeros = [linha["numero"] for linha in padrao["linhas"] if linha["envio"]]
    assert numeros == ["100/2026", "101/2024", "102/2020"]
    assert [linha["repasse"] for linha in por_repasse["linhas"]][:3] == [
        "500.00",
        "1000.00",
        "2000.00",
    ]


@pytest.mark.spec("TGV-TEL-015")
def test_busca_por_palavras_sem_acento_todas_exigidas(navegador, carga):
    achou = navegador.json(f"{JSON_LISTA}?busca=pavimentacao%20MAURO")
    nada = navegador.json(f"{JSON_LISTA}?busca=pavimentacao%20equipamentos")

    assert [linha["numero"] for linha in achou["linhas"]] == ["100/2026"]
    assert nada["linhas"] == []
    assert "PAVIMENTACAO" in Transferencia.objects.get(numero="100/2026").search.upper()


@pytest.mark.spec("TGV-TEL-016")
def test_lista_em_paginas_de_50_com_totais_e_ausentes(
    navegador, carga, cenario, montador, api
):
    cenario.propostas(JATAI, quantidade=60, dia_proposta="2019-01-01")
    montador.montar().executar(PedidoDaColeta(modulo="discricionarias", forcar=True))
    sumida = api.fontes["discricionarias/propostas"][-1]
    api.fontes["discricionarias/propostas"].remove(sumida)
    montador.montar().executar(PedidoDaColeta(modulo="discricionarias", forcar=True))

    dados = navegador.json(JSON_LISTA)

    assert dados["pagina"] == {"numero": 1, "paginas": 2, "tamanho": 50, "total": 64}
    assert len(dados["linhas"]) == 50
    assert set(dados["linhas"][0]) == {
        "id",
        "endereco",
        "ano",
        "numero",
        "modulo",
        "modulo_rotulo",
        "recebedor",
        "orgao_ou_parlamentar",
        "objeto",
        "repasse",
        "situacao",
        "prazo",
        "envio",
        "fim_vigencia",
        "ausente_desde",
    }
    ausente = navegador.json(f"{JSON_LISTA}?pagina=2&ordem=envio")
    assert [l for l in dados["linhas"] + ausente["linhas"] if l["ausente_desde"]]
    assert dados["totais"]["quantidade"] == 64


# --- Linha do tempo ------------------------------------------------------------------


@pytest.mark.spec("TGV-TEL-020")
def test_linhas_do_gantt(navegador, carga):
    dados = navegador.json(JSON_LINHA)

    linhas = {linha["rotulo"]: linha for linha in dados["linhas"]}
    analise = linhas["100/2026"]
    assert analise["grupo"] == 2026
    assert analise["fim_estimado"] is True
    assert analise["fim"] == str(HOJE - timedelta(days=200) + timedelta(days=180))
    aprovada = linhas["101/2024"]
    assert aprovada["inicio"] == "2024-01-10"
    assert aprovada["fim"] == str(HOJE + timedelta(days=30))
    assert aprovada["fim_estimado"] is False
    assert aprovada["analise_ate"] == "2024-03-01"
    assert [m["tipo"] for m in aprovada["marcos"]][0] == "envio"
    assert aprovada["marcos"][-1] == {
        "tipo": "fim",
        "data": str(HOJE + timedelta(days=30)),
        "rotulo": "fim da vigência",
    }
    assert dados["hoje"] == str(HOJE)


@pytest.mark.spec("TGV-TEL-021")
def test_maiores_riscos_de_prazo(navegador, carga):
    dados = navegador.json(JSON_LINHA)

    niveis = [risco["prazo"]["nivel"] for risco in dados["riscos"]]
    assert niveis == ["vencida", "a_vencer", "parada"]
    assert len(dados["riscos"]) <= 10

    # vigência encerrada há mais de um ano não é risco (D11)
    Transferencia.objects.filter(numero="102/2020").update(
        vigencia_fim=HOJE - timedelta(days=400)
    )
    dados = navegador.json(JSON_LINHA)
    assert [risco["prazo"]["nivel"] for risco in dados["riscos"]] == [
        "a_vencer",
        "parada",
    ]


@pytest.mark.spec("TGV-TEL-022")
def test_acima_do_teto_a_linha_do_tempo_pede_filtro(navegador, carga, monkeypatch):
    monkeypatch.setattr(ServicoDasTelas, "TETO_DA_LINHA_DO_TEMPO", 2)

    dados = navegador.json(JSON_LINHA)
    pagina = navegador.do_superusuario(f"{EXPLORADOR}?visao=linha-do-tempo")

    assert dados["acima_do_teto"] is True
    assert dados["linhas"] == [] and dados["riscos"] == []
    assert 'data-tgv="acima-do-teto"' in pagina.content.decode()


# --- Prazo ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "situacao, envio, fim, nivel, tom, rotulo",
    [
        ("rejeitada", None, None, "encerrada", "neutra", "encerrada"),
        ("cancelada", None, None, "encerrada", "neutra", "encerrada"),
        (
            "em_analise",
            HOJE - timedelta(days=10),
            None,
            "em_analise",
            "info",
            "em análise há 10 dias",
        ),
        (
            "em_analise",
            HOJE - timedelta(days=181),
            None,
            "parada",
            "aviso",
            "análise parada há 181 dias",
        ),
        (
            "aprovada",
            None,
            HOJE - timedelta(days=1),
            "vencida",
            "perigo",
            "vencida há 1 dia",
        ),
        (
            "aprovada",
            None,
            HOJE - timedelta(days=365),
            "vencida",
            "perigo",
            "vencida há 365 dias",
        ),
        (
            "aprovada",
            None,
            HOJE - timedelta(days=366),
            "vigencia_encerrada",
            "neutra",
            "vigência encerrada",
        ),
        ("aprovada", None, HOJE, "a_vencer", "aviso", "vence hoje"),
        (
            "aprovada",
            None,
            HOJE + timedelta(days=90),
            "a_vencer",
            "aviso",
            "faltam 90 dias",
        ),
        (
            "aprovada",
            None,
            HOJE + timedelta(days=91),
            "em_dia",
            "sucesso",
            "faltam 91 dias",
        ),
        ("aprovada", None, None, "sem_prazo", "neutra", "sem prazo"),
    ],
)
@pytest.mark.spec("TGV-TEL-030")
def test_prazo_com_os_limiares_do_painel(situacao, envio, fim, nivel, tom, rotulo):
    transferencia = Transferencia(situacao=situacao, data_envio=envio, vigencia_fim=fim)

    prazo = ClassificadorDePrazo().classificar(transferencia, HOJE)

    assert (prazo.nivel, prazo.tom, prazo.rotulo) == (nivel, tom, rotulo)


@pytest.mark.spec("TGV-TEL-031")
def test_tons_sao_as_cores_semanticas_do_tema(navegador, carga):
    tons = {"sucesso", "aviso", "perigo", "info", "neutra"}
    for situacao in Transferencia.Situacao.values:
        assert TomDaSituacao.de(situacao)["tom"] in tons
    html = navegador.do_superusuario(EXPLORADOR).content.decode()
    assert "v8-etiqueta-ok" in html or "v8-etiqueta-info" in html
    assert "#" not in "".join(
        linha
        for linha in html.splitlines()
        if "v8-etiqueta" in linha and "style=" in linha
    )


# --- Dossiê --------------------------------------------------------------------------


@pytest.mark.spec("TGV-TEL-040", "TGV-TEL-071", "TGV-TEL-083", "TGV-ROT-024")
def test_dossie_com_campos_rotulados_e_calculados_marcados(navegador, carga):
    transferencia = carga["101/2024"]

    dossie = navegador.json(f"/v8/transferegov/transferencias/{transferencia.pk}/")

    campos = {campo["chave"]: campo for campo in dossie["campos"]}
    assert campos["numero"]["valor"] == "101/2024"
    assert campos["valor_repasse"] == {
        "chave": "valor_repasse",
        "rotulo": "Valor de repasse",
        "valor": "2000.00",
        "tipo": "moeda",
        "calculado": False,
    }
    assert campos["situacao"]["calculado"] is True
    assert campos["tipo_de_recebedor"]["calculado"] is True
    assert "valor_contrapartida" not in campos
    texto = json.dumps(dossie)
    for proibido in ("email", "telefone", "fax", "conteudo"):
        assert proibido not in texto


@pytest.mark.spec("TGV-TEL-041", "TGV-TEL-042")
def test_dossie_com_eventos_e_historico(navegador, carga, api, montador):
    transferencia = carga["101/2024"]
    registro = next(
        r
        for r in api.fontes["discricionarias/propostas"]
        if r["nr_proposta"] == "101/2024"
    )
    registro["objeto_proposta"] = "Aquisição de equipamentos hospitalares"
    montador.montar().executar(PedidoDaColeta(modulo="discricionarias", forcar=True))

    dossie = navegador.json(f"/v8/transferegov/transferencias/{transferencia.pk}/")

    assert [e["tipo"] for e in dossie["eventos"]] == ["envio", "vigencia"]
    assert dossie["eventos"][1]["origem"] == "fonte"
    assert dossie["mudancas"] == [
        {
            "campo": "objeto",
            "rotulo": "Objeto",
            "antes": "Aquisição de equipamentos",
            "depois": "Aquisição de equipamentos hospitalares",
            "em": dossie["mudancas"][0]["em"],
        }
    ]
    assert dossie["linha"]["id"] == transferencia.pk


@pytest.mark.spec("TGV-TEL-043", "TGV-TEL-075")
def test_pagina_do_dossie_e_trilha(navegador, carga):
    transferencia = carga["101/2024"]

    resposta = navegador.do_superusuario(f"/transferencias-federais/{transferencia.pk}")

    html = resposta.content.decode()
    assert resposta.status_code == 200
    assert "transferegov-dossie" in html and 'data-tgv="campos"' in html
    assert resposta.context["v8"]["niveis"] == [("Transferências federais", EXPLORADOR)]
    explorador = navegador.do_superusuario(EXPLORADOR)
    assert explorador.context["v8"]["niveis"] == []


@pytest.mark.spec("TGV-TEL-044")
def test_dossie_inexistente_responde_404(navegador, carga):
    assert (
        navegador.do_superusuario("/transferencias-federais/999999").status_code == 404
    )
    resposta = navegador.do_superusuario("/v8/transferegov/transferencias/999999/")
    assert resposta.status_code == 404
    assert resposta["Content-Type"].startswith("application/json")


# --- JSON ----------------------------------------------------------------------------


@pytest.mark.spec("TGV-TEL-051")
def test_json_so_responde_get(navegador, carga):
    cliente = Client(HTTP_HOST="localhost")
    cliente.force_login(navegador.superusuario)
    cliente.cookies[s_portal.COOKIE_PORTAL] = navegador.cookie

    assert cliente.post(JSON_LISTA, {}).status_code == 405


# --- Coletas -------------------------------------------------------------------------


@pytest.mark.spec("TGV-TEL-060")
def test_pagina_de_operador_das_coletas(navegador, carga):
    resposta = navegador.do_superusuario("/admin/transferegov/coletas")

    html = resposta.content.decode()
    assert resposta.status_code == 200
    assert 'data-tgv="abrangencia"' in html and "Jataí-GO (5211909)" in html
    assert 'data-tgv="execucao"' in html
    assert 'data-tgv="fonte"' in html


@pytest.mark.spec("TGV-TEL-061")
def test_telas_nao_gravam_nem_chamam_a_api(navegador, carga, api):
    api.chamadas.clear()
    antes = (Captura.objects.count(), ExecucaoDaColeta.objects.count())
    monitorados = MunicipioMonitorado.objects.count()
    transferencia = Transferencia.objects.first()

    for endereco in (
        EXPLORADOR,
        f"{EXPLORADOR}?visao=linha-do-tempo",
        f"/transferencias-federais/{transferencia.pk}",
        JSON_LISTA,
        JSON_LINHA,
        f"/v8/transferegov/transferencias/{transferencia.pk}/",
        "/admin/transferegov/coletas",
    ):
        assert navegador.do_superusuario(endereco).status_code == 200

    assert api.chamadas == []
    assert (Captura.objects.count(), ExecucaoDaColeta.objects.count()) == antes
    assert MunicipioMonitorado.objects.count() == monitorados


# --- Segurança -----------------------------------------------------------------------


@pytest.mark.spec("TGV-TEL-082")
def test_texto_da_fonte_e_escapado(navegador, carga):
    Transferencia.objects.filter(numero="102/2020").update(
        objeto='<script>alert("x")</script>'
    )

    html = navegador.do_superusuario(EXPLORADOR).content.decode()

    assert '<script>alert("x")' not in html
    assert "&lt;script&gt;" in html or "\\u003Cscript\\u003E" in html


@pytest.mark.spec("TGV-TEL-084")
def test_consultas_nao_crescem_com_as_linhas(navegador, carga, cenario, montador):
    with CaptureQueriesContext(connection) as poucas:
        navegador.do_superusuario(JSON_LISTA)
    cenario.propostas(JATAI, quantidade=40)
    montador.montar().executar(PedidoDaColeta(modulo="discricionarias", forcar=True))
    with CaptureQueriesContext(connection) as muitas:
        navegador.do_superusuario(JSON_LISTA)

    assert len(muitas.captured_queries) == len(poucas.captured_queries)


@pytest.mark.spec("TGV-TEL-085", "TGV-TEL-078")
def test_respostas_privadas(navegador, carga):
    for endereco in (EXPLORADOR, JSON_LISTA, JSON_LINHA, "/admin/transferegov/coletas"):
        resposta = navegador.do_superusuario(endereco)
        assert "private" in resposta["Cache-Control"]
