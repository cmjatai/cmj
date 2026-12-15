"""Fumaça do perfil ``publico``: o portal sem o arq, com as tabelas e as rotas dele mesmo
(docs/specs/infra/perfis.md).

O perfil é escolhido na carga, e por isso estes testes só rodam num pytest dele:

    PERFIL_DE_IMPLANTACAO=publico python -m pytest cmj/core/tests/test_perfil_publico.py
"""

import pytest
from django.apps import apps
from django.conf import settings
from django.contrib.auth.models import Group
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.db.migrations.loader import MigrationLoader
from django.urls import NoReverseMatch, reverse
from rest_framework.test import APIClient

from cmj.draft.models import Draft, DraftMidia
from cmj.draft.tests.conftest import pdf
from cmj.globalrules import GROUP_ARQ_OPERADOR, GROUP_DRAFT_OPERADOR

pytestmark = [
    pytest.mark.django_db,
    pytest.mark.skipif(
        settings.NOME_DO_PERFIL != "publico",
        reason="só no perfil: PERFIL_DE_IMPLANTACAO=publico python -m pytest",
    ),
]


@pytest.fixture
def usuario_do_draft(django_user_model):
    usuario = django_user_model.objects.create_user(
        email="ana@exemplo.invalid", password="senha-de-teste-123"
    )
    # o grupo vem do post_migrate, com as regras que este perfil carregou
    usuario.groups.add(Group.objects.get(name=str(GROUP_DRAFT_OPERADOR)))
    return usuario


class TestSemOArq:
    @pytest.mark.spec("INFRA-PRF-020")
    def test_o_app_nao_esta_no_registro(self):
        assert not apps.is_installed("cmj.arq")
        assert "arq" not in apps.app_configs
        assert settings.MODULOS_ATIVOS == ()
        assert list(settings.HAYSTACK_CONNECTIONS) == ["default"]

    @pytest.mark.spec("INFRA-PRF-009", "INFRA-PRF-020")
    def test_do_arq_so_ha_as_tabelas_do_draft(self):
        tabelas = connection.introspection.table_names()

        assert [tabela for tabela in sorted(tabelas) if tabela.startswith("arq_")] == [
            "arq_draft",
            "arq_draftmidia",
        ]

    @pytest.mark.spec("INFRA-PRF-021")
    @pytest.mark.parametrize("entrou", [False, True], ids=["anonimo", "superusuario"])
    @pytest.mark.parametrize(
        "endereco",
        [
            "/arqadmin/classe",
            "/arqadmin/pesquisa/",
            "/arqadmin/1/doc/1",
            "/api/arq/arqclasse/",
            "/api/arq/arqdoc/",
            "/api/arq/arqdoc/1/",
            "/api/arq/arqdoc/1/arquivo/",
            "/api/arq/draft/",
        ],
    )
    def test_as_rotas_do_arq_respondem_404(self, client, admin_user, endereco, entrou):
        if entrou:
            client.force_login(admin_user)

        assert client.get(endereco).status_code == 404

    @pytest.mark.spec("INFRA-PRF-021")
    def test_o_nome_das_rotas_do_arq_nao_existe(self):
        with pytest.raises(NoReverseMatch):
            reverse("cmj.arq:arqclasse_list")

    @pytest.mark.spec("INFRA-PRF-021")
    def test_o_banco_novo_nasce_sem_o_grupo_do_arq(self):
        grupos = set(Group.objects.values_list("name", flat=True))

        assert str(GROUP_DRAFT_OPERADOR) in grupos
        assert str(GROUP_ARQ_OPERADOR) not in grupos

    @pytest.mark.spec("INFRA-PRF-020")
    def test_as_migrations_nao_dependem_do_arq(self, settings):
        """O pytest roda sem migrations: a dependência de um app ausente só apareceria no
        ``migrate`` da subida."""
        settings.MIGRATION_MODULES = {}
        grafo = MigrationLoader(None).graph

        assert ("draft", "0001_initial") in grafo.nodes
        assert [app for app, _nome in grafo.nodes if app == "arq"] == []


class TestOPortalNoAr:
    @pytest.mark.spec("INFRA-PRF-008")
    def test_a_versao_diz_que_e_o_publico(self, client):
        conteudo = client.get("/api/version").json()

        assert (conteudo["perfil"], conteudo["modulos"]) == ("publico", [])

    @pytest.mark.spec("INFRA-PRF-021")
    def test_o_esquema_da_api_e_gerado_sem_o_arq(self, client):
        resposta = client.get("/api/schema/", {"format": "json"})
        assert resposta.status_code == 200

        rotas = resposta.json()["paths"]
        assert "/api/draft/draft/" in rotas
        assert "/api/materia/materialegislativa/" in rotas
        assert [rota for rota in rotas if rota.startswith("/api/arq/")] == []

    @pytest.mark.spec("INFRA-PRF-020")
    @pytest.mark.parametrize(
        "endereco", ["/", "/login/", "/comissao", "/diariooficial", "/loa", "/health/"]
    )
    def test_as_telas_publicas_respondem(self, client, endereco):
        assert client.get(endereco).status_code == 200

    @pytest.mark.spec("INFRA-PRF-022")
    @pytest.mark.parametrize(
        "endereco",
        [
            "/message",
            "/sistema/",
            "/sistema/usuario",
            "/django-admin/",
            "/estatisticas",
        ],
    )
    def test_as_telas_do_superusuario_respondem_sem_o_arq(self, admin_client, endereco):
        resposta = admin_client.get(endereco)

        assert resposta.status_code == 200
        html = resposta.content.decode()
        assert "arqadmin" not in html
        assert "cmj.arq:" not in html

    @pytest.mark.spec("INFRA-PRF-022")
    def test_o_menu_do_superusuario_continua_com_o_draft(self, admin_client):
        html = admin_client.get("/message").content.decode()

        assert 'href="/v6/draft"' in html
        assert "Receber Proposições" in html


class TestDraft:
    @pytest.mark.spec("INFRA-PRF-020")
    def test_o_usuario_do_draft_cria_envia_e_exclui(
        self, usuario_do_draft, settings, tmp_path
    ):
        settings.MEDIA_ROOT = str(tmp_path)
        cliente = APIClient()
        cliente.force_login(usuario_do_draft)

        assert cliente.get("/v6/draft").status_code == 200
        criado = cliente.post("/api/draft/draft/", {"descricao": "Um"}, format="json")
        assert criado.status_code == 201, criado.content
        rota = f"/api/draft/draft/{criado.json()['id']}/"
        envio = cliente.post(
            f"{rota}uploadfiles/",
            {"arquivos": [SimpleUploadedFile("a.pdf", pdf(1), "application/pdf")]},
        )
        assert envio.status_code == 200, envio.content
        midia = DraftMidia.objects.get(draft_id=criado.json()["id"])
        arquivo = cliente.get(f"/api/draft/draftmidia/{midia.pk}/arquivo/")
        assert arquivo.status_code == 200

        assert cliente.delete(rota).status_code == 204
        assert not Draft.objects.exists()
