"""API e acesso: quem lê o quê, por perfil, nos serviços, na tela e na API
(docs/specs/cms/api-acesso.md)."""

from types import SimpleNamespace

import pytest
from django.apps import apps
from django.contrib.auth.models import AnonymousUser, Group, Permission
from django.db import IntegrityError, connection, models, transaction
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APIClient

import sapl.api.urls  # noqa: F401  (registra os viewsets)
from autoapi.autoapi import ApiViewSetConstrutor
from cmj.api.serializers_cms import CmsSerializerMixin
from cmj.cms.migrador.migrador import MigradorDoSigad
from cmj.cms.models import (
    Bloco,
    Caminho,
    Divergencia,
    ExecucaoDoMigrador,
    Midia,
    Pagina,
    RegraDeAcesso,
    Secao,
    VersaoDeMidia,
)
from cmj.cms.services.s_acesso import Leitor, MapaDeAcesso, RepositorioDeAcesso
from cmj.cms.services.s_campos import CAMPOS_RESERVADOS, CamposReservados
from cmj.cms.tests.cenario import CenarioDoSigad
from cmj.cms.views.v_despachante import DespachanteDoPortal
from cmj.cms.views.v_ligados import DespachoDoCms
from cmj.globalrules import GROUP_SIGAD_VIEW_STATUS_RESTRITOS, map_rules
from cmj.painelset import signals_sync_refresh
from cmj.sigad.models import (
    Classe,
    Documento,
    PermissionsUserClasse,
    PermissionsUserDocumento,
)
from cmj.v8.services import s_portal

pytestmark = pytest.mark.django_db

MODELS_DE_CONTEUDO = (Secao, Caminho, Pagina, Bloco, Midia, VersaoDeMidia)
MODELS_DE_ESTRUTURA = (RegraDeAcesso, ExecucaoDoMigrador, Divergencia)
MODELS = MODELS_DE_CONTEUDO + MODELS_DE_ESTRUTURA
PERFIS = (
    "anonimo",
    "sem_vinculo",
    "inativo",
    "leitor",
    "regra_de_secao",
    "regra_de_pagina",
    "dono",
    "superusuario",
)
# as páginas que cada perfil lê
PAGINAS = {
    "anonimo": {"publica"},
    "sem_vinculo": {"publica"},
    "inativo": {"publica"},
    "leitor": {"publica", "restrita", "sob_restrita", "restrita_interna", "neta"},
    "regra_de_secao": {"publica", "sob_restrita", "restrita_interna", "neta"},
    "regra_de_pagina": {"publica", "restrita"},
    "dono": {"publica", "privada"},
    "superusuario": {
        "publica",
        "restrita",
        "privada",
        "futura",
        "sob_restrita",
        "restrita_interna",
        "neta",
    },
}
SECOES = {
    "anonimo": {"aberta"},
    "sem_vinculo": {"aberta"},
    "inativo": {"aberta"},
    "leitor": {"aberta", "interna", "atas"},
    "regra_de_secao": {"aberta", "interna", "atas"},
    "regra_de_pagina": {"aberta"},
    "dono": {"aberta"},
    "superusuario": {"aberta", "interna", "atas"},
}


def rota(model, pk=None):
    base = f"/api/cms/{model._meta.model_name}/"
    return base if pk is None else f"{base}{pk}/"


def dar_permissoes_de_model(usuario):
    """As permissões dos models de conteúdo. As dos registros de estrutura são do
    grupo de estrutura, e ter a de listar um deles é o que dá a leitura dele."""
    usuario.user_permissions.add(
        *Permission.objects.filter(
            content_type__app_label="cms",
            content_type__model__in=[m._meta.model_name for m in MODELS_DE_CONTEUDO],
            codename__regex=r"^(list|detail|add|change|delete)_",
        )
    )


class Portal:
    """O conteúdo de teste, copiado do sigad, e uma conta de cada perfil."""

    def __init__(self, django_user_model):
        self.contas = django_user_model.objects
        self.sigad = CenarioDoSigad()
        self.usuarios = {"anonimo": AnonymousUser(), "dono": self.sigad.dono}
        for nome in PERFIS[1:]:
            if nome != "dono":
                criar = (
                    self.contas.create_superuser
                    if nome == "superusuario"
                    else self.contas.create_user
                )
                self.usuarios[nome] = criar(email=f"{nome}@cms.teste", password="x")
        grupo = Group.objects.get(name=GROUP_SIGAD_VIEW_STATUS_RESTRITOS)
        for nome in ("leitor", "inativo"):
            self.usuarios[nome].groups.add(grupo)
        self.contas.filter(pk=self.usuarios["inativo"].pk).update(is_active=False)
        self.montar()
        MigradorDoSigad.from_settings().executar()
        self.paginas = {
            nome: Pagina.objects.get(origem_id=doc.id)
            for nome, doc in self.documentos.items()
        }
        self.secoes = {
            nome: Secao.objects.get(origem_id=classe.id)
            for nome, classe in self.classes.items()
        }

    def montar(self):
        sigad = self.sigad
        aberta = sigad.classe("Aberta")
        interna = sigad.classe("Interna", visibilidade=Classe.STATUS_RESTRICT)
        atas = sigad.classe("Atas", pai=interna)
        self.classes = {"aberta": aberta, "interna": interna, "atas": atas}
        restrito, privado = Documento.STATUS_RESTRICT, Documento.STATUS_PRIVATE
        self.documentos = {
            "publica": sigad.pagina_simples(aberta, "Pública"),
            "restrita": sigad.pagina_simples(aberta, "Restrita", visibilidade=restrito),
            "privada": sigad.pagina_simples(aberta, "Privada", visibilidade=privado),
            "futura": sigad.pagina_simples(
                aberta,
                "Futura",
                public_date=timezone.now() + timezone.timedelta(days=30),
            ),
            "sob_restrita": sigad.pagina_simples(interna, "Sob restrita"),
            "restrita_interna": sigad.pagina_simples(
                interna, "Restrita interna", visibilidade=restrito
            ),
            "neta": sigad.pagina_simples(atas, "Neta"),
        }
        PermissionsUserClasse.objects.create(
            user=self.usuarios["regra_de_secao"], classe=interna, owner=sigad.dono
        )
        PermissionsUserDocumento.objects.create(
            user=self.usuarios["regra_de_pagina"],
            documento=self.documentos["restrita"],
            owner=sigad.dono,
        )

    def usuario(self, perfil):
        """A conta do perfil, relida do banco: sem o cache de permissões."""
        conta = self.usuarios[perfil]
        return conta if perfil == "anonimo" else self.contas.get(pk=conta.pk)

    def ids_de_pagina(self, perfil):
        return {self.paginas[nome].pk for nome in PAGINAS[perfil]}

    def ids_de_secao(self, perfil):
        return {self.secoes[nome].pk for nome in SECOES[perfil]}

    def api(self, perfil, com_permissoes=True):
        cliente = APIClient()
        if perfil != "anonimo":
            if com_permissoes:
                dar_permissoes_de_model(self.usuarios[perfil])
            cliente.force_authenticate(user=self.usuario(perfil))
        return cliente


@pytest.fixture
def portal(django_user_model):
    return Portal(django_user_model)


def ids(queryset):
    return set(queryset.values_list("pk", flat=True))


def lista_da_api(cliente, model, **filtros):
    resposta = cliente.get(rota(model), {"get_all": "true", **filtros})
    assert resposta.status_code == 200, resposta.content[:200]
    return resposta.json()


# --- Permissão e grupo -------------------------------------------------------------


@pytest.mark.spec("CMS-API-001")
@pytest.mark.spec("CMS-API-002")
def test_permissao_de_ler_restrito_e_do_cms_e_esta_no_grupo_que_ja_le_restritos():
    permissao = Permission.objects.get(
        content_type__app_label="cms", codename="ler_conteudo_restrito"
    )
    assert permissao.content_type.model == "pagina"
    assert RepositorioDeAcesso.PERMISSAO_DE_LER_RESTRITO == "cms.ler_conteudo_restrito"
    grupo = Group.objects.get(name=GROUP_SIGAD_VIEW_STATUS_RESTRITOS)
    do_cms = grupo.permissions.filter(content_type__app_label="cms")
    # só a de ler restrito: nenhuma permissão de model do cms vai para grupo
    assert list(do_cms) == [permissao]


@pytest.mark.spec("CMS-API-003")
@pytest.mark.spec("CMS-API-057")
def test_uma_peca_so_diz_quem_e_o_leitor_e_o_padrao_e_o_seguro(portal):
    acesso = RepositorioDeAcesso()
    assert Leitor() == Leitor(None, False, False, False)
    assert acesso.leitor(None) == Leitor()
    assert acesso.leitor(AnonymousUser()) == Leitor()
    # a conta inativa é anônima, mesmo no grupo
    assert acesso.leitor(portal.usuario("inativo")) == Leitor()
    sem_vinculo = acesso.leitor(portal.usuario("sem_vinculo"))
    assert (sem_vinculo.autenticado, sem_vinculo.de_restritos) == (True, False)
    assert acesso.leitor(portal.usuario("leitor")).de_restritos is True
    superusuario = acesso.leitor(portal.usuario("superusuario"))
    assert (superusuario.superusuario, superusuario.de_restritos) == (True, True)
    assert MapaDeAcesso().vazio
    assert acesso.mapa(Leitor()) == MapaDeAcesso()

    # só o serviço de acesso conhece a permissão
    from cmj.cms.tests.varredura import ModulosDoPacote

    modulos = ModulosDoPacote("cmj/cms")
    citam = {
        modulos.relativo(caminho)
        for caminho in modulos.arquivos()
        if "ler_conteudo_restrito" in caminho.read_text(encoding="utf-8")
    }
    assert citam == {"models/m_pagina.py", "services/s_acesso.py"}


# --- Quem lê -----------------------------------------------------------------------


@pytest.mark.spec("CMS-API-010")
@pytest.mark.spec("CMS-API-011")
@pytest.mark.spec("CMS-API-012")
@pytest.mark.spec("CMS-API-014")
@pytest.mark.spec("CMS-API-015")
@pytest.mark.spec("CMS-API-061")
@pytest.mark.spec("CMS-API-062")
@pytest.mark.spec("CMS-API-063")
@pytest.mark.parametrize("perfil", PERFIS)
def test_paginas_e_secoes_de_cada_perfil(portal, perfil):
    usuario = portal.usuario(perfil)
    assert ids(
        Pagina.service.visiveis(usuario, Pagina.objects.all())
    ) == portal.ids_de_pagina(perfil)
    assert ids(
        Secao.service.visiveis(usuario, Secao.objects.all())
    ) == portal.ids_de_secao(perfil)


@pytest.mark.spec("CMS-API-013")
@pytest.mark.parametrize("perfil", PERFIS)
def test_bloco_midia_versao_e_caminho_seguem_a_pagina(portal, perfil):
    usuario = portal.usuario(perfil)
    paginas = portal.ids_de_pagina(perfil)
    blocos = Bloco.objects.filter(pagina_id__in=paginas)
    midias = set(blocos.exclude(midia=None).values_list("midia_id", flat=True))
    assert len(blocos) == 2 * len(paginas) and len(midias) == len(paginas)

    assert ids(Bloco.service.visiveis(usuario, Bloco.objects.all())) == ids(blocos)
    assert ids(Midia.service.visiveis(usuario, Midia.objects.all())) == midias
    assert ids(
        VersaoDeMidia.service.visiveis(usuario, VersaoDeMidia.objects.all())
    ) == ids(VersaoDeMidia.objects.filter(midia_id__in=midias))
    assert ids(Caminho.service.visiveis(usuario, Caminho.objects.all())) == ids(
        Caminho.objects.filter(
            models.Q(pagina_id__in=paginas)
            | models.Q(midia_id__in=midias)
            | models.Q(secao_id__in=portal.ids_de_secao(perfil))
        )
    )


@pytest.mark.spec("CMS-API-014")
def test_conta_sem_vinculo_le_o_que_o_anonimo_le_em_todo_servico(portal):
    anonimo, sem_vinculo = portal.usuario("anonimo"), portal.usuario("sem_vinculo")
    for model in MODELS:
        todos = model.objects.all()
        assert ids(model.service.visiveis(sem_vinculo, todos)) == ids(
            model.service.visiveis(anonimo, todos)
        )


@pytest.mark.spec("CMS-API-016")
@pytest.mark.spec("CMS-API-065")
@pytest.mark.parametrize("perfil", PERFIS)
def test_registros_de_estrutura_sao_so_do_superusuario(portal, perfil):
    usuario = portal.usuario(perfil)
    for model in MODELS_DE_ESTRUTURA:
        assert model.objects.exists()
        visiveis = model.service.visiveis(usuario, model.objects.all())
        if perfil == "superusuario":
            assert visiveis.count() == model.objects.count()
            assert model.service.pode(usuario, "list") is True
        else:
            assert visiveis.count() == 0
            assert model.service.pode(usuario, "list") is False


@pytest.mark.spec("CMS-API-058")
@pytest.mark.parametrize(
    "perfil, consultas",
    [("anonimo", 1), ("leitor", 3), ("regra_de_secao", 5), ("superusuario", 1)],
)
def test_decisao_de_leitura_custa_um_numero_fixo_de_consultas(
    portal, perfil, consultas
):
    usuario = portal.usuario(perfil)

    def medir():
        with CaptureQueriesContext(connection) as feitas:
            list(Pagina.service.visiveis(usuario, Pagina.objects.all()))
        return len(feitas)

    # a primeira medição carrega as permissões do usuário; a segunda já as tem
    assert medir() == consultas
    fixas = medir()
    for n in range(5):
        portal.sigad.pagina_simples(portal.classes["atas"], f"Mais {n}")
        Secao.objects.bulk_create([Secao(titulo=f"Nova {n}")])
    MigradorDoSigad.from_settings().executar()
    assert medir() == fixas


# --- Regra de acesso ---------------------------------------------------------------


@pytest.mark.spec("CMS-API-064")
def test_regras_do_sigad_viram_regras_de_leitor_e_seguem_a_origem(portal):
    regras = {(r.origem_papel, r.usuario_id): r for r in RegraDeAcesso.objects.all()}
    de_secao = regras[
        ("sigad.permissionsuserclasse", portal.usuarios["regra_de_secao"].pk)
    ]
    de_pagina = regras[
        ("sigad.permissionsuserdocumento", portal.usuarios["regra_de_pagina"].pk)
    ]
    assert (de_secao.secao_id, de_secao.pagina_id, de_secao.papel) == (
        portal.secoes["interna"].pk,
        None,
        "leitor",
    )
    assert (de_pagina.secao_id, de_pagina.pagina_id) == (
        None,
        portal.paginas["restrita"].pk,
    )
    assert len(regras) == 2

    # rodar de novo não grava; a regra só de permissão e a de alvo ausente não migram
    PermissionsUserClasse.objects.create(
        classe=portal.classes["aberta"], owner=portal.sigad.dono
    )
    # documento de um tipo que não é copiado como página
    noticia = portal.sigad.pagina(
        portal.classes["aberta"], "Acervo", tipo=Documento.TD_BI
    )
    sem_alvo = PermissionsUserDocumento.objects.create(
        user=portal.usuarios["sem_vinculo"], documento=noticia, owner=portal.sigad.dono
    )
    repetida = PermissionsUserClasse.objects.create(
        user=portal.usuarios["regra_de_secao"],
        classe=portal.classes["interna"],
        owner=portal.sigad.dono,
    )
    propria = RegraDeAcesso.objects.create(
        usuario=portal.usuarios["dono"], secao=portal.secoes["atas"], papel="editor"
    )
    resultado = MigradorDoSigad.from_settings().executar()
    assert resultado.contagens.get("regras_gravadas", 0) == 0
    assert {
        (d.tipo, d.origem_id)
        for d in Divergencia.objects.filter(tipo__startswith="regra")
    } == {("regra_sem_alvo", sem_alvo.id), ("regra_repetida", repetida.id)}

    # a regra some na origem e some no cms; a criada no próprio cms fica
    regras_de_classe = PermissionsUserClasse.objects.all()
    regras_de_classe._raw_delete(regras_de_classe.db)
    resultado = MigradorDoSigad.from_settings().executar()
    assert resultado.contagens["regras_excluidas"] == 1
    assert set(RegraDeAcesso.objects.values_list("pk", flat=True)) == {
        de_pagina.pk,
        propria.pk,
    }
    assert ids(
        Pagina.service.visiveis(portal.usuario("regra_de_secao"), Pagina.objects.all())
    ) == portal.ids_de_pagina("sem_vinculo")


@pytest.mark.spec("CMS-API-060")
def test_banco_garante_um_alvo_e_regra_unica(portal):
    usuario = portal.usuarios["sem_vinculo"]
    secao, pagina = portal.secoes["aberta"], portal.paginas["publica"]
    RegraDeAcesso.objects.create(usuario=usuario, secao=secao)
    for campos in (
        {"secao": secao},
        {"secao": secao, "pagina": pagina},
        {},
    ):
        with pytest.raises(IntegrityError), transaction.atomic():
            RegraDeAcesso.objects.bulk_create(
                [RegraDeAcesso(usuario=usuario, **campos)]
            )
    # o mesmo usuário pode ser leitor e editor do mesmo alvo
    RegraDeAcesso.objects.create(usuario=usuario, secao=secao, papel="editor")


@pytest.mark.spec("CMS-API-066")
def test_pagina_e_secao_excluidas_levam_as_regras_delas(portal):
    regra_de_pagina = RegraDeAcesso.objects.get(pagina=portal.paginas["restrita"])
    atas = portal.secoes["atas"]
    propria = RegraDeAcesso.objects.create(
        usuario=portal.usuarios["sem_vinculo"], secao=atas
    )
    # a regra da origem fica, apontando outra página: só a página some
    PermissionsUserDocumento.objects.update(documento=portal.documentos["publica"])
    portal.sigad.apagar(portal.documentos["restrita"])
    portal.sigad.apagar(portal.documentos["neta"])
    classes = Classe.objects.filter(pk=portal.classes["atas"].pk)
    classes._raw_delete(classes.db)
    resultado = MigradorDoSigad.from_settings().executar()
    assert resultado.situacao == "concluida"
    assert not Pagina.objects.filter(pk=portal.paginas["restrita"].pk).exists()
    assert not Secao.objects.filter(pk=atas.pk).exists()
    assert not RegraDeAcesso.objects.filter(
        pk__in=[regra_de_pagina.pk, propria.pk]
    ).exists()


# --- Tela --------------------------------------------------------------------------


@pytest.mark.spec("CMS-API-020")
@pytest.mark.parametrize("perfil", PERFIS)
def test_tela_abre_o_restrito_so_para_quem_le(portal, perfil, monkeypatch):
    monkeypatch.setattr(
        DespachanteDoPortal,
        "_despacho_padrao",
        DespachoDoCms(em_conferencia=("pagina",)).despacho(),
    )
    cliente = Client(HTTP_HOST="localhost")
    if perfil not in ("anonimo", "inativo"):
        cliente.force_login(portal.usuario(perfil))
    cliente.cookies[s_portal.COOKIE_PORTAL] = s_portal.cookie_ativar(
        portal.usuario("superusuario")
    )["value"]
    for nome, documento in portal.documentos.items():
        resposta = cliente.get(f"/{documento.slug}")
        if nome in PAGINAS[perfil]:
            assert resposta.status_code == 200, (perfil, nome)
            assert "private" in resposta["Cache-Control"]
            assert documento.titulo in resposta.content.decode()
        else:
            assert resposta.status_code == 404, (perfil, nome)
            assert documento.titulo not in resposta.content.decode()


# --- API ---------------------------------------------------------------------------


@pytest.mark.spec("CMS-API-030")
@pytest.mark.spec("CMS-API-055")
def test_todo_model_do_cms_tem_rota_gerada_sem_action_propria():
    do_app = set(apps.get_app_config("cms").get_models())
    assert set(MODELS) <= do_app
    for model in do_app:
        viewset = ApiViewSetConstrutor.get_viewset_for_model(model)
        assert viewset.get_queryset is ApiViewSetConstrutor.ApiViewSet.get_queryset
        assert viewset.get_extra_actions() == []
        assert issubclass(viewset.serializer_class, CmsSerializerMixin)
        assert ApiViewSetConstrutor.restricts_queryset(model) is True
        assert not any(isinstance(c, models.FileField) for c in model._meta.fields)


@pytest.mark.spec("CMS-API-031")
def test_nenhum_model_do_cms_e_publico_na_api():
    do_cms = {
        chave: publicas
        for chave, publicas in map_rules.rules_patterns_public.items()
        if chave.startswith("cms:")
    }
    # as regras de grupo citam models do cms, e nenhuma os torna públicos
    assert "cms:pagina" in do_cms and not any(do_cms.values())


@pytest.mark.spec("CMS-API-050")
def test_anonimo_recebe_401_e_conta_sem_permissao_recebe_403(portal):
    anonimo = portal.api("anonimo")
    for perfil in ("sem_vinculo", "leitor", "regra_de_secao", "dono"):
        sem_permissao = portal.api(perfil, com_permissoes=False)
        for model in MODELS:
            existente = model.objects.first().pk
            for pk in (None, existente, 999999999):
                assert anonimo.get(rota(model, pk)).status_code == 401
                resposta = sem_permissao.get(rota(model, pk))
                assert resposta.status_code == 403
                # a resposta não diz se o registro existe
                assert (
                    resposta.json() == sem_permissao.get(rota(model, 999999999)).json()
                )


@pytest.mark.spec("CMS-API-032")
@pytest.mark.spec("CMS-API-051")
@pytest.mark.spec("CMS-API-052")
@pytest.mark.parametrize("perfil", PERFIS[1:])
def test_api_entrega_o_que_o_servico_da_ao_usuario(portal, perfil):
    if perfil == "inativo":
        pytest.skip("a conta inativa não autentica")
    cliente = portal.api(perfil)
    usuario = portal.usuario(perfil)
    for model in MODELS:
        todos = ids(model.objects.all())
        visiveis = ids(model.service.visiveis(usuario, model.objects.all()))
        if model in MODELS_DE_ESTRUTURA and perfil != "superusuario":
            # o serviço recusa a lista: a permissão do model não basta
            assert cliente.get(rota(model)).status_code == 403
            continue
        assert {r["id"] for r in lista_da_api(cliente, model)} == visiveis
        for pk in sorted(visiveis)[:2]:
            assert cliente.get(rota(model, pk)).status_code == 200
        for pk in sorted(todos - visiveis)[:2]:
            for metodo in ("get", "patch", "put", "delete"):
                resposta = getattr(cliente, metodo)(rota(model, pk), {}, format="json")
                assert resposta.status_code == 404, (model, metodo)
    assert ids(Pagina.service.visiveis(usuario, Pagina.objects.all())) == (
        portal.ids_de_pagina(perfil)
    )


@pytest.mark.spec("CMS-API-033")
@pytest.mark.parametrize("perfil", ["leitor", "dono", "superusuario"])
def test_em_somente_leitura_a_api_nao_grava(portal, perfil):
    cliente = portal.api(perfil)
    usuario = portal.usuario(perfil)
    antes = {model: sorted(model.objects.values_list()) for model in MODELS}
    for model in MODELS:
        assert (
            cliente.post(rota(model), {"titulo": "x"}, format="json").status_code == 403
        )
        visivel = model.service.visiveis(usuario, model.objects.all()).first()
        if visivel is None:
            continue
        for metodo in ("patch", "put", "delete"):
            resposta = getattr(cliente, metodo)(
                rota(model, visivel.pk), {"titulo": "x"}, format="json"
            )
            assert resposta.status_code == 403, (model, metodo)
    assert antes == {model: sorted(model.objects.values_list()) for model in MODELS}


@pytest.mark.spec("CMS-API-034")
def test_expand_entrega_o_relacionado_so_a_quem_o_le(portal):
    # a capa de uma seção pública é uma página restrita
    aberta, restrita = portal.secoes["aberta"], portal.paginas["restrita"]
    Secao.objects.filter(pk=aberta.pk).update(capa=restrita)
    de_origem = set(CamposReservados.DE_ORIGEM)

    sem_vinculo = portal.api("sem_vinculo").get(
        rota(Secao, aberta.pk), {"expand": "capa"}
    )
    assert sem_vinculo.status_code == 200
    assert sem_vinculo.json()["capa"] == restrita.pk
    assert "Restrita" not in sem_vinculo.content.decode()

    leitor = portal.api("leitor").get(rota(Secao, aberta.pk), {"expand": "capa"})
    capa = leitor.json()["capa"]
    assert (capa["id"], capa["titulo"]) == (restrita.pk, "Restrita")
    # o registro expandido leva os mesmos campos reservados
    assert not de_origem & set(capa)


# --- Campos ------------------------------------------------------------------------


@pytest.mark.spec("CMS-API-040")
@pytest.mark.spec("CMS-API-041")
@pytest.mark.spec("CMS-API-053")
def test_campos_de_origem_so_para_superusuario_e_arquivo_para_ninguem(portal):
    de_origem = set(CamposReservados.DE_ORIGEM)
    leitor, superusuario = portal.api("leitor"), portal.api("superusuario")
    for model in MODELS_DE_CONTEUDO:
        do_leitor = lista_da_api(leitor, model)[0]
        do_super = lista_da_api(superusuario, model)[0]
        assert not de_origem & set(do_leitor)
        assert de_origem <= set(do_super)
        assert "arquivo" not in do_leitor and "arquivo" not in do_super
    versao = VersaoDeMidia.objects.first()
    for cliente in (leitor, superusuario):
        texto = cliente.get(rota(VersaoDeMidia), {"get_all": "true"}).content.decode()
        assert versao.arquivo not in texto
    regra = lista_da_api(superusuario, RegraDeAcesso)[0]
    assert de_origem <= set(regra)


@pytest.mark.spec("CMS-API-042")
@pytest.mark.spec("CMS-API-043")
def test_envio_e_relacoes_com_usuario_so_para_quem_lista_o_model(portal):
    com_lista = lista_da_api(portal.api("leitor"), Pagina)[0]
    assert {"envio", "owner", "modifier"} <= set(com_lista)

    # sem a permissão de listar, a classe do serializer já não tem os campos
    serializer = ApiViewSetConstrutor.get_viewset_for_model(Pagina).serializer_class
    sem_lista = serializer(
        context={
            "request": SimpleNamespace(
                user=portal.usuario("sem_vinculo"), query_params={}
            )
        }
    ).get_fields()
    assert not {"envio", "owner", "modifier"} & set(sem_lista)
    assert not set(CamposReservados.DE_ORIGEM) & set(sem_lista)
    assert "titulo" in sem_lista

    assert CAMPOS_RESERVADOS.retirar(Pagina, superusuario=True, lista=True) == ()
    assert CAMPOS_RESERVADOS.retirar(VersaoDeMidia, superusuario=True, lista=True) == (
        "arquivo",
    )
    assert CmsSerializerMixin.campos_reservados is CAMPOS_RESERVADOS


@pytest.mark.spec("CMS-API-044")
def test_todo_campo_reservado_do_cms_esta_declarado():
    assert CAMPOS_RESERVADOS.pendencias(apps.get_app_config("cms").get_models()) == []
    vazio = CamposReservados()
    assert sorted(vazio.pendencias([Pagina, VersaoDeMidia])) == [
        "cms.Pagina.envio: campo sem declaração",
        "cms.VersaoDeMidia.arquivo: campo sem declaração",
    ]
    from cmj.sigad.models import VersaoDeMidia as VersaoDoSigad

    assert "sigad.VersaoDeMidia.file: campo de arquivo aberto" in vazio.pendencias(
        [VersaoDoSigad]
    )


@pytest.mark.spec("CMS-API-054")
def test_filtro_por_campo_reservado_e_ignorado_para_quem_nao_o_recebe(portal):
    pagina = portal.paginas["publica"]
    filtro = {"origem_id": pagina.origem_id}
    do_super = lista_da_api(portal.api("superusuario"), Pagina, **filtro)
    assert [r["id"] for r in do_super] == [pagina.pk]
    do_leitor = lista_da_api(portal.api("leitor"), Pagina, **filtro)
    assert {r["id"] for r in do_leitor} == portal.ids_de_pagina("leitor")
    ordenado = lista_da_api(portal.api("leitor"), Pagina, o="origem_id")
    assert {r["id"] for r in ordenado} == portal.ids_de_pagina("leitor")


@pytest.mark.spec("CMS-API-056")
def test_canal_de_sincronizacao_nao_avisa_gravacao_do_cms():
    assert not any(
        padrao.match("cms")
        for padrao in signals_sync_refresh.regex_applabels_permitidos
    )


@pytest.mark.spec("CMS-API-058")
def test_listas_da_api_sao_paginadas(portal):
    resposta = portal.api("superusuario").get(rota(Bloco))
    dados = resposta.json()
    assert "pagination" in dados and "results" in dados
    assert len(dados["results"]) < Bloco.objects.count()
