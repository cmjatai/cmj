"""Protocolo e selo de protocolo do homologar (docs/specs/core/assinatura-pdf.md)."""

import pytest
from django.contrib.contenttypes.models import ContentType
from django.utils import timezone
from model_mommy import mommy

from cmj.core.services.s_assinatura_pdf import AssinadorDePdf, ResultadoDaAssinatura
from sapl.materia.models import MateriaLegislativa
from sapl.protocoloadm.models import Protocolo
from sapl.sessao.models import RegistroVotacao

pytestmark = [pytest.mark.django_db]

SELO_VOTACAO = {"deliberacao_plenario_1": {"x": 1}}
SELO_PROTOCOLO = {"cert_protocolo": {"antigo": True}}


class AssinadorFalso(list):
    """Dublê do serviço de assinatura: guarda cada pedido e devolve ``resultado``."""

    def __init__(self):
        super().__init__()
        self.resultado = ResultadoDaAssinatura(True, compressao=False)

    def assinar(self, comando, caminho, parametros, original=None):
        self.append((comando, caminho, dict(parametros), original))
        return self.resultado


class SelosReaplicados(list):
    """Dublê da função dos selos de votação: guarda os ids e não devolve falhas."""

    def __call__(self, ids):
        self.append(sorted(ids))
        return []


@pytest.fixture(autouse=True)
def assinador(monkeypatch):
    falso = AssinadorFalso()
    monkeypatch.setattr(AssinadorDePdf, "from_settings", lambda: falso)
    monkeypatch.setattr(
        "cmj.core.tasks.signed_files_extraction.apply_async",
        lambda *args, **kwargs: None,
    )
    monkeypatch.setattr(
        "sapl.sessao.tasks.task_add_selo_votacao.apply_async",
        lambda *args, **kwargs: None,
    )
    return falso


@pytest.fixture(autouse=True)
def reaplicados(monkeypatch):
    falso = SelosReaplicados()
    monkeypatch.setattr("sapl.sessao.tasks.task_add_selo_votacao_function", falso)
    return falso


class CenarioDaMateria:
    """Builder da matéria com protocolo, selos e votação opcionais."""

    def __init__(self):
        self.metadata = {"selos": dict(SELO_VOTACAO)}
        self.com_protocolo = True

    def sem_protocolo(self):
        self.com_protocolo = False
        return self

    def com_selos(self, selos):
        self.metadata = {"selos": selos}
        return self

    def sem_metadata(self):
        self.metadata = None
        return self

    def build(self):
        materia = mommy.make(
            MateriaLegislativa,
            texto_original="sapl/public/materia/teste.pdf",
            metadata=self.metadata,
        )
        if self.metadata is None:
            # o save de criação preenche o metadata: força o nulo no banco
            MateriaLegislativa.objects.filter(pk=materia.pk).update(metadata=None)
            materia.refresh_from_db()
        if self.com_protocolo:
            mommy.make(
                Protocolo,
                numero=9,
                ano=materia.ano,
                timestamp=timezone.now(),
                conteudo_content_type=ContentType.objects.get_for_model(
                    MateriaLegislativa
                ),
                conteudo_object_id=materia.id,
            )
        return materia


def protocolos(materia):
    return Protocolo.objects.filter(
        conteudo_content_type=ContentType.objects.get_for_model(MateriaLegislativa),
        conteudo_object_id=materia.id,
    )


@pytest.mark.spec("CORE-ASS-001", "CORE-ASS-011")
def test_cria_o_protocolo_so_quando_falta():
    materia = CenarioDaMateria().sem_protocolo().build()

    assert materia.homologar() == []

    materia.refresh_from_db()
    assert protocolos(materia).count() == 1
    assert materia.numero_protocolo == protocolos(materia).get().numero


@pytest.mark.spec("CORE-ASS-001", "CORE-ASS-011")
@pytest.mark.parametrize("refazer", [False, True])
def test_reaproveita_o_protocolo_existente_sem_duplicar(refazer):
    materia = CenarioDaMateria().build()
    existente = protocolos(materia).get()

    materia.homologar(refazer=refazer)
    materia.homologar(refazer=refazer)

    materia.refresh_from_db()
    assert list(protocolos(materia).values_list("pk", flat=True)) == [existente.pk]
    assert materia.numero_protocolo == existente.numero == 9


@pytest.mark.spec("CORE-ASS-001", "CORE-ASS-011")
def test_selo_ja_existente_nao_chama_o_assinador_e_preserva_os_selos(assinador):
    selos = {**SELO_PROTOCOLO, **SELO_VOTACAO}
    materia = CenarioDaMateria().com_selos(selos).build()

    falhas = materia.homologar()

    materia.refresh_from_db()
    assert falhas == []
    assert assinador == []
    assert materia.metadata["selos"] == selos


@pytest.mark.spec("CORE-ASS-001", "CORE-ASS-006", "CORE-ASS-011")
def test_selo_ausente_e_gravado_sem_apagar_os_de_votacao(assinador):
    materia = CenarioDaMateria().build()

    falhas = materia.homologar()

    materia.refresh_from_db()
    comando, caminho, parametros, original = assinador[0]
    assert falhas == []
    assert len(assinador) == 1
    assert (comando, caminho) == ("cert_protocolo", materia.texto_original.path)
    assert original is None
    assert materia.metadata["selos"] == {
        **SELO_VOTACAO,
        "cert_protocolo": {**parametros, "compression": False},
    }
    assert parametros["titulopre"] == "Protocolo: 9/{}".format(materia.ano)


@pytest.mark.spec("CORE-ASS-001", "CORE-ASS-006", "CORE-ASS-009", "CORE-ASS-011")
def test_refazer_assina_a_partir_do_original_e_zera_os_selos(assinador):
    selos = {**SELO_PROTOCOLO, **SELO_VOTACAO}
    materia = CenarioDaMateria().com_selos(selos).build()

    falhas = materia.homologar(refazer=True)

    materia.refresh_from_db()
    _, _, parametros, original = assinador[0]
    assert falhas == []
    assert len(assinador) == 1
    assert original == materia.texto_original.original_path
    assert materia.metadata["selos"] == {
        "cert_protocolo": {**parametros, "compression": False}
    }
    assert "antigo" not in materia.metadata["selos"]["cert_protocolo"]


@pytest.mark.spec("CORE-ASS-001", "CORE-ASS-011")
def test_metadata_nulo_nao_quebra_e_grava_o_selo(assinador):
    materia = CenarioDaMateria().sem_metadata().build()
    assert materia.metadata is None

    falhas = materia.homologar()

    materia.refresh_from_db()
    assert falhas == []
    assert list(materia.metadata["selos"]) == ["cert_protocolo"]
    assert assinador[0][3] is None


@pytest.mark.spec("CORE-ASS-001", "CORE-ASS-011")
def test_metadata_nulo_com_refazer_nao_quebra(assinador):
    materia = CenarioDaMateria().sem_metadata().build()

    falhas = materia.homologar(refazer=True)

    materia.refresh_from_db()
    assert falhas == []
    assert list(materia.metadata["selos"]) == ["cert_protocolo"]
    assert assinador[0][3] == materia.texto_original.original_path


@pytest.mark.spec("CORE-ASS-007", "CORE-ASS-009", "CORE-ASS-011")
@pytest.mark.parametrize("refazer", [False, True])
def test_falha_do_assinador_devolve_a_falha_e_nao_grava(
    assinador, reaplicados, refazer
):
    assinador.resultado = ResultadoDaAssinatura(False, "motivo da falha")
    materia = CenarioDaMateria().build()
    mommy.make(RegistroVotacao, materia=materia, ordem=None, expediente=None)
    RegistroVotacao.objects.filter(materia=materia).update(selo_votacao=True)

    falhas = materia.homologar(refazer=refazer)

    materia.refresh_from_db()
    assert falhas == ["motivo da falha"]
    assert "cert_protocolo" not in materia.metadata["selos"]
    assert reaplicados == []
    assert RegistroVotacao.objects.filter(materia=materia, selo_votacao=True).exists()


@pytest.mark.spec("CORE-ASS-001", "CORE-ASS-011")
def test_sem_protocolo_e_sem_selo_cria_os_dois_numa_chamada(assinador):
    materia = CenarioDaMateria().sem_protocolo().com_selos({}).build()

    falhas = materia.homologar()

    materia.refresh_from_db()
    protocolo = protocolos(materia).get()
    assert falhas == []
    assert len(assinador) == 1
    assert assinador[0][2]["titulopre"] == "Protocolo: {}/{}".format(
        protocolo.numero, protocolo.ano
    )
    assert "cert_protocolo" in materia.metadata["selos"]


@pytest.mark.spec("CORE-ASS-014")
def test_protocolo_existente_sem_timestamp_nao_quebra(assinador):
    materia = CenarioDaMateria().build()
    MateriaLegislativa.objects.filter(pk=materia.pk).update(numero_protocolo=9)
    materia.refresh_from_db()
    data = timezone.localdate()
    Protocolo.objects.filter(pk=protocolos(materia).get().pk).update(
        timestamp=None, data=data, hora=timezone.localtime().time()
    )

    falhas = materia.homologar()

    materia.refresh_from_db()
    assert falhas == []
    assert materia.numero_protocolo == 9
    assert materia.data_apresentacao == data
