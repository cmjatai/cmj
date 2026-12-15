"""Vínculo de autores pelos assinantes no homologar (docs/specs/core/assinatura-pdf.md)."""

import pytest
from django.contrib.contenttypes.models import ContentType
from django.utils import timezone
from model_mommy import mommy

from cmj.core.services.s_assinatura_pdf import AssinadorDePdf, ResultadoDaAssinatura
from sapl.base.models import Autor
from sapl.materia.models import Autoria, MateriaLegislativa
from sapl.parlamentares.models import Parlamentar
from sapl.protocoloadm.models import Protocolo

pytestmark = [pytest.mark.django_db]


class AssinadorFalso(list):
    """Dublê do serviço de assinatura: guarda cada pedido e confirma."""

    def assinar(self, comando, caminho, parametros, original=None):
        self.append((comando, caminho, dict(parametros), original))
        return ResultadoDaAssinatura(True, compressao=False)


class SelosDeVotacaoFalsos(list):
    """Dublê da função que reaplica os selos de votação."""

    def __call__(self, ids):
        self.append(sorted(ids))
        return []


@pytest.fixture(autouse=True)
def dubles(monkeypatch):
    monkeypatch.setattr(AssinadorDePdf, "from_settings", lambda: AssinadorFalso())
    monkeypatch.setattr(
        "cmj.core.tasks.signed_files_extraction.apply_async",
        lambda *args, **kwargs: None,
    )
    monkeypatch.setattr(
        "sapl.sessao.tasks.task_add_selo_votacao_function", SelosDeVotacaoFalsos()
    )


class Cenario:
    """Builder da matéria protocolada assinada por parlamentares com Autor."""

    def __init__(self):
        self.tipo_autor = mommy.make("base.TipoAutor")
        self.materia = None

    def autor(self, nome):
        parlamentar = mommy.make(Parlamentar, nome_completo=nome)
        return mommy.make(
            Autor,
            tipo=self.tipo_autor,
            content_type=ContentType.objects.get_for_model(Parlamentar),
            object_id=parlamentar.pk,
            nome=nome,
        )

    def materia_assinada_por(self, *nomes):
        self.materia = mommy.make(
            MateriaLegislativa, texto_original="sapl/public/materia/teste.pdf"
        )
        # update() não dispara o signal de extração, que reescreve o metadata
        MateriaLegislativa.objects.filter(pk=self.materia.pk).update(
            metadata={"signs": {"texto_original": {"signs": [[n, "x"] for n in nomes]}}}
        )
        self.materia.refresh_from_db()
        mommy.make(
            Protocolo,
            numero=9,
            ano=self.materia.ano,
            timestamp=timezone.now(),
            conteudo_content_type=ContentType.objects.get_for_model(MateriaLegislativa),
            conteudo_object_id=self.materia.id,
        )
        return self.materia

    def autorias(self):
        return list(
            Autoria.objects.filter(materia=self.materia).values_list(
                "autor_id", "primeiro_autor"
            )
        )


@pytest.fixture
def cenario():
    return Cenario()


@pytest.mark.spec("CORE-ASS-001", "CORE-ASS-011")
@pytest.mark.parametrize("refazer", [False, True])
def test_cria_a_autoria_que_falta(cenario, refazer):
    autor = cenario.autor("Maria da Silva")
    materia = cenario.materia_assinada_por("Maria da Silva")

    materia.homologar(refazer=refazer)

    assert cenario.autorias() == [(autor.pk, True)]


@pytest.mark.spec("CORE-ASS-001", "CORE-ASS-011")
def test_sem_refazer_mantem_a_autoria_existente_sem_duplicar(cenario):
    autor = cenario.autor("Maria da Silva")
    materia = cenario.materia_assinada_por("Maria da Silva")
    existente = Autoria.objects.create(
        materia=materia, autor=autor, primeiro_autor=False
    )

    materia.homologar()

    assert Autoria.objects.filter(materia=materia, autor=autor).count() == 1
    existente_depois = Autoria.objects.get(materia=materia, autor=autor)
    assert existente_depois.pk == existente.pk
    assert existente_depois.primeiro_autor is False


@pytest.mark.spec("CORE-ASS-001", "CORE-ASS-011")
def test_sem_refazer_nao_apaga_autoria_de_quem_nao_assinou(cenario):
    assinante = cenario.autor("Maria da Silva")
    outro = cenario.autor("Joao Souza")
    materia = cenario.materia_assinada_por("Maria da Silva")
    Autoria.objects.create(materia=materia, autor=outro, primeiro_autor=True)

    materia.homologar()

    assert sorted(cenario.autorias()) == sorted(
        [(assinante.pk, True), (outro.pk, True)]
    )


@pytest.mark.spec("CORE-ASS-001", "CORE-ASS-011")
def test_refazer_apaga_e_recria_a_autoria_do_assinante(cenario):
    autor = cenario.autor("Maria da Silva")
    materia = cenario.materia_assinada_por("Maria da Silva")
    antiga = Autoria.objects.create(materia=materia, autor=autor, primeiro_autor=False)

    materia.homologar(refazer=True)

    autorias = Autoria.objects.filter(materia=materia, autor=autor)
    assert autorias.count() == 1
    assert autorias.get().pk != antiga.pk
    assert autorias.get().primeiro_autor is True


@pytest.mark.spec("CORE-ASS-001", "CORE-ASS-011")
def test_assinante_sem_autor_correspondente_e_ignorado(cenario):
    autor = cenario.autor("Maria da Silva")
    materia = cenario.materia_assinada_por("Maria da Silva", "Fulano Desconhecido")

    materia.homologar()

    assert cenario.autorias() == [(autor.pk, True)]


@pytest.mark.spec("CORE-ASS-001", "CORE-ASS-011")
def test_vincula_varios_assinantes_e_so_o_que_falta(cenario):
    a1 = cenario.autor("Maria da Silva")
    a2 = cenario.autor("Joao Souza")
    materia = cenario.materia_assinada_por("Maria da Silva", "Joao Souza")
    Autoria.objects.create(materia=materia, autor=a1, primeiro_autor=False)

    materia.homologar()

    assert sorted(cenario.autorias()) == sorted([(a1.pk, False), (a2.pk, True)])


@pytest.mark.spec("CORE-ASS-001", "CORE-ASS-011")
def test_sem_assinaturas_nao_cria_autoria(cenario):
    cenario.autor("Maria da Silva")
    materia = cenario.materia_assinada_por()

    materia.homologar()

    assert cenario.autorias() == []
