"""Selo de protocolo pela tela de homologação (docs/specs/core/assinatura-pdf.md)."""

import pytest
from django.contrib import messages
from django.contrib.contenttypes.models import ContentType
from django.test import RequestFactory
from django.urls import reverse
from django.utils import timezone
from model_mommy import mommy

from cmj.core.models import User
from cmj.core.services.s_assinatura_pdf import AssinadorDePdf, ResultadoDaAssinatura
from sapl.materia.models import MateriaLegislativa
from sapl.protocoloadm.models import Protocolo
from sapl.protocoloadm.views import ProtocoloHomologarView
from sapl.sessao.models import RegistroVotacao

pytestmark = [pytest.mark.django_db]


class AssinadorFalso(list):
    """Dublê do serviço de assinatura: guarda cada pedido e devolve ``resultado``."""

    def __init__(self):
        super().__init__()
        self.resultado = ResultadoDaAssinatura(True, compressao=True)

    def assinar(self, comando, caminho, parametros, original=None):
        self.append((comando, caminho, dict(parametros), original))
        return self.resultado


class MensagensFalsas(list):
    """Dublê do armazenamento de mensagens do Django."""

    def add(self, nivel, texto, extra_tags=""):
        self.append((nivel, str(texto)))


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
def protocolo(assinador):
    """Protocolo de uma matéria que já tem selo de votação gravado."""
    materia = mommy.make(
        MateriaLegislativa,
        texto_original="sapl/public/materia/teste.pdf",
        metadata={"selos": {"deliberacao_plenario_1": {"x": 1}}},
    )
    mommy.make(RegistroVotacao, materia=materia, ordem=None, expediente=None)
    RegistroVotacao.objects.filter(materia=materia).update(selo_votacao=True)
    assinador.clear()
    return mommy.make(
        Protocolo,
        numero=7,
        ano=2026,
        timestamp=timezone.now(),
        conteudo_content_type=ContentType.objects.get_for_model(MateriaLegislativa),
        conteudo_object_id=materia.id,
    )


class TelaDeHomologacao:
    """Builder da view de homologação do protocolo, com pedido e mensagens."""

    def __init__(self, protocolo):
        self.protocolo = protocolo

    def get(self, **parametros):
        pedido = RequestFactory().get("/", parametros)
        pedido.user = mommy.make(User, is_superuser=True)
        pedido._messages = MensagensFalsas()
        view = ProtocoloHomologarView()
        view.request = pedido
        view.kwargs = {"pk": self.protocolo.pk}
        view.get(pedido)
        return pedido._messages


@pytest.mark.spec("CORE-ASS-001", "CORE-ASS-006", "CORE-ASS-009", "CORE-ASS-010")
def test_protocolo_refeito_confirmado_zera_os_selos_das_votacoes(protocolo, assinador):
    materia = protocolo.conteudo_protocolado

    mensagens = TelaDeHomologacao(protocolo).get(recreate="")

    materia.refresh_from_db()
    comando, caminho, parametros, original = assinador[0]
    assert (comando, caminho) == ("cert_protocolo", materia.texto_original.path)
    assert original == materia.texto_original.original_path
    assert materia.metadata["selos"] == {
        "cert_protocolo": {**parametros, "compression": True}
    }
    assert not RegistroVotacao.objects.filter(selo_votacao=True).exists()
    assert [nivel for nivel, _ in mensagens] == [messages.INFO]


@pytest.mark.spec("CORE-ASS-007", "CORE-ASS-009", "CORE-ASS-010")
def test_protocolo_que_falha_mantem_os_selos_e_avisa(protocolo, assinador):
    materia = protocolo.conteudo_protocolado
    assinador.resultado = ResultadoDaAssinatura(False, "motivo da falha")

    mensagens = TelaDeHomologacao(protocolo).get(recreate="")

    materia.refresh_from_db()
    assert materia.metadata["selos"] == {"deliberacao_plenario_1": {"x": 1}}
    assert RegistroVotacao.objects.filter(selo_votacao=True).count() == 1
    assert mensagens == [
        (messages.ERROR, "Selo de Protocolo não gravado: motivo da falha.")
    ]


@pytest.mark.spec("CORE-ASS-006")
def test_protocolo_sem_recreate_assina_o_proprio_arquivo(protocolo, assinador):
    TelaDeHomologacao(protocolo).get()

    assert assinador[0][3] is None


@pytest.mark.spec("CORE-ASS-020")
def test_homologacao_sem_permissao_nao_chama_o_servico(client, protocolo, assinador):
    url = reverse("sapl.protocoloadm:protocolo_homologar", kwargs={"pk": protocolo.pk})

    anonimo = client.get(url)
    client.force_login(mommy.make(User))
    sem_permissao = client.get(url)

    assert anonimo.status_code == 302
    assert sem_permissao.status_code == 403
    assert assinador == []
