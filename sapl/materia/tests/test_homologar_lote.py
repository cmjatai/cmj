"""Homologação em lote (docs/specs/core/assinatura-pdf.md, CORE-ASS-015)."""

from io import StringIO

import pytest
from django.contrib.auth.models import Permission
from django.core.management import call_command
from django.core.management.base import CommandError
from model_mommy import mommy

from cmj.core.models import User
from sapl.materia.models import MateriaLegislativa, TipoMateriaLegislativa

pytestmark = [pytest.mark.django_db]


class HomologarFalso(list):
    """Dublê de ``MateriaLegislativa.homologar``: guarda as chamadas."""

    def __init__(self):
        super().__init__()
        self.falhas = {}
        self.erros = set()

    def __call__(self, materia, **kwargs):
        self.append((materia.pk, kwargs))
        if materia.pk in self.erros:
            raise RuntimeError("quebrou")
        return self.falhas.get(materia.pk, [])


@pytest.fixture
def homologar(monkeypatch):
    falso = HomologarFalso()
    monkeypatch.setattr(
        MateriaLegislativa,
        "homologar",
        lambda materia, **kwargs: falso(materia, **kwargs),
    )
    return falso


@pytest.fixture
def tipo():
    return mommy.make(TipoMateriaLegislativa)


@pytest.fixture
def materias(tipo):
    return [
        mommy.make(MateriaLegislativa, tipo=tipo, ano=2026, numero=n) for n in (1, 2)
    ] + [
        mommy.make(MateriaLegislativa, tipo=tipo, ano=2025, numero=1),
        mommy.make(
            MateriaLegislativa,
            tipo=mommy.make(TipoMateriaLegislativa),
            ano=2026,
            numero=1,
        ),
    ]


def rodar(usuario, tipo, *extra):
    saida = StringIO()
    try:
        call_command(
            "materia_homologar_lote",
            f"--usuario={usuario.username}",
            f"--tipo-id={tipo.pk}",
            "--ano=2026",
            *extra,
            stdout=saida,
        )
    finally:
        rodar.saida = saida.getvalue()
    return rodar.saida


def usuario_com_permissao():
    u = mommy.make(User, is_active=True)
    u.user_permissions.add(Permission.objects.get(codename="add_materialegislativa"))
    return u


@pytest.mark.spec("CORE-ASS-015")
def test_sem_executar_so_lista_e_nao_homologa(homologar, materias, tipo):
    su = mommy.make(User, is_superuser=True, is_active=True)

    saida = rodar(su, tipo)

    assert homologar == []
    assert saida.count("listada") == 2


@pytest.mark.spec("CORE-ASS-015")
def test_filtra_por_tipo_ano_e_numero(homologar, materias, tipo):
    su = mommy.make(User, is_superuser=True, is_active=True)

    rodar(su, tipo, "--executar", "--numero=2")

    assert [pk for pk, _ in homologar] == [materias[1].pk]


@pytest.mark.spec("CORE-ASS-015")
def test_superusuario_refaz_e_os_demais_so_completam(homologar, materias, tipo):
    su = mommy.make(User, is_superuser=True, is_active=True)
    rodar(su, tipo, "--executar")
    assert {pk for pk, _ in homologar} == {materias[0].pk, materias[1].pk}
    assert all(k == {"refazer": True, "x": 193, "y": 50} for _, k in homologar)

    homologar.clear()
    rodar(usuario_com_permissao(), tipo, "--executar")
    assert len(homologar) == 2
    assert all(k == {} for _, k in homologar)


@pytest.mark.spec("CORE-ASS-015")
def test_sem_permissao_nada_roda(homologar, materias, tipo):
    sem = mommy.make(User, is_active=True)

    with pytest.raises(CommandError):
        rodar(sem, tipo, "--executar")

    assert homologar == []


@pytest.mark.spec("CORE-ASS-015")
def test_usuario_inexistente_ou_inativo_nao_roda(homologar, materias, tipo):
    inativo = mommy.make(User, is_superuser=True, is_active=False)

    with pytest.raises(CommandError):
        rodar(inativo, tipo, "--executar")
    with pytest.raises(CommandError):
        call_command(
            "materia_homologar_lote",
            "--usuario=ninguem-assim",
            f"--tipo-id={tipo.pk}",
            "--ano=2026",
            "--executar",
        )

    assert homologar == []


@pytest.mark.spec("CORE-ASS-015")
def test_falha_e_erro_de_uma_materia_nao_interrompem_as_outras(
    homologar, materias, tipo
):
    su = mommy.make(User, is_superuser=True, is_active=True)
    homologar.erros.add(materias[0].pk)
    homologar.falhas[materias[1].pk] = ["motivo da falha"]

    with pytest.raises(CommandError):
        rodar(su, tipo, "--executar")

    assert [pk for pk, _ in homologar] == [materias[0].pk, materias[1].pk]
    assert "quebrou" in rodar.saida
    assert "motivo da falha" in rodar.saida
    assert "2 com problema" in rodar.saida
