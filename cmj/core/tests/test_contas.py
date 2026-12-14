"""Que contas cada um administra (docs/specs/core/contas.md)."""

import re
from unittest import mock

import pytest
from django.contrib.auth.models import Permission
from django.urls import reverse
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

from cmj.core.models import AreaTrabalho, OperadorAreaTrabalho
from sapl.base.models import OperadorAutor
from sapl.comissoes.models import TipoComissao

pytestmark = pytest.mark.django_db

SENHA, NOVA = "senha-Atual-123", "outra-Senha-456"
ADMIN = "/django-admin/core/user/"


@pytest.fixture
def conta(django_user_model):
    def cria(nome, *permissoes, **campos):
        usuario = django_user_model.objects.create_user(
            email=f"{nome}@exemplo.invalid", password=SENHA, first_name=nome
        )
        django_user_model.objects.filter(pk=usuario.pk).update(**campos)
        usuario.user_permissions.set(
            Permission.objects.filter(
                content_type__app_label="core", codename__in=permissoes
            )
        )
        return django_user_model.objects.get(pk=usuario.pk)

    return cria


@pytest.fixture
def operador(conta):
    """Administra contas, nas telas e no admin do Django, e não é superusuário."""
    return conta(
        "operador",
        "change_user",
        "delete_user",
        "detail_user",
        "list_user",
        is_staff=True,
    )


@pytest.fixture
def superusuario(conta):
    return conta("superusuario", is_superuser=True, is_staff=True)


@pytest.fixture
def alvos(conta):
    return {
        "superusuario": conta("alvo-super", is_superuser=True),
        "comum": conta("alvo-comum"),
    }


def _edicao(usuario, **campos):
    return {
        "email": usuario.email,
        "first_name": usuario.first_name,
        "last_name": "",
        "is_active": "True",
        "new_password1": NOVA,
        "new_password2": NOVA,
        **campos,
    }


def _url(acao, usuario):
    return reverse(f"cmj.core:user_{acao}", kwargs={"pk": usuario.pk})


@pytest.mark.spec("CORE-CTA-001")
@pytest.mark.parametrize(
    "quem, alvo, grava",
    [
        ("operador", "comum", True),
        ("operador", "superusuario", False),
        ("superusuario", "superusuario", True),
    ],
)
def test_edicao_na_tela_de_usuario(client, request, alvos, quem, alvo, grava):
    client.force_login(request.getfixturevalue(quem))
    usuario = alvos[alvo]

    abrir = client.get(_url("update", usuario))
    gravar = client.post(
        _url("update", usuario), _edicao(usuario, email="novo@exemplo.invalid")
    )

    usuario.refresh_from_db()
    assert abrir.status_code == (200 if grava else 403)
    assert gravar.status_code == (302 if grava else 403)
    assert usuario.check_password(NOVA) is grava
    assert (usuario.email == "novo@exemplo.invalid") is grava


@pytest.mark.spec("CORE-CTA-001")
@pytest.mark.parametrize("metodo", ["post", "delete"])
@pytest.mark.parametrize("alvo, exclui", [("comum", True), ("superusuario", False)])
def test_exclusao_na_tela_de_usuario(
    client, django_user_model, operador, alvos, alvo, exclui, metodo
):
    client.force_login(operador)

    resposta = getattr(client, metodo)(_url("delete", alvos[alvo]))

    assert resposta.status_code == (302 if exclui else 403)
    assert django_user_model.objects.filter(pk=alvos[alvo].pk).exists() is not exclui


@pytest.mark.spec("CORE-CTA-002")
@pytest.mark.parametrize("alvo, mostra", [("comum", True), ("superusuario", False)])
def test_detalhe_so_tem_os_botoes_que_funcionam(client, operador, alvos, alvo, mostra):
    client.force_login(operador)

    resposta = client.get(_url("detail", alvos[alvo]))

    assert resposta.status_code == 200
    html = resposta.content.decode()
    for acao in ("update", "delete"):
        assert (f'href="{_url(acao, alvos[alvo])}"' in html) is mostra


@pytest.mark.spec("CORE-CTA-003")
def test_admin_do_django_recusa_a_conta_de_superusuario(client, operador, alvos):
    client.force_login(operador)
    usuario = alvos["superusuario"]

    # a conta abre, só para leitura
    aberta = client.get(f"{ADMIN}{usuario.pk}/change/")
    assert aberta.status_code == 200
    assert 'name="_save"' not in aberta.content.decode()

    senha = client.post(
        f"{ADMIN}{usuario.pk}/password/",
        {"password1": NOVA, "password2": NOVA, "usable_password": "true"},
    )
    edicao = client.post(f"{ADMIN}{usuario.pk}/change/", {"email": "x@exemplo.invalid"})
    exclusao = client.post(f"{ADMIN}{usuario.pk}/delete/", {"post": "yes"})
    em_lote = client.post(
        ADMIN,
        {
            "action": "delete_selected",
            "_selected_action": [usuario.pk, alvos["comum"].pk],
            "post": "yes",
        },
    )

    assert [r.status_code for r in (senha, edicao, exclusao, em_lote)] == [403] * 4
    antes = usuario.email
    usuario.refresh_from_db()
    alvos["comum"].refresh_from_db()
    assert usuario.email == antes
    assert usuario.check_password(SENHA)


@pytest.mark.spec("CORE-CTA-003")
def test_admin_do_django_troca_a_senha_da_conta_comum(client, operador, alvos):
    client.force_login(operador)

    resposta = client.post(
        f"{ADMIN}{alvos['comum'].pk}/password/",
        {"password1": NOVA, "password2": NOVA, "usable_password": "true"},
    )

    assert resposta.status_code == 302
    alvos["comum"].refresh_from_db()
    assert alvos["comum"].check_password(NOVA)


@pytest.mark.spec("CORE-CTA-004")
@pytest.mark.parametrize("quem, muda", [("operador", False), ("superusuario", True)])
@pytest.mark.parametrize("propria", [True, False])
def test_so_superusuario_da_acesso_a_administracao(
    client, request, alvos, quem, muda, propria
):
    autor = request.getfixturevalue(quem)
    usuario = autor if propria else alvos["comum"]
    antes = (usuario.is_staff, usuario.is_superuser)
    client.force_login(autor)

    resposta = client.post(
        f"{ADMIN}{usuario.pk}/change/",
        {
            "email": usuario.email,
            "first_name": "Outro",
            "is_active": "on",
            "is_staff": "on",
            "is_superuser": "on",
            "date_joined_0": "01/01/2026",
            "date_joined_1": "00:00:00",
        },
    )

    assert resposta.status_code == 302
    usuario.refresh_from_db()
    # o restante do formulário é gravado
    assert usuario.first_name == "Outro"
    assert (usuario.is_staff, usuario.is_superuser) == ((True, True) if muda else antes)


@pytest.mark.spec("CORE-CTA-005")
def test_vinculo_de_login_social_e_so_de_superusuario(client, operador, superusuario):
    url = "/django-admin/social_django/usersocialauth/"
    operador.user_permissions.add(
        *Permission.objects.filter(content_type__app_label="social_django")
    )
    client.force_login(operador)
    for pagina in (url, f"{url}add/"):
        assert client.get(pagina).status_code == 403

    client.force_login(superusuario)
    for pagina in (url, f"{url}add/"):
        assert client.get(pagina).status_code == 200


MARCADO, LIMPO = "Ana <b>Lima</b>", "Ana bLima/b"


@pytest.fixture
def gravado(django_user_model):
    """O que está no banco, sem passar pelo model."""
    return lambda usuario: django_user_model.objects.values_list(
        "first_name", flat=True
    ).get(pk=usuario.pk)


@pytest.fixture
def nome_antigo(conta):
    """Gravado sem passar pelo ``save``, como um nome anterior à regra."""
    return conta("antigo", first_name=MARCADO, last_name="<i>")


@pytest.mark.spec("CORE-CTA-006")
def test_nome_e_gravado_sem_sinais_de_marcacao(client, conta, gravado):
    usuario = conta("comum")
    client.force_login(usuario)

    resposta = client.post(
        "/user/edit/", {"first_name": MARCADO, "last_name": "D'Ávila & Sá"}
    )

    assert resposta.status_code == 302
    usuario.refresh_from_db()
    assert gravado(usuario) == LIMPO
    assert usuario.last_name == "D'Ávila & Sá"


@pytest.mark.spec("CORE-CTA-006")
def test_nome_vindo_do_login_social_segue_a_mesma_regra(django_user_model, gravado):
    usuario = django_user_model.objects.create_user(
        email="social@exemplo.invalid", first_name=MARCADO
    )
    assert gravado(usuario) == LIMPO


@pytest.mark.spec("CORE-CTA-006")
def test_nome_ja_gravado_e_lido_sem_sinais_de_marcacao(gravado, nome_antigo):
    assert gravado(nome_antigo) == MARCADO
    assert nome_antigo.first_name == LIMPO
    assert nome_antigo.get_full_name() == f"{LIMPO} i"
    assert str(nome_antigo) == f"{LIMPO} i"


@pytest.mark.spec("CORE-CTA-006")
def test_gravacao_parcial_nao_grava_o_nome(django_user_model, gravado, nome_antigo):
    parcial = django_user_model.objects.only("email").get(pk=nome_antigo.pk)
    parcial.save()

    assert gravado(nome_antigo) == MARCADO
    nome_antigo.save()
    assert gravado(nome_antigo) == LIMPO


@pytest.mark.portal
@pytest.mark.spec("CORE-CTA-006", "CORE-CTA-007")
def test_telas_mostram_o_nome_como_texto(client, superusuario, nome_antigo):
    area = AreaTrabalho.objects.create(
        nome="Área <u>um</u>", owner=superusuario, modifier=superusuario
    )
    OperadorAreaTrabalho.objects.create(
        user=nome_antigo, areatrabalho=area, owner=superusuario, modifier=superusuario
    )
    client.force_login(superusuario)
    paginas = {
        "usuários": reverse("cmj.core:user_list"),
        "detalhe": _url("detail", nome_antigo),
        "edição": _url("update", nome_antigo),
        "exclusão": _url("delete", nome_antigo),
        "áreas": reverse("cmj.core:areatrabalho_list"),
        "operadores": reverse("cmj.core:areatrabalho_detail", args=[area.pk]),
    }

    html = {nome: client.get(url).content.decode() for nome, url in paginas.items()}

    for nome, conteudo in html.items():
        assert "<b>Lima" not in conteudo, nome
    assert f"{LIMPO} i<br><small>antigo@exemplo.invalid</small>" in html["usuários"]
    assert "<li>Área &lt;u&gt;um&lt;/u&gt;" in html["usuários"]
    assert f"<li>{LIMPO} i<br>" in html["áreas"]


@pytest.mark.spec("CORE-CTA-007")
def test_titulo_do_meu_perfil(client, nome_antigo):
    client.force_login(nome_antigo)

    html = client.get("/user/edit/").content.decode()

    assert f"{LIMPO} i <small>(antigo@exemplo.invalid)</small>" in html


# um atributo a mais, se as aspas do texto fecharem o do endereço
INJETADO = '" a="1" '
ATRIBUTO_CRIADO = re.compile(r'="[^"<>]*" a="1"')
ENDERECOS = {
    "audio": f"https://a.b/{INJETADO}.mp3",
    "video": f"https://a.b/{INJETADO}.mp4",
    "youtube": f"https://youtu.be/{INJETADO}",
    "facebook": f"facebook.com/videos/{INJETADO}",
    "link": f"https://a.b/{INJETADO}",
}


@pytest.mark.portal
@pytest.mark.spec("CORE-CTA-011")
@pytest.mark.parametrize(
    "tipo, elemento",
    [
        ("audio", '<source src="https://a.b/&quot; a=&quot;1&quot; .mp3"'),
        ("video", '<source src="https://a.b/&quot; a=&quot;1&quot; .mp4"'),
        ("youtube", 'src="https://www.youtube.com/embed/&quot; a='),
        ("facebook", 'data-href="facebook.com/videos/&quot; a='),
        ("link", '<a href="https://a.b/&quot; a=&quot;1&quot;'),
    ],
)
def test_nome_com_cara_de_endereco_nao_cria_atributo(
    client, superusuario, conta, tipo, elemento
):
    alvo = conta("alvo", first_name=ENDERECOS[tipo])
    client.force_login(superusuario)

    html = client.get(_url("detail", alvo)).content.decode()

    assert elemento in html
    assert not ATRIBUTO_CRIADO.search(html)


@pytest.mark.portal
@pytest.mark.spec("CORE-CTA-011")
def test_endereco_comum_continua_link_no_detalhe(client, superusuario, conta):
    alvo = conta("alvo", first_name="https://a.b/?c=1&d=2")
    client.force_login(superusuario)

    html = client.get(_url("detail", alvo)).content.decode()

    endereco = "https://a.b/?c=1&amp;d=2"
    assert f'<a href="{endereco}"> {endereco} </a>' in html


@pytest.mark.portal
@pytest.mark.spec("CORE-CTA-011")
def test_endereco_na_lista_do_crud_nao_cria_atributo(client, superusuario):
    TipoComissao.objects.create(
        sigla="T", natureza="T", nome=f"{ENDERECOS['link']}<b>n</b>"
    )
    client.force_login(superusuario)

    html = client.get(reverse("sapl.comissoes:tipocomissao_list")).content.decode()

    assert '<a href="https://a.b/&quot; a=&quot;1&quot;' in html
    assert not ATRIBUTO_CRIADO.search(html)
    assert "<b>n</b>" not in html


@pytest.mark.spec("CORE-CTA-008")
def test_endereco_de_confirmacao_de_email_nao_existe(client, conta):
    desligada = conta("desligada", is_active=False)
    uid = urlsafe_base64_encode(force_bytes(desligada.pk))

    resposta = client.get(f"/email/validate/{uid}/1-1")

    assert resposta.status_code == 404
    desligada.refresh_from_db()
    assert desligada.is_active is False


@pytest.mark.portal
@pytest.mark.spec("CORE-CTA-009")
def test_email_de_recuperacao_leva_ao_endereco_do_portal(
    client, conta, settings, mailoutbox
):
    settings.BASE_URL = "https://portal.exemplo.invalid"
    conta("comum")

    with mock.patch("cmj.mixins.recaptcha_confirmado", return_value=True):
        resposta = client.post(
            reverse("cmj.core:recuperar_senha_email"),
            {"email": "comum@exemplo.invalid", "g-recaptcha-response": "ok"},
            HTTP_HOST="outro.exemplo.invalid",
        )

    assert resposta.status_code == 302
    (mensagem,) = mailoutbox
    html = mensagem.alternatives[0][0]
    assert f'href="{settings.BASE_URL}/user/recuperar-senha/' in html
    for texto in (mensagem.subject, mensagem.body, html):
        assert "outro.exemplo.invalid" not in texto


@pytest.mark.spec("CORE-CTA-010")
def test_email_com_sinais_de_marcacao_e_recusado(client, superusuario, alvos):
    client.force_login(superusuario)
    usuario, antes = alvos["comum"], alvos["comum"].email

    tela = client.post(
        _url("update", usuario), _edicao(usuario, email='"<b>x"@exemplo.invalid')
    )
    admin = client.post(
        f"{ADMIN}{usuario.pk}/change/", {"email": '"<b>x"@exemplo.invalid'}
    )

    for resposta in (tela, admin):
        assert resposta.status_code == 200
        assert "não pode ter os sinais &lt; e &gt;" in resposta.content.decode()
    usuario.refresh_from_db()
    assert usuario.email == antes


@pytest.mark.spec("CORE-CTA-007")
def test_email_ja_gravado_sai_como_texto(client, superusuario, conta):
    usuario = conta("antigo", email='"<b>x"@exemplo.invalid', first_name="")
    client.force_login(superusuario)

    html = client.get(_url("detail", usuario)).content.decode()

    assert "&lt;b&gt;x" in html
    assert "<b>x" not in html
    for operador in (OperadorAreaTrabalho(user=usuario), OperadorAutor(user=usuario)):
        assert "<" not in operador.user_name
