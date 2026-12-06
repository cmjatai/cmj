"""Lote do instrumento (docs/specs/transferegov/instrumento.md, TGV-INS-001 a 008, 020 a
028, 040 a 044 e 060 a 063)."""

import dataclasses
from datetime import date, timedelta

import pytest
from django.urls import get_resolver

from cmj.transferegov.coleta.alcance import AlcancePorPai, AlcancePorPaiEmLote
from cmj.transferegov.coleta.catalogo import CatalogoDeFontes, Fonte, Modulo
from cmj.transferegov.coleta.contrato import ContratoOpenApi
from cmj.transferegov.coleta.detalhes import HashDosDetalhes
from cmj.transferegov.coleta.relatorio import RelatorioDaColeta
from cmj.transferegov.models import (
    Captura,
    EventoDaTransferencia,
    MudancaDaTransferencia,
    ResultadoDaColeta,
    Transferencia,
    VersaoDaCaptura,
)
from cmj.transferegov.services.s_coleta import PedidoDaColeta
from cmj.transferegov.services.s_telas import ClassificadorDePrazo, TomDaSituacao
from cmj.transferegov.tests.conftest import JATAI
from cmj.transferegov.tests.dubles import Respostas
from cmj.transferegov.tests.test_telas import (  # noqa: F401  (fixtures)
    HOJE,
    JSON_LINHA,
    JSON_LISTA,
    ServicoDasTelasDoTeste,
    hoje,
    navegador,
    superusuario,
)
from cmj.transferegov.unificado.instrumento import InstrumentoDasDiscricionarias
from cmj.transferegov.unificado.normalizadores import (
    ContextoDaNormalizacao,
    RegistroDeNormalizadores,
)
from cmj.transferegov.unificado.transformador import TransformadorDeCapturas

pytestmark = pytest.mark.django_db

Situacao = Transferencia.Situacao
INSTRUMENTO = "discricionarias/instrumento"
PROPOSTAS = "discricionarias/propostas"

DETALHES = {
    INSTRUMENTO: ("propostas", "id_instrumento", "id_proposta", True),
    "parcerias/parceria": ("proposta", "id_parceria", "id_proposta", True),
    "fundoafundo/termos-adesao": (
        "planos-acao",
        "id_termo_adesao",
        "id_plano_acao",
        True,
    ),
    "especiais/planos-trabalho-especiais": (
        "planos-acao-especiais",
        "id_plano_trabalho",
        "id_plano_acao",
        False,
    ),
    "ted/termos-execucao": ("planos-acao", "id_termo", "id_plano_acao", True),
}


class Coleta:
    """Executa a coleta inteira, sem pular pela data da fonte, e lê o que ficou."""

    def __init__(self, montador):
        self.montador = montador

    def __call__(self, **outros):
        servico = self.montador.montar(**outros)
        return servico.executar(PedidoDaColeta(forcar=True))

    @classmethod
    def captura(cls, fonte, chave):
        return Captura.objects.get(fonte=fonte, chave=str(chave))

    @classmethod
    def transferencia(cls, proposta):
        return Transferencia.objects.get(
            fonte=PROPOSTAS, chave=str(proposta["id_proposta"])
        )


@pytest.fixture
def coletar(montador):
    return Coleta(montador)


class Convenio:
    """Builder: uma proposta aprovada de Jataí com o convênio dela, na API falsa."""

    PROPOSTA = {
        "sit_proposta_grupo": "Aprovadas",
        "dia_inic_vigencia_proposta": "2024-01-10",
        "dia_fim_vigencia_proposta": "2025-12-31",
    }
    INSTRUMENTO = {
        "nr_convenio": "994780",
        "sit_convenio": "Em execução",
        "dia_assin_conv": "2024-01-10",
        "dia_publ_conv": "2024-01-15",
        "dia_inic_vigenc_conv": "2024-01-10",
        "dia_fim_vigenc_conv": "2025-12-31",
        "dia_limite_prest_contas": "2026-03-01",
        "dia_expirar": 88,
        "dia_pc_atrasado": -88,
    }

    def __init__(self, cenario):
        self.cenario = cenario

    def criar(self, proposta=None, **instrumento):
        (registro,) = self.cenario.propostas(
            JATAI, **{**self.PROPOSTA, **(proposta or {})}
        )
        (convenio,) = self.cenario.detalhes(
            INSTRUMENTO, [registro], **{**self.INSTRUMENTO, **instrumento}
        )
        return registro, convenio


@pytest.fixture
def convenio(cenario):
    return Convenio(cenario)


class Normalizar:
    """Normaliza um registro gravado da fonte principal com os detalhes dados."""

    def __init__(self):
        self.registro = RegistroDeNormalizadores.padrao()
        self.contexto = ContextoDaNormalizacao({})

    def __call__(self, fonte, detalhes=(), **alteracoes):
        conteudo = Respostas.modelo(fonte, **alteracoes)
        return self.registro.do(fonte).normalizar(conteudo, self.contexto, detalhes)

    @classmethod
    def detalhe(cls, fonte, chave=1, **alteracoes):
        return (fonte, str(chave), Respostas.modelo(fonte, **alteracoes))


@pytest.fixture
def normalizar():
    return Normalizar()


# Coleta


@pytest.mark.spec("TGV-INS-001")
def test_catalogo_tem_o_instrumento_de_cada_modulo_depois_da_fonte_pai():
    catalogo = CatalogoDeFontes.padrao()
    for identificador, (pai, chave, filtro, em_lote) in DETALHES.items():
        fonte = catalogo.fonte(identificador)
        assert (fonte.pai, fonte.chave, fonte.filtros, fonte.em_lote) == (
            pai,
            chave,
            {filtro},
            em_lote,
        ), identificador
        # o campo no pai é a chave do pai
        assert (
            fonte.alcance.campo_no_pai == catalogo.fonte(f"{fonte.modulo}/{pai}").chave
        )
        caminhos = [f.caminho for f in catalogo.do_modulo(fonte.modulo)]
        assert caminhos.index(pai) < caminhos.index(fonte.caminho)


@pytest.mark.spec("TGV-INS-002")
def test_lote_so_em_filtro_de_texto_e_ate_100_chaves():
    catalogo = CatalogoDeFontes.padrao()
    contrato = ContratoOpenApi.versionado(catalogo.modulos())
    assert contrato.divergencias(catalogo) == []
    for fonte in catalogo:
        if fonte.em_lote:
            assert all(contrato.aceita_lista(fonte, f) for f in fonte.filtros)
    especiais = catalogo.fonte("especiais/planos-trabalho-especiais")
    assert not contrato.aceita_lista(especiais, "id_plano_acao")

    # o catálogo que mandasse lote num filtro inteiro é reprovado
    errado = Fonte(
        Modulo.ESPECIAIS,
        "planos-trabalho-especiais",
        "id_plano_trabalho",
        AlcancePorPaiEmLote("id_plano_acao", "id_plano_acao", "id_plano_acao"),
        pai="planos-acao-especiais",
    )
    catalogo_errado = CatalogoDeFontes(
        [f for f in catalogo if f.modulo == Modulo.ESPECIAIS][:2] + [errado]
    )
    assert contrato.divergencias(catalogo_errado) == [
        "especiais/planos-trabalho-especiais: o filtro id_plano_acao não aceita lista"
    ]

    pais = [{"id_proposta": numero} for numero in range(1, 251)]
    consultas = catalogo.fonte(INSTRUMENTO).alcance.consultas(
        catalogo.fonte(INSTRUMENTO), None, pais
    )
    tamanhos = [len(c.filtros["id_proposta"].split(",")) for c in consultas]
    assert tamanhos == [100, 100, 50]


@pytest.mark.spec("TGV-INS-002")
def test_coleta_consulta_o_instrumento_em_lotes_e_as_especiais_uma_por_pai(
    coletar, cenario, api
):
    cenario.propostas(JATAI, quantidade=101, sit_proposta_grupo="Aprovadas")
    cenario.especiais("Jataí", "GO", planos=2)

    coletar()

    sondas = api.chamadas_a(INSTRUMENTO, sondas=True)
    assert [len(s.params["id_proposta"].split(",")) for s in sondas] == [100, 1]
    planos = api.chamadas_a("especiais/planos-trabalho-especiais", sondas=True)
    assert len(planos) == 2
    assert all("," not in s.params["id_plano_acao"] for s in planos)


@pytest.mark.spec("TGV-INS-003")
def test_todos_os_pais_entram_qualquer_que_seja_a_situacao(coletar, cenario, api):
    (rejeitada,) = cenario.propostas(JATAI, sit_proposta_grupo="Rejeitadas")
    (aprovada,) = cenario.propostas(JATAI, sit_proposta_grupo="Aprovadas")

    coletar()

    (sonda,) = api.chamadas_a(INSTRUMENTO, sondas=True)
    assert set(sonda.params["id_proposta"].split(",")) == {
        str(rejeitada["id_proposta"]),
        str(aprovada["id_proposta"]),
    }


@pytest.mark.spec("TGV-INS-004")
def test_registro_de_detalhe_de_outro_pai_e_descartado():
    alcance = CatalogoDeFontes.padrao().fonte(INSTRUMENTO).alcance
    pais = [{"id_proposta": 10}, {"id_proposta": 11}]
    assert alcance.confere({"id_proposta": 10}, None, pais)
    assert not alcance.confere({"id_proposta": 12}, None, pais)
    assert not alcance.confere({}, None, pais)


@pytest.mark.spec("TGV-INS-005", "TGV-INS-061", "TGV-ROT-023")
def test_contagens_de_dias_e_nomes_sao_descartados(coletar, convenio, api):
    proposta, registro = convenio.criar(
        nm_resp_ex_proponente="PESSOA FICTÍCIA",
        nm_resp_concedente="PESSOA FICTÍCIA",
        responsavel_analise_tecnica="PESSOA FICTÍCIA",
    )
    coletar()
    captura = Coleta.captura(INSTRUMENTO, registro["id_instrumento"])
    for campo in CatalogoDeFontes.DESCARTADOS_DO_INSTRUMENTO:
        assert campo not in captura.conteudo
    assert captura.conteudo["sit_convenio"] == "Em execução"

    # o passar dos dias muda as contagens, mas não cria versão
    registro["dia_expirar"] = 87
    registro["dia_pc_atrasado"] = -87
    coletar()
    assert VersaoDaCaptura.objects.filter(captura=captura).count() == 1


@pytest.mark.spec("TGV-INS-006", "TGV-INS-007")
def test_detalhe_ligado_a_principal_e_hash_dos_detalhes(coletar, convenio, cenario):
    proposta, registro = convenio.criar()
    (sem_convenio,) = cenario.propostas(JATAI, sit_proposta_grupo="Rejeitadas")

    coletar()

    principal = Coleta.captura(PROPOSTAS, proposta["id_proposta"])
    detalhe = Coleta.captura(INSTRUMENTO, registro["id_instrumento"])
    assert detalhe.pai_id == principal.pk
    assert principal.hash_dos_detalhes == HashDosDetalhes.de(
        [(detalhe.fonte, detalhe.chave, detalhe.hash, detalhe.hash_dos_detalhes)]
    )
    assert (
        Coleta.captura(PROPOSTAS, sem_convenio["id_proposta"]).hash_dos_detalhes == ""
    )

    antes = principal.hash_dos_detalhes
    registro["sit_convenio"] = "Prestação de Contas em Análise"
    coletar()
    principal.refresh_from_db()
    assert principal.hash_dos_detalhes not in ("", antes)


@pytest.mark.spec("TGV-INS-008")
def test_detalhe_segue_o_teto_por_consulta(coletar, convenio, cenario, configuracao):
    proposta, _ = convenio.criar()
    # dois registros do mesmo pai e um terceiro passam do teto de 2
    cenario.detalhes(INSTRUMENTO, [proposta, proposta])

    relato = coletar(
        configuracao=dataclasses.replace(configuracao, teto_de_registros_por_consulta=2)
    )

    (discricionarias,) = [r for r in relato.resultados if r.modulo == "discricionarias"]
    assert discricionarias.situacao == ResultadoDaColeta.Situacao.TETO_EXCEDIDO
    assert not Captura.objects.filter(fonte=INSTRUMENTO).exists()


@pytest.mark.spec("TGV-INS-008", "TGV-INS-026")
def test_detalhe_que_some_fica_ausente_e_a_transferencia_volta_a_proposta(
    coletar, convenio, api
):
    proposta, registro = convenio.criar()
    # outro convênio fica: leitura vazia nunca marca ausência (TGV-COL-053)
    convenio.criar()
    coletar()
    assert Coleta.transferencia(proposta).situacao == Situacao.EM_EXECUCAO

    api.fontes[INSTRUMENTO].remove(registro)
    coletar()

    captura = Coleta.captura(INSTRUMENTO, registro["id_instrumento"])
    assert captura.ausente_desde is not None
    transferencia = Coleta.transferencia(proposta)
    assert transferencia.situacao == Situacao.APROVADA
    assert transferencia.numero_do_instrumento == ""
    assert transferencia.hash_dos_detalhes == ""


# Registro unificado


@pytest.mark.spec("TGV-INS-020")
def test_com_dois_registros_vale_o_de_maior_chave():
    instrumento = InstrumentoDasDiscricionarias()
    detalhes = [
        (INSTRUMENTO, "9", {"nr_convenio": "nove"}),
        (INSTRUMENTO, "10", {"nr_convenio": "dez"}),
        ("outra/fonte", "99", {"nr_convenio": "outra"}),
    ]
    dados, _ = instrumento.ler(detalhes)
    assert dados["numero_do_instrumento"] == "dez"
    assert instrumento.ler([]) == ({}, ())


@pytest.mark.spec("TGV-INS-021")
def test_campos_do_instrumento_de_cada_modulo(normalizar):
    discricionarias = normalizar(
        PROPOSTAS,
        [
            Normalizar.detalhe(
                INSTRUMENTO,
                nr_convenio="994780",
                sit_convenio="Em execução",
                dia_assin_conv="2026-04-30",
                dia_publ_conv="2026-05-05",
                dia_limite_prest_contas="2030-06-29",
            )
        ],
    )
    assert (
        discricionarias.numero_do_instrumento,
        discricionarias.situacao_do_instrumento,
        discricionarias.data_assinatura,
        discricionarias.data_publicacao,
        discricionarias.prazo_prestacao_contas,
    ) == (
        "994780",
        "Em execução",
        date(2026, 4, 30),
        date(2026, 5, 5),
        date(2030, 6, 29),
    )
    # sem assinatura, não há prazo da prestação de contas
    sem_assinatura = normalizar(
        PROPOSTAS,
        [
            Normalizar.detalhe(
                INSTRUMENTO, dia_assin_conv=None, dia_limite_prest_contas="2027-12-20"
            )
        ],
    )
    assert sem_assinatura.prazo_prestacao_contas is None

    parceria = normalizar(
        "parcerias/proposta",
        [
            Normalizar.detalhe(
                "parcerias/parceria",
                cd_parceria=202500000432,
                dh_assinatura="2026-01-02T10:00:00",
                publicacoes_parceria=[
                    {"dt_publicacao": "2025-12-20"},
                    {"dt_publicacao": "2025-12-24"},
                    {"dt_publicacao": "data ruim"},
                ],
            )
        ],
    )
    assert parceria.numero_do_instrumento == "202500000432"
    assert parceria.data_assinatura == date(2026, 1, 2)
    assert parceria.data_publicacao == date(2025, 12, 24)
    assert "parcerias/parceria:publicacoes_parceria.dt_publicacao" in (
        parceria.nao_convertidos
    )

    fundo = normalizar(
        "fundoafundo/planos-acao",
        [
            Normalizar.detalhe(
                "fundoafundo/termos-adesao",
                situacao_termo_adesao="ASSINADO",
                data_assinatura_termo_adesao="2025-05-29",
                data_publicacao_dou_termo_adesao="2023-10-19",
            )
        ],
    )
    assert (fundo.situacao_do_instrumento, fundo.data_assinatura) == (
        "ASSINADO",
        date(2025, 5, 29),
    )
    assert fundo.data_publicacao is None
    assert fundo.numero_do_instrumento == ""

    ted = normalizar(
        "ted/planos-acao",
        [
            Normalizar.detalhe(
                "ted/termos-execucao",
                dt_assinatura_termo="2023-09-15",
                dt_divulgacao_termo="2023-09-20",
            )
        ],
    )
    assert (ted.data_assinatura, ted.data_publicacao) == (
        date(2023, 9, 15),
        date(2023, 9, 20),
    )


@pytest.mark.spec("TGV-INS-022")
@pytest.mark.parametrize(
    "fonte,detalhe,texto,situacao",
    [
        (PROPOSTAS, INSTRUMENTO, "Em execução", Situacao.EM_EXECUCAO),
        (
            PROPOSTAS,
            INSTRUMENTO,
            "Aguardando Prestação de Contas",
            Situacao.AGUARDANDO_CONTAS,
        ),
        (
            PROPOSTAS,
            INSTRUMENTO,
            "Prestação de Contas enviada para Análise",
            Situacao.EM_PRESTACAO_CONTAS,
        ),
        (
            PROPOSTAS,
            INSTRUMENTO,
            "Prestação de Contas em Análise",
            Situacao.EM_PRESTACAO_CONTAS,
        ),
        (
            PROPOSTAS,
            INSTRUMENTO,
            "Prestação de Contas Comprovada em Análise",
            Situacao.EM_PRESTACAO_CONTAS,
        ),
        (
            PROPOSTAS,
            INSTRUMENTO,
            "Prestação de Contas em Complementação",
            Situacao.EM_PRESTACAO_CONTAS,
        ),
        (PROPOSTAS, INSTRUMENTO, "Prestação de Contas Concluída", Situacao.CONCLUIDA),
        (PROPOSTAS, INSTRUMENTO, "Prestação de Contas Aprovada", Situacao.CONCLUIDA),
        (
            PROPOSTAS,
            INSTRUMENTO,
            "Prestação de Contas Aprovada com Ressalvas",
            Situacao.CONCLUIDA,
        ),
        (
            PROPOSTAS,
            INSTRUMENTO,
            "Prestação de Contas Rejeitada",
            Situacao.CONTAS_REJEITADAS,
        ),
        (PROPOSTAS, INSTRUMENTO, "Convênio Anulado", Situacao.CANCELADA),
        (PROPOSTAS, INSTRUMENTO, "Convênio Rescindido", Situacao.CANCELADA),
        (PROPOSTAS, INSTRUMENTO, "Cancelado", Situacao.CANCELADA),
        # fora do mapa: vale a situação da proposta
        (PROPOSTAS, INSTRUMENTO, "Proposta/Plano de Trabalho Aprovado", None),
        (PROPOSTAS, INSTRUMENTO, None, None),
        (
            "ted/planos-acao",
            "ted/termos-execucao",
            "CUMPRIMENTO_OBJETO_INICIADO",
            Situacao.EM_EXECUCAO,
        ),
        # o termo de adesão, a parceria e o plano de trabalho não decidem (D5)
        ("fundoafundo/planos-acao", "fundoafundo/termos-adesao", "ASSINADO", None),
        ("parcerias/proposta", "parcerias/parceria", "Rejeitada", None),
        (
            "especiais/planos-acao-especiais",
            "especiais/planos-trabalho-especiais",
            "Aprovado",
            None,
        ),
    ],
)
def test_situacao_do_instrumento_no_mapa_decide(
    normalizar, fonte, detalhe, texto, situacao
):
    campo = {
        INSTRUMENTO: "sit_convenio",
        "ted/termos-execucao": "tx_situacao_termo",
        "fundoafundo/termos-adesao": "situacao_termo_adesao",
        "parcerias/parceria": "in_situacao_parceria",
        "especiais/planos-trabalho-especiais": "situacao_plano_trabalho",
    }[detalhe]
    sem = normalizar(fonte)
    com = normalizar(fonte, [Normalizar.detalhe(detalhe, **{campo: texto})])
    assert com.situacao == (situacao or sem.situacao)


@pytest.mark.spec("TGV-INS-022")
def test_relatorio_lista_situacao_do_instrumento_sem_mapa(coletar, convenio):
    convenio.criar(sit_convenio="Situação Nova da Fonte")
    convenio.criar(sit_convenio="Em execução")
    # conhecido e sem decisão: não é listado (D5)
    convenio.criar(sit_convenio="Proposta/Plano de Trabalho Aprovado")
    coletar()

    linhas = RelatorioDaColeta().linhas()
    inicio = linhas.index("Situações do instrumento sem mapa:")
    assert linhas[inicio + 1] == '  discricionarias: "Situação Nova da Fonte" (1)'
    assert linhas[inicio + 2 :] == []


@pytest.mark.spec("TGV-INS-023")
def test_vigencia_das_especiais_vem_do_plano_de_trabalho(normalizar):
    sem = normalizar("especiais/planos-acao-especiais")
    assert (sem.vigencia_inicio, sem.vigencia_fim) == (None, None)
    com = normalizar(
        "especiais/planos-acao-especiais",
        [
            Normalizar.detalhe(
                "especiais/planos-trabalho-especiais",
                data_inicio_execucao_plano_trabalho="2026-05-12",
                data_fim_execucao_plano_trabalho="2029-05-12",
            )
        ],
    )
    assert (com.vigencia_inicio, com.vigencia_fim) == (
        date(2026, 5, 12),
        date(2029, 5, 12),
    )


@pytest.mark.spec("TGV-INS-024")
def test_marcos_de_assinatura_e_prazo_da_prestacao_de_contas(coletar, convenio):
    proposta, _ = convenio.criar()
    coletar()

    eventos = {
        evento.tipo: evento
        for evento in EventoDaTransferencia.objects.filter(
            transferencia=Coleta.transferencia(proposta)
        )
    }
    Tipo = EventoDaTransferencia.Tipo
    assert eventos[Tipo.ASSINATURA].inicio == date(2024, 1, 10)
    assert eventos[Tipo.PRAZO_CONTAS].inicio == date(2026, 3, 1)
    assert eventos[Tipo.ASSINATURA].origem == EventoDaTransferencia.Origem.FONTE


@pytest.mark.spec("TGV-INS-025")
def test_historico_com_as_versoes_do_instrumento(coletar, convenio, cenario, api):
    proposta, registro = convenio.criar()
    (depois,) = cenario.propostas(JATAI, sit_proposta_grupo="Aprovadas")
    coletar()
    transferencia = Coleta.transferencia(proposta)
    # a primeira versão do instrumento completa o registro, sem mudança
    assert not MudancaDaTransferencia.objects.filter(transferencia=transferencia)

    # o instrumento que chega numa execução seguinte também não gera mudança
    (tardio,) = cenario.detalhes(INSTRUMENTO, [depois], sit_convenio="Em execução")
    coletar()
    atrasada = Coleta.transferencia(depois)
    assert atrasada.situacao == Situacao.EM_EXECUCAO
    assert not MudancaDaTransferencia.objects.filter(transferencia=atrasada)

    # a versão seguinte do instrumento gera mudança, apontada para ela
    registro["sit_convenio"] = "Prestação de Contas em Análise"
    coletar()
    mudancas = {
        m.campo: m
        for m in MudancaDaTransferencia.objects.filter(transferencia=transferencia)
    }
    assert set(mudancas) == {"situacao", "situacao_do_instrumento"}
    assert (mudancas["situacao"].antes, mudancas["situacao"].depois) == (
        Situacao.EM_EXECUCAO,
        Situacao.EM_PRESTACAO_CONTAS,
    )
    assert mudancas["situacao"].versao.captura.fonte == INSTRUMENTO


@pytest.mark.spec("TGV-INS-026")
def test_transferencia_pendente_quando_o_hash_dos_detalhes_muda(coletar, convenio):
    proposta, _ = convenio.criar()
    coletar()
    transformador = TransformadorDeCapturas.padrao()
    assert not transformador.pendentes().exists()

    Captura.objects.filter(fonte=PROPOSTAS).update(hash_dos_detalhes="outro")

    assert list(transformador.pendentes().values_list("chave", flat=True)) == [
        str(proposta["id_proposta"])
    ]


@pytest.mark.spec("TGV-INS-027")
def test_numero_do_instrumento_entra_na_busca(coletar, convenio):
    proposta, _ = convenio.criar(nr_convenio="CONV-77881")
    coletar()
    assert "CONV-77881" in Coleta.transferencia(proposta).search


@pytest.mark.spec("TGV-INS-028")
def test_normalizador_na_versao_3():
    # a versão 3 foi a do instrumento; o lote de metas e etapas a levou à 4
    assert RegistroDeNormalizadores.VERSAO >= 3


# Telas


@pytest.mark.spec("TGV-INS-040")
def test_dossie_mostra_os_campos_do_instrumento(coletar, convenio, navegador, hoje):
    proposta, _ = convenio.criar()
    coletar()
    pk = Coleta.transferencia(proposta).pk

    dossie = navegador.json(f"/v8/transferegov/transferencias/{pk}/")

    campos = {campo["chave"]: campo for campo in dossie["campos"]}
    assert campos["numero_do_instrumento"]["valor"] == "994780"
    assert campos["numero_do_instrumento"]["rotulo"] == "Número do instrumento"
    assert campos["situacao_do_instrumento"]["valor"] == "Em execução"
    assert campos["data_assinatura"]["valor"] == "2024-01-10"
    assert campos["data_publicacao"]["valor"] == "2024-01-15"
    assert campos["prazo_prestacao_contas"]["rotulo"] == "Prazo da prestação de contas"


@pytest.mark.spec("TGV-INS-041")
def test_tons_e_filtro_das_situacoes_novas(coletar, convenio, navegador, hoje):
    assert {
        situacao: TomDaSituacao.de(situacao)["tom"]
        for situacao in (
            Situacao.AGUARDANDO_CONTAS,
            Situacao.EM_PRESTACAO_CONTAS,
            Situacao.CONCLUIDA,
            Situacao.CONTAS_REJEITADAS,
        )
    } == {
        Situacao.AGUARDANDO_CONTAS: "aviso",
        Situacao.EM_PRESTACAO_CONTAS: "info",
        Situacao.CONCLUIDA: "neutra",
        Situacao.CONTAS_REJEITADAS: "perigo",
    }
    convenio.criar(sit_convenio="Prestação de Contas Aprovada")
    convenio.criar(sit_convenio="Em execução")
    coletar()

    dados = navegador.json(f"{JSON_LISTA}?situacao=concluida")

    assert [linha["situacao"]["valor"] for linha in dados["linhas"]] == ["concluida"]
    opcoes = {opcao["valor"] for opcao in dados["facetas"]["situacao"]}
    assert "concluida" in opcoes


@pytest.mark.spec("TGV-INS-042")
@pytest.mark.parametrize(
    "situacao,fim,prazo,nivel,tom,rotulo",
    [
        (
            Situacao.CONCLUIDA,
            None,
            None,
            "contas_concluidas",
            "neutra",
            "contas concluídas",
        ),
        (
            Situacao.CONTAS_REJEITADAS,
            None,
            None,
            "contas_rejeitadas",
            "perigo",
            "contas rejeitadas",
        ),
        (
            Situacao.EM_PRESTACAO_CONTAS,
            HOJE - timedelta(days=900),
            None,
            "contas_em_analise",
            "info",
            "contas em análise",
        ),
        # até o fim da vigência, valem as regras da vigência
        (
            Situacao.EM_EXECUCAO,
            HOJE + timedelta(days=30),
            HOJE + timedelta(days=90),
            "a_vencer",
            "aviso",
            "faltam 30 dias",
        ),
        (
            Situacao.EM_EXECUCAO,
            HOJE,
            HOJE + timedelta(days=60),
            "a_vencer",
            "aviso",
            "vence hoje",
        ),
        (
            Situacao.EM_EXECUCAO,
            HOJE - timedelta(days=1),
            HOJE + timedelta(days=59),
            "contas_no_prazo",
            "aviso",
            f"prestação de contas até {HOJE + timedelta(days=59):%d/%m/%Y}",
        ),
        (
            Situacao.AGUARDANDO_CONTAS,
            HOJE - timedelta(days=60),
            HOJE,
            "contas_no_prazo",
            "aviso",
            f"prestação de contas até {HOJE:%d/%m/%Y}",
        ),
        # atrasada, sem o limite de um ano da vigência vencida
        (
            Situacao.AGUARDANDO_CONTAS,
            HOJE - timedelta(days=1000),
            HOJE - timedelta(days=940),
            "contas_atrasadas",
            "perigo",
            "prestação de contas atrasada há 940 dias",
        ),
        (
            Situacao.EM_EXECUCAO,
            None,
            HOJE - timedelta(days=1),
            "contas_atrasadas",
            "perigo",
            "prestação de contas atrasada há 1 dia",
        ),
        # sem o prazo da prestação de contas, valem as regras da vigência
        (
            Situacao.EM_EXECUCAO,
            HOJE - timedelta(days=10),
            None,
            "vencida",
            "perigo",
            "vencida há 10 dias",
        ),
    ],
)
def test_prazo_da_prestacao_de_contas(situacao, fim, prazo, nivel, tom, rotulo):
    transferencia = Transferencia(
        situacao=situacao, vigencia_fim=fim, prazo_prestacao_contas=prazo
    )

    resultado = ClassificadorDePrazo().classificar(transferencia, HOJE)

    assert (resultado.nivel, resultado.tom, resultado.rotulo) == (nivel, tom, rotulo)


@pytest.mark.spec("TGV-INS-043")
def test_ordem_dos_maiores_riscos():
    servico = ServicoDasTelasDoTeste.criar()
    casos = [
        (1, Situacao.EM_ANALISE, {"data_envio": HOJE - timedelta(days=400)}),
        (2, Situacao.APROVADA, {"vigencia_fim": HOJE + timedelta(days=10)}),
        (
            3,
            Situacao.EM_EXECUCAO,
            {
                "vigencia_fim": HOJE - timedelta(days=30),
                "prazo_prestacao_contas": HOJE + timedelta(days=30),
            },
        ),
        (4, Situacao.APROVADA, {"vigencia_fim": HOJE - timedelta(days=5)}),
        (
            5,
            Situacao.AGUARDANDO_CONTAS,
            {
                "vigencia_fim": HOJE - timedelta(days=200),
                "prazo_prestacao_contas": HOJE - timedelta(days=100),
            },
        ),
        (
            6,
            Situacao.AGUARDANDO_CONTAS,
            {
                "vigencia_fim": HOJE - timedelta(days=900),
                "prazo_prestacao_contas": HOJE - timedelta(days=800),
            },
        ),
        (7, Situacao.CONCLUIDA, {}),
    ]
    transferencias = [
        Transferencia(pk=pk, situacao=situacao, **datas)
        for pk, situacao, datas in casos
    ]
    prazos = {t.pk: servico.classificador.classificar(t, HOJE) for t in transferencias}

    riscos = servico.maiores_riscos(transferencias, prazos)

    # atrasadas (maior atraso antes), vencida, a vencer, no prazo e análise parada
    assert [t.pk for t in riscos] == [6, 5, 4, 2, 3, 1]


@pytest.mark.spec("TGV-INS-044")
def test_gantt_com_os_marcos_de_assinatura_e_prazo(coletar, convenio, navegador, hoje):
    convenio.criar()
    coletar()

    dados = navegador.json(f"{JSON_LINHA}?situacao=em_execucao")

    (linha,) = dados["linhas"]
    marcos = {marco["tipo"]: marco for marco in linha["marcos"]}
    assert marcos["assinatura"]["data"] == "2024-01-10"
    assert marcos["prazo_contas"] == {
        "tipo": "prazo_contas",
        "data": "2026-03-01",
        "rotulo": "prazo da prestação de contas",
    }


# Segurança


@pytest.mark.spec("TGV-INS-060")
def test_lote_nao_cria_rota():
    nomes = {
        padrao.name
        for padrao in get_resolver("cmj.v8.urls_raiz").url_patterns
        if getattr(padrao, "name", "") and "transferegov" in padrao.name
    }
    # as seis da parte 3 e, depois, a do JSON dos painéis (paineis.md, TGV-PAI-060), a
    # dos programas abertos (programas-abertos.md, TGV-PAB-060) e as duas da sala de
    # situação (sala-de-situacao.md, TGV-SAL-060)
    assert len(nomes) == 10
    # nenhuma rota do conjunto padrão, nem na API gerada
    padroes = []
    pendentes = list(get_resolver().url_patterns)
    while pendentes:
        padrao = pendentes.pop()
        padroes.append(str(padrao.pattern))
        pendentes.extend(getattr(padrao, "url_patterns", []))
    assert padroes
    assert not [p for p in padroes if "transferegov" in p]


@pytest.mark.spec("TGV-INS-061")
def test_transferencia_sem_campo_de_pessoa_e_respostas_com_nomes_ficticios():
    campos = {campo.name for campo in Transferencia._meta.get_fields()}
    assert not {nome for nome in campos if "resp" in nome or nome.startswith("nm_")}
    registros = Respostas.carregar(INSTRUMENTO)["data"]
    for registro in registros:
        for campo in (
            "nm_resp_ex_proponente",
            "nm_resp_concedente",
            "responsavel_analise_tecnica",
        ):
            assert registro.get(campo) in (None, "", "PESSOA FICTÍCIA")


@pytest.mark.spec("TGV-INS-062")
def test_lista_so_com_chaves_de_digitos_e_no_maximo_100():
    alcance = AlcancePorPai("id_plano_acao", "id_plano_acao", "id_plano_acao")
    pais = [
        {"id_plano_acao": 12},
        {"id_plano_acao": "7"},
        {"id_plano_acao": "1,2"},
        {"id_plano_acao": "abc"},
        {"id_plano_acao": None},
        {"id_plano_acao": "١٢"},
        {},
    ]
    assert alcance.valores(pais) == ["7", "12"]

    lote = AlcancePorPaiEmLote("id_proposta", "id_proposta", "id_proposta", 500)
    assert lote.tamanho_do_lote == 500
    padrao = CatalogoDeFontes.padrao()
    assert all(
        fonte.alcance.tamanho_do_lote <= 100 for fonte in padrao if fonte.em_lote
    )


@pytest.mark.spec("TGV-INS-063", "TGV-ROT-022")
def test_texto_do_instrumento_e_escapado_no_dossie(coletar, convenio, navegador, hoje):
    proposta, _ = convenio.criar(sit_convenio="<b>Em execução</b>")
    coletar()
    pk = Coleta.transferencia(proposta).pk

    pagina = navegador.do_superusuario(f"/transferencias-federais/{pk}")

    html = pagina.content.decode()
    assert pagina.status_code == 200
    assert "<b>Em execução</b>" not in html
    assert "&lt;b&gt;Em execução&lt;/b&gt;" in html
