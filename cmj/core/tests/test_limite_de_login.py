"""Limite de tentativas das telas de login (docs/specs/api/login.md)."""

from base64 import b64encode

import pytest
from django.contrib import admin
from django.core.cache import cache
from django.urls import get_resolver
from rest_framework.authentication import BasicAuthentication

from cmj.core.admin_site import AdminDoPortal

TELA, ADMIN = "/login/", "/django-admin/login/"
OUVIDORIA = pytest.param("/fale-conosco/ouvidoria_disabled", marks=pytest.mark.portal)
SENHA = "senha-de-teste-123"
LIMITE = 3

pytestmark = pytest.mark.django_db


@pytest.fixture
def limite(settings):
    """Três tentativas por dia, com cache que guarda a contagem. A janela é longa para não
    virar no meio de um teste."""
    settings.CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "telas-limite-login",
        }
    }
    settings.RATE_LIMITER_RATE = f"{LIMITE}/d"
    cache.clear()
    yield LIMITE
    cache.clear()


@pytest.fixture
def equipe(django_user_model):
    return django_user_model.objects.create_superuser(
        email="equipe@exemplo.invalid", password=SENHA
    )


@pytest.fixture
def entrar(client):
    def entrar(url, senha="senha-errada", **extra):
        return client.post(
            url,
            # o admin leva o destino num campo escondido do formulário
            {
                "username": "equipe@exemplo.invalid",
                "password": senha,
                "next": "/django-admin/",
            },
            **extra,
        )

    return entrar


@pytest.mark.spec("API-AUTH-011")
@pytest.mark.parametrize("url", [TELA, ADMIN, OUVIDORIA])
def test_telas_de_login_respeitam_o_limite(client, entrar, limite, equipe, url):
    for _ in range(limite):
        assert entrar(url).status_code == 200

    # nem a credencial correta é avaliada
    resposta = entrar(url, SENHA)

    assert resposta.status_code == 429
    assert resposta["Retry-After"]
    assert "_auth_user_id" not in client.session


@pytest.mark.spec("API-AUTH-011")
@pytest.mark.parametrize(
    "primeira, outra",
    [
        (TELA, ADMIN),
        (ADMIN, TELA),
        pytest.param(*OUVIDORIA.values, TELA, marks=OUVIDORIA.marks),
    ],
)
def test_as_telas_dividem_a_contagem(entrar, limite, equipe, primeira, outra):
    for _ in range(limite):
        assert entrar(primeira).status_code == 200

    assert entrar(outra, SENHA).status_code == 429


@pytest.mark.spec("API-AUTH-011")
def test_a_contagem_e_por_ip(entrar, limite, equipe):
    for _ in range(limite + 1):
        entrar(ADMIN, HTTP_X_REAL_IP="192.0.2.1")

    assert entrar(ADMIN, HTTP_X_REAL_IP="192.0.2.1").status_code == 429
    assert entrar(ADMIN, HTTP_X_REAL_IP="192.0.2.2").status_code == 200


@pytest.mark.spec("API-AUTH-011")
@pytest.mark.parametrize("url", [TELA, ADMIN, OUVIDORIA])
def test_abrir_a_tela_nao_conta(client, entrar, limite, equipe, url):
    for _ in range(limite + 2):
        assert client.get(url).status_code == 200

    assert entrar(url).status_code == 200


@pytest.mark.spec("API-AUTH-011")
def test_dentro_do_limite_o_admin_abre(client, entrar, limite, equipe):
    resposta = entrar(ADMIN, SENHA)

    assert resposta.status_code == 302
    assert resposta["Location"] == "/django-admin/"
    assert client.session["_auth_user_id"] == str(equipe.pk)
    # quem já entrou vai direto para o índice
    assert client.get(ADMIN)["Location"] == "/django-admin/"
    assert client.get("/django-admin/").status_code == 200


@pytest.mark.spec("API-AUTH-011")
def test_o_admin_do_django_e_o_do_portal():
    assert isinstance(admin.site, AdminDoPortal)
    assert admin.site.name == "admin"


class ViewsDasRotas:
    """Iterator: as classes de view de todas as rotas."""

    def __init__(self, resolvedor):
        self.resolvedor = resolvedor

    def __iter__(self):
        for rota in self.resolvedor.url_patterns:
            if hasattr(rota, "url_patterns"):
                yield from ViewsDasRotas(rota)
            else:
                view = getattr(rota.callback, "view_class", None)
                yield view or getattr(rota.callback, "cls", None)


@pytest.mark.spec("API-AUTH-016")
def test_nenhuma_rota_recebe_usuario_e_senha_no_cabecalho():
    views = {view for view in ViewsDasRotas(get_resolver()) if view}
    com_senha = {
        view.__name__
        for view in views
        for classe in getattr(view, "authentication_classes", ())
        if issubclass(classe, BasicAuthentication)
    }

    # o portal tem centenas; o perfil isolado, umas trinta
    assert len(views) > 20
    assert com_senha == set()


@pytest.mark.portal
@pytest.mark.spec("API-AUTH-016")
@pytest.mark.parametrize("url", ["/api/enderecos.json", "/api/trecho.json/1"])
def test_enderecos_abrem_com_a_sessao(client, equipe, url):
    credencial = b64encode(f"equipe@exemplo.invalid:{SENHA}".encode()).decode()
    cabecalho = {"Authorization": f"Basic {credencial}"}

    assert client.get(url, headers=cabecalho).status_code == 403

    client.force_login(equipe)
    # o trecho 1 não existe no banco de teste
    assert client.get(url).status_code in (200, 404)


PERFIL, SENHA_NO_ADMIN = "/user/edit/", "/django-admin/password_change/"


@pytest.fixture
def trocar_a_senha(client):
    def trocar(url, atual="senha-errada"):
        return client.post(
            url,
            {
                "first_name": "Ana",
                "cropping": "",
                "old_password": atual,
                "new_password1": "outra-Senha-456",
                "new_password2": "outra-Senha-456",
            },
        )

    return trocar


@pytest.mark.spec("API-AUTH-017")
@pytest.mark.parametrize(
    "url, outra", [(PERFIL, SENHA_NO_ADMIN), (SENHA_NO_ADMIN, PERFIL)]
)
def test_troca_da_propria_senha_respeita_o_limite(
    client, trocar_a_senha, limite, equipe, url, outra
):
    client.force_login(equipe)
    for _ in range(limite):
        assert client.get(url).status_code == 200
        assert trocar_a_senha(url).status_code == 200

    # nem a senha certa é avaliada, e as duas telas dividem a contagem
    for tela in (url, outra):
        assert trocar_a_senha(tela, SENHA).status_code == 429
    equipe.refresh_from_db()
    assert equipe.check_password(SENHA)


@pytest.mark.spec("API-AUTH-017")
def test_troca_da_senha_conta_por_usuario_e_a_parte_do_login(
    client, django_user_model, trocar_a_senha, entrar, limite, equipe
):
    outra = django_user_model.objects.create_user(
        email="outra@exemplo.invalid", password=SENHA
    )
    client.force_login(equipe)
    for _ in range(limite + 1):
        trocar_a_senha(PERFIL)

    client.force_login(outra)
    assert trocar_a_senha(PERFIL).status_code == 200
    client.logout()
    assert entrar(TELA).status_code == 200
