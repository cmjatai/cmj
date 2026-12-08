"""Registro em lote das proposições das emendas liberadas, em duas etapas
(docs/specs/loa/listagem-emendas.md, LOA-LST-097 e 098).

O PDF da emenda é trocado por um falso, com uma ou duas páginas conforme o
espaçamento das linhas, e a criação da proposição é trocada por um registro das
chamadas: o que se verifica é a ordem das etapas e o documento entregue.
"""

from unittest import mock

import pymupdf
import pytest

from cmj.loa import tasks
from cmj.loa.models import EmendaLoa
from cmj.loa.services.s_emendaloa import EmendaLoaService
from cmj.loa.services.s_registro_proposicoes import (
    ALTURA,
    MARCA,
    AjusteDoDocumento,
    DespachoPorChord,
    RegistroDoLote,
    RegistroEmOrdem,
    SelecaoDoLote,
)
from cmj.loa.tests.conftest import recarregar

pytestmark = pytest.mark.django_db

LC = EmendaLoa.LIBERACAO_CONTABIL
FECHAMENTO = "A presente emenda fará parte"


class PdfPorAltura:
    """``documento_pdf`` falso: uma página abaixo de ``limite`` e duas a partir
    dele; com ``fechamento``, a última página traz o texto de fechamento."""

    def __init__(self, limite, fechamento=False, eventos=None):
        self.limite = limite
        self.fechamento = fechamento
        self.eventos = [] if eventos is None else eventos

    def __call__(self, servico, emenda, base_url):
        altura = ((emenda.metadata or {}).get("style") or {}).get("lineHeight", 150)
        self.eventos.append(("pdf", emenda.pk, altura))
        doc = pymupdf.Document()
        for _ in range(1 if altura < self.limite else 2):
            pagina = doc.new_page()
        pagina.insert_text((72, 72), FECHAMENTO if self.fechamento else "texto")
        return doc.tobytes()

    def alturas(self, emenda):
        return [a for (_, pk, a) in self.eventos if pk == emenda.pk]


def trocar_pdf(pdf):
    return mock.patch.object(
        EmendaLoaService, "documento_pdf", autospec=True, side_effect=pdf
    )


def contar_gravacoes():
    return mock.patch.object(
        EmendaLoa, "save", autospec=True, side_effect=EmendaLoa.save
    )


# --- Ajuste do documento ---------------------------------------------------------


@pytest.mark.spec("LOA-LST-098")
def test_ajuste_grava_a_emenda_uma_vez_com_o_estilo_final(make_emenda, autor):
    emenda = make_emenda(fase=LC, owner=autor)
    pdf = PdfPorAltura(limite=180)

    with trocar_pdf(pdf), contar_gravacoes() as gravar:
        arq_bytes, arq_name = emenda.retrieve_file_bytes()

    # sobe de 5 em 5 até virar duas páginas e desce de 1 em 1 até caber
    assert pdf.alturas(emenda) == [150, 155, 160, 165, 170, 175, 180, 179]
    assert gravar.call_count == 1
    assert recarregar(emenda).metadata["style"]["lineHeight"] == 179
    assert pymupdf.open(stream=arq_bytes, filetype="pdf").page_count == 1
    assert arq_name == EmendaLoa.service.nome_documento(emenda)


@pytest.mark.spec("LOA-LST-098")
def test_ajuste_que_ja_cabe_nao_grava_a_emenda(make_emenda, autor):
    emenda = make_emenda(fase=LC, owner=autor, metadata={"style": {"lineHeight": 205}})

    with trocar_pdf(PdfPorAltura(limite=999)), contar_gravacoes() as gravar:
        emenda.retrieve_file_bytes()

    assert gravar.call_count == 0


@pytest.mark.spec("LOA-LST-097")
@pytest.mark.spec("LOA-LST-098")
def test_documento_do_registro_e_o_mesmo_do_ajuste_com_fechamento_na_ultima_pagina(
    make_emenda, autor
):
    """Com o texto de fechamento já na última página, o estilo gravado fica 1 abaixo
    do espaçamento do PDF; a segunda etapa renderiza no espaçamento do PDF."""
    emenda = make_emenda(fase=LC, owner=autor, metadata={MARCA: {"user_id": autor.pk}})
    pdf = PdfPorAltura(limite=0, fechamento=True)

    with trocar_pdf(pdf), contar_gravacoes() as gravar:
        AjusteDoDocumento().ajustar(emenda.pk)
        ajustada = recarregar(emenda)
        conteudo, nome = RegistroEmOrdem(SelecaoDoLote()).documento_ajustado(ajustada)

    assert gravar.call_count == 1
    assert ajustada.metadata["style"]["lineHeight"] == 149
    assert ajustada.metadata[MARCA] == {"user_id": autor.pk, ALTURA: 150}
    assert pdf.alturas(emenda) == [150, 150]
    # a segunda etapa não muda o estilo gravado
    assert ajustada.metadata["style"]["lineHeight"] == 149
    assert nome == EmendaLoa.service.nome_documento(emenda)
    assert pymupdf.open(stream=conteudo, filetype="pdf").page_count == 2


# --- Lote --------------------------------------------------------------------------


@pytest.mark.spec("LOA-LST-097")
def test_lote_ajusta_todas_e_depois_registra_em_ordem_com_o_pdf_ajustado(
    make_emenda, loa, autor
):
    diversos_1 = make_emenda(fase=LC, owner=autor, tipo=EmendaLoa.DIVERSOS)
    saude = make_emenda(fase=LC, owner=autor, tipo=EmendaLoa.SAUDE)
    diversos_2 = make_emenda(fase=LC, owner=autor, tipo=EmendaLoa.DIVERSOS)
    eventos = []
    pdf = PdfPorAltura(limite=160, eventos=eventos)

    def registrar(emenda, arquivo=None):
        eventos.append(("registro", emenda.pk, arquivo is not None))

    with (
        trocar_pdf(pdf),
        mock.patch.object(
            EmendaLoa, "registrar_proposicao", autospec=True, side_effect=registrar
        ),
    ):
        tasks.task_register_emendaloa_proposicao_function(loa.pk, autor.pk)

    ordem = [saude.pk, diversos_1.pk, diversos_2.pk]  # tipo, depois id
    registros = [e for e in eventos if e[0] == "registro"]
    assert registros == [("registro", pk, True) for pk in ordem]
    # nenhuma proposição antes de todas as emendas ajustadas
    primeiro_registro = eventos.index(registros[0])
    ajustes = [e for e in eventos[:primeiro_registro] if e[0] == "pdf"]
    assert {pk for (_, pk, _) in ajustes} == set(ordem)
    # na segunda etapa, um PDF por emenda, logo antes do registro dela
    segunda = eventos[primeiro_registro - 1 :]
    assert [e[:2] for e in segunda] == [
        (tipo, pk) for pk in ordem for tipo in ("pdf", "registro")
    ][: len(segunda)]


@pytest.mark.spec("LOA-LST-097")
def test_emenda_sem_ajuste_e_registrada_ajustando_o_documento_na_hora(
    make_emenda, loa, autor
):
    emenda = make_emenda(fase=LC, owner=autor)

    with (
        mock.patch.object(
            EmendaLoa, "ajustar_documento", side_effect=RuntimeError("falhou")
        ),
        mock.patch.object(EmendaLoa, "registrar_proposicao", autospec=True) as reg,
    ):
        RegistroDoLote.no_processo().iniciar(loa.pk, autor.pk)

    assert [(c.args[0].pk, c.kwargs) for c in reg.call_args_list] == [
        (emenda.pk, {"arquivo": None})
    ]


# --- Celery ------------------------------------------------------------------------


@pytest.mark.spec("LOA-LST-097")
def test_despacho_por_chord_ajusta_em_paralelo_e_registra_depois():
    with mock.patch("celery.chord") as chord:
        DespachoPorChord().despachar([7, 5], 3, 9, [5, 7, 8])

    cabeca = list(chord.call_args.args[0])
    assert [(s.task, s.args) for s in cabeca] == [
        ("cmj.loa.tasks.task_ajustar_documento_emendaloa", (7,)),
        ("cmj.loa.tasks.task_ajustar_documento_emendaloa", (5,)),
    ]
    corpo = chord.return_value.call_args.args[0]
    assert corpo.task == "cmj.loa.tasks.task_registrar_proposicoes_emendaloa"
    assert corpo.args == (3, 9, [5, 7, 8])
    assert corpo.immutable


@pytest.mark.spec("LOA-LST-097")
def test_despacho_sem_emenda_para_ajustar_vai_direto_ao_registro():
    with (
        mock.patch("celery.chord") as chord,
        mock.patch("celery.canvas.Signature.apply_async") as enviar,
    ):
        DespachoPorChord().despachar([], 3, 9, [5])

    chord.assert_not_called()
    enviar.assert_called_once()


@pytest.mark.spec("LOA-LST-097")
@pytest.mark.parametrize(
    "task",
    [
        tasks.task_register_emendaloa_proposicao,
        tasks.task_ajustar_documento_emendaloa,
        tasks.task_registrar_proposicoes_emendaloa,
    ],
)
def test_tasks_do_registro_na_fila_cq_base(task):
    assert task.queue == "cq_base"
