"""O Draft como app próprio: tabelas, migrations, permissões, rotas e menus
(docs/specs/draft/draft.md, ARQ-DFT-140 a 149)."""

import importlib

import pymupdf
import pytest
from django.apps import apps
from django.conf import settings
from django.contrib.auth.models import Group, Permission
from django.contrib.contenttypes.models import ContentType
from django.core.files.base import ContentFile
from django.db import connection
from django.db.migrations.loader import MigrationLoader
from django.test import Client
from django.urls import NoReverseMatch, reverse
from model_bakery import baker
from rest_framework.test import APIClient

from cmj.core.models import AuditLog
from cmj.draft.models import Draft, DraftMidia, draftmidia_path
from cmj.globalrules import GROUP_ARQ_OPERADOR, GROUP_DRAFT_OPERADOR
from cmj.globalrules.apps import signal_post_migrate_update_groups_cmj

pytestmark = [pytest.mark.django_db]

MODELS = ("draft", "draftmidia")
BASICAS = ("list", "detail", "add", "change", "delete")

# o arq é módulo opcional (docs/specs/infra/perfis.md)
com_o_arq = pytest.mark.skipif(
    not apps.is_installed("cmj.arq"), reason="o perfil de implantação não tem o arq"
)

migration = importlib.import_module("cmj.draft.migrations.0001_initial")
limpeza = importlib.import_module("cmj.draft.migrations.0002_limpeza_da_troca_de_app")


@pytest.fixture(autouse=True)
def tipos_sem_cache():
    """O cache dos tipos de conteúdo é do processo e não volta com a transação do teste."""
    ContentType.objects.clear_cache()
    yield
    ContentType.objects.clear_cache()


@pytest.fixture
def usuario_do_grupo(django_user_model):
    def cria(grupo):
        signal_post_migrate_update_groups_cmj(apps.get_app_config("globalrules"))
        user = django_user_model.objects.create_user(
            email="ana@exemplo.invalid", password="senha-de-teste-123"
        )
        user.groups.add(Group.objects.get(name=grupo))
        return user

    return cria


def permissoes_de_draft(**filtro):
    return set(
        Permission.objects.filter(content_type__model__in=MODELS, **filtro).values_list(
            "content_type__app_label", "codename"
        )
    )


# App, tabelas e ordem das migrations


@pytest.mark.spec("ARQ-DFT-140")
def test_draft_e_midia_sao_do_app_proprio():
    assert Draft._meta.label == "draft.Draft"
    assert DraftMidia._meta.label == "draft.DraftMidia"


@com_o_arq
@pytest.mark.spec("ARQ-DFT-140")
def test_o_draft_e_instalado_antes_do_arq():
    assert {m._meta.model_name for m in apps.get_app_config("arq").get_models()} == {
        "arqclasse",
        "arqdoc",
    }
    ordem = list(settings.INSTALLED_APPS)
    assert ordem.index("cmj.draft") < ordem.index("cmj.arq")


@pytest.mark.spec("ARQ-DFT-141")
def test_tabelas_conservam_o_nome():
    assert Draft._meta.db_table == "arq_draft"
    assert DraftMidia._meta.db_table == "arq_draftmidia"


@pytest.mark.spec("ARQ-DFT-141")
def test_pasta_dos_arquivos_conserva_o_nome(django_user_model):
    draft = baker.make(Draft, owner=baker.make(django_user_model))
    caminho = draftmidia_path(DraftMidia(pk=7, draft=draft), "a.pdf")
    pasta = f"cmj/private/draftmidia/{draft.owner_id}/{draft.pk}"
    assert caminho == f"./{pasta}/000000007.pdf"


@pytest.mark.spec("ARQ-DFT-141")
def test_migration_cria_as_tabelas_so_se_faltarem(django_user_model):
    dono = baker.make(django_user_model)
    midia = baker.make(DraftMidia, draft=baker.make(Draft, owner=dono))

    with connection.schema_editor() as editor:
        migration.cria_tabelas_que_faltam(apps, editor)
    assert DraftMidia.objects.get() == midia

    with connection.cursor() as cursor:
        cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")
        cursor.execute("DROP TABLE arq_draftmidia, arq_draft")
    with connection.schema_editor() as editor:
        migration.cria_tabelas_que_faltam(apps, editor)
    assert not DraftMidia.objects.exists()
    assert baker.make(DraftMidia, draft=baker.make(Draft, owner=dono)).pk


@com_o_arq
@pytest.mark.spec("ARQ-DFT-141")
def test_migrations_da_troca_nao_alteram_tabela(settings):
    settings.MIGRATION_MODULES = {}
    grafo = MigrationLoader(None).graph
    plano = grafo.forwards_plan(("draft", "0001_initial"))
    saida = ("arq", "0004_draft_em_app_proprio")
    assert plano.index(saida) < plano.index(("draft", "0001_initial"))

    so_de_estado = [*grafo.nodes[saida].operations, migration.Migration.operations[0]]
    assert [op.database_operations for op in so_de_estado] == [[], []]


# Tipos de conteúdo, permissões e auditoria na troca


class BaseAnterior:
    """Os tipos de conteúdo do Draft ainda no arq, com quem aponta para eles."""

    def __init__(self, user):
        self.user = user
        self.tipos = {}
        for nome in MODELS:
            tipo = ContentType.objects.get(app_label="draft", model=nome)
            ContentType.objects.filter(pk=tipo.pk).update(app_label="arq")
            self.tipos[nome] = tipo.pk
        self.permissao = Permission.objects.get(
            content_type_id=self.tipos["draft"], codename="list_draft"
        )
        user.user_permissions.add(self.permissao)
        self.registro = self.audita(self.tipos["draft"])

    def audita(self, tipo_id, app_name="arq"):
        return AuditLog.objects.create(
            content_type_id=tipo_id,
            object_id=1,
            app_name=app_name,
            model_name="draft",
            operation="C",
            obj=[],
            obj_id=1,
        )

    def repete_tipo(self, app_label):
        """O que um processo da outra versão do código cria ao gravar e ao migrar."""
        repetido = ContentType.objects.create(app_label=app_label, model="draft")
        permissao = Permission.objects.create(
            content_type=repetido, codename="list_draft", name="lista"
        )
        Group.objects.create(name=f"grupo de {app_label}").permissions.add(permissao)
        return repetido, self.audita(repetido.pk, app_name=app_label)

    def tipos_em(self, app_label):
        tipos = ContentType.objects.filter(app_label=app_label, model__in=MODELS)
        return dict(tipos.values_list("model", "pk"))

    def tem_permissao(self, permissao):
        # o usuário é lido de novo: as permissões dele ficam guardadas no objeto
        return type(self.user).objects.get(pk=self.user.pk).has_perm(permissao)


@pytest.fixture
def base_anterior(django_user_model):
    return BaseAnterior(baker.make(django_user_model, is_active=True))


def troca(funcao):
    with connection.schema_editor() as editor:
        funcao(apps, editor)


@pytest.mark.spec("ARQ-DFT-142", "ARQ-DFT-144")
def test_troca_renomeia_os_tipos_e_conserva_permissoes_e_auditoria(base_anterior):
    assert base_anterior.tem_permissao("arq.list_draft")

    troca(migration.tipos_para_o_draft)

    assert base_anterior.tipos_em("draft") == base_anterior.tipos
    assert base_anterior.tipos_em("arq") == {}
    assert base_anterior.tem_permissao("draft.list_draft")
    assert not base_anterior.tem_permissao("arq.list_draft")
    base_anterior.registro.refresh_from_db()
    assert base_anterior.registro.content_type_id == base_anterior.tipos["draft"]
    assert base_anterior.registro.app_name == "arq"

    troca(migration.tipos_para_o_arq)

    assert base_anterior.tipos_em("arq") == base_anterior.tipos
    assert base_anterior.tipos_em("draft") == {}
    assert base_anterior.tem_permissao("arq.list_draft")


@pytest.mark.spec("ARQ-DFT-142")
@pytest.mark.parametrize("sentido", ["ida", "volta"])
def test_tipo_repetido_da_lugar_ao_que_fica(base_anterior, sentido):
    de, para = ("arq", "draft") if sentido == "ida" else ("draft", "arq")
    if sentido == "volta":
        troca(migration.tipos_para_o_draft)
    repetido, registro = base_anterior.repete_tipo(para)

    troca(
        migration.tipos_para_o_draft if sentido == "ida" else migration.tipos_para_o_arq
    )

    assert base_anterior.tipos_em(para) == base_anterior.tipos
    assert base_anterior.tipos_em(de) == {}
    assert not ContentType.objects.filter(pk=repetido.pk).exists()
    registro.refresh_from_db()
    assert registro.content_type_id == base_anterior.tipos["draft"]
    assert base_anterior.tem_permissao(f"{para}.list_draft")


@pytest.mark.spec("ARQ-DFT-142")
def test_base_nova_sem_tipos_nao_muda():
    ContentType.objects.filter(model__in=MODELS).delete()
    troca(migration.tipos_para_o_draft)
    assert not ContentType.objects.filter(model__in=MODELS).exists()


@pytest.mark.spec("ARQ-DFT-144")
def test_gravacao_nova_vai_para_a_auditoria_com_o_app_novo(django_user_model):
    draft = Draft.objects.create(owner=baker.make(django_user_model), descricao="x")
    registro = AuditLog.objects.get(model_name="draft", obj_id=draft.pk)
    assert registro.app_name == "draft"
    assert registro.content_object == draft


# Permissões dos grupos e menus


@pytest.fixture
def navegador():
    """Visitante das telas do portal: o ``client`` daqui é o da API, já com usuário."""
    return Client()


@pytest.mark.spec("ARQ-DFT-001", "ARQ-DFT-140")
@pytest.mark.parametrize(
    "grupo, acoes",
    [
        (GROUP_DRAFT_OPERADOR, BASICAS),
        pytest.param(GROUP_ARQ_OPERADOR, (*BASICAS, "view"), marks=com_o_arq),
    ],
)
def test_grupos_recebem_as_permissoes_do_app_proprio(usuario_do_grupo, grupo, acoes):
    esperadas = {("draft", f"{acao}_{model}") for acao in acoes for model in MODELS}
    Group.objects.get_or_create(name=grupo)[0].permissions.clear()
    user = usuario_do_grupo(grupo)

    assert permissoes_de_draft(group__name=grupo) == esperadas
    assert user.has_perms([f"draft.{codename}" for _app, codename in esperadas])


@pytest.mark.spec("ARQ-DFT-004")
@pytest.mark.parametrize(
    "grupo, links",
    [(GROUP_DRAFT_OPERADOR, 1), pytest.param(GROUP_ARQ_OPERADOR, 2, marks=com_o_arq)],
)
def test_menus_levam_ao_draft(navegador, usuario_do_grupo, grupo, links):
    navegador.force_login(usuario_do_grupo(grupo))
    html = navegador.get("/message").content.decode()
    assert html.count('href="/v6/draft"') == links
    assert "/v6/arq" not in html


@pytest.mark.spec("ARQ-DFT-004", "ARQ-DFT-140")
def test_permissao_avulsa_do_draft_basta_para_o_menu(navegador, django_user_model):
    user = baker.make(django_user_model, is_active=True)
    user.user_permissions.add(
        Permission.objects.get(content_type__app_label="draft", codename="list_draft")
    )
    navegador.force_login(user)
    html = navegador.get("/message").content.decode()
    assert html.count('href="/v6/draft"') == 1
    assert "/arqadmin/" not in html


@pytest.mark.spec("ARQ-DFT-004")
def test_menus_nao_levam_ao_draft_quem_nao_o_usa(navegador, django_user_model):
    navegador.force_login(baker.make(django_user_model, is_active=True))
    html = navegador.get("/message").content.decode()
    assert "/v6/draft" not in html
    assert "/v6/arq" not in html


# Rotas


@pytest.fixture
def cliente_do_draft(usuario_do_grupo):
    user = usuario_do_grupo(GROUP_DRAFT_OPERADOR)
    cliente = APIClient()
    cliente.force_authenticate(user)
    cliente.user = user
    return cliente


@pytest.mark.spec("ARQ-DFT-140", "ARQ-DFT-148")
def test_rotas_atendem_o_usuario_do_draft(cliente_do_draft):
    criado = cliente_do_draft.post(
        "/api/draft/draft/", {"descricao": "Um"}, format="json"
    ).json()
    draft = Draft.objects.get(owner=cliente_do_draft.user)
    midia = baker.make(DraftMidia, draft=draft, arquivo="nao-existe.pdf")

    assert criado["id"] == draft.pk
    lista = cliente_do_draft.get("/api/draft/draft/").json()["results"]
    assert [item["id"] for item in lista] == [draft.pk]
    midias = cliente_do_draft.get(f"/api/draft/draftmidia/?draft={draft.pk}").json()
    assert [item["id"] for item in midias["results"]] == [midia.pk]
    assert midias["results"][0]["arquivo"].endswith(
        f"/api/draft/draftmidia/{midia.pk}/arquivo/"
    )
    resposta = cliente_do_draft.patch(f"/api/draft/draft/{draft.pk}/cancela_pdf2pdfa/")
    assert resposta.status_code == 200
    assert cliente_do_draft.delete(f"/api/draft/draft/{draft.pk}/").status_code == 204


@pytest.mark.spec("ARQ-DFT-140")
def test_rota_entrega_a_imagem_da_pagina(cliente_do_draft, settings, tmp_path):
    settings.MEDIA_ROOT = str(tmp_path)
    doc = pymupdf.open()
    doc.new_page()
    midia = DraftMidia(
        draft=baker.make(Draft, owner=cliente_do_draft.user),
        arquivo=ContentFile(doc.tobytes(), name="a.pdf"),
    )
    midia.save()

    resposta = cliente_do_draft.get(
        f"/api/draft/draftmidia/{midia.pk}/arquivo/?page=1&dpi=48"
    )
    assert resposta.status_code == 200
    assert resposta["Content-Type"] == "image/png"


@pytest.mark.spec("ARQ-DFT-148")
@pytest.mark.parametrize("model", MODELS)
def test_os_enderecos_de_quando_era_do_arq_nao_existem(admin_user, model):
    midia = baker.make(DraftMidia, draft=baker.make(Draft, owner=admin_user))
    pk = midia.pk if model == "draftmidia" else midia.draft_id
    cliente = APIClient()
    cliente.force_authenticate(admin_user)

    assert cliente.get(f"/api/draft/{model}/{pk}/").status_code == 200
    for endereco in ("", f"{pk}/", f"{pk}/arquivo/"):
        assert cliente.get(f"/api/arq/{model}/{endereco}").status_code == 404
    with pytest.raises(NoReverseMatch):
        reverse(f"sapl.api:arq_{model}-list")


@pytest.mark.spec("ARQ-DFT-140")
@pytest.mark.parametrize("model", MODELS)
def test_permissao_do_arq_nao_abre_o_draft(django_user_model, model):
    user = baker.make(django_user_model, is_active=True)
    user.user_permissions.add(*Permission.objects.filter(content_type__app_label="arq"))
    cliente = APIClient()
    cliente.force_authenticate(user)
    assert cliente.get(f"/api/draft/{model}/").status_code == 403
    assert APIClient().get(f"/api/draft/{model}/").status_code == 401


# Limpeza depois da troca


def colunas_do_draft():
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_schema = current_schema() AND table_name = 'arq_draft'"
        )
        return {nome for (nome,) in cursor.fetchall()}


@pytest.mark.spec("ARQ-DFT-024")
def test_limpeza_tira_a_coluna_metadata_e_a_volta_a_recria(django_user_model):
    coluna = limpeza.Migration.operations[0]
    draft = baker.make(Draft, owner=baker.make(django_user_model))
    with connection.cursor() as cursor:
        cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")

    with connection.schema_editor() as editor:
        coluna.database_backwards("draft", editor, None, None)
    assert "metadata" in colunas_do_draft()
    assert Draft.objects.get() == draft

    # a segunda vez é a da base nova, em que a coluna pode não existir
    for _vez in range(2):
        with connection.schema_editor() as editor:
            coluna.database_forwards("draft", editor, None, None)
        assert "metadata" not in colunas_do_draft()
    assert Draft.objects.get() == draft


@pytest.mark.spec("ARQ-DFT-149")
def test_limpeza_junta_o_tipo_que_a_versao_anterior_recriou(base_anterior):
    troca(migration.tipos_para_o_draft)
    repetido, registro = base_anterior.repete_tipo("arq")

    troca(limpeza.junta_os_tipos_repetidos)

    assert base_anterior.tipos_em("arq") == {}
    assert base_anterior.tipos_em("draft") == base_anterior.tipos
    registro.refresh_from_db()
    assert registro.content_type_id == base_anterior.tipos["draft"]
    assert registro.app_name == "arq"
    assert not Permission.objects.filter(content_type_id=repetido.pk).exists()
    # a permissão dada direto ao usuário é a do tipo que fica
    assert base_anterior.tem_permissao("draft.list_draft")


@pytest.mark.spec("ARQ-DFT-149")
def test_limpeza_sem_tipo_repetido_nao_muda_nada():
    antes = list(ContentType.objects.order_by("pk").values_list())

    troca(limpeza.junta_os_tipos_repetidos)

    assert list(ContentType.objects.order_by("pk").values_list()) == antes
