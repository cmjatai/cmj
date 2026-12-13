"""Testes da spec docs/specs/loa/edicao-agrupamento.md."""

import re
from decimal import Decimal
from unittest import mock

import pytest
from django.contrib.messages import get_messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.urls import reverse
from model_mommy import mommy

from cmj.loa.models import (
    Agrupamento,
    AgrupamentoEmendaLoa,
    AgrupamentoRegistroContabil,
    Despesa,
    EmendaLoa,
    EmendaLoaRegistroContabil,
    UnidadeOrcamentaria,
)
from cmj.loa.models.m_agrupamento import FinalidadeManualRemovida
from cmj.loa.tests.conftest import recarregar
from cmj.utils.genia.loa_agrupamento import IAEmentaEmendaColetivaError

pytestmark = pytest.mark.django_db

P = EmendaLoa.PROPOSTA  # 10
EC = EmendaLoa.EDICAO_CONTABIL  # 15
LC = EmendaLoa.LIBERACAO_CONTABIL  # 17


@pytest.fixture
def agrupamento_liberavel(agrupamento, loa):
    """Agrupamento com registros contábeis que somam zero."""
    for percentual in (Decimal("-100.00"), Decimal("100.00")):
        AgrupamentoRegistroContabil.objects.create(
            agrupamento=agrupamento,
            despesa=mommy.make(Despesa, loa=loa),
            percentual=percentual,
        )
    return agrupamento


@pytest.fixture(autouse=True)
def _sem_artigos():
    """Os artigos da emenda consultam a view SQL loa_despesa_consulta, ausente nos testes."""
    with mock.patch.object(
        EmendaLoa, "artigos", new_callable=mock.PropertyMock, return_value=[]
    ):
        yield


def liberar(client, agrupamento):
    return client.post(
        f"/loa/agrupamento/{agrupamento.pk}/edit",
        {"nome": agrupamento.nome, "tipo": agrupamento.tipo, "ano_loa": "x"},
    )


@pytest.mark.spec("LOA-AGR-082")
def test_liberacao_bloqueada_com_emenda_devolvida(
    client, editor_contabil, make_emenda, agrupamento_liberavel
):
    ok = make_emenda(fase=EC)
    devolvida = make_emenda(fase=EC)
    for el in (ok, devolvida):
        AgrupamentoEmendaLoa.objects.create(
            agrupamento=agrupamento_liberavel, emendaloa=el
        )
    EmendaLoa.objects.filter(pk=devolvida.pk).update(fase=P)

    client.force_login(editor_contabil)
    r = liberar(client, agrupamento_liberavel)

    assert r.status_code == 200
    assert "emendas devolvidas para correção" in r.content.decode()
    assert recarregar(ok).fase == EC
    assert recarregar(devolvida).fase == P


@pytest.mark.spec("LOA-AGR-082")
def test_liberacao_bloqueada_com_coletiva_devolvida(
    client, editor_contabil, make_emenda, agrupamento_liberavel
):
    coletiva = make_emenda(fase=P)
    coletiva.agrupamento_de_origem = agrupamento_liberavel
    coletiva.save()

    client.force_login(editor_contabil)
    r = liberar(client, agrupamento_liberavel)

    assert r.status_code == 200
    assert "emendas devolvidas para correção" in r.content.decode()
    assert recarregar(coletiva).fase == P


@pytest.mark.spec("LOA-AGR-081")
def test_liberacao_sem_devolvidas_leva_para_17(
    client, editor_contabil, make_emenda, agrupamento_liberavel
):
    el = make_emenda(fase=EC)
    AgrupamentoEmendaLoa.objects.create(agrupamento=agrupamento_liberavel, emendaloa=el)

    client.force_login(editor_contabil)
    r = liberar(client, agrupamento_liberavel)

    assert r.status_code == 302
    assert recarregar(el).fase == LC


def mensagens(response):
    return [(m.level_tag, str(m)) for m in get_messages(response.wsgi_request)]


@pytest.mark.spec("LOA-AGR-083")
def test_liberacao_sem_gerar_coletivas_libera_e_informa(
    client, editor_contabil, make_emenda, agrupamento_liberavel
):
    juntaveis = [make_emenda(fase=EC, permite_juncao_coletiva=True) for _ in range(2)]
    for el in juntaveis:
        AgrupamentoEmendaLoa.objects.create(
            agrupamento=agrupamento_liberavel, emendaloa=el
        )

    client.force_login(editor_contabil)
    r = liberar(client, agrupamento_liberavel)

    assert r.status_code == 302
    assert all(recarregar(el).fase == LC for el in juntaveis)
    assert not agrupamento_liberavel.emendas_coletivas_geradas.exists()
    assert (
        "info",
        "2 emenda(s) que permitem junção em emenda coletiva foram liberadas "
        "individualmente, sem junção.",
    ) in mensagens(r)


@pytest.mark.spec("LOA-AGR-083")
def test_liberacao_nao_informa_quando_nao_ha_conjunto_para_juntar(
    client, editor_contabil, make_emenda, agrupamento_liberavel
):
    sozinha = make_emenda(fase=EC, permite_juncao_coletiva=True)
    sem_juncao = make_emenda(fase=EC, permite_juncao_coletiva=False)
    for el in (sozinha, sem_juncao):
        AgrupamentoEmendaLoa.objects.create(
            agrupamento=agrupamento_liberavel, emendaloa=el
        )

    client.force_login(editor_contabil)
    r = liberar(client, agrupamento_liberavel)

    assert r.status_code == 302
    assert recarregar(sozinha).fase == LC
    assert not [m for m in mensagens(r) if m[0] == "info"]


# ------------------------------------------------- finalidade digitada (D3)

# lido no import, antes do mock autouse do conftest
UPDATE_FINALIDADE_ORIGINAL = Agrupamento.update_finalidade_com_ia
GERAR = "cmj.loa.models.m_agrupamento.IAEmentaEmendaColetiva.gerar_finalidade_global"


@pytest.fixture
def ia_real():
    """Desfaz o mock de update_finalidade_com_ia do conftest."""
    with mock.patch.object(
        Agrupamento, "update_finalidade_com_ia", UPDATE_FINALIDADE_ORIGINAL
    ):
        yield


@pytest.fixture
def com_emenda(agrupamento, make_emenda):
    el = make_emenda(fase=EC)
    AgrupamentoEmendaLoa.objects.create(agrupamento=agrupamento, emendaloa=el)
    return agrupamento


def digitar(client, agrupamento, texto):
    return client.patch(
        f"/api/loa/agrupamento/{agrupamento.pk}/", {"finalidade": texto}, format="json"
    )


def incluir(client, agrupamento, emenda):
    return client.post(
        "/api/loa/agrupamentoemendaloa/",
        {"agrupamento": agrupamento.pk, "emendaloa": emenda.pk},
        format="json",
    )


@pytest.mark.spec("LOA-AGR-053")
def test_autosave_marca_finalidade_digitada_e_vazia_volta_ao_automatico(
    api, editor_contabil, agrupamento
):
    client = api(editor_contabil)

    digitar(client, agrupamento, "Digitada")
    agrupamento.refresh_from_db()
    assert (agrupamento.finalidade, agrupamento.finalidade_manual) == ("Digitada", True)

    digitar(client, agrupamento, "  ")
    agrupamento.refresh_from_db()
    assert agrupamento.finalidade_manual is False


@pytest.mark.spec("LOA-AGR-053")
def test_autosave_de_outro_campo_nao_marca_finalidade(
    api, editor_contabil, agrupamento
):
    api(editor_contabil).patch(
        f"/api/loa/agrupamento/{agrupamento.pk}/", {"nome": "Outro"}, format="json"
    )

    agrupamento.refresh_from_db()
    assert agrupamento.finalidade_manual is False


@pytest.mark.spec("LOA-AGR-053")
def test_inclusao_mantem_finalidade_digitada_sem_chamar_ia(
    ia_real, api, editor_contabil, com_emenda, make_emenda
):
    client = api(editor_contabil)
    digitar(client, com_emenda, "Digitada")

    with mock.patch(GERAR) as gerar:
        r = incluir(client, com_emenda, make_emenda(fase=EC))

    assert r.status_code == 201
    assert not gerar.called
    assert (r.data["agrupamento_finalidade"], r.data["aviso_finalidade"]) == (
        "Digitada",
        "",
    )


@pytest.mark.spec("LOA-AGR-053")
def test_inclusao_com_unidade_diferente_apaga_digitada_e_avisa(
    ia_real, api, editor_contabil, com_emenda, make_emenda, loa
):
    client = api(editor_contabil)
    digitar(client, com_emenda, "Digitada")
    outra_unidade = mommy.make(UnidadeOrcamentaria, loa=loa, codigo="02")

    r = incluir(client, com_emenda, make_emenda(fase=EC, unidade=outra_unidade))

    assert r.status_code == 201
    assert r.data["agrupamento_finalidade"] == ""
    assert r.data["aviso_finalidade"] == FinalidadeManualRemovida.MENSAGEM
    com_emenda.refresh_from_db()
    assert com_emenda.finalidade_manual is False


@pytest.mark.spec("LOA-AGR-053")
def test_inclusao_com_unidade_diferente_sem_digitada_nao_avisa(
    ia_real, api, editor_contabil, com_emenda, make_emenda, loa
):
    outra_unidade = mommy.make(UnidadeOrcamentaria, loa=loa, codigo="02")

    r = incluir(
        api(editor_contabil),
        com_emenda,
        make_emenda(fase=EC, unidade=outra_unidade),
    )

    assert r.data["agrupamento_finalidade"] == ""
    assert r.data["aviso_finalidade"] == ""


@pytest.mark.spec("LOA-AGR-053")
def test_ctrl_clique_substitui_digitada(ia_real, api, editor_contabil, com_emenda):
    client = api(editor_contabil)
    digitar(client, com_emenda, "Digitada")

    with mock.patch(GERAR, return_value="gerada"):
        r = client.patch(
            f"/api/loa/agrupamento/{com_emenda.pk}/generate_finalidade_global/"
        )

    assert r.json() == {"finalidade_global": "gerada"}
    com_emenda.refresh_from_db()
    assert (com_emenda.finalidade, com_emenda.finalidade_manual) == ("gerada", False)


@pytest.mark.spec("LOA-AGR-053")
def test_falha_da_ia_no_ctrl_clique_mantem_digitada(
    ia_real, api, editor_contabil, com_emenda
):
    client = api(editor_contabil)
    digitar(client, com_emenda, "Digitada")

    with mock.patch(GERAR, side_effect=IAEmentaEmendaColetivaError()):
        r = client.patch(
            f"/api/loa/agrupamento/{com_emenda.pk}/generate_finalidade_global/"
        )

    assert r.status_code == 400
    com_emenda.refresh_from_db()
    assert (com_emenda.finalidade, com_emenda.finalidade_manual) == ("Digitada", True)


# ------------------------------------------------- prévia exige permissão (D5)


def pdf_vazio(*args, **kwargs):
    import pymupdf

    doc = pymupdf.Document()
    doc.new_page()
    return doc.tobytes()


def get_previa(client, agrupamento):
    with mock.patch("cmj.api.loa.views.agrupamento.make_pdf", pdf_vazio):
        return client.get(f"/api/loa/agrupamento/{agrupamento.pk}/view/?model=1")


@pytest.fixture
def sem_finalidade(agrupamento, make_emenda):
    """Sem finalidade, a prévia pediria a finalidade automática à I.A."""
    agrupamento.finalidade = ""
    agrupamento.save()
    for _ in range(2):
        el = make_emenda(fase=EC, permite_juncao_coletiva=True)
        AgrupamentoEmendaLoa.objects.create(agrupamento=agrupamento, emendaloa=el)
    return agrupamento


@pytest.mark.spec("LOA-AGR-003")
@pytest.mark.parametrize("perfil", ["anonimo", "autor"])
def test_previa_recusa_quem_nao_edita_e_nao_chama_ia(
    request, client, perfil, sem_finalidade
):
    if perfil != "anonimo":
        client.force_login(request.getfixturevalue(perfil))

    with mock.patch(GERAR) as gerar:
        r = get_previa(client, sem_finalidade)

    assert r.status_code in (401, 403)
    assert not gerar.called


@pytest.mark.spec("LOA-AGR-003")
def test_previa_liberada_para_editor_contabil(client, editor_contabil, sem_finalidade):
    client.force_login(editor_contabil)

    with mock.patch(GERAR, return_value="gerada") as gerar:
        r = get_previa(client, sem_finalidade)

    assert r.status_code == 200
    assert r["Content-Type"] == "application/pdf"
    assert gerar.called


@pytest.mark.spec("LOA-AGR-002")
def test_detalhe_do_agrupamento_na_api_continua_publico(client, agrupamento):
    assert client.get(f"/api/loa/agrupamento/{agrupamento.pk}/").status_code == 200


# ------------------------------------- registros contábeis da emenda agrupada (D6)


@pytest.fixture
def agrupada(agrupamento_liberavel, make_emenda, parlamentar):
    """Emenda de R$ 1.000,00 num agrupamento com dedução e inserção de 100%.

    O parlamentar sustenta o valor: o sync() da emenda o recalcula pela soma deles.
    """
    el = make_emenda(fase=EC, parlamentar=parlamentar)
    AgrupamentoEmendaLoa.objects.create(agrupamento=agrupamento_liberavel, emendaloa=el)
    return el


def registros(emenda):
    return sorted(
        (r.despesa_id, r.valor)
        for r in EmendaLoaRegistroContabil.objects.filter(emendaloa=emenda)
    )


@pytest.mark.spec("LOA-AGR-046")
def test_remocao_mantem_registros_do_agrupamento_na_emenda(
    api, editor_contabil, agrupada, agrupamento_liberavel
):
    antes = registros(agrupada)
    assert [v for _, v in antes] == [Decimal("-1000.00"), Decimal("1000.00")]

    r = api(editor_contabil).post(
        "/api/loa/agrupamentoemendaloa/delete/",
        {"agrupamento": agrupamento_liberavel.pk, "emendaloa": agrupada.pk},
        format="json",
    )

    assert r.status_code == 200
    assert not AgrupamentoEmendaLoa.objects.filter(emendaloa=agrupada).exists()
    assert registros(agrupada) == antes


@pytest.mark.spec("LOA-AGR-045")
def test_emenda_agrupada_nao_exclui_registro_pela_emenda(
    api, editor_contabil, agrupada, agrupamento_liberavel
):
    registro = EmendaLoaRegistroContabil.objects.filter(emendaloa=agrupada).first()
    antes = registros(agrupada)

    r = api(editor_contabil).delete(
        f"/api/loa/emendaloaregistrocontabil/{registro.pk}/"
    )

    assert r.status_code == 400
    assert 'agrupamento "Agrupamento"' in str(r.data)
    assert registros(agrupada) == antes
    assert AgrupamentoEmendaLoa.objects.filter(emendaloa=agrupada).exists()


@pytest.mark.spec("LOA-AGR-045")
def test_emenda_agrupada_nao_inclui_registro_pela_emenda(
    api, editor_contabil, agrupada, loa
):
    despesa = mommy.make(Despesa, loa=loa)
    antes = registros(agrupada)

    r = api(editor_contabil).post(
        "/api/loa/emendaloaregistrocontabil/create_for_emendaloa_update/",
        {"emendaloa": agrupada.pk, "despesa": despesa.pk, "valor": "10,00"},
        format="json",
    )

    assert r.status_code == 400
    assert 'agrupamento "Agrupamento"' in str(r.data), r.data
    assert registros(agrupada) == antes


@pytest.mark.spec("LOA-AGR-045")
def test_emenda_agrupada_nao_altera_registro_pela_emenda(
    api, editor_contabil, agrupada
):
    registro = EmendaLoaRegistroContabil.objects.filter(emendaloa=agrupada).first()
    antes = registros(agrupada)

    r = api(editor_contabil).patch(
        f"/api/loa/emendaloaregistrocontabil/{registro.pk}/",
        {"valor": "1,00"},
        format="json",
    )

    assert r.status_code == 400
    assert 'agrupamento "Agrupamento"' in str(r.data), r.data
    assert registros(agrupada) == antes


@pytest.mark.spec("LOA-AGR-047")
def test_excluir_registro_da_emenda_nao_a_tira_do_agrupamento(agrupada):
    registro = EmendaLoaRegistroContabil.objects.filter(emendaloa=agrupada).first()

    registro.delete()

    assert AgrupamentoEmendaLoa.objects.filter(emendaloa=agrupada).exists()


# ------------------------------------------------------- erro do autosave (D4)


@pytest.mark.spec("LOA-AGR-064")
def test_autosave_com_nome_vazio_responde_400_e_nao_grava(
    api, editor_contabil, agrupamento
):
    r = api(editor_contabil).patch(
        f"/api/loa/agrupamento/{agrupamento.pk}/", {"nome": ""}, format="json"
    )

    assert r.status_code == 400
    assert "nome" in r.data
    agrupamento.refresh_from_db()
    assert agrupamento.nome == "Agrupamento"


# --------------------------------------------- criação reaproveita o vazio (D7)


def abrir_criacao(client, loa):
    return client.get(f"/loa/{loa.pk}/agrupamento/create")


def agrupamento_aberto(response):
    return Agrupamento.objects.get(pk=int(response.url.split("/")[-2]))


@pytest.mark.spec("LOA-AGR-012")
def test_reabrir_criacao_reaproveita_agrupamento_vazio(client, editor_contabil, loa):
    client.force_login(editor_contabil)

    primeiro = agrupamento_aberto(abrir_criacao(client, loa))
    segundo = agrupamento_aberto(abrir_criacao(client, loa))

    assert primeiro == segundo
    assert primeiro.nome == "Novo Agrupamento"
    assert Agrupamento.objects.filter(loa=loa).count() == 1


@pytest.mark.spec("LOA-AGR-012")
@pytest.mark.parametrize("ocupacao", ["finalidade", "emenda", "registro", "nome"])
def test_criacao_cria_outro_quando_o_ultimo_nao_esta_vazio(
    client, editor_contabil, loa, make_emenda, ocupacao
):
    client.force_login(editor_contabil)
    primeiro = agrupamento_aberto(abrir_criacao(client, loa))

    if ocupacao == "finalidade":
        primeiro.finalidade = "Digitada"
        primeiro.save()
    elif ocupacao == "emenda":
        AgrupamentoEmendaLoa.objects.create(
            agrupamento=primeiro, emendaloa=make_emenda(fase=EC)
        )
    elif ocupacao == "registro":
        AgrupamentoRegistroContabil.objects.create(
            agrupamento=primeiro,
            despesa=mommy.make(Despesa, loa=loa),
            percentual=Decimal("100.00"),
        )
    else:
        primeiro.nome = "Novo Agrupamento Saúde"
        primeiro.save()

    segundo = agrupamento_aberto(abrir_criacao(client, loa))

    assert segundo != primeiro
    assert segundo.nome == "Novo Agrupamento 1"


# ------------------------------------- cancelar coletivas devolve à edição (072)


@pytest.fixture
def cancelavel(
    agrupamento, make_emenda, parlamentar, parlamentar_b, responsavel_coletivas
):
    """Duas emendas que viram coletiva, uma na 17, uma na 12 e uma na 10."""
    juntas = [
        make_emenda(fase=EC, parlamentar=p, permite_juncao_coletiva=True)
        for p in (parlamentar, parlamentar_b)
    ]
    na_17 = make_emenda(fase=LC, parlamentar=parlamentar)
    na_12 = make_emenda(fase=EmendaLoa.PROPOSTA_LIBERADA, parlamentar=parlamentar)
    na_10 = make_emenda(fase=P, parlamentar=parlamentar)
    # pelo ORM a inclusão não muda a fase (quem leva para 15 é a API, LOA-FASE-060)
    for el in (*juntas, na_17, na_12, na_10):
        AgrupamentoEmendaLoa.objects.create(agrupamento=agrupamento, emendaloa=el)
    coletivas = agrupamento.gerar_emendas_coletivas()
    return agrupamento, juntas, na_17, na_12, na_10, coletivas


def cancelar(client, agrupamento):
    return client.post(
        f"/api/loa/agrupamento/{agrupamento.pk}/cancelar_emendas_coletivas/"
    )


@pytest.mark.spec("LOA-AGR-072")
def test_cancelar_exclui_coletivas_e_devolve_menos_10_e_17_para_15(
    api, editor_contabil, cancelavel
):
    agrupamento, juntas, na_17, na_12, na_10, coletivas = cancelavel
    assert len(coletivas) == 1
    assert all(
        recarregar(el).fase == EmendaLoa.TRANSFORMADA_EM_COLETIVA for el in juntas
    )

    r = cancelar(api(editor_contabil), agrupamento)

    assert r.status_code == 200
    assert r.json() == {
        "status": "success",
        "coletivas_excluidas": 1,
        "emendas_devolvidas": 3,
    }
    assert not EmendaLoa.all_objects.filter(pk=coletivas[0].pk).exists()
    for el in (*juntas, na_17):
        el = recarregar(el)
        assert (el.fase, el.emenda_coletiva_id) == (EC, None)
    assert recarregar(na_12).fase == EmendaLoa.PROPOSTA_LIBERADA
    assert recarregar(na_10).fase == P


@pytest.mark.spec("LOA-AGR-072")
def test_cancelar_sem_coletivas_devolve_a_17_para_15(
    api, editor_contabil, agrupamento, make_emenda, parlamentar
):
    el = make_emenda(fase=LC, parlamentar=parlamentar)
    AgrupamentoEmendaLoa.objects.create(agrupamento=agrupamento, emendaloa=el)

    r = cancelar(api(editor_contabil), agrupamento)

    assert r.json()["coletivas_excluidas"] == 0
    assert r.json()["emendas_devolvidas"] == 1
    assert recarregar(el).fase == EC
    historico = recarregar(el).emendaloahistoricofase_set.order_by("-id").first()
    assert (historico.fase, historico.usuario_id) == (EC, editor_contabil.pk)


@pytest.mark.spec("LOA-AGR-072")
@pytest.mark.parametrize("perfil", ["editor_contabil", "operador_loa"])
def test_cancelar_recusa_com_coletiva_em_tramitacao_e_nada_muda(
    request, api, cancelavel, perfil
):
    agrupamento, juntas, na_17, _, _, coletivas = cancelavel
    EmendaLoa.objects.filter(pk=coletivas[0].pk).update(fase=EmendaLoa.EM_TRAMITACAO)

    r = cancelar(api(request.getfixturevalue(perfil)), agrupamento)

    assert r.status_code == 400
    assert "tramitação" in r.json()["error"]
    assert EmendaLoa.all_objects.filter(pk=coletivas[0].pk).exists()
    assert recarregar(na_17).fase == LC
    assert all(
        recarregar(el).fase == EmendaLoa.TRANSFORMADA_EM_COLETIVA for el in juntas
    )


@pytest.mark.spec("LOA-AGR-072")
def test_cancelar_nao_mexe_em_outro_agrupamento(
    api, editor_contabil, cancelavel, loa, make_emenda, parlamentar, parlamentar_b
):
    agrupamento = cancelavel[0]
    outro = mommy.make(Agrupamento, loa=loa, nome="Outro", finalidade="Outra")
    juntas = [
        make_emenda(fase=EC, parlamentar=p, permite_juncao_coletiva=True)
        for p in (parlamentar, parlamentar_b)
    ]
    na_17 = make_emenda(fase=LC, parlamentar=parlamentar)
    for el in (*juntas, na_17):
        AgrupamentoEmendaLoa.objects.create(agrupamento=outro, emendaloa=el)
    coletiva_do_outro = outro.gerar_emendas_coletivas()[0]
    solta_na_17 = make_emenda(fase=LC, parlamentar=parlamentar)

    cancelar(api(editor_contabil), agrupamento)

    assert EmendaLoa.all_objects.filter(pk=coletiva_do_outro.pk).exists()
    assert recarregar(na_17).fase == LC
    assert recarregar(solta_na_17).fase == LC
    assert all(
        recarregar(el).fase == EmendaLoa.TRANSFORMADA_EM_COLETIVA for el in juntas
    )


# ------------------- devolução para correção pela tela (LOA-AGR-091 a 096)

PL = EmendaLoa.PROPOSTA_LIBERADA  # 12


def devolver(client, agrupamento, emenda):
    return client.post(
        f"/api/loa/agrupamento/{agrupamento.pk}/devolver_emenda/",
        {"emendaloa": getattr(emenda, "pk", emenda)},
        format="json",
    )


def ultimo_usuario_do_historico(emenda):
    return emenda.emendaloahistoricofase_set.order_by("-id").first().usuario_id


@pytest.mark.spec("LOA-AGR-091")
@pytest.mark.parametrize("fase", [PL, EC, LC])
def test_devolve_para_a_fase_10_nas_fases_12_15_e_17(
    editor_contabil, agrupamento, make_emenda, fase
):
    el = make_emenda(fase=fase)

    saiu = Agrupamento.service.devolver_emenda(editor_contabil, agrupamento, el)

    assert saiu is False
    el = recarregar(el)
    assert el.fase == P
    assert ultimo_usuario_do_historico(el) == editor_contabil.pk


@pytest.mark.spec("LOA-AGR-091")
@pytest.mark.parametrize(
    "fase", [P, EmendaLoa.EM_TRAMITACAO, EmendaLoa.TRANSFORMADA_EM_COLETIVA]
)
def test_nao_devolve_fora_das_fases_12_15_e_17(
    editor_contabil, agrupamento, make_emenda, fase
):
    el = make_emenda(fase=fase)

    with pytest.raises(ValidationError, match="Só é possível devolver"):
        Agrupamento.service.devolver_emenda(editor_contabil, agrupamento, el)

    assert recarregar(el).fase == fase


@pytest.mark.spec("LOA-AGR-091")
def test_nao_devolve_a_coletiva(editor_contabil, agrupamento, make_emenda):
    coletiva = make_emenda(fase=EC, agrupamento_de_origem=agrupamento)

    with pytest.raises(ValidationError, match="não pode ser devolvida"):
        Agrupamento.service.devolver_emenda(editor_contabil, agrupamento, coletiva)

    assert recarregar(coletiva).fase == EC


@pytest.mark.spec("LOA-AGR-092")
def test_devolvida_sai_do_agrupamento_com_os_registros(
    editor_contabil, agrupada, agrupamento_liberavel
):
    antes = registros(agrupada)
    assert [v for _, v in antes] == [Decimal("-1000.00"), Decimal("1000.00")]

    saiu = Agrupamento.service.devolver_emenda(
        editor_contabil, agrupamento_liberavel, agrupada
    )

    assert saiu is True
    assert not AgrupamentoEmendaLoa.objects.filter(emendaloa=agrupada).exists()
    assert recarregar(agrupada).fase == P
    assert registros(agrupada) == antes


@pytest.mark.spec("LOA-AGR-092")
def test_nao_devolve_emenda_de_outro_agrupamento(
    editor_contabil, agrupamento, loa, make_emenda
):
    outro = mommy.make(Agrupamento, loa=loa, nome="Outro", finalidade="")
    el = make_emenda(fase=EC)
    AgrupamentoEmendaLoa.objects.create(agrupamento=outro, emendaloa=el)

    with pytest.raises(ValidationError, match='está no agrupamento "Outro"'):
        Agrupamento.service.devolver_emenda(editor_contabil, agrupamento, el)

    assert recarregar(el).fase == EC
    assert AgrupamentoEmendaLoa.objects.filter(agrupamento=outro, emendaloa=el).exists()


@pytest.mark.spec("LOA-AGR-094")
def test_rota_devolve_e_responde_a_mensagem_de_sucesso(
    api, editor_contabil, agrupada, agrupamento_liberavel
):
    r = devolver(api(editor_contabil), agrupamento_liberavel, agrupada)

    assert r.status_code == 200, r.content
    assert r.json()["detail"] == "Emenda devolvida para correção com sucesso."
    assert r.json()["saiu_do_agrupamento"] is True
    # LOA-AGR-095, item 2: a resposta não traz dados da emenda
    assert set(r.json()) == {
        "detail",
        "saiu_do_agrupamento",
        "aviso_finalidade",
        "agrupamento_finalidade",
    }
    assert recarregar(agrupada).fase == P


@pytest.mark.spec("LOA-AGR-095")
def test_operador_da_loa_tambem_devolve(api, operador_loa, agrupamento, make_emenda):
    el = make_emenda(fase=EC)

    r = devolver(api(operador_loa), agrupamento, el)

    assert r.status_code == 200, r.content
    assert recarregar(el).fase == P


@pytest.mark.spec("LOA-AGR-095")
@pytest.mark.parametrize("perfil", ["anonimo", "comum", "autor"])
def test_rota_recusa_quem_nao_e_editor(
    request, client, api, django_user_model, agrupamento, make_emenda, perfil
):
    el = make_emenda(fase=EC)
    if perfil == "anonimo":
        cliente = client
    elif perfil == "comum":
        cliente = api(
            django_user_model.objects.create_user(
                email="comum@test.local", password="testpass123!"
            )
        )
    else:
        cliente = api(request.getfixturevalue("autor"))

    r = (
        cliente.post(
            f"/api/loa/agrupamento/{agrupamento.pk}/devolver_emenda/",
            {"emendaloa": el.pk},
            content_type="application/json",
        )
        if perfil == "anonimo"
        else devolver(cliente, agrupamento, el)
    )

    assert r.status_code in (401, 403)
    assert recarregar(el).fase == EC


@pytest.mark.spec("LOA-AGR-095")
def test_servico_revalida_a_permissao(autor, agrupamento, make_emenda):
    el = make_emenda(fase=EC)

    with pytest.raises(PermissionDenied):
        Agrupamento.service.devolver_emenda(autor, agrupamento, el)

    assert recarregar(el).fase == EC


@pytest.mark.spec("LOA-AGR-095")
def test_rota_recusa_emenda_de_outra_loa_ou_inexistente(
    api, editor_contabil, agrupamento, make_emenda, unidade
):
    from cmj.loa.models import Loa

    outra_loa = mommy.make(Loa, ano=agrupamento.loa.ano + 1, publicado=True)
    de_outra_loa = make_emenda(fase=EC, loa=outra_loa)
    cliente = api(editor_contabil)

    r = devolver(cliente, agrupamento, de_outra_loa)
    assert r.status_code == 400
    assert "não é da LOA deste agrupamento" in r.content.decode()
    assert recarregar(de_outra_loa).fase == EC

    r = devolver(cliente, agrupamento, 999999)
    assert r.status_code == 400
    assert "não encontrada" in r.content.decode()


@pytest.mark.spec("LOA-AGR-096")
def test_busca_mostra_emenda_de_outro_agrupamento_no_fim_com_o_agrupamento(
    api, editor_contabil, loa, make_emenda, parlamentar
):
    outro = mommy.make(Agrupamento, loa=loa, nome="Outro", finalidade="")
    # a de Diversos (99) vinha antes da de Saúde (10), pela ordem "-tipo"
    agrupada_em_outro = make_emenda(fase=EC, parlamentar=parlamentar)
    solta = make_emenda(fase=EC, tipo=EmendaLoa.SAUDE, parlamentar=parlamentar)
    for el in (agrupada_em_outro, solta):
        el.save()  # o search, pelos parlamentares, só é preenchido com eles gravados
    AgrupamentoEmendaLoa.objects.create(agrupamento=outro, emendaloa=agrupada_em_outro)

    r = api(editor_contabil).get(
        f"/api/loa/emendaloa/search/?get_all=true&ano={loa.ano}&q=Parlamentar"
    )

    assert r.status_code == 200, r.content
    ids = [e["id"] for e in r.json()]
    assert ids == [solta.pk, agrupada_em_outro.pk]
    por_id = {e["id"]: e for e in r.json()}
    assert por_id[solta.pk]["agrupamento"] is None
    assert por_id[agrupada_em_outro.pk]["agrupamento"] == {
        "id": outro.pk,
        "nome": "Outro",
        "link_detail_backend": f"/loa/agrupamento/{outro.pk}",
    }


# ------------------------------------------------- dedução padrão só com percentual negativo


@pytest.fixture
def despesa_estruturada(loa):
    """Fábrica de despesas com órgão, unidade, função, subfunção e fonte nos anexos da LOA."""
    from cmj.loa.models import (
        Acao,
        Fonte,
        Funcao,
        Natureza,
        Orgao,
        Programa,
        SubFuncao,
    )

    orgao = mommy.make(Orgao, loa=loa, codigo="02")
    unidade = mommy.make(UnidadeOrcamentaria, loa=loa, orgao=orgao, codigo="03")
    funcao = mommy.make(Funcao, loa=loa, codigo="10")
    subfuncao = mommy.make(SubFuncao, loa=loa, codigo="301")
    fonte = mommy.make(Fonte, loa=loa, codigo="100.000")

    def _make(programa="0001", acao="2.001", natureza="3.3.90.39.00"):
        return Despesa.objects.create(
            loa=loa,
            orgao=orgao,
            unidade=unidade,
            funcao=funcao,
            subfuncao=subfuncao,
            programa=Programa.objects.get_or_create(loa=loa, codigo=programa)[0],
            acao=Acao.objects.get_or_create(loa=loa, codigo=acao)[0],
            natureza=Natureza.objects.get_or_create(loa=loa, codigo=natureza)[0],
            fonte=fonte,
        )

    return _make


def dados_do_registro(agrupamento, despesa, percentual, escolhida=True):
    """Corpo enviado pela tela: a despesa da busca, ou só os dados digitados."""
    return {
        "agrupamento": agrupamento.pk,
        "despesa": despesa.pk if escolhida else "",
        "codigo": (
            f"{despesa.funcao.codigo}.{despesa.subfuncao.codigo}"
            f".{despesa.programa.codigo}.{despesa.acao.codigo}"
        ),
        "orgao": despesa.orgao.codigo,
        "unidade": despesa.unidade.codigo,
        "especificacao": "Especificação",
        "natureza": despesa.natureza.codigo,
        "fonte": despesa.fonte.codigo,
        "percentual": percentual,
    }


def incluir_registro(client, dados):
    # a resposta usa o __str__ da despesa, que lê a view SQL loa_despesa_consulta,
    # ausente nos testes
    with mock.patch.object(Despesa, "__str__", lambda self: f"Despesa {self.pk}"):
        return client.post(
            "/api/loa/agrupamentoregistrocontabil/create_for_agrupamento_update/",
            dados,
            format="json",
        )


@pytest.mark.spec("LOA-AGR-034")
@pytest.mark.parametrize(
    "campo, area",
    [
        ("despesa_default_deducao_saude", "Saúde"),
        ("despesa_default_deducao_educacao", "Educação"),
        ("despesa_default_deducao_diversos", "Diversos"),
    ],
)
def test_deducao_padrao_escolhida_recusa_percentual_positivo(
    api, editor_contabil, agrupamento, loa, despesa_estruturada, campo, area
):
    despesa = despesa_estruturada()
    setattr(loa, campo, despesa)
    loa.save()

    r = incluir_registro(
        api(editor_contabil), dados_do_registro(agrupamento, despesa, "100,00")
    )

    assert r.status_code == 400, r.content
    assert f"dedução padrão de {area}" in str(r.data["percentual"])
    assert not AgrupamentoRegistroContabil.objects.filter(
        agrupamento=agrupamento
    ).exists()


@pytest.mark.spec("LOA-AGR-034")
def test_deducao_padrao_digitada_recusa_percentual_positivo(
    api, editor_contabil, agrupamento, loa, despesa_estruturada
):
    despesa = despesa_estruturada()
    loa.despesa_default_deducao_saude = despesa
    loa.save()
    despesas_antes = Despesa.objects.count()

    r = incluir_registro(
        api(editor_contabil),
        dados_do_registro(agrupamento, despesa, "100,00", escolhida=False),
    )

    assert r.status_code == 400, r.content
    assert "dedução padrão de Saúde" in str(r.data["percentual"])
    assert Despesa.objects.count() == despesas_antes
    assert not AgrupamentoRegistroContabil.objects.filter(
        agrupamento=agrupamento
    ).exists()


@pytest.mark.spec("LOA-AGR-034")
def test_deducao_padrao_aceita_percentual_negativo(
    api, editor_contabil, agrupamento, loa, despesa_estruturada
):
    despesa = despesa_estruturada()
    loa.despesa_default_deducao_saude = despesa
    loa.save()

    r = incluir_registro(
        api(editor_contabil), dados_do_registro(agrupamento, despesa, "-100,00")
    )

    assert r.status_code == 201, r.content
    registro = AgrupamentoRegistroContabil.objects.get(agrupamento=agrupamento)
    assert (registro.despesa_id, registro.percentual) == (
        despesa.pk,
        Decimal("-100.00"),
    )


@pytest.mark.spec("LOA-AGR-034")
def test_outra_despesa_continua_aceitando_percentual_positivo(
    api, editor_contabil, agrupamento, loa, despesa_estruturada
):
    loa.despesa_default_deducao_saude = despesa_estruturada()
    loa.save()
    outra = despesa_estruturada(natureza="4.4.90.52.00")

    r = incluir_registro(
        api(editor_contabil), dados_do_registro(agrupamento, outra, "100,00")
    )

    assert r.status_code == 201, r.content
    registro = AgrupamentoRegistroContabil.objects.get(agrupamento=agrupamento)
    assert (registro.despesa_id, registro.percentual) == (
        outra.pk,
        Decimal("100.00"),
    )


@pytest.mark.spec("LOA-AGR-034")
def test_api_gerada_recusa_criar_deducao_padrao_com_percentual_positivo(
    api, editor_contabil, agrupamento, loa, despesa_estruturada
):
    despesa = despesa_estruturada()
    loa.despesa_default_deducao_educacao = despesa
    loa.save()

    r = api(editor_contabil).post(
        "/api/loa/agrupamentoregistrocontabil/",
        {"agrupamento": agrupamento.pk, "despesa": despesa.pk, "percentual": "50.00"},
        format="json",
    )

    assert r.status_code == 400, r.content
    assert "dedução padrão de Educação" in str(r.data["percentual"])
    assert not AgrupamentoRegistroContabil.objects.filter(
        agrupamento=agrupamento
    ).exists()


@pytest.mark.spec("LOA-AGR-034")
def test_api_gerada_recusa_trocar_para_positivo_o_percentual_da_deducao_padrao(
    api, editor_contabil, agrupamento, loa, despesa_estruturada
):
    despesa = despesa_estruturada()
    loa.despesa_default_deducao_diversos = despesa
    loa.save()
    registro = AgrupamentoRegistroContabil.objects.create(
        agrupamento=agrupamento, despesa=despesa, percentual=Decimal("-100.00")
    )

    r = api(editor_contabil).patch(
        f"/api/loa/agrupamentoregistrocontabil/{registro.pk}/",
        {"percentual": "100.00"},
        format="json",
    )

    assert r.status_code == 400, r.content
    assert "dedução padrão de Diversos" in str(r.data["percentual"])
    registro.refresh_from_db()
    assert registro.percentual == Decimal("-100.00")


@pytest.mark.spec("LOA-AGR-034")
def test_salvar_do_servico_recusa_deducao_padrao_com_percentual_positivo(
    agrupamento, loa, despesa_estruturada
):
    despesa = despesa_estruturada()
    loa.despesa_default_deducao_saude = despesa
    loa.save()
    registro = AgrupamentoRegistroContabil(
        agrupamento=agrupamento, despesa=despesa, percentual=Decimal("100.00")
    )

    with pytest.raises(ValidationError) as erro:
        AgrupamentoRegistroContabil.service.salvar(None, registro, {}, True)

    assert "percentual" in erro.value.message_dict
    assert registro.pk is None


# ------------------------------------------------- chaves da finalidade na prévia


@pytest.fixture
def coletiva_com_entidade(agrupamento, make_emenda):
    """Duas emendas da mesma unidade, entidade e bairro, que formam uma coletiva."""
    from cmj.core.models import Bairro
    from cmj.loa.models import Entidade

    entidade = mommy.make(Entidade, nome_fantasia="Casa Abrigo", cnes="", cpfcnpj="")
    bairro = mommy.make(Bairro, nome="Centro")
    for _ in range(2):
        el = make_emenda(
            fase=EC, permite_juncao_coletiva=True, entidade=entidade, bairro=bairro
        )
        AgrupamentoEmendaLoa.objects.create(agrupamento=agrupamento, emendaloa=el)
    return agrupamento


def html_da_previa(client, agrupamento, model="1"):
    capturado = []

    def capturar(*args, main_template=None, **kwargs):
        capturado.append(main_template)
        return pdf_vazio()

    with mock.patch("cmj.api.loa.views.agrupamento.make_pdf", capturar):
        r = client.get(f"/api/loa/agrupamento/{agrupamento.pk}/view/?model={model}")
    assert r.status_code == 200, r.content
    return " ".join(" ".join(capturado).split())


@pytest.mark.spec("LOA-AGR-097")
def test_previa_troca_as_chaves_da_finalidade_digitada(
    client, editor_contabil, coletiva_com_entidade
):
    coletiva_com_entidade.finalidade = "Apoio à {entidade__nome_fantasia} no {bairro}"
    coletiva_com_entidade.save()
    client.force_login(editor_contabil)

    html = html_da_previa(client, coletiva_com_entidade)

    assert html.count("Apoio à CASA ABRIGO no CENTRO") == 2  # ementa e Art. 1º
    assert "{entidade" not in html and "{bairro" not in html
    assert "em benefício de" not in html
    assert "Localidade beneficiada" not in html


@pytest.mark.spec("LOA-AGR-097")
def test_previa_troca_as_chaves_da_finalidade_automatica(
    client, editor_contabil, coletiva_com_entidade
):
    coletiva_com_entidade.finalidade = ""
    coletiva_com_entidade.save()
    client.force_login(editor_contabil)

    with mock.patch(GERAR, return_value="Reforma da {entidade__nome_fantasia}"):
        html = html_da_previa(client, coletiva_com_entidade)

    assert html.count("Reforma da CASA ABRIGO") == 2
    assert "em benefício de" not in html
    # o bairro não é citado por chave: continua no fim
    assert "Localidade beneficiada: Centro" in html


@pytest.mark.spec("LOA-AGR-097")
def test_previa_sem_chaves_continua_citando_entidade_e_bairro(
    client, editor_contabil, coletiva_com_entidade
):
    coletiva_com_entidade.finalidade = "Apoio às atividades"
    coletiva_com_entidade.save()
    client.force_login(editor_contabil)

    html = html_da_previa(client, coletiva_com_entidade)

    assert html.count("em benefício de <strong>Casa Abrigo </strong>") == 2
    assert html.count("Localidade beneficiada: Centro") == 2


@pytest.mark.spec("LOA-AGR-097")
def test_previa_modelo_3_cita_a_entidade_no_art_1_sem_a_finalidade(
    client, editor_contabil, coletiva_com_entidade
):
    coletiva_com_entidade.finalidade = "Apoio à {entidade__nome_fantasia}"
    coletiva_com_entidade.save()
    client.force_login(editor_contabil)

    html = html_da_previa(client, coletiva_com_entidade, model="3")

    assert html.count("Apoio à CASA ABRIGO") == 1  # só na ementa
    assert html.count("em benefício de <strong>Casa Abrigo </strong>") == 1  # Art. 1º


# ------------------------------------------------- finalidade global nas emendas


@pytest.fixture
def agrupamento_com_fases(agrupamento, make_emenda):
    """Emendas do agrupamento na 15, na 17 e na -10, com a finalidade própria."""
    emendas = {}
    for fase in (EC, LC, EmendaLoa.TRANSFORMADA_EM_COLETIVA):
        el = make_emenda(
            fase=fase,
            finalidade=f"Própria da fase {fase}",
            prefixo_finalidade="para",
        )
        AgrupamentoEmendaLoa.objects.create(agrupamento=agrupamento, emendaloa=el)
        emendas[fase] = el
    agrupamento.finalidade = "Apoio à {entidade__nome_fantasia}"
    agrupamento.save()
    return emendas


def forcar(client, agrupamento):
    return client.post(
        f"/api/loa/agrupamento/{agrupamento.pk}/forcar_finalidade_nas_emendas/"
    )


@pytest.mark.spec("LOA-AGR-098")
def test_forcar_copia_a_finalidade_global_so_nas_emendas_da_fase_15(
    api, editor_contabil, agrupamento, agrupamento_com_fases
):
    r = forcar(api(editor_contabil), agrupamento)

    assert r.status_code == 200, r.content
    assert (r.data["alteradas"], r.data["fora"]) == (1, 2)
    assert r.data["detail"] == (
        "Finalidade global aplicada a 1 Emenda(s) em edição contábil. "
        "2 Emenda(s) em outras fases não foram alteradas."
    )
    # vai como está gravada, com as chaves, e o prefixo é limpo
    da_15 = recarregar(agrupamento_com_fases[EC])
    assert (da_15.finalidade, da_15.prefixo_finalidade) == (
        "Apoio à {entidade__nome_fantasia}",
        "",
    )
    for fase in (LC, EmendaLoa.TRANSFORMADA_EM_COLETIVA):
        outra = recarregar(agrupamento_com_fases[fase])
        assert (outra.finalidade, outra.prefixo_finalidade) == (
            f"Própria da fase {fase}",
            "para",
        )


@pytest.mark.spec("LOA-AGR-098")
def test_forcar_limpa_o_prefixo_mesmo_com_a_finalidade_ja_igual(
    api, editor_contabil, agrupamento, agrupamento_com_fases
):
    da_15 = agrupamento_com_fases[EC]
    da_15.finalidade = agrupamento.finalidade
    da_15.save()

    r = forcar(api(editor_contabil), agrupamento)

    assert r.status_code == 200, r.content
    assert recarregar(da_15).prefixo_finalidade == ""


@pytest.mark.spec("LOA-AGR-099")
def test_forcar_recusa_agrupamento_sem_finalidade_global(
    api, editor_contabil, agrupamento, agrupamento_com_fases
):
    agrupamento.finalidade = "   "
    agrupamento.save()

    r = forcar(api(editor_contabil), agrupamento)

    assert r.status_code == 400
    assert "não tem finalidade global" in str(r.data)
    assert recarregar(agrupamento_com_fases[EC]).finalidade == f"Própria da fase {EC}"


@pytest.mark.spec("LOA-AGR-099")
@pytest.mark.parametrize("perfil", ["anonimo", "autor"])
def test_forcar_recusa_quem_nao_edita(
    request, client, perfil, agrupamento, agrupamento_com_fases
):
    if perfil != "anonimo":
        client.force_login(request.getfixturevalue(perfil))

    r = forcar(client, agrupamento)

    assert r.status_code in (401, 403)
    assert recarregar(agrupamento_com_fases[EC]).finalidade == f"Própria da fase {EC}"


@pytest.mark.spec("LOA-AGR-099")
def test_servico_de_forcar_confere_a_permissao(
    autor, agrupamento, agrupamento_com_fases
):
    with pytest.raises(PermissionDenied):
        Agrupamento.service.forcar_finalidade_nas_emendas(autor, agrupamento)


# ------------------------------------------------- percentual com 7 casas (LOA-AGR-101)


@pytest.mark.spec("LOA-AGR-101")
@pytest.mark.parametrize(
    "digitado, gravado, exibido",
    [
        ("123,1234567", Decimal("123.1234567"), "123,1234567"),
        ("-123,1234567", Decimal("-123.1234567"), "-123,1234567"),
    ],
)
def test_inclusao_pela_tela_grava_o_percentual_com_7_casas(
    api, editor_contabil, agrupamento, despesa_estruturada, digitado, gravado, exibido
):
    despesa = despesa_estruturada()

    r = incluir_registro(
        api(editor_contabil), dados_do_registro(agrupamento, despesa, digitado)
    )

    assert r.status_code == 201, r.content
    assert r.data["__str__"] == f"{exibido}% - Despesa {despesa.pk}"
    registro = AgrupamentoRegistroContabil.objects.get(agrupamento=agrupamento)
    assert registro.percentual == gravado


@pytest.mark.spec("LOA-AGR-101")
def test_inclusao_pela_tela_arredonda_a_oitava_casa(
    api, editor_contabil, agrupamento, despesa_estruturada
):
    r = incluir_registro(
        api(editor_contabil),
        dados_do_registro(agrupamento, despesa_estruturada(), "1,12345678"),
    )

    assert r.status_code == 201, r.content
    registro = AgrupamentoRegistroContabil.objects.get(agrupamento=agrupamento)
    assert registro.percentual == Decimal("1.1234568")


@pytest.mark.spec("LOA-AGR-101")
@pytest.mark.parametrize(
    "percentual, exibido",
    [
        ("100", "100,00"),
        ("-60", "-60,00"),
        ("12.5", "12,50"),
        ("33.33333", "33,33333"),
        ("12.3456789", "12,3456789"),
        ("-123.1234567", "-123,1234567"),
        ("-1234.5", "-1.234,50"),
    ],
)
def test_exibicao_do_percentual_com_2_a_7_casas(agrupamento, loa, percentual, exibido):
    registro = AgrupamentoRegistroContabil.objects.create(
        agrupamento=agrupamento,
        despesa=mommy.make(Despesa, loa=loa),
        percentual=Decimal(percentual),
    )
    registro.refresh_from_db()

    assert registro.str_percentual == exibido
    with mock.patch.object(Despesa, "__str__", lambda self: "Despesa"):
        assert str(registro) == f"{exibido}% - Despesa"


@pytest.mark.spec("LOA-AGR-101")
def test_sync_usa_as_7_casas_no_valor_da_emenda(
    agrupamento, loa, make_emenda, parlamentar
):
    despesas = [mommy.make(Despesa, loa=loa) for _ in range(3)]
    for despesa, percentual in zip(despesas, ("-12.3456789", "-87.6543211", "100")):
        AgrupamentoRegistroContabil.objects.create(
            agrupamento=agrupamento, despesa=despesa, percentual=Decimal(percentual)
        )
    emenda = make_emenda(fase=EC, parlamentar=parlamentar)
    AgrupamentoEmendaLoa.objects.create(agrupamento=agrupamento, emendaloa=emenda)

    valores = dict(registros(emenda))
    assert [valores[d.pk] for d in despesas] == [
        Decimal("-123.46"),
        Decimal("-876.54"),
        Decimal("1000.00"),
    ]


@pytest.mark.spec("LOA-AGR-101")
def test_campo_do_percentual_fica_fora_da_mascara_de_2_casas(
    client, editor_contabil, agrupamento
):
    client.force_login(editor_contabil)

    r = client.get(f"/loa/agrupamento/{agrupamento.pk}/edit")

    assert r.status_code == 200
    campo = re.search(r'<input[^>]*name="perc_despesa"[^>]*>', r.content.decode())
    assert campo, "campo perc_despesa não encontrado"
    campo = campo.group(0)
    assert 'value="100.0000000"' in campo
    assert "percentualinput" in campo
    assert "decimalinput" not in campo


# ------------------------------- agrupamento em tramitação (LOA-AGR-102 a 104)

TR = EmendaLoa.EM_TRAMITACAO  # 20
EM_TRAMITACAO = "O agrupamento tem emenda em tramitação"


@pytest.fixture(params=["emenda", "coletiva"])
def tramitando(request, agrupamento_liberavel, make_emenda, parlamentar):
    """Agrupamento em tramitação por uma emenda dele ou pela coletiva gerada (D18), com
    outra emenda ainda em edição contábil."""
    em_edicao = make_emenda(fase=EC, parlamentar=parlamentar)
    AgrupamentoEmendaLoa.objects.create(
        agrupamento=agrupamento_liberavel, emendaloa=em_edicao
    )
    if request.param == "emenda":
        AgrupamentoEmendaLoa.objects.create(
            agrupamento=agrupamento_liberavel,
            emendaloa=make_emenda(fase=TR, parlamentar=parlamentar),
        )
    else:
        make_emenda(fase=TR, agrupamento_de_origem=agrupamento_liberavel)
    return agrupamento_liberavel, recarregar(em_edicao)


def estado(agrupamento, emenda):
    """O que as rotas de alteração mudariam no agrupamento e na emenda em edição."""
    emenda = recarregar(emenda)
    return (
        Agrupamento.objects.filter(pk=agrupamento.pk)
        .values_list("nome", "finalidade")
        .first(),
        sorted(
            agrupamento.agrupamentoregistrocontabil_set.values_list(
                "despesa_id", "percentual"
            )
        ),
        sorted(
            AgrupamentoEmendaLoa.objects.filter(agrupamento=agrupamento).values_list(
                "emendaloa_id", flat=True
            )
        ),
        agrupamento.emendas_coletivas_geradas(manager="all_objects").count(),
        (emenda.fase, emenda.finalidade),
    )


@pytest.mark.spec("LOA-AGR-102")
@pytest.mark.parametrize(
    "fase", [TR, EmendaLoa.APROVACAO_LEGAL, EmendaLoa.EMENDA_FINALIZADA]
)
def test_emenda_na_fase_20_ou_acima_poe_o_agrupamento_em_tramitacao(
    agrupamento, make_emenda, fase
):
    AgrupamentoEmendaLoa.objects.create(
        agrupamento=agrupamento, emendaloa=make_emenda(fase=fase)
    )

    assert Agrupamento.service.em_tramitacao(agrupamento)


@pytest.mark.spec("LOA-AGR-102")
def test_coletiva_na_fase_20_poe_o_agrupamento_em_tramitacao(agrupamento, make_emenda):
    make_emenda(fase=TR, agrupamento_de_origem=agrupamento)

    assert Agrupamento.service.em_tramitacao(agrupamento)


@pytest.mark.spec("LOA-AGR-102")
def test_agrupamento_sem_emenda_na_fase_20_nao_esta_em_tramitacao(
    agrupamento, make_emenda, loa
):
    for fase in (EC, LC, EmendaLoa.TRANSFORMADA_EM_COLETIVA):
        AgrupamentoEmendaLoa.objects.create(
            agrupamento=agrupamento, emendaloa=make_emenda(fase=fase)
        )
    make_emenda(fase=LC, agrupamento_de_origem=agrupamento)
    # a emenda em tramitação de outro agrupamento não conta
    outro = mommy.make(Agrupamento, loa=loa, nome="Outro")
    AgrupamentoEmendaLoa.objects.create(
        agrupamento=outro, emendaloa=make_emenda(fase=TR)
    )
    make_emenda(fase=TR, agrupamento_de_origem=outro)

    assert not Agrupamento.service.em_tramitacao(agrupamento)


@pytest.mark.spec("LOA-AGR-103")
@pytest.mark.parametrize(
    "perfil, pode",
    [("editor_contabil", False), ("operador_loa", True), ("superuser", True)],
)
def test_so_operador_e_superusuario_alteram_o_agrupamento_em_tramitacao(
    request, tramitando, perfil, pode
):
    agrupamento, _ = tramitando

    assert (
        Agrupamento.service.pode_alterar(request.getfixturevalue(perfil), agrupamento)
        is pode
    )


@pytest.mark.spec("LOA-AGR-103")
def test_editor_contabil_altera_o_agrupamento_fora_da_tramitacao(
    editor_contabil, agrupamento, make_emenda
):
    AgrupamentoEmendaLoa.objects.create(
        agrupamento=agrupamento, emendaloa=make_emenda(fase=LC)
    )

    assert Agrupamento.service.pode_alterar(editor_contabil, agrupamento)


def url_do_agrupamento(acao, agrupamento):
    return reverse(f"cmj.loa:agrupamento_{acao}", kwargs={"pk": agrupamento.pk})


@pytest.mark.spec("LOA-AGR-103")
def test_edicao_do_agrupamento_em_tramitacao_volta_ao_detalhe(
    client, editor_contabil, tramitando
):
    agrupamento, _ = tramitando
    client.force_login(editor_contabil)

    r = client.get(url_do_agrupamento("update", agrupamento))

    assert r.status_code == 302
    assert r.url == url_do_agrupamento("detail", agrupamento)
    assert any(
        nivel == "warning" and EM_TRAMITACAO in texto for nivel, texto in mensagens(r)
    )


@pytest.mark.spec("LOA-AGR-103")
def test_liberar_o_agrupamento_em_tramitacao_e_recusado(
    client, editor_contabil, tramitando
):
    agrupamento, em_edicao = tramitando
    antes = estado(agrupamento, em_edicao)
    client.force_login(editor_contabil)

    r = liberar(client, agrupamento)

    assert r.status_code == 302
    assert r.url == url_do_agrupamento("detail", agrupamento)
    assert estado(agrupamento, em_edicao) == antes


@pytest.mark.spec("LOA-AGR-103")
@pytest.mark.parametrize("perfil", ["operador_loa", "superuser"])
def test_operador_e_superusuario_liberam_o_agrupamento_em_tramitacao(
    request, client, tramitando, perfil
):
    agrupamento, em_edicao = tramitando
    client.force_login(request.getfixturevalue(perfil))

    r = liberar(client, agrupamento)

    assert r.status_code == 302
    assert recarregar(em_edicao).fase == LC


@pytest.mark.spec("LOA-AGR-103")
@pytest.mark.parametrize("metodo", ["post", "delete"])
def test_exclusao_do_agrupamento_em_tramitacao_pela_tela_e_recusada(
    client, editor_contabil, tramitando, metodo
):
    agrupamento, em_edicao = tramitando
    antes = estado(agrupamento, em_edicao)
    client.force_login(editor_contabil)

    r = getattr(client, metodo)(url_do_agrupamento("delete", agrupamento))

    assert r.status_code == 302
    assert any(EM_TRAMITACAO in texto for _, texto in mensagens(r))
    assert estado(agrupamento, em_edicao) == antes


@pytest.mark.spec("LOA-AGR-103")
@pytest.mark.parametrize(
    "perfil, mostra", [("editor_contabil", False), ("operador_loa", True)]
)
def test_detalhe_do_agrupamento_em_tramitacao_so_liga_a_edicao_para_quem_altera(
    request, client, tramitando, perfil, mostra
):
    agrupamento, _ = tramitando
    client.force_login(request.getfixturevalue(perfil))

    with mock.patch.object(Despesa, "__str__", lambda self: f"Despesa {self.pk}"):
        r = client.get(url_do_agrupamento("detail", agrupamento))

    assert r.status_code == 200
    html = r.content.decode()
    assert (url_do_agrupamento("update", agrupamento) in html) is mostra
    assert (url_do_agrupamento("delete", agrupamento) in html) is mostra


def vinculo(emenda):
    return AgrupamentoEmendaLoa.objects.get(emendaloa=emenda).pk


ROTAS_DO_AGRUPAMENTO = {
    "autosave": lambda c, a, e: c.patch(
        f"/api/loa/agrupamento/{a.pk}/", {"nome": "Outro nome"}, format="json"
    ),
    "exclusao": lambda c, a, e: c.delete(f"/api/loa/agrupamento/{a.pk}/"),
    "devolver_emenda": lambda c, a, e: devolver(c, a, e),
    "forcar_finalidade": lambda c, a, e: forcar(c, a),
    "finalidade_por_ia": lambda c, a, e: c.patch(
        f"/api/loa/agrupamento/{a.pk}/generate_finalidade_global/"
    ),
    "gerar_coletivas": lambda c, a, e: c.post(
        f"/api/loa/agrupamento/{a.pk}/gerar_emenda_coletiva/"
    ),
    "cancelar_coletivas": lambda c, a, e: cancelar(c, a),
    "remover_emenda": lambda c, a, e: c.post(
        "/api/loa/agrupamentoemendaloa/delete/",
        {"agrupamento": a.pk, "emendaloa": e.pk},
        format="json",
    ),
    "excluir_vinculo": lambda c, a, e: c.delete(
        f"/api/loa/agrupamentoemendaloa/{vinculo(e)}/"
    ),
}


@pytest.mark.spec("LOA-AGR-103", "LOA-AGR-104")
@pytest.mark.parametrize("rota", sorted(ROTAS_DO_AGRUPAMENTO))
def test_api_recusa_ao_editor_contabil_alterar_o_agrupamento_em_tramitacao(
    api, editor_contabil, responsavel_coletivas, tramitando, rota
):
    agrupamento, em_edicao = tramitando
    antes = estado(agrupamento, em_edicao)

    r = ROTAS_DO_AGRUPAMENTO[rota](api(editor_contabil), agrupamento, em_edicao)

    assert r.status_code == 400, r.content
    assert EM_TRAMITACAO in str(r.json())
    assert estado(agrupamento, em_edicao) == antes


@pytest.mark.spec("LOA-AGR-103", "LOA-AGR-104")
def test_inclusao_de_emenda_no_agrupamento_em_tramitacao_e_recusada(
    api, editor_contabil, tramitando, make_emenda
):
    agrupamento, _ = tramitando
    nova = make_emenda(fase=EC)

    r = incluir(api(editor_contabil), agrupamento, nova)

    assert r.status_code == 400
    assert EM_TRAMITACAO in str(r.json())
    assert not AgrupamentoEmendaLoa.objects.filter(emendaloa=nova).exists()


@pytest.mark.spec("LOA-AGR-103", "LOA-AGR-104")
@pytest.mark.parametrize("sentido", ["para_o_em_tramitacao", "do_em_tramitacao"])
def test_vinculo_nao_troca_de_agrupamento_quando_um_deles_esta_em_tramitacao(
    api, editor_contabil, tramitando, make_emenda, loa, sentido
):
    agrupamento, em_edicao = tramitando
    aberto = mommy.make(Agrupamento, loa=loa, nome="Aberto")
    if sentido == "para_o_em_tramitacao":
        emenda = make_emenda(fase=EC)
        AgrupamentoEmendaLoa.objects.create(agrupamento=aberto, emendaloa=emenda)
        destino, origem = agrupamento, aberto
    else:
        emenda, destino, origem = em_edicao, aberto, agrupamento

    r = api(editor_contabil).patch(
        f"/api/loa/agrupamentoemendaloa/{vinculo(emenda)}/",
        {"agrupamento": destino.pk},
        format="json",
    )

    assert r.status_code == 400, r.content
    assert EM_TRAMITACAO in str(r.json())
    assert AgrupamentoEmendaLoa.objects.get(emendaloa=emenda).agrupamento == origem


@pytest.mark.spec("LOA-AGR-103", "LOA-AGR-104")
@pytest.mark.parametrize("rota", ["tela", "gerada"])
def test_inclusao_de_registro_no_agrupamento_em_tramitacao_e_recusada(
    api, editor_contabil, tramitando, despesa_estruturada, rota
):
    agrupamento, em_edicao = tramitando
    antes = estado(agrupamento, em_edicao)
    despesa = despesa_estruturada()
    client = api(editor_contabil)

    if rota == "tela":
        r = incluir_registro(client, dados_do_registro(agrupamento, despesa, "10,00"))
    else:
        r = client.post(
            "/api/loa/agrupamentoregistrocontabil/",
            {
                "agrupamento": agrupamento.pk,
                "despesa": despesa.pk,
                "percentual": "10.00",
            },
            format="json",
        )

    assert r.status_code == 400, r.content
    assert EM_TRAMITACAO in str(r.json())
    assert estado(agrupamento, em_edicao) == antes


@pytest.mark.spec("LOA-AGR-103", "LOA-AGR-104")
@pytest.mark.parametrize("metodo", ["patch", "delete"])
def test_alteracao_e_exclusao_de_registro_do_agrupamento_em_tramitacao_sao_recusadas(
    api, editor_contabil, tramitando, metodo
):
    agrupamento, em_edicao = tramitando
    antes = estado(agrupamento, em_edicao)
    registro = agrupamento.agrupamentoregistrocontabil_set.first()
    url = f"/api/loa/agrupamentoregistrocontabil/{registro.pk}/"
    client = api(editor_contabil)

    if metodo == "patch":
        r = client.patch(url, {"percentual": "50.00"}, format="json")
    else:
        r = client.delete(url)

    assert r.status_code == 400, r.content
    assert EM_TRAMITACAO in str(r.json())
    assert estado(agrupamento, em_edicao) == antes


@pytest.mark.spec("LOA-AGR-104")
@pytest.mark.parametrize("perfil", ["operador_loa", "superuser"])
def test_operador_e_superusuario_alteram_o_agrupamento_em_tramitacao_pela_api(
    request, api, tramitando, make_emenda, perfil
):
    agrupamento, _ = tramitando
    client = api(request.getfixturevalue(perfil))

    r = client.patch(
        f"/api/loa/agrupamento/{agrupamento.pk}/", {"nome": "Renomeado"}, format="json"
    )
    assert r.status_code == 200, r.content
    assert Agrupamento.objects.get(pk=agrupamento.pk).nome == "Renomeado"

    nova = make_emenda(fase=EC)
    assert incluir(client, agrupamento, nova).status_code == 201

    registro = agrupamento.agrupamentoregistrocontabil_set.first()
    r = client.delete(f"/api/loa/agrupamentoregistrocontabil/{registro.pk}/")
    assert r.status_code == 204
    assert not AgrupamentoRegistroContabil.objects.filter(pk=registro.pk).exists()


@pytest.mark.spec("LOA-AGR-104")
@pytest.mark.parametrize("perfil", ["anonimo", "autor"])
def test_anonimo_e_autor_continuam_recusados_no_agrupamento_em_tramitacao(
    request, client, tramitando, perfil
):
    agrupamento, em_edicao = tramitando
    antes = estado(agrupamento, em_edicao)
    if perfil == "autor":
        client.force_login(request.getfixturevalue("autor"))

    r = client.patch(
        f"/api/loa/agrupamento/{agrupamento.pk}/",
        {"nome": "Outro nome"},
        content_type="application/json",
    )

    assert r.status_code in (401, 403)
    assert estado(agrupamento, em_edicao) == antes


@pytest.mark.spec("LOA-AGR-103")
def test_copia_e_previa_continuam_no_agrupamento_em_tramitacao(
    client, api, editor_contabil, tramitando
):
    agrupamento, _ = tramitando

    r = api(editor_contabil).post(
        f"/api/loa/agrupamento/{agrupamento.pk}/create_copia/"
    )

    assert r.status_code == 200
    copia = Agrupamento.objects.get(pk=r.json()["pk"])
    assert copia.agrupamentoregistrocontabil_set.count() == (
        agrupamento.agrupamentoregistrocontabil_set.count()
    )
    client.force_login(editor_contabil)
    assert get_previa(client, agrupamento).status_code == 200
