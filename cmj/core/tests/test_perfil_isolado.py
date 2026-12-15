"""Rotas do perfil ``isolado`` (docs/specs/infra/perfis.md).

O perfil é escolhido na carga, e por isso as rotas são lidas num processo à parte, com o
banco de teste em somente leitura. Roda em qualquer perfil.
"""

import json
from types import SimpleNamespace

import pytest
from django.conf import settings
from django.contrib.auth.models import AnonymousUser, Permission
from django.db import connection
from django.urls import reverse
from django_ratelimit.exceptions import Ratelimited

import cmj.core.urls
import cmj.urls
import cmj.urls_isolado
from cmj.core.tests.processo_com_perfil import ProcessoComPerfil
from cmj.core.views_acesso_negado import PaginaDeAcessoNegado
from cmj.core.views_entrada import EntradaView
from cmj.core.views_erro_interno import PaginaDeErroInterno
from cmj.settings.perfil import PERFIS, PerfilInvalido
from cmj.urls_isolado import RotasDoPortal

pytestmark = pytest.mark.django_db

# Carrega o Django como o mestre do gunicorn, sem as rotas, no banco de teste.
CARGA = """
import json, os, sys
sys.path.insert(0, os.getcwd())
os.environ["DJANGO_SETTINGS_MODULE"] = "cmj.settings"
from django.conf import settings
settings.DATABASES["default"]["NAME"] = os.environ["BANCO_DO_TESTE"]
import django
django.setup()
"""

SCRIPT_DAS_ROTAS = CARGA + """
from django.db import connection
from django.urls import URLResolver, get_resolver
from cmj.core.services.s_gunicorn import MestreDoGunicorn

consultas = []

def registrar(execute, sql, params, many, context):
    consultas.append(sql)
    return execute(sql, params, many, context)

def planas(rotas, prefixo=""):
    for rota in rotas:
        endereco = prefixo + str(rota.pattern)
        if isinstance(rota, URLResolver):
            yield from planas(rota.url_patterns, endereco)
        else:
            # o model da rota gerada da API; nas outras, vazio
            viewset = getattr(rota.callback, "cls", None)
            queryset = getattr(viewset, "queryset", None)
            model = "" if queryset is None else queryset.model._meta.label_lower
            yield endereco, model, rota.name

with connection.execute_wrapper(registrar):
    MestreDoGunicorn.do_processo().montar_rotas()
print(json.dumps({
    "rotas": list(planas(get_resolver().url_patterns)),
    "consultas": consultas,
    "portal": "cmj.urls" in sys.modules,
}))
"""

SCRIPT_DAS_RESPOSTAS = CARGA + """
from django.contrib.auth import get_user_model
from django.test import Client
from cmj.v8.services import s_portal

cookie = s_portal._assinador().sign("1")
assert s_portal.ativo(cookie)
host = settings.ALLOWED_HOSTS[0]

def respostas(cliente, enderecos):
    vistas = {}
    for metodo, endereco in enderecos:
        resposta = getattr(cliente, metodo)(endereco, HTTP_HOST=host)
        vistas[f"{metodo} {endereco}"] = [
            resposta.status_code, resposta.headers.get("Location", "")
        ]
    return vistas

com_cookie = Client()
com_cookie.cookies[s_portal.COOKIE_PORTAL] = cookie
enderecos = json.loads(os.environ["ENDERECOS"])
print(json.dumps({
    "sem_cookie": respostas(Client(), enderecos),
    "com_cookie": respostas(com_cookie, enderecos),
    "outro_host": Client().get("/health/", HTTP_HOST="outro.exemplo.invalid").status_code,
    "portal": "cmj.urls" in sys.modules,
}))
"""

# Fora o admin do Django, as telas do arq e as rotas geradas da API, conferidos à parte
ROTAS = {
    "^$",
    "^login/$",
    "^logout/$",
    "^user/edit/$",
    "^sistema/auditlog/$",
    r"^v6/(?P<slug>[^.]*)$",
    "^version/$",
    "^health/$",
    "^ready/$",
    "metrics",
    "^api/version",
    "^api/auth/token",
    "^api/auth/session",
    r"^api/recriar-token/(?P<pk>\d*)$",
}

RESPONDEM = {
    "get /": [302, "/login/"],
    "post /logout/": [302, "/"],
    "get /user/edit/": [302, "/login/?next=/user/edit/"],
    "get /sistema/usuario": [302, "/login/?next=/sistema/usuario"],
    "get /sistema/auditlog/": [302, "/login/?next=/sistema/auditlog/"],
    "get /arqadmin/classe": [302, "/login/?next=/arqadmin/classe"],
    "get /django-admin/": [302, "/django-admin/login/?next=/django-admin/"],
    "get /v6/draft": [200, ""],
    "get /api/": [200, ""],
    "get /api/version": [200, ""],
    "get /api/auth/session": [200, ""],
    "get /api/auth/token": [405, ""],
    "post /api/recriar-token/1": [401, ""],
    "get /api/draft/draft/": [401, ""],
    "get /api/draft/draftmidia/1/arquivo/": [401, ""],
    "get /api/arq/arqclasse/": [401, ""],
    "get /api/arq/arqdoc/": [401, ""],
    "get /api/arq/arqdoc/1/arquivo/": [401, ""],
    "get /health/": [200, ""],
    "get /version/": [200, ""],
    "get /metrics": [200, ""],
}

NAO_EXISTEM = [
    "/materia",
    "/norma/pesquisar",
    "/sessao",
    "/loa",
    "/parlamentar",
    "/noticias",
    "/estatisticas",
    "/message",
    "/dash/",
    "/jabc",
    "/sistema/",
    "/sistema",
    "/sistema/core/cep",
    "/areatrabalho",
    "/template/base.html",
    "/app/painel",
    "/media/avatars/a.jpg",
    "/service-worker.js",
    "/v6/service-worker.js",
    # login social e recuperação de senha
    "/login/google-oauth2/",
    "/complete/google-oauth2/",
    "/user/recuperar-senha/email/",
    "/user/recuperar-senha/completo/",
    # v8, com e sem o cookie da troca de portal
    "/v8/",
    "/v8/ds/",
    "/v8/portal/ativar/",
    "/admin",
    "/admin/core/trecho",
    # API
    "/api/materia/materialegislativa/",
    "/api/parlamentares/parlamentar/",
    "/api/core/bi/",
    "/api/documento/",
    "/api/enderecos.json",
    "/api/schema/",
    "/api/schema/swagger-ui/",
    "/api/schema/redoc/",
    # no HTTP; o WebSocket é o do core (INFRA-PRF-034)
    "/ws/chat/1/",
    "/ws/sync/",
]


class ProcessoIsolado(ProcessoComPerfil):
    def __init__(self, **ambiente):
        super().__init__(
            "isolado",
            BANCO_DO_TESTE=connection.settings_dict["NAME"],
            PGOPTIONS="-c default_transaction_read_only=on",
            **ambiente,
        )


@pytest.fixture(scope="module")
def montagem(django_db_setup, django_db_blocker):
    with django_db_blocker.unblock():
        return ProcessoIsolado().ler(SCRIPT_DAS_ROTAS)


@pytest.fixture(scope="module")
def respostas(django_db_setup, django_db_blocker):
    enderecos = [rota.split(" ", 1) for rota in RESPONDEM]
    enderecos += [["get", endereco] for endereco in NAO_EXISTEM]
    with django_db_blocker.unblock():
        return ProcessoIsolado(ENDERECOS=json.dumps(enderecos)).ler(
            SCRIPT_DAS_RESPOSTAS
        )


class TestRotas:
    PREFIXOS = ("^django-admin/", "^arqadmin/", "^sistema/usuario")

    @pytest.mark.spec("INFRA-PRF-036")
    def test_a_lista_e_a_da_spec(self, montagem):
        rotas = [rota for rota, _model, _nome in montagem["rotas"]]
        demais = {
            rota
            for rota, model, nome in montagem["rotas"]
            if not rota.startswith(self.PREFIXOS) and not model and nome != "api-root"
        }

        assert demais == ROTAS
        por_prefixo = {
            prefixo: len([rota for rota in rotas if rota.startswith(prefixo)])
            for prefixo in self.PREFIXOS
        }
        assert all(por_prefixo.values())
        # lista, criação, detalhe, edição e exclusão
        assert por_prefixo["^sistema/usuario"] == 5
        assert montagem["portal"] is False

    @pytest.mark.spec("INFRA-PRF-041")
    def test_a_api_so_tem_o_draft_e_o_arq(self, montagem):
        geradas = {model: rota for rota, model, _nome in montagem["rotas"] if model}

        assert set(geradas) == {
            "arq.arqclasse",
            "arq.arqdoc",
            "draft.draft",
            "draft.draftmidia",
        }
        for model, rota in geradas.items():
            assert rota.startswith(f"^api/^{model.replace('.', '/')}")

    @pytest.mark.spec("INFRA-PRF-044")
    def test_montar_as_rotas_nao_consulta_o_banco(self, montagem):
        # pg_type: tipos do PostgreSQL lidos ao abrir a conexão
        assert [sql for sql in montagem["consultas"] if "pg_type" not in sql] == []


class TestRespostas:
    @pytest.mark.spec("INFRA-PRF-036", "INFRA-PRF-040", "INFRA-PRF-041")
    @pytest.mark.parametrize("rota", RESPONDEM)
    def test_o_que_responde_a_quem_nao_entrou(self, respostas, rota):
        assert respostas["sem_cookie"][rota] == RESPONDEM[rota]

    @pytest.mark.spec("INFRA-PRF-036", "INFRA-PRF-041")
    @pytest.mark.parametrize("endereco", NAO_EXISTEM)
    def test_o_resto_do_portal_nao_existe(self, respostas, endereco):
        assert respostas["sem_cookie"][f"get {endereco}"] == [404, ""]

    @pytest.mark.spec("INFRA-PRF-031")
    def test_o_cookie_da_troca_de_portal_nao_muda_as_rotas(self, respostas):
        assert respostas["com_cookie"] == respostas["sem_cookie"]
        assert respostas["portal"] is False

    @pytest.mark.spec("INFRA-PRF-038")
    def test_host_que_o_ambiente_nao_traz_e_recusado(self, respostas):
        assert respostas["outro_host"] == 400


class TestEntrada:
    @staticmethod
    def _destino(rf, usuario):
        pedido = rf.get("/")
        pedido.user = usuario
        resposta = EntradaView.as_view()(pedido)
        assert resposta.status_code == 302
        return resposta.url

    @pytest.fixture
    def modulo(self, settings):
        """Um módulo opcional deste servidor, com uma tela do core como a inicial."""
        modulo = SimpleNamespace(
            nome="teste",
            tela_inicial="cmj.core:pesquisar_auditlog",
            permissao_da_tela="base.list_appconfig",
        )
        settings.MODULOS_ATIVOS = (modulo,)
        return modulo

    @pytest.mark.spec("INFRA-PRF-040")
    def test_sem_login_vai_para_a_tela_de_entrar(self, rf, modulo):
        assert self._destino(rf, AnonymousUser()) == "/login/"

    @pytest.mark.spec("INFRA-PRF-040")
    def test_com_a_permissao_do_modulo_vai_para_a_tela_dele(
        self, rf, modulo, django_user_model, admin_user
    ):
        usuario = django_user_model.objects.create_user(
            email="ana@exemplo.invalid", password="senha-de-teste-123"
        )
        assert self._destino(rf, usuario) == "/v6/draft"

        usuario.user_permissions.add(
            Permission.objects.get(
                content_type__app_label="base", codename="list_appconfig"
            )
        )
        usuario = django_user_model.objects.get(pk=usuario.pk)

        assert self._destino(rf, usuario) == reverse(modulo.tela_inicial)
        assert self._destino(rf, admin_user) == reverse(modulo.tela_inicial)

    @pytest.mark.spec("INFRA-PRF-040")
    def test_sem_modulo_vai_para_o_draft(self, rf, settings, admin_user):
        settings.MODULOS_ATIVOS = ()

        assert self._destino(rf, admin_user) == "/v6/draft"


class TestErros:
    @pytest.mark.spec("INFRA-PRF-045")
    def test_as_respostas_de_erro_sao_as_do_portal(self, rf):
        assert isinstance(cmj.urls_isolado.handler403, PaginaDeAcessoNegado)
        assert cmj.urls_isolado.handler403.resposta_do_portal is cmj.urls.handler403
        assert isinstance(cmj.urls_isolado.handler500, PaginaDeErroInterno)

        excesso = cmj.urls_isolado.handler403(rf.get("/login/"), Ratelimited())
        assert (excesso.status_code, excesso["Retry-After"]) == (
            429,
            settings.RATELIMIT_RETRY_AFTER,
        )
        assert cmj.urls_isolado.handler403(rf.get("/")).status_code == 403


class TestSair:
    @pytest.mark.spec("INFRA-PRF-040")
    @pytest.mark.parametrize("endereco", ["/logout/", "/django-admin/logout/"])
    def test_quem_sai_volta_a_raiz(self, settings, admin_client, endereco):
        settings.LOGOUT_REDIRECT_URL = PERFIS["isolado"].depois_de_sair

        resposta = admin_client.post(endereco)

        assert (resposta.status_code, resposta.url) == (302, "/")
        assert "_auth_user_id" not in admin_client.session


class TestRotasDoPortal:
    @pytest.mark.spec("INFRA-PRF-042")
    def test_a_rota_vem_com_a_view_e_o_nome_do_portal(self):
        (rota,) = RotasDoPortal(cmj.core.urls).somente("^login/$")

        assert rota in cmj.core.urls.urlpatterns
        assert rota.name == "login"

    @pytest.mark.spec("INFRA-PRF-042")
    def test_padrao_que_o_portal_nao_tem_impede_a_subida(self):
        with pytest.raises(PerfilInvalido, match="entrar"):
            RotasDoPortal(cmj.core.urls).somente("^login/$", "^entrar/$")
