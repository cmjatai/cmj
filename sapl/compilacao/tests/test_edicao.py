"""Quem altera texto articulado e dispositivo pela API (docs/specs/api/acesso.md)."""

from datetime import date
from itertools import product
from types import SimpleNamespace
from unittest import mock

import pytest
from django.contrib.auth.models import AnonymousUser, Group, Permission
from django.contrib.contenttypes.models import ContentType
from django.http import Http404
from django.urls import reverse
from model_bakery import baker

from sapl.base.models import AppConfig, Autor, OperadorAutor, TipoAutor
from sapl.compilacao.models import (
    PRIVACIDADE_STATUS,
    STATUS_TA_EDITION,
    STATUS_TA_IMMUTABLE_PUBLIC,
    STATUS_TA_IMMUTABLE_RESTRICT,
    STATUS_TA_PRIVATE,
    STATUS_TA_PUBLIC,
    Dispositivo,
    TextoArticulado,
    TipoDispositivo,
    TipoTextoArticulado,
)
from sapl.compilacao.services.s_edicao import EdicaoDoTexto, ServicoDoDispositivo
from sapl.materia.models import Proposicao
from sapl.rules import SAPL_GROUP_AUTOR

pytestmark = pytest.mark.django_db

ROTA = "/api/compilacao/dispositivo/"
MODEL = ("add_dispositivo", "change_dispositivo", "delete_dispositivo")
# as permissões de cada grupo sobre os models da compilação (sapl/rules/map_rules.py)
PERMISSOES = {
    "comum": (),
    "autor": (*MODEL, "change_your_dispositivo_edicao_dinamica"),
    "materia": (*MODEL, "change_dispositivo_edicao_dinamica"),
    "geral": (
        *MODEL,
        "change_dispositivo_edicao_dinamica",
        "unlock_textoarticulado",
        "delete_textoarticulado",
    ),
}


@pytest.fixture
def usuarios(django_user_model):
    feitos = {}
    for nome, permissoes in PERMISSOES.items():
        usuario = django_user_model.objects.create_user(
            email=f"{nome}@exemplo.invalid", password="senha-de-teste-123"
        )
        usuario.user_permissions.set(
            Permission.objects.filter(
                content_type__app_label="compilacao", codename__in=permissoes
            )
        )
        assert usuario.user_permissions.count() == len(permissoes)
        feitos[nome] = django_user_model.objects.get(pk=usuario.pk)
    feitos["superusuario"] = django_user_model.objects.create_superuser(
        email="superusuario@exemplo.invalid", password="senha-de-teste-123"
    )
    return feitos


@pytest.fixture
def texto(usuarios):
    tipo = baker.make(TipoTextoArticulado, sigla="TST", content_type=None)

    def cria(
        privacidade=STATUS_TA_PUBLIC, bloqueado=False, so_donos=False, dono="autor"
    ):
        feito = baker.make(
            TextoArticulado,
            tipo_ta=tipo,
            privacidade=privacidade,
            editing_locked=bloqueado,
            editable_only_by_owners=so_donos,
        )
        if dono:
            feito.owners.add(usuarios[dono])
        return feito

    return cria


@pytest.fixture
def dispositivo():
    # o banco de teste já traz os tipos
    tipo = TipoDispositivo.objects.get(nome="Artigo")

    def cria(ta, **campos):
        return baker.make(
            Dispositivo,
            ta=ta,
            tipo_dispositivo=tipo,
            texto="Texto original",
            ordem=Dispositivo.objects.count() + 1,
            **{"ta_publicado": None, "dispositivo_pai": None, **campos},
        )

    return cria


def _alterar(client, registro, **dados):
    return client.patch(f"{ROTA}{registro.pk}/", dados, content_type="application/json")


def _novo(ta, **campos):
    return {
        "ta": ta.pk,
        "tipo_dispositivo": TipoDispositivo.objects.first().pk,
        "texto": "Texto novo",
        "ordem": 9000,
        "ordem_bloco_atualizador": 0,
        "inicio_vigencia": str(date(2026, 1, 1)),
        "inicio_eficacia": str(date(2026, 1, 1)),
        **campos,
    }


@pytest.mark.spec("API-ACS-053")
@pytest.mark.parametrize("quem", [*PERMISSOES, "superusuario"])
def test_a_regra_e_a_mesma_das_telas(usuarios, texto, quem):
    usuario = usuarios[quem]
    estados = [estado for estado, _rotulo in PRIVACIDADE_STATUS]

    for estado, bloqueado, so_donos, dono in product(
        estados, (True, False), (True, False), (None, quem)
    ):
        ta = texto(estado, bloqueado, so_donos, dono)
        with mock.patch("sapl.compilacao.models.messages"):
            try:
                na_tela = ta.has_edit_permission(SimpleNamespace(user=usuario))
            except Http404:
                na_tela = False
        assert EdicaoDoTexto().permite(usuario, ta) == bool(na_tela), (
            estado,
            bloqueado,
            so_donos,
            dono,
        )


@pytest.mark.spec("API-ACS-053")
@pytest.mark.parametrize("usuario", [None, AnonymousUser()])
def test_sem_usuario_nao_edita(texto, usuario):
    assert EdicaoDoTexto().permite(usuario, texto()) is False


@pytest.mark.spec("API-ACS-053")
@pytest.mark.parametrize(
    "quem, campos, edita",
    [
        # o texto da norma publicada fica bloqueado
        ("autor", {"bloqueado": True, "dono": None}, False),
        ("materia", {"bloqueado": True, "dono": None}, False),
        ("geral", {"bloqueado": True, "dono": None}, True),
        ("superusuario", {"bloqueado": True, "dono": None}, True),
        ("autor", {"dono": None}, False),
        ("materia", {"dono": None}, True),
        # o da proposição é do autor
        ("autor", {"privacidade": STATUS_TA_PRIVATE, "so_donos": True}, True),
    ],
)
def test_altera_e_exclui_so_no_texto_que_edita(
    client, usuarios, texto, dispositivo, quem, campos, edita
):
    registro = dispositivo(texto(**campos))
    client.force_login(usuarios[quem])

    alterar = _alterar(client, registro, texto="Texto alterado")
    registro.refresh_from_db()
    excluir = client.delete(f"{ROTA}{registro.pk}/")

    assert alterar.status_code == (200 if edita else 403)
    assert registro.texto == ("Texto alterado" if edita else "Texto original")
    assert excluir.status_code == (204 if edita else 403)
    assert Dispositivo.objects.filter(pk=registro.pk).exists() is not edita


@pytest.mark.spec("API-ACS-053")
def test_put_segue_a_mesma_regra(client, usuarios, texto, dispositivo):
    registro = dispositivo(texto(dono=None))
    client.force_login(usuarios["autor"])

    resposta = client.put(
        f"{ROTA}{registro.pk}/", _novo(registro.ta), content_type="application/json"
    )

    assert resposta.status_code == 403
    registro.refresh_from_db()
    assert registro.texto == "Texto original"


@pytest.mark.spec("API-ACS-054")
def test_cria_so_no_texto_que_edita(client, usuarios, texto, dispositivo):
    proprio = texto(STATUS_TA_PRIVATE, so_donos=True)
    alheio = dispositivo(texto(dono=None)).ta
    client.force_login(usuarios["autor"])

    def criar(ta):
        return client.post(ROTA, _novo(ta), content_type="application/json")

    recusado, criado = criar(alheio), criar(proprio)

    assert recusado.status_code == 400
    assert recusado.json() == {"ta": [ServicoDoDispositivo.RECUSA]}
    assert alheio.dispositivos_set.count() == 1
    assert criado.status_code == 201, criado.json()
    assert proprio.dispositivos_set.count() == 1


@pytest.mark.spec("API-ACS-054")
@pytest.mark.parametrize(
    "campo", [campo for campo in ServicoDoDispositivo.LIGACOES if campo != "publicacao"]
)
def test_so_se_liga_a_texto_que_edita(client, usuarios, texto, dispositivo, campo):
    proprio = dispositivo(texto(STATUS_TA_PRIVATE, so_donos=True))
    alheio = dispositivo(texto(dono=None))
    alvo = alheio.ta if campo in ("ta", "ta_publicado") else alheio
    client.force_login(usuarios["autor"])

    resposta = _alterar(client, proprio, **{campo: alvo.pk})

    assert resposta.status_code == 400
    assert resposta.json() == {campo: [ServicoDoDispositivo.RECUSA]}
    antes = getattr(proprio, f"{campo}_id")
    proprio.refresh_from_db()
    assert getattr(proprio, f"{campo}_id") == antes


@pytest.mark.spec("API-ACS-054")
def test_ligacao_que_ja_existia_nao_impede_a_alteracao(
    client, usuarios, texto, dispositivo
):
    alheio = dispositivo(texto(bloqueado=True, dono=None))
    registro = dispositivo(texto(), dispositivo_atualizador=alheio)
    client.force_login(usuarios["materia"])

    assert _alterar(client, registro, texto="Texto alterado").status_code == 200


@pytest.mark.spec("API-ACS-054")
def test_toda_relacao_com_texto_ou_dispositivo_e_conferida():
    relacoes = {
        campo.name
        for campo in Dispositivo._meta.concrete_fields
        if campo.is_relation
        and campo.related_model._meta.app_label == "compilacao"
        and campo.related_model is not TipoDispositivo
    }

    assert relacoes == set(ServicoDoDispositivo.LIGACOES)


@pytest.mark.spec("API-ACS-053")
def test_a_leitura_nao_muda(client, usuarios, texto, dispositivo):
    registro = dispositivo(texto(bloqueado=True, dono=None))
    for usuario in (None, usuarios["comum"], usuarios["autor"]):
        if usuario:
            client.force_login(usuario)
        assert client.get(f"{ROTA}{registro.pk}/").status_code == 200
        assert client.get(ROTA).status_code == 200


@pytest.mark.spec("API-ACS-055")
@pytest.mark.parametrize("quem, status", [("geral", 403), ("superusuario", 204)])
def test_texto_inteiro_so_o_superusuario_exclui(client, usuarios, texto, quem, status):
    ta = texto(STATUS_TA_EDITION)
    client.force_login(usuarios[quem])

    resposta = client.delete(f"/api/compilacao/textoarticulado/{ta.pk}/")

    assert resposta.status_code == status
    assert TextoArticulado.objects.filter(pk=ta.pk).exists() is (status == 403)


@pytest.fixture
def autores(django_user_model):
    """Duas contas do grupo Autor, com as permissões que a regra do grupo dá, cada uma
    operadora de um autor."""
    contas = {}
    for nome in ("dona", "outra"):
        conta = django_user_model.objects.create_user(
            email=f"{nome}@exemplo.invalid", password="senha-de-teste-123"
        )
        conta.groups.add(Group.objects.get(name=SAPL_GROUP_AUTOR))
        autor = baker.make(Autor, nome=nome, tipo=baker.make(TipoAutor))
        OperadorAutor.objects.create(
            user=conta, autor=autor, owner=conta, modifier=conta
        )
        contas[nome] = conta
    return contas


@pytest.fixture
def proposicao(autores):
    """Proposição ainda não enviada, com o texto articulado de proposição ligado."""
    config = AppConfig.objects.first() or AppConfig()
    config.texto_articulado_proposicao = True
    config.save()
    # conforme o conjunto que roda, o banco de teste já traz o tipo
    tipo_de_texto = ContentType.objects.get_for_model(Proposicao)
    if not TipoTextoArticulado.objects.filter(content_type=tipo_de_texto).exists():
        baker.make(TipoTextoArticulado, sigla="PRP", content_type=tipo_de_texto)
    return baker.make(
        Proposicao,
        autor=autores["dona"].autor_set.first(),
        descricao="Proposição de teste",
        ano=2026,
        numero_proposicao=1,
        data_envio=None,
        data_recebimento=None,
    )


def _abrir_texto(client, proposicao):
    resposta = client.get(
        reverse("sapl.materia:proposicao_ta", kwargs={"pk": proposicao.pk})
    )
    return resposta, proposicao.texto_articulado.first()


@pytest.mark.spec("API-ACS-056")
def test_autor_cria_e_edita_o_texto_da_propria_proposicao(
    client, autores, proposicao, dispositivo
):
    client.force_login(autores["dona"])

    abertura, ta = _abrir_texto(client, proposicao)
    na_tela = client.get(
        reverse("sapl.compilacao:ta_text_edit", kwargs={"ta_id": ta.pk})
    )
    criado = client.post(ROTA, _novo(ta), content_type="application/json")
    registro = ta.dispositivos_set.get(texto="Texto novo")
    alterado = _alterar(client, registro, texto="Texto alterado")

    assert abertura.status_code == 302
    assert ta.content_object == proposicao
    assert list(ta.owners.all()) == [autores["dona"]]
    assert na_tela.status_code == 200
    assert criado.status_code == 201, criado.json()
    assert alterado.status_code == 200
    assert client.delete(f"{ROTA}{registro.pk}/").status_code == 204


@pytest.mark.spec("API-ACS-056")
def test_texto_da_proposicao_fecha_no_envio_e_reabre_na_devolucao(
    client, autores, proposicao, dispositivo
):
    client.force_login(autores["dona"])
    _abertura, ta = _abrir_texto(client, proposicao)
    registro = dispositivo(ta)

    for privacidade, bloqueado, status in (
        (STATUS_TA_IMMUTABLE_RESTRICT, True, 403),  # enviada
        (STATUS_TA_PRIVATE, False, 200),  # devolvida ou retornada
        (STATUS_TA_IMMUTABLE_PUBLIC, True, 403),  # recebida
    ):
        ta.privacidade, ta.editing_locked = privacidade, bloqueado
        ta.save()
        assert _alterar(client, registro, texto="Outro").status_code == status


@pytest.mark.spec("API-ACS-056")
def test_outro_autor_nao_alcanca_o_texto_da_proposicao(
    client, autores, proposicao, dispositivo
):
    client.force_login(autores["dona"])
    _abertura, ta = _abrir_texto(client, proposicao)
    registro = dispositivo(ta)
    client.force_login(autores["outra"])

    assert _alterar(client, registro, texto="Outro").status_code == 404
    criar = client.post(ROTA, _novo(ta), content_type="application/json")
    assert criar.status_code == 400


# ---------------------------------------------------------------------------
# O editor das telas
# ---------------------------------------------------------------------------


class Editor:
    """As requisições que o JavaScript do editor faz, com um texto aberto."""

    def __init__(self, client, ta):
        self.client, self.ta = client, ta

    def url(self, dispositivo):
        return f"/ta/{self.ta.pk}/text/{dispositivo.pk}/refresh"

    def gravar(self, dispositivo, formtype="get_form_base", query="", **dados):
        return self.client.post(
            self.url(dispositivo) + query,
            {
                "formtype": formtype,
                "texto": "Texto alterado",
                "texto_atualizador": "",
                "visibilidade": "True",
                **dados,
            },
        )

    def agir(self, dispositivo, acao, **dados):
        return self.client.get(self.url(dispositivo), {"action": acao, **dados})


@pytest.fixture
def norma(texto, dispositivo):
    """Um dispositivo de norma publicada e bloqueada."""
    return dispositivo(texto(bloqueado=True, dono=None))


ACOES = (
    "json_delete_bloco_dispositivo",
    "json_delete_item_dispositivo",
    "json_add_next",
    "json_add_in",
    "json_set_dvt",
    "json_drag_move_dpt_alterado",
    "json_add_next_registra_inclusao",
    "json_add_in_registra_inclusao",
    "get_form_base",
)


@pytest.mark.spec("API-ACS-057")
def test_autor_edita_na_tela_so_o_texto_da_propria_proposicao(
    client, autores, proposicao, dispositivo, norma
):
    client.force_login(autores["dona"])
    _abertura, ta = _abrir_texto(client, proposicao)
    proprio = dispositivo(ta)
    editor = Editor(client, ta)

    assert editor.gravar(proprio).status_code == 200
    assert editor.agir(proprio, "get_actions").status_code == 200
    assert editor.agir(proprio, "get_form_base").status_code == 200
    proprio.refresh_from_db()
    assert proprio.texto == "Texto alterado"

    total = Dispositivo.objects.count()
    assert editor.gravar(norma).status_code == 403
    # a ação do endereço não vale no lugar da do formulário
    for query in ("?action=json_get_perfis", "?action=get_form_inclusao"):
        assert editor.gravar(norma, query=query).status_code == 403
    for acao in ACOES:
        resposta = editor.agir(norma, acao, tipo_pk=1, variacao=0, pk_bloco=proprio.pk)
        assert resposta.status_code == 403, acao
    norma.refresh_from_db()
    assert norma.texto == "Texto original"
    assert Dispositivo.objects.count() == total


@pytest.mark.spec("API-ACS-057")
@pytest.mark.parametrize("formtype", ["get_form_alteracao", "get_form_revogacao"])
def test_registro_de_compilacao_tem_permissao_propria(
    client, usuarios, texto, dispositivo, norma, formtype
):
    bloco = dispositivo(texto())
    total = Dispositivo.objects.count()
    client.force_login(usuarios["materia"])
    campo = {
        "get_form_alteracao": "dispositivo_alterado[]",
        "get_form_revogacao": "dispositivo_revogado[]",
    }[formtype]

    resposta = Editor(client, bloco.ta).gravar(bloco, formtype, **{campo: norma.pk})

    assert resposta.status_code == 403
    assert Dispositivo.objects.count() == total


@pytest.mark.spec("API-ACS-057")
def test_operador_de_normas_compila_a_partir_do_texto_aberto(
    client, usuarios, texto, dispositivo, norma
):
    usuario = usuarios["materia"]
    usuario.user_permissions.add(
        Permission.objects.get(codename="change_dispositivo_registros_compilacao")
    )
    bloco = dispositivo(texto())
    client.force_login(usuario)
    editor = Editor(client, bloco.ta)

    registro = editor.gravar(
        bloco, "get_form_alteracao", **{"dispositivo_alterado[]": norma.pk}
    )
    alterado = norma.ta.dispositivos_set.get(ta_publicado=bloco.ta)

    assert registro.status_code == 200
    assert alterado.dispositivo_atualizador == bloco
    # o alterado por este texto é editado aqui, mesmo com a norma dele bloqueada
    assert editor.gravar(alterado).status_code == 200
    # o que ele não altera, não, nem o bloco de outro texto serve de bloco
    assert editor.gravar(norma).status_code == 403
    assert editor.gravar(norma, "get_form_alteracao").status_code == 403
    resposta = editor.agir(
        norma, "json_add_next_registra_inclusao", pk_bloco=norma.pk, tipo_pk=1
    )
    assert resposta.status_code == 403


@pytest.mark.spec("API-ACS-057")
def test_no_dispositivo_alterado_so_o_que_a_tela_oferece(
    client, usuarios, texto, dispositivo, norma
):
    """O texto aberto altera um dispositivo de uma norma bloqueada: nada alcança o resto
    dela, nem com todas as permissões da compilação."""
    usuario = usuarios["materia"]
    usuario.user_permissions.add(
        *Permission.objects.filter(
            codename__in=(
                "change_dispositivo_registros_compilacao",
                "change_dispositivo_de_vigencia_global",
            )
        )
    )
    bloco = dispositivo(texto())
    alterado = dispositivo(
        norma.ta, ta_publicado=bloco.ta, dispositivo_atualizador=bloco
    )
    client.force_login(usuario)
    editor = Editor(client, bloco.ta)
    antes = list(norma.ta.dispositivos_set.order_by("pk").values())

    for acao in (
        "json_add_next",
        "json_add_in",
        "json_delete_bloco_dispositivo",
        "json_set_dvt",
    ):
        resposta = editor.agir(alterado, acao, tipo_pk=1, variacao=0)
        assert resposta.status_code == 403, acao
    for formtype in ("get_form_alteracao", "get_form_revogacao"):
        assert editor.gravar(alterado, formtype).status_code == 403
    assert list(norma.ta.dispositivos_set.order_by("pk").values()) == antes

    for acao in ("get_actions", "get_form_base"):
        assert editor.agir(alterado, acao).status_code == 200, acao
    assert editor.gravar(alterado).status_code == 200
    arrastar = editor.agir(
        alterado, "json_drag_move_dpt_alterado", bloco_pk=bloco.pk, index=0
    )
    assert arrastar.status_code == 200
    excluir = editor.agir(alterado, "json_delete_item_dispositivo")
    assert excluir.status_code == 200


@pytest.mark.spec("API-ACS-057")
def test_vigencia_global_tem_permissao_propria(client, usuarios, texto, dispositivo):
    registro = dispositivo(texto())
    client.force_login(usuarios["materia"])

    resposta = Editor(client, registro.ta).agir(registro, "json_set_dvt")

    assert resposta.status_code == 403


@pytest.mark.spec("API-ACS-058")
def test_desbloquear_pela_api_tem_permissao_propria(client, usuarios, texto):
    ta = texto(bloqueado=True, dono=None)
    rota = f"/api/compilacao/textoarticulado/{ta.pk}/"
    muda = Permission.objects.get(codename="change_textoarticulado")

    for quem, status in (("materia", 400), ("geral", 200)):
        usuarios[quem].user_permissions.add(muda)
        client.force_login(usuarios[quem])
        # o que não é o bloqueio continua aberto a quem altera o texto
        observacao = {"observacao": "Nota"}
        for dados, esperado in ((observacao, 200), ({"editing_locked": False}, status)):
            resposta = client.patch(rota, dados, content_type="application/json")
            assert resposta.status_code == esperado, (quem, dados)
        ta.refresh_from_db()
        assert ta.editing_locked is (status == 400)


@pytest.mark.spec("API-ACS-054")
def test_a_estrutura_nao_passa_de_um_texto_a_outro(
    client, usuarios, texto, dispositivo
):
    pai, outro = dispositivo(texto()), dispositivo(texto())
    filho = dispositivo(pai.ta, dispositivo_pai=pai)
    client.force_login(usuarios["materia"])

    trocar_pai = _alterar(client, filho, dispositivo_pai=outro.pk)
    mover_filho = _alterar(client, filho, ta=outro.ta_id)
    mover_pai = _alterar(client, pai, ta=outro.ta_id)

    recusa = [ServicoDoDispositivo.OUTRO_TEXTO]
    assert trocar_pai.json() == {"dispositivo_pai": recusa}
    assert mover_filho.json() == {"dispositivo_pai": recusa}
    assert mover_pai.json() == {"ta": recusa}
    assert _alterar(client, filho, texto="Texto alterado").status_code == 200
