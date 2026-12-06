"""Lote de justificativas e pareceres (docs/specs/transferegov/justificativas.md,
TGV-JUS-001 a 003, 020 a 024, 040 e 060 a 063)."""

from datetime import date

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from cmj.transferegov.coleta.catalogo import CatalogoDeFontes
from cmj.transferegov.coleta.conteudo import ConteudoDaFonte
from cmj.transferegov.coleta.mascara import MascaraDeDadosPessoais
from cmj.transferegov.models import (
    AnaliseDaTransferencia,
    Captura,
    TextoDaTransferencia,
    Transferencia,
    VersaoDaCaptura,
)
from cmj.transferegov.services.s_coleta import PedidoDaColeta
from cmj.transferegov.services.s_registros import ServicoDeRegistroDoTransferegov
from cmj.transferegov.tests.conftest import JATAI
from cmj.transferegov.tests.test_telas import (  # noqa: F401  (fixtures)
    hoje,
    navegador,
    superusuario,
)
from cmj.transferegov.unificado.normalizadores import RegistroDeNormalizadores
from cmj.transferegov.unificado.textos import (
    AnalisesDasParcerias,
    AnalisesDoTed,
    TextosDasParcerias,
    TextosDoFundoAFundo,
    TextosDoTed,
)

pytestmark = pytest.mark.django_db

PROPOSTAS = "discricionarias/propostas"
JUSTIFICATIVA = "discricionarias/justificativas-proposta"
ANALISE_DA_PARCERIA = "parcerias/analise-proposta"
Tipo = TextoDaTransferencia.Tipo


class Coleta:
    """Executa a coleta inteira, sem pular pela data da fonte."""

    def __init__(self, montador):
        self.montador = montador

    def __call__(self):
        return self.montador.montar().executar(PedidoDaColeta(forcar=True))

    @classmethod
    def captura(cls, fonte, chave):
        return Captura.objects.get(fonte=fonte, chave=str(chave))

    @classmethod
    def transferencia(cls, fonte, chave):
        return Transferencia.objects.get(fonte=fonte, chave=str(chave))


@pytest.fixture
def coletar(montador):
    return Coleta(montador)


class Justificativa:
    """Builder: uma proposta das discricionárias de Jataí com a justificativa dela."""

    def __init__(self, cenario):
        self.cenario = cenario

    def criar(self, **campos):
        (proposta,) = self.cenario.propostas(JATAI, sit_proposta_grupo="Aprovadas")
        textos = {
            "justificativa": "A cidade precisa da obra.",
            "problema_a_ser_resolvido": "Ruas sem asfalto.",
            "relacao_proposta_objetivos_pro": "",
            "publico_alvo": "Moradores do bairro.",
            "resultados_esperados": None,
            "caracterizacao_interesses_reci": "Interesse comum.",
            "capacidade_tecnica": "Eu, Pessoa Fictícia, CPF nº 000.000.000-00, ATESTO.",
            **campos,
        }
        (registro,) = self.cenario.detalhes(JUSTIFICATIVA, [proposta], **textos)
        return proposta, registro


@pytest.fixture
def justificativa(cenario):
    return Justificativa(cenario)


# Coleta


@pytest.mark.spec("TGV-JUS-001")
def test_catalogo_tem_as_fontes_de_justificativa_e_analise():
    catalogo = CatalogoDeFontes.padrao()
    esperadas = {
        JUSTIFICATIVA: ("propostas", "id_proposta", "id_proposta", True),
        ANALISE_DA_PARCERIA: ("proposta", "id_analise_proposta", "id_proposta", True),
        "fundoafundo/planos-acao-analises": (
            "planos-acao",
            "id_analise_plano_acao",
            "id_plano_acao",
            True,
        ),
        "especiais/planos-trabalho-analises-especiais": (
            "planos-trabalho-especiais",
            "id_plano_trabalho_analise_pt",
            "id_plano_trabalho",
            False,
        ),
        "ted/planos-acao-analises": (
            "planos-acao",
            "id_analise",
            "id_plano_acao",
            True,
        ),
        "ted/planos-acao-pareceres": (
            "planos-acao",
            "id_parecer",
            "id_plano_acao",
            True,
        ),
    }
    for identificador, (pai, chave, filtro, em_lote) in esperadas.items():
        fonte = catalogo.fonte(identificador)
        assert (fonte.pai, fonte.chave, fonte.filtros, fonte.em_lote) == (
            pai,
            chave,
            {filtro},
            em_lote,
        ), identificador
        caminhos = [f.caminho for f in catalogo.do_modulo(fonte.modulo)]
        assert caminhos.index(pai) < caminhos.index(fonte.caminho)


@pytest.mark.spec("TGV-JUS-002", "TGV-JUS-061")
def test_capacidade_tecnica_descartada(coletar, justificativa):
    proposta, _ = justificativa.criar()

    coletar()

    conteudo = Coleta.captura(JUSTIFICATIVA, proposta["id_proposta"]).conteudo
    assert "capacidade_tecnica" not in conteudo
    assert conteudo["justificativa"] == "A cidade precisa da obra."


@pytest.mark.spec("TGV-JUS-003")
@pytest.mark.parametrize(
    "texto,esperado",
    [
        ("Eu, CPF 123.456.789-01, atesto", "Eu, CPF [CPF omitido], atesto"),
        ("E-mail: cgfap@saude.gov.br.", "E-mail: [e-mail omitido]."),
        ("Fone (64) 3632-1234", "Fone [telefone omitido]"),
        ("Fone (64) 3632-1234.", "Fone [telefone omitido]."),
        ("Fone (64) 3632-1234, ramal 2", "Fone [telefone omitido], ramal 2"),
        ("cel (64)99999-1234", "cel [telefone omitido]"),
        ("ligue 64 3632 1234", "ligue [telefone omitido]"),
        ("+55 64 3632-1234", "[telefone omitido]"),
        ("CNPJ 01.165.729/0001-80", "CNPJ 01.165.729/0001-80"),
        ("valor R$ 1.234.567,89", "valor R$ 1.234.567,89"),
        ("emenda 2025.4399.0004", "emenda 2025.4399.0004"),
        ("em 12/03/2024", "em 12/03/2024"),
        ("processo 23070.012345/2023-11", "processo 23070.012345/2023-11"),
        ("meta 10 de 2024 1234 5678", "meta 10 de 2024 1234 5678"),
    ],
)
def test_mascara_de_cpf_email_e_telefone(texto, esperado):
    assert MascaraDeDadosPessoais().mascarar(texto) == esperado


@pytest.mark.spec("TGV-JUS-003", "TGV-JUS-061")
def test_texto_mascarado_na_captura_antes_do_hash(coletar, justificativa, cenario):
    proposta, registro = justificativa.criar(
        justificativa="Contato: fulano@exemplo.invalid, (64) 3632-1234."
    )
    (parceria,) = cenario.parcerias(JATAI)
    parceria["ds_problema_proposta"] = "Falar com 123.456.789-01."

    coletar()

    captura = Coleta.captura(JUSTIFICATIVA, proposta["id_proposta"])
    assert captura.conteudo["justificativa"] == (
        "Contato: [e-mail omitido], [telefone omitido]."
    )
    principal = Coleta.captura("parcerias/proposta", parceria["id_proposta"])
    assert principal.conteudo["ds_problema_proposta"] == "Falar com [CPF omitido]."

    # outro contato no mesmo lugar não muda o hash nem cria versão
    registro["justificativa"] = "Contato: beltrano@exemplo.invalid, (62) 3200-0000."
    coletar()
    assert VersaoDaCaptura.objects.filter(captura=captura).count() == 1
    assert ConteudoDaFonte({"a": "x@y.com"}, mascarados=("a",)).dados == {
        "a": "[e-mail omitido]"
    }


# Registro unificado


@pytest.mark.spec("TGV-JUS-020", "TGV-JUS-021")
def test_textos_da_justificativa_derivados_na_ordem(coletar, justificativa):
    proposta, _ = justificativa.criar(
        justificativa="Primeira linha.\r\nSegunda linha.  "
    )
    coletar()
    transferencia = Coleta.transferencia(PROPOSTAS, proposta["id_proposta"])

    textos = list(transferencia.textos.values_list("tipo", "texto"))

    assert textos == [
        (Tipo.JUSTIFICATIVA, "Primeira linha.\nSegunda linha."),
        (Tipo.DIAGNOSTICO, "Ruas sem asfalto."),
        (Tipo.PUBLICO_ALVO, "Moradores do bairro."),
        (Tipo.INTERESSES, "Interesse comum."),
    ]
    primeiros = set(transferencia.textos.values_list("pk", flat=True))
    Transferencia.objects.filter(pk=transferencia.pk).update(hash_da_captura="")
    coletar()
    assert not primeiros & set(transferencia.textos.values_list("pk", flat=True))


@pytest.mark.spec("TGV-JUS-021")
def test_textos_que_ja_vem_nas_capturas_principais():
    parceria = TextosDasParcerias().textos(
        {
            "ds_problema_proposta": "Problema.",
            "ds_publico_alvo_proposta": "Público.",
            "ds_resultado_esperado_proposta": "Resultado.",
            "ds_relacao_proposta_objetivo_diretrizes": "Objetivos.",
        },
        [],
    )
    assert [t.tipo for t in parceria] == [
        Tipo.DIAGNOSTICO,
        Tipo.OBJETIVOS,
        Tipo.PUBLICO_ALVO,
        Tipo.RESULTADOS,
    ]
    fundo = TextosDoFundoAFundo().textos(
        {"diagnostico_plano_acao": "D.", "objetivos_plano_acao": "O."}, []
    )
    assert [(t.tipo, t.texto) for t in fundo] == [
        (Tipo.DIAGNOSTICO, "D."),
        (Tipo.OBJETIVOS, "O."),
    ]
    assert [
        t.tipo for t in TextosDoTed().textos({"tx_justificativa_plano_acao": "J."}, [])
    ] == [Tipo.JUSTIFICATIVA]


@pytest.mark.spec("TGV-JUS-020", "TGV-JUS-022")
def test_analises_da_mais_recente_para_a_mais_antiga(coletar, cenario):
    (parceria,) = cenario.parcerias(JATAI)
    cenario.detalhes(
        ANALISE_DA_PARCERIA,
        [parceria],
        dh_analise_proposta="2025-01-10T09:00:00",
        in_fase_analise="Proposta e Plano de Trabalho",
        in_resultado_analise="Complementação Solicitada",
        ds_parecer="Primeiro parecer.",
        tipos_analise=[{"tp_analise": "Técnica"}, {"tp_analise": "Financeira"}],
    )
    cenario.detalhes(
        ANALISE_DA_PARCERIA,
        [parceria],
        dh_analise_proposta="2025-03-02T09:00:00",
        in_fase_analise="Proposta e Plano de Trabalho",
        in_resultado_analise="Aprovada",
        ds_parecer="Segundo parecer.",
        tipos_analise=[],
    )
    cenario.detalhes(
        ANALISE_DA_PARCERIA,
        [parceria],
        dh_analise_proposta=None,
        in_resultado_analise="Rascunho",
        ds_parecer="",
    )
    coletar()

    transferencia = Coleta.transferencia("parcerias/proposta", parceria["id_proposta"])
    analises = list(
        transferencia.analises.values_list("data", "tipo", "resultado", "parecer")
    )
    assert analises == [
        (
            date(2025, 3, 2),
            "Proposta e Plano de Trabalho",
            "Aprovada",
            "Segundo parecer.",
        ),
        (
            date(2025, 1, 10),
            "Proposta e Plano de Trabalho (Financeira, Técnica)",
            "Complementação Solicitada",
            "Primeiro parecer.",
        ),
        (None, analises[2][1], "Rascunho", ""),
    ]


@pytest.mark.spec("TGV-JUS-022")
def test_analises_do_ted_juntam_as_duas_fontes():
    analises = AnalisesDoTed().analises(
        {},
        [
            (
                "ted/planos-acao-analises",
                "1",
                {"resultado_analise": "APROVADO", "tx_justificativa_analise": "Ok."},
            ),
            (
                "ted/planos-acao-pareceres",
                "2",
                {
                    "dt_data_parecer": "2023-09-15",
                    "tp_analise_parecer": "MERITO",
                    "resultado_parecer": "APROVADO",
                    "tx_parecer": "Mérito aprovado.",
                },
            ),
        ],
    )
    assert [(a.data, a.tipo, a.resultado) for a in analises] == [
        (date(2023, 9, 15), "MERITO", "APROVADO"),
        (None, "", "APROVADO"),
    ]
    assert AnalisesDasParcerias().analises({}, []) == ()


@pytest.mark.spec("TGV-JUS-023")
def test_textos_fora_da_busca_e_do_historico(coletar, justificativa):
    proposta, registro = justificativa.criar(
        justificativa="Palavraunica na justificativa."
    )
    coletar()
    transferencia = Coleta.transferencia(PROPOSTAS, proposta["id_proposta"])
    assert "Palavraunica" not in transferencia.search

    registro["justificativa"] = "Outro texto."
    coletar()
    assert not transferencia.mudancas.exists()
    historico = RegistroDeNormalizadores.padrao().fontes_do_historico()
    assert JUSTIFICATIVA not in historico and ANALISE_DA_PARCERIA not in historico


@pytest.mark.spec("TGV-JUS-024")
def test_normalizador_na_versao_6():
    # a versão 6 foi a das justificativas; o lote de programas a levou à 7
    assert RegistroDeNormalizadores.VERSAO >= 6


# Telas


@pytest.mark.spec("TGV-JUS-040")
def test_dossie_com_justificativa_e_analises(coletar, justificativa, navegador, hoje):
    proposta, _ = justificativa.criar(justificativa="Linha um.\nLinha dois.")
    coletar()
    pk = Coleta.transferencia(PROPOSTAS, proposta["id_proposta"]).pk

    dados = navegador.json(f"/v8/transferegov/transferencias/{pk}/")

    assert dados["textos"][0] == {
        "tipo": "justificativa",
        "rotulo": "Justificativa",
        "texto": "Linha um.\nLinha dois.",
    }
    assert [t["rotulo"] for t in dados["textos"]] == [
        "Justificativa",
        "Diagnóstico ou problema",
        "Público-alvo",
        "Interesses recíprocos",
    ]
    assert dados["analises"] == []
    html = navegador.do_superusuario(f"/transferencias-federais/{pk}").content.decode()
    assert 'data-tgv="textos"' in html
    assert "Linha um.<br>Linha dois." in html
    assert 'data-tgv="analises"' not in html


@pytest.mark.spec("TGV-JUS-040")
def test_dossie_com_analises_recolhidas(coletar, cenario, navegador, hoje):
    (parceria,) = cenario.parcerias(JATAI)
    cenario.detalhes(
        ANALISE_DA_PARCERIA,
        [parceria],
        dh_analise_proposta="2025-03-02T09:00:00",
        in_fase_analise="Proposta e Plano de Trabalho",
        in_resultado_analise="Aprovada",
        ds_parecer="Parecer longo.",
        tipos_analise=[],
    )
    coletar()
    pk = Coleta.transferencia("parcerias/proposta", parceria["id_proposta"]).pk

    dados = navegador.json(f"/v8/transferegov/transferencias/{pk}/")

    assert dados["analises"] == [
        {
            "data": "2025-03-02",
            "tipo": "Proposta e Plano de Trabalho",
            "resultado": "Aprovada",
            "parecer": "Parecer longo.",
        }
    ]
    html = navegador.do_superusuario(f"/transferencias-federais/{pk}").content.decode()
    assert html.count('<details data-tgv="analise">') == 1


# Segurança


@pytest.mark.spec("TGV-JUS-060")
def test_textos_e_analises_seguem_o_servico_dos_registros(django_user_model):
    super_ = django_user_model.objects.create_superuser("su-jus@exemplo.invalid", "x")
    comum = django_user_model.objects.create_user("comum-jus@exemplo.invalid", "x")
    for model in (TextoDaTransferencia, AnaliseDaTransferencia):
        assert isinstance(model.service, ServicoDeRegistroDoTransferegov)
        for acao in ("create", "update", "delete"):
            assert not model.service.pode(super_, acao)
        assert model.service.pode(super_, "list")
        assert not model.service.pode(comum, "list")


@pytest.mark.spec("TGV-JUS-061")
def test_responsaveis_pelas_analises_nao_sao_coletados():
    identificadores = {fonte.identificador for fonte in CatalogoDeFontes.padrao()}
    assert "fundoafundo/planos-acao-analises-responsaveis" not in identificadores
    assert "especiais/plano-trabalho-analise-historico-especiais" not in identificadores
    for model in (TextoDaTransferencia, AnaliseDaTransferencia):
        campos = {campo.name for campo in model._meta.get_fields()}
        assert not {c for c in campos if "responsavel" in c or "cpf" in c}


@pytest.mark.spec("TGV-JUS-062")
def test_texto_escapado_com_as_quebras_de_linha(
    coletar, justificativa, navegador, hoje
):
    proposta, _ = justificativa.criar(justificativa="<script>alert(1)</script>\nFim.")
    coletar()
    pk = Coleta.transferencia(PROPOSTAS, proposta["id_proposta"]).pk

    html = navegador.do_superusuario(f"/transferencias-federais/{pk}").content.decode()

    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;<br>Fim." in html


@pytest.mark.spec("TGV-JUS-063")
def test_dossie_le_textos_e_analises_em_consultas_fixas(
    coletar, justificativa, cenario, navegador, hoje
):
    (pouca,) = cenario.parcerias(JATAI)
    (muita,) = cenario.parcerias(JATAI)
    cenario.detalhes(ANALISE_DA_PARCERIA, [pouca], ds_parecer="Um.")
    for numero in range(6):
        cenario.detalhes(ANALISE_DA_PARCERIA, [muita], ds_parecer=f"Parecer {numero}.")
    coletar()
    contagens = []
    for parceria in (pouca, muita):
        pk = Coleta.transferencia("parcerias/proposta", parceria["id_proposta"]).pk
        with CaptureQueriesContext(connection) as consultas:
            navegador.json(f"/v8/transferegov/transferencias/{pk}/")
        contagens.append(len(consultas))
    assert contagens[0] == contagens[1]
