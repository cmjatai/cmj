"""Exclusão de usuário dono de registros do arq (docs/specs/infra/arq-rede-interna.md)."""

import pytest
from django.urls import reverse
from model_bakery import baker

from cmj.arq.models import ArqClasse, ArqDoc
from cmj.core.services.s_exclusao_usuario import RegistrosProtegidos
from cmj.core.tests.test_exclusao_usuario import TudoOQueVaiParaOLog

pytestmark = [pytest.mark.django_db]


@pytest.fixture
def dono(django_user_model):
    usuario = django_user_model.objects.create_user(
        email="conta@exemplo.invalid", password="senha-de-teste-123"
    )
    for i in range(2):
        ArqClasse.objects.create(
            codigo=i + 1, titulo=f"Título reservado {i}", owner=usuario, perfil=100
        )
    return usuario


@pytest.mark.spec("INFRA-ARQ-022", "INFRA-ARQ-023")
@pytest.mark.parametrize("metodo", ["post", "delete"])
def test_exclusao_impedida_so_conta_os_registros_do_arq(
    admin_client, django_user_model, dono, metodo
):
    endereco = reverse("cmj.core:user_delete", args=[dono.pk])
    with TudoOQueVaiParaOLog() as log:
        resposta = getattr(admin_client, metodo)(endereco)
        html = admin_client.get(resposta.url).content.decode()

    assert django_user_model.objects.filter(pk=dono.pk).exists()
    assert "<li>ArqClasse: 2 registro(s)</li>" in html
    assert "ArqClasse: 2 registro(s)" in log.texto
    assert "reservad" not in html + log.texto


@pytest.mark.spec("INFRA-ARQ-024")
def test_documento_ligado_duas_vezes_ao_usuario_conta_uma(dono):
    baker.make(ArqDoc, titulo="Um", owner=dono, modifier=dono)

    assert RegistrosProtegidos.do_usuario(dono).por_tipo == {
        RegistrosProtegidos.tipo_de(ArqClasse): 2,
        RegistrosProtegidos.tipo_de(ArqDoc): 1,
    }
