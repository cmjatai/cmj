"""Edição das páginas e zip do draft (docs/specs/draft/draft.md)."""

import hashlib
import io
import zipfile
from pathlib import Path
from unittest import mock

import pymupdf
import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image

from cmj.draft.models import Draft, DraftMidia
from cmj.draft.services.s_edicao_draft import LimiteDoDraft
from cmj.draft.tests.conftest import A4, pdf, pdf_com_camada_oculta

A0, A3, A5 = (2384, 3370), (842, 1191), (420, 595)
CARTA = (612, 792)

pytestmark = pytest.mark.django_db


def _abrir(midia):
    midia.refresh_from_db()
    return pymupdf.open(midia.arquivo.path)


def _textos(midia):
    return [pagina.get_text().strip() for pagina in _abrir(midia)]


def _tamanhos(midia):
    return [(round(p.rect.width), round(p.rect.height)) for p in _abrir(midia)]


def _com_paginas(*tamanhos):
    doc = pymupdf.open()
    for tamanho in tamanhos:
        doc.new_page(width=tamanho[0], height=tamanho[1]).insert_text((20, 40), "T")
    return doc


@pytest.fixture
def editar(client):
    def edita(midia, action, **params):
        consulta = "&".join(f"{k}={v}" for k, v in params.items())
        return client.patch(f"/api/draft/draftmidia/{midia.pk}/{action}/?{consulta}")

    return edita


@pytest.mark.spec("ARQ-DFT-064")
def test_padronizar_deixa_todas_as_paginas_em_a4(editar, nova_midia):
    deitado = A0[::-1]
    midia = nova_midia(_com_paginas(A0, deitado, A3, CARTA, A5, A4).tobytes())

    resposta = editar(midia, "padronizar_a4")

    assert resposta.status_code == 200
    assert _tamanhos(midia) == [A4, A4[::-1], A4, A4, A4, A4]
    assert _textos(midia) == ["T"] * 6
    assert midia.metadata["uploadedfile"] == {"name": "m1.pdf", "paginas": 6}


@pytest.mark.spec("ARQ-DFT-064")
def test_pagina_grande_e_reduzida_inteira_e_a_pequena_centralizada(editar, nova_midia):
    doc = pymupdf.open()
    for largura, altura in ((2000, 2000), (200, 300)):
        pagina = doc.new_page(width=largura, height=altura)
        pagina.draw_rect(pagina.rect, color=None, fill=(0, 0, 0))
    midia = nova_midia(doc.tobytes())

    editar(midia, "padronizar_a4")

    grande, pequena = [p.get_drawings()[0]["rect"] for p in _abrir(midia)]
    assert [round(v) for v in grande] == [0, 124, 595, 718]
    assert [round(v) for v in pequena] == [198, 271, 398, 571]


@pytest.mark.spec("ARQ-DFT-065")
def test_padronizar_mantem_a_imagem_com_todos_os_pixels(editar, nova_midia):
    jpg = io.BytesIO()
    Image.effect_noise((3000, 2000), 50).convert("RGB").save(jpg, "JPEG")
    doc = pymupdf.open()
    doc.new_page(width=3000, height=2000).insert_image(
        pymupdf.Rect(0, 0, 3000, 2000), stream=jpg.getvalue()
    )
    midia = nova_midia(doc.tobytes())

    editar(midia, "padronizar_a4")

    doc = _abrir(midia)
    (imagem,) = doc[0].get_image_info(xrefs=True)
    assert (imagem["width"], imagem["height"]) == (3000, 2000)
    guardada = doc.extract_image(imagem["xref"])["image"]
    assert hashlib.md5(guardada).digest() == hashlib.md5(jpg.getvalue()).digest()


@pytest.mark.spec("ARQ-DFT-065")
def test_padronizar_leva_rotacao_anotacao_links_sumario_e_titulo(editar, nova_midia):
    doc = _com_paginas(A0, A0)
    doc[0].set_rotation(90)
    doc[1].add_freetext_annot(pymupdf.Rect(900, 900, 1500, 1000), "Anotado")
    doc[1].insert_link(
        {
            "kind": pymupdf.LINK_URI,
            "from": pymupdf.Rect(0, 0, 238, 337),
            "uri": "https://exemplo.invalid/",
        }
    )
    doc[1].insert_link(
        {"kind": pymupdf.LINK_GOTO, "from": pymupdf.Rect(0, 400, 200, 500), "page": 0}
    )
    doc.set_toc([[1, "Planta", 2]])
    doc.set_metadata({"title": "Projeto"})
    midia = nova_midia(doc.tobytes())

    editar(midia, "padronizar_a4")

    novo = _abrir(midia)
    assert _tamanhos(midia) == [A4[::-1], A4]
    assert "Anotado" in novo[1].get_text()
    externo, interno = novo[1].get_links()
    assert externo["uri"] == "https://exemplo.invalid/"
    assert list(externo["from"]) == pytest.approx([0, 0, 59.4, 84.1], abs=1)
    assert interno["page"] == 0
    assert novo.get_toc() == [[1, "Planta", 2]]
    assert novo.metadata["title"] == "Projeto"


@pytest.mark.spec("ARQ-DFT-064")
def test_padronizar_aceita_pagina_em_branco(editar, nova_midia):
    doc = pymupdf.open()
    doc.new_page(width=A0[0], height=A0[1])
    midia = nova_midia(doc.tobytes())

    assert editar(midia, "padronizar_a4").status_code == 200
    assert _tamanhos(midia) == [A4]


@pytest.mark.spec("ARQ-DFT-064")
def test_padronizar_pdf_que_ja_e_a4_nao_muda_nada(editar, nova_midia):
    midia = nova_midia(pdf(2), DraftMidia.METADATA_PDFA_PDFA)
    antes = Path(midia.arquivo.path).read_bytes()

    assert editar(midia, "padronizar_a4").status_code == 200

    midia.refresh_from_db()
    assert midia.metadata["ocrmypdf"] == {"pdfa": DraftMidia.METADATA_PDFA_PDFA}
    assert Path(midia.arquivo.path).read_bytes() == antes


@pytest.mark.spec("ARQ-DFT-066")
def test_envio_informa_as_midias_com_pagina_grande(draft, client):
    arquivos = [
        SimpleUploadedFile(nome, _com_paginas(*t).tobytes(), "application/pdf")
        for nome, t in (
            ("a.pdf", [A4, CARTA]),
            ("b.pdf", [A4, A3]),
            ("c.pdf", [A0]),
        )
    ]

    resposta = client.post(
        f"/api/draft/draft/{draft.pk}/uploadfiles/", {"arquivos": arquivos}
    )

    _, b, c = draft.draftmidia_set.all()
    assert resposta.json()["grandes"] == [b.pk, c.pk]


@pytest.mark.spec("ARQ-DFT-055", "ARQ-DFT-058")
def test_girar_muda_so_a_pagina_pedida_e_mantem_o_resto(editar, nova_midia):
    doc = pymupdf.open(stream=pdf(3))
    doc.set_toc([[1, "Parte", 2]])
    doc.set_metadata({"title": "Ata"})
    midia = nova_midia(doc.tobytes(), DraftMidia.METADATA_PDFA_PDFA)

    assert editar(midia, "rotate", page=2, angulo=90).status_code == 200
    assert [p.rotation for p in _abrir(midia)] == [0, 90, 0]
    editar(midia, "rotate", page=2, angulo=-180)

    novo = _abrir(midia)
    assert [p.rotation for p in novo] == [0, 270, 0]
    assert novo.get_toc() == [[1, "Parte", 2]]
    assert novo.metadata["title"] == "Ata"
    assert midia.metadata["ocrmypdf"] == {"pdfa": DraftMidia.METADATA_PDFA_NONE}


@pytest.mark.spec("ARQ-DFT-056", "ARQ-DFT-057")
@pytest.mark.parametrize(
    "action, params",
    [
        ("rotate", {"page": 0}),
        ("rotate", {"page": -1}),
        ("rotate", {"page": 4}),
        ("rotate", {"page": "x"}),
        ("rotate", {"angulo": 45}),
        ("rotate", {"angulo": "x"}),
        ("delete_page", {}),
        ("delete_page", {"page": 0}),
        ("delete_page", {"page": 4}),
    ],
)
def test_parametro_invalido_responde_400_e_nao_altera(
    editar, nova_midia, arquivos_em_disco, action, params
):
    midia = nova_midia(pdf(3))
    antes = Path(midia.arquivo.path).read_bytes()

    resposta = editar(midia, action, **params)

    assert resposta.status_code == 400
    assert resposta.json()["message"]
    assert Path(midia.arquivo.path).read_bytes() == antes
    assert arquivos_em_disco() == [midia.arquivo.path]


@pytest.mark.spec("ARQ-DFT-057")
@pytest.mark.parametrize("pagina, restam", [(1, [2, 3]), (2, [1, 3]), (3, [1, 2])])
def test_excluir_tira_so_a_pagina_pedida(client, editar, nova_midia, pagina, restam):
    midia = nova_midia(pdf(3))

    resposta = editar(midia, "delete_page", page=pagina)

    assert resposta.status_code == 200
    assert _textos(midia) == [f"Página {n}" for n in restam]
    assert resposta.json()["metadata"]["uploadedfile"]["paginas"] == 2
    url = f"/api/draft/draftmidia/{midia.pk}/delete_page/?page=1"
    assert client.get(url).status_code == 405


@pytest.mark.spec("ARQ-DFT-057")
def test_unica_pagina_nao_e_excluida(editar, nova_midia):
    midia = nova_midia(pdf(1))

    resposta = editar(midia, "delete_page", page=1)

    assert resposta.status_code == 400
    assert "só tem uma página" in resposta.json()["message"]


@pytest.mark.spec("ARQ-DFT-050", "ARQ-DFT-058")
def test_unir_junta_na_ordem_e_mantem_o_sumario(
    draft, client, nova_midia, arquivos_em_disco
):
    Draft.objects.filter(pk=draft.pk).update(descricao="Atas 12/2026")
    com_toc = pymupdf.open(stream=pdf(2, texto="B"))
    com_toc.set_toc([[1, "Cap", 2]])
    a, b = nova_midia(pdf(1, texto="A")), nova_midia(com_toc.tobytes())

    resposta = client.patch(f"/api/draft/draft/{draft.pk}/unirmidias/")

    assert resposta.status_code == 200
    assert list(draft.draftmidia_set.all()) == [a]
    assert _textos(a) == ["A 1", "B 1", "B 2"]
    assert _abrir(a).get_toc() == [[1, "Cap", 3]]
    assert a.sequencia == 1
    assert a.metadata["uploadedfile"] == {"name": "Atas 12 2026.pdf", "paginas": 3}
    assert arquivos_em_disco() == [a.arquivo.path]


@pytest.mark.spec("ARQ-DFT-053")
def test_decompor_troca_a_midia_pelas_paginas_dela(
    draft, client, editar, nova_midia, arquivos_em_disco
):
    antes, meio, depois = nova_midia(pdf(1)), nova_midia(pdf(3)), nova_midia(pdf(1))

    assert editar(meio, "decompor").status_code == 200

    midias = list(draft.draftmidia_set.all())
    nomes = [m.metadata["uploadedfile"]["name"] for m in midias]
    assert [m.sequencia for m in midias] == [1, 2, 3, 4, 5]
    assert nomes == ["m1.pdf", "m2-p001.pdf", "m2-p002.pdf", "m2-p003.pdf", "m3.pdf"]
    assert [_textos(m) for m in midias[1:4]] == [[f"Página {n}"] for n in (1, 2, 3)]
    assert (midias[0], midias[-1]) == (antes, depois)
    # cada mídia tem o próprio arquivo, com o próprio id
    assert arquivos_em_disco() == sorted(m.arquivo.path for m in midias)
    assert all(m.arquivo.path.endswith(f"/{m.pk:09}.pdf") for m in midias)


@pytest.mark.spec("ARQ-DFT-053")
def test_decompor_uma_pagina_nao_muda_nada(editar, nova_midia):
    midia = nova_midia(pdf(1))

    assert editar(midia, "decompor").json()["id"] == midia.pk


def _sem_arquivo(midia):
    Path(midia.arquivo.path).unlink()


def _que_nao_e_pdf(midia):
    Path(midia.arquivo.path).write_bytes(b"texto")


def _com_senha(midia):
    doc = pymupdf.open(stream=pdf())
    conteudo = doc.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="1")
    Path(midia.arquivo.path).write_bytes(conteudo)


@pytest.mark.spec("ARQ-DFT-052")
@pytest.mark.parametrize("estraga", [_sem_arquivo, _que_nao_e_pdf, _com_senha])
def test_arquivo_que_nao_abre_e_recusado_com_o_nome(
    draft, client, editar, nova_midia, estraga
):
    boa, ruim = nova_midia(), nova_midia()
    estraga(ruim)
    antes = Path(boa.arquivo.path).read_bytes()
    registros = list(draft.draftmidia_set.values())

    respostas = [
        client.patch(f"/api/draft/draft/{draft.pk}/unirmidias/"),
        editar(ruim, "decompor"),
        editar(ruim, "rotate"),
        editar(ruim, "delete_page", page=1),
        editar(ruim, "padronizar_a4"),
    ]

    for resposta in respostas:
        assert resposta.status_code == 409
        assert resposta.json()["message"].startswith("m2.pdf: ")
    assert list(draft.draftmidia_set.values()) == registros
    assert Path(boa.arquivo.path).read_bytes() == antes


def _zip(client, draft):
    resposta = client.get(f"/api/draft/draft/{draft.pk}/zipfile/")
    assert resposta.status_code == 200
    assert resposta["Content-Type"] == "application/zip"
    return zipfile.ZipFile(io.BytesIO(b"".join(resposta.streaming_content)))


@pytest.mark.spec("ARQ-DFT-090", "ARQ-DFT-091")
def test_zip_separa_os_nomes_repetidos_e_relaciona_os_ausentes(
    draft, client, nova_midia
):
    midias = [nova_midia(pdf(1, texto=t)) for t in "ABCDE"]
    for midia, nome in zip(midias, ("ata.pdf", "ata.pdf", "ATA.pdf", "x.pdf", None)):
        midia.metadata = nome and {"uploadedfile": {"name": nome, "paginas": 1}}
        midia.save()
    _sem_arquivo(midias[3])

    arquivo = _zip(client, draft)

    sem_nome = f"{midias[4].pk:09}.pdf"
    faltaram = "arquivos que faltaram.txt"
    assert arquivo.namelist() == [
        "ata.pdf",
        "ata (2).pdf",
        "ATA (3).pdf",
        sem_nome,
        faltaram,
    ]
    assert arquivo.read("ata (2).pdf") == Path(midias[1].arquivo.path).read_bytes()
    assert arquivo.read(faltaram).decode() == "x.pdf\n"


@pytest.mark.spec("ARQ-DFT-090")
def test_zip_de_draft_vazio(draft, client):
    assert _zip(client, draft).namelist() == []


@pytest.mark.spec("ARQ-DFT-020", "ARQ-DFT-021", "ARQ-DFT-023")
def test_criacao_de_draft_pela_api(draft, client):
    rota = "/api/draft/draft/"

    criado = client.post(rota, {"descricao": "Novo"}, format="json")
    assert criado.status_code == 201
    assert Draft.objects.get(pk=criado.json()["id"]).owner == draft.owner

    assert client.post(rota, {"descricao": "Form"}).status_code == 201
    assert client.post(rota, {"descricao": None}, format="json").status_code == 201
    assert client.post(rota, [1], format="json").status_code == 400
    assert len(client.get(f"{rota}?get_all=True").json()) == 4


def _desenho(pagina, area=None):
    """A página reduzida a uma grade de tons, para comparar sem depender de pixels."""
    area = area or pagina.rect
    escala = pymupdf.Matrix(600 / area.width, 600 / area.height)
    pixmap = pagina.get_pixmap(matrix=escala, clip=area, colorspace=pymupdf.csGRAY)
    imagem = Image.frombytes("L", (pixmap.width, pixmap.height), pixmap.samples)
    return list(imagem.resize((20, 20), Image.Resampling.BOX).getdata())


@pytest.mark.spec("ARQ-DFT-064")
@pytest.mark.parametrize("rotacao", [0, 90, 180, 270])
@pytest.mark.parametrize("recorte", [None, (300, 300, 950, 1200)])
def test_padronizar_mostra_o_mesmo_que_a_pagina_mostrava(
    editar, nova_midia, rotacao, recorte
):
    doc = pymupdf.open()
    pagina = doc.new_page(width=1000, height=1400)
    for i, (x, y) in enumerate(((50, 60), (600, 350), (350, 1000), (800, 1100))):
        pagina.draw_rect((x, y, x + 120, y + 60 + 20 * i), fill=(i / 5, 0, 0))
    if recorte:
        pagina.set_cropbox(pymupdf.Rect(recorte))
    pagina.set_rotation(rotacao)
    antes, (w, h) = _desenho(doc[0]), doc[0].rect.br
    midia = nova_midia(doc.tobytes())

    editar(midia, "padronizar_a4")

    folha = _abrir(midia)[0]
    largura, altura = folha.rect.br
    escala = min(largura / w, altura / h)
    x, y = (largura - w * escala) / 2, (altura - h * escala) / 2
    area = pymupdf.Rect(x, y, x + w * escala, y + h * escala)
    assert sorted((largura, altura)) == list(A4)
    assert _desenho(folha, area) == pytest.approx(antes, abs=12)


@pytest.mark.spec("ARQ-DFT-065")
def test_padronizar_mantem_camada_oculta_e_destino_do_sumario(editar, nova_midia):
    doc = pymupdf.open(stream=pdf_com_camada_oculta(A0))
    destino = {"kind": pymupdf.LINK_GOTO, "page": 0, "to": pymupdf.Point(0, 1685)}
    doc.set_toc([[1, "Meio", 1, destino]])
    midia = nova_midia(doc.tobytes())

    editar(midia, "padronizar_a4")

    novo = _abrir(midia)
    assert novo[0].get_text().split() == ["VISIVEL"]
    assert [c["on"] for c in novo.get_ocgs().values()] == [True, False]
    assert novo.get_toc(simple=False)[0][3]["to"].y == pytest.approx(421, abs=2)


@pytest.mark.spec("ARQ-DFT-067")
def test_unir_pede_confirmacao_quando_ha_camada_oculta(draft, client, nova_midia):
    nova_midia(), nova_midia(pdf_com_camada_oculta())
    rota = f"/api/draft/draft/{draft.pk}/unirmidias/"

    resposta = client.patch(rota)

    assert resposta.status_code == 409
    assert resposta.json()["confirmar"] is True
    assert "m2.pdf tem camada oculta" in resposta.json()["message"]
    assert draft.draftmidia_set.count() == 2
    assert client.patch(f"{rota}?confirma=1").status_code == 200


@pytest.mark.spec("ARQ-DFT-053")
def test_decompor_mantem_a_camada_oculta(draft, editar, nova_midia):
    doc = pymupdf.open(stream=pdf_com_camada_oculta())
    doc.new_page().insert_text((50, 50), "SEGUNDA")
    midia = nova_midia(doc.tobytes())

    editar(midia, "decompor")

    textos = [_textos(m) for m in draft.draftmidia_set.all()]
    assert textos == [["VISIVEL"], ["SEGUNDA"]]


@pytest.mark.spec("ARQ-DFT-058")
def test_excluir_pagina_de_pdf_com_sumario_em_ciclo(editar, nova_midia):
    doc = pymupdf.open(stream=pdf(3))
    doc.set_toc([[1, "a", 1], [1, "b", 2], [1, "c", 3]])
    xrefs = [item[3]["xref"] for item in doc.get_toc(simple=False)]
    doc.xref_set_key(xrefs[-1], "Next", f"{xrefs[0]} 0 R")
    midia = nova_midia(doc.tobytes())

    assert editar(midia, "delete_page", page=2).status_code == 200
    assert _textos(midia) == ["Página 1", "Página 3"]


@pytest.mark.spec("ARQ-DFT-052")
def test_pdf_com_referencia_quebrada_e_unido(draft, client, editar, nova_midia):
    doc = pymupdf.open(stream=pdf(2))
    doc.xref_set_key(doc[1].xref, "Contents", "999 0 R")
    midia, _ = nova_midia(doc.tobytes()), nova_midia()

    assert client.patch(f"/api/draft/draft/{draft.pk}/unirmidias/").status_code == 200
    assert len(_abrir(midia)) == 4


@pytest.mark.spec("ARQ-DFT-052")
def test_erro_do_pdf_na_edicao_vem_com_o_nome(editar, nova_midia):
    midia = nova_midia(pdf(1, A0))

    with mock.patch.object(
        pymupdf.Document, "bake", side_effect=pymupdf.mupdf.FzErrorFormat("erro")
    ):
        resposta = editar(midia, "padronizar_a4")

    assert resposta.status_code == 409
    assert resposta.json()["message"].startswith("m1.pdf: o PDF tem um erro")


@pytest.mark.spec("ARQ-DFT-059", "ARQ-DFT-063")
def test_exclusao_que_falha_nao_apaga_arquivo(
    draft, client, nova_midia, arquivos_em_disco
):
    for _ in range(3):
        nova_midia()
    antes = arquivos_em_disco()
    apaga = DraftMidia.delete

    def delete(self, *args, **kwargs):
        if self.sequencia == 3:
            raise OSError("volume fora do ar")
        return apaga(self, *args, **kwargs)

    with mock.patch.object(DraftMidia, "delete", delete), pytest.raises(OSError):
        client.patch(f"/api/draft/draft/{draft.pk}/unirmidias/")

    assert draft.draftmidia_set.count() == 3
    assert arquivos_em_disco() == antes


@pytest.mark.spec("ARQ-DFT-015", "ARQ-DFT-025")
def test_exclusao_pela_api_apaga_registro_e_arquivos(
    draft, client, nova_midia, arquivos_em_disco
):
    midias = [nova_midia() for _ in range(2)]

    rota = f"/api/draft/draftmidia/{midias[0].pk}/"
    assert client.delete(rota).status_code == 204
    assert arquivos_em_disco() == [midias[1].arquivo.path]

    assert client.delete(f"/api/draft/draft/{draft.pk}/").status_code == 204
    assert arquivos_em_disco() == []
    assert not Draft.objects.exists()


@pytest.mark.spec("ARQ-DFT-110")
def test_miniatura_do_arquivo_anterior_nao_fica_guardada(client, editar, nova_midia):
    midia = nova_midia(pdf(1, (200, 400)))
    miniatura = f"/api/draft/draftmidia/{midia.pk}/arquivo/?page=1&dpi=72"
    desenha = pymupdf.Page.get_pixmap

    def get_pixmap(pagina, **kwargs):
        pixmap = desenha(pagina, **kwargs)
        # a página é girada enquanto a miniatura anterior ainda é desenhada
        with mock.patch.object(pymupdf.Page, "get_pixmap", desenha):
            editar(midia, "rotate")
        return pixmap

    with mock.patch.object(pymupdf.Page, "get_pixmap", get_pixmap):
        client.get(miniatura)

    pixmap = pymupdf.Pixmap(client.get(miniatura).content)
    assert (pixmap.width, pixmap.height) == (400, 200)


@pytest.mark.spec("ARQ-DFT-042")
def test_limites_de_paginas_e_de_midias(draft, client, editar, nova_midia):
    midias = [nova_midia(pdf(3)), nova_midia(pdf(2))]
    unir = f"/api/draft/draft/{draft.pk}/unirmidias/"

    with mock.patch.object(LimiteDoDraft, "PAGINAS", 4):
        resposta = client.patch(unir)
    assert resposta.status_code == 400
    assert "5 páginas" in resposta.json()["message"]

    with mock.patch.object(LimiteDoDraft, "MIDIAS", 3):
        assert editar(midias[0], "decompor").status_code == 400
    assert list(draft.draftmidia_set.all()) == midias

    with mock.patch.object(LimiteDoDraft, "MIDIAS", 4):
        assert editar(midias[0], "decompor").status_code == 200
