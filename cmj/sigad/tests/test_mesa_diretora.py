"""Mesa Diretora em /parlamentar, no portal atual
(docs/specs/parlamentares/lista-por-legislatura.md)."""

import datetime
import re

import pytest
from django.contrib.auth import get_user_model
from model_bakery import baker

from cmj.sigad.models import Classe
from sapl.parlamentares.models import (
    CargoMesa,
    ComposicaoMesa,
    Legislatura,
    Mandato,
    Parlamentar,
    SessaoLegislativa,
)

pytestmark = [pytest.mark.django_db, pytest.mark.spec("PARL-LEG-040")]

LISTA_DE_PARLAMENTARES = 3


class MesaDaCamara:
    """Uma legislatura com duas sessões legislativas, e a página que mostra a Mesa."""

    def __init__(self):
        Classe.objects.create(
            titulo="Parlamentar",
            owner=get_user_model().objects.create_user(
                email="redacao@exemplo.invalid", password="x"
            ),
            visibilidade=Classe.STATUS_PUBLIC,
            perfil=Classe.CLASSE_MISTA,
            template_classe=LISTA_DE_PARLAMENTARES,
        )
        self.legislatura = baker.make(
            Legislatura,
            numero=15,
            data_inicio=datetime.date(2005, 1, 1),
            data_fim=datetime.date(2008, 12, 31),
            data_eleicao=datetime.date(2004, 10, 3),
        )
        self.sessao = self.sessao_legislativa(1, 2005)
        self.outra_sessao = self.sessao_legislativa(2, 2006)
        # A ordem do cadastro é a dos cargos; a alfabética poria o secretário no meio.
        self.presidente = self.cargo("Presidente", presidente=True)
        self.vice = self.cargo("Vice-Presidente")
        self.secretario = self.cargo("Secretário")

    def sessao_legislativa(self, numero, ano):
        return baker.make(
            SessaoLegislativa,
            legislatura=self.legislatura,
            numero=numero,
            data_inicio=datetime.date(ano, 1, 1),
            data_fim=datetime.date(ano, 12, 31),
        )

    def cargo(self, descricao, presidente=False):
        return CargoMesa.objects.create(descricao=descricao, presidente=presidente)

    def vereador(self, nome):
        parlamentar = baker.make(
            Parlamentar, nome_completo=nome, nome_parlamentar=nome, ativo=True
        )
        baker.make(
            Mandato,
            parlamentar=parlamentar,
            legislatura=self.legislatura,
            titular=True,
            data_inicio_mandato=self.legislatura.data_inicio,
            data_fim_mandato=self.legislatura.data_fim,
        )
        return parlamentar

    def compor(self, parlamentar, cargo, sessao=None):
        ComposicaoMesa.objects.create(
            parlamentar=parlamentar,
            cargo=cargo,
            sessao_legislativa=sessao or self.sessao,
        )


class MesaNaTela:
    """Lê do HTML os membros da Mesa, na ordem em que aparecem, e quem está em destaque."""

    MEMBRO = re.compile(
        r'<a class="([^"]*\bavatar2\b[^"]*)".*?<span>(.*?)</span>\s*<small>(.*?)</small>',
        re.S,
    )

    def __init__(self, resposta):
        assert resposta.status_code == 200
        membros = self.MEMBRO.findall(resposta.content.decode())
        self.nomes = [nome for _, nome, _ in membros]
        self.cargos = [cargo for _, _, cargo in membros]
        self.destaques = [
            nome for classes, nome, _ in membros if "presidente" in classes.split()
        ]


@pytest.fixture
def mesa():
    return MesaDaCamara()


@pytest.fixture
def abrir(client):
    return lambda sessao: MesaNaTela(client.get(f"/parlamentar?sl={sessao.pk}"))


def test_presidente_no_meio_e_em_destaque(mesa, abrir):
    mesa.compor(mesa.vereador("Ana"), mesa.presidente)
    mesa.compor(mesa.vereador("Bia"), mesa.secretario)
    mesa.compor(mesa.vereador("Caio"), mesa.vice)

    tela = abrir(mesa.sessao)

    assert tela.cargos == ["Vice-Presidente", "Presidente", "Secretário"]
    assert tela.nomes == ["Caio", "Ana", "Bia"]
    assert tela.destaques == ["Ana"]


def test_quem_decide_e_a_marca_do_cargo_e_nao_o_nome_dele(mesa, abrir):
    em_exercicio = mesa.cargo("Vereador na direção dos trabalhos", presidente=True)
    mesa.compor(mesa.vereador("Ana"), em_exercicio)
    mesa.compor(mesa.vereador("Bia"), mesa.secretario)
    mesa.compor(mesa.vereador("Caio"), mesa.vice)

    tela = abrir(mesa.sessao)

    assert tela.nomes == ["Caio", "Ana", "Bia"]
    assert tela.destaques == ["Ana"]


def test_vale_o_cargo_da_sessao_escolhida(mesa, abrir):
    ana, bia, caio = (mesa.vereador(nome) for nome in ("Ana", "Bia", "Caio"))
    mesa.compor(ana, mesa.presidente)
    mesa.compor(bia, mesa.secretario)
    mesa.compor(caio, mesa.vice)
    mesa.compor(bia, mesa.presidente, mesa.outra_sessao)
    mesa.compor(ana, mesa.vice, mesa.outra_sessao)
    mesa.compor(caio, mesa.secretario, mesa.outra_sessao)

    assert abrir(mesa.sessao).destaques == ["Ana"]

    tela = abrir(mesa.outra_sessao)
    assert tela.nomes == ["Ana", "Bia", "Caio"]
    assert tela.destaques == ["Bia"]


def test_duas_mesas_na_mesma_sessao_deixam_os_dois_presidentes_no_meio(mesa, abrir):
    for presidente, vice, secretario in (
        ("Ana", "Bia", "Caio"),
        ("Davi", "Eva", "Gil"),
    ):
        mesa.compor(mesa.vereador(presidente), mesa.presidente)
        mesa.compor(mesa.vereador(vice), mesa.vice)
        mesa.compor(mesa.vereador(secretario), mesa.secretario)

    tela = abrir(mesa.sessao)

    assert tela.nomes == ["Bia", "Eva", "Ana", "Davi", "Caio", "Gil"]
    assert tela.destaques == ["Ana", "Davi"]


def test_mesa_sem_presidente_nao_destaca_ninguem(mesa, abrir):
    mesa.compor(mesa.vereador("Bia"), mesa.secretario)
    mesa.compor(mesa.vereador("Caio"), mesa.vice)

    tela = abrir(mesa.sessao)

    assert tela.nomes == ["Caio", "Bia"]
    assert tela.destaques == []
