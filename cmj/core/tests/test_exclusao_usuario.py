"""Exclusão de usuário com registros protegidos (docs/specs/infra/arq-rede-interna.md)."""

import logging

import pytest
from django.db import connection
from django.db.models import ProtectedError
from django.test.utils import CaptureQueriesContext
from django.urls import resolve, reverse
from model_bakery import baker

from cmj.arq.models import ArqClasse, ArqDoc
from cmj.core.models import AuditLog
from cmj.core.services.s_exclusao_usuario import (
    ExclusaoDeUsuario,
    ExclusaoImpedida,
    RegistrosProtegidos,
)
from cmj.draft.models import Draft

pytestmark = [pytest.mark.django_db]


class TudoOQueVaiParaOLog(logging.Handler):
    """Observer ligado à raiz e a todo logger que não propaga: os do projeto e os do Django
    não chegam ao ``caplog``."""

    def __init__(self):
        super().__init__(logging.DEBUG)
        self.linhas = []
        self.loggers = [logging.getLogger()] + [
            item
            for item in logging.Logger.manager.loggerDict.values()
            if isinstance(item, logging.Logger) and not item.propagate
        ]

    def emit(self, registro):
        self.linhas.append(logging.Formatter().format(registro))

    def __enter__(self):
        for item in self.loggers:
            item.addHandler(self)
        return self

    def __exit__(self, *erro):
        for item in self.loggers:
            item.removeHandler(self)

    @property
    def texto(self):
        return "\n".join(self.linhas)


class SemContagem(RegistrosProtegidos):
    """Stub: a contagem não vê impedimento, e quem recusa é o Django."""

    @classmethod
    def do_usuario(cls, usuario):
        return cls({})


@pytest.fixture
def usuario(django_user_model):
    return django_user_model.objects.create_user(
        email="conta@exemplo.invalid", password="senha-de-teste-123"
    )


@pytest.fixture
def dono(usuario):
    for i in range(2):
        ArqClasse.objects.create(
            codigo=i + 1, titulo=f"Título reservado {i}", owner=usuario, perfil=100
        )
    Draft.objects.create(descricao="Descrição reservada", owner=usuario)
    return usuario


def endereco(usuario):
    return reverse("cmj.core:user_delete", args=[usuario.pk])


def test_a_rota_de_exclusao_e_a_do_crud_de_usuarios(usuario):
    assert endereco(usuario) == f"/sistema/usuario/{usuario.pk}/delete"
    assert resolve(endereco(usuario)).view_name == "cmj.core:user_delete"


@pytest.mark.spec("INFRA-ARQ-022", "INFRA-ARQ-023")
@pytest.mark.parametrize("metodo", ["post", "delete"])
def test_exclusao_impedida_so_conta_os_registros(
    admin_client, django_user_model, dono, metodo
):
    with TudoOQueVaiParaOLog() as log:
        resposta = getattr(admin_client, metodo)(endereco(dono))
        assert (resposta.status_code, resposta.url) == (303, endereco(dono))
        html = admin_client.get(resposta.url).content.decode()

    assert django_user_model.objects.filter(pk=dono.pk).exists()
    assert "<li>ArqClasse: 2 registro(s)</li>" in html
    assert "<li>Draft: 1 registro(s)</li>" in html
    assert "reservad" not in html

    assert "ArqClasse: 2 registro(s); Draft: 1 registro(s)" in log.texto
    assert f"Exclusão do usuário {dono.pk} " in log.texto
    assert "reservad" not in log.texto
    assert dono.email not in log.texto


@pytest.mark.spec("INFRA-ARQ-022")
@pytest.mark.parametrize("metodo", ["post", "delete"])
def test_usuario_sem_registro_protegido_e_excluido(
    admin_client, django_user_model, usuario, metodo
):
    pk = usuario.pk
    resposta = getattr(admin_client, metodo)(endereco(usuario), follow=True)
    assert resposta.redirect_chain == [(reverse("cmj.core:user_list"), 302)]
    assert "excluído com sucesso" in resposta.content.decode()
    assert not django_user_model.objects.filter(pk=pk).exists()
    assert AuditLog.objects.filter(model_name="user", obj_id=pk, operation="D").exists()


@pytest.mark.spec("INFRA-ARQ-024")
def test_contagem_nao_carrega_os_registros(dono):
    with CaptureQueriesContext(
        connection,
    ) as consultas:
        registros = RegistrosProtegidos.do_usuario(dono)
    assert registros.linhas == ["ArqClasse: 2 registro(s)", "Draft: 1 registro(s)"]
    assert consultas.captured_queries
    for consulta in consultas.captured_queries:
        assert consulta["sql"].startswith("SELECT COUNT(*)"), consulta["sql"]


@pytest.mark.spec("INFRA-ARQ-024")
def test_registro_ligado_duas_vezes_ao_usuario_conta_uma(usuario):
    baker.make(ArqDoc, titulo="Um", owner=usuario, modifier=usuario)
    registros = RegistrosProtegidos.do_usuario(usuario)
    assert registros.por_tipo[RegistrosProtegidos.tipo_de(ArqDoc)] == 1


@pytest.mark.spec("INFRA-ARQ-023", "INFRA-ARQ-024")
def test_recusa_do_django_tambem_vira_contagem(dono, admin_user):
    with TudoOQueVaiParaOLog() as log, pytest.raises(ExclusaoImpedida) as impedida:
        ExclusaoDeUsuario(registros=SemContagem).excluir(dono, admin_user)

    erro = impedida.value
    assert str(erro) == "ArqClasse: 2 registro(s); Draft: 1 registro(s)"
    assert erro.__cause__ is None and erro.__context__ is None
    assert str(erro) in log.texto and "reservad" not in log.texto


@pytest.mark.spec("INFRA-ARQ-024")
def test_contagem_bate_com_a_recusa_do_django(dono):
    with pytest.raises(ProtectedError) as recusa:
        dono.delete()
    do_erro = RegistrosProtegidos.do_erro(recusa.value)
    assert do_erro.por_tipo == RegistrosProtegidos.do_usuario(dono).por_tipo
