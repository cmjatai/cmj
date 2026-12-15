"""Limpeza dos drafts vencidos (docs/specs/draft/draft.md)."""

from datetime import timedelta
from io import StringIO
from pathlib import Path
from unittest import mock

import pytest
from django.core.files.base import ContentFile
from django.core.management import CommandError, call_command
from django.utils import timezone
from rest_framework.test import APIClient

from cmj.draft.models import Draft, DraftMidia
from cmj.draft.services.s_limpeza_draft import LimpezaDeDrafts, PrazoDeGuarda


@pytest.fixture
def novo_draft(settings, tmp_path, django_user_model):
    """Fábrica de drafts do mesmo dono, com a idade de cada data em dias."""
    settings.MEDIA_ROOT = str(tmp_path)
    dono = django_user_model.objects.create_user(
        email="ana@exemplo.invalid", password="senha-de-teste-123"
    )

    def cria(criado_ha, midias_ha=(), estado=DraftMidia.METADATA_PDFA_NONE):
        agora = timezone.now()
        draft = Draft.objects.create(owner=dono, descricao="Draft")
        for dias in midias_ha:
            midia = DraftMidia(
                draft=draft,
                metadata={"ocrmypdf": {"pdfa": estado}},
                arquivo=ContentFile(b"%PDF", name="ata.pdf"),
            )
            midia.save()
            DraftMidia.objects.filter(pk=midia.pk).update(
                created=agora - timedelta(days=dias)
            )
        Draft.objects.filter(pk=draft.pk).update(
            created=agora - timedelta(days=criado_ha)
        )
        return draft

    return cria


def _restantes():
    return set(Draft.objects.values_list("pk", flat=True))


def _pasta(draft):
    midia = draft.draftmidia_set.first()
    return Path(midia.arquivo.path).parent


@pytest.mark.django_db
@pytest.mark.spec("ARQ-DFT-120")
def test_prazo_de_30_dias_conta_da_criacao(novo_draft):
    novo_draft(31)
    novo_draft(400, midias_ha=[300, 1])
    ficam = {novo_draft(29).pk, novo_draft(29, midias_ha=[1]).pk}

    call_command("draft_clear", stdout=StringIO())

    assert _restantes() == ficam


@pytest.mark.django_db
@pytest.mark.spec("ARQ-DFT-126")
@pytest.mark.parametrize(
    "estado, fica",
    [
        (DraftMidia.METADATA_PDFA_NONE, False),
        (DraftMidia.METADATA_PDFA_AGND, True),
        (DraftMidia.METADATA_PDFA_PROC, True),
        (DraftMidia.METADATA_PDFA_PDFA, False),
    ],
)
def test_draft_com_conversao_pendente_e_mantido(novo_draft, estado, fica):
    draft = novo_draft(60, midias_ha=[60, 60], estado=estado)

    LimpezaDeDrafts().executar()

    assert Draft.objects.filter(pk=draft.pk).exists() is fica


@pytest.mark.django_db
@pytest.mark.spec("ARQ-DFT-127")
def test_limpeza_apaga_midias_e_pasta_so_do_draft_vencido(
    novo_draft, django_capture_on_commit_callbacks
):
    vencido = novo_draft(60, midias_ha=[60, 60])
    em_uso = novo_draft(20, midias_ha=[1])
    pasta_vencida, pasta_em_uso = _pasta(vencido), _pasta(em_uso)
    # sobra de conversão, em subpasta
    (pasta_vencida / "images" / "x").mkdir(parents=True)
    (pasta_vencida / "images" / "x" / "000000.png").write_bytes(b"png")

    with django_capture_on_commit_callbacks(execute=True):
        LimpezaDeDrafts().executar()
        # os arquivos só saem com a exclusão já confirmada no banco
        assert pasta_vencida.exists()

    assert not pasta_vencida.exists()
    assert DraftMidia.objects.get().draft_id == em_uso.pk
    assert len(list(pasta_em_uso.iterdir())) == 1


@pytest.mark.django_db
@pytest.mark.spec("ARQ-DFT-128")
def test_falha_num_draft_nao_impede_os_demais(novo_draft):
    com_falha, outro = novo_draft(90), novo_draft(60)
    apaga = Draft.delete

    def delete(self, *args, **kwargs):
        if self.pk == com_falha.pk:
            raise OSError("volume fora do ar")
        return apaga(self, *args, **kwargs)

    saida = StringIO()
    with mock.patch.object(Draft, "delete", delete):
        with pytest.raises(CommandError, match=str(com_falha.pk)):
            call_command("draft_clear", stdout=saida)

    assert _restantes() == {com_falha.pk}
    assert "1 drafts apagados" in saida.getvalue()
    assert outro.pk not in _restantes()


@pytest.mark.django_db
@pytest.mark.spec("ARQ-DFT-128")
def test_draft_com_conversao_pedida_durante_a_limpeza_e_mantido(novo_draft):
    primeiro, segundo = novo_draft(90), novo_draft(60)
    apaga = Draft.delete

    def delete(self, *args, **kwargs):
        DraftMidia.objects.create(
            draft=segundo,
            metadata={"ocrmypdf": {"pdfa": DraftMidia.METADATA_PDFA_AGND}},
        )
        return apaga(self, *args, **kwargs)

    with mock.patch.object(Draft, "delete", delete):
        resultado = LimpezaDeDrafts().executar()

    assert resultado.apagados == [primeiro.pk]
    assert _restantes() == {segundo.pk}


@pytest.mark.django_db
@pytest.mark.spec("ARQ-DFT-129")
def test_dry_run_lista_sem_apagar_e_dias_muda_o_prazo(novo_draft):
    vencido, recente = novo_draft(60), novo_draft(10)

    saida = StringIO()
    call_command("draft_clear", "--dry-run", stdout=saida)
    assert f"draft {vencido.pk}:" in saida.getvalue()
    assert "1 drafts seriam apagados" in saida.getvalue()
    assert _restantes() == {vencido.pk, recente.pk}

    call_command("draft_clear", "--dias", "5", stdout=StringIO())
    assert _restantes() == set()


@pytest.mark.django_db
@pytest.mark.spec("ARQ-DFT-129")
@pytest.mark.parametrize("dias", ["0", "-1"])
def test_prazo_menor_que_um_dia_e_recusado(novo_draft, dias):
    draft = novo_draft(60)

    with pytest.raises(CommandError):
        call_command("draft_clear", "--dias", dias)

    assert _restantes() == {draft.pk}


@pytest.mark.django_db
@pytest.mark.spec("ARQ-DFT-130")
@pytest.mark.parametrize(
    "idade, faltam",
    [
        (timedelta(0), None),
        (timedelta(days=19, hours=23), None),
        (timedelta(days=20), 10),
        (timedelta(days=28, hours=1), 2),
        (timedelta(days=29, hours=1), 1),
        (timedelta(days=30, hours=1), 0),
        (timedelta(days=400), 0),
    ],
)
def test_aviso_so_nos_dez_dias_finais(idade, faltam):
    agora = timezone.now()
    prazo = PrazoDeGuarda(relogio=lambda: agora)

    assert prazo.dias_para_exclusao(Draft(created=agora - idade)) == faltam


@pytest.mark.django_db
@pytest.mark.spec("ARQ-DFT-130")
def test_api_informa_os_dias_para_a_exclusao(novo_draft):
    recente, no_fim = novo_draft(1), novo_draft(25)
    client = APIClient()
    recente.owner.is_superuser = True
    recente.owner.save()
    client.force_authenticate(user=recente.owner)

    itens = client.get("/api/draft/draft/?get_all=True").json()

    assert {i["id"]: i["dias_para_exclusao"] for i in itens} == {
        recente.pk: None,
        no_fim.pk: 5,
    }
