"""Espera e aplicação do selo de votação (docs/specs/sessao/selo-votacao.md)."""

from datetime import timedelta

import pytest
from django.contrib import messages
from django.contrib.auth.models import AnonymousUser
from django.db import connection
from django.http import HttpResponse
from django.test import RequestFactory
from django.utils import timezone
from model_mommy import mommy

from cmj.core.models import User
from cmj.core.services.s_assinatura_pdf import AssinadorDePdf, ResultadoDaAssinatura
from sapl.crud.base import Crud
from sapl.materia.models import MateriaLegislativa
from sapl.sessao import tasks
from sapl.sessao.models import (
    ExpedienteMateria,
    OrdemDia,
    RegistroVotacao,
    SessaoPlenaria,
    TipoResultadoVotacao,
    TipoSessaoPlenaria,
)
from sapl.sessao.services.s_selo_votacao import (
    AgendaDoSelo,
    EsperaDoSelo,
    PlanoDoSelo,
    SeloDeVotacao,
    TravaDoSelo,
)
from sapl.sessao.views import SessaoCrud

pytestmark = [pytest.mark.django_db]

ESPERA = timedelta(minutes=10)


class TarefaFalsa:
    """Dublê da task do Celery: guarda cada envio em vez de enfileirar."""

    def __init__(self):
        self.envios = []

    def apply_async(self, args=None, kwargs=None, **opcoes):
        self.envios.append((args, kwargs or {}, opcoes))


class AgendaFalsa:
    def __init__(self):
        self.agendados = []

    def agendar(self, registro_id, segundos=None, reagendada=False):
        self.agendados.append((registro_id, segundos, reagendada))


class TravasFalsas:
    """Monta a trava de cada matéria; as matérias em ``ocupadas`` estão travadas."""

    def __init__(self, ocupadas=()):
        self.ocupadas = set(ocupadas)
        self.pedidas = []

    def __call__(self, materia_id):
        self.pedidas.append(materia_id)
        return TravaFalsa(materia_id not in self.ocupadas)


class TravaFalsa:
    def __init__(self, livre):
        self.livre = livre

    def __enter__(self):
        return self.livre

    def __exit__(self, *erro):
        return False


class AplicadorFalso:
    def __init__(self):
        self.chamadas = []

    def __call__(self, ids):
        self.chamadas.append(ids)


@pytest.fixture(autouse=True)
def tarefa_do_selo(monkeypatch):
    """O registro de votação aciona o selo pelo signal: aqui nada vai para a fila."""
    tarefa = TarefaFalsa()
    monkeypatch.setattr(tasks.task_add_selo_votacao, "apply_async", tarefa.apply_async)
    return tarefa


class AssinadorFalso(list):
    """Dublê do serviço de assinatura: guarda cada pedido e confirma, salvo as
    chamadas de número listado em ``falhar`` (contadas de 1)."""

    def __init__(self):
        super().__init__()
        self.falhar = set()

    def assinar(self, comando, caminho, parametros, original=None):
        self.append((comando, caminho, dict(parametros), original))
        if len(self) in self.falhar:
            return ResultadoDaAssinatura(False, "motivo da falha")
        return ResultadoDaAssinatura(True, compressao=False)


@pytest.fixture(autouse=True)
def plugin_de_assinatura(monkeypatch):
    """O plugin java não roda nos testes: o serviço de assinatura é trocado."""
    assinador = AssinadorFalso()
    monkeypatch.setattr(AssinadorDePdf, "from_settings", lambda: assinador)
    monkeypatch.setattr(
        "cmj.core.tasks.signed_files_extraction.apply_async",
        lambda *args, **kwargs: None,
    )
    return assinador


@pytest.fixture
def aprovado():
    return mommy.make(TipoResultadoVotacao, natureza="A", nome="Aprovado")


@pytest.fixture
def sessao():
    tipo = mommy.make(TipoSessaoPlenaria, gera_selo_votacao=True)
    return mommy.make(SessaoPlenaria, tipo=tipo)


@pytest.fixture
def materia():
    return mommy.make(
        MateriaLegislativa, texto_original="sapl/public/materia/teste.pdf"
    )


@pytest.fixture
def registrar(aprovado):
    """Registra a votação de uma matéria na ordem do dia, na hora pedida."""

    def _registrar(materia, sessao, quando):
        ordem = OrdemDia.objects.filter(
            sessao_plenaria=sessao, materia=materia
        ).first() or mommy.make(OrdemDia, sessao_plenaria=sessao, materia=materia)
        registro = mommy.make(
            RegistroVotacao,
            materia=materia,
            ordem=ordem,
            expediente=None,
            tipo_resultado_votacao=aprovado,
            numero_votos_sim=9,
            numero_votos_nao=0,
            numero_abstencoes=0,
        )
        RegistroVotacao.objects.filter(id=registro.id).update(data_hora=quando)
        registro.refresh_from_db()
        return registro

    return _registrar


def espera_em(agora):
    return EsperaDoSelo(RegistroVotacao.objects, ESPERA, lambda: agora)


@pytest.mark.spec("SESSAO-SELO-001")
def test_registro_de_votacao_agenda_o_selo_para_dez_minutos_depois(
    tarefa_do_selo, registrar, materia, sessao
):
    registro = registrar(materia, sessao, timezone.now())

    assert tarefa_do_selo.envios == [(([registro.id],), {}, {"countdown": 600})]


@pytest.mark.spec("SESSAO-SELO-001")
def test_agenda_envia_a_task_com_a_espera_e_marca_a_reagendada():
    tarefa = TarefaFalsa()
    agenda = AgendaDoSelo(tarefa, ESPERA)

    agenda.agendar(7)
    agenda.agendar(7, 42, reagendada=True)

    assert tarefa.envios == [
        (([7],), {}, {"countdown": 600}),
        (([7],), {"reagendada": True}, {"countdown": 42}),
    ]


@pytest.mark.spec("SESSAO-SELO-002")
def test_registro_mais_novo_da_materia_na_sessao_assume_o_selo(
    registrar, materia, sessao
):
    inicio = timezone.now() - timedelta(minutes=30)
    primeiro = registrar(materia, sessao, inicio)
    segundo = registrar(materia, sessao, inicio + timedelta(minutes=4))

    no_fim_do_primeiro = espera_em(inicio + ESPERA).planejar([primeiro.id])
    no_fim_do_segundo = espera_em(inicio + timedelta(minutes=14)).planejar([segundo.id])

    assert no_fim_do_primeiro == PlanoDoSelo(descartados=(primeiro.id,))
    assert no_fim_do_segundo == PlanoDoSelo(prontos=(segundo.id,))


@pytest.mark.spec("SESSAO-SELO-002")
def test_registro_de_outra_sessao_nao_assume_o_selo(registrar, materia, sessao):
    inicio = timezone.now() - timedelta(minutes=30)
    registro = registrar(materia, sessao, inicio)
    outra = mommy.make(SessaoPlenaria, tipo=sessao.tipo)
    registrar(materia, outra, inicio + timedelta(minutes=4))

    plano = espera_em(inicio + ESPERA).planejar([registro.id])

    assert plano == PlanoDoSelo(prontos=(registro.id,))


@pytest.mark.spec("SESSAO-SELO-002")
def test_selo_do_mais_novo_cobre_as_votacoes_da_materia_sem_selo(
    registrar, materia, sessao, plugin_de_assinatura
):
    inicio = timezone.now() - timedelta(minutes=30)
    primeiro = registrar(materia, sessao, inicio)
    segundo = registrar(materia, sessao, inicio + timedelta(minutes=4))
    servico = SeloDeVotacao(
        espera_em(inicio + timedelta(minutes=14)),
        AgendaFalsa(),
        tasks.task_add_selo_votacao_function,
        TravasFalsas(),
    )

    servico.executar([primeiro.id])
    servico.executar([segundo.id])

    assert len(plugin_de_assinatura) == 2
    assert set(
        RegistroVotacao.objects.filter(selo_votacao=True).values_list("id", flat=True)
    ) == {primeiro.id, segundo.id}


@pytest.mark.spec("SESSAO-SELO-003")
def test_registro_cancelado_antes_da_task_nao_recebe_selo(registrar, materia, sessao):
    inicio = timezone.now() - timedelta(minutes=30)
    registro = registrar(materia, sessao, inicio)
    registro_id = registro.id
    registro.delete()
    aplicador = AplicadorFalso()
    servico = SeloDeVotacao(
        espera_em(inicio + ESPERA), AgendaFalsa(), aplicador, TravasFalsas()
    )

    plano = servico.executar([registro_id])

    assert plano == PlanoDoSelo(descartados=(registro_id,))
    assert aplicador.chamadas == []


@pytest.mark.spec("SESSAO-SELO-004")
def test_task_que_chega_antes_da_espera_e_reagendada_para_o_fim_dela(
    registrar, materia, sessao
):
    inicio = timezone.now() - timedelta(minutes=30)
    registro = registrar(materia, sessao, inicio)
    agenda = AgendaFalsa()
    aplicador = AplicadorFalso()
    servico = SeloDeVotacao(
        espera_em(inicio + timedelta(seconds=5)), agenda, aplicador, TravasFalsas()
    )

    plano = servico.executar([registro.id])

    assert plano == PlanoDoSelo(reagendados=((registro.id, 595),))
    assert agenda.agendados == [(registro.id, 595, True)]
    assert aplicador.chamadas == []


@pytest.mark.spec("SESSAO-SELO-004")
def test_reenvio_de_votacao_com_mais_de_dez_minutos_aplica_o_selo_na_hora(
    registrar, materia, sessao
):
    inicio = timezone.now() - timedelta(days=3)
    primeiro = registrar(materia, sessao, inicio)
    registrar(materia, sessao, inicio + timedelta(minutes=4))
    aplicador = AplicadorFalso()
    servico = SeloDeVotacao(
        espera_em(timezone.now()), AgendaFalsa(), aplicador, TravasFalsas()
    )

    servico.executar([primeiro.id])

    assert aplicador.chamadas == [[primeiro.id]]


@pytest.mark.spec("SESSAO-SELO-004")
def test_task_enviada_antes_da_espera_pela_fila_e_reagendada(
    tarefa_do_selo, registrar, materia, sessao
):
    registro = registrar(materia, sessao, timezone.now() - timedelta(seconds=5))
    tarefa_do_selo.envios.clear()

    tasks.task_add_selo_votacao([registro.id])

    assert len(tarefa_do_selo.envios) == 1
    args, kwargs, opcoes = tarefa_do_selo.envios[0]
    assert args == ([registro.id],)
    assert kwargs == {"reagendada": True}
    assert 590 <= opcoes["countdown"] <= 595
    registro.refresh_from_db()
    assert not registro.selo_votacao


@pytest.mark.spec("SESSAO-SELO-007")
def test_materia_sem_selo_de_protocolo_recebe_o_selo_na_posicao_padrao(
    registrar, materia, sessao, plugin_de_assinatura
):
    MateriaLegislativa.objects.filter(id=materia.id).update(metadata={})
    registro = registrar(materia, sessao, timezone.now() - timedelta(minutes=30))

    tasks.task_add_selo_votacao_function([registro.id])

    materia.refresh_from_db()
    registro.refresh_from_db()
    selo = materia.metadata["selos"]["deliberacao_plenario_1"]
    assert len(plugin_de_assinatura) == 1
    assert (selo["x"], selo["y"]) == (190, 120)
    assert registro.selo_votacao


@pytest.mark.spec("SESSAO-SELO-020")
def test_task_com_registro_inexistente_termina_sem_selo(materia):
    aplicador = AplicadorFalso()
    servico = SeloDeVotacao(
        espera_em(timezone.now()), AgendaFalsa(), aplicador, TravasFalsas()
    )

    plano = servico.executar([987654321])

    assert plano == PlanoDoSelo(descartados=(987654321,))
    assert aplicador.chamadas == []


@pytest.mark.spec("SESSAO-SELO-021")
def test_task_reagendada_nao_reagenda_de_novo(registrar, materia, sessao):
    inicio = timezone.now() - timedelta(minutes=30)
    registro = registrar(materia, sessao, inicio)
    agenda = AgendaFalsa()
    aplicador = AplicadorFalso()
    servico = SeloDeVotacao(
        espera_em(inicio + timedelta(seconds=5)), agenda, aplicador, TravasFalsas()
    )

    servico.executar([registro.id], reagendada=True)

    assert agenda.agendados == []
    assert aplicador.chamadas == [[registro.id]]


@pytest.mark.spec("SESSAO-SELO-021")
def test_registro_substituido_nao_roda_o_plugin(
    registrar, materia, sessao, plugin_de_assinatura
):
    inicio = timezone.now() - timedelta(minutes=30)
    primeiro = registrar(materia, sessao, inicio)
    registrar(materia, sessao, inicio + timedelta(minutes=4))
    servico = SeloDeVotacao(
        espera_em(inicio + ESPERA),
        AgendaFalsa(),
        tasks.task_add_selo_votacao_function,
        TravasFalsas(),
    )

    servico.executar([primeiro.id])

    assert plugin_de_assinatura == []


@pytest.mark.spec("SESSAO-SELO-009")
def test_registro_do_expediente_e_descartado_sem_rodar_o_plugin(
    registrar, aprovado, materia, sessao, plugin_de_assinatura
):
    inicio = timezone.now() - timedelta(minutes=30)
    registrar(materia, sessao, inicio)
    expediente = mommy.make(ExpedienteMateria, sessao_plenaria=sessao, materia=materia)
    do_expediente = mommy.make(
        RegistroVotacao,
        materia=materia,
        ordem=None,
        expediente=expediente,
        tipo_resultado_votacao=aprovado,
    )
    servico = SeloDeVotacao(
        espera_em(timezone.now()),
        AgendaFalsa(),
        tasks.task_add_selo_votacao_function,
        TravasFalsas(),
    )

    plano = servico.executar([do_expediente.id])

    assert plano == PlanoDoSelo(descartados=(do_expediente.id,))
    assert plugin_de_assinatura == []


@pytest.mark.spec("SESSAO-SELO-010")
def test_materia_travada_por_outra_task_tenta_de_novo_em_trinta_segundos(
    registrar, materia, sessao
):
    inicio = timezone.now() - timedelta(minutes=30)
    registro = registrar(materia, sessao, inicio)
    agenda = AgendaFalsa()
    aplicador = AplicadorFalso()
    servico = SeloDeVotacao(
        espera_em(timezone.now()), agenda, aplicador, TravasFalsas({materia.id})
    )

    plano = servico.executar([registro.id])

    assert aplicador.chamadas == []
    assert agenda.agendados == [(registro.id, 30, True)]
    assert plano.aguardando_trava == (registro.id,)


@pytest.mark.spec("SESSAO-SELO-010")
def test_selo_de_cada_materia_e_gravado_sob_a_trava_dela(registrar, sessao):
    inicio = timezone.now() - timedelta(minutes=30)
    uma, outra = mommy.make(
        MateriaLegislativa, texto_original="sapl/public/materia/teste.pdf", _quantity=2
    )
    r1 = registrar(uma, sessao, inicio)
    r2 = registrar(outra, sessao, inicio)
    travas = TravasFalsas({outra.id})
    agenda = AgendaFalsa()
    aplicador = AplicadorFalso()
    servico = SeloDeVotacao(espera_em(timezone.now()), agenda, aplicador, travas)

    plano = servico.executar([r1.id, r2.id])

    assert travas.pedidas == [uma.id, outra.id]
    assert aplicador.chamadas == [[r1.id]]
    assert agenda.agendados == [(r2.id, 30, True)]
    assert plano.aguardando_trava == (r2.id,)


@pytest.mark.spec("SESSAO-SELO-010")
def test_trava_do_banco_e_exclusiva_por_materia_entre_conexoes(materia):
    outra_conexao = connection.copy()
    try:
        with TravaDoSelo(materia.id) as primeira:
            with TravaDoSelo(materia.id, conexao=outra_conexao) as segunda:
                assert (primeira, segunda) == (True, False)
            with TravaDoSelo(materia.id + 1, conexao=outra_conexao) as de_outra:
                assert de_outra is True
        with TravaDoSelo(materia.id, conexao=outra_conexao) as depois:
            assert depois is True
    finally:
        outra_conexao.close()


@pytest.mark.spec("CORE-ASS-001", "CORE-ASS-007")
def test_task_grava_o_selo_pelo_servico_com_a_compressao_usada(
    registrar, materia, sessao, plugin_de_assinatura
):
    registro = registrar(materia, sessao, timezone.now() - timedelta(minutes=30))

    tasks.task_add_selo_votacao_function([registro.id])

    materia.refresh_from_db()
    comando, caminho, parametros, original = plugin_de_assinatura[0]
    assert (comando, caminho, original) == (
        "deliberacao_plenario",
        materia.texto_original.path,
        None,
    )
    assert "compression" not in parametros
    assert materia.metadata["selos"]["deliberacao_plenario_1"]["compression"] is False


@pytest.mark.spec("CORE-ASS-007")
def test_task_nao_registra_selo_que_o_servico_nao_confirmou(
    registrar, materia, sessao, plugin_de_assinatura
):
    MateriaLegislativa.objects.filter(id=materia.id).update(metadata={})
    plugin_de_assinatura.falhar = {1}
    registro = registrar(materia, sessao, timezone.now() - timedelta(minutes=30))

    tasks.task_add_selo_votacao_function([registro.id])

    materia.refresh_from_db()
    registro.refresh_from_db()
    assert len(plugin_de_assinatura) == 1
    assert "selos" not in materia.metadata
    assert not registro.selo_votacao


@pytest.mark.spec("CORE-ASS-008")
def test_falha_numa_votacao_interrompe_as_seguintes_da_materia(
    registrar, materia, sessao, plugin_de_assinatura
):
    primeira = registrar(materia, sessao, timezone.now() - timedelta(minutes=40))
    segunda = registrar(materia, sessao, timezone.now() - timedelta(minutes=30))
    plugin_de_assinatura.falhar = {1}

    tasks.task_add_selo_votacao_function([primeira.id, segunda.id])

    assert len(plugin_de_assinatura) == 1
    assert not RegistroVotacao.objects.filter(selo_votacao=True).exists()


class MensagensFalsas(list):
    """Dublê do armazenamento de mensagens do Django."""

    def add(self, nivel, texto, extra_tags=""):
        self.append((nivel, str(texto)))


class DetalheDaSessao:
    """Builder da view de detalhe da sessão pronta para o ``get``, sem a página."""

    def __init__(self, sessao):
        self.sessao = sessao

    def montar(self, usuario):
        pedido = RequestFactory().get("/", {"add_selo_votacao": ""})
        pedido.user = usuario
        pedido._messages = MensagensFalsas()
        view = SessaoCrud.DetailView()
        view.object = self.sessao
        view.request = pedido
        view.kwargs = {"pk": self.sessao.pk}
        return view


@pytest.fixture
def detalhe_da_sessao(monkeypatch, sessao):
    """O ``get`` do detalhe sem renderizar a página: só o trecho do selo roda."""
    monkeypatch.setattr(Crud.DetailView, "get", lambda self, *a, **k: HttpResponse())
    return DetalheDaSessao(sessao)


@pytest.mark.spec("CORE-ASS-001", "CORE-ASS-010")
@pytest.mark.parametrize("confirmada", [True, False])
def test_link_manual_grava_o_selo_pelo_servico_e_avisa_a_falha(
    registrar, materia, sessao, plugin_de_assinatura, detalhe_da_sessao, confirmada
):
    registro = registrar(materia, sessao, timezone.now() - timedelta(minutes=30))
    plugin_de_assinatura.clear()
    if not confirmada:
        plugin_de_assinatura.falhar = {1}
    view = detalhe_da_sessao.montar(mommy.make(User, is_superuser=True))

    view.get(view.request)

    registro.refresh_from_db()
    niveis = [nivel for nivel, _ in view.request._messages]
    assert plugin_de_assinatura[0][0] == "deliberacao_plenario"
    assert registro.selo_votacao is confirmada
    assert niveis == ([messages.SUCCESS] if confirmada else [messages.ERROR])


@pytest.mark.spec("CORE-ASS-020")
def test_link_manual_sem_permissao_nao_chama_o_servico(
    registrar, materia, sessao, plugin_de_assinatura, detalhe_da_sessao
):
    registrar(materia, sessao, timezone.now() - timedelta(minutes=30))
    plugin_de_assinatura.clear()

    for usuario in (AnonymousUser(), mommy.make(User)):
        view = detalhe_da_sessao.montar(usuario)
        view.get(view.request)

    assert plugin_de_assinatura == []
