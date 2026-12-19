"""Quem consulta e quem altera proposição pela API (docs/specs/api/acesso.md)."""

from copy import copy
from unittest import mock

import pytest
from django.contrib.auth.models import Group, Permission
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from model_bakery import baker
from rest_framework.test import APIClient

from sapl.base.models import Autor, OperadorAutor, TipoAutor
from sapl.materia.models import (
    MateriaLegislativa,
    Proposicao,
    TipoMateriaLegislativa,
    TipoProposicao,
)
from sapl.parlamentares.models import Parlamentar
from sapl.rules import SAPL_GROUP_AUTOR

pytestmark = pytest.mark.django_db

ROTA = "/api/materia/proposicao/"
ESTADOS = ("rascunho", "enviada", "devolvida", "incorporada")
PDF = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n"


@pytest.fixture(autouse=True)
def arquivos_no_temporario(settings, tmp_path):
    """Os arquivos vão para uma pasta do teste, e a extração de assinaturas, que tem
    testes próprios, não roda."""
    settings.MEDIA_ROOT = str(tmp_path)
    with mock.patch("cmj.core.signals.signed_files_extraction_post_signal_function"):
        yield


@pytest.fixture
def contas(django_user_model):
    """Contas por papel. ``restrita`` opera o mesmo autor que ``operador``."""

    def conta(nome):
        return django_user_model.objects.create_user(
            email=f"{nome}@exemplo.invalid", password="senha-de-teste-123"
        )

    feitas = {"comum": conta("comum"), "anonimo": None}
    feitas["protocolo"] = conta("protocolo")
    feitas["protocolo"].user_permissions.add(
        Permission.objects.get(
            content_type__app_label="protocoloadm", codename="list_protocolo"
        )
    )
    feitas["superusuario"] = django_user_model.objects.create_superuser(
        email="superusuario@exemplo.invalid", password="senha-de-teste-123"
    )
    autor = outro = None
    for nome in ("operador", "restrita", "outro_operador"):
        usuario = feitas[nome] = conta(nome)
        usuario.groups.add(Group.objects.get(name=SAPL_GROUP_AUTOR))
        if nome == "outro_operador":
            outro = _autor()
        elif autor is None:
            autor = _autor()
        OperadorAutor.objects.create(
            user=usuario,
            autor=outro or autor,
            visibilidade_restrita=nome == "restrita",
            owner=usuario,
            modifier=usuario,
        )
    return feitas


def _autor():
    parlamentar = baker.make(Parlamentar)
    tipo = ContentType.objects.get_for_model(Parlamentar)
    # há um tipo de autor só por tipo de conteúdo
    tipo_de_autor = TipoAutor.objects.filter(content_type=tipo).first()
    return baker.make(
        Autor,
        tipo=tipo_de_autor or baker.make(TipoAutor, content_type=tipo),
        content_type=tipo,
        object_id=parlamentar.pk,
        nome=f"Autor {parlamentar.pk}",
    )


def _tipo_de_proposicao():
    tipo_de_materia = baker.make(TipoMateriaLegislativa)
    return baker.make(
        TipoProposicao,
        content_type=ContentType.objects.get_for_model(TipoMateriaLegislativa),
        object_id=tipo_de_materia.pk,
    )


@pytest.fixture
def proposicao(contas):
    agora = timezone.now()
    datas = {
        "rascunho": {},
        "enviada": {"data_envio": agora},
        "devolvida": {"data_devolucao": agora},
        "incorporada": {"data_envio": agora, "data_recebimento": agora},
    }

    def cria(estado="rascunho", **campos):
        dados = {
            "autor": contas["operador"].autor_set.first(),
            "user": contas["operador"],
            "tipo": _tipo_de_proposicao(),
            "descricao": f"Proposição {estado}",
            "ano": 2026,
            "numero_proposicao": 1,
            "data_envio": None,
            "data_recebimento": None,
            **datas[estado],
            **campos,
        }
        if estado == "incorporada":
            dados["content_type"] = ContentType.objects.get_for_model(
                MateriaLegislativa
            )
            # só o vínculo interessa: a matéria não é lida
            dados["object_id"] = Proposicao.objects.count() + 1
        return baker.make(Proposicao, **dados)

    return cria


def _cliente(usuario):
    cliente = APIClient()
    if usuario:
        # a conta relida não traz permissões em cache
        cliente.force_authenticate(type(usuario).objects.get(pk=usuario.pk))
    return cliente


def _consultadas(usuario, feitas):
    """Estados das proposições que a conta consulta, conferidos na lista, no detalhe e
    no arquivo."""
    cliente = _cliente(usuario)
    ids = {item["id"] for item in cliente.get(ROTA).json()["results"]}
    for feita in feitas.values():
        esperado = 200 if feita.pk in ids else 404
        for url in (f"{ROTA}{feita.pk}/", f"{ROTA}{feita.pk}/texto_original/"):
            assert cliente.get(url).status_code == esperado, url
    return {estado for estado, feita in feitas.items() if feita.pk in ids}


@pytest.mark.spec("API-ACS-059")
@pytest.mark.parametrize(
    "quem, estados",
    [
        ("anonimo", {"incorporada"}),
        ("comum", {"incorporada"}),
        ("operador", set(ESTADOS)),
        ("restrita", {"incorporada"}),
        ("outro_operador", set()),
        ("protocolo", {"enviada", "devolvida", "incorporada"}),
        ("superusuario", set(ESTADOS)),
    ],
)
def test_cada_conta_consulta_as_proposicoes_do_seu_papel(
    contas, proposicao, quem, estados
):
    feitas = {
        estado: proposicao(
            estado, texto_original=SimpleUploadedFile(f"{estado}.pdf", PDF)
        )
        for estado in ESTADOS
    }

    assert _consultadas(contas[quem], feitas) == estados


@pytest.mark.spec("API-ACS-059")
def test_operador_com_visibilidade_restrita_consulta_as_que_criou(contas, proposicao):
    propria = proposicao(user=contas["restrita"])

    resposta = _cliente(contas["restrita"]).get(f"{ROTA}{propria.pk}/")

    assert resposta.status_code == 200


@pytest.mark.spec("API-ACS-059")
def test_operador_que_tambem_e_do_protocolo_soma_os_dois_papeis(contas, proposicao):
    do_outro = contas["outro_operador"].autor_set.first()
    feitas = {
        "minha": proposicao("rascunho"),
        "enviada de outro": proposicao("enviada", autor=do_outro),
        "rascunho de outro": proposicao("rascunho", autor=do_outro),
    }
    contas["operador"].user_permissions.add(*contas["protocolo"].user_permissions.all())

    ids = {
        item["id"] for item in _cliente(contas["operador"]).get(ROTA).json()["results"]
    }

    assert ids == {feitas["minha"].pk, feitas["enviada de outro"].pk}


@pytest.mark.spec("API-ACS-059")
@pytest.mark.parametrize("quem, expandida", [("comum", False), ("superusuario", True)])
def test_a_expansao_segue_a_mesma_regra(contas, proposicao, quem, expandida):
    rascunho = proposicao()
    publica = proposicao("incorporada", proposicao_vinculada=rascunho)

    item = (
        _cliente(contas[quem])
        .get(f"{ROTA}{publica.pk}/?expand=proposicao_vinculada")
        .json()
    )

    assert isinstance(item["proposicao_vinculada"], dict) is expandida


@pytest.mark.spec("API-GER-042")
def test_operador_consulta_as_proposicoes_publicas_de_outro_parlamentar(
    contas, proposicao
):
    publica = proposicao("incorporada")
    parlamentar = publica.autor.object_id

    resposta = _cliente(contas["outro_operador"]).get(
        f"/api/parlamentares/parlamentar/{parlamentar}/proposicoes/"
    )

    assert [item["id"] for item in resposta.json()["results"]] == [publica.pk]


@pytest.mark.spec("API-ACS-060")
@pytest.mark.parametrize("quem", ["operador", "superusuario"])
def test_criar_e_excluir_e_so_pelas_telas(contas, proposicao, quem):
    existente = proposicao()
    cliente = _cliente(contas[quem])
    dados = {"tipo": existente.tipo_id, "descricao": "Nova"}

    assert cliente.post(ROTA, dados, format="json").status_code == 403
    assert cliente.delete(f"{ROTA}{existente.pk}/").status_code == 403
    assert list(Proposicao.objects.all()) == [existente]


@pytest.mark.spec("API-ACS-061")
@pytest.mark.parametrize(
    "quem, estado, status",
    [
        ("operador", "rascunho", 200),
        ("operador", "devolvida", 200),
        ("operador", "enviada", 403),
        ("operador", "incorporada", 403),
        ("superusuario", "rascunho", 200),
        ("superusuario", "enviada", 403),
        ("outro_operador", "rascunho", 404),
        ("restrita", "rascunho", 404),
        ("protocolo", "devolvida", 403),
        ("comum", "incorporada", 403),
        ("anonimo", "incorporada", 401),
    ],
)
def test_alterar_e_do_operador_do_autor_antes_do_envio(
    contas, proposicao, quem, estado, status
):
    feita = proposicao(estado)

    resposta = _cliente(contas[quem]).patch(
        f"{ROTA}{feita.pk}/", {"descricao": "Nova"}, format="json"
    )

    assert resposta.status_code == status
    feita.refresh_from_db()
    assert (feita.descricao == "Nova") is (status == 200)


@pytest.mark.spec("API-ACS-061")
def test_operador_que_tambem_e_do_protocolo_so_altera_as_do_seu_autor(
    contas, proposicao
):
    devolvida = proposicao("devolvida")
    contas["outro_operador"].user_permissions.add(
        *contas["protocolo"].user_permissions.all()
    )

    resposta = _cliente(contas["outro_operador"]).patch(
        f"{ROTA}{devolvida.pk}/", {"descricao": "Nova"}, format="json"
    )

    assert resposta.status_code == 403


@pytest.mark.spec("API-ACS-062")
def test_todo_campo_fora_do_formulario_e_do_sistema(contas, proposicao):
    """Percorre os campos do model: campo novo nasce fechado."""
    servico = Proposicao.service
    feita = Proposicao.objects.get(pk=proposicao().pk)
    do_autor = set(servico.CAMPOS_DO_AUTOR)
    assert do_autor <= {campo.name for campo in Proposicao._meta.concrete_fields}

    for campo in Proposicao._meta.concrete_fields:
        if campo.primary_key or campo.name in do_autor:
            continue
        alterada = copy(feita)
        setattr(alterada, campo.attname, object())
        with pytest.raises(ValidationError) as recusa:
            servico.validar(contas["operador"], alterada, {}, False)
        assert set(recusa.value.message_dict) == {campo.name}


@pytest.mark.spec("API-ACS-062")
@pytest.mark.parametrize(
    "campo, valor",
    [
        ("data_envio", "2026-01-01T10:00:00-03:00"),
        ("data_recebimento", "2026-01-01T10:00:00-03:00"),
        ("hash_code", "codigo"),
        ("metadata", {"chave": "valor"}),
        ("numero_proposicao", 99),
        ("cancelado", True),
    ],
)
@pytest.mark.parametrize("quem", ["operador", "superusuario"])
def test_campo_do_sistema_responde_400_com_o_campo(
    contas, proposicao, quem, campo, valor
):
    feita = proposicao()

    resposta = _cliente(contas[quem]).patch(
        f"{ROTA}{feita.pk}/", {campo: valor}, format="json"
    )

    assert resposta.status_code == 400
    assert set(resposta.json()) == {campo}


@pytest.mark.spec("API-ACS-062")
def test_o_autor_da_proposicao_nao_muda(contas, proposicao):
    feita = proposicao()
    outro = contas["outro_operador"].autor_set.first()

    resposta = _cliente(contas["operador"]).patch(
        f"{ROTA}{feita.pk}/", {"autor": outro.pk}, format="json"
    )

    assert resposta.status_code == 400
    assert set(resposta.json()) == {"autor"}
    feita.refresh_from_db()
    assert feita.autor == contas["operador"].autor_set.first()


@pytest.mark.spec("API-ACS-062")
def test_put_com_os_valores_gravados_e_aceito(contas, proposicao):
    feita = proposicao()
    cliente = _cliente(contas["operador"])
    dados = cliente.get(f"{ROTA}{feita.pk}/").json()
    # o endereço do arquivo não volta como arquivo
    dados.pop("texto_original")
    dados["descricao"] = "Nova"

    resposta = cliente.put(f"{ROTA}{feita.pk}/", dados, format="json")

    assert resposta.status_code == 200, resposta.json()
    feita.refresh_from_db()
    assert feita.descricao == "Nova"


@pytest.mark.spec("API-ACS-059", "API-ACS-062")
def test_o_assinador_lista_e_devolve_o_arquivo_assinado(contas, proposicao):
    """As duas chamadas do AssinaLegis 1.2, com os parâmetros que ele envia."""
    feita = proposicao(texto_original=SimpleUploadedFile("original.pdf", PDF))
    cliente = _cliente(contas["operador"])

    lista = cliente.get(
        ROTA, {"o": "-data_envio,-id", "page_size": 100, "expand": "autor"}
    )
    assert lista.status_code == 200
    (item,) = lista.json()["results"]
    assert item["id"] == feita.pk
    assert item["autor"]["id"] == feita.autor_id

    assinado = PDF + b"% assinado\n"
    resposta = cliente.patch(
        f"{ROTA}{feita.pk}/",
        {"texto_original": SimpleUploadedFile("arq.pdf", assinado, "application/pdf")},
        format="multipart",
    )

    assert resposta.status_code == 200, resposta.json()
    feita.refresh_from_db()
    with feita.texto_original.open() as arquivo:
        assert arquivo.read() == assinado
