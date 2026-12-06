"""Sala de situação (docs/specs/transferegov/sala-de-situacao.md, TGV-SAL-001 a 008, 010 a
013 e 060 a 063)."""

import json
from datetime import timedelta
from decimal import Decimal

import pytest
from django.db import connection
from django.http import QueryDict
from django.test.utils import CaptureQueriesContext
from django.urls import get_resolver

from cmj.transferegov.models import (
    AnaliseDaTransferencia,
    EmendaDaTransferencia,
    Transferencia,
)
from cmj.transferegov.services.s_diagnostico import (
    AchadosDoDiagnostico,
    CartaDeControleP,
    RegrasDeWesternElectric,
    TrechoDoTexto,
)
from cmj.transferegov.services.s_recortes import RecortesDaSelecao
from cmj.transferegov.services.s_sala import AbaDaSala, ServicoDaSala
from cmj.transferegov.services.s_telas import FiltrosDaConsulta
from cmj.transferegov.tests.test_paineis import Selecao, selecao  # noqa: F401
from cmj.transferegov.tests.test_programas_abertos import ProgramasDoTeste
from cmj.transferegov.tests.test_telas import (  # noqa: F401  (fixtures)
    HOJE,
    ServicoDasTelasDoTeste,
    comum,
    hoje,
    navegador,
    superusuario,
    testador,
)
from cmj.transferegov.views import v_telas

pytestmark = pytest.mark.django_db

PAGINA = "/transferencias-federais/sala-de-situacao"
JSON_SALA = "/v8/transferegov/sala/"
Situacao = Transferencia.Situacao


class Sala:
    """O serviço da sala com a data fixa e a abrangência de Jataí."""

    @classmethod
    def servico(cls):
        return ServicoDaSala.from_settings(
            telas=ServicoDasTelasDoTeste.criar(), programas=ProgramasDoTeste.criar()
        )

    @classmethod
    def montar(cls, usuario, aba=AbaDaSala.VISAO_GERAL, consulta=""):
        filtros = FiltrosDaConsulta.do_get(QueryDict(consulta))
        return cls.servico().montar(usuario, filtros, aba)

    @classmethod
    def indicador(cls, resposta, chave):
        return next(
            i
            for i in resposta["sala"]["visao_geral"]["indicadores"]
            if i["chave"] == chave
        )

    @classmethod
    def alerta(cls, resposta, chave):
        return next(
            t for t in resposta["sala"]["alertas"]["tipos"] if t["chave"] == chave
        )


class Carteira:
    """Builder: transferências de Jataí pela coleta, ajustadas depois."""

    def __init__(self, selecao):
        self.selecao = selecao
        self.numero = 0

    def com(self, *ajustes):
        for indice, _ in enumerate(ajustes):
            self.selecao.proposta("Aprovadas", "2024", 1.0, orgao=f"ÓRGÃO {indice}")
        transferencias = list(self.selecao.coletar().order_by("pk"))
        for transferencia, ajuste in zip(transferencias, ajustes):
            Transferencia.objects.filter(pk=transferencia.pk).update(**ajuste)
        return list(Transferencia.objects.order_by("pk"))


@pytest.fixture
def carteira(selecao):  # noqa: F811
    return Carteira(selecao)


@pytest.fixture
def sala(monkeypatch):
    monkeypatch.setattr(
        v_telas.AcessoDaSala,
        "sala",
        lambda self: ServicoDaSala.from_settings(
            telas=self.servico(), programas=ProgramasDoTeste.criar()
        ),
    )


# --- Página, rotas e acesso ------------------------------------------------------------


@pytest.mark.spec("TGV-SAL-001")
def test_pagina_da_sala_em_tela_cheia_com_a_ilha(carteira, navegador, hoje, sala):
    carteira.com({"situacao": Situacao.EM_ANALISE})

    html = navegador.do_superusuario(PAGINA).content.decode()

    assert 'data-v8-layout="minimal"' in html
    assert "transferegov-sala" in html
    assert 'data-tgv="alertas-da-sala"' in html
    assert 'data-tgv-alerta="analise_parada"' in html
    assert 'data-tgv="fonte"' in html
    dados = navegador.json(f"{JSON_SALA}?aba=emendas")
    assert dados["sala"]["aba"] == "emendas"
    assert [aba["valor"] for aba in dados["sala"]["abas"]] == list(AbaDaSala.ROTULOS)


@pytest.mark.spec("TGV-SAL-060")
def test_quem_tem_a_leitura_ve_a_sala(navegador, comum, testador, hoje, sala):
    assert navegador.get(PAGINA).status_code == 302
    assert navegador.get(PAGINA, comum).status_code == 403
    assert navegador.get(JSON_SALA).status_code in (401, 403)
    assert navegador.get(JSON_SALA, comum).status_code == 403
    # o grupo "Testadores do V8" (telas.md, TGV-TEL-002)
    assert navegador.get(PAGINA, testador).status_code == 200
    assert navegador.get(JSON_SALA, testador).status_code == 200
    sem_cookie = navegador.get(PAGINA, navegador.superusuario, cookie=False)
    assert sem_cookie.status_code == 404 or (
        sem_cookie.resolver_match
        and sem_cookie.resolver_match.view_name != "transferegov_sala"
    )
    assert v_telas.SalaView.exige == v_telas.SalaJsonView.exige
    assert v_telas.SalaView.exige == "transferegov.list_transferencia"
    nomes = {
        nome
        for nome in get_resolver("cmj.v8.urls_raiz").reverse_dict
        if isinstance(nome, str)
    }
    assert {"transferegov_sala", "transferegov_json_sala"} <= nomes


# --- Filtros e recortes ----------------------------------------------------------------


@pytest.mark.spec("TGV-SAL-002", "TGV-SAL-062")
def test_filtros_do_explorador_e_recorte_de_lista_fechada(
    carteira, navegador, hoje, sala
):
    carteira.com({"situacao": Situacao.APROVADA}, {"situacao": Situacao.EM_ANALISE})

    aprovadas = navegador.json(f"{JSON_SALA}?recorte=aprovadas&aba=carteira")
    estranho = navegador.json(f"{JSON_SALA}?recorte=qualquer&aba=qualquer")
    explorador = navegador.do_superusuario(
        "/transferencias-federais?recorte=ativas"
    ).content.decode()

    assert aprovadas["totais"]["quantidade"] == 1
    assert aprovadas["recorte"] == {"chave": "aprovadas", "rotulo": "Aprovadas"}
    assert len(aprovadas["linhas"]) == 1
    assert estranho["totais"]["quantidade"] == 2
    assert estranho["recorte"] is None and estranho["sala"]["aba"] == "visao-geral"
    assert FiltrosDaConsulta.do_get(QueryDict("recorte=em_jogo")).recorte == "em_jogo"
    assert FiltrosDaConsulta.do_get(QueryDict("recorte=x")).recorte == ""
    # o explorador leva a seleção à sala
    assert 'data-tgv="link-sala"' in explorador
    assert f'href="{PAGINA}?recorte=ativas"' in explorador


# --- Visão geral -----------------------------------------------------------------------


@pytest.mark.spec("TGV-SAL-003", "TGV-SAL-004")
def test_indicadores_pelas_situacoes_do_portal_com_recortes(carteira, superusuario):
    aprovada, analise, rejeitada, vencida = carteira.com(
        {
            "situacao": Situacao.APROVADA,
            "valor_repasse": Decimal("100"),
            "vigencia_fim": None,
        },
        {"situacao": Situacao.EM_ANALISE, "valor_repasse": Decimal("50")},
        {"situacao": Situacao.REJEITADA, "valor_repasse": Decimal("30")},
        {
            "situacao": Situacao.EM_EXECUCAO,
            "valor_repasse": Decimal("200"),
            "vigencia_fim": HOJE - timedelta(days=5),
        },
    )
    EmendaDaTransferencia.objects.create(
        transferencia=aprovada,
        ordem=1,
        parlamentar="AUTOR",
        chave_do_parlamentar="AUTOR",
        valor=Decimal("70"),
    )

    resposta = Sala.montar(superusuario)

    assert Sala.indicador(resposta, "repasse_aprovado")["valor"] == "300.00"
    assert Sala.indicador(resposta, "ativas")["valor"] == 1
    # em jogo: a ativa e a aprovada vigente; a vencida fica de fora
    em_jogo = Sala.indicador(resposta, "em_jogo")
    assert (em_jogo["valor"], em_jogo["calculado"]) == ("150.00", True)
    assert Sala.indicador(resposta, "emendas")["valor"] == "70.00"
    taxa = Sala.indicador(resposta, "taxa_de_aprovacao")
    assert (taxa["valor"], taxa["calculado"]) == ("66.7", True)
    assert {
        i["chave"]: i["recorte"] for i in resposta["sala"]["visao_geral"]["indicadores"]
    } == {
        "repasse_aprovado": "aprovadas",
        "taxa_de_aprovacao": "",
        "ativas": "ativas",
        "em_jogo": "em_jogo",
        "emendas": "com_emenda",
        "empenhado": "",
        "desembolsado": "",
        "contas_atrasadas": "contas_atrasadas",
    }
    # cada recorte conta o mesmo que o indicador
    assert (
        Sala.montar(superusuario, consulta="recorte=em_jogo")["totais"]["quantidade"]
        == 2
    )
    assert (
        Sala.montar(superusuario, consulta="recorte=com_emenda")["totais"]["quantidade"]
        == 1
    )


@pytest.mark.spec("TGV-SAL-005")
def test_funil_por_etapa_e_tempos_medianos(carteira, superusuario):
    carteira.com(
        {"situacao": Situacao.EM_ANALISE, "data_envio": HOJE - timedelta(days=50)},
        {
            "situacao": Situacao.REJEITADA,
            "data_envio": HOJE - timedelta(days=100),
            "data_resultado": HOJE - timedelta(days=40),
        },
        {
            "situacao": Situacao.EM_EXECUCAO,
            "data_envio": HOJE - timedelta(days=200),
            "data_resultado": HOJE - timedelta(days=100),
            "data_assinatura": HOJE - timedelta(days=90),
            "vigencia_inicio": HOJE - timedelta(days=90),
        },
    )

    funil = Sala.montar(superusuario)["sala"]["visao_geral"]["funil"]

    assert [(e["chave"], e["quantidade"]) for e in funil["etapas"]] == [
        ("cadastradas", 3),
        ("decididas", 2),
        ("aprovadas", 1),
        ("celebradas", 1),
        ("executadas", 1),
    ]
    assert [(t["mediana_em_dias"], t["quantidade"]) for t in funil["tempos"]] == [
        (80, 2),
        (10, 1),
        (0, 1),
    ]
    assert funil["conversao"] == 33.3


# --- Concentração ----------------------------------------------------------------------


@pytest.mark.spec("TGV-SAL-006")
def test_indice_de_concentracao_e_orgao_lider(carteira, superusuario):
    carteira.com(
        {"situacao": Situacao.APROVADA, "valor_repasse": Decimal("75"), "orgao": "A"},
        {"situacao": Situacao.APROVADA, "valor_repasse": Decimal("25"), "orgao": "B"},
        {"situacao": Situacao.REJEITADA, "valor_repasse": Decimal("900"), "orgao": "C"},
    )

    concentracao = Sala.montar(superusuario, AbaDaSala.CONCENTRACAO)["sala"][
        "concentracao"
    ]

    # 75² + 25²: só o repasse aprovado conta
    assert (concentracao["indice"], concentracao["faixa"]) == (6250, "concentrado")
    assert concentracao["lider"] == {"orgao": "A", "percentual": 75.0}
    assert concentracao["rejeicoes"]["rejeitadas"] == [1]
    assert concentracao["rejeicoes"]["taxa"] == [33.3]
    assert concentracao["pareto_orgaos"]["chave"] == "pareto_orgaos"


# --- Alertas ---------------------------------------------------------------------------


@pytest.mark.spec("TGV-SAL-008")
def test_alertas_por_tipo_com_recorte_e_itens(carteira, superusuario):
    carteira.com(
        {"situacao": Situacao.EM_EXECUCAO, "vigencia_fim": HOJE - timedelta(days=10)},
        {"situacao": Situacao.EM_EXECUCAO, "vigencia_fim": HOJE + timedelta(days=30)},
        {"situacao": Situacao.EM_ANALISE, "data_envio": HOJE - timedelta(days=200)},
        {
            "situacao": Situacao.AGUARDANDO_CONTAS,
            "vigencia_fim": HOJE - timedelta(days=200),
            "prazo_prestacao_contas": HOJE - timedelta(days=100),
        },
    )

    resposta = Sala.montar(superusuario)
    alertas = resposta["sala"]["alertas"]

    assert {t["chave"]: t["quantidade"] for t in alertas["tipos"]} == {
        "vencidas": 1,
        "a_vencer": 1,
        "analise_parada": 1,
        "contas_atrasadas": 1,
        "programas_encerrando": 0,
    }
    assert alertas["total"] == 4
    vencida = Sala.alerta(resposta, "vencidas")
    assert vencida["recorte"] == "vencidas"
    assert set(vencida["itens"][0]) == {"id", "numero", "recebedor", "prazo"}
    assert Sala.indicador(resposta, "contas_atrasadas")["valor"] == 1
    for recorte in ("vencidas", "a_vencer", "analise_parada", "contas_atrasadas"):
        assert (
            Sala.montar(superusuario, consulta=f"recorte={recorte}")["totais"][
                "quantidade"
            ]
            == 1
        )
    assert [r.chave for r in RecortesDaSelecao.TODOS][-4:] == [
        "vencidas",
        "a_vencer",
        "analise_parada",
        "contas_atrasadas",
    ]


# --- Segurança e custo -----------------------------------------------------------------


@pytest.mark.spec("TGV-SAL-061")
def test_sala_sem_dado_pessoal(carteira, navegador, hoje, sala):
    carteira.com({"situacao": Situacao.EM_ANALISE})

    for aba in AbaDaSala.ROTULOS:
        texto = json.dumps(navegador.json(f"{JSON_SALA}?aba={aba}"), ensure_ascii=False)
        for campo in ("cpf", "email", "telefone", "nome_parlamentar_beneficiario"):
            assert campo not in texto.lower(), (aba, campo)


@pytest.mark.spec("TGV-SAL-063")
def test_sala_em_consultas_fixas(carteira, superusuario):
    carteira.com({"situacao": Situacao.APROVADA})
    contagens = {}
    for aba in AbaDaSala.ROTULOS:
        with CaptureQueriesContext(connection) as poucas:
            Sala.montar(superusuario, aba)
        contagens[aba] = len(poucas)
    carteira.com(*({"situacao": Situacao.EM_ANALISE} for _ in range(6)))
    for aba in AbaDaSala.ROTULOS:
        with CaptureQueriesContext(connection) as muitas:
            Sala.montar(superusuario, aba)
        assert len(muitas) == contagens[aba], aba


# --- Diagnóstico (lote 2) --------------------------------------------------------------


class CartaDoTeste(CartaDeControleP):
    """A carta com as contagens por ano dadas, sem o banco."""

    def __init__(self, linhas):
        super().__init__()
        self.linhas = linhas

    def contagens(self, filtradas):
        return self.linhas


class Diagnostico:
    """Atalhos para o diagnóstico da sala."""

    @classmethod
    def montar(cls, usuario):
        return Sala.montar(usuario, AbaDaSala.DIAGNOSTICO)["sala"]["diagnostico"]

    @classmethod
    def analise(cls, transferencia, ordem, resultado, parecer):
        AnaliseDaTransferencia.objects.create(
            transferencia=transferencia,
            ordem=ordem,
            resultado=resultado,
            parecer=parecer,
        )


@pytest.mark.spec("TGV-SAL-010")
def test_regras_de_western_electric():
    regras = RegrasDeWesternElectric()

    def sinais(desvios):
        return [(s.chave, s.lado, s.indices) for s in regras.avaliar(desvios)]

    assert sinais([0, 3.5, None, -0.5]) == [("alem_de_3s", "acima", (1,))]
    assert sinais([-2.5, 0.3, -2.1, 0.2]) == [("dois_de_tres", "abaixo", (0, 2))]
    # dois além de 2σ, mas em lados opostos, não disparam
    assert sinais([-2.5, 2.5, 0.1]) == []
    assert sinais([0.1] * 8) == [("oito_seguidos", "acima", tuple(range(8)))]
    assert sinais([0.1] * 7 + [0, 0.1]) == []


@pytest.mark.spec("TGV-SAL-010")
def test_carta_de_controle_p_com_limites_por_ano_e_sinais():
    carta = CartaDoTeste(
        [
            {"ano": 2019, "aprovadas": 1, "decididas": 2},
            {"ano": 2020, "aprovadas": 50, "decididas": 100},
            {"ano": 2021, "aprovadas": 50, "decididas": 100},
            {"ano": 2022, "aprovadas": 10, "decididas": 100},
        ]
    ).montar(None)

    # p̄ = 110 / 300; o ano com menos de 3 decididas fica fora
    assert carta["media"] == 36.7
    assert carta["fora"] == ["2019"]
    assert [p["ano"] for p in carta["pontos"]] == ["2020", "2021", "2022"]
    # σ = √(p̄(1 − p̄)/n) = 4,82 pontos com 100 decididas
    assert carta["pontos"][2]["inferior_3s"] == 22.2
    assert carta["pontos"][2]["superior_2s"] == 46.3
    assert [(s["chave"], s["lado"], s["anos"]) for s in carta["sinais"]] == [
        ("alem_de_3s", "abaixo", ["2022"]),
        ("dois_de_tres", "acima", ["2020", "2021"]),
    ]
    grafico = carta["grafico"]
    assert grafico["series"][0]["destaques"] == [
        {"indice": 0, "cor": "--cor-sucesso"},
        {"indice": 1, "cor": "--cor-sucesso"},
        {"indice": 2, "cor": "--cor-perigo"},
    ]
    assert [f["nome"] for f in grafico["faixas"]] == ["Limites de 3σ", "Limites de 2σ"]
    assert grafico["series"][1]["tracejado"] is True


@pytest.mark.spec("TGV-SAL-011")
def test_causas_pelo_parecer_pela_fonte_e_pela_situacao(carteira, superusuario):
    rejeitada = {"situacao": Situacao.REJEITADA, "situacao_na_fonte": "Rejeitada"}
    prazo, impedida, cancelada, sem_motivo, duplicada = carteira.com(
        rejeitada,
        {
            **rejeitada,
            "situacao_na_fonte": "Proposta/Plano de Trabalho Rejeitados por "
            "Impedimento técnico",
        },
        {
            "situacao": Situacao.CANCELADA,
            "situacao_na_fonte": "Proposta/Plano de Trabalho Aprovados",
        },
        rejeitada,
        rejeitada,
    )
    longo = "Considerando a análise " + "do plano de trabalho " * 10
    Diagnostico.analise(
        prazo,
        1,
        "REJEITADO",
        f"{longo}a proposta foi rejeitada porque os ajustes não foram enviados no "
        f"prazo estipulado.{' Fim.' * 60}",
    )
    # o parecer da análise que rejeitou vale mais que o da última
    Diagnostico.analise(
        duplicada, 1, "REJEITADO", "Município já possui outro plano aprovado."
    )
    Diagnostico.analise(duplicada, 2, "COMPLEMENTACAO", "Enviar a documentação.")

    causas = Diagnostico.montar(superusuario)["causas"]

    assert (causas["rejeitadas"], causas["com_parecer"]) == (5, 2)
    motivos = {m["chave"]: m for m in causas["motivos"]}
    assert motivos["prazo"]["por_base"] == {"parecer": 1, "fonte": 0, "situacao": 0}
    trecho = motivos["prazo"]["exemplos"][0]["trecho"]
    assert "não foram enviados no prazo" in trecho
    assert trecho.startswith("…") and trecho.endswith("…")
    assert len(trecho) <= TrechoDoTexto.TAMANHO + 2
    assert motivos["duplicidade"]["exemplos"][0]["id"] == duplicada.pk
    assert motivos["impedimento_tecnico"]["por_base"]["fonte"] == 1
    assert motivos["cancelada"]["exemplos"][0] == {
        "id": cancelada.pk,
        "numero": cancelada.numero,
        "ano": cancelada.ano,
        "orgao": cancelada.orgao,
        "base": "situacao",
        "trecho": "",
    }
    # sem motivo fica por último, sem exemplos
    assert causas["motivos"][-1]["chave"] == "sem_motivo"
    assert causas["motivos"][-1]["quantidade"] == 1
    assert causas["motivos"][-1]["exemplos"] == []
    assert sem_motivo.pk not in [
        e["id"] for m in causas["motivos"] for e in m["exemplos"]
    ]


@pytest.mark.spec("TGV-SAL-012")
def test_rejeicao_por_tipo_de_objeto_contra_o_conjunto(carteira, superusuario):
    festival = {"objeto": "Realização do Festival de Música"}
    veiculo = {"objeto": "Aquisição de veículo", "situacao": Situacao.APROVADA}
    carteira.com(
        *({**festival, "situacao": Situacao.REJEITADA} for _ in range(4)),
        {**festival, "situacao": Situacao.APROVADA},
        *(veiculo for _ in range(5)),
    )

    diagnostico = Diagnostico.montar(superusuario)
    causas = diagnostico["causas"]

    assert causas["taxa_geral"] == 40.0
    assert [
        (o["chave"], o["decididas"], o["rejeitadas"], o["taxa"], o["acima"])
        for o in causas["objetos"]
    ] == [("evento", 5, 4, 80.0, True), ("equipamento", 5, 0, 0.0, False)]
    assert causas["grafico_objetos"]["categorias"] == [
        "Eventos",
        "Equipamentos e veículos",
    ]
    achado = next(a for a in diagnostico["achados"] if a["chave"] == "objeto_evento")
    assert achado["nivel"] == "aviso"


@pytest.mark.spec("TGV-SAL-007")
def test_achados_por_regra_com_destino(carteira, superusuario):
    carteira.com(
        {
            "situacao": Situacao.EM_EXECUCAO,
            "vigencia_fim": HOJE - timedelta(days=10),
            "valor_repasse": Decimal("0"),
        },
        {"situacao": Situacao.EM_ANALISE, "data_envio": HOJE - timedelta(days=200)},
        {"situacao": Situacao.APROVADA, "valor_repasse": Decimal("75"), "orgao": "A"},
        {"situacao": Situacao.APROVADA, "valor_repasse": Decimal("25"), "orgao": "B"},
    )

    achados = Diagnostico.montar(superusuario)["achados"]

    assert [(a["chave"], a["nivel"]) for a in achados] == [
        ("vencidas", "perigo"),
        ("analise", "perigo"),
        ("concentracao", "perigo"),
        # 2024 tem 3 decididas, sem sinal na carta
        ("controle", "info"),
    ]
    por_chave = {a["chave"]: a for a in achados}
    assert por_chave["vencidas"]["destino"] == {
        "aba": "carteira",
        "rotulo": "Ver na carteira",
        "recorte": "vencidas",
        "filtros": {},
    }
    assert por_chave["analise"]["destino"]["recorte"] == "analise_parada"
    assert (
        "mediana do tempo em análise é de 200 dias" in por_chave["analise"]["detalhe"]
    )
    assert por_chave["concentracao"]["titulo"] == (
        "Repasse aprovado concentrado (índice 6.250)"
    )
    assert por_chave["concentracao"]["destino"]["aba"] == "concentracao"


@pytest.mark.spec("TGV-SAL-007")
def test_achado_da_carta_leva_as_rejeitadas_do_ano(carteira, superusuario):
    carteira.com(
        *({"situacao": Situacao.REJEITADA, "ano": 2023} for _ in range(3)),
        *({"situacao": Situacao.APROVADA, "ano": 2024} for _ in range(3)),
    )
    carta = CartaDoTeste(
        [
            {"ano": 2020, "aprovadas": 50, "decididas": 100},
            {"ano": 2021, "aprovadas": 50, "decididas": 100},
            {"ano": 2023, "aprovadas": 10, "decididas": 100},
        ]
    ).montar(None)
    causas = {"rejeitadas": 0, "motivos": [], "objetos": [], "taxa_geral": None}
    alertas = Sala.montar(superusuario)["sala"]["alertas"]

    achados = AchadosDoDiagnostico().montar(
        alertas, [], {"indice": None}, carta, causas
    )

    abaixo = next(a for a in achados if a["chave"] == "controle_abaixo")
    assert abaixo["nivel"] == "perigo"
    assert abaixo["destino"]["filtros"] == {"situacao": "rejeitada", "ano": "2023"}
    acima = next(a for a in achados if a["chave"] == "controle_acima")
    assert (acima["nivel"], acima["destino"]["filtros"]) == ("info", {"ano": "2021"})


@pytest.mark.spec("TGV-SAL-013")
def test_radar_dos_modulos_de_0_a_100(carteira, superusuario):
    carteira.com(
        {"situacao": Situacao.APROVADA, "ano": 2020, "valor_repasse": Decimal("100")},
        {"situacao": Situacao.REJEITADA, "ano": 2024, "valor_repasse": Decimal("100")},
        {
            "situacao": Situacao.APROVADA,
            "ano": 2024,
            "valor_repasse": Decimal("50"),
            "modulo": "ted",
        },
    )

    radar = Sala.montar(superusuario)["sala"]["visao_geral"]["radar_dos_modulos"]

    assert (radar["tipo"], radar["maximo"]) == ("radar", 100)
    assert radar["categorias"] == [
        "Volume",
        "Valor",
        "Aprovação",
        "Execução",
        "Regularidade",
    ]
    # volume e valor em relação ao maior; regularidade sobre os 5 anos de 2020 a 2024
    assert [s["valores"] for s in radar["series"]] == [
        [100.0, 100.0, 50.0, 0.0, 40.0],
        [50.0, 25.0, 100.0, 0.0, 20.0],
    ]
    assert "5 anos de 2020 a 2024" in radar["nota"]
