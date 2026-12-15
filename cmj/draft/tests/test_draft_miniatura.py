"""Versão do arquivo da mídia, que a tela usa no endereço da miniatura."""

import os

import pymupdf
import pytest
from django.core.files.base import ContentFile
from rest_framework.test import APIClient

from cmj.draft.models import Draft, DraftMidia


@pytest.fixture
def midia(settings, tmp_path, django_user_model):
    settings.MEDIA_ROOT = str(tmp_path)
    dono = django_user_model.objects.create_superuser(
        email="ana@exemplo.invalid", password="senha-de-teste-123"
    )
    doc = pymupdf.open()
    doc.new_page(width=200, height=400)
    midia = DraftMidia(
        draft=Draft.objects.create(owner=dono, descricao="Draft"),
        metadata={
            "uploadedfile": {"name": "ata.pdf", "paginas": 1},
            "ocrmypdf": {"pdfa": DraftMidia.METADATA_PDFA_NONE},
        },
        arquivo=ContentFile(doc.tobytes(), name="ata.pdf"),
    )
    midia.save()
    os.utime(midia.arquivo.path, (1_700_000_000, 1_700_000_000))
    return midia


@pytest.fixture
def client(midia):
    client = APIClient()
    client.force_authenticate(user=midia.draft.owner)
    return client


def _tamanho_da_miniatura(client, rota):
    png = client.get(f"{rota}arquivo/?page=1&dpi=72")
    assert png.status_code == 200
    pixmap = pymupdf.Pixmap(png.content)
    return pixmap.width, pixmap.height


@pytest.mark.django_db
@pytest.mark.spec("ARQ-DFT-110")
def test_versao_do_arquivo_muda_so_quando_ele_e_regravado(midia, client):
    rota = f"/api/draft/draftmidia/{midia.pk}/"
    antes = client.get(rota).json()["arquivo_versao"]

    assert antes == 1_700_000_000_000
    assert _tamanho_da_miniatura(client, rota) == (200, 400)
    assert client.get(rota).json()["arquivo_versao"] == antes

    girada = client.patch(f"{rota}rotate/?page=1&angulo=90")

    assert girada.status_code == 200
    assert girada.json()["arquivo_versao"] > antes
    assert _tamanho_da_miniatura(client, rota) == (400, 200)
    assert client.get(rota).json()["arquivo_versao"] == girada.json()["arquivo_versao"]


@pytest.mark.django_db
@pytest.mark.spec("ARQ-DFT-110")
def test_versao_e_zero_sem_arquivo_em_disco(midia, client):
    os.remove(midia.arquivo.path)

    item = client.get(f"/api/draft/draftmidia/{midia.pk}/").json()

    assert item["arquivo_versao"] == 0
