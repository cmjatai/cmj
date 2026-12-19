# -*- coding: utf-8 -*-
from urllib.parse import urlparse

import pytest
from django.contrib.auth import get_user_model

pytestmark = pytest.mark.django_db


@pytest.fixture
def user():
    return get_user_model().objects.create_user("jfirmino", password="123")


def test_login_aparece_na_barra_para_usuario_nao_logado(client):
    response = client.get("/")
    conteudo = response.content.decode()
    assert '<li><a href="/login/">Portal</a></li>' in conteudo
    assert 'action="/logout/"' not in conteudo


def test_username_do_usuario_logado_aparece_na_barra(client, user):
    assert client.login(username="jfirmino", password="123")
    response = client.get("/")
    conteudo = response.content.decode()
    assert '<li><a href="/login/">Portal</a></li>' not in conteudo
    assert 'title="jfirmino"' in conteudo
    # o logout só aceita POST, por isso a barra traz um formulário
    assert '<form class="m-0" action="/logout/" method="POST">' in conteudo


# def test_nome_completo_do_usuario_logado_aparece_na_barra(client, user):
#     # nome completo para o usuario
#     user.first_name = 'Joao'
#     user.last_name = 'Firmino'
#     user.save()
#     assert client.login(username='jfirmino', password='123')
#     response = client.get('/')
#     assert '<a href="/login/">Login</a>' not in str(response.content)
#     assert 'Joao Firmino' in str(response.content)
#     assert '<a href="/logout/">Sair</a>' in str(response.content)


@pytest.mark.django_db
@pytest.mark.urls("sapl.base.tests.teststub_urls")
@pytest.mark.parametrize(
    "link_login,destino",
    [
        # login redireciona para home
        ("/login/", "/"),
    ],
)
def test_login(app, user, link_login, destino):
    pagina_login = app.get(link_login)
    form = pagina_login.forms["login-form"]
    form["username"] = "jfirmino"
    form["password"] = "123"
    res = form.submit()  # login

    assert str(user.pk) == app.session["_auth_user_id"]
    assert urlparse(res.url).path == destino


def test_logout(client, user):
    # com um usuário logado ...
    assert client.login(username="jfirmino", password="123")
    assert str(user.pk) == client.session["_auth_user_id"]

    # ... o LogoutView não aceita GET e a sessão só termina com POST
    assert client.get("/logout/").status_code == 405
    assert str(user.pk) == client.session["_auth_user_id"]

    res = client.post("/logout/")

    assert res.status_code == 200
    assert "_auth_user_id" not in client.session
