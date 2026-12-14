"""Definição de senha em "Meu perfil" (/user/edit/)."""

import re

import pytest
from django.urls import reverse

from cmj.core.forms_auth import CmjUserAdminForm, CmjUserChangeForm
from cmj.core.tests.processo_com_perfil import RAIZ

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


# longa, com espaço nas pontas
LONGA = f" {'senha-Longa-123 ' * 4}"


@pytest.mark.spec("CORE-CTA-012")
@pytest.mark.parametrize(
    "url",
    [
        "/login/",
        pytest.param("/fale-conosco/ouvidoria_disabled", marks=pytest.mark.portal),
    ],
)
@pytest.mark.parametrize("senha", [LONGA, LONGA[:50], f" {ATUAL} "])
def test_a_senha_definida_entra_nas_telas_de_login(client, conta, url, senha):
    usuario = conta(senha)

    for errada in (senha.strip(), senha[:-1]):
        client.post(url, {"username": usuario.email, "password": errada})
        assert "_auth_user_id" not in client.session
    client.post(url, {"username": usuario.email, "password": senha})

    assert client.session["_auth_user_id"] == str(usuario.pk)


@pytest.mark.spec("CORE-CTA-012")
def test_a_tela_de_login_nao_corta_a_senha(client):
    form = client.get("/login/").context["form"]

    assert "maxlength" not in form["password"].as_widget()
    assert "maxlength" in form["username"].as_widget()


@pytest.mark.spec("CORE-CTA-012")
def test_o_login_do_v6_nao_corta_a_senha():
    tela = RAIZ / "_frontend/v6/src/components/PortalCmjConnect.vue"
    (campo,) = re.findall(r'<input type="password"[^>]*>', tela.read_text("utf-8"))

    assert "maxlength" not in campo


@pytest.mark.spec("CORE-CTA-012")
def test_a_senha_longa_e_aceita_na_troca(conta, envia):
    usuario = conta(LONGA)
    outra = f"{LONGA}outra"

    assert envia(usuario, atual=LONGA, nova=outra).status_code == 302
    assert usuario.check_password(outra)


@pytest.mark.spec("CORE-CTA-012")
@pytest.mark.parametrize("form", [CmjUserChangeForm, CmjUserAdminForm])
def test_os_campos_de_senha_nao_cortam_no_navegador(form):
    campos = [n for n in form.base_fields if n.endswith(("password", "1", "2"))]

    assert {"new_password1", "new_password2"} <= set(campos)
    for nome in campos:
        campo = form.base_fields[nome]
        assert "maxlength" not in campo.widget_attrs(campo.widget), nome
        assert campo.strip is False
