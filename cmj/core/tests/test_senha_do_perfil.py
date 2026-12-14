"""Definição de senha em "Meu perfil" (/user/edit/)."""

import pytest
from django.urls import reverse

pytestmark = pytest.mark.django_db

ATUAL, NOVA = "senha-Atual-123", "outra-Senha-456"


@pytest.fixture
def conta(django_user_model):
    def cria(senha, **campos):
        return django_user_model.objects.create_user(
            email="ana@exemplo.invalid", password=senha, first_name="Ana", **campos
        )

    return cria


@pytest.fixture
def envia(client):
    def envia(usuario, atual="", nova="", confirmacao=None):
        client.force_login(usuario)
        resposta = client.post(
            reverse("cmj.core:cmj_user_change"),
            {
                "first_name": "Bia",
                "last_name": "",
                "cropping": "",
                "old_password": atual,
                "new_password1": nova,
                "new_password2": nova if confirmacao is None else confirmacao,
            },
        )
        usuario.refresh_from_db()
        return resposta

    return envia


# a senha definida por e-mail ou por comando não liga o pwd_created
@pytest.mark.parametrize("pwd_created", [True, False])
@pytest.mark.parametrize("atual", ["", "senha-errada"])
def test_senha_nova_pede_a_atual(conta, envia, pwd_created, atual):
    usuario = conta(ATUAL, pwd_created=pwd_created)

    resposta = envia(usuario, atual=atual, nova=NOVA)

    assert resposta.status_code == 200
    assert resposta.context["form"].non_field_errors()
    assert usuario.check_password(ATUAL)
    assert usuario.first_name == "Ana"


def test_com_a_senha_atual_a_nova_e_gravada(conta, envia):
    usuario = conta(ATUAL)

    assert envia(usuario, atual=ATUAL, nova=NOVA).status_code == 302
    assert usuario.check_password(NOVA)
    assert usuario.pwd_created


def test_so_a_confirmacao_nao_grava(conta, envia):
    usuario = conta(ATUAL)

    assert envia(usuario, atual=ATUAL, confirmacao=NOVA).status_code == 200
    assert usuario.check_password(ATUAL)


def test_os_outros_campos_nao_pedem_a_senha(conta, envia):
    usuario = conta(ATUAL)

    assert envia(usuario).status_code == 302
    assert usuario.first_name == "Bia"
    assert usuario.check_password(ATUAL)


def test_conta_sem_senha_define_a_primeira(conta, envia):
    usuario = conta(None)

    assert envia(usuario, nova=NOVA).status_code == 302
    assert usuario.check_password(NOVA)


@pytest.mark.parametrize("senha, tipo", [(ATUAL, "password"), (None, "hidden")])
def test_o_campo_da_senha_atual_so_aparece_a_quem_tem_uma(client, conta, senha, tipo):
    client.force_login(conta(senha))

    form = client.get(reverse("cmj.core:cmj_user_change")).context["form"]

    assert form.fields["old_password"].widget.input_type == tipo
