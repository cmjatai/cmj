"""Painéis do explorador (docs/specs/transferegov/paineis.md, TGV-PAI-001 a 014 e 060 a
064)."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.db import connection
from django.http import QueryDict
from django.test.utils import CaptureQueriesContext
from django.urls import get_resolver

from cmj.transferegov.models import Transferencia
from cmj.transferegov.services.s_coleta import PedidoDaColeta
from cmj.transferegov.services.s_paineis import (
    GruposDeSituacao,
    PainelDasTransferencias,
    Pareto,
)
from cmj.transferegov.services.s_periodo import PeriodoDaConsulta
from cmj.transferegov.services.s_telas import ClassificadorDePrazo, FiltrosDaConsulta
from cmj.transferegov.tests.conftest import JATAI
from cmj.transferegov.tests.test_telas import (  # noqa: F401  (fixtures)
    EXPLORADOR,
    HOJE,
    JSON_LINHA,
    JSON_LISTA,
    ServicoDasTelasDoTeste,
    comum,
    hoje,
    navegador,
    superusuario,
    testador,
)

pytestmark = pytest.mark.django_db

JSON_PAINEL = "/v8/transferegov/painel/"
Situacao = Transferencia.Situacao


class Selecao:
    """Builder: propostas de Jataí pela coleta e o painel da seleção pelo serviço."""

    def __init__(self, montador, cenario):
        self.montador = montador
        self.cenario = cenario

    def proposta(self, grupo, ano, repasse, orgao="MINISTÉRIO A", **extra):
        (registro,) = self.cenario.propostas(
            JATAI,
            sit_proposta_grupo=grupo,
            ano_prop=ano,
            vl_repasse_prop=repasse,
            desc_orgao_sup=orgao,
            **extra,
        )
        return registro

    def coletar(self):
        self.montador.montar().executar(PedidoDaColeta(forcar=True))
        return Transferencia.objects.all()

    @classmethod
    def painel(cls, consulta=None):
        consulta = consulta if consulta is not None else Transferencia.objects.all()
        return PainelDasTransferencias(ClassificadorDePrazo()).montar(consulta, HOJE)


@pytest.fixture
def selecao(montador, cenario):
    return Selecao(montador, cenario)


class Leitura:
    """Acesso por chave aos indicadores e gráficos do painel."""

    @classmethod
    def indicador(cls, painel, chave):
        return next(i for i in painel["indicadores"] if i["chave"] == chave)["valor"]

    @classmethod
    def grafico(cls, painel, chave):
        return next(g for g in painel["graficos"] if g["chave"] == chave)


@pytest.mark.spec("TGV-PAI-001", "TGV-PAI-008")
def test_visao_de_paineis_no_explorador_e_no_json(selecao, navegador, hoje):
    selecao.proposta("Aprovadas", "2024", 1000.0)
    selecao.coletar()

    pagina = navegador.do_superusuario(f"{EXPLORADOR}?visao=painel").content.decode()
    dados = navegador.json(f"{JSON_PAINEL}?uf=GO")

    assert ">Painéis</a>" in pagina
    assert 'data-tgv="painel"' in pagina
    assert pagina.count('data-tgv="grafico"') == 5
    assert 'data-tgv-indicador="taxa_de_aprovacao"' in pagina
    assert set(dados) >= {"filtros", "facetas", "totais", "fonte", "painel"}
    assert dados["filtros"]["uf"] == "GO"


@pytest.mark.spec("TGV-PAI-002", "TGV-PAI-003")
def test_indicadores_e_graficos_da_selecao(selecao):
    selecao.proposta("Aprovadas", "2024", 1000.0)
    selecao.proposta("Rejeitadas", "2025", 500.0, orgao="MINISTÉRIO B")
    selecao.coletar()

    painel = Selecao.painel()

    assert [g["chave"] for g in painel["graficos"]] == [
        "evolucao",
        "por_modulo",
        "pareto_orgaos",
        "pareto_parlamentares",
        "execucao_por_ano",
    ]
    # quantidade e repasse ficam nos totais do explorador, sem repetir no painel (D13)
    assert [i["chave"] for i in painel["indicadores"]] == [
        "taxa_de_aprovacao",
        "em_execucao",
        "empenhado",
        "desembolsado",
        "contas_atrasadas",
    ]
    modulo = Leitura.grafico(painel, "por_modulo")
    assert (modulo["categorias"], modulo["series"][0]["valores"]) == (
        ["Discricionárias e legais"],
        [1500.0],
    )


@pytest.mark.spec("TGV-PAI-004")
def test_taxa_de_aprovacao_sobre_as_decididas(selecao):
    selecao.proposta("Aprovadas", "2024", 1.0)
    selecao.proposta("Aprovadas", "2024", 1.0)
    selecao.proposta("Rejeitadas", "2024", 1.0)
    selecao.proposta("Em Análise pelo Órgão Concedente", "2024", 1.0)
    selecao.coletar()

    painel = Selecao.painel()

    assert Leitura.indicador(painel, "taxa_de_aprovacao") == "66.7"
    taxa = next(i for i in painel["indicadores"] if i["chave"] == "taxa_de_aprovacao")
    assert taxa["calculado"] is True


@pytest.mark.spec("TGV-PAI-005")
def test_evolucao_por_grupo_de_situacao_sem_as_sem_ano(selecao):
    selecao.proposta("Aprovadas", "2024", 100.0)
    selecao.proposta("Rejeitadas", "2024", 50.0)
    selecao.proposta("Cadastradas", "2025", 10.0)
    selecao.proposta("Aprovadas", None, 999.0)
    selecao.coletar()

    evolucao = Leitura.grafico(Selecao.painel(), "evolucao")

    assert evolucao["categorias"] == ["2024", "2025"]
    series = {s["nome"]: s["valores"] for s in evolucao["series"]}
    assert series == {
        "Em análise": [0, 1],
        "Aprovada": [1, 0],
        "Rejeitada ou cancelada": [1, 0],
        "Repasse": [150.0, 10.0],
    }
    assert GruposDeSituacao.do(Situacao.EM_PRESTACAO_CONTAS) == "em_execucao"
    assert GruposDeSituacao.do(Situacao.CONTAS_REJEITADAS) == "rejeitada"


@pytest.mark.spec("TGV-PAI-009")
def test_evolucao_com_um_so_azul_e_cores_distintas(selecao):
    selecao.proposta("Aprovadas", "2024", 100.0)
    selecao.coletar()

    cores = [grupo.cor for grupo in GruposDeSituacao.GRUPOS]
    evolucao = Leitura.grafico(Selecao.painel(), "evolucao")
    repasse = next(s for s in evolucao["series"] if s["nome"] == "Repasse")

    assert len(set(cores)) == len(cores)
    assert not set(cores) & {"--cor-info", "--cor-realce", "--cor-primaria-forte"}
    assert dict(zip([g.chave for g in GruposDeSituacao.GRUPOS], cores)) == {
        "em_analise": "--cor-texto-suave",
        "aprovada": "--cor-aviso",
        "em_execucao": "--cor-primaria",
        "concluida": "--cor-sucesso",
        "rejeitada": "--cor-perigo",
        "outra": "--cor-borda",
    }
    assert repasse["cor"] == "--cor-texto"


@pytest.mark.spec("TGV-PAI-006")
def test_pareto_com_dez_maiores_outros_e_acumulado(selecao):
    linhas = [(f"Órgão {n:02d}", Decimal(100 - n)) for n in range(12)]
    categorias, valores, acumulado = Pareto(linhas).montar()
    assert categorias[-1] == "Outros" and len(categorias) == 11
    assert valores[-1] == float(Decimal(90) + Decimal(89))
    assert acumulado[-1] == 100.0
    assert acumulado == sorted(acumulado)
    assert Pareto([("A", Decimal(3)), ("B", None)]).montar() == (
        ["A", "B"],
        [3.0, 0.0],
        [100.0, 100.0],
    )

    selecao.proposta("Aprovadas", "2024", 300.0, orgao="MINISTÉRIO A")
    selecao.proposta("Aprovadas", "2024", 100.0, orgao="MINISTÉRIO B")
    selecao.coletar()
    pareto = Leitura.grafico(Selecao.painel(), "pareto_orgaos")
    assert pareto["categorias"] == ["MINISTÉRIO A", "MINISTÉRIO B"]
    assert pareto["series"][1]["valores"] == [75.0, 100.0]
    assert pareto["formato_secundario"] == "percentual"
    # o de emendas é por autor: parlamentar, bancada ou comissão (D8)
    autores = Leitura.grafico(Selecao.painel(), "pareto_parlamentares")
    assert autores["titulo"] == "Pareto das emendas por autor"


@pytest.mark.spec("TGV-PAI-007")
def test_prestacao_de_contas_atrasada(selecao):
    selecao.proposta("Aprovadas", "2020", 1.0)
    transferencias = selecao.coletar()
    transferencias.update(
        situacao=Situacao.AGUARDANDO_CONTAS,
        vigencia_fim=HOJE - timedelta(days=200),
        prazo_prestacao_contas=HOJE - timedelta(days=100),
    )

    assert Leitura.indicador(Selecao.painel(), "contas_atrasadas") == 1


@pytest.mark.spec("TGV-PAI-060")
def test_json_do_painel_para_quem_tem_a_leitura(navegador, comum, testador, hoje):
    assert navegador.get(JSON_PAINEL).status_code in (401, 403)
    assert navegador.get(JSON_PAINEL, comum).status_code == 403
    # o grupo "Testadores do V8" (telas.md, TGV-TEL-002)
    assert navegador.get(JSON_PAINEL, testador).status_code == 200
    assert (
        navegador.get(JSON_PAINEL, navegador.superusuario, cookie=False).status_code
        == 404
    )
    assert navegador.do_superusuario(JSON_PAINEL).status_code == 200
    nomes = {
        padrao.name
        for padrao in get_resolver("cmj.v8.urls_raiz").url_patterns
        if getattr(padrao, "name", "") == "transferegov_json_painel"
    }
    assert nomes == {"transferegov_json_painel"}


@pytest.mark.spec("TGV-PAI-061")
def test_painel_so_com_agregados(selecao):
    selecao.proposta("Aprovadas", "2024", 1.0)
    selecao.coletar()
    painel = Selecao.painel()
    assert set(painel) == {"indicadores", "graficos"}
    for grafico in painel["graficos"]:
        assert set(grafico) == {
            "chave",
            "titulo",
            "tipo",
            "categorias",
            "series",
            "formato",
            "formato_secundario",
            "empilhado",
            "tabela",
        }


@pytest.mark.spec("TGV-PAI-062")
def test_parametros_fechados_e_texto_escapado(selecao, navegador, hoje):
    selecao.proposta("Aprovadas", "2024", 1.0, orgao="<b>MINISTÉRIO</b>")
    selecao.coletar()

    dados = navegador.json(f"{JSON_PAINEL}?uf=<script>&visao=qualquer")
    pagina = navegador.do_superusuario(f"{EXPLORADOR}?visao=painel").content.decode()

    assert dados["filtros"].get("uf", "") == ""
    assert "<b>MINISTÉRIO</b>" not in pagina
    assert "&lt;b&gt;MINISTÉRIO&lt;/b&gt;" in pagina


@pytest.mark.spec("TGV-PAI-063")
def test_painel_em_consultas_fixas(selecao):
    selecao.proposta("Aprovadas", "2024", 1.0)
    selecao.coletar()
    with CaptureQueriesContext(connection) as poucas:
        Selecao.painel()
    for numero in range(8):
        selecao.proposta("Aprovadas", str(2010 + numero), 1.0, orgao=f"ÓRGÃO {numero}")
    selecao.coletar()
    with CaptureQueriesContext(connection) as muitas:
        Selecao.painel()
    assert len(muitas) == len(poucas)


class Periodo:
    """Leitura dos atalhos do período: chave para (de, ate, ativo)."""

    @classmethod
    def atalhos(cls, periodo):
        return {a["chave"]: (a["de"], a["ate"], a["ativo"]) for a in periodo["atalhos"]}


@pytest.mark.spec("TGV-PAI-010", "TGV-PAI-011")
def test_periodo_filtra_as_tres_visoes_pelo_ano(selecao, navegador, hoje):
    selecao.proposta("Aprovadas", "2015", 100.0)
    selecao.proposta("Aprovadas", "2023", 10.0)
    selecao.proposta("Rejeitadas", "2025", 1.0)
    selecao.proposta("Aprovadas", None, 999.0)
    selecao.coletar()

    lista = navegador.json(f"{JSON_LISTA}?de=2020&ate=2026")
    linha = navegador.json(f"{JSON_LINHA}?de=2020&ate=2026")
    painel = navegador.json(f"{JSON_PAINEL}?de=2020&ate=2026")
    tudo = navegador.json(JSON_PAINEL)
    so_de = navegador.json(f"{JSON_PAINEL}?de=2024")

    assert lista["totais"]["quantidade"] == linha["totais"]["quantidade"] == 2
    assert (lista["filtros"]["de"], lista["filtros"]["ate"]) == ("2020", "2026")
    assert painel["totais"]["quantidade"] == 2
    assert {opcao["valor"] for opcao in painel["facetas"]["ano"]} == {"2023", "2025"}
    # sem período, a sem ano entra; com período, fica de fora
    assert tudo["totais"]["quantidade"] == 4
    assert so_de["totais"]["quantidade"] == 1
    assert so_de["periodo"]["rotulo"] == "desde 2024"


@pytest.mark.spec("TGV-PAI-013")
def test_periodo_com_dominio_e_atalhos(selecao, navegador, hoje):
    selecao.proposta("Aprovadas", "2015", 1.0)
    selecao.proposta("Aprovadas", "2024", 1.0)
    selecao.coletar()

    periodo = navegador.json(f"{JSON_PAINEL}?de=2022&ate=2026")["periodo"]

    # o domínio é o da seleção sem o período, estendido até o ano de hoje
    assert (periodo["min"], periodo["max"], periodo["hoje"]) == (2015, 2026, 2026)
    assert (periodo["de"], periodo["ate"], periodo["rotulo"]) == (
        2022,
        2026,
        "2022 a 2026",
    )
    assert Periodo.atalhos(periodo) == {
        "tudo": (None, None, False),
        "10": (2017, 2026, False),
        "5": (2022, 2026, True),
        "2": (2025, 2026, False),
        "ano": (2026, 2026, False),
    }
    # o atalho que cobre o domínio inteiro vale como "Tudo"
    curto = PeriodoDaConsulta().montar(
        Transferencia.objects.filter(ano=2024), HOJE, None, None
    )
    assert (curto["min"], curto["max"]) == (2024, 2026)
    assert Periodo.atalhos(curto)["10"] == (None, None, False)
    assert Periodo.atalhos(curto)["tudo"] == (None, None, True)
    assert Periodo.atalhos(curto)["2"] == (2025, 2026, False)
    # o período explícito que é o domínio inteiro também marca "Tudo"
    assert PeriodoDaConsulta().montar(Transferencia.objects.all(), HOJE, 2015, 2026)[
        "atalhos"
    ][0]["ativo"]


@pytest.mark.spec("TGV-PAI-014")
def test_atalhos_do_periodo_sem_javascript(selecao, navegador, hoje):
    selecao.proposta("Aprovadas", "2015", 1.0)
    selecao.coletar()

    pagina = navegador.do_superusuario(
        f"{EXPLORADOR}?visao=painel&de=2022&ate=2026"
    ).content.decode()

    assert 'data-tgv="periodo"' in pagina
    assert "Período: 2022 a 2026" in pagina
    assert (
        'href="?visao=painel&amp;de=2017&amp;ate=2026" data-tgv-atalho="10"' in pagina
    )
    assert (
        'aria-current="true" href="?visao=painel&amp;de=2022&amp;ate=2026"'
        ' data-tgv-atalho="5"'
    ) in pagina
    assert 'href="?visao=painel" data-tgv-atalho="tudo"' in pagina
    assert '<input type="hidden" name="de" value="2022">' in pagina
    assert '<input type="hidden" name="ate" value="2026">' in pagina


@pytest.mark.spec("TGV-PAI-064")
def test_periodo_invalido_e_uma_consulta_a_mais(selecao, superusuario, hoje):
    selecao.proposta("Aprovadas", "2015", 1.0)
    selecao.coletar()

    for consulta in ("de=abc", "de=1800", "ate=2200", "de=2026&ate=2020", "de=20%3B1"):
        filtros = FiltrosDaConsulta.do_get(QueryDict(consulta))
        assert (filtros.de, filtros.ate) == (None, None), consulta
    with CaptureQueriesContext(connection) as dominio:
        PeriodoDaConsulta().montar(Transferencia.objects.all(), HOJE, 2010, 2020)
    servico = ServicoDasTelasDoTeste.criar()
    with CaptureQueriesContext(connection) as sem:
        servico.painel(superusuario, FiltrosDaConsulta.do_get(QueryDict("")))
    with CaptureQueriesContext(connection) as com:
        servico.painel(
            superusuario, FiltrosDaConsulta.do_get(QueryDict("de=2010&ate=2020"))
        )

    assert len(dominio) == 1
    assert len(com) == len(sem)
