"""Conversão das mídias para PDF/A (docs/specs/draft/draft.md)."""

import subprocess
from datetime import timedelta
from pathlib import Path
from unittest import mock

import pymupdf
import pytest
from django.contrib.auth.models import Group
from django.utils import timezone

from cmj.draft import tasks
from cmj.draft.models import DraftMidia
from cmj.draft.services.s_conversao_documento import ErroDeConversao
from cmj.draft.services.s_conversao_pdfa import (
    ConversaoParaPdfA,
    ConversoesParadas,
    Ocrmypdf,
    PaginaEmImagem,
    PdfDeImagens,
)
from cmj.draft.services.s_edicao_draft import SituacaoDaConversao, TrocaDeArquivo
from cmj.draft.services.s_paralelismo import ParalelismoDaConversao
from cmj.draft.tests.conftest import pdf, pdf_assinado, pdf_com_camada_oculta
from cmj.globalrules import GROUP_ARQ_OPERADOR, GROUP_DRAFT_OPERADOR

NONE, AGND, PROC, PDFA = 0, 10, 20, 99
A3 = (842, 1191)
MODOS = list(ConversaoParaPdfA.MODOS)

pytestmark = pytest.mark.django_db


class _Conversor:
    """Faz o papel do ocrmypdf: copia a entrada e deixa o teste agir no meio."""

    def __init__(self, durante=None, erro=None):
        self.durante, self.erro = durante, erro

    def __call__(self, jobs, tempo_limite):
        self.jobs, self.tempo_limite = jobs, tempo_limite
        return self

    def rodar(self, origem, destino, *opcoes):
        self.opcoes = opcoes
        if self.durante:
            self.durante()
        if self.erro:
            raise self.erro
        Path(destino).write_bytes(Path(origem).read_bytes())


def _converter(midia, conversor, modo="pdf2pdfa_rapida"):
    ConversaoParaPdfA(4, conversor=conversor).converter(midia.pk, modo)


def _ocr(midia):
    midia.refresh_from_db()
    return midia.metadata["ocrmypdf"]


@pytest.mark.spec("ARQ-DFT-075", "ARQ-DFT-080")
@pytest.mark.parametrize("modo", MODOS)
def test_cada_modo_gera_pdfa_com_as_mesmas_paginas(nova_midia, arquivos_em_disco, modo):
    midia = nova_midia(pdf(2, A3), AGND, modo=modo, pedido="p1")

    ConversaoParaPdfA(2).converter(midia.pk, modo)

    assert _ocr(midia) == {"pdfa": PDFA, "modo": modo}
    doc = pymupdf.open(midia.arquivo.path)
    assert "pdfaid" in doc.get_xml_metadata()
    tamanhos = [(round(p.rect.width), round(p.rect.height)) for p in doc]
    assert all(
        abs(a - b) <= 1 for tam in tamanhos for a, b in zip(tam, A3, strict=True)
    )
    assert len(tamanhos) == 2
    # nada sobra ao lado do arquivo
    assert arquivos_em_disco() == [midia.arquivo.path]


@pytest.mark.spec("ARQ-DFT-076")
def test_conversao_basica_mantem_o_sumario(nova_midia):
    doc = pymupdf.open(stream=pdf(2))
    doc.set_toc([[1, "Capítulo", 2]])
    midia = nova_midia(doc.tobytes(), AGND)

    _converter(midia, _Conversor(), "pdf2pdfa_basica")

    assert pymupdf.open(midia.arquivo.path).get_toc() == [[1, "Capítulo", 2]]


@pytest.mark.spec("ARQ-DFT-075")
def test_pagina_grande_e_desenhada_com_menos_resolucao():
    doc = pymupdf.open()
    doc.new_page(width=595, height=842)
    doc.new_page(width=2384, height=3370)
    a4, a0 = doc

    assert PaginaEmImagem.desenhar(a4).width == 2480
    pixmap = PaginaEmImagem.desenhar(a0)
    assert pixmap.width * pixmap.height <= PaginaEmImagem.MAXIMO_DE_PIXELS
    assert pixmap.width > 6000


@pytest.mark.spec("ARQ-DFT-077", "ARQ-DFT-087")
@pytest.mark.parametrize("modo", MODOS)
def test_falha_mantem_o_arquivo_e_guarda_o_motivo(nova_midia, arquivos_em_disco, modo):
    midia = nova_midia(estado=AGND, modo=modo)
    antes = Path(midia.arquivo.path).read_bytes()

    _converter(midia, _Conversor(erro=ErroDeConversao("Não deu.")), modo)

    assert _ocr(midia) == {"pdfa": NONE, "motivo": "Não deu."}
    assert Path(midia.arquivo.path).read_bytes() == antes
    assert arquivos_em_disco() == [midia.arquivo.path]


@pytest.mark.spec("ARQ-DFT-077", "ARQ-DFT-078", "ARQ-DFT-083")
@pytest.mark.parametrize(
    "processo, motivo",
    [
        ({"return_value": subprocess.CompletedProcess([], 8, "x")}, "senha"),
        ({"return_value": subprocess.CompletedProcess([], 10, "x")}, "conformidade"),
        ({"return_value": subprocess.CompletedProcess([], 15, "x")}, "não conseguiu"),
        ({"side_effect": subprocess.TimeoutExpired("x", 1)}, "demorou demais"),
    ],
)
def test_codigo_de_saida_do_ocrmypdf_vira_motivo(processo, motivo):
    ocrmypdf = Ocrmypdf(
        4, timedelta(seconds=60), processo=mock.Mock(rodar=mock.Mock(**processo))
    )

    with pytest.raises(ErroDeConversao, match=motivo):
        ocrmypdf.rodar("a.pdf", "b.pdf", "--skip-text")


@pytest.mark.spec("ARQ-DFT-083")
def test_prazo_e_dividido_entre_as_chamadas_e_cresce_com_as_paginas(nova_midia):
    agora = iter([0, 10, 50, 999])
    processo = mock.Mock(
        rodar=mock.Mock(return_value=subprocess.CompletedProcess([], 0, ""))
    )
    ocrmypdf = Ocrmypdf(4, timedelta(seconds=60), processo, lambda: next(agora))
    for _ in range(3):
        ocrmypdf.rodar("a.pdf", "b.pdf")
    assert [c.args[1] for c in processo.rodar.call_args_list] == [50, 10, 1]

    midia = nova_midia(pdf(3), AGND)
    conversor = _Conversor()
    _converter(midia, conversor)
    assert conversor.tempo_limite == timedelta(minutes=10, seconds=30)


@pytest.mark.spec("ARQ-DFT-085")
def test_arquivo_que_nao_e_pdf_nao_e_convertido(nova_midia):
    midia = nova_midia(estado=AGND)
    Path(midia.arquivo.path).write_bytes(b"texto")

    _converter(midia, _Conversor())

    assert _ocr(midia)["motivo"] == "O arquivo não é um PDF válido."
    assert Path(midia.arquivo.path).read_bytes() == b"texto"


@pytest.mark.spec("ARQ-DFT-082")
def test_arquivo_ausente_nao_para_as_outras_midias(nova_midia):
    sem_arquivo, outra = nova_midia(estado=AGND), nova_midia(estado=AGND)
    Path(sem_arquivo.arquivo.path).unlink()

    ConversaoParaPdfA(4, conversor=_Conversor()).converter_lista(
        [sem_arquivo.pk, outra.pk], "pdf2pdfa_rapida"
    )

    assert "não foi encontrado" in _ocr(sem_arquivo)["motivo"]
    assert _ocr(outra)["pdfa"] == PDFA


@pytest.mark.spec("ARQ-DFT-074")
@pytest.mark.parametrize("estado", [NONE, PROC, PDFA])
def test_so_a_midia_agendada_e_convertida(nova_midia, estado):
    midia = nova_midia(estado=estado)

    _converter(midia, _Conversor(erro=AssertionError))

    assert _ocr(midia) == {"pdfa": estado}


@pytest.mark.spec("ARQ-DFT-074")
def test_midia_agendada_pela_versao_anterior_e_convertida(nova_midia):
    midia = nova_midia(estado=AGND)

    with mock.patch(
        "cmj.draft.services.s_conversao_pdfa.Ocrmypdf.rodar", _Conversor().rodar
    ):
        tasks.task_ocrmypdf_function(
            "arq", "draftmidia", "arquivo", [midia.pk], 4, "pdf2pdfa_rapida"
        )

    assert _ocr(midia) == {"pdfa": PDFA, "modo": "pdf2pdfa_rapida"}


@pytest.mark.spec("ARQ-DFT-084")
def test_resultado_e_descartado_se_a_midia_foi_apagada(
    nova_midia, arquivos_em_disco, django_capture_on_commit_callbacks
):
    midia = nova_midia(estado=AGND)

    def apagar():
        with django_capture_on_commit_callbacks(execute=True):
            DraftMidia.objects.get(pk=midia.pk).delete()

    _converter(midia, _Conversor(durante=apagar))

    assert not DraftMidia.objects.exists()
    assert arquivos_em_disco() == []


@pytest.mark.spec("ARQ-DFT-081", "ARQ-DFT-084")
@pytest.mark.parametrize("novo_pedido", [False, True])
def test_resultado_e_descartado_se_o_pedido_mudou(nova_midia, novo_pedido):
    midia = nova_midia(estado=AGND, pedido="p1")
    antes = Path(midia.arquivo.path).read_bytes()

    def durante():
        situacao = SituacaoDaConversao(DraftMidia.objects.get(pk=midia.pk))
        situacao.agendar("pdf2pdfa_forcada") if novo_pedido else situacao.zerar()

    _converter(midia, _Conversor(durante=durante), "pdf2pdfa_basica")

    assert _ocr(midia)["pdfa"] == (AGND if novo_pedido else NONE)
    assert Path(midia.arquivo.path).read_bytes() == antes


@pytest.mark.spec("ARQ-DFT-084")
def test_conversao_grava_so_o_metadata(nova_midia):
    midia = nova_midia(estado=AGND)

    def durante():
        DraftMidia.objects.filter(pk=midia.pk).update(sequencia=9)

    _converter(midia, _Conversor(durante=durante))

    assert _ocr(midia)["pdfa"] == PDFA
    assert midia.sequencia == 9


@pytest.mark.spec("ARQ-DFT-082")
@pytest.mark.parametrize(
    "estado, idade, libera",
    [
        (AGND, timedelta(hours=23), False),
        (AGND, timedelta(hours=25), True),
        (PROC, timedelta(minutes=19), False),
        (PROC, timedelta(minutes=21), True),
        (PDFA, timedelta(days=9), False),
    ],
)
def test_conversao_parada_volta_ao_inicio(nova_midia, estado, idade, libera):
    desde = (timezone.now() - idade).isoformat()
    midia = nova_midia(estado=estado, desde=desde)

    assert ConversoesParadas().liberar() == int(libera)

    assert _ocr(midia)["pdfa"] == (NONE if libera else estado)
    assert ("motivo" in _ocr(midia)) is libera


@pytest.mark.spec("ARQ-DFT-082")
def test_conversao_sem_hora_comeca_a_contar_agora(nova_midia):
    midia = nova_midia(estado=AGND)

    assert ConversoesParadas().liberar() == 0

    assert _ocr(midia)["pdfa"] == AGND
    assert "desde" in _ocr(midia)


@pytest.fixture
def fila():
    with mock.patch("cmj.api.views_draft.tasks") as t, mock.patch(
        "cmj.api.views_draft.DEBUG", False
    ):
        yield t.task_ocrmypdf.apply_async


def _agendadas(fila):
    return [(c.args[0][3], c.args[0][4], c.args[0][5]) for c in fila.call_args_list]


@pytest.mark.spec("ARQ-DFT-070")
def test_converter_o_draft_agenda_so_as_nao_convertidas(
    draft, client, nova_midia, fila
):
    a, _, _, d = [nova_midia(estado=e) for e in (NONE, AGND, PDFA, NONE)]

    assert client.patch(f"/api/draft/draft/{draft.pk}/pdf2pdfa/").status_code == 200

    assert _agendadas(fila) == [([a.pk, d.pk], 4, "pdf2pdfa_basica")]
    assert _ocr(a)["pdfa"] == _ocr(d)["pdfa"] == AGND
    assert _ocr(a)["modo"] == "pdf2pdfa_basica"
    assert _ocr(a)["pedido"] != _ocr(d)["pedido"]

    # sem nada a converter, nada vai para a fila
    client.patch(f"/api/draft/draft/{draft.pk}/pdf2pdfa/")
    assert len(_agendadas(fila)) == 1


@pytest.mark.spec("ARQ-DFT-073")
@pytest.mark.parametrize(
    "grupos, jobs",
    [
        ([], 4),
        ([GROUP_DRAFT_OPERADOR], 4),
        ([GROUP_ARQ_OPERADOR], 8),
        ([GROUP_DRAFT_OPERADOR, GROUP_ARQ_OPERADOR], 8),
    ],
)
def test_nucleos_da_conversao_do_draft_vem_do_grupo(
    draft, client, nova_midia, fila, grupos, jobs
):
    for nome in grupos:
        draft.owner.groups.add(Group.objects.get_or_create(name=nome)[0])
    midia = nova_midia()

    client.patch(f"/api/draft/draft/{draft.pk}/pdf2pdfa/")

    assert _agendadas(fila) == [([midia.pk], jobs, "pdf2pdfa_basica")]


@pytest.mark.spec("ARQ-DFT-073")
def test_nucleos_da_conversao_seguem_a_configuracao(draft, settings):
    settings.DRAFT_CONVERSAO_JOBS = 2
    settings.DRAFT_CONVERSAO_JOBS_POR_GRUPO = {"Um": 3, "Outro": 6}
    do_usuario = ParalelismoDaConversao.from_settings().do_usuario

    assert do_usuario(draft.owner) == 2
    for nome in ("Um", "Outro"):
        draft.owner.groups.add(Group.objects.create(name=nome))
    assert do_usuario(draft.owner) == 6


@pytest.mark.spec("ARQ-DFT-071")
@pytest.mark.parametrize("modo", MODOS)
def test_converter_a_midia_agenda_no_modo_pedido(client, nova_midia, fila, modo):
    midia = nova_midia(estado=PDFA)

    resposta = client.patch(f"/api/draft/draftmidia/{midia.pk}/{modo}/")

    assert resposta.status_code == 200
    assert resposta.json()["metadata"]["ocrmypdf"]["modo"] == modo
    assert [(ids, m) for ids, _, m in _agendadas(fila)] == [([midia.pk], modo)]


@pytest.mark.spec("ARQ-DFT-082")
def test_se_a_fila_nao_responde_nada_fica_agendado(client, nova_midia, fila):
    midia = nova_midia()
    fila.side_effect = ConnectionError

    with pytest.raises(ConnectionError):
        client.patch(f"/api/draft/draftmidia/{midia.pk}/pdf2pdfa_rapida/")

    assert _ocr(midia) == {"pdfa": NONE}


@pytest.mark.spec("ARQ-DFT-081")
def test_cancelar_vale_para_agendada_e_em_andamento(draft, client, nova_midia):
    midias = [nova_midia(estado=e) for e in (NONE, AGND, PROC, PDFA)]

    client.patch(f"/api/draft/draft/{draft.pk}/cancela_pdf2pdfa/")

    assert [_ocr(m)["pdfa"] for m in midias] == [NONE, NONE, NONE, PDFA]


EDICOES = ["decompor", "rotate", "padronizar_a4", "pdf2pdfa_basica"]


@pytest.mark.spec("ARQ-DFT-061")
@pytest.mark.parametrize("estado", [AGND, PROC])
def test_midia_em_conversao_nao_e_editada(draft, client, nova_midia, fila, estado):
    midia, _ = nova_midia(estado=estado), nova_midia()
    antes = Path(midia.arquivo.path).read_bytes()
    rotas = [f"draftmidia/{midia.pk}/{action}" for action in EDICOES]

    for rota in [*rotas, f"draft/{draft.pk}/unirmidias"]:
        # confirmar não muda a recusa
        resposta = client.patch(f"/api/draft/{rota}/?confirma=1")
        assert resposta.status_code == 409
        assert resposta.json()["confirmar"] is False
        assert "m1.pdf" in resposta.json()["message"]

    assert _ocr(midia) == {"pdfa": estado}
    assert Path(midia.arquivo.path).read_bytes() == antes
    assert draft.draftmidia_set.count() == 2
    assert not fila.called


@pytest.mark.spec("ARQ-DFT-062")
@pytest.mark.parametrize("action", EDICOES)
def test_pdf_assinado_pede_confirmacao(client, nova_midia, fila, action):
    midia = nova_midia(pdf_assinado())
    rota = f"/api/draft/draftmidia/{midia.pk}/{action}/"

    resposta = client.patch(rota)

    assert resposta.status_code == 409
    assert resposta.json()["confirmar"] is True
    assert "assinatura digital" in resposta.json()["message"]
    assert _ocr(midia) == {"pdfa": NONE}
    assert client.patch(f"{rota}?confirma=1").status_code == 200


@pytest.mark.spec("ARQ-DFT-062")
def test_conversao_do_draft_e_uniao_pedem_confirmacao(draft, client, nova_midia, fila):
    nova_midia(), nova_midia(pdf_assinado())

    for action in ("pdf2pdfa", "unirmidias"):
        resposta = client.patch(f"/api/draft/draft/{draft.pk}/{action}/")
        assert resposta.status_code == 409
        assert "m2.pdf" in resposta.json()["message"]
        assert "m1.pdf" not in resposta.json()["message"]
    assert not fila.called

    client.patch(f"/api/draft/draft/{draft.pk}/pdf2pdfa/?confirma=1")
    assert len(_agendadas(fila)[0][0]) == 2


@pytest.mark.spec("ARQ-DFT-060")
@pytest.mark.parametrize("action", [*EDICOES, "delete_page"])
def test_midia_inexistente_responde_404(client, action):
    assert client.patch(f"/api/draft/draftmidia/999999/{action}/").status_code == 404


@pytest.mark.spec("ARQ-DFT-059")
def test_falha_no_meio_da_edicao_nao_altera_o_draft(draft, client, nova_midia):
    midias = [nova_midia(), nova_midia()]
    sequencias = list(draft.draftmidia_set.values_list("pk", "sequencia"))

    with mock.patch.object(DraftMidia, "delete", side_effect=OSError):
        with pytest.raises(OSError):
            client.patch(f"/api/draft/draftmidia/{midias[0].pk}/decompor/")

    assert list(draft.draftmidia_set.values_list("pk", "sequencia")) == sequencias


@pytest.mark.spec("ARQ-DFT-084", "ARQ-DFT-087")
def test_conversao_cancelada_nao_toca_na_edicao_em_andamento(
    draft, client, nova_midia, arquivos_em_disco
):
    a, b = nova_midia(pdf(1, texto="A")), nova_midia(pdf(1, texto="B"))
    midia = DraftMidia.objects.get(pk=a.pk)
    troca_original = TrocaDeArquivo.aplicar

    def aplicar(troca):
        # o resultado da conversão cancelada é copiado no meio da união
        with TrocaDeArquivo(midia) as da_conversao:
            da_conversao.novo.write_bytes(pdf(1, texto="conversao"))
        troca_original(troca)

    with mock.patch.object(TrocaDeArquivo, "aplicar", aplicar):
        client.patch(f"/api/draft/draft/{draft.pk}/unirmidias/")

    a.refresh_from_db()
    textos = [p.get_text().strip() for p in pymupdf.open(a.arquivo.path)]
    assert textos == ["A 1", "B 1"]
    assert arquivos_em_disco() == [a.arquivo.path]


@pytest.mark.spec("ARQ-DFT-084")
def test_resultado_e_descartado_se_o_arquivo_mudou(nova_midia):
    midia = nova_midia(estado=AGND)
    outro = pdf(1, texto="Outro")

    _converter(
        midia,
        _Conversor(durante=lambda: Path(midia.arquivo.path).write_bytes(outro)),
    )

    assert "mudou durante a conversão" in _ocr(midia)["motivo"]
    assert Path(midia.arquivo.path).read_bytes() == outro


@pytest.mark.spec("ARQ-DFT-082")
@pytest.mark.parametrize(
    "metadata",
    [
        {"ocrmypdf": {"pdfa": AGND, "desde": "x"}},
        {"ocrmypdf": {"pdfa": AGND, "desde": 5}},
        {"ocrmypdf": {"pdfa": AGND, "desde": "2026-12-13T10:00:00"}},
        {"ocrmypdf": {"pdfa": PROC}, "uploadedfile": {"paginas": "x"}},
        {"ocrmypdf": {"pdfa": PROC}, "uploadedfile": "x"},
    ],
)
def test_metadata_ilegivel_nao_impede_as_outras_midias(nova_midia, metadata):
    ruim, outra = nova_midia(), nova_midia(estado=AGND)
    DraftMidia.objects.filter(pk=ruim.pk).update(metadata=metadata)

    with mock.patch(
        "cmj.draft.services.s_conversao_pdfa.Ocrmypdf.rodar", _Conversor().rodar
    ):
        tasks.task_ocrmypdf_function("draft", "", "", [outra.pk], 4, "pdf2pdfa_rapida")

    assert _ocr(outra)["pdfa"] == PDFA
    assert timezone.datetime.fromisoformat(_ocr(ruim)["desde"]).tzinfo


@pytest.mark.spec("ARQ-DFT-082")
def test_erro_numa_midia_parada_nao_impede_a_liberacao_das_outras(nova_midia):
    velho = (timezone.now() - timedelta(days=9)).isoformat()
    midias = [nova_midia(estado=AGND, desde=velho) for _ in range(2)]
    libera = SituacaoDaConversao.liberar_se_parada

    def liberar(situacao):
        if situacao.midia.pk == midias[0].pk:
            raise ValueError
        return libera(situacao)

    with mock.patch.object(SituacaoDaConversao, "liberar_se_parada", liberar):
        assert ConversoesParadas().liberar() == 1

    assert [_ocr(m)["pdfa"] for m in midias] == [AGND, NONE]


@pytest.mark.spec("ARQ-DFT-076")
def test_conversao_basica_nao_mostra_camada_oculta(nova_midia):
    midia = nova_midia(pdf_com_camada_oculta(), AGND)

    _converter(midia, _Conversor(), "pdf2pdfa_basica")

    assert pymupdf.open(midia.arquivo.path)[0].get_text().split() == ["VISIVEL"]


@pytest.mark.spec("ARQ-DFT-075")
def test_pdf_de_imagens_e_gravado_em_partes(tmp_path):
    paginas = PdfDeImagens.PAGINAS_POR_VEZ * 2 + 1
    original = pymupdf.open(stream=pdf(paginas))
    original.set_metadata({"title": "Ata"})
    caminho = tmp_path / "imagens.pdf"

    with PdfDeImagens(caminho, original) as novo:
        for pagina in original:
            novo.acrescentar(pagina, pagina.get_pixmap(dpi=20).tobytes())

    doc = pymupdf.open(caminho)
    assert len(doc) == paginas
    assert doc.metadata["title"] == "Ata"
    assert all(len(p.get_images()) == 1 for p in doc)
