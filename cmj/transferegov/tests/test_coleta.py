"""A coleta de ponta a ponta, contra a ``ApiFalsa`` (docs/specs/transferegov/coleta.md)."""

import hashlib
import json
from datetime import timedelta

import pytest
from django.db import IntegrityError, transaction
from django.db.models.signals import post_delete, post_save
from django.utils import timezone

from cmj.core.models import AuditLog
from cmj.transferegov.coleta.configuracao import ConfiguracaoDaColeta
from cmj.transferegov.coleta.diario import DiarioDaExecucao
from cmj.transferegov.coleta.unidade import ResultadoDaUnidade
from cmj.transferegov.models import (
    Captura,
    ExecucaoDaColeta,
    MunicipioMonitorado,
    ResultadoDaColeta,
    VersaoDaCaptura,
)
from cmj.transferegov.services.s_abrangencia import ServicoDeAbrangencia
from cmj.transferegov.services.s_coleta import PedidoDaColeta
from cmj.transferegov.tests.conftest import (
    JATAI,
    MINEIROS,
    MINEIROS_DO_TIETE,
    RIO_VERDE,
)
from cmj.transferegov.tests.dubles import RespostaFalsa

pytestmark = pytest.mark.django_db

Situacao = ResultadoDaColeta.Situacao
Resultado = ExecucaoDaColeta.Resultado


def resultado_de(relato, modulo, ibge=JATAI):
    (achado,) = [
        r for r in relato.resultados if r.modulo == modulo and r.municipio.ibge == ibge
    ]
    return achado


def capturas(fonte, ibge=JATAI):
    return Captura.objects.filter(fonte=fonte, municipio_id=ibge)


@pytest.fixture
def jatai(cenario):
    return cenario.municipio_completo(JATAI, "Jataí", "GO", sigla="UFJ")


@pytest.mark.spec("TGV-COL-030")
def test_le_as_fontes_principais_de_cada_municipio_da_abrangencia(montador, jatai):
    relato = montador.montar().executar(PedidoDaColeta())

    assert relato.situacao == Resultado.CONCLUIDA
    assert set(Captura.objects.values_list("fonte", flat=True)) == {
        "discricionarias/propostas",
        "discricionarias/propostas-canceladas",
        "parcerias/proposta",
        "fundoafundo/planos-acao",
        "especiais/beneficiarios-especiais",
        "especiais/planos-acao-especiais",
        "ted/planos-acao",
    }
    assert set(Captura.objects.values_list("municipio_id", flat=True)) == {JATAI}


@pytest.mark.spec("TGV-COL-025")
def test_toda_leitura_de_pagina_vem_depois_da_sonda_da_consulta(montador, cenario, api):
    cenario.propostas(JATAI, quantidade=3)

    montador.montar().executar(PedidoDaColeta(modulo="discricionarias"))

    chamadas = api.chamadas_a("discricionarias/propostas")
    assert chamadas[0].sonda and chamadas[0].params["pagina"] == 1
    assert [c.params["tamanho_da_pagina"] for c in chamadas[1:]] == [200]
    assert capturas("discricionarias/propostas").count() == 3


@pytest.mark.spec("TGV-COL-023", "TGV-COL-104")
def test_consulta_acima_do_teto_nao_e_baixada_nem_aplicada(
    montador, cenario, api, configuracao
):
    cenario.propostas(JATAI, quantidade=3)
    config = ConfiguracaoDaColeta(
        abrangencia_inicial=configuracao.abrangencia_inicial,
        teto_de_registros_por_consulta=2,
    )

    relato = montador.montar(config).executar(PedidoDaColeta(modulo="discricionarias"))

    unidade = resultado_de(relato, "discricionarias")
    assert unidade.situacao == Situacao.TETO_EXCEDIDO
    assert "acima do teto de 2" in unidade.mensagem
    assert api.chamadas_a("discricionarias/propostas", sondas=False) == []
    assert not Captura.objects.exists()
    assert relato.situacao == Resultado.CONCLUIDA_COM_FALHAS


@pytest.mark.spec("TGV-COL-026", "TGV-COL-104")
def test_orcamento_para_a_execucao_antes_de_baixar_o_que_nao_cabe(
    montador, jatai, api, configuracao
):
    config = ConfiguracaoDaColeta(
        abrangencia_inicial=configuracao.abrangencia_inicial, teto_de_chamadas=6
    )

    relato = montador.montar(config).executar(PedidoDaColeta())

    assert relato.situacao == Resultado.ORCAMENTO_EXCEDIDO
    assert len(api.chamadas) <= 6
    situacoes = [r.situacao for r in relato.resultados]
    assert Situacao.ORCAMENTO_EXCEDIDO in situacoes
    depois = situacoes[situacoes.index(Situacao.ORCAMENTO_EXCEDIDO) :]
    assert set(depois) == {Situacao.ORCAMENTO_EXCEDIDO}
    assert ExecucaoDaColeta.objects.get().resultado == Resultado.ORCAMENTO_EXCEDIDO


@pytest.mark.spec("TGV-COL-027", "TGV-COL-031")
def test_planos_das_especiais_vem_dos_beneficiarios_conferidos(montador, cenario, api):
    beneficiario, planos = cenario.especiais("Jataí", "GO", planos=2)
    # o filtro por nome funciona como "contém": este volta, não confere, e os planos
    # dele não são pedidos
    cenario.especiais(
        "Jataí", "GO", planos=1, nome_do_beneficiario="CONSORCIO DE SAUDE DE JATAI"
    )

    relato = montador.montar().executar(PedidoDaColeta(modulo="especiais"))

    pedidos = {
        c.params["id_beneficiario"]
        for c in api.chamadas_a("especiais/planos-acao-especiais")
    }
    assert pedidos == {str(beneficiario["id_beneficiario"])}
    assert capturas("especiais/planos-acao-especiais").count() == 2
    assert resultado_de(relato, "especiais").descartados == 1


@pytest.mark.spec("TGV-COL-031")
def test_registro_de_outro_municipio_trazido_pelo_filtro_e_descartado(
    montador, cenario, api
):
    abrangencia = ServicoDeAbrangencia(montador.configuracao)
    abrangencia.monitorar(JATAI, ["UFJ"])
    abrangencia.monitorar(MINEIROS)
    cenario.fundo_a_fundo(MINEIROS, "Mineiros", quantidade=2)
    cenario.fundo_a_fundo(MINEIROS_DO_TIETE, "Mineiros do Tietê")
    cenario.ted("UFJ")
    cenario.ted("UFJF", quantidade=3)

    relato = montador.montar().executar(PedidoDaColeta())

    assert resultado_de(relato, "fundoafundo", MINEIROS).descartados == 1
    assert capturas("fundoafundo/planos-acao", MINEIROS).count() == 2
    assert not Captura.objects.filter(
        conteudo__codigo_ibge_municipio_ente_recebedor_plano_acao=MINEIROS_DO_TIETE
    ).exists()
    assert resultado_de(relato, "ted", JATAI).descartados == 3
    assert set(
        capturas("ted/planos-acao").values_list(
            "conteudo__sigla_unidade_descentralizada", flat=True
        )
    ) == {"UFJ"}


@pytest.mark.spec("TGV-COL-032")
def test_mesma_chave_em_duas_fontes_sao_duas_capturas(montador, cenario):
    (proposta,) = cenario.propostas(JATAI)
    cenario.propostas(
        JATAI,
        fonte="discricionarias/propostas-canceladas",
        id_proposta=proposta["id_proposta"],
    )

    montador.montar().executar(PedidoDaColeta(modulo="discricionarias"))

    assert Captura.objects.filter(chave=str(proposta["id_proposta"])).count() == 2


@pytest.mark.spec("TGV-COL-033", "TGV-COL-102")
def test_campos_de_contato_nao_sao_guardados(montador, cenario):
    cenario.propostas(JATAI)
    cenario.especiais("Jataí", "GO")

    montador.montar().executar(PedidoDaColeta())

    for captura in Captura.objects.all():
        for campo in (
            "email_proponente",
            "telefone_proponente",
            "fax_proponente",
            "email_camara",
        ):
            assert campo not in captura.conteudo
    for versao in VersaoDaCaptura.objects.all():
        assert "email_proponente" not in versao.conteudo


@pytest.mark.spec("TGV-COL-040")
def test_captura_guarda_municipio_conteudo_vistas_e_execucao(montador, cenario):
    (proposta,) = cenario.propostas(JATAI)

    montador.montar().executar(PedidoDaColeta(modulo="discricionarias"))

    captura = Captura.objects.get(fonte="discricionarias/propostas")
    execucao = ExecucaoDaColeta.objects.get()
    assert captura.chave == str(proposta["id_proposta"])
    assert captura.municipio_id == JATAI
    assert captura.modulo == "discricionarias"
    assert captura.conteudo["objeto_proposta"] == proposta["objeto_proposta"]
    assert captura.vista_primeiro_em == captura.vista_por_ultimo_em
    assert captura.execucao_id == execucao.pk
    assert captura.ausente_desde is None
    with pytest.raises(IntegrityError), transaction.atomic():
        Captura.objects.bulk_create(
            [
                Captura(
                    fonte=captura.fonte,
                    modulo=captura.modulo,
                    chave=captura.chave,
                    municipio_id=JATAI,
                    conteudo={},
                    hash="x",
                    vista_primeiro_em=timezone.now(),
                    vista_por_ultimo_em=timezone.now(),
                )
            ]
        )


@pytest.mark.spec("TGV-COL-041", "TGV-COL-042")
def test_versao_so_quando_o_conteudo_muda_sem_contar_campo_descartado(
    montador, cenario, api
):
    (proposta,) = cenario.propostas(JATAI)
    servico = montador.montar()
    servico.executar(PedidoDaColeta(modulo="discricionarias"))
    captura = Captura.objects.get(fonte="discricionarias/propostas")
    primeira = captura.versoes.get()

    proposta["email_proponente"] = "outro@exemplo.invalid"
    servico.executar(PedidoDaColeta(modulo="discricionarias", forcar=True))
    assert captura.versoes.count() == 1

    proposta["objeto_proposta"] = "Objeto alterado"
    servico.executar(PedidoDaColeta(modulo="discricionarias", forcar=True))

    captura.refresh_from_db()
    assert captura.versoes.count() == 2
    assert captura.conteudo["objeto_proposta"] == "Objeto alterado"
    primeira.refresh_from_db()
    assert primeira.conteudo["objeto_proposta"] != "Objeto alterado"
    sem_descartados = {
        k: v
        for k, v in proposta.items()
        if k not in ("email_proponente", "telefone_proponente", "fax_proponente")
    }
    esperado = hashlib.sha256(
        json.dumps(
            sem_descartados, sort_keys=True, ensure_ascii=False, separators=(",", ":")
        ).encode("utf-8")
    ).hexdigest()
    assert captura.hash == esperado


@pytest.mark.spec("TGV-COL-043", "TGV-COL-052")
def test_ausente_e_marcado_sem_apagar_e_volta_quando_reaparece(montador, cenario, api):
    registros = cenario.propostas(JATAI, quantidade=3)
    servico = montador.montar()
    servico.executar(PedidoDaColeta(modulo="discricionarias"))

    sumido = registros[0]
    api.fontes["discricionarias/propostas"].remove(sumido)
    servico.executar(PedidoDaColeta(modulo="discricionarias", forcar=True))

    captura = Captura.objects.get(chave=str(sumido["id_proposta"]))
    assert captura.ausente_desde is not None
    assert capturas("discricionarias/propostas").count() == 3

    sumido["objeto_proposta"] = "Voltou mudado"
    api.com("discricionarias/propostas", sumido)
    servico.executar(PedidoDaColeta(modulo="discricionarias", forcar=True))

    captura.refresh_from_db()
    assert captura.ausente_desde is None
    assert captura.versoes.count() == 2


@pytest.mark.spec("TGV-COL-044")
def test_chave_de_outro_municipio_conta_como_repetida_sem_mudar_a_captura(
    montador, cenario
):
    abrangencia = ServicoDeAbrangencia(montador.configuracao)
    abrangencia.monitorar(JATAI, ["UFJ"])
    abrangencia.monitorar(RIO_VERDE, ["UFJ"])
    (plano,) = cenario.ted("UFJ")

    relato = montador.montar().executar(PedidoDaColeta(modulo="ted"))

    captura = Captura.objects.get(fonte="ted/planos-acao")
    assert captura.municipio_id == JATAI
    assert resultado_de(relato, "ted", RIO_VERDE).repetidos == 1
    assert resultado_de(relato, "ted", RIO_VERDE).novos == 0


@pytest.mark.spec("TGV-COL-050")
def test_unidade_com_falha_nao_aplica_nada(montador, cenario, api):
    cenario.propostas(JATAI, quantidade=2)
    cenario.propostas(JATAI, fonte="discricionarias/propostas-canceladas")
    api.responder_antes("discricionarias/propostas-canceladas", 200, 500, 500, 500)

    relato = montador.montar().executar(PedidoDaColeta(modulo="discricionarias"))

    unidade = resultado_de(relato, "discricionarias")
    assert unidade.situacao == Situacao.FALHOU
    assert not Captura.objects.exists()


@pytest.mark.spec("TGV-COL-051")
def test_falha_de_uma_unidade_nao_impede_as_outras(montador, jatai, api):
    api.responder_antes("parcerias/proposta", 404)

    relato = montador.montar().executar(PedidoDaColeta())

    assert resultado_de(relato, "parcerias").situacao == Situacao.FALHOU
    assert resultado_de(relato, "discricionarias").situacao == Situacao.COLETADA
    assert resultado_de(relato, "ted").situacao == Situacao.COLETADA
    assert not capturas("parcerias/proposta").exists()
    assert capturas("ted/planos-acao").exists()
    assert relato.situacao == Resultado.CONCLUIDA_COM_FALHAS
    assert ResultadoDaColeta.objects.count() == 5


@pytest.mark.spec("TGV-COL-053")
def test_leitura_vazia_nao_marca_ausencia(montador, cenario, api):
    cenario.propostas(JATAI, quantidade=3)
    servico = montador.montar()
    servico.executar(PedidoDaColeta(modulo="discricionarias"))

    api.fontes["discricionarias/propostas"].clear()
    relato = servico.executar(PedidoDaColeta(modulo="discricionarias", forcar=True))

    assert (
        not capturas("discricionarias/propostas")
        .filter(ausente_desde__isnull=False)
        .exists()
    )
    assert "leitura vazia" in resultado_de(relato, "discricionarias").mensagem


@pytest.mark.spec("TGV-COL-053")
def test_ausencias_acima_do_limite_sao_retidas_e_o_resto_aplicado(
    montador, cenario, api
):
    registros = cenario.propostas(JATAI, quantidade=13)
    servico = montador.montar()
    servico.executar(PedidoDaColeta(modulo="discricionarias"))

    # 11 somem: o limite é o maior entre 5% de 13 (0) e 10
    for registro in registros[:11]:
        api.fontes["discricionarias/propostas"].remove(registro)
    (nova,) = cenario.propostas(JATAI)
    relato = servico.executar(PedidoDaColeta(modulo="discricionarias", forcar=True))

    unidade = resultado_de(relato, "discricionarias")
    assert unidade.situacao == Situacao.AUSENCIA_RETIDA
    assert unidade.ausentes == 0
    assert not Captura.objects.filter(ausente_desde__isnull=False).exists()
    assert Captura.objects.filter(chave=str(nova["id_proposta"])).exists()
    assert relato.situacao == Resultado.CONCLUIDA

    relato = servico.executar(
        PedidoDaColeta(
            modulo="discricionarias", forcar=True, ausencias_acima_do_limite=True
        )
    )
    assert resultado_de(relato, "discricionarias").ausentes == 11
    assert Captura.objects.filter(ausente_desde__isnull=False).count() == 11


@pytest.mark.spec("TGV-COL-054", "TGV-COL-107")
def test_coleta_grava_sem_sinais_globais_nem_auditoria(montador, jatai):
    ServicoDeAbrangencia(montador.configuracao).semear_se_vazia()
    auditoria_antes = AuditLog.objects.count()
    senders = []

    def espiao(sender, **kwargs):
        senders.append(sender)

    post_save.connect(espiao, weak=False)
    post_delete.connect(espiao, weak=False)
    try:
        montador.montar().executar(PedidoDaColeta())
    finally:
        post_save.disconnect(espiao)
        post_delete.disconnect(espiao)

    assert Captura.objects.exists()
    assert not [s for s in senders if s._meta.app_label == "transferegov"]
    assert AuditLog.objects.count() == auditoria_antes


@pytest.mark.spec("TGV-COL-060", "TGV-COL-061")
def test_execucao_e_resultados_ficam_registrados(montador, jatai, api):
    relato = montador.montar().executar(PedidoDaColeta())

    execucao = ExecucaoDaColeta.objects.get()
    assert execucao.pedida_por == ExecucaoDaColeta.PedidaPor.COMMAND
    assert execucao.resultado == Resultado.CONCLUIDA
    assert execucao.fim >= execucao.inicio
    assert execucao.chamadas == len(api.chamadas) == relato.chamadas
    discricionarias = execucao.resultados.get(modulo="discricionarias")
    assert discricionarias.municipio_id == JATAI
    assert discricionarias.situacao == Situacao.COLETADA
    assert discricionarias.data_da_fonte == api.datas["discricionarias"]
    # propostas, canceladas e os lotes do instrumento, das metas, das emendas e das
    # justificativas, que voltam vazios (TGV-INS-002, TGV-MET-001, TGV-EME-001,
    # TGV-JUS-001); sem meta, as etapas não têm consulta; e os programas abertos, uma
    # consulta por ano, só com a sonda (docs/specs/transferegov/programas-abertos.md,
    # TGV-PAB-003)
    assert discricionarias.consultas == 9
    assert discricionarias.paginas == 2
    assert discricionarias.chamadas == 11
    assert discricionarias.lidos == discricionarias.novos == 2
    assert execucao.resultados.count() == 5


@pytest.mark.spec("TGV-COL-062")
def test_unidade_sem_carga_nova_na_fonte_nao_e_lida(montador, jatai, api):
    servico = montador.montar()
    servico.executar(PedidoDaColeta())
    api.chamadas.clear()

    relato = servico.executar(PedidoDaColeta())

    assert {r.situacao for r in relato.resultados} == {Situacao.SEM_CARGA_NOVA}
    assert {c.caminho.split("/")[1] for c in api.chamadas} == {"data-atualizacao"}

    api.datas["ted"] = "2026-12-04T06:00:00"
    relato = servico.executar(PedidoDaColeta())
    assert resultado_de(relato, "ted").situacao == Situacao.COLETADA
    assert resultado_de(relato, "parcerias").situacao == Situacao.SEM_CARGA_NOVA

    relato = servico.executar(PedidoDaColeta(forcar=True))
    assert {r.situacao for r in relato.resultados} == {Situacao.COLETADA}


@pytest.mark.spec("TGV-COL-064")
def test_execucao_antiga_em_que_nada_foi_lido_e_apagada(municipios):
    antes = timezone.now() - timedelta(days=8)
    velho = DiarioDaExecucao(7, agora=lambda: antes)
    diario = DiarioDaExecucao(7)
    municipio = ServicoDeAbrangencia.valor(
        MunicipioMonitorado(municipio_id=JATAI, unidades_ted=[])
    )

    nada = velho.abrir("task")
    velho.registrar(nada, ResultadoDaUnidade("ted", municipio, Situacao.SEM_CARGA_NOVA))
    velho.fechar(nada, Resultado.CONCLUIDA, 5)
    lida = velho.abrir("task")
    velho.registrar(lida, ResultadoDaUnidade("ted", municipio, Situacao.COLETADA))
    velho.fechar(lida, Resultado.CONCLUIDA, 9)
    recente = velho.abrir("task")
    velho.fechar(recente, Resultado.CONCLUIDA, 5)

    assert diario.limpar() == 1
    assert set(ExecucaoDaColeta.objects.values_list("pk", flat=True)) == {
        lida.pk,
        recente.pk,
    }
    assert not ResultadoDaColeta.objects.filter(execucao_id=nada.pk).exists()


@pytest.mark.spec("TGV-COL-017")
def test_primeira_execucao_grava_a_abrangencia_inicial(montador, cenario):
    cenario.ted("UFJ")

    montador.montar().executar(PedidoDaColeta(modulo="ted"))

    registro = MunicipioMonitorado.objects.get()
    assert registro.municipio_id == JATAI
    assert registro.unidades_ted == ["UFJ"]
    assert capturas("ted/planos-acao").count() == 1
