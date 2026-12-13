"""Selo de protocolo pelo homologar da matéria (docs/specs/core/assinatura-pdf.md)."""

import pytest
from django.contrib import messages
from django.contrib.auth.models import AnonymousUser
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
from sapl.sessao.models import RegistroVotacao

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
    """Dublê da função que reaplica os selos de votação: guarda os ids recebidos."""

    def __call__(self, ids):
        self.append(sorted(ids))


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
    """Matéria protocolada, com uma votação que já tem selo."""
    materia = mommy.make(
        MateriaLegislativa,
        texto_original="sapl/public/materia/teste.pdf",
        metadata={"selos": {"deliberacao_plenario_1": {"x": 1}}},
    )
    mommy.make(
        Protocolo,
        numero=9,
        ano=materia.ano,
        timestamp=timezone.now(),
        conteudo_content_type=ContentType.objects.get_for_model(MateriaLegislativa),
        conteudo_object_id=materia.id,
    )
    mommy.make(RegistroVotacao, materia=materia, ordem=None, expediente=None)
    RegistroVotacao.objects.filter(materia=materia).update(selo_votacao=True)
    assinador.clear()
    return materia


@pytest.mark.spec("CORE-ASS-001", "CORE-ASS-009")
def test_homologar_confirmado_refaz_os_selos_das_votacoes(
    materia, assinador, reaplicados
):
    falhas = materia.homologar(original2copia=True)

    materia.refresh_from_db()
    comando, caminho, parametros, original = assinador[0]
    assert falhas == []
    assert (comando, caminho) == ("cert_protocolo", materia.texto_original.path)
    assert original == materia.texto_original.original_path
    assert materia.metadata["selos"] == {
        "cert_protocolo": {**parametros, "compression": False}
    }
    assert not RegistroVotacao.objects.filter(selo_votacao=True).exists()
    assert reaplicados == [
        list(materia.registrovotacao_set.values_list("id", flat=True))
    ]


@pytest.mark.spec("CORE-ASS-007", "CORE-ASS-009")
def test_homologar_que_falha_mantem_os_selos_e_nao_os_refaz(
    materia, assinador, reaplicados
):
    assinador.resultado = ResultadoDaAssinatura(False, "motivo da falha")

    falhas = materia.homologar()

    materia.refresh_from_db()
    assert falhas == ["motivo da falha"]
    assert materia.metadata["selos"] == {"deliberacao_plenario_1": {"x": 1}}
    assert RegistroVotacao.objects.filter(selo_votacao=True).count() == 1
    assert reaplicados == []


class DetalheDaMateria:
    """Builder da view de detalhe da matéria pronta para o ``get`` com ``homologar``."""

    def __init__(self, materia):
        self.materia = materia

    def get(self, usuario):
        pedido = RequestFactory().get("/", {"homologar": "true"})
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


@pytest.mark.spec("CORE-ASS-010")
@pytest.mark.parametrize("confirmada", [True, False])
def test_homologar_pela_tela_avisa_a_falha(detalhe, assinador, reaplicados, confirmada):
    if not confirmada:
        assinador.resultado = ResultadoDaAssinatura(False, "motivo da falha")

    mensagens = detalhe.get(mommy.make(User, is_superuser=True))

    assert [nivel for nivel, _ in mensagens] == (
        [messages.INFO] if confirmada else [messages.ERROR]
    )


@pytest.mark.spec("CORE-ASS-020")
def test_homologar_sem_permissao_nao_chama_o_servico(detalhe, assinador, reaplicados):
    for usuario in (AnonymousUser(), mommy.make(User)):
        detalhe.get(usuario)

    assert assinador == []
    assert reaplicados == []
