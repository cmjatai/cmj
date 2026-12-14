"""O que os módulos opcionais acrescentam ao portal, e o portal sem eles
(docs/specs/infra/perfis.md).

A subida do perfil ``publico`` é conferida em processo à parte. O que só roda depois da carga
lê ``settings.MODULOS_ATIVOS`` e é conferido aqui, com a lista vazia.
"""

from datetime import date
from importlib import import_module
from types import SimpleNamespace

import pytest
from django.apps import apps
from django.contrib.auth.models import Group, Permission
from django.contrib.contenttypes.models import ContentType
from django.urls import get_resolver, resolve
from django.utils.module_loading import import_string
from haystack.constants import DEFAULT_ALIAS
from model_bakery import baker
from rest_framework.test import APIClient

from cmj.arq.models import ArqClasse, ArqDoc
from cmj.core.management.commands import bi, update_index_by_year
from cmj.core.models import Bi, User
from cmj.core.tests.processo_com_perfil import ProcessoComPerfil
from cmj.core.views import BiView
from cmj.core.views_entrada import EntradaView
from cmj.core.views_estatisticas import get_numeros
from cmj.draft.models import Draft, DraftMidia
from cmj.globalrules import GROUP_ARQ_OPERADOR, map_rules
from cmj.globalrules.apps import signal_post_migrate_update_groups_cmj
from cmj.haystack import MODELS_SOLR_DEFAULT, CelerySignalProcessor, CmjDefaultRouter
from cmj.settings.perfil import MODULOS

pytestmark = pytest.mark.django_db

ARQ = MODULOS["arq"]

# Sobe como o gunicorn, com a conexão ao banco proibida, e diz o que ficou carregado.
SCRIPT_DA_SUBIDA = """
import json, os, sys
from importlib import import_module
sys.path.insert(0, os.getcwd())
os.environ["DJANGO_SETTINGS_MODULE"] = "cmj.settings"

import django
from django.db.backends.base.base import BaseDatabaseWrapper

def proibido(self):
    raise AssertionError("a subida consultou o banco")

BaseDatabaseWrapper.connect = proibido
django.setup()

from django.urls import get_resolver, resolve

get_resolver().url_patterns
get_resolver("cmj.v8.urls_raiz").url_patterns
for comando in ("bi", "update_index_by_year", "s3_backup"):
    import_module(f"cmj.core.management.commands.{comando}")

import sapl.api.permissions
from cmj.globalrules import map_rules
from cmj.haystack import CONEXAO_DO_MODEL
from sapl.api.urls import router

do_arq = ("cmj.api.views_arq", "cmj.api.serializers_arq", "cmj.globalrules.map_rules_arq")
print(json.dumps({
    "importados": [
        nome for nome in sys.modules if f"{nome}.".startswith("cmj.arq.") or nome in do_arq
    ],
    "tela": resolve("/arqadmin/classe").app_name,
    "api": [rota for rota, viewset, nome in router.registry if rota.startswith("arq/")],
    "grupos": [str(regra["group"]) for regra in map_rules.rules_patterns],
    "publicas": [
        chave
        for chave in sapl.api.permissions.portalcmj_rpp
        if chave.startswith("arq:")
    ],
    "conexoes": sorted({conexao for model, conexao in CONEXAO_DO_MODEL}),
}))
"""


@pytest.fixture(scope="module")
def subidas():
    return {
        perfil: ProcessoComPerfil(perfil).ler(SCRIPT_DA_SUBIDA)
        for perfil in ("completo", "publico")
    }


@pytest.fixture
def sem_modulos(settings):
    # as rotas são montadas uma vez por processo: se este fosse o primeiro teste a pedi-las,
    # os seguintes ficariam sem as do arq
    assert get_resolver().url_patterns
    settings.MODULOS_ATIVOS = ()


@pytest.fixture
def superusuario():
    return baker.make(User, is_active=True, is_superuser=True)


@pytest.fixture
def arqdoc(superusuario):
    classe = ArqClasse.objects.create(
        codigo=1, titulo="Classe", owner=superusuario, perfil=100
    )
    return ArqDoc.objects.create(
        codigo=1,
        titulo="Documento",
        descricao="x",
        data=date(2025, 3, 1),
        classe_estrutural=classe,
        owner=superusuario,
        modifier=superusuario,
    )


class TestSubida:
    @pytest.mark.spec("INFRA-PRF-021")
    def test_o_publico_passa_no_check(self):
        saida = ProcessoComPerfil("publico").executar("manage.py", "check")

        assert saida.returncode == 0, saida.stderr[-2000:]

    @pytest.mark.spec("INFRA-PRF-007", "INFRA-PRF-021", "INFRA-PRF-022")
    def test_o_publico_sobe_sem_importar_o_arq(self, subidas):
        publico = subidas["publico"]

        assert publico["importados"] == []
        # o endereço sobra para o CMS, que não tem página nele e responde 404
        assert publico["tela"] == "cmj.sigad"
        assert str(GROUP_ARQ_OPERADOR) not in publico["grupos"]
        assert publico["publicas"] == []
        assert publico["conexoes"] == [DEFAULT_ALIAS]

    @pytest.mark.spec("INFRA-PRF-021")
    def test_no_publico_a_api_nao_tem_rota_do_arq(self, subidas):
        assert subidas["publico"]["api"] == []
        assert set(subidas["completo"]["api"]) == {
            "arq/arqclasse",
            "arq/arqdoc",
        }

    @pytest.mark.spec("INFRA-PRF-021")
    def test_o_publico_so_perde_o_grupo_do_arq(self, subidas):
        completo = subidas["completo"]["grupos"]

        assert completo.count(str(GROUP_ARQ_OPERADOR)) == 1
        assert subidas["publico"]["grupos"] == [
            grupo for grupo in completo if grupo != str(GROUP_ARQ_OPERADOR)
        ]


class TestOQueOModuloAcrescenta:
    @pytest.mark.spec("INFRA-PRF-007")
    @pytest.mark.parametrize("modulo", MODULOS, ids=lambda modulo: modulo.nome)
    def test_cada_caminho_do_catalogo_existe(self, modulo):
        assert import_module(modulo.urls).urlpatterns
        assert import_module(modulo.regras).rules_patterns
        import_module(modulo.views_da_api)
        import_module(modulo.serializers)
        assert import_string(modulo.bi)().model
        assert import_string(modulo.numeros)().colunas

    @pytest.mark.spec("INFRA-PRF-040")
    def test_a_entrada_do_arq_e_a_lista_de_classes(self, rf):
        """Quem tem a permissão do catálogo abre a tela que ele cita."""
        arq = MODULOS["arq"]
        usuario = User.objects.create_user(
            email="ana@exemplo.invalid", password="senha-de-teste-123"
        )
        app_label, codename = arq.permissao_da_tela.split(".")
        usuario.user_permissions.add(
            Permission.objects.get(content_type__app_label=app_label, codename=codename)
        )
        pedido = rf.get("/")
        pedido.user = User.objects.get(pk=usuario.pk)

        assert EntradaView.as_view()(pedido).url == "/arqadmin/classe"
        tela = resolve("/arqadmin/classe").func.view_class
        assert tela.permission_required == (arq.permissao_da_tela,)

    @pytest.mark.spec("INFRA-PRF-007")
    def test_as_telas_do_arq_vem_antes_das_do_cms(self):
        nomes = [
            getattr(rota, "app_name", None)
            for rota in get_resolver("cmj.urls").url_patterns
        ]

        assert nomes.count("cmj.arq") == 1
        assert nomes[-1] == "cmj.sigad"
        assert resolve("/arqadmin/classe").app_name == "cmj.arq"

    @pytest.mark.spec("INFRA-PRF-007")
    @pytest.mark.parametrize(
        "rota, serializer",
        [
            ("/api/arq/arqclasse/", "ArqClasseSerializer"),
            ("/api/arq/arqdoc/", "ArqDocSerializer"),
        ],
    )
    def test_a_api_usa_os_serializers_do_arq(self, rota, serializer):
        classe = resolve(rota).func.cls.serializer_class

        assert classe.__module__ == "cmj.api.serializers_arq"
        assert classe.__name__ == serializer

    @pytest.mark.spec("INFRA-PRF-007")
    def test_as_regras_do_grupo_do_arq_sao_as_de_sempre(self):
        (grupo,) = [
            regra
            for regra in map_rules.rules_patterns
            if regra["group"] == GROUP_ARQ_OPERADOR
        ]
        base = [".list_", ".detail_", ".add_", ".change_", ".delete_"]

        assert grupo["rules"] == [
            (Draft, [*base, "view_draft"], set()),
            (DraftMidia, [*base, "view_draftmidia"], set()),
            (ArqClasse, [*base, "view_arqclasse"], set()),
            (ArqDoc, [*base, "view_arqdoc"], set()),
        ]


class TestBusca:
    @pytest.mark.spec("INFRA-PRF-007")
    def test_cada_model_vai_para_a_conexao_dele(self):
        router = CmjDefaultRouter()

        assert router.for_write(instance=ArqDoc()) == "cmjarq"
        assert router.for_read(models=[ArqDoc]) == "cmjarq"
        assert router.for_write(index=SimpleNamespace(model=ArqDoc)) == "cmjarq"
        for model in MODELS_SOLR_DEFAULT:
            assert router.for_write(instance=model()) == DEFAULT_ALIAS
        assert router.for_write(instance=ArqClasse()) is None
        # a busca sem model, que o haystack pede com um conjunto vazio
        assert router.for_read(models=set()) is None
        assert router.for_read() == DEFAULT_ALIAS

    @pytest.mark.spec("INFRA-PRF-007")
    @pytest.mark.parametrize(
        "model, enfileira", [(ArqDoc, True), (ArqClasse, False), (Draft, False)]
    )
    def test_so_o_model_indexado_enfileira_a_gravacao(
        self, monkeypatch, model, enfileira
    ):
        pedidos = []
        monkeypatch.setattr(
            CelerySignalProcessor,
            "enqueue",
            lambda self, *args, **kwargs: pedidos.append(args),
        )
        processador = CelerySignalProcessor.__new__(CelerySignalProcessor)
        instancia = model()

        processador.enqueue_save(model, instancia)

        assert pedidos == ([("update", instancia, model)] if enfileira else [])


class TestComandos:
    @pytest.fixture
    def chamadas(self, monkeypatch):
        chamadas = []
        monkeypatch.setattr(
            update_index_by_year.management,
            "call_command",
            lambda *args: chamadas.append(args),
        )
        monkeypatch.setattr(update_index_by_year, "sleep", lambda segundos: None)
        return chamadas

    @pytest.mark.spec("INFRA-PRF-007")
    def test_a_indexacao_por_ano_inclui_o_arq(self, arqdoc, chamadas):
        update_index_by_year.Command().handle()

        (do_arq,) = [args for args in chamadas if args[1] == "arq.ArqDoc"]
        ano = arqdoc.modified.year
        assert do_arq[0] == "update_index"
        assert f"--start={ano}-01-01T00:00:00'" in do_arq
        assert do_arq[-1] == "--using=cmjarq"

    @pytest.mark.spec("INFRA-PRF-022")
    def test_sem_o_modulo_a_indexacao_por_ano_nao_o_inclui(
        self, arqdoc, chamadas, sem_modulos
    ):
        update_index_by_year.Command().handle()

        assert [args for args in chamadas if args[1].startswith("arq.")] == []

    @pytest.mark.spec("INFRA-PRF-007")
    def test_o_bi_conta_o_arq(self, arqdoc):
        bi.Command().run_bi()

        contagem = Bi.objects.get(
            content_type=ContentType.objects.get_for_model(ArqDoc), ano=2025
        )
        assert contagem.results["0"]["ArqDocumentos"]["2025"]["total"] == 1

    @pytest.mark.spec("INFRA-PRF-022")
    def test_sem_o_modulo_o_bi_nao_conta_o_arq(self, arqdoc, sem_modulos):
        bi.Command().run_bi()

        assert not Bi.objects.filter(content_type__app_label="arq").exists()


class TestNumeros:
    TITULO = "Documentos digitalizados do Arquivo Administrativo"

    @pytest.mark.spec("INFRA-PRF-007")
    def test_a_secao_do_arq_fica_onde_estava(self):
        html = get_numeros()

        assert html.count(self.TITULO) == 1
        assert (
            html.index("Documentos Administrativos")
            < html.index(self.TITULO)
            < html.index("Estrutura de Armazenamento")
        )

    @pytest.mark.spec("INFRA-PRF-022")
    def test_sem_o_modulo_nao_ha_secao_do_arq(self, sem_modulos):
        html = get_numeros()

        assert self.TITULO not in html
        assert "ARQ" not in html
        assert "Estrutura de Armazenamento" in html

    @pytest.mark.spec("INFRA-PRF-022")
    def test_a_contagem_de_um_app_que_o_servidor_nao_tem_nao_aparece(self):
        instalado = ContentType.objects.get_for_model(Draft)
        ausente = ContentType.objects.create(app_label="ausente", model="documento")
        for tipo, nome in ((instalado, "Presentes"), (ausente, "Ausentes")):
            Bi.objects.create(
                ano=2025,
                content_type=tipo,
                results={"0": {nome: {"2025": {"total": 600, "paginas": 700}}}},
            )
        view = BiView()

        assert {nome: valor["count"] for nome, valor in view.get_global()} == {
            "Páginas Digitalizadas": 700,
            "Presentes": 600,
        }
        ((ano, producao),) = view.get_producao_anual()
        assert (ano, producao["documentos"], producao["paginas"]) == (2025, 600, 700)


class TestGrupoDoArqNoBanco:
    @pytest.mark.spec("INFRA-PRF-023")
    @pytest.mark.parametrize("modulo_ativo, sobram", [(True, 0), (False, 1)])
    def test_sem_as_regras_o_post_migrate_nao_mexe_no_grupo(
        self, monkeypatch, superusuario, modulo_ativo, sobram
    ):
        grupo, _criado = Group.objects.get_or_create(name=str(GROUP_ARQ_OPERADOR))
        # uma permissão que as regras não dão: some quando o grupo é refeito
        avulsa = Permission.objects.filter(content_type__app_label="core").first()
        grupo.permissions.add(avulsa)
        grupo.user_set.add(superusuario)
        if not modulo_ativo:
            sem_o_arq = [
                regra
                for regra in map_rules.rules_patterns
                if regra["group"] != GROUP_ARQ_OPERADOR
            ]
            monkeypatch.setattr(map_rules, "rules_patterns", sem_o_arq)

        signal_post_migrate_update_groups_cmj(apps.get_app_config("globalrules"))

        assert grupo.permissions.filter(pk=avulsa.pk).count() == sobram
        assert grupo.user_set.count() == 1


class TestMenu:
    ITENS = (
        'href="/arqadmin/pesquisa/"',
        'href="/arqadmin/classe"',
        'href="/arqadmin/classe?view=tree2"',
    )

    @pytest.mark.spec("INFRA-PRF-007")
    def test_o_superusuario_ve_os_itens_do_arq(self, client, superusuario):
        client.force_login(superusuario)
        html = client.get("/message").content.decode()

        assert [item for item in self.ITENS if item not in html] == []

    @pytest.mark.portal
    @pytest.mark.spec("INFRA-PRF-022")
    def test_sem_o_modulo_nem_o_superusuario_ve_o_arq(
        self, client, superusuario, sem_modulos
    ):
        client.force_login(superusuario)
        html = client.get("/message").content.decode()

        assert "arqadmin" not in html
        assert "cmj.arq:" not in html
        # o Draft é de todos os perfis, e o resto do menu continua
        assert 'href="/v6/draft"' in html
        assert "Receber Proposições" in html


class TestVersao:
    @pytest.mark.spec("INFRA-PRF-008")
    def test_a_versao_diz_o_perfil_e_os_modulos(self, settings):
        conteudo = APIClient().get("/api/version").json()

        assert conteudo["perfil"] == settings.NOME_DO_PERFIL
        assert conteudo["modulos"] == ["arq"]

    @pytest.mark.spec("INFRA-PRF-008")
    def test_a_versao_acompanha_as_settings(self, settings, sem_modulos):
        settings.NOME_DO_PERFIL = "publico"
        conteudo = APIClient().get("/api/version").json()

        assert (conteudo["perfil"], conteudo["modulos"]) == ("publico", [])
