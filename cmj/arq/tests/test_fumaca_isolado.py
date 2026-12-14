"""Fumaça do perfil ``isolado``: o trabalho no Draft e no arq, do login à exclusão, com o que o
perfil decidiu na carga (docs/specs/infra/perfis.md).

Só roda num pytest do perfil, com as variáveis que ele exige (docs/backend/convencoes.md). O
marcador restringe a rede ao próprio servidor, e qualquer tentativa de sair reprova o teste.
"""

from types import SimpleNamespace

import pymupdf
import pytest
from django.conf import settings
from django.contrib.auth.models import Group
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from model_bakery import baker

from cmj.arq.models import ARQCLASSE_FISICA, ARQCLASSE_LOGICA, ArqClasse, ArqDoc
from cmj.arq.tests.servidor_isolado import Estacao, FilaEmMemoria, SolrDeMentira
from cmj.celery import app
from cmj.core.tests.telas_do_isolado import Tela
from cmj.draft.models import Draft, DraftMidia
from cmj.draft.tests.conftest import pdf
from cmj.globalrules import GROUP_ARQ_OPERADOR

pytestmark = [pytest.mark.perfil_isolado, pytest.mark.django_db]

SENHA, NOVA = "senha-de-teste-123", "outra-Senha-456"

CONVERSAO = "cmj.arq.tasks.task_ocrmypdf"
ASSINATURAS = "cmj.core.tasks.signed_files_extraction"
INDEXACAO = "celery_haystack.tasks.haystack_signal"
# tudo o que o trabalho no Draft, no arq e nas contas enfileira (INFRA-PRF-077)
TAREFAS = {CONVERSAO: "cq_arq", ASSINATURAS: "cq_core", INDEXACAO: "celery"}


@pytest.fixture
def servidor(settings, tmp_path, monkeypatch, django_capture_on_commit_callbacks):
    """O servidor no ar. No fim de cada teste, confere que nenhum e-mail saiu, que só as tarefas
    conhecidas foram para a fila e que só a coleção do arq foi procurada no Solr."""
    settings.MEDIA_ROOT = str(tmp_path)
    # no host do desenvolvimento, a API converteria na hora em vez de enfileirar
    monkeypatch.setattr("cmj.api.views_draft.DEBUG", False)
    solr = SolrDeMentira()
    solr.instalar(monkeypatch)
    fila = FilaEmMemoria(app, django_capture_on_commit_callbacks)
    fila.instalar(monkeypatch)
    yield SimpleNamespace(
        fila=fila,
        solr=solr,
        estacao=lambda: Estacao(settings.BASE_URL, django_capture_on_commit_callbacks),
    )

    assert mail.outbox == []
    assert fila.filas <= set(TAREFAS.items())
    assert solr.colecoes <= {"portalcmj_arq"}


@pytest.fixture
def operador(django_user_model):
    usuario = django_user_model.objects.create_user(
        email="operador@exemplo.invalid", password=SENHA, first_name="Ana"
    )
    usuario.groups.set([Group.objects.get(name=str(GROUP_ARQ_OPERADOR))])
    return usuario


@pytest.fixture
def estacao(servidor, operador):
    """A estação do operador, que entrou pela tela."""
    estacao = servidor.estacao()
    entrou = estacao.entrar(operador.email, SENHA)
    assert [url for url, _ in entrou.redirect_chain] == ["/", "/arqadmin/classe"]
    assert entrou.status_code == 200
    # criar a conta procura assinaturas na foto dela
    assert set(servidor.fila.executar()) == {ASSINATURAS}
    return estacao


@pytest.fixture
def raizes(operador):
    """As classes sem pai, que a tela não cria."""
    return SimpleNamespace(
        sala=baker.make(
            ArqClasse, owner=operador, perfil=ARQCLASSE_FISICA, titulo="Sala", codigo=1
        ),
        atas=baker.make(
            ArqClasse, owner=operador, perfil=ARQCLASSE_LOGICA, titulo="Atas", codigo=2
        ),
    )


def paginas_deitadas(arquivo):
    """Por página, se ela aparece deitada: a conversão troca o giro por outra folha."""
    with pymupdf.open(arquivo.path) as doc:
        return [pagina.rect.width > pagina.rect.height for pagina in doc]


def midia_pronta(servidor, estacao):
    """Um draft com um PDF de duas páginas, já editado e convertido para PDF/A."""
    servidor.fila.executar()
    criado = estacao.post(
        "/api/draft/draft/", {"descricao": "Digitalização"}, "application/json"
    )
    assert criado.status_code == 201, criado.content
    draft = f"/api/draft/draft/{criado.json()['id']}/"
    enviado = estacao.post(
        f"{draft}uploadfiles/",
        {"arquivos": [SimpleUploadedFile("ata.pdf", pdf(2), "application/pdf")]},
    )
    assert enviado.status_code == 200, enviado.content
    assert enviado.json()["falhas"] == []

    midia = DraftMidia.objects.get()
    rota = f"/api/draft/draftmidia/{midia.pk}/"
    for edicao in ("rotate/?page=1&angulo=90", "delete_page/?page=2"):
        resposta = estacao.patch(f"{rota}{edicao}")
        assert resposta.status_code == 200, resposta.content
    midia.refresh_from_db()
    assert paginas_deitadas(midia.arquivo) == [True]

    assert estacao.patch(f"{rota}pdf2pdfa_rapida/").status_code == 200
    assert servidor.fila.executar() == [CONVERSAO]
    midia.refresh_from_db()
    assert midia.metadata["ocrmypdf"]["pdfa"] == DraftMidia.METADATA_PDFA_PDFA
    return midia


@pytest.mark.spec("INFRA-PRF-076")
def test_o_servidor_e_o_do_perfil(servidor):
    versao = servidor.estacao().get("/api/version").json()

    assert (versao["perfil"], versao["modulos"]) == ("isolado", ["arq"])
    assert settings.SAIDAS_EXTERNAS is False
    assert settings.REDES_SOCIAIS == ()


@pytest.mark.spec("INFRA-PRF-076")
def test_entra_troca_a_senha_e_sai(servidor, estacao, operador):
    trocou = estacao.post(
        "/user/edit/",
        {
            "first_name": "Ana",
            "last_name": "Lima",
            "cropping": "",
            "old_password": SENHA,
            "new_password1": NOVA,
            "new_password2": NOVA,
        },
    )
    assert trocou.status_code == 302, trocou.content

    saiu = estacao.post("/logout/", follow=True)
    assert [url for url, _ in saiu.redirect_chain] == ["/", "/login/"]
    assert Tela(estacao.entrar(operador.email, SENHA)).menu is None
    assert estacao.entrar(operador.email, NOVA).redirect_chain[-1][0] == (
        "/arqadmin/classe"
    )


@pytest.mark.spec("INFRA-PRF-076", "INFRA-PRF-077")
def test_o_draft_da_criacao_a_exclusao(servidor, estacao):
    assert estacao.get("/v6/draft").status_code == 200
    midia = midia_pronta(servidor, estacao)

    imagem = estacao.get(f"/api/draft/draftmidia/{midia.pk}/arquivo/?page=1&dpi=72")
    assert (imagem.status_code, imagem["Content-Type"]) == (200, "image/png")
    zipado = estacao.get(f"/api/draft/draft/{midia.draft_id}/zipfile/")
    assert b"".join(zipado.streaming_content)[:2] == b"PK"

    assert estacao.delete(f"/api/draft/draft/{midia.draft_id}/").status_code == 204
    assert not Draft.objects.exists()
    assert servidor.fila.executar() == []
    assert (CONVERSAO, "cq_arq") in servidor.fila.filas


@pytest.mark.spec("INFRA-PRF-076")
def test_a_classe_da_criacao_a_exclusao(estacao, raizes):
    sala = f"/arqadmin/classe/{raizes.sala.pk}"
    dados = {
        "codigo": 1,
        "titulo": "Caixa 1",
        "perfil": ARQCLASSE_FISICA,
        "descricao": "Atas de 2026",
        "parent": raizes.sala.pk,
    }
    criada = estacao.post(f"{sala}/create", dados)
    assert criada.status_code == 302, criada.content
    caixa = ArqClasse.objects.get(titulo="Caixa 1")
    endereco = f"/arqadmin/classe/{caixa.pk}"
    assert (criada.url, caixa.parent) == (endereco, raizes.sala)
    assert "Caixa 1" in Tela(estacao.get(sala)).html

    editada = estacao.post(f"{endereco}/edit", {**dados, "titulo": "Caixa 2"})
    assert editada.status_code == 302, editada.content
    caixa.refresh_from_db()
    assert caixa.titulo == "Caixa 2"

    assert estacao.post(f"{endereco}/delete").url == sala
    assert not ArqClasse.objects.filter(pk=caixa.pk).exists()


@pytest.mark.spec("INFRA-PRF-076", "INFRA-PRF-077")
def test_o_documento_do_draft_a_exclusao(servidor, estacao, raizes, admin_user):
    midia = midia_pronta(servidor, estacao)
    classe = f"/arqadmin/classe/{raizes.sala.pk}"
    dados = {
        "codigo": 1,
        "data": "2026-12-14",
        "titulo": "Ata da instalação",
        "descricao": "Primeira reunião",
        "classe_logica": raizes.atas.pk,
        "classe_estrutural": raizes.sala.pk,
    }
    criado = estacao.post(f"{classe}/doc/create", {**dados, "draftmidia": midia.pk})
    assert criado.status_code == 302, criado.content
    doc = ArqDoc.objects.get()
    endereco = f"{classe}/doc/{doc.pk}"
    assert criado.url == endereco
    # o arquivo sai do draft e passa ao documento
    assert not DraftMidia.objects.exists()
    arquivo = estacao.get(f"/api/arq/arqdoc/{doc.pk}/arquivo/")
    # quem entrega o arquivo é o nginx
    assert arquivo["X-Accel-Redirect"] == f"/mediaredirect/{doc.arquivo.name}"
    assert paginas_deitadas(doc.arquivo) == [True]

    assert set(servidor.fila.executar()) == {ASSINATURAS, INDEXACAO}
    (indexado,) = servidor.solr.documentos.values()
    assert indexado["id"] == f"arq.arqdoc.{doc.pk}"
    assert SolrDeMentira.TEXTO_DO_ARQUIVO in indexado["text"]

    editado = estacao.post(f"{endereco}/edit", {**dados, "titulo": "Ata da posse"})
    assert editado.status_code == 302, editado.content
    servidor.fila.executar()
    assert "Ata da posse" in Tela(estacao.get(endereco)).html

    # a pesquisa do arq ainda é só do superusuário
    gestor = servidor.estacao()
    gestor.force_login(admin_user)
    achou = Tela(gestor.get("/arqadmin/pesquisa/", {"q": "posse"}))
    assert achou.status == 200
    assert endereco in achou.html
    assert achou.de_fora == []

    assert estacao.post(f"{endereco}/delete").url == classe
    assert not ArqDoc.objects.exists()
    assert servidor.fila.executar() == [INDEXACAO]
    assert servidor.solr.documentos == {}
    assert endereco not in Tela(gestor.get("/arqadmin/pesquisa/", {"q": "posse"})).html
