"""Transformação das capturas em transferências, integrada à coleta
(docs/specs/transferegov/registro-unificado.md, TGV-UNI-001, 002, 004, 005, 021, 032, 040
a 042, 050 a 053, 060 e 063)."""

import pytest
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.db.models.signals import post_delete, post_save

from cmj.transferegov.coleta.relatorio import RelatorioDaColeta
from cmj.transferegov.models import (
    Captura,
    EventoDaTransferencia,
    ExecucaoDaColeta,
    MudancaDaTransferencia,
    ResultadoDaColeta,
    Transferencia,
)
from cmj.transferegov.services.s_coleta import PedidoDaColeta
from cmj.transferegov.services.s_registros import ServicoDeRegistroDoTransferegov
from cmj.transferegov.services.s_unificado import ServicoDoRegistroUnificado
from cmj.transferegov.tests.conftest import JATAI
from cmj.transferegov.tests.dubles import TransformadorNulo, TransformadorQueFalha
from cmj.transferegov.tests.test_trava import OutraSessao
from cmj.transferegov.unificado.eventos import MontadorDeEventos
from cmj.transferegov.unificado.historico import ComparadorDeCampos
from cmj.transferegov.unificado.normalizadores import RegistroDeNormalizadores
from cmj.transferegov.unificado.transformador import TransformadorDeCapturas

pytestmark = pytest.mark.django_db

Situacao = ResultadoDaColeta.Situacao
FONTES_DE_TRANSFERENCIA = set(RegistroDeNormalizadores.padrao().fontes())


@pytest.fixture
def jatai(cenario):
    return cenario.municipio_completo(JATAI, "Jataí", "GO", sigla="UFJ")


class Coletar:
    """Executa a coleta de um módulo, sem pular pela data da fonte."""

    def __init__(self, montador):
        self.montador = montador

    def __call__(self, modulo=None, **outros):
        servico = self.montador.montar(**outros)
        return servico.executar(PedidoDaColeta(modulo=modulo, forcar=True))


@pytest.fixture
def coletar(montador):
    return Coletar(montador)


@pytest.mark.spec("TGV-UNI-001")
def test_cada_captura_de_fonte_de_transferencia_tem_uma_transferencia(coletar, jatai):
    coletar()

    capturas = Captura.objects.filter(fonte__in=FONTES_DE_TRANSFERENCIA)
    assert capturas.count() == 6
    assert Transferencia.objects.count() == 6
    assert set(Transferencia.objects.values_list("captura_id", flat=True)) == set(
        capturas.values_list("pk", flat=True)
    )
    beneficiario = Captura.objects.get(fonte="especiais/beneficiarios-especiais")
    assert not Transferencia.objects.filter(captura=beneficiario).exists()
    copia = Transferencia.objects.first()
    copia.pk = None
    with pytest.raises(IntegrityError), transaction.atomic():
        Transferencia.objects.bulk_create([copia])


@pytest.mark.spec("TGV-UNI-002", "TGV-UNI-004")
def test_transferencia_guarda_segmentacoes_hash_e_versao(coletar, cenario):
    (proposta,) = cenario.propostas(
        JATAI,
        nm_proponente="FUNDO MUNICIPAL DE SAUDE",
        desc_orgao_sup="MINISTERIO DA SAUDE",
        modalidade="CONVENIO",
        ano_prop="2024",
        sit_proposta_grupo="Aprovadas",
    )

    coletar("discricionarias")

    transferencia = Transferencia.objects.get()
    assert transferencia.modulo == "discricionarias"
    assert transferencia.fonte == "discricionarias/propostas"
    assert transferencia.chave == str(proposta["id_proposta"])
    assert (transferencia.uf, transferencia.municipio_id) == ("GO", JATAI)
    assert (
        transferencia.tipo_de_recebedor == Transferencia.TipoDeRecebedor.FUNDO_MUNICIPAL
    )
    assert transferencia.orgao == "MINISTERIO DA SAUDE"
    assert transferencia.situacao == Transferencia.Situacao.APROVADA
    assert transferencia.ano == 2024
    assert transferencia.hash_da_captura == transferencia.captura.hash
    assert transferencia.versao_do_normalizador == RegistroDeNormalizadores.VERSAO
    indexados = {
        campo for indice in Transferencia._meta.indexes for campo in indice.fields
    }
    assert {
        "uf",
        "municipio",
        "tipo_de_recebedor",
        "recebedor",
        "orgao",
        "programa",
        "modalidade",
        "situacao_na_fonte",
        "situacao",
        "parlamentar",
        "emenda",
        "ano",
    } <= indexados


@pytest.mark.spec("TGV-UNI-005")
def test_transferencia_de_captura_ausente_fica_ausente(coletar, cenario, api):
    registros = cenario.propostas(JATAI, quantidade=3)
    coletar("discricionarias")

    api.fontes["discricionarias/propostas"].remove(registros[0])
    relato = coletar("discricionarias")

    sumida = Transferencia.objects.get(chave=str(registros[0]["id_proposta"]))
    assert sumida.ausente_desde == sumida.captura.ausente_desde
    assert sumida.ausente_desde is not None
    assert Transferencia.objects.count() == 3
    (unidade,) = [r for r in relato.resultados if r.modulo == "discricionarias"]
    assert unidade.transferencias_alteradas == 1


@pytest.mark.spec("TGV-UNI-032", "TGV-UNI-040", "TGV-UNI-041")
def test_mudanca_refaz_eventos_e_entra_no_historico(coletar, cenario):
    (proposta,) = cenario.propostas(
        JATAI, dia_fim_vigencia_proposta="2025-12-31", objeto_proposta="Objeto A"
    )
    coletar("discricionarias")
    transferencia = Transferencia.objects.get()
    assert not transferencia.mudancas.exists()
    eventos_antes = set(transferencia.eventos.values_list("pk", flat=True))

    proposta["dia_fim_vigencia_proposta"] = "2026-06-30"
    proposta["objeto_proposta"] = "Objeto B"
    coletar("discricionarias")

    transferencia.refresh_from_db()
    (vigencia,) = transferencia.eventos.filter(tipo=EventoDaTransferencia.Tipo.VIGENCIA)
    assert str(vigencia.fim) == "2026-06-30"
    assert not set(transferencia.eventos.values_list("pk", flat=True)) & eventos_antes
    mudancas = {m.campo: (m.antes, m.depois) for m in transferencia.mudancas.all()}
    assert mudancas == {
        "objeto": ("Objeto A", "Objeto B"),
        "vigencia_fim": ("2025-12-31", "2026-06-30"),
    }
    versao_nova = transferencia.captura.versoes.order_by("-id").first()
    for mudanca in transferencia.mudancas.all():
        assert mudanca.versao_id == versao_nova.pk
        assert mudanca.em == versao_nova.capturada_em


@pytest.mark.spec("TGV-UNI-042")
def test_historico_e_reconstruido_a_partir_das_versoes(coletar, cenario):
    (proposta,) = cenario.propostas(
        JATAI,
        objeto_proposta="Versão 1",
        sit_proposta_grupo="Em Análise pelo Órgão Concedente",
    )
    nulo = TransformadorNulo()
    coletar("discricionarias", transformador=nulo)
    proposta["objeto_proposta"] = "Versão 2"
    coletar("discricionarias", transformador=nulo)
    proposta["sit_proposta_grupo"] = "Rejeitadas"
    coletar("discricionarias", transformador=nulo)
    assert not Transferencia.objects.exists()
    captura = Captura.objects.get(fonte="discricionarias/propostas")
    assert captura.versoes.count() == 3

    transformador = TransformadorDeCapturas.padrao()
    criadas, refeitas = transformador.transformar(transformador.pendentes())

    assert (criadas, refeitas) == (1, 0)
    historico = [
        (m.campo, m.antes, m.depois)
        for m in Transferencia.objects.get().mudancas.order_by("em", "id")
    ]
    assert historico == [
        ("objeto", "Versão 1", "Versão 2"),
        (
            "situacao",
            Transferencia.Situacao.EM_ANALISE,
            Transferencia.Situacao.REJEITADA,
        ),
    ]


@pytest.mark.spec("TGV-UNI-050")
def test_transformacao_na_mesma_transacao_da_aplicacao(coletar, cenario):
    cenario.propostas(JATAI, quantidade=2)

    relato = coletar("discricionarias", transformador=TransformadorQueFalha())

    (unidade,) = relato.resultados
    assert unidade.situacao == Situacao.FALHOU
    assert not Captura.objects.exists()
    assert not Transferencia.objects.exists()
    # a varredura do fim também falha, e a execução registra, sem cair
    assert relato.situacao == ExecucaoDaColeta.Resultado.CONCLUIDA_COM_FALHAS
    assert "transformação das pendentes falhou" in relato.mensagem
    assert ExecucaoDaColeta.objects.get().fim is not None


@pytest.mark.spec("TGV-UNI-051")
def test_transformacao_incremental(coletar, cenario):
    cenario.propostas(JATAI, quantidade=2)
    relato = coletar("discricionarias")
    (unidade,) = relato.resultados
    assert (unidade.transferencias_criadas, unidade.transferencias_alteradas) == (2, 0)

    relato = coletar("discricionarias")

    (unidade,) = relato.resultados
    assert (unidade.transferencias_criadas, unidade.transferencias_alteradas) == (0, 0)
    assert not TransformadorDeCapturas.padrao().pendentes().exists()


@pytest.mark.spec("TGV-UNI-052")
def test_versao_nova_do_normalizador_refaz_na_execucao_seguinte(montador, jatai):
    montador.montar().executar(PedidoDaColeta())
    registro = RegistroDeNormalizadores.padrao()
    nova = TransformadorDeCapturas(
        RegistroDeNormalizadores(
            registro.normalizadores.values(), versao=RegistroDeNormalizadores.VERSAO + 1
        ),
        MontadorDeEventos(),
        ComparadorDeCampos(),
    )

    relato = montador.montar(transformador=nova).executar(PedidoDaColeta())

    assert {r.situacao for r in relato.resultados} == {Situacao.SEM_CARGA_NOVA}
    assert set(
        Transferencia.objects.values_list("versao_do_normalizador", flat=True)
    ) == {RegistroDeNormalizadores.VERSAO + 1}


@pytest.mark.spec("TGV-UNI-052", "TGV-UNI-063")
def test_refazer_o_registro_unificado_sem_chamar_a_api(coletar, jatai, api):
    coletar()
    Transferencia.objects.update(objeto="alterado à mão")
    api.chamadas.clear()

    criadas, refeitas = ServicoDoRegistroUnificado(
        TransformadorDeCapturas.padrao()
    ).refazer()

    assert (criadas, refeitas) == (0, 6)
    assert api.chamadas == []
    assert not Transferencia.objects.filter(objeto="alterado à mão").exists()


@pytest.mark.spec("TGV-UNI-052")
def test_refazer_disputa_a_trava_da_coleta():
    with OutraSessao():
        resultado = ServicoDoRegistroUnificado(
            TransformadorDeCapturas.padrao()
        ).refazer()

    assert resultado is None


@pytest.mark.spec("TGV-UNI-053")
def test_transformacao_grava_sem_sinais_globais_e_conta_no_resultado(coletar, jatai):
    coletar()
    senders = []

    def espiao(sender, **kwargs):
        senders.append(sender)

    post_save.connect(espiao, weak=False)
    post_delete.connect(espiao, weak=False)
    try:
        ServicoDoRegistroUnificado(TransformadorDeCapturas.padrao()).refazer()
    finally:
        post_save.disconnect(espiao)
        post_delete.disconnect(espiao)

    assert not [s for s in senders if s._meta.app_label == "transferegov"]
    resultado = ResultadoDaColeta.objects.get(modulo="discricionarias")
    assert resultado.transferencias_criadas == 2


@pytest.mark.spec("TGV-UNI-021")
def test_relatorio_lista_as_situacoes_sem_mapa(coletar, cenario):
    cenario.ted("UFJ")
    cenario.api.fontes["ted/planos-acao"][0]["tx_situacao_plano_acao"] = "TEXTO NOVO"

    coletar("ted")

    assert Transferencia.objects.get().situacao == Transferencia.Situacao.OUTRA
    linhas = RelatorioDaColeta().linhas()
    assert 'ted: "TEXTO NOVO" (1)' in "\n".join(linhas)


@pytest.mark.spec("TGV-UNI-060")
def test_registros_novos_seguem_o_servico_do_app():
    super_ = get_user_model().objects.create_superuser("super-uni@exemplo.invalid", "x")
    for model in (Transferencia, EventoDaTransferencia, MudancaDaTransferencia):
        assert isinstance(model.service, ServicoDeRegistroDoTransferegov)
        assert not model.service.pode(super_, "create")
        assert model.service.pode(super_, "list")
