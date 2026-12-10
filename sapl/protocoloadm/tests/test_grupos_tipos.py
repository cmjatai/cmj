"""Grupos de tipos de documento administrativo: cadastro, ligação com o tipo, ordem, grupo
"Outros", carga inicial, telas do cadastro e API
(docs/specs/protocoloadm/grupos-de-tipos.md, PADM-GRP-001 a 010)."""

import importlib
from datetime import date

import pytest
from django.apps import apps
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.urls import reverse
from model_bakery import baker

from cmj.core.models import AreaTrabalho
from sapl.protocoloadm.models import (
    DocumentoAdministrativo,
    GrupoTipoDocumentoAdministrativo,
    TipoDocumentoAdministrativo,
)
from sapl.protocoloadm.services.s_pesquisa import OpcoesDaPesquisa
from sapl.protocoloadm.tests.test_acesso_documentos import (
    Navegador,
    Permissoes,
    Usuarios,
)

pytestmark = pytest.mark.django_db

NS = "sapl.protocoloadm"
Grupo = GrupoTipoDocumentoAdministrativo
Tipo = TipoDocumentoAdministrativo


class Areas:
    """Uma área pública ativa, uma pública desativada, a área privada do operador e outra
    área privada."""

    def __init__(self):
        self.publica = baker.make(
            AreaTrabalho,
            nome="Transparencia",
            tipo=AreaTrabalho.TIPO_PUBLICO,
            ativo=True,
        )
        self.publica_inativa = baker.make(
            AreaTrabalho, nome="Arquivo", tipo=AreaTrabalho.TIPO_PUBLICO, ativo=False
        )
        self.privada = baker.make(
            AreaTrabalho,
            nome="Setor de Compras",
            tipo=AreaTrabalho.TIPO_ADMINISTRATIVO,
            ativo=True,
        )
        self.outra = baker.make(
            AreaTrabalho,
            nome="Procuradoria",
            tipo=AreaTrabalho.TIPO_PROCURADORIA,
            ativo=True,
        )

    def todas(self):
        return {
            "publica": self.publica,
            "publica_inativa": self.publica_inativa,
            "privada": self.privada,
            "outra": self.outra,
        }


class Catalogo:
    """Grupos, tipos e documentos de uma área: o select de tipos só traz tipo com
    documento (PADM-PSQ-061), então cada tipo pode ganhar um documento."""

    def __init__(self):
        self._numero = 0

    @staticmethod
    def grupo(area, nome, ordem=0):
        return baker.make(Grupo, workspace=area, nome=nome, ordem=ordem)

    @staticmethod
    def tipo(area, sigla, descricao, grupo=None, **campos):
        return baker.make(
            Tipo,
            workspace=area,
            sigla=sigla,
            descricao=descricao,
            grupo=grupo,
            **campos,
        )

    def com_documento(self, tipo):
        self._numero += 1
        baker.make(
            DocumentoAdministrativo,
            tipo=tipo,
            workspace=tipo.workspace,
            numero=self._numero,
            ano=2026,
            data=date(2026, 1, 10),
        )
        return tipo

    @staticmethod
    def agrupados(area):
        opcoes = OpcoesDaPesquisa([area.pk])
        return opcoes.agrupados(opcoes.tipos())


class Perfis:
    """Usuários com as permissões de model dadas, como pares (model, codenames)."""

    GRUPO = tuple(
        f"{radical}_grupotipodocumentoadministrativo"
        for radical in ("list", "detail", "add", "change", "delete")
    )
    TIPO = tuple(
        f"{radical}_tipodocumentoadministrativo"
        for radical in ("list", "detail", "add", "change", "delete")
    )

    @staticmethod
    def criar(nome, area=None, permissoes=()):
        usuario = Usuarios.criar(nome, area=area)
        for model, codenames in permissoes:
            usuario.user_permissions.add(*Permissoes.de(model, *codenames))
        return get_user_model().objects.get(pk=usuario.pk)


class Rotas:
    @staticmethod
    def lista():
        return reverse(f"{NS}:grupotipodocumentoadministrativo_list")

    @staticmethod
    def criacao():
        return reverse(f"{NS}:grupotipodocumentoadministrativo_create")

    @staticmethod
    def detalhe(grupo):
        return reverse(
            f"{NS}:grupotipodocumentoadministrativo_detail", kwargs={"pk": grupo.pk}
        )

    @staticmethod
    def edicao(grupo):
        return reverse(
            f"{NS}:grupotipodocumentoadministrativo_update", kwargs={"pk": grupo.pk}
        )

    @staticmethod
    def exclusao(grupo):
        return reverse(
            f"{NS}:grupotipodocumentoadministrativo_delete", kwargs={"pk": grupo.pk}
        )

    @classmethod
    def do_grupo(cls, grupo):
        return [cls.detalhe(grupo), cls.edicao(grupo), cls.exclusao(grupo)]

    @staticmethod
    def criacao_do_tipo():
        return reverse(f"{NS}:tipodocumentoadministrativo_create")

    @staticmethod
    def edicao_do_tipo(tipo):
        return reverse(
            f"{NS}:tipodocumentoadministrativo_update", kwargs={"pk": tipo.pk}
        )

    @staticmethod
    def api(rota, pk=None):
        return f"/api/protocoloadm/{rota}/" + (f"{pk}/" if pk else "")


class CargaInicial:
    """A função da migration de dados 0004, chamada com os models atuais."""

    MODULO = "sapl.protocoloadm.migrations.0004_carga_dos_grupos_de_tipos"

    def __init__(self):
        self.modulo = importlib.import_module(self.MODULO)

    def rodar(self):
        self.modulo.carregar_grupos(apps, None)

    def nome_do_grupo(self, tipo_id):
        for nome, ids in self.modulo.GRUPOS:
            if tipo_id in ids:
                return nome
        raise LookupError(tipo_id)

    def ordem_do_grupo(self, nome):
        nomes = [n for n, _ in self.modulo.GRUPOS]
        return (nomes.index(nome) + 1) * 10


@pytest.fixture
def areas():
    return Areas()


@pytest.fixture
def catalogo():
    return Catalogo()


@pytest.fixture
def carga():
    return CargaInicial()


@pytest.fixture
def grupos(areas):
    """Um grupo na área do operador e um em outra área."""
    return {
        "privada": Catalogo.grupo(areas.privada, "Licitações", 10),
        "outra": Catalogo.grupo(areas.outra, "Pareceres", 10),
    }


@pytest.fixture
def operador(areas):
    return Perfis.criar(
        "operador-grupos", area=areas.privada, permissoes=[(Grupo, Perfis.GRUPO)]
    )


# PADM-GRP-001: nome único por área


@pytest.mark.spec("PADM-GRP-001")
def test_grupo_tem_area_nome_descricao_opcional_e_ordem(areas):
    grupo = Grupo(workspace=areas.privada, nome="Licitações")

    grupo.full_clean()
    grupo.save()

    assert grupo.descricao == ""
    assert grupo.ordem == 0
    assert Grupo._meta.get_field("descricao").blank is True
    assert Grupo._meta.get_field("workspace").null is False


@pytest.mark.spec("PADM-GRP-001")
@pytest.mark.parametrize("nome", ["Licitações", "LICITAÇÕES", "licitações"])
def test_nome_do_grupo_nao_se_repete_na_mesma_area(areas, nome):
    Catalogo.grupo(areas.privada, "Licitações")
    repetido = Grupo(workspace=areas.privada, nome=nome)

    with pytest.raises(ValidationError) as erro:
        repetido.full_clean()

    assert "nome" in erro.value.message_dict


@pytest.mark.spec("PADM-GRP-001")
def test_banco_recusa_nome_repetido_na_mesma_area(areas):
    Catalogo.grupo(areas.privada, "Licitações")

    with pytest.raises(IntegrityError), transaction.atomic():
        Grupo.objects.create(workspace=areas.privada, nome="Licitações")


@pytest.mark.spec("PADM-GRP-001")
def test_mesmo_nome_pode_existir_em_outra_area(areas):
    Catalogo.grupo(areas.privada, "Licitações")
    na_outra_area = Grupo(workspace=areas.outra, nome="Licitações")

    na_outra_area.full_clean()
    na_outra_area.save()

    assert Grupo.objects.filter(nome="Licitações").count() == 2


@pytest.mark.spec("PADM-GRP-001")
def test_regravar_o_proprio_grupo_nao_conta_como_repeticao(areas):
    grupo = Catalogo.grupo(areas.privada, "Licitações")
    grupo.ordem = 30

    grupo.full_clean()
    grupo.save()

    assert Grupo.objects.get(pk=grupo.pk).ordem == 30


# PADM-GRP-002: grupo da mesma área do tipo


@pytest.mark.spec("PADM-GRP-002")
def test_tipo_recusa_grupo_de_outra_area(areas):
    grupo = Catalogo.grupo(areas.outra, "Pareceres")
    tipo = Tipo(sigla="PAR", descricao="Parecer", workspace=areas.privada, grupo=grupo)

    with pytest.raises(ValidationError) as erro:
        tipo.full_clean()

    assert "grupo" in erro.value.message_dict


@pytest.mark.spec("PADM-GRP-002")
def test_tipo_aceita_grupo_da_mesma_area(areas):
    grupo = Catalogo.grupo(areas.privada, "Licitações")
    tipo = Tipo(sigla="PRE", descricao="Pregão", workspace=areas.privada, grupo=grupo)

    tipo.full_clean()
    tipo.save()

    assert Tipo.objects.get(pk=tipo.pk).grupo == grupo


@pytest.mark.spec("PADM-GRP-002")
def test_tipo_sem_grupo_e_aceito(areas):
    tipo = Tipo(sigla="AV", descricao="Aviso", workspace=areas.privada)

    tipo.full_clean()
    tipo.save()

    assert Tipo.objects.get(pk=tipo.pk).grupo is None


@pytest.mark.spec("PADM-GRP-002")
def test_tipo_tem_no_maximo_um_grupo():
    campo = Tipo._meta.get_field("grupo")

    assert campo.many_to_one is True
    assert campo.null is True
    assert campo.blank is True


# PADM-GRP-003: ordem dos grupos e dos tipos


@pytest.mark.spec("PADM-GRP-003")
def test_grupos_da_area_aparecem_pela_ordem_e_pelo_nome(areas):
    contratos = Catalogo.grupo(areas.privada, "Contratos", 20)
    atos = Catalogo.grupo(areas.privada, "Atos", 20)
    licitacoes = Catalogo.grupo(areas.privada, "Licitações", 10)

    assert list(Grupo.objects.filter(workspace=areas.privada)) == [
        licitacoes,
        atos,
        contratos,
    ]


@pytest.mark.spec("PADM-GRP-003")
def test_grupos_e_tipos_agrupados_seguem_a_ordem_do_grupo_e_a_descricao(
    areas, catalogo
):
    contratos = Catalogo.grupo(areas.privada, "Contratos", 20)
    atos = Catalogo.grupo(areas.privada, "Atos", 20)
    licitacoes = Catalogo.grupo(areas.privada, "Licitações", 10)
    tipos = {
        sigla: catalogo.com_documento(
            Catalogo.tipo(areas.privada, sigla, descricao, grupo=grupo)
        )
        for sigla, descricao, grupo in (
            ("PRE", "Pregão", licitacoes),
            ("DIS", "Dispensa", licitacoes),
            ("TA", "Termo aditivo", contratos),
            ("CT", "Contrato", contratos),
            ("PO", "Portaria", atos),
        )
    }

    agrupados = Catalogo.agrupados(areas.privada)

    assert agrupados == [
        (
            "Licitações",
            [(tipos["DIS"].pk, "Dispensa (DIS)"), (tipos["PRE"].pk, "Pregão (PRE)")],
        ),
        ("Atos", [(tipos["PO"].pk, "Portaria (PO)")]),
        (
            "Contratos",
            [(tipos["CT"].pk, "Contrato (CT)"), (tipos["TA"].pk, "Termo aditivo (TA)")],
        ),
    ]


# PADM-GRP-004: excluir o grupo


@pytest.mark.spec("PADM-GRP-004")
def test_excluir_o_grupo_deixa_os_tipos_sem_grupo(areas):
    grupo = Catalogo.grupo(areas.privada, "Licitações")
    tipos = [
        Catalogo.tipo(areas.privada, "PRE", "Pregão", grupo=grupo),
        Catalogo.tipo(areas.privada, "DIS", "Dispensa", grupo=grupo),
    ]

    grupo.delete()

    for tipo in tipos:
        tipo = Tipo.objects.get(pk=tipo.pk)
        assert tipo.grupo is None


# PADM-GRP-005: "Tipo de processo"


@pytest.mark.spec("PADM-GRP-005")
def test_prioridade_se_chama_tipo_de_processo():
    assert str(Tipo._meta.get_field("prioridade").verbose_name) == "Tipo de processo"


@pytest.mark.spec("PADM-GRP-005")
def test_valor_gravado_da_prioridade_nao_muda(areas):
    processo = Catalogo.tipo(areas.privada, "PROC", "Processo", prioridade=True)
    comum = Catalogo.tipo(areas.privada, "OF", "Ofício", prioridade=False)

    assert Tipo.objects.get(pk=processo.pk).prioridade is True
    assert Tipo.objects.get(pk=comum.pk).prioridade is False
    assert Tipo._meta.get_field("prioridade").default is False


# PADM-GRP-006: grupo "Outros"


@pytest.mark.spec("PADM-GRP-006")
def test_tipo_sem_grupo_aparece_em_outros_depois_dos_demais(areas, catalogo):
    ultimo = Catalogo.grupo(areas.privada, "Zeladoria", 999)
    primeiro = Catalogo.grupo(areas.privada, "Atos", 1)
    aviso = catalogo.com_documento(Catalogo.tipo(areas.privada, "AV", "Aviso"))
    edital = catalogo.com_documento(Catalogo.tipo(areas.privada, "ED", "Edital"))
    portaria = catalogo.com_documento(
        Catalogo.tipo(areas.privada, "PO", "Portaria", grupo=primeiro)
    )
    limpeza = catalogo.com_documento(
        Catalogo.tipo(areas.privada, "LI", "Limpeza", grupo=ultimo)
    )

    agrupados = Catalogo.agrupados(areas.privada)

    assert [nome for nome, _ in agrupados] == ["Atos", "Zeladoria", "Outros"]
    assert agrupados[0][1] == [(portaria.pk, "Portaria (PO)")]
    assert agrupados[1][1] == [(limpeza.pk, "Limpeza (LI)")]
    assert agrupados[2][1] == [(aviso.pk, "Aviso (AV)"), (edital.pk, "Edital (ED)")]


@pytest.mark.spec("PADM-GRP-006")
def test_sem_nenhum_grupo_todos_os_tipos_ficam_em_outros(areas, catalogo):
    aviso = catalogo.com_documento(Catalogo.tipo(areas.privada, "AV", "Aviso"))

    assert Catalogo.agrupados(areas.privada) == [("Outros", [(aviso.pk, "Aviso (AV)")])]


# PADM-GRP-007: carga inicial


@pytest.mark.spec("PADM-GRP-007")
def test_carga_inicial_cria_o_grupo_na_area_de_cada_tipo(areas, carga):
    # 294 e 308 são do mesmo grupo, em áreas diferentes; 190 e 187, de outros grupos
    tipos = {
        294: Catalogo.tipo(areas.privada, "PE", "Pregão eletrônico", id=294),
        308: Catalogo.tipo(areas.publica, "PE", "Pregão eletrônico", id=308),
        190: Catalogo.tipo(areas.publica, "CT", "Contrato", id=190),
        187: Catalogo.tipo(areas.outra, "PA", "Processo administrativo", id=187),
    }

    carga.rodar()

    for tipo_id, tipo in tipos.items():
        ligado = Tipo.objects.select_related("grupo").get(pk=tipo_id)
        nome = carga.nome_do_grupo(tipo_id)
        assert ligado.grupo is not None, tipo_id
        assert ligado.grupo.nome == nome
        assert ligado.grupo.workspace_id == tipo.workspace_id
        assert ligado.grupo.ordem == carga.ordem_do_grupo(nome)
    assert Grupo.objects.count() == 4
    assert Tipo.objects.get(pk=294).grupo_id != Tipo.objects.get(pk=308).grupo_id


@pytest.mark.spec("PADM-GRP-007")
def test_carga_inicial_rodada_de_novo_nao_duplica_nem_troca_o_grupo(areas, carga):
    Catalogo.tipo(areas.privada, "PE", "Pregão eletrônico", id=294)
    Catalogo.tipo(areas.privada, "DI", "Dispensa", id=197)
    carga.rodar()
    manual = Catalogo.grupo(areas.privada, "Escolhido à mão", 1)
    Tipo.objects.filter(pk=294).update(grupo=manual)
    grupos_antes = set(Grupo.objects.values_list("pk", "workspace_id", "nome"))

    carga.rodar()

    assert set(Grupo.objects.values_list("pk", "workspace_id", "nome")) == grupos_antes
    assert Tipo.objects.get(pk=294).grupo_id == manual.pk
    assert Tipo.objects.get(pk=197).grupo.nome == carga.nome_do_grupo(197)


@pytest.mark.spec("PADM-GRP-007")
def test_carga_inicial_nao_troca_o_grupo_ja_ligado(areas, carga):
    manual = Catalogo.grupo(areas.privada, "Escolhido à mão", 1)
    Catalogo.tipo(areas.privada, "IM", "Imprensa", id=189, grupo=manual)

    carga.rodar()

    assert Tipo.objects.get(pk=189).grupo_id == manual.pk
    assert not Grupo.objects.filter(nome=carga.nome_do_grupo(189)).exists()


@pytest.mark.spec("PADM-GRP-007")
def test_carga_inicial_ignora_tipo_que_nao_existe(areas, carga):
    Catalogo.tipo(areas.privada, "IM", "Imprensa", id=189)

    carga.rodar()

    assert list(Grupo.objects.values_list("nome", flat=True)) == [
        carga.nome_do_grupo(189)
    ]


@pytest.mark.spec("PADM-GRP-007")
def test_carga_inicial_sem_tipo_nenhum_nao_cria_grupo(carga):
    carga.rodar()

    assert not Grupo.objects.exists()


# PADM-GRP-008: telas do cadastro


@pytest.mark.spec("PADM-GRP-008")
def test_anonimo_nao_entra_no_cadastro_de_grupos(grupos):
    cliente = Navegador.de(AnonymousUser())
    rotas = [Rotas.lista(), Rotas.criacao()] + Rotas.do_grupo(grupos["privada"])

    for rota in rotas:
        resposta = cliente.get(rota)
        assert resposta.status_code == 302, rota
        assert resposta["Location"].startswith(settings.LOGIN_URL), rota


@pytest.mark.spec("PADM-GRP-008")
def test_usuario_sem_a_permissao_do_model_nao_entra(areas, grupos):
    sem_permissao = Perfis.criar("sem-permissao-grupos", area=areas.privada)
    cliente = Navegador.de(sem_permissao)
    rotas = [Rotas.lista(), Rotas.criacao()] + Rotas.do_grupo(grupos["privada"])

    for rota in rotas:
        assert cliente.get(rota).status_code == 403, rota


@pytest.mark.spec("PADM-GRP-008")
def test_operador_lista_so_os_grupos_da_area_dele(operador, grupos):
    resposta = Navegador.de(operador).get(Rotas.lista())

    assert resposta.status_code == 200
    assert list(resposta.context["object_list"]) == [grupos["privada"]]
    assert "Pareceres" not in resposta.content.decode()


@pytest.mark.spec("PADM-GRP-008")
def test_operador_cria_grupo_na_area_dele(operador, areas):
    resposta = Navegador.de(operador).post(
        Rotas.criacao(),
        {"nome": "Pregões", "ordem": "5", "descricao": "Pregões presenciais"},
    )

    assert resposta.status_code == 302, (
        resposta.context["form"].errors if resposta.context else resposta
    )
    criado = Grupo.objects.get(nome="Pregões")
    assert criado.workspace_id == areas.privada.pk
    assert criado.ordem == 5


@pytest.mark.spec("PADM-GRP-008")
def test_criacao_com_area_no_corpo_grava_a_area_do_operador(operador, areas):
    resposta = Navegador.de(operador).post(
        Rotas.criacao(),
        {"nome": "Pregões", "ordem": "5", "workspace": areas.outra.pk},
    )

    assert resposta.status_code == 302
    assert Grupo.objects.get(nome="Pregões").workspace_id == areas.privada.pk


@pytest.mark.spec("PADM-GRP-001", "PADM-GRP-008")
def test_criacao_com_nome_repetido_na_area_mostra_o_erro(operador, grupos):
    resposta = Navegador.de(operador).post(
        Rotas.criacao(), {"nome": "Licitações", "ordem": "1"}
    )

    assert resposta.status_code == 200
    assert "nome" in resposta.context["form"].errors
    assert Grupo.objects.filter(nome="Licitações").count() == 1


@pytest.mark.spec("PADM-GRP-001", "PADM-GRP-008")
def test_criacao_com_nome_de_grupo_de_outra_area_e_aceita(operador, grupos, areas):
    resposta = Navegador.de(operador).post(
        Rotas.criacao(), {"nome": "Pareceres", "ordem": "1"}
    )

    assert resposta.status_code == 302
    assert set(
        Grupo.objects.filter(nome="Pareceres").values_list("workspace_id", flat=True)
    ) == {areas.outra.pk, areas.privada.pk}


@pytest.mark.spec("PADM-GRP-008")
def test_operador_altera_grupo_da_area_dele(operador, grupos, areas):
    grupo = grupos["privada"]

    resposta = Navegador.de(operador).post(
        Rotas.edicao(grupo), {"nome": "Licitações e contratos", "ordem": "15"}
    )

    assert resposta.status_code == 302, (
        resposta.context["form"].errors if resposta.context else resposta
    )
    grupo.refresh_from_db()
    assert grupo.nome == "Licitações e contratos"
    assert grupo.ordem == 15
    assert grupo.workspace_id == areas.privada.pk


@pytest.mark.spec("PADM-GRP-008", "PADM-GRP-004")
def test_operador_exclui_grupo_da_area_dele(operador, grupos, areas):
    grupo = grupos["privada"]
    tipo = Catalogo.tipo(areas.privada, "PRE", "Pregão", grupo=grupo)

    resposta = Navegador.de(operador).post(Rotas.exclusao(grupo))

    assert resposta.status_code == 302
    assert not Grupo.objects.filter(pk=grupo.pk).exists()
    assert Tipo.objects.get(pk=tipo.pk).grupo is None


@pytest.mark.spec("PADM-GRP-008")
def test_operador_ve_detalhe_e_formularios_do_grupo_da_area_dele(operador, grupos):
    cliente = Navegador.de(operador)

    for rota in [Rotas.criacao()] + Rotas.do_grupo(grupos["privada"]):
        assert cliente.get(rota).status_code == 200, rota


@pytest.mark.spec("PADM-GRP-008")
def test_grupo_de_outra_area_responde_404(operador, grupos):
    cliente = Navegador.de(operador)
    alheio = grupos["outra"]

    for rota in Rotas.do_grupo(alheio):
        assert cliente.get(rota).status_code == 404, rota


@pytest.mark.spec("PADM-GRP-008")
def test_grupo_de_outra_area_nao_e_alterado_nem_excluido(operador, grupos):
    cliente = Navegador.de(operador)
    alheio = grupos["outra"]

    alteracao = cliente.post(Rotas.edicao(alheio), {"nome": "Trocado", "ordem": "1"})
    exclusao = cliente.post(Rotas.exclusao(alheio))

    assert alteracao.status_code == 404
    assert exclusao.status_code == 404
    alheio.refresh_from_db()
    assert alheio.nome == "Pareceres"


# PADM-GRP-009: o campo de grupo no cadastro do tipo


@pytest.fixture
def operador_de_tipos(areas):
    return Perfis.criar(
        "operador-tipos", area=areas.privada, permissoes=[(Tipo, Perfis.TIPO)]
    )


@pytest.mark.spec("PADM-GRP-009")
def test_formulario_de_criacao_do_tipo_so_oferece_os_grupos_da_area(
    operador_de_tipos, grupos, areas
):
    segundo = Catalogo.grupo(areas.privada, "Contratos", 20)

    resposta = Navegador.de(operador_de_tipos).get(Rotas.criacao_do_tipo())

    assert resposta.status_code == 200
    oferecidos = set(resposta.context["form"].fields["grupo"].queryset)
    assert oferecidos == {grupos["privada"], segundo}


@pytest.mark.spec("PADM-GRP-009")
def test_formulario_de_edicao_do_tipo_so_oferece_os_grupos_da_area(
    operador_de_tipos, grupos, areas
):
    tipo = Catalogo.tipo(areas.privada, "PRE", "Pregão", grupo=grupos["privada"])

    resposta = Navegador.de(operador_de_tipos).get(Rotas.edicao_do_tipo(tipo))

    assert resposta.status_code == 200
    oferecidos = set(resposta.context["form"].fields["grupo"].queryset)
    assert oferecidos == {grupos["privada"]}


@pytest.mark.spec("PADM-GRP-009", "PADM-GRP-002")
def test_tipo_nao_e_criado_com_grupo_de_outra_area(operador_de_tipos, grupos):
    resposta = Navegador.de(operador_de_tipos).post(
        Rotas.criacao_do_tipo(),
        {"sigla": "PAR", "descricao": "Parecer", "grupo": grupos["outra"].pk},
    )

    assert resposta.status_code == 200
    assert "grupo" in resposta.context["form"].errors
    assert not Tipo.objects.filter(sigla="PAR").exists()


@pytest.mark.spec("PADM-GRP-009")
def test_tipo_e_criado_com_grupo_da_area(operador_de_tipos, grupos, areas):
    resposta = Navegador.de(operador_de_tipos).post(
        Rotas.criacao_do_tipo(),
        {"sigla": "PRE", "descricao": "Pregão", "grupo": grupos["privada"].pk},
    )

    assert resposta.status_code == 302, (
        resposta.context["form"].errors if resposta.context else resposta
    )
    criado = Tipo.objects.get(sigla="PRE")
    assert criado.grupo == grupos["privada"]
    assert criado.workspace_id == areas.privada.pk


@pytest.mark.spec("PADM-GRP-009", "PADM-GRP-002")
def test_tipo_nao_e_alterado_para_grupo_de_outra_area(operador_de_tipos, grupos, areas):
    tipo = Catalogo.tipo(areas.privada, "PRE", "Pregão", grupo=grupos["privada"])

    resposta = Navegador.de(operador_de_tipos).post(
        Rotas.edicao_do_tipo(tipo),
        {"sigla": "PRE", "descricao": "Pregão", "grupo": grupos["outra"].pk},
    )

    assert resposta.status_code == 200
    assert "grupo" in resposta.context["form"].errors
    assert Tipo.objects.get(pk=tipo.pk).grupo == grupos["privada"]


# PADM-GRP-010: API


class CenarioDaApi:
    """Um tipo e um grupo em cada área, e os perfis da regra de acesso: anônimo, usuário
    sem área, usuário com área e sem permissão, e operador da área privada com a
    permissão de leitura dos dois models."""

    PERFIS = ("anonimo", "sem_area", "sem_permissao", "operador")
    LEITURA = ("list", "detail")

    def __init__(self, areas):
        self.areas = areas.todas()
        self.grupos = {}
        self.tipos = {}
        for indice, (nome, area) in enumerate(self.areas.items()):
            grupo = Catalogo.grupo(area, f"Grupo {nome}", indice)
            self.grupos[nome] = grupo
            self.tipos[nome] = Catalogo.tipo(area, f"T{indice}", f"Tipo {nome}", grupo)
        leitura = [
            (Tipo, [f"{r}_tipodocumentoadministrativo" for r in self.LEITURA]),
            (Grupo, [f"{r}_grupotipodocumentoadministrativo" for r in self.LEITURA]),
        ]
        self.usuarios = {
            "anonimo": AnonymousUser(),
            "sem_area": Perfis.criar("api-sem-area", permissoes=leitura),
            "sem_permissao": Perfis.criar(
                "api-sem-permissao", area=self.areas["privada"]
            ),
            "operador": Perfis.criar(
                "api-operador", area=self.areas["privada"], permissoes=leitura
            ),
        }

    @staticmethod
    def areas_listadas(cliente, rota, model):
        resposta = cliente.get(Rotas.api(rota))
        assert resposta.status_code == 200
        ids = [item["id"] for item in resposta.json()["results"]]
        return set(
            model.objects.filter(pk__in=ids).values_list("workspace_id", flat=True)
        )


@pytest.fixture
def cenario_da_api(areas):
    return CenarioDaApi(areas)


@pytest.mark.spec("PADM-GRP-010")
@pytest.mark.parametrize("perfil", CenarioDaApi.PERFIS)
def test_leitura_dos_grupos_na_api_segue_as_areas_do_tipo(cenario_da_api, perfil):
    cliente = Navegador.api(cenario_da_api.usuarios[perfil])

    areas_dos_grupos = CenarioDaApi.areas_listadas(
        cliente, "grupotipodocumentoadministrativo", Grupo
    )
    areas_dos_tipos = CenarioDaApi.areas_listadas(
        cliente, "tipodocumentoadministrativo", Tipo
    )

    assert areas_dos_tipos
    assert areas_dos_grupos == areas_dos_tipos


@pytest.mark.spec("PADM-GRP-010")
@pytest.mark.parametrize("perfil", CenarioDaApi.PERFIS)
def test_detalhe_do_grupo_na_api_segue_o_detalhe_do_tipo(cenario_da_api, perfil):
    cliente = Navegador.api(cenario_da_api.usuarios[perfil])

    grupos = {
        nome: cliente.get(
            Rotas.api("grupotipodocumentoadministrativo", grupo.pk)
        ).status_code
        for nome, grupo in cenario_da_api.grupos.items()
    }
    tipos = {
        nome: cliente.get(Rotas.api("tipodocumentoadministrativo", tipo.pk)).status_code
        for nome, tipo in cenario_da_api.tipos.items()
    }

    assert grupos == tipos


@pytest.mark.spec("PADM-GRP-010")
def test_anonimo_le_na_api_so_os_grupos_das_areas_publicas(cenario_da_api, areas):
    cliente = Navegador.api(AnonymousUser())

    areas_dos_grupos = CenarioDaApi.areas_listadas(
        cliente, "grupotipodocumentoadministrativo", Grupo
    )

    assert areas.privada.pk not in areas_dos_grupos
    assert areas.outra.pk not in areas_dos_grupos
    assert areas.publica.pk in areas_dos_grupos


@pytest.mark.spec("PADM-GRP-010")
@pytest.mark.parametrize("metodo", ["post", "put", "patch", "delete"])
def test_api_dos_grupos_nao_grava(cenario_da_api, metodo, django_user_model):
    rota = Rotas.api("grupotipodocumentoadministrativo")
    grupo = cenario_da_api.grupos["publica"]
    url = rota if metodo == "post" else f"{rota}{grupo.pk}/"
    dados = {
        "nome": "Gravado pela API",
        "ordem": 1,
        "workspace": cenario_da_api.areas["publica"].pk,
    }
    sem_permissao = django_user_model.objects.create_user(
        email="api-grupo-sem-permissao@exemplo.invalid", password="senha-de-teste"
    )
    superusuario = django_user_model.objects.create_superuser(
        email="api-grupo-super@exemplo.invalid", password="senha-de-teste"
    )
    antes = set(Grupo.objects.values_list("pk", "nome", "ordem"))

    anonimo = Navegador.api(AnonymousUser())
    sem = Navegador.api(sem_permissao)
    com = Navegador.api(superusuario)

    assert getattr(anonimo, metodo)(url, dados).status_code == 401
    assert getattr(sem, metodo)(url, dados).status_code == 403
    assert getattr(com, metodo)(url, dados).status_code == 405
    assert set(Grupo.objects.values_list("pk", "nome", "ordem")) == antes
