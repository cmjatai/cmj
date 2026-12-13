"""Formulários de cadastro do ArqDoc: a escolha do arquivo entre as mídias do draft."""

import pytest
from django.utils.html import escape
from model_bakery import baker

from cmj.arq.forms import ArqDocBulkCreateForm, ArqDocForm
from cmj.arq.models import (
    ARQCLASSE_FISICA,
    ARQCLASSE_LOGICA,
    ArqClasse,
    ArqDoc,
)
from cmj.draft.models import Draft, DraftMidia


@pytest.fixture
def classes(django_user_model):
    owner = django_user_model.objects.create_user(
        email="arquivo@exemplo.invalid", password="senha-de-teste-123"
    )
    return {
        "classe_estrutural": baker.make(
            ArqClasse, owner=owner, perfil=ARQCLASSE_FISICA, titulo="Sala"
        ).id,
        "classe_logica": baker.make(
            ArqClasse, owner=owner, perfil=ARQCLASSE_LOGICA, titulo="Atas"
        ).id,
    }


@pytest.fixture
def midias(django_user_model):
    """Dois usuários, cada um com uma mídia pronta (PDF/A) no próprio draft."""
    feitas = {}
    for nome in ("ana", "bia"):
        user = django_user_model.objects.create_user(
            email=f"{nome}@exemplo.invalid", password="senha-de-teste-123"
        )
        feitas[nome] = baker.make(
            DraftMidia,
            draft=baker.make(Draft, owner=user, descricao=f"Draft de {nome}"),
            metadata={
                "uploadedfile": {"name": f"{nome}.pdf", "paginas": 1},
                "ocrmypdf": {"pdfa": DraftMidia.METADATA_PDFA_PDFA},
            },
        )
    return feitas


def _form(form_class, user, classes, draftmidia):
    data = {
        "codigo": 1,
        "data": "2026-01-01",
        "titulo": "Ata",
        "descricao": "Ata da sessão",
        "draftmidia": draftmidia,
        **classes,
    }
    initial = {
        "request_user": user,
        "codigo": 1,
        "classe_estrutural": classes["classe_estrutural"],
    }
    return form_class(data=data, initial=initial)


@pytest.mark.django_db
def test_cadastro_aceita_so_midia_de_draft_do_usuario(classes, midias):
    ana = midias["ana"].draft.owner

    form = _form(ArqDocForm, ana, classes, midias["ana"].id)
    assert form.is_valid(), form.errors
    assert form.cleaned_data["draftmidia"] == midias["ana"]

    form = _form(ArqDocForm, ana, classes, midias["bia"].id)
    assert not form.is_valid()
    assert list(form.errors) == ["draftmidia"]


@pytest.mark.django_db
def test_cadastro_em_lote_aceita_so_midias_de_draft_do_usuario(classes, midias):
    ana = midias["ana"].draft.owner

    form = _form(ArqDocBulkCreateForm, ana, classes, [midias["ana"].id])
    assert form.is_valid(), form.errors
    assert list(form.cleaned_data["draftmidia"]) == [midias["ana"]]

    ids = [midias["ana"].id, midias["bia"].id]
    form = _form(ArqDocBulkCreateForm, ana, classes, ids)
    assert not form.is_valid()
    assert list(form.errors) == ["draftmidia"]


@pytest.mark.django_db
@pytest.mark.parametrize("form_class", [ArqDocForm, ArqDocBulkCreateForm])
def test_cadastro_oferece_as_midias_prontas_do_usuario(form_class, classes, midias):
    ana = midias["ana"].draft.owner

    opcoes = _form(form_class, ana, classes, None).fields["draftmidia"].choices

    assert [valor for valor, _ in opcoes if valor] == [midias["ana"].id]


@pytest.mark.django_db
def test_cadastro_em_lote_mostra_o_titulo_do_draft_como_foi_escrito(
    admin_client, admin_user, classes
):
    titulo = "Atas {{ 7|add:1 }} {% now 'Y' %} {% inexistente %} & outras"
    baker.make(
        DraftMidia,
        draft=baker.make(Draft, owner=admin_user, descricao=titulo),
        metadata={
            "uploadedfile": {"name": "a.pdf", "paginas": 1},
            "ocrmypdf": {"pdfa": DraftMidia.METADATA_PDFA_PDFA},
        },
    )

    resposta = admin_client.get(
        f"/arqadmin/classe/{classes['classe_estrutural']}/doc/bulk_create"
    )

    assert resposta.status_code == 200
    assert f"<em>Draft a Importar: {escape(titulo)}</em>" in resposta.content.decode()


@pytest.mark.django_db
def test_cadastro_em_lote_abre_sem_midia_pronta(admin_client, classes):
    resposta = admin_client.get(
        f"/arqadmin/classe/{classes['classe_estrutural']}/doc/bulk_create"
    )

    assert resposta.status_code == 200
    assert "Draft a Importar:" in resposta.content.decode()


@pytest.mark.django_db
@pytest.mark.parametrize("descricao", [None, "", "Título " * 40])
def test_cadastro_em_lote_monta_o_titulo_com_o_nome_do_draft(
    classes, nova_midia, draft, descricao
):
    Draft.objects.filter(pk=draft.pk).update(descricao=descricao)
    midia = nova_midia(estado=DraftMidia.METADATA_PDFA_PDFA)
    form = _form(ArqDocBulkCreateForm, draft.owner, classes, [midia.id])

    assert form.is_valid(), form.errors
    form.save()

    titulo = ArqDoc.objects.get().titulo
    inicio = (descricao or f"Draft {draft.pk} - m1.pdf")[:200]
    assert titulo.startswith(inicio)
    assert len(titulo) <= 250


@pytest.mark.django_db
@pytest.mark.spec("ARQ-DFT-143")
@pytest.mark.parametrize("tela", ["create", "bulk_create"])
def test_cadastro_pede_a_imagem_da_midia_na_rota_do_draft(admin_client, classes, tela):
    html = admin_client.get(
        f"/arqadmin/classe/{classes['classe_estrutural']}/doc/{tela}"
    ).content.decode()

    assert html.count("/api/draft/draftmidia/${") == 2
    assert "/api/arq/" not in html


@pytest.mark.django_db
@pytest.mark.parametrize(
    "view, modelo",
    [("table", "arq/arqclasse_list.html"), ("tree", "arq/arqclasse_tree.html")],
)
def test_tela_da_classe_nao_oferece_o_arqview(admin_client, classes, view, modelo):
    resposta = admin_client.get(
        f"/arqadmin/classe/{classes['classe_estrutural']}?view={view}"
    )

    assert resposta.status_code == 200
    assert modelo in [t.name for t in resposta.templates]
    html = resposta.content.decode()
    assert "Listagem Completa" in html
    assert "ArqView" not in html
    assert 'href="/arq/' not in html
