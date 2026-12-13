"""Regra de ativação das visões de painel (docs/specs/painelset/ativacao.md)."""

import copy
import json
from datetime import timedelta
from types import SimpleNamespace
from unittest import mock

import pytest
import yaml
from django.conf import settings as django_settings
from django.contrib.auth.models import Permission
from django.core.cache.backends.locmem import LocMemCache
from django.core.exceptions import ValidationError
from django.urls import reverse
from django.utils import timezone
from model_bakery import baker
from rest_framework.test import APIClient

from cmj.painelset.models import (
    CronometroState,
    Evento,
    Individuo,
    Painel,
    RoleChoices,
    VisaoDePainel,
)
from cmj.painelset.services import s_ativacao
from cmj.painelset.services.s_ativacao import (
    AvisoDeRecusa,
    CatalogoDeCondicoes,
    ContextoDaVisao,
    InterpretadorDeAtivacao,
    RepositorioDeCondicoes,
)
from cmj.painelset.tasks_function import task_refresh_states_from_visaodepainel_function
from sapl.sessao.models import ExpedienteMateria, OrdemDia, SessaoPlenaria

pytestmark = pytest.mark.django_db

PASTA_DAS_FIXTURES = django_settings.BASE_DIR.child("painelset", "fixtures")
COM_A_PALAVRA = "painelset__individuo__com_a_palavra"
ESTADO_DO_EVENTO = "painelset__evento__cronometro__state"


def condicao(valor=True, **func_exec):
    return {"value": valor, "func_exec": func_exec or {"exists": True}}


def config(*alternativas):
    """Uma configuração com as alternativas, cada uma um mapa de condições."""
    return {"activates": [{"activate": mapa} for mapa in alternativas]}


ACEITA = config({COM_A_PALAVRA: condicao()})

FORA_DO_CATALOGO = {
    "model fora do catálogo": config({"base__autor__nome": condicao("x")}),
    "campo fora do catálogo": config({"painelset__individuo__name": condicao("x")}),
    "relação a partir de um campo aceito": config(
        {"painelset__evento__cronometro__name": condicao("x")}
    ),
    "consulta sobre um campo aceito": config({f"{COM_A_PALAVRA}__in": condicao([1])}),
    "chave incompleta": config({"painelset": condicao()}),
    "função fora do catálogo": config({COM_A_PALAVRA: condicao(delete=True)}),
    "função aceita junto de outra": config(
        {COM_A_PALAVRA: condicao(exists=True, delete=True)}
    ),
    "sem função": config({COM_A_PALAVRA: {"value": True, "func_exec": {}}}),
    "sem func_exec": config({COM_A_PALAVRA: {"value": True}}),
    "sem value": config({COM_A_PALAVRA: {"func_exec": {"exists": True}}}),
    "chave a mais": config({COM_A_PALAVRA: {**condicao(), "outra": 1}}),
    "valor de outro tipo": config({COM_A_PALAVRA: condicao("true")}),
    "valor inteiro em campo lógico": config({COM_A_PALAVRA: condicao(1)}),
    "valor lista": config({COM_A_PALAVRA: condicao([True])}),
    "estado que não existe": config({ESTADO_DO_EVENTO: condicao("pausado")}),
    "exists sem ser lógico": config({COM_A_PALAVRA: condicao(exists=1)}),
    "count negativo": config({COM_A_PALAVRA: condicao(count=-1)}),
    "count lógico": config({COM_A_PALAVRA: condicao(count=True)}),
    "condição que não é objeto": config({COM_A_PALAVRA: True}),
    "func_exec que não é objeto": config(
        {COM_A_PALAVRA: {"value": True, "func_exec": ["exists"]}}
    ),
    "uma aceita e uma recusada": config(
        {COM_A_PALAVRA: condicao(), "base__autor__nome": condicao("x")}
    ),
    "activate que não é objeto": {"activates": [{"activate": ["x"]}]},
    "item sem activate": {"activates": [{COM_A_PALAVRA: condicao()}]},
    "item com chave a mais": {"activates": [{"activate": {}, "outra": {}}]},
    "item que não é objeto": {"activates": ["x"]},
    "activates que não é lista": {"activates": {"activate": {}}},
    "configuração que não é objeto": "texto",
}

SEM_CONDICAO = {
    "nula": None,
    "vazia": {},
    "sem activates": {"displayTitle": True},
    "activates nulo": {"activates": None},
    "activates vazio": {"activates": []},
    "activate nulo": {"activates": [{"activate": None}]},
    "activate vazio": {"activates": [{"activate": {}}]},
}

recusadas = pytest.mark.parametrize(
    "recusada", FORA_DO_CATALOGO.values(), ids=FORA_DO_CATALOGO
)
sem_condicao = pytest.mark.parametrize("vazia", SEM_CONDICAO.values(), ids=SEM_CONDICAO)


@pytest.fixture(autouse=True)
def canal():
    """O aviso de sincronização das gravações não sai para o Redis."""

    async def group_send(grupo, evento):
        pass

    with mock.patch(
        "cmj.painelset.signals_sync_refresh.get_channel_layer",
        return_value=SimpleNamespace(group_send=group_send),
    ):
        yield


@pytest.fixture
def evento():
    """Evento em curso, com os painéis padrão e o cronômetro parado."""
    evento = Evento.objects.create(name="Sessão", duration=timedelta(hours=1))
    evento.get_or_create_unique_cronometro()
    evento.reset_to_defaults()
    return evento


@pytest.fixture
def sessao(evento):
    sessao = baker.make(SessaoPlenaria, iniciada=True)
    evento.paineis.update(sessao=sessao)
    return sessao


@pytest.fixture
def principal(evento):
    return evento.paineis.get(principal=True)


@pytest.fixture
def individuo(evento):
    return Individuo.objects.create(
        name="Orador", role=RoleChoices.INDIVIDUO, evento=evento
    )


@pytest.fixture
def visao():
    """Visão sozinha num painel de um evento em curso."""
    evento = Evento.objects.create(name="Outro", duration=timedelta(hours=1))
    painel = Painel.objects.create(name="Painel", evento=evento)
    return VisaoDePainel.objects.create(name="Visão", painel=painel, config=ACEITA)


def contexto_de(visao):
    return ContextoDaVisao(
        evento_id=visao.painel.evento_id,
        painel_id=visao.painel_id,
        visao_id=visao.id,
        sessao_id=visao.painel.sessao_id,
    )


def atendida(visao, configuracao):
    interpretador = InterpretadorDeAtivacao()
    return interpretador.atendida(interpretador.ler(configuracao), contexto_de(visao))


def mudar_estado(evento, estado):
    evento.cronometro.update(state=estado)


def ativas(painel):
    task_refresh_states_from_visaodepainel_function()
    return list(painel.visoes.filter(active=True).values_list("name", flat=True))


def configuracoes_do_arquivo(nome):
    with open(PASTA_DAS_FIXTURES.child(nome)) as arquivo:
        paineis = yaml.safe_load(arquivo)["paineis"]
    return [visao["config"] for painel in paineis for visao in painel["visoes"]]


# Catálogo


@pytest.mark.spec("PSET-ATV-010")
def test_catalogo_tem_so_as_condicoes_e_as_funcoes_da_spec():
    catalogo = CatalogoDeCondicoes()

    assert sorted(catalogo.condicoes) == [
        "painelset__evento__cronometro__state",
        "painelset__individuo__com_a_palavra",
        "sessao__expedientemateria__discussao_aberta",
        "sessao__expedientemateria__votacao_aberta",
        "sessao__ordemdia__discussao_aberta",
        "sessao__ordemdia__votacao_aberta",
        "sessao__sessaoplenaria__iniciada",
    ]
    assert sorted(catalogo.funcoes) == ["count", "exists"]


@pytest.mark.spec("PSET-ATV-010")
def test_valores_do_catalogo_sao_os_dos_campos(visao):
    catalogo = CatalogoDeCondicoes()

    assert sorted(catalogo.condicao(ESTADO_DO_EVENTO).valores) == sorted(
        CronometroState.values
    )
    for permitida in catalogo.condicoes.values():
        for valor in permitida.valores:
            registros = RepositorioDeCondicoes().registros(
                permitida, valor, contexto_de(visao)
            )
            assert registros.count() >= 0


@pytest.mark.spec("PSET-ATV-010")
@pytest.mark.parametrize(
    "arquivo", ["painelset_defaults.yaml", "painelset_defaults_comments.yaml"]
)
def test_catalogo_cobre_os_paineis_padrao(arquivo):
    configuracoes = configuracoes_do_arquivo(arquivo)

    assert configuracoes
    for configuracao in configuracoes:
        regra = InterpretadorDeAtivacao().ler(configuracao)
        assert regra.alternativas
        assert regra.recusas == []


# Avaliação


@pytest.mark.spec("PSET-ATV-001")
def test_basta_uma_alternativa_e_cada_uma_exige_todas_as_condicoes(visao, individuo):
    evento = visao.painel.evento
    evento.get_or_create_unique_cronometro()
    individuo.evento = evento
    individuo.com_a_palavra = True
    individuo.save()

    falando = {COM_A_PALAVRA: condicao()}
    correndo = {ESTADO_DO_EVENTO: condicao("running")}

    assert atendida(visao, config(falando))
    assert not atendida(visao, config(correndo))
    assert not atendida(visao, config({**falando, **correndo}))
    assert atendida(visao, config(correndo, falando))


@pytest.mark.spec("PSET-ATV-002")
def test_funcoes_exists_e_count(visao):
    for nome, com_a_palavra in (("A", True), ("B", True), ("C", False)):
        Individuo.objects.create(
            name=nome, evento=visao.painel.evento, com_a_palavra=com_a_palavra
        )

    def com(**func_exec):
        return atendida(visao, config({COM_A_PALAVRA: condicao(**func_exec)}))

    assert com(exists=True)
    assert not com(exists=False)
    assert com(count=2)
    assert not com(count=0)
    assert com(exists=True, count=2)
    assert not com(exists=True, count=1)


@pytest.mark.spec("PSET-ATV-003")
def test_condicao_so_enxerga_o_evento_da_visao(visao, individuo):
    individuo.com_a_palavra = True
    individuo.save()

    assert individuo.evento_id != visao.painel.evento_id
    assert not atendida(visao, ACEITA)
    assert atendida(visao, config({COM_A_PALAVRA: condicao(exists=False)}))


@pytest.mark.spec("PSET-ATV-003")
@pytest.mark.parametrize(
    "model, chave",
    [
        (OrdemDia, "sessao__ordemdia__votacao_aberta"),
        (ExpedienteMateria, "sessao__expedientemateria__votacao_aberta"),
    ],
)
def test_condicao_so_enxerga_a_sessao_do_painel(visao, model, chave):
    da_visao, outra = baker.make(SessaoPlenaria, _quantity=2)
    visao.painel.sessao = da_visao
    visao.painel.save()
    regra = config({chave: condicao()})

    baker.make(model, sessao_plenaria=outra, votacao_aberta=True)
    assert not atendida(visao, regra)

    baker.make(model, sessao_plenaria=da_visao, votacao_aberta=True)
    assert atendida(visao, regra)


@pytest.mark.spec("PSET-ATV-004")
def test_painel_sem_sessao_nao_restringe_pela_sessao(visao):
    iniciada = config({"sessao__sessaoplenaria__iniciada": condicao()})
    votacao = config({"sessao__ordemdia__votacao_aberta": condicao()})
    sessao = baker.make(SessaoPlenaria, iniciada=True)
    baker.make(OrdemDia, sessao_plenaria=sessao, votacao_aberta=True)

    assert atendida(visao, votacao)
    # a sessão plenária é ligada ao painel, e a restrição pelo painel continua
    assert not atendida(visao, iniciada)


@pytest.mark.spec("PSET-ATV-005")
def test_visoes_do_painel_padrao_acompanham_a_sessao(
    evento, sessao, principal, individuo
):
    cronometro = "Visão de Cronômetro da Palavra Ativo"

    mudar_estado(evento, "stopped")
    assert ativas(principal) == ["Visão Youtube Live com crônometro de uso da palavra"]

    mudar_estado(evento, "running")
    assert ativas(principal) == ["Visão de Sessão em Andamento"]

    individuo.com_a_palavra = True
    individuo.save()
    assert ativas(principal) == [cronometro]

    ordem = baker.make(OrdemDia, sessao_plenaria=sessao, votacao_aberta=True)
    assert ativas(principal) == ["Visão de Sessão em Andamento, com cronometro palavra"]

    ordem.delete()
    mudar_estado(evento, "paused")
    assert ativas(principal) == [
        "Visão de sessão não iniciada ou, iniciada mas suspensa"
    ]


@pytest.mark.spec("PSET-ATV-005")
def test_sem_nenhuma_regra_atendida_vale_a_ultima_visao(evento, sessao, principal):
    mudar_estado(evento, "finished")

    assert ativas(principal) == ["Visão Youtube Live 100%"]


@pytest.mark.spec("PSET-ATV-005")
@pytest.mark.parametrize("caso", ["em curso", "painel manual", "evento encerrado"])
def test_so_muda_o_painel_automatico_de_evento_em_curso(evento, principal, caso):
    mudar_estado(evento, "stopped")
    antes = ativas(principal)
    if caso == "painel manual":
        Painel.objects.filter(pk=principal.pk).update(auto_select_visoes=False)
    if caso == "evento encerrado":
        Evento.objects.filter(pk=evento.pk).update(end_real=timezone.now())
    mudar_estado(evento, "running")

    assert (ativas(principal) != antes) == (caso == "em curso")


@pytest.mark.spec("PSET-ATV-006")
def test_visao_sem_condicao_conserva_a_situacao_ate_outra_anterior_entrar(visao):
    """``visao`` é a primeira do painel; a do meio não tem condição."""
    sem = VisaoDePainel.objects.create(name="Sem", painel=visao.painel, active=True)
    VisaoDePainel.objects.create(
        name="Última",
        painel=visao.painel,
        config=config({COM_A_PALAVRA: condicao(exists=False)}),
    )
    assert ativas(visao.painel) == [sem.name, "Última"]

    Individuo.objects.create(name="A", evento=visao.painel.evento, com_a_palavra=True)
    assert ativas(visao.painel) == [visao.name]


# Condição que o catálogo não aceita


@pytest.mark.spec("PSET-ATV-011")
@recusadas
def test_condicao_fora_do_catalogo_nao_e_atendida_nem_consultada(
    visao, recusada, django_assert_num_queries
):
    interpretador = InterpretadorDeAtivacao()
    contexto = contexto_de(visao)

    with django_assert_num_queries(0):
        regra = interpretador.ler(recusada)
        assert regra.recusas
        assert not interpretador.atendida(regra, contexto)


@pytest.mark.spec("PSET-ATV-011")
@recusadas
def test_condicao_fora_do_catalogo_nao_atrapalha_os_outros_paineis(
    evento, sessao, principal, visao, recusada
):
    """``visao`` tem painel próprio, num evento criado antes ou depois do outro."""
    VisaoDePainel.objects.filter(pk=visao.pk).update(config=recusada)
    ultima = VisaoDePainel.objects.create(name="Última", painel=visao.painel)
    mudar_estado(evento, "running")

    assert ativas(principal) == ["Visão de Sessão em Andamento"]
    assert ativas(visao.painel) == [ultima.name]


@pytest.mark.spec("PSET-ATV-011")
def test_alternativa_aceita_continua_valendo_ao_lado_de_uma_recusada(visao):
    Individuo.objects.create(name="A", evento=visao.painel.evento, com_a_palavra=True)
    recusada = {"base__autor__nome": condicao("x")}

    assert atendida(visao, config(recusada, {COM_A_PALAVRA: condicao()}))


@pytest.mark.spec("PSET-ATV-011")
@sem_condicao
def test_visao_sem_condicao_nao_e_atendida(visao, vazia):
    assert InterpretadorDeAtivacao().ler(vazia).recusas == []
    assert not atendida(visao, vazia)


@pytest.mark.spec("PSET-ATV-012")
def test_aviso_da_condicao_recusada_e_espacado_por_visao(visao, monkeypatch):
    memoria = LocMemCache("painelset-ativacao", {})
    memoria.clear()
    monkeypatch.setattr(s_ativacao, "cache", memoria)
    avisos = []
    monkeypatch.setattr(
        s_ativacao.logger, "warning", lambda texto, *args: avisos.append(texto % args)
    )

    for _ in range(3):
        atendida(visao, FORA_DO_CATALOGO["model fora do catálogo"])
    AvisoDeRecusa().avisar(visao.id + 1, ["Outra."])

    assert AvisoDeRecusa.INTERVALO == 10 * 60
    assert len(avisos) == 2
    assert str(visao.id) in avisos[0]
    assert "base__autor__nome" in avisos[0]


@pytest.mark.spec("PSET-ATV-012")
def test_aviso_fica_numa_linha_de_tamanho_limitado(visao):
    chave = "a\nb" + "x" * 5000

    (recusa,) = InterpretadorDeAtivacao().ler(config({chave: condicao()})).recusas

    assert "\n" not in recusa
    assert len(recusa) < 200


@pytest.mark.spec("PSET-ATV-013")
def test_erro_numa_alternativa_vai_para_o_log_e_nao_impede_as_outras(
    visao, monkeypatch
):
    erros = []
    monkeypatch.setattr(
        s_ativacao.logger, "error", lambda texto, *args: erros.append(texto % args)
    )

    class Repositorio(RepositorioDeCondicoes):
        def registros(self, permitida, valor, contexto):
            if permitida.chave == ESTADO_DO_EVENTO:
                raise RuntimeError("falha na consulta")
            return super().registros(permitida, valor, contexto)

    Individuo.objects.create(name="A", evento=visao.painel.evento, com_a_palavra=True)
    interpretador = InterpretadorDeAtivacao(repositorio=Repositorio())
    com_erro = {ESTADO_DO_EVENTO: condicao("running")}
    contexto = contexto_de(visao)

    assert not interpretador.atendida(interpretador.ler(config(com_erro)), contexto)
    assert len(erros) == 1
    assert str(visao.id) in erros[0]
    assert interpretador.atendida(
        interpretador.ler(config(com_erro, {COM_A_PALAVRA: condicao()})), contexto
    )


# Gravação


@pytest.fixture
def operador(django_user_model):
    """Cliente da API com as permissões do grupo de operadores sobre a visão."""
    user = django_user_model.objects.create_user(
        email="operador-do-painel@exemplo.invalid", password="senha-de-teste-123"
    )
    user.user_permissions.set(
        Permission.objects.filter(
            content_type__app_label="painelset", content_type__model="visaodepainel"
        )
    )
    cliente = APIClient()
    cliente.force_authenticate(user=django_user_model.objects.get(pk=user.pk))
    return cliente


API = "/api/painelset/visaodepainel/"


@pytest.mark.spec("PSET-ATV-020")
@recusadas
def test_api_recusa_condicao_fora_do_catalogo(operador, visao, recusada):
    alterada = operador.patch(f"{API}{visao.pk}/", {"config": recusada}, format="json")
    criada = operador.post(
        API, {"name": "Nova", "painel": visao.painel_id, "config": recusada}, "json"
    )

    for resposta in (alterada, criada):
        assert resposta.status_code == 400
        assert list(resposta.json()) == ["config"]
    visao.refresh_from_db()
    assert visao.config == ACEITA
    assert VisaoDePainel.objects.count() == 1


@pytest.mark.spec("PSET-ATV-020")
def test_api_grava_as_condicoes_do_catalogo(operador, visao):
    for configuracao in configuracoes_do_arquivo("painelset_defaults.yaml"):
        resposta = operador.patch(
            f"{API}{visao.pk}/", {"config": configuracao}, format="json"
        )
        assert resposta.status_code == 200, resposta.json()
        visao.refresh_from_db()
        assert visao.config == configuracao


@pytest.mark.spec("PSET-ATV-020")
@sem_condicao
def test_api_grava_visao_sem_condicao(operador, visao, vazia):
    resposta = operador.patch(f"{API}{visao.pk}/", {"config": vazia}, format="json")

    assert resposta.status_code == 200, resposta.json()


@pytest.mark.spec("PSET-ATV-020")
def test_admin_mostra_a_recusa_no_campo(admin_client, visao):
    url = reverse("admin:painelset_visaodepainel_change", args=[visao.pk])
    recusada = FORA_DO_CATALOGO["model fora do catálogo"]
    form = admin_client.get(url).context["adminform"].form
    dados = {nome: form[nome].value() or "" for nome in form.fields}

    resposta = admin_client.post(url, {**dados, "config": json.dumps(recusada)})

    assert resposta.status_code == 200
    assert "config" in resposta.context["adminform"].form.errors
    visao.refresh_from_db()
    assert visao.config == ACEITA

    resposta = admin_client.post(url, {**dados, "name": "Com outro nome"})
    assert resposta.status_code == 302


@pytest.mark.spec("PSET-ATV-021")
def test_troca_de_visao_e_copia_nao_dependem_da_conferencia(visao):
    recusada = copy.deepcopy(FORA_DO_CATALOGO["model fora do catálogo"])
    VisaoDePainel.objects.filter(pk=visao.pk).update(config=recusada, active=False)
    visao.refresh_from_db()

    visao.activate()
    visao.painel.copy(evento=visao.painel.evento)

    visao.refresh_from_db()
    assert visao.active
    assert VisaoDePainel.objects.filter(config=recusada).count() == 2
    with pytest.raises(ValidationError):
        visao.full_clean()
