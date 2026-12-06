"""Normalização das capturas (docs/specs/transferegov/registro-unificado.md, TGV-UNI-003,
010 a 013, 020 a 023, 030, 031 e 061)."""

from datetime import date, timedelta
from decimal import Decimal

import pytest

from cmj.transferegov.coleta.catalogo import CatalogoDeFontes
from cmj.transferegov.models import EventoDaTransferencia, Transferencia
from cmj.transferegov.tests.dubles import Respostas
from cmj.transferegov.unificado.conversao import CamposNormalizados, ConversorDaFonte
from cmj.transferegov.unificado.eventos import MontadorDeEventos
from cmj.transferegov.unificado.normalizadores import (
    ContextoDaNormalizacao,
    RegistroDeNormalizadores,
)
from cmj.transferegov.unificado.situacao import MapaDeSituacao

pytestmark = pytest.mark.django_db

Situacao = Transferencia.Situacao
Tipo = Transferencia.TipoDeRecebedor
Evento = EventoDaTransferencia.Tipo


@pytest.fixture
def registro():
    return RegistroDeNormalizadores.padrao()


@pytest.fixture
def contexto():
    return ContextoDaNormalizacao({"7754": "MUNICIPIO DE JATAI"})


class Normalizar:
    def __init__(self, registro, contexto):
        self.registro = registro
        self.contexto = contexto

    def __call__(self, fonte, **alteracoes):
        conteudo = Respostas.modelo(fonte, **alteracoes)
        return self.registro.do(fonte).normalizar(conteudo, self.contexto)


@pytest.fixture
def normalizar(registro, contexto):
    return Normalizar(registro, contexto)


@pytest.mark.spec("TGV-UNI-010")
def test_cada_fonte_de_transferencia_tem_normalizador(registro):
    catalogo = CatalogoDeFontes.padrao()
    fontes = {fonte.identificador for fonte in catalogo}
    # as fontes de detalhe completam a transferência da principal (TGV-INS-020)
    detalhes = {
        fonte.identificador
        for modulo in catalogo.modulos()
        for fonte, pai in catalogo.com_pai(modulo)
        if pai.identificador != "especiais/beneficiarios-especiais"
    }
    # as fontes de referência (programas) também não são de transferência (TGV-PRO-002)
    detalhes |= {fonte.identificador for fonte in catalogo if fonte.referencia}
    assert set(registro.fontes()) == (
        fontes - {"especiais/beneficiarios-especiais"} - detalhes
    )
    assert registro.do("especiais/beneficiarios-especiais") is None


@pytest.mark.spec("TGV-UNI-010", "TGV-UNI-003")
def test_proposta_mapeia_os_campos_da_tabela(normalizar):
    campos = normalizar(
        "discricionarias/propostas",
        nr_proposta="98643/2009",
        nm_proponente="MUNICIPIO DE JATAI",
        desc_orgao_sup="MINISTÉRIO DA CULTURA",
        modalidade="CONVENIO",
        ano_prop="2009",
        vl_global_prop=715830.1,
        vl_repasse_prop="510000",
        vl_contrapartida_prop=205830.1,
        dia_proposta="2009-11-13",
        data_analise_pb="2015-11-12",
        data_event_celebracao=None,
        dia_inic_vigencia_proposta="2009-12-23",
        dia_fim_vigencia_proposta="2016-12-04",
    )

    assert campos.numero == "98643/2009"
    assert campos.recebedor == "MUNICIPIO DE JATAI"
    assert campos.orgao == "MINISTÉRIO DA CULTURA"
    assert campos.modalidade == "CONVENIO"
    assert campos.ano == 2009
    assert campos.valor_global == Decimal("715830.10")
    assert campos.valor_repasse == Decimal("510000.00")
    assert campos.valor_contrapartida == Decimal("205830.10")
    assert campos.data_envio == date(2009, 11, 13)
    assert campos.data_resultado == date(2015, 11, 12)
    assert campos.data_celebracao is None
    assert (campos.vigencia_inicio, campos.vigencia_fim) == (
        date(2009, 12, 23),
        date(2016, 12, 4),
    )
    assert campos.parlamentar == campos.programa == ""


@pytest.mark.spec("TGV-UNI-003")
def test_o_que_a_fonte_nao_traz_fica_vazio_nunca_zero(normalizar):
    parceria = normalizar("parcerias/proposta")
    ted = normalizar("ted/planos-acao")
    especial = normalizar("especiais/planos-acao-especiais")

    assert parceria.valor_contrapartida is None
    assert parceria.numero == ""
    assert ted.data_envio is None and especial.data_envio is None
    assert especial.vigencia_inicio is None and especial.vigencia_fim is None


@pytest.mark.spec("TGV-UNI-011")
def test_valor_que_nao_se_converte_fica_vazio_e_anotado():
    conversor = ConversorDaFonte(
        {
            "d": "31/02/2020",
            "v": "1.234,56",
            "a": "dois mil",
            "x": "Infinity",
            "ok": "10",
        }
    )

    assert conversor.data("d") is None
    assert conversor.decimal("v") is None
    assert conversor.ano("a") is None
    assert conversor.decimal("x") is None
    assert conversor.decimal("ok") == Decimal("10.00")
    assert conversor.data("ausente") is None
    assert conversor.nao_convertidos == ["d", "v", "a", "x"]


@pytest.mark.spec("TGV-UNI-011")
def test_normalizacao_nao_falha_com_valor_quebrado(normalizar):
    campos = normalizar(
        "discricionarias/propostas", dia_proposta="13/11/2009", vl_global_prop="abc"
    )

    assert campos.data_envio is None
    assert campos.valor_global is None
    assert set(campos.nao_convertidos) == {"dia_proposta", "vl_global_prop"}


@pytest.mark.spec("TGV-UNI-012")
def test_vigencia_invertida_fica_como_veio_e_marcada(normalizar):
    campos = normalizar(
        "ted/planos-acao",
        dt_inicio_vigencia="2024-12-31",
        dt_fim_vigencia="2024-01-01",
    )

    assert campos.vigencia_inicio == date(2024, 12, 31)
    assert campos.vigencia_fim == date(2024, 1, 1)
    assert campos.vigencia_inconsistente is True
    (vigencia,) = [
        e
        for e in MontadorDeEventos().eventos(None, campos)
        if e.tipo == Evento.VIGENCIA
    ]
    assert vigencia.inconsistente is True


@pytest.mark.spec("TGV-UNI-013")
def test_valor_das_especiais_e_custeio_mais_investimento(normalizar):
    campos = normalizar(
        "especiais/planos-acao-especiais",
        valor_custeio_plano_acao=100000.0,
        valor_investimento_plano_acao="50000.5",
        id_beneficiario=7754,
    )

    assert campos.valor_global == campos.valor_repasse == Decimal("150000.50")
    assert campos.recebedor == "MUNICIPIO DE JATAI"


@pytest.mark.parametrize(
    "modulo, texto, situacao",
    [
        ("discricionarias", "Aprovadas", Situacao.APROVADA),
        ("discricionarias", "em análise pelo órgão concedente", Situacao.EM_ANALISE),
        ("discricionarias", "Rejeitadas", Situacao.REJEITADA),
        ("fundoafundo", "EM_COMPLEMENTACAO", Situacao.EM_COMPLEMENTACAO),
        ("fundoafundo", "EM COMPLEMENTACAO", Situacao.EM_COMPLEMENTACAO),
        ("fundoafundo", "AUTORIZADO", Situacao.APROVADA),
        ("especiais", "CIENTE", Situacao.ACEITA),
        ("especiais", "IMPEDIDO", Situacao.REJEITADA),
        ("ted", "EM_ELABORACAO", Situacao.CADASTRADA),
        ("parcerias", "Em Análise", Situacao.EM_ANALISE),
        ("ted", "Texto novo da fonte", Situacao.OUTRA),
    ],
)
@pytest.mark.spec("TGV-UNI-020", "TGV-UNI-021")
def test_mapa_de_situacao(modulo, texto, situacao):
    assert MapaDeSituacao.padrao().normalizar(modulo, texto) == situacao


@pytest.mark.spec("TGV-UNI-020")
def test_discricionarias_usam_o_grupo_da_situacao(normalizar):
    campos = normalizar(
        "discricionarias/propostas",
        sit_proposta="Proposta/Plano de Trabalho Complementado Enviado para Análise",
        sit_proposta_grupo="Em Análise pelo Órgão Concedente",
    )

    assert campos.situacao == Situacao.EM_ANALISE
    assert campos.situacao_na_fonte.startswith("Proposta/Plano de Trabalho")


@pytest.mark.spec("TGV-UNI-022")
def test_proposta_cancelada_e_sempre_cancelada(normalizar):
    campos = normalizar(
        "discricionarias/propostas-canceladas", sit_proposta_grupo="Rejeitadas"
    )

    assert campos.situacao == Situacao.CANCELADA


@pytest.mark.parametrize(
    "fonte, alteracoes, tipo",
    [
        (
            "discricionarias/propostas",
            {
                "nm_proponente": "FUNDO MUNICIPAL DE SAUDE",
                "natureza_juridica": "Administração Pública Municipal",
            },
            Tipo.FUNDO_MUNICIPAL,
        ),
        (
            "discricionarias/propostas",
            {
                "nm_proponente": "MUNICIPIO DE JATAI",
                "natureza_juridica": "Administração Pública Municipal",
            },
            Tipo.MUNICIPIO,
        ),
        (
            "discricionarias/propostas",
            {
                "nm_proponente": "ASSOCIACAO LAR SAO FRANCISCO",
                "natureza_juridica": "Organização da Sociedade Civil",
            },
            Tipo.ENTIDADE,
        ),
        (
            "discricionarias/propostas",
            {"nm_proponente": "CONSORCIO X", "natureza_juridica": "Consórcio Público"},
            Tipo.OUTRO,
        ),
        (
            "parcerias/proposta",
            {"nm_natureza_juridica": "Fundo Público da Administração Direta Municipal"},
            Tipo.FUNDO_MUNICIPAL,
        ),
        (
            "parcerias/proposta",
            {"nm_natureza_juridica": "Fundação Privada"},
            Tipo.ENTIDADE,
        ),
        ("parcerias/proposta", {"nm_natureza_juridica": "Cooperativa"}, Tipo.ENTIDADE),
        ("fundoafundo/planos-acao", {}, Tipo.FUNDO_MUNICIPAL),
        ("especiais/planos-acao-especiais", {}, Tipo.MUNICIPIO),
        ("ted/planos-acao", {}, Tipo.ORGAO_FEDERAL),
    ],
)
@pytest.mark.spec("TGV-UNI-023")
def test_tipo_de_recebedor(normalizar, fonte, alteracoes, tipo):
    assert normalizar(fonte, **alteracoes).tipo_de_recebedor == tipo


@pytest.mark.spec("TGV-UNI-030")
def test_eventos_saem_das_datas_com_origem_na_fonte():
    campos = CamposNormalizados(
        data_envio=date(2024, 1, 10),
        data_resultado=date(2024, 3, 1),
        data_celebracao=date(2024, 4, 2),
        vigencia_inicio=date(2024, 5, 1),
        vigencia_fim=date(2025, 4, 30),
    )

    eventos = MontadorDeEventos().eventos(None, campos)

    assert [(e.tipo, e.inicio, e.fim, e.origem) for e in eventos] == [
        (Evento.ENVIO, date(2024, 1, 10), None, "fonte"),
        (Evento.RESULTADO, date(2024, 3, 1), None, "fonte"),
        (Evento.CELEBRACAO, date(2024, 4, 2), None, "fonte"),
        (Evento.VIGENCIA, date(2024, 5, 1), date(2025, 4, 30), "fonte"),
    ]


@pytest.mark.spec("TGV-UNI-031")
def test_fim_projetado_do_resultado_ou_do_envio_mais_180_dias():
    montador = MontadorDeEventos()
    envio = date(2024, 1, 10)

    so_envio = montador.eventos(None, CamposNormalizados(data_envio=envio))
    com_resultado = montador.eventos(
        None, CamposNormalizados(data_envio=envio, data_resultado=date(2024, 2, 1))
    )
    com_fim = montador.eventos(
        None, CamposNormalizados(data_envio=envio, vigencia_fim=date(2024, 12, 31))
    )

    (projetado,) = [e for e in so_envio if e.tipo == Evento.FIM_PROJETADO]
    assert projetado.inicio == envio + timedelta(days=180)
    assert projetado.origem == "estimada"
    (projetado,) = [e for e in com_resultado if e.tipo == Evento.FIM_PROJETADO]
    assert projetado.inicio == date(2024, 2, 1)
    assert not [e for e in com_fim if e.tipo == Evento.FIM_PROJETADO]
    assert montador.eventos(None, CamposNormalizados()) == []


@pytest.mark.spec("TGV-UNI-061")
def test_transferencia_e_historico_sem_campo_de_contato():
    proibidos = ("email", "telefone", "fax", "cpf", "endereco", "cep")
    nomes = [campo.name for campo in Transferencia._meta.get_fields()]
    nomes += list(CamposNormalizados.comparados())

    assert not [n for n in nomes if any(p in n for p in proibidos)]
