"""Shell e login do perfil ``isolado``: ``_templates/isolado/`` (docs/specs/infra/perfis.md)."""

import re

import pytest
from django.contrib.auth.models import AnonymousUser, Group, Permission
from django.core.exceptions import PermissionDenied
from django.template.loader import get_template, render_to_string
from django_ratelimit.exceptions import Ratelimited

from cmj.core.tests.processo_com_perfil import RAIZ
from cmj.core.tests.telas_do_isolado import Tela, isolado  # noqa: F401
from cmj.core.views_acesso_negado import PaginaDeAcessoNegado
from cmj.globalrules import GROUP_DRAFT_OPERADOR, GROUP_SOCIAL_USERS

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("isolado")]

SENHA = "senha-de-teste-123"


@pytest.fixture
def usuario(django_user_model):
    """Uma conta sem grupo algum, nem o de login social, que a criação acrescenta."""
    usuario = django_user_model.objects.create_user(
        email="ana@exemplo.invalid", password=SENHA, first_name="Ana", last_name="Lima"
    )
    usuario.groups.clear()
    return usuario


def permitir(usuario, *permissoes):
    for permissao in permissoes:
        app, codigo = permissao.split(".")
        usuario.user_permissions.add(
            Permission.objects.get(content_type__app_label=app, codename=codigo)
        )


class TestBase:
    BLOCK = re.compile(r"{%\s*block (\w+)")

    @classmethod
    def _blocks(cls, pasta):
        return set(
            cls.BLOCK.findall((RAIZ / "_templates" / pasta / "base.html").read_text())
        )

    @pytest.mark.spec("INFRA-PRF-052")
    def test_tem_todos_os_blocks_da_do_portal(self):
        """As telas do v2018 preenchem os blocks: o que faltasse aqui sumiria sem erro."""
        assert self._blocks("v2018") - self._blocks("isolado") == set()

    @pytest.mark.spec("INFRA-PRF-035", "INFRA-PRF-052")
    @pytest.mark.parametrize(
        "nome",
        [
            "base.html",
            "base_header.html",
            "navbar_principal.html",
            "base_footer.html",
            "core/user/login_portlet.html",
            "crud/confirm_delete.html",
            "crud/detail_column_widget.html",
            "403.html",
            "404.html",
        ],
    )
    def test_os_templates_do_shell_sao_os_proprios(self, nome):
        assert get_template(nome).origin.name == str(
            RAIZ / "_templates" / "isolado" / nome
        )


class TestLogin:
    @pytest.mark.spec("INFRA-PRF-053", "INFRA-PRF-055")
    def test_a_tela_so_oferece_email_e_senha(self, client):
        tela = Tela(client.get("/login/", {"next": "/arqadmin/classe"}))

        assert tela.status == 200
        assert 'name="username"' in tela.html and 'name="password"' in tela.html
        assert '<input type="hidden" name="next" value="/arqadmin/classe">' in tela.html
        assert "recuperar-senha" not in tela.html
        assert "google" not in tela.html.lower()
        assert "redes sociais" not in tela.html
        assert tela.menu is None
        assert tela.de_fora == []

    @pytest.mark.spec("INFRA-PRF-055", "INFRA-PRF-040")
    def test_quem_entra_chega_ao_trabalho_e_quem_sai_volta_ao_login(
        self, client, usuario
    ):
        entrou = client.post("/login/", {"username": usuario.email, "password": SENHA})
        assert (entrou.status_code, entrou.url) == (302, "/")
        assert client.get("/").url == "/v6/draft"

        saiu = client.post("/logout/", follow=True)
        assert [url for url, _status in saiu.redirect_chain] == ["/", "/login/"]
        assert saiu.status_code == 200

    @pytest.mark.spec("INFRA-PRF-055")
    def test_senha_errada_volta_a_tela_com_o_aviso(self, client, usuario):
        tela = Tela(
            client.post("/login/", {"username": usuario.email, "password": "errada"})
        )

        assert tela.status == 200
        assert "Usuário e/ou Senha inválidos." in tela.html


class TestMenu:
    TODOS = {
        "draft.list_draft": "/v6/draft",
        "core.list_user": "/sistema/usuario",
        "base.list_appconfig": "/sistema/auditlog/",
    }

    @pytest.mark.spec("INFRA-PRF-054")
    @pytest.mark.parametrize("permissao", TODOS)
    def test_cada_item_segue_a_permissao_da_tela(self, client, usuario, permissao):
        permitir(usuario, permissao)
        client.force_login(usuario)

        assert Tela(client.get("/user/edit/")).menu == [self.TODOS[permissao]]
        if permissao != "draft.list_draft":
            assert client.get(self.TODOS[permissao]).status_code == 200

    @pytest.mark.spec("INFRA-PRF-054")
    def test_quem_nao_tem_permissao_ve_o_menu_vazio(self, client, usuario):
        client.force_login(usuario)

        tela = Tela(client.get("/user/edit/"))

        assert tela.menu == []
        assert 'action="/logout/"' in tela.html
        assert 'href="/user/edit/"' in tela.html
        assert "Ana Lima" in tela.html

    @pytest.mark.spec("INFRA-PRF-054")
    def test_a_equipe_ve_a_administracao(self, client, usuario):
        usuario.is_staff = True
        usuario.save()
        client.force_login(usuario)

        assert Tela(client.get("/user/edit/")).menu == ["/django-admin/"]

    @pytest.mark.spec("INFRA-PRF-054")
    def test_o_superusuario_ve_tudo(self, admin_client):
        menu = Tela(admin_client.get("/user/edit/")).menu

        assert menu[-4:] == [*self.TODOS.values(), "/django-admin/"]


class TestTelasDeApoio:
    @pytest.mark.spec("INFRA-PRF-036", "INFRA-PRF-052", "INFRA-PRF-053")
    @pytest.mark.parametrize(
        "endereco",
        [
            "/user/edit/",
            "/sistema/usuario",
            "/sistema/usuario/create",
            "/sistema/usuario/{pk}",
            "/sistema/usuario/{pk}/edit",
            "/sistema/usuario/{pk}/delete",
            "/sistema/auditlog/",
            "/sistema/auditlog/?operation=C",
            "/django-admin/",
            "/django-admin/core/user/",
        ],
    )
    def test_abrem_sem_nada_de_fora(self, admin_client, usuario, endereco):
        tela = Tela(admin_client.get(endereco.format(pk=usuario.pk)))

        assert tela.status == 200
        assert tela.de_fora == []

    @pytest.mark.spec("INFRA-PRF-057")
    def test_abrir_as_telas_nao_poe_a_conta_no_grupo_de_login_social(
        self, client, usuario
    ):
        permitir(usuario, *TestMenu.TODOS)
        usuario.groups.add(Group.objects.get(name=str(GROUP_DRAFT_OPERADOR)))
        client.force_login(usuario)

        for endereco in ("/user/edit/", "/sistema/usuario", "/v6/draft", "/nada"):
            client.get(endereco)

        assert not usuario.groups.filter(name=str(GROUP_SOCIAL_USERS)).exists()
        assert usuario.groups.count() == 1

    @pytest.mark.spec("INFRA-PRF-053")
    @pytest.mark.parametrize(
        "nome",
        [
            "https://a.invalid/a.mp3",
            "https://a.invalid/a.mp4",
            "youtu.be/abcdefghijk",
            "https://facebook.com/x/videos",
        ],
    )
    def test_nome_que_parece_endereco_fica_como_texto(
        self, admin_client, usuario, nome
    ):
        usuario.first_name = nome
        usuario.save()

        html = Tela(admin_client.get(f"/sistema/usuario/{usuario.pk}")).html
        campo = html.partition('id="div_id_first_name"')[2].partition("</p>")[2]

        assert campo.partition("</div>")[0].split(">")[-1] == nome
        assert not re.search(r"<(audio|video|source|iframe)\b", html)

    @pytest.mark.spec("INFRA-PRF-053")
    def test_o_nome_e_o_aviso_saem_como_texto(self, admin_client, rf, usuario):
        type(usuario).objects.filter(pk=usuario.pk).update(first_name="<b>Ana</b>")

        for tela in ("", "/edit", "/delete"):
            html = Tela(admin_client.get(f"/sistema/usuario/{usuario.pk}{tela}")).html
            assert "<b>Ana</b>" not in html

        pedido = rf.get("/")
        pedido.user = usuario
        aviso = [
            type("Aviso", (), {"tags": "error", "__str__": lambda s: "<b>x</b>"})()
        ]
        html = get_template("base.html").render({"messages": aviso}, pedido)
        assert "&lt;b&gt;x&lt;/b&gt;" in html
        assert "alert-danger" in html


class TestErros:
    @pytest.mark.spec("INFRA-PRF-056")
    @pytest.mark.parametrize("entrou", [False, True], ids=["anonimo", "superusuario"])
    def test_a_pagina_que_nao_existe(self, client, admin_user, entrou):
        if entrou:
            client.force_login(admin_user)

        tela = Tela(client.get("/materia"))

        assert tela.status == 404
        assert "O endereço pedido não existe neste servidor." in tela.html
        assert ('href="/login/"' in tela.html) is not entrou
        assert tela.de_fora == []

    @pytest.mark.spec("INFRA-PRF-045", "INFRA-PRF-056")
    def test_a_falta_de_permissao(self, client, usuario):
        client.force_login(usuario)

        tela = Tela(client.get("/sistema/usuario"))

        assert tela.status == 403
        assert "A sua conta não tem permissão para abrir esta página." in tela.html
        assert 'action="/logout/"' in tela.html
        assert tela.de_fora == []

    @pytest.mark.spec("INFRA-PRF-056")
    def test_quem_nao_entrou_vai_para_o_login_sem_saber_o_motivo(self, rf):
        pedido = rf.get("/arqadmin/classe/1", {"view": "tree"})
        pedido.user = AnonymousUser()

        resposta = PaginaDeAcessoNegado()(pedido, PermissionDenied("Arquivado"))

        assert resposta.status_code == 302
        assert resposta.url == "/login/?next=/arqadmin/classe/1%3Fview%3Dtree"
        assert b"Arquivado" not in resposta.content

    @pytest.mark.spec("INFRA-PRF-056")
    def test_o_motivo_da_recusa_aparece_como_texto(self, rf, usuario):
        pedido = rf.get("/arqadmin/classe")
        pedido.user = usuario

        html = PaginaDeAcessoNegado()(
            pedido, PermissionDenied("Arquivado <b>já</b>")
        ).content.decode()

        assert "Arquivado &lt;b&gt;já&lt;/b&gt;" in html

    @pytest.mark.spec("INFRA-PRF-045")
    def test_o_resto_segue_como_no_portal(self, rf, usuario):
        pedido = rf.get("/login/")
        sem_usuario = PaginaDeAcessoNegado()(pedido)
        assert (sem_usuario.status_code, sem_usuario.content) == (403, b"Forbidden")

        pedido.user = usuario
        excesso = PaginaDeAcessoNegado()(pedido, Ratelimited())
        assert excesso.status_code == 429
        assert excesso["Retry-After"]


class TestTelaDoV6:
    @pytest.mark.spec("INFRA-PRF-062")
    def test_a_pagina_do_draft_diz_o_perfil(self, client):
        html = client.get("/v6/draft").content.decode()

        assert html.count('data-perfil="isolado"') == 1

    @pytest.mark.spec("INFRA-PRF-062")
    @pytest.mark.parametrize("nome", ["completo", "publico"])
    @pytest.mark.parametrize(
        "template", ["base_v6.html", "painelset/app_vue_painel.html"]
    )
    def test_no_portal_o_perfil_e_o_dele(self, rf, settings, template, nome):
        settings.NOME_DO_PERFIL = nome
        pedido = rf.get("/v6/")
        pedido.user = AnonymousUser()

        html = render_to_string(template, request=pedido)

        assert html.count(f'data-perfil="{nome}"') == 1
