"""Quem vê e renova o token da API de uma conta (docs/specs/api/login.md)."""

import pytest
from django.contrib.auth.models import Permission
from django.urls import reverse
from rest_framework.authtoken.models import Token

from cmj.core.forms_auth import CmjUserAdminForm

pytestmark = pytest.mark.django_db


@pytest.fixture
def conta(django_user_model):
    def cria(nome, *permissoes, **campos):
        usuario = django_user_model.objects.create_user(
            email=f"{nome}@exemplo.invalid", password="senha-de-teste-123"
        )
        django_user_model.objects.filter(pk=usuario.pk).update(**campos)
        usuario.user_permissions.set(
            Permission.objects.filter(
                content_type__app_label="core", codename__in=permissoes
            )
        )
        # outra instância: sem o cache de permissões
        return django_user_model.objects.get(pk=usuario.pk)

    return cria


@pytest.fixture
def operadores(conta):
    return {
        "superusuario": conta("super", is_superuser=True),
        "administrador": conta("administrador", "change_user"),
        "equipe": conta("equipe", is_staff=True),
        "comum": conta("comum"),
    }


@pytest.fixture
def alvos(conta):
    return {
        "superusuario": conta("alvo-super", is_superuser=True),
        "comum": conta("alvo-comum"),
    }


def _chave(usuario):
    return Token.objects.get(user=usuario).key


def _url(pk):
    return f"/api/recriar-token/{pk}"


@pytest.mark.spec("API-AUTH-012", "API-AUTH-013")
@pytest.mark.parametrize(
    "operador, alvo, status",
    [
        ("superusuario", "superusuario", 200),
        ("superusuario", "comum", 200),
        ("administrador", "comum", 200),
        ("administrador", "superusuario", 403),
        ("equipe", "comum", 403),
        ("equipe", "superusuario", 403),
        ("comum", "comum", 403),
    ],
)
def test_quem_renova_o_token(client, operadores, alvos, operador, alvo, status):
    antes = _chave(alvos[alvo])
    client.force_login(operadores[operador])

    resposta = client.post(_url(alvos[alvo].pk))

    assert resposta.status_code == status
    depois = _chave(alvos[alvo])
    if status == 200:
        assert resposta.json()["token"] == depois != antes
    else:
        assert "token" not in resposta.json()
        assert depois == antes


@pytest.mark.spec("API-AUTH-012")
def test_anonimo_nao_renova(client, alvos):
    antes = _chave(alvos["comum"])

    assert client.post(_url(alvos["comum"].pk)).status_code == 401
    assert _chave(alvos["comum"]) == antes


@pytest.mark.spec("API-AUTH-012")
def test_a_regra_vale_tambem_para_quem_entra_por_token(client, operadores, alvos):
    cabecalho = {"Authorization": f"Token {_chave(operadores['administrador'])}"}

    comum = client.post(_url(alvos["comum"].pk), headers=cabecalho)
    superusuario = client.post(_url(alvos["superusuario"].pk), headers=cabecalho)

    assert (comum.status_code, superusuario.status_code) == (200, 403)


@pytest.mark.spec("API-AUTH-012")
@pytest.mark.parametrize("pk", ["", "999999999", "9" * 30])
def test_conta_que_nao_existe_responde_404(client, operadores, pk):
    client.force_login(operadores["superusuario"])

    assert client.post(_url(pk)).status_code == 404


@pytest.mark.spec("API-AUTH-012")
def test_conta_sem_token_ganha_um(client, operadores, alvos):
    Token.objects.filter(user=alvos["comum"]).delete()
    client.force_login(operadores["administrador"])

    resposta = client.post(_url(alvos["comum"].pk))

    assert resposta.json()["token"] == _chave(alvos["comum"])


@pytest.mark.spec("API-AUTH-014")
@pytest.mark.parametrize(
    "operador, alvo, status",
    [
        ("superusuario", "superusuario", 200),
        ("administrador", "comum", 200),
        ("administrador", "superusuario", 403),
    ],
)
def test_tela_de_edicao_mostra_o_token_pela_mesma_regra(
    client, operadores, alvos, operador, alvo, status
):
    client.force_login(operadores[operador])

    resposta = client.get(
        reverse("cmj.core:user_update", kwargs={"pk": alvos[alvo].pk})
    )

    assert resposta.status_code == status
    assert (_chave(alvos[alvo]) in resposta.content.decode()) is (status == 200)


@pytest.mark.spec("API-AUTH-014")
def test_formulario_so_leva_a_chave_que_o_operador_alcanca(operadores, alvos):
    for alvo, chave in (("comum", _chave(alvos["comum"])), ("superusuario", "")):
        form = CmjUserAdminForm(
            instance=alvos[alvo], user_session=operadores["administrador"]
        )
        assert form.fields["token"].initial == chave


@pytest.mark.spec("API-AUTH-014")
def test_tela_de_edicao_abre_em_conta_sem_token(client, operadores, alvos):
    Token.objects.filter(user=alvos["comum"]).delete()
    client.force_login(operadores["superusuario"])

    resposta = client.get(
        reverse("cmj.core:user_update", kwargs={"pk": alvos["comum"].pk})
    )

    assert resposta.status_code == 200


LISTA_DE_TOKENS = "/django-admin/authtoken/tokenproxy/"


@pytest.mark.spec("API-AUTH-015")
def test_admin_de_tokens_e_so_de_superusuario(client, conta, operadores):
    da_equipe = conta("equipe-com-permissao", is_staff=True)
    da_equipe.user_permissions.set(
        Permission.objects.filter(content_type__app_label="authtoken")
    )
    assert da_equipe.user_permissions.exists()
    client.force_login(da_equipe)
    for url in (LISTA_DE_TOKENS, f"{LISTA_DE_TOKENS}add/"):
        assert client.get(url).status_code == 403
    assert LISTA_DE_TOKENS not in client.get("/django-admin/").content.decode()

    superusuario = conta("super-da-equipe", is_superuser=True, is_staff=True)
    client.force_login(superusuario)
    resposta = client.get(LISTA_DE_TOKENS)
    assert resposta.status_code == 200
    assert _chave(superusuario) in resposta.content.decode()


@pytest.mark.spec("API-AUTH-015")
def test_exclusao_no_admin_mostra_o_token_sem_a_chave(client, conta, alvos):
    operador = conta("equipe-que-exclui", "change_user", "delete_user", is_staff=True)
    client.force_login(operador)
    pk = alvos["comum"].pk

    individual = client.get(f"/django-admin/core/user/{pk}/delete/")
    em_lote = client.post(
        "/django-admin/core/user/",
        {"action": "delete_selected", "_selected_action": [pk]},
    )

    for resposta in (individual, em_lote):
        assert resposta.status_code == 200
        html = resposta.content.decode()
        # a lista do que sai junto foi mostrada
        assert "<li>Token</li>" in html
        assert _chave(alvos["comum"]) not in html


@pytest.mark.spec("API-AUTH-015")
def test_lista_de_contas_do_admin_nao_filtra_pelo_token(client, conta, alvos):
    client.force_login(conta("equipe-que-lista", "change_user", is_staff=True))
    chave = _chave(alvos["superusuario"])

    for filtro in ("auth_token", "auth_token__key", "auth_token__key__startswith"):
        resposta = client.get("/django-admin/core/user/", {filtro: chave})
        assert resposta.status_code == 400
    # os outros filtros continuam
    assert client.get("/django-admin/core/user/?is_staff__exact=1").status_code == 200
