"""Homologar: selos de votação e a view (docs/specs/core/assinatura-pdf.md)."""

import pytest
from django.contrib import messages
from django.contrib.auth.models import AnonymousUser, Permission
from django.contrib.contenttypes.models import ContentType
from django.http import HttpResponse
from django.test import RequestFactory
from django.utils import timezone
from model_mommy import mommy

from cmj.core.models import User
from cmj.core.services.s_assinatura_pdf import AssinadorDePdf, ResultadoDaAssinatura
from sapl.crud.base import Crud
from sapl.materia.models import MateriaLegislativa
from sapl.materia.views import MateriaLegislativaCrud
from sapl.protocoloadm.models import Protocolo
from sapl.sessao import tasks
from sapl.sessao.models import (
    ExpedienteMateria,
    OrdemDia,
    RegistroVotacao,
    SessaoPlenaria,
    TipoResultadoVotacao,
    TipoSessaoPlenaria,
)

pytestmark = [pytest.mark.django_db]


class AssinadorFalso(list):
    """Dublê do serviço de assinatura: guarda cada pedido e devolve ``resultado``."""

    def __init__(self):
        super().__init__()
        self.resultado = ResultadoDaAssinatura(True, compressao=False)

    def assinar(self, comando, caminho, parametros, original=None):
        self.append((comando, caminho, dict(parametros), original))
        return self.resultado


class MensagensFalsas(list):
    """Dublê do armazenamento de mensagens do Django."""

    def add(self, nivel, texto, extra_tags=""):
        self.append((nivel, str(texto)))


class SelosReaplicados(list):
    """Dublê da função dos selos de votação: guarda os ids e devolve ``falhas``."""

    def __init__(self):
        super().__init__()
        self.falhas = []

    def __call__(self, ids):
        self.append(sorted(ids))
        return list(self.falhas)


class HomologarGravado(list):
    """Dublê de ``MateriaLegislativa.homologar``: guarda os argumentos recebidos."""

    def __init__(self):
        super().__init__()
        self.falhas = []

    def __get__(self, instancia, tipo=None):
        return self

    def __call__(self, *args, **kwargs):
        self.append((args, kwargs))
        return list(self.falhas)


@pytest.fixture(autouse=True)
def assinador(monkeypatch):
    falso = AssinadorFalso()
    monkeypatch.setattr(AssinadorDePdf, "from_settings", lambda: falso)
    monkeypatch.setattr(
        "cmj.core.tasks.signed_files_extraction.apply_async",
        lambda *args, **kwargs: None,
    )
    monkeypatch.setattr(
        "sapl.sessao.tasks.task_add_selo_votacao.apply_async",
        lambda *args, **kwargs: None,
    )
    return falso


@pytest.fixture
def reaplicados(monkeypatch):
    falso = SelosReaplicados()
    monkeypatch.setattr("sapl.sessao.tasks.task_add_selo_votacao_function", falso)
    return falso


@pytest.fixture
def materia(assinador):
    """Matéria protocolada, com duas votações: uma com selo e outra pendente."""
    materia = mommy.make(
        MateriaLegislativa,
        texto_original="sapl/public/materia/teste.pdf",
        metadata={},
    )
    mommy.make(
        Protocolo,
        numero=9,
        ano=materia.ano,
        timestamp=timezone.now(),
        conteudo_content_type=ContentType.objects.get_for_model(MateriaLegislativa),
        conteudo_object_id=materia.id,
    )
    gravada = mommy.make(RegistroVotacao, materia=materia, ordem=None, expediente=None)
    pendente = mommy.make(RegistroVotacao, materia=materia, ordem=None, expediente=None)
    RegistroVotacao.objects.filter(id=gravada.id).update(selo_votacao=True)
    RegistroVotacao.objects.filter(id=pendente.id).update(selo_votacao=False)
    assinador.clear()
    return materia


@pytest.mark.spec("CORE-ASS-009", "CORE-ASS-011")
def test_homologar_sem_refazer_mantem_selo_gravado_e_pede_todos_os_ids(
    materia, reaplicados
):
    todos = sorted(materia.registrovotacao_set.values_list("id", flat=True))

    falhas = materia.homologar()

    assert falhas == []
    assert reaplicados == [todos]
    assert (
        RegistroVotacao.objects.filter(materia=materia, selo_votacao=True).count() == 1
    )


@pytest.mark.spec("CORE-ASS-009", "CORE-ASS-011")
def test_homologar_refazendo_zera_o_selo_das_votacoes(materia, reaplicados):
    materia.homologar(refazer=True)

    assert not RegistroVotacao.objects.filter(selo_votacao=True).exists()
    assert len(reaplicados) == 1


@pytest.mark.spec("CORE-ASS-010", "CORE-ASS-011")
@pytest.mark.parametrize("refazer", [False, True])
def test_homologar_devolve_a_falha_do_selo_de_votacao(materia, reaplicados, refazer):
    reaplicados.falhas = ["selo de votação de X: motivo"]

    falhas = materia.homologar(refazer=refazer)

    assert falhas == ["selo de votação de X: motivo"]


@pytest.mark.spec("CORE-ASS-010", "CORE-ASS-011")
def test_falha_do_selo_de_votacao_nao_desfaz_o_protocolo(
    materia, assinador, reaplicados
):
    reaplicados.falhas = ["falhou"]

    materia.homologar()

    materia.refresh_from_db()
    assert "cert_protocolo" in materia.metadata["selos"]


@pytest.mark.spec("CORE-ASS-010", "CORE-ASS-011")
def test_homologar_junta_falha_do_protocolo_sem_reaplicar_votacoes(
    materia, assinador, reaplicados
):
    assinador.resultado = ResultadoDaAssinatura(False, "motivo do protocolo")
    reaplicados.falhas = ["não deve aparecer"]

    falhas = materia.homologar()

    assert falhas == ["motivo do protocolo"]
    assert reaplicados == []


class DetalheDaMateria:
    """Builder da view de detalhe da matéria pronta para o ``get`` com ``homologar``."""

    def __init__(self, materia):
        self.materia = materia

    def get(self, usuario, **parametros):
        pedido = RequestFactory().get("/", {"homologar": "true", **parametros})
        pedido.user = usuario
        pedido._messages = MensagensFalsas()
        view = MateriaLegislativaCrud.DetailView()
        view.request = pedido
        view.kwargs = {"pk": self.materia.pk}
        view.get_object = lambda *args, **kwargs: self.materia
        view.get(pedido, pk=self.materia.pk)
        return pedido._messages


@pytest.fixture
def detalhe(monkeypatch, materia):
    """O ``get`` do detalhe sem renderizar a página."""
    monkeypatch.setattr(Crud.DetailView, "get", lambda self, *a, **k: HttpResponse())
    return DetalheDaMateria(materia)


@pytest.fixture
def homologar(monkeypatch):
    falso = HomologarGravado()
    monkeypatch.setattr(MateriaLegislativa, "homologar", falso)
    return falso


@pytest.fixture
def gestor():
    usuario = mommy.make(User)
    usuario.user_permissions.add(
        Permission.objects.get(
            content_type=ContentType.objects.get_for_model(MateriaLegislativa),
            codename="add_materialegislativa",
        )
    )
    return User.objects.get(pk=usuario.pk)


@pytest.mark.spec("CORE-ASS-010", "CORE-ASS-011")
def test_view_do_superusuario_refaz_com_x_e_y_do_get(detalhe, homologar):
    detalhe.get(mommy.make(User, is_superuser=True), x="10", y="20")

    assert homologar == [((), {"refazer": True, "x": 10, "y": 20})]


@pytest.mark.spec("CORE-ASS-010", "CORE-ASS-011")
def test_view_do_superusuario_usa_posicao_padrao(detalhe, homologar):
    detalhe.get(mommy.make(User, is_superuser=True))

    assert homologar == [((), {"refazer": True, "x": 193, "y": 50})]


@pytest.mark.spec("CORE-ASS-010", "CORE-ASS-011")
def test_view_de_quem_nao_e_superusuario_nao_refaz(detalhe, homologar, gestor):
    detalhe.get(gestor, original2copia="True", x="1")

    assert homologar == [((), {})]


@pytest.mark.spec("CORE-ASS-010", "CORE-ASS-011")
@pytest.mark.parametrize("superusuario", [True, False])
def test_view_mostra_cada_falha_como_erro(detalhe, homologar, gestor, superusuario):
    homologar.falhas = ["protocolo X", "selo de votação Y"]
    usuario = mommy.make(User, is_superuser=True) if superusuario else gestor

    mensagens = detalhe.get(usuario)

    assert [nivel for nivel, _ in mensagens] == [messages.ERROR, messages.ERROR]
    assert all("Selo não gravado" in texto for _, texto in mensagens)
    assert "selo de votação Y" in mensagens[1][1]


@pytest.mark.spec("CORE-ASS-010", "CORE-ASS-011")
def test_view_sem_falha_informa_sucesso(detalhe, homologar, gestor):
    mensagens = detalhe.get(gestor)

    assert [nivel for nivel, _ in mensagens] == [messages.INFO]


@pytest.mark.spec("CORE-ASS-020", "CORE-ASS-011")
def test_view_sem_permissao_nao_roda_nada(detalhe, homologar, assinador, reaplicados):
    for usuario in (AnonymousUser(), mommy.make(User)):
        detalhe.get(usuario)

    assert homologar == []
    assert assinador == []
    assert reaplicados == []


@pytest.fixture
def aprovado():
    return mommy.make(TipoResultadoVotacao, natureza="A", nome="Aprovado")


@pytest.fixture
def sessao_com_selo():
    tipo = mommy.make(TipoSessaoPlenaria, gera_selo_votacao=True)
    return mommy.make(SessaoPlenaria, tipo=tipo)


@pytest.fixture
def votacoes(aprovado, sessao_com_selo):
    """Matéria votada na ordem do dia e, na mesma sessão, no expediente."""
    materia = mommy.make(
        MateriaLegislativa, texto_original="sapl/public/materia/teste.pdf"
    )
    ordem = mommy.make(OrdemDia, sessao_plenaria=sessao_com_selo, materia=materia)
    expediente = mommy.make(
        ExpedienteMateria, sessao_plenaria=sessao_com_selo, materia=materia
    )
    na_ordem = mommy.make(
        RegistroVotacao,
        materia=materia,
        ordem=ordem,
        expediente=None,
        tipo_resultado_votacao=aprovado,
    )
    no_expediente = mommy.make(
        RegistroVotacao,
        materia=materia,
        ordem=None,
        expediente=expediente,
        tipo_resultado_votacao=aprovado,
    )
    RegistroVotacao.objects.filter(materia=materia).update(selo_votacao=False)
    return na_ordem, no_expediente


@pytest.mark.spec("CORE-ASS-012", "CORE-ASS-011")
def test_votacao_no_expediente_nao_gera_selo(votacoes, assinador):
    _, no_expediente = votacoes
    assinador.clear()

    falhas = tasks.task_add_selo_votacao_function([no_expediente.id])

    assert falhas == []
    assert assinador == []
    assert RegistroVotacao.objects.get(id=no_expediente.id).selo_votacao is False


@pytest.mark.spec("CORE-ASS-008", "CORE-ASS-010", "CORE-ASS-013")
def test_selo_de_votacao_devolve_a_falha_do_assinador(votacoes, assinador):
    na_ordem, no_expediente = votacoes
    assinador.resultado = ResultadoDaAssinatura(False, "motivo da falha")

    falhas = tasks.task_add_selo_votacao_function([no_expediente.id, na_ordem.id])

    assert len(falhas) == 1
    assert "motivo da falha" in falhas[0]
    assert not RegistroVotacao.objects.filter(selo_votacao=True).exists()


@pytest.mark.spec("CORE-ASS-009", "CORE-ASS-011")
def test_selo_de_votacao_pula_o_registro_ja_gravado(votacoes, assinador):
    na_ordem, _ = votacoes
    RegistroVotacao.objects.filter(id=na_ordem.id).update(selo_votacao=True)
    assinador.clear()

    falhas = tasks.task_add_selo_votacao_function([na_ordem.id])

    assert falhas == []
    assert assinador == []


def _protocolar(materia):
    mommy.make(
        Protocolo,
        numero=9,
        ano=materia.ano,
        timestamp=timezone.now(),
        conteudo_content_type=ContentType.objects.get_for_model(MateriaLegislativa),
        conteudo_object_id=materia.id,
    )


def _comandos(assinador):
    return [comando for comando, *_ in assinador]


@pytest.mark.spec("CORE-ASS-009", "CORE-ASS-011")
def test_homologar_sem_refazer_nao_sela_de_novo_a_votacao_ja_selada(
    votacoes, assinador
):
    na_ordem, no_expediente = votacoes
    materia = na_ordem.materia
    _protocolar(materia)
    RegistroVotacao.objects.filter(materia=materia).update(selo_votacao=True)

    falhas = materia.homologar()

    assert falhas == []
    assert _comandos(assinador) == ["cert_protocolo"]


@pytest.mark.spec("CORE-ASS-009", "CORE-ASS-011")
def test_homologar_sem_refazer_sela_a_votacao_que_falta(votacoes, assinador):
    na_ordem, no_expediente = votacoes
    materia = na_ordem.materia
    _protocolar(materia)
    RegistroVotacao.objects.filter(id=no_expediente.id).update(selo_votacao=True)

    falhas = materia.homologar()

    assert falhas == []
    assert _comandos(assinador) == ["cert_protocolo", "deliberacao_plenario"]
    assert RegistroVotacao.objects.get(id=na_ordem.id).selo_votacao is True


@pytest.mark.spec("CORE-ASS-009", "CORE-ASS-011")
def test_homologar_refazendo_sela_de_novo_a_votacao_ja_selada(votacoes, assinador):
    na_ordem, _ = votacoes
    materia = na_ordem.materia
    _protocolar(materia)
    RegistroVotacao.objects.filter(materia=materia).update(selo_votacao=True)

    falhas = materia.homologar(refazer=True)

    assert falhas == []
    assert _comandos(assinador) == ["cert_protocolo", "deliberacao_plenario"]
    assert RegistroVotacao.objects.get(id=na_ordem.id).selo_votacao is True


@pytest.mark.spec("CORE-ASS-010", "CORE-ASS-011")
def test_homologar_devolve_a_falha_real_do_selo_de_votacao(votacoes, assinador):
    na_ordem, _ = votacoes
    materia = na_ordem.materia
    _protocolar(materia)
    materia.metadata = {"selos": {"cert_protocolo": {}}}
    materia.save()

    falhas = materia.homologar()  # selo de protocolo já gravado: só votações
    assert falhas == []

    RegistroVotacao.objects.filter(materia=materia).update(selo_votacao=False)
    assinador.resultado = ResultadoDaAssinatura(False, "motivo da falha")
    falhas = materia.homologar()

    assert len(falhas) == 1 and "motivo da falha" in falhas[0]


@pytest.mark.spec("CORE-ASS-010", "CORE-ASS-011")
@pytest.mark.parametrize("valor", ["False", "false", "0", "True"])
def test_view_ignora_original2copia_mesmo_para_superusuario(detalhe, homologar, valor):
    detalhe.get(mommy.make(User, is_superuser=True), original2copia=valor)

    assert homologar == [((), {"refazer": True, "x": 193, "y": 50})]
