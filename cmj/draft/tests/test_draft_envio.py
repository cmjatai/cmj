"""Envio de arquivos ao draft pela API (docs/specs/draft/draft.md)."""

import io
from unittest import mock

import pymupdf
import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image, ImageOps

from cmj.draft.models import Draft, DraftMidia
from cmj.draft.services.s_conversao_documento import (
    ConversorDeDocumento,
    ErroDeConversao,
)
from cmj.draft.services.s_edicao_draft import LimiteDoDraft

A4 = (595, 842)
A4_A_300_DPI = (2480, 3508)
WORD = "application/msword"


def _pdf(paginas=2, **opcoes):
    doc = pymupdf.open()
    for _ in range(paginas):
        doc.new_page(width=A4[0], height=A4[1])
    return doc.tobytes(**opcoes)


def _imagem(formato, quadros=1, modo="L", **opcoes):
    imagens = [Image.new(modo, A4_A_300_DPI, 255) for _ in range(quadros)]
    arquivo = io.BytesIO()
    if quadros > 1:
        opcoes.update(save_all=True, append_images=imagens[1:])
    imagens[0].save(arquivo, formato, dpi=(300, 300), **opcoes)
    return arquivo.getvalue()


@pytest.fixture
def enviar(draft, client):
    def envia(*arquivos):
        return client.post(
            f"/api/draft/draft/{draft.pk}/uploadfiles/",
            {"arquivos": [SimpleUploadedFile(*arquivo) for arquivo in arquivos]},
        )

    return envia


def _nomes(draft):
    return [m.metadata["uploadedfile"]["name"] for m in draft.draftmidia_set.all()]


@pytest.mark.django_db
@pytest.mark.spec("ARQ-DFT-030", "ARQ-DFT-032")
def test_cada_arquivo_vira_uma_midia_no_fim_do_draft(draft, enviar, arquivos_em_disco):
    DraftMidia.objects.create(draft=draft, sequencia=7, metadata={})

    resposta = enviar(
        ("b.pdf", _pdf(3), "application/pdf"), ("a.pdf", _pdf(1), "application/pdf")
    )

    assert resposta.status_code == 200
    assert resposta.json()["id"] == draft.pk
    assert resposta.json()["falhas"] == []
    a, b = draft.draftmidia_set.filter(sequencia__gt=7)
    assert (a.sequencia, b.sequencia) == (8, 9)
    assert a.metadata == {
        "uploadedfile": {"name": "a.pdf", "paginas": 1},
        "ocrmypdf": {"pdfa": DraftMidia.METADATA_PDFA_NONE},
    }
    assert b.metadata["uploadedfile"] == {"name": "b.pdf", "paginas": 3}
    assert a.arquivo.name.endswith(f"/{a.pk:09}.pdf")
    assert arquivos_em_disco() == sorted([a.arquivo.path, b.arquivo.path])


@pytest.mark.django_db
@pytest.mark.spec("ARQ-DFT-034", "ARQ-DFT-035")
@pytest.mark.parametrize(
    "nome, tipo, conteudo, paginas",
    [
        ("foto.jpg", "image/jpeg", _imagem("JPEG"), 1),
        ("foto.png", "image/png", _imagem("PNG"), 1),
        ("foto", "image/png", _imagem("PNG"), 1),
        ("ata.tif", "image/tiff", _imagem("TIFF", 2), 2),
        ("ata.tiff", "image/tiff", _imagem("TIFF", 2), 2),
        (
            "ata.TIFF",
            "image/tiff",
            _imagem("TIFF", 2, modo="1", compression="group4"),
            2,
        ),
    ],
    ids=["jpg", "png", "sem extensao", "tif", "tiff", "tiff de scanner"],
)
def test_imagem_vira_pdf_no_tamanho_do_papel(
    draft, enviar, nome, tipo, conteudo, paginas
):
    assert enviar((nome, conteudo, tipo)).status_code == 200

    midia = draft.draftmidia_set.get()
    assert midia.metadata["uploadedfile"] == {"name": f"{nome}.pdf", "paginas": paginas}
    doc = pymupdf.open(midia.arquivo.path)
    assert doc.is_pdf
    assert [(round(p.rect.width), round(p.rect.height)) for p in doc] == [A4] * paginas


@pytest.mark.django_db
@pytest.mark.spec("ARQ-DFT-038", "ARQ-DFT-039")
@pytest.mark.parametrize("nome", ["ata.doc", "ata.rtf", "ata.pdf", "ata sem extensao"])
def test_documento_vira_pdf_qualquer_que_seja_a_extensao(
    draft, enviar, arquivos_em_disco, nome
):
    def converter(origem, tipo, destino):
        assert tipo == "doc"
        assert origem.read_bytes() == b"documento"
        destino.write_bytes(_pdf())

    with mock.patch.object(ConversorDeDocumento, "converter", side_effect=converter):
        assert enviar((nome, b"documento", WORD)).status_code == 200

    midia = draft.draftmidia_set.get()
    assert midia.metadata["uploadedfile"] == {"name": f"{nome}.pdf", "paginas": 2}
    assert arquivos_em_disco() == [midia.arquivo.path]


@pytest.mark.django_db
@pytest.mark.spec("ARQ-DFT-033", "ARQ-DFT-040")
@pytest.mark.parametrize(
    "nome, conteudo, tipo, motivo",
    [
        ("a.gif", b"GIF89a", "image/gif", "tipo não aceito"),
        ("a.bin", _pdf(), "application/octet-stream", "tipo não aceito"),
        ("a.pdf", b"texto", "application/pdf", "PDF"),
        ("a.pdf", _imagem("PNG"), "application/pdf", "não é um PDF"),
        (
            "a.pdf",
            _pdf(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="1", owner_pw="2"),
            "application/pdf",
            "senha",
        ),
        ("a.jpg", b"texto", "image/jpeg", "imagem"),
        ("a.tif", _pdf(), "image/tiff", "imagem"),
    ],
    ids=["gif", "desconhecido", "texto", "imagem", "senha", "jpg ruim", "tif ruim"],
)
def test_arquivo_recusado_nao_deixa_midia_nem_arquivo(
    draft, enviar, arquivos_em_disco, nome, conteudo, tipo, motivo
):
    resposta = enviar((nome, conteudo, tipo))

    assert resposta.status_code == 400
    (mensagem,) = resposta.json()
    assert mensagem.startswith(f"{nome}: ")
    assert motivo in mensagem
    assert not draft.draftmidia_set.exists()
    assert arquivos_em_disco() == []


@pytest.mark.django_db
@pytest.mark.spec("ARQ-DFT-040")
def test_pdf_com_senha_so_de_permissoes_e_aceito(draft, enviar):
    pdf = _pdf(encryption=pymupdf.PDF_ENCRYPT_AES_256, owner_pw="2")

    assert enviar(("a.pdf", pdf, "application/pdf")).status_code == 200
    assert draft.draftmidia_set.get().metadata["uploadedfile"]["paginas"] == 2


@pytest.mark.django_db
@pytest.mark.spec("ARQ-DFT-037", "ARQ-DFT-041")
def test_arquivo_danificado_nao_impede_os_outros(draft, enviar):
    png = _imagem("PNG")
    sem_paginas = pymupdf.open(stream=_pdf(1))
    raiz = int(
        sem_paginas.xref_get_key(sem_paginas.pdf_catalog(), "Pages")[1].split()[0]
    )
    sem_paginas.xref_set_key(raiz, "Kids", f"[{raiz} 0 R]")

    resposta = enviar(
        ("a.pdf", _pdf(), "application/pdf"),
        ("b.png", png[: len(png) // 2], "image/png"),
        ("c.pdf", sem_paginas.tobytes(), "application/pdf"),
        ("d.pdf", _pdf(), "application/pdf"),
    )

    assert resposta.status_code == 200
    assert [f.split(":")[0] for f in resposta.json()["falhas"]] == ["b.png", "c.pdf"]
    assert _nomes(draft) == ["a.pdf", "d.pdf"]


@pytest.mark.django_db
@pytest.mark.spec("ARQ-DFT-035")
@pytest.mark.parametrize("orientacao", range(1, 9))
def test_tiff_segue_a_orientacao_marcada_nele(draft, enviar, orientacao):
    em_pe = Image.new("RGB", (200, 300), "white")
    em_pe.paste("black", (0, 0, 60, 60))
    marcas = Image.Exif()
    marcas[0x0112] = orientacao
    arquivo = io.BytesIO()
    em_pe.save(arquivo, "TIFF", exif=marcas, dpi=(72, 72))
    arquivo.seek(0)
    esperado = ImageOps.exif_transpose(Image.open(arquivo))

    enviar(("a.tif", arquivo.getvalue(), "image/tiff"))

    pixmap = pymupdf.open(draft.draftmidia_set.get().arquivo.path)[0].get_pixmap()
    assert (pixmap.width, pixmap.height) == esperado.size
    for x in (10, pixmap.width - 10):
        for y in (10, pixmap.height - 10):
            assert pixmap.pixel(x, y) == esperado.getpixel((x, y))


@pytest.mark.django_db
@pytest.mark.spec("ARQ-DFT-041")
def test_draft_excluido_durante_o_envio(draft, enviar):
    def converter(origem, tipo, destino):
        destino.write_bytes(_pdf())
        Draft.objects.filter(pk=draft.pk).delete()

    with mock.patch.object(ConversorDeDocumento, "converter", side_effect=converter):
        resposta = enviar(("a.doc", b"documento", WORD))

    assert resposta.status_code == 400
    assert "excluído" in resposta.json()[0]


@pytest.mark.django_db
@pytest.mark.spec("ARQ-DFT-037", "ARQ-DFT-041")
def test_falha_de_um_arquivo_nao_impede_os_outros(draft, enviar):
    with mock.patch.object(
        ConversorDeDocumento, "converter", side_effect=ErroDeConversao("Não deu.")
    ):
        resposta = enviar(
            ("a.pdf", _pdf(), "application/pdf"),
            ("b.doc", b"documento", WORD),
            ("c.gif", b"GIF89a", "image/gif"),
            ("d.pdf", _pdf(), "application/pdf"),
        )

    assert resposta.status_code == 200
    falha_b, falha_c = resposta.json()["falhas"]
    assert falha_b == "b.doc: Não deu."
    assert falha_c.startswith("c.gif: ")
    assert _nomes(draft) == ["a.pdf", "d.pdf"]
    assert [m.sequencia for m in draft.draftmidia_set.all()] == [1, 2]


@pytest.mark.django_db
@pytest.mark.spec("ARQ-DFT-042")
@pytest.mark.parametrize(
    "limite, valor, motivo",
    [
        ("ARQUIVO", 100, "passa de"),
        ("PAGINAS", 1, "2 páginas"),
        ("MIDIAS", 0, "arquivos"),
    ],
)
def test_limites_do_envio(draft, enviar, limite, valor, motivo):
    with mock.patch.object(LimiteDoDraft, limite, valor):
        resposta = enviar(("a.pdf", _pdf(2), "application/pdf"))

    assert resposta.status_code == 400
    assert motivo in resposta.json()[0]
    assert not draft.draftmidia_set.exists()
