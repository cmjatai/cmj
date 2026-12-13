"""Draft com mídias de verdade em disco, para os testes de edição e de conversão."""

from pathlib import Path

import pymupdf
import pytest
from django.core.files.base import ContentFile
from rest_framework.test import APIClient

from cmj.draft.models import Draft, DraftMidia

A4 = (595, 842)


def pdf(paginas=2, tamanho=A4, texto="Página"):
    doc = pymupdf.open()
    for i in range(paginas):
        doc.new_page(width=tamanho[0], height=tamanho[1]).insert_text(
            (72, 72), f"{texto} {i + 1}"
        )
    return doc.tobytes()


def pdf_com_camada_oculta(tamanho=A4):
    doc = pymupdf.open()
    pagina = doc.new_page(width=tamanho[0], height=tamanho[1])
    for texto, altura, ligada in (("VISIVEL", 100, True), ("OCULTO", 200, False)):
        camada = doc.add_ocg(texto.lower(), on=ligada)
        pagina.insert_text((50, altura), texto, fontsize=20, oc=camada)
    return doc.tobytes()


def pdf_assinado():
    """Só a estrutura que identifica a assinatura: o intervalo em volta do valor dela."""
    inicio = pdf(1)
    marca = b"\n<</Type/Sig/ByteRange [0 %10d %10d %10d]/Contents "
    antes = len(inicio) + len(marca % (0, 0, 0))
    valor = b"<00>"
    depois = b">>\n%%EOF\n"
    intervalo = marca % (antes, antes + len(valor), len(depois))
    return inicio + intervalo + valor + depois


@pytest.fixture
def draft(settings, tmp_path, django_user_model):
    settings.MEDIA_ROOT = str(tmp_path / "media")
    dono = django_user_model.objects.create_superuser(
        email="ana@exemplo.invalid", password="senha-de-teste-123"
    )
    return Draft.objects.create(owner=dono, descricao="Draft")


class _ClientComCommit(APIClient):
    """Executa o que cada requisição deixou para depois do commit, que nos testes não
    acontece."""

    def __init__(self, capturar):
        super().__init__()
        self._capturar = capturar

    def generic(self, *args, **kwargs):
        with self._capturar(execute=True):
            return super().generic(*args, **kwargs)


@pytest.fixture
def client(draft, django_capture_on_commit_callbacks):
    client = _ClientComCommit(django_capture_on_commit_callbacks)
    client.force_authenticate(user=draft.owner)
    return client


@pytest.fixture
def nova_midia(draft):
    def cria(conteudo=None, estado=DraftMidia.METADATA_PDFA_NONE, **ocrmypdf):
        conteudo = pdf() if conteudo is None else conteudo
        sequencia = draft.draftmidia_set.count() + 1
        with pymupdf.open(stream=conteudo, filetype="pdf") as doc:
            paginas = len(doc)
        midia = DraftMidia(
            draft=draft,
            sequencia=sequencia,
            arquivo=ContentFile(conteudo, name="a.pdf"),
            metadata={
                "uploadedfile": {"name": f"m{sequencia}.pdf", "paginas": paginas},
                "ocrmypdf": {"pdfa": estado, **ocrmypdf},
            },
        )
        midia.save()
        return midia

    return cria


@pytest.fixture
def arquivos_em_disco(settings):
    return lambda: sorted(
        str(a) for a in Path(settings.MEDIA_ROOT).rglob("*") if a.is_file()
    )
