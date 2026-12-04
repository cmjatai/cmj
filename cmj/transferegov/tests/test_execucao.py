"""Lote de execução financeira (docs/specs/transferegov/execucao-financeira.md,
TGV-FIN-001, 002, 020 a 024, 040 e 060 a 062)."""

from datetime import date
from decimal import Decimal

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from cmj.transferegov.coleta.catalogo import CatalogoDeFontes
from cmj.transferegov.models import (
    Captura,
    LancamentoDaTransferencia,
    MudancaDaTransferencia,
    Transferencia,
)
from cmj.transferegov.services.s_coleta import PedidoDaColeta
from cmj.transferegov.services.s_registros import ServicoDeRegistroDoTransferegov
from cmj.transferegov.tests.conftest import JATAI
from cmj.transferegov.tests.test_telas import (  # noqa: F401  (fixtures)
    hoje,
    navegador,
    superusuario,
)
from cmj.transferegov.unificado.conversao import CamposNormalizados
from cmj.transferegov.unificado.execucao import (
    ExecucaoDasEspeciais,
    ExecucaoDoFundoAFundo,
)
from cmj.transferegov.unificado.normalizadores import RegistroDeNormalizadores

pytestmark = pytest.mark.django_db

Tipo = LancamentoDaTransferencia.Tipo
FONTES = {
    "parcerias/empenho-parceria": (
        "parceria",
        "id_empenho_parceria",
        "id_parceria",
        True,
    ),
    "parcerias/documento-habil": (
        "parceria",
        "id_documento_habil",
        "id_parceria",
        True,
    ),
    "fundoafundo/empenhos": ("planos-acao", "id_empenho", "id_plano_acao", True),
    "fundoafundo/relatorios-gestao": (
        "planos-acao",
        "id_relatorio_gestao",
        "id_plano_acao",
        True,
    ),
    "especiais/empenhos-especiais": (
        "planos-acao-especiais",
        "id_empenho",
        "id_plano_acao",
        False,
    ),
    "especiais/relatorios-gestao-novos-especiais": (
        "planos-acao-especiais",
        "id_relatorio_gestao_novo",
        "id_plano_acao",
        False,
    ),
}


class Coleta:
    """Executa a coleta inteira, sem pular pela data da fonte."""

    def __init__(self, montador):
        self.montador = montador

    def __call__(self):
        return self.montador.montar().executar(PedidoDaColeta(forcar=True))

    @classmethod
    def transferencia(cls, fonte, chave):
        return Transferencia.objects.get(fonte=fonte, chave=str(chave))


@pytest.fixture
def coletar(montador):
    return Coleta(montador)


class Parceria:
    """Builder: uma proposta de parceria de Jataí com a parceria, os empenhos e os
    desembolsos dados."""

    def __init__(self, cenario):
        self.cenario = cenario

    def criar(self, empenhos=(), desembolsos=(), valor_global=None):
        (proposta,) = self.cenario.parcerias(JATAI)
        if valor_global is not None:
            proposta["vl_total_planejamento_gastos"] = valor_global
        (parceria,) = self.cenario.detalhes("parcerias/parceria", [proposta])
        for valor, emissao in empenhos:
            self.cenario.detalhes(
                "parcerias/empenho-parceria",
                [parceria],
                valor_empenho=valor,
                data_emissao=emissao,
                nome_tipo_empenho="Global",
            )
        for valor, emissao in desembolsos:
            self.cenario.detalhes(
                "parcerias/documento-habil",
                [parceria],
                vl_documento_habil=valor,
                dt_emissao=emissao,
                in_situacao_dh="Enviado",
            )
        return proposta


@pytest.fixture
def parceria(cenario):
    return Parceria(cenario)


# Coleta


@pytest.mark.spec("TGV-FIN-001")
def test_catalogo_tem_as_fontes_da_execucao():
    catalogo = CatalogoDeFontes.padrao()
    for identificador, (pai, chave, filtro, em_lote) in FONTES.items():
        fonte = catalogo.fonte(identificador)
        assert (fonte.pai, fonte.chave, fonte.filtros, fonte.em_lote) == (
            pai,
            chave,
            {filtro},
            em_lote,
        ), identificador
        caminhos = [f.caminho for f in catalogo.do_modulo(fonte.modulo)]
        assert caminhos.index(pai) < caminhos.index(fonte.caminho)
    assert not [f for f in catalogo.do_modulo("ted") if "nota" in f.caminho]


@pytest.mark.spec("TGV-FIN-002", "TGV-FIN-061")
def test_textos_do_relatorio_de_gestao_mascarados(coletar, cenario):
    (plano,) = cenario.fundo_a_fundo(JATAI, "Jataí")
    (relatorio,) = cenario.detalhes(
        "fundoafundo/relatorios-gestao",
        [plano],
        descritivo_relatorio_gestao="Contato (64) 3632-1234.",
    )

    coletar()

    conteudo = Captura.objects.get(
        fonte="fundoafundo/relatorios-gestao",
        chave=str(relatorio["id_relatorio_gestao"]),
    ).conteudo
    assert conteudo["descritivo_relatorio_gestao"] == "Contato [telefone omitido]."


# Registro unificado


@pytest.mark.spec("TGV-FIN-020", "TGV-FIN-022")
def test_somas_e_lancamentos_das_parcerias(coletar, parceria):
    proposta = parceria.criar(
        empenhos=[(300000.0, "2025-08-29T00:00:00"), (200071.0, "2026-11-09T00:00:00")],
        desembolsos=[(290704.0, "2025-10-31T00:00:00")],
    )

    coletar()

    transferencia = Coleta.transferencia("parcerias/proposta", proposta["id_proposta"])
    assert (
        transferencia.valor_empenhado,
        transferencia.valor_desembolsado,
        transferencia.valor_executado,
        transferencia.saldo_em_conta,
    ) == (Decimal("500071.00"), Decimal("290704.00"), None, None)
    assert list(transferencia.lancamentos.values_list("tipo", "data", "valor")) == [
        (Tipo.EMPENHO, date(2026, 11, 9), Decimal("200071.00")),
        (Tipo.DESEMBOLSO, date(2025, 10, 31), Decimal("290704.00")),
        (Tipo.EMPENHO, date(2025, 8, 29), Decimal("300000.00")),
    ]


@pytest.mark.spec("TGV-FIN-020")
def test_valores_das_discricionarias_pelo_instrumento(coletar, cenario):
    (proposta,) = cenario.propostas(JATAI, sit_proposta_grupo="Aprovadas")
    cenario.detalhes(
        "discricionarias/instrumento",
        [proposta],
        vl_empenhado_conv="1626794.00",
        vl_desembolsado_conv="813397.00",
        vl_saldo_conta="10.50",
    )

    coletar()

    transferencia = Coleta.transferencia(
        "discricionarias/propostas", proposta["id_proposta"]
    )
    assert (
        transferencia.valor_empenhado,
        transferencia.valor_desembolsado,
        transferencia.saldo_em_conta,
    ) == (Decimal("1626794.00"), Decimal("813397.00"), Decimal("10.50"))
    assert not transferencia.lancamentos.exists()


@pytest.mark.spec("TGV-FIN-021")
def test_valores_da_execucao_fora_do_historico(coletar, parceria, api):
    proposta = parceria.criar(desembolsos=[(100.0, "2025-01-01T00:00:00")])
    coletar()
    (documento,) = api.fontes["parcerias/documento-habil"]
    documento["vl_documento_habil"] = 150.0
    coletar()

    transferencia = Coleta.transferencia("parcerias/proposta", proposta["id_proposta"])
    assert transferencia.valor_desembolsado == Decimal("150.00")
    assert not MudancaDaTransferencia.objects.filter(transferencia=transferencia)
    assert "valor_desembolsado" not in CamposNormalizados.nomes()


@pytest.mark.spec("TGV-FIN-023")
def test_executado_do_relatorio_mais_recente():
    lida = ExecucaoDoFundoAFundo().ler(
        {},
        [
            (
                "fundoafundo/relatorios-gestao",
                "1",
                {
                    "data_relatorio_gestao": "2024-07-23",
                    "valor_executado_relatorio_gestao": 0.0,
                },
            ),
            (
                "fundoafundo/relatorios-gestao",
                "3",
                {
                    "data_relatorio_gestao": "2024-12-20",
                    "valor_executado_relatorio_gestao": 741940.0,
                },
            ),
            (
                "fundoafundo/relatorios-gestao",
                "2",
                {
                    "data_relatorio_gestao": "2024-12-20",
                    "valor_executado_relatorio_gestao": 1.0,
                },
            ),
            (
                "fundoafundo/empenhos",
                "9",
                {"data_emissao_empenho": "2021-01-08", "valor_empenho": 475834.67},
            ),
        ],
    )
    assert lida.executado == Decimal("741940.00")
    assert lida.empenhado == Decimal("475834.67")
    assert ExecucaoDasEspeciais().ler({}, []).executado is None


@pytest.mark.spec("TGV-FIN-024")
def test_normalizador_na_versao_8():
    assert RegistroDeNormalizadores.VERSAO >= 8


# Telas


@pytest.mark.spec("TGV-FIN-040")
def test_dossie_com_a_execucao_financeira(coletar, parceria, navegador, hoje):
    proposta = parceria.criar(
        empenhos=[(400.0, "2025-08-29T00:00:00")],
        desembolsos=[(100.0, "2025-10-31T00:00:00")],
        valor_global=400.0,
    )
    (sem,) = parceria.cenario.parcerias(JATAI)
    coletar()
    pk = Coleta.transferencia("parcerias/proposta", proposta["id_proposta"]).pk

    dados = navegador.json(f"/v8/transferegov/transferencias/{pk}/")

    execucao = dados["execucao"]
    assert [v["chave"] for v in execucao["valores"]] == [
        "valor_empenhado",
        "valor_desembolsado",
    ]
    assert execucao["percentual_desembolsado"] == "25.0"
    assert [l["tipo"] for l in execucao["lancamentos"]] == ["Desembolso", "Empenho"]
    html = navegador.do_superusuario(f"/transferencias-federais/{pk}").content.decode()
    assert 'data-tgv="execucao"' in html and html.count('data-tgv="lancamento"') == 2
    outro = Coleta.transferencia("parcerias/proposta", sem["id_proposta"]).pk
    assert (
        navegador.json(f"/v8/transferegov/transferencias/{outro}/")["execucao"] is None
    )


# Segurança


@pytest.mark.spec("TGV-FIN-060")
def test_lancamento_segue_o_servico_dos_registros(django_user_model):
    super_ = django_user_model.objects.create_superuser("su-fin@exemplo.invalid", "x")
    comum = django_user_model.objects.create_user("comum-fin@exemplo.invalid", "x")
    servico = LancamentoDaTransferencia.service
    assert isinstance(servico, ServicoDeRegistroDoTransferegov)
    for acao in ("create", "update", "delete"):
        assert not servico.pode(super_, acao)
    assert servico.pode(super_, "list") and not servico.pode(comum, "list")


@pytest.mark.spec("TGV-FIN-061")
def test_favorecido_e_credor_fora_do_lancamento():
    campos = {campo.name for campo in LancamentoDaTransferencia._meta.get_fields()}
    assert not {c for c in campos if "favorecido" in c or "credor" in c or "cnpj" in c}
    campos = {campo.name for campo in Transferencia._meta.get_fields()}
    assert not {c for c in campos if "favorecido" in c or "credor" in c}


@pytest.mark.spec("TGV-FIN-062")
def test_dossie_le_os_lancamentos_em_consultas_fixas(
    coletar, parceria, navegador, hoje
):
    pouca = parceria.criar(empenhos=[(1.0, "2025-01-01T00:00:00")])
    muita = parceria.criar(
        empenhos=[(float(n), f"2025-01-{n + 1:02d}T00:00:00") for n in range(6)],
        desembolsos=[(2.0, "2025-02-01T00:00:00")],
    )
    coletar()
    contagens = []
    for proposta in (pouca, muita):
        pk = Coleta.transferencia("parcerias/proposta", proposta["id_proposta"]).pk
        with CaptureQueriesContext(connection) as consultas:
            navegador.json(f"/v8/transferegov/transferencias/{pk}/")
        contagens.append(len(consultas))
    assert contagens[0] == contagens[1]
