"""Contrato do serviço do model (docs/specs/servico/contrato.md)."""

import ast
import datetime
import inspect
from pathlib import Path

import pytest
from django.core.exceptions import ImproperlyConfigured, ValidationError
from django.db import connection

from autobase.services import ResolvedorDeServico, ServicoDoModel
from cmj.core.models import RegiaoMunicipal
from cmj.core.services.s_model import CmjServicoDoModel
from cmj.loa.models import EmendaLoa
from sapl.parlamentares.models import Bloco, Partido

pytestmark = pytest.mark.django_db

PACOTE = Path(__file__).parents[1]

ASSINATURAS = {
    "visiveis": ["usuario", "queryset"],
    "pode": ["usuario", "acao", "obj"],
    "opcoes": ["usuario", "campo", "queryset"],
    "iniciais": ["usuario"],
    "validar": ["usuario", "obj", "relacoes", "criando"],
    "salvar": ["usuario", "obj", "relacoes", "criando"],
    "excluir": ["usuario", "obj"],
}


class ServicoQueRecusa(ServicoDoModel):
    def validar(self, usuario, obj, relacoes, criando):
        raise ValidationError({"nome": "Recusado pelo serviço."})


class ArquivosDoPacote:
    """Módulos do pacote, fora os testes, lidos pela árvore sintática."""

    def __init__(self, pasta):
        self.pasta = pasta

    def arvores(self):
        for arquivo in sorted(self.pasta.glob("*.py")):
            if arquivo.name.startswith("test_") or arquivo.name == "conftest.py":
                continue
            yield arquivo.name, ast.parse(arquivo.read_text())

    def modulos_importados(self):
        for nome, arvore in self.arvores():
            for no in ast.walk(arvore):
                if isinstance(no, ast.Import):
                    yield from ((nome, alias.name) for alias in no.names)
                elif isinstance(no, ast.ImportFrom) and no.module:
                    yield nome, no.module

    def funcoes_soltas(self):
        for nome, arvore in self.arvores():
            for no in arvore.body:
                if isinstance(no, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    yield nome, no.name


@pytest.mark.spec("SRV-CTR-004", "SRV-CTR-016")
def test_metodos_do_contrato_tem_nomes_e_assinaturas_fixos():
    for metodo, parametros in ASSINATURAS.items():
        assinatura = inspect.signature(getattr(ServicoDoModel, metodo))
        assert list(assinatura.parameters)[1:] == parametros, metodo


@pytest.mark.spec("SRV-CTR-002", "SRV-CTR-006", "SRV-CTR-007", "SRV-CTR-008")
def test_base_tem_o_comportamento_padrao_de_um_model_sem_servico():
    servico = ServicoDoModel()
    queryset = RegiaoMunicipal.objects.all()
    regiao = RegiaoMunicipal(nome="Centro", tipo="AU")

    assert servico.visiveis(None, queryset) is queryset
    assert servico.pode(None, "update", regiao) is True
    assert servico.pode(None, "create") is True
    assert servico.opcoes(None, "tipo", queryset) is queryset


@pytest.mark.spec("SRV-CTR-009", "SRV-CTR-010")
def test_iniciais_e_validar_padrao_nao_impoem_nada():
    servico = ServicoDoModel()

    assert servico.iniciais(None) == {}
    assert servico.iniciais(None) is not servico.iniciais(None)
    regiao = RegiaoMunicipal(nome="Centro", tipo="AU")
    assert servico.validar(None, regiao, {}, True) is None


@pytest.mark.spec("SRV-CTR-011")
def test_salvar_valida_de_novo_e_nao_grava_o_recusado():
    with pytest.raises(ValidationError) as erro:
        ServicoQueRecusa().salvar(None, RegiaoMunicipal(nome="X", tipo="AU"), {}, True)

    assert erro.value.message_dict == {"nome": ["Recusado pelo serviço."]}
    assert not RegiaoMunicipal.objects.exists()


@pytest.mark.spec("SRV-CTR-011")
def test_salvar_grava_o_objeto_e_as_relacoes_numa_transacao():
    um = Partido.objects.create(sigla="UM", nome="Um")
    dois = Partido.objects.create(sigla="DOIS", nome="Dois")
    servico = ServicoDoModel()
    criacao = datetime.date(2026, 1, 1)

    bloco = servico.salvar(
        None, Bloco(nome="Bloco", data_criacao=criacao), {"partidos": [um, dois]}, True
    )
    assert set(bloco.partidos.all()) == {um, dois}

    # relação que falha desfaz a gravação do objeto
    with pytest.raises(AttributeError):
        servico.salvar(
            None,
            Bloco(nome="Outro", data_criacao=criacao),
            {"partidos": [um], "campo_que_nao_existe": []},
            True,
        )
    assert not Bloco.objects.filter(nome="Outro").exists()


class GravacaoObservada:
    """Troca o ``save`` do model por um que anota quantos savepoints estão abertos na
    hora da gravação. O teste já roda dentro de uma transação: uma transação aberta pelo
    ``salvar`` aparece como um savepoint a mais."""

    def __init__(self, monkeypatch, model):
        self.niveis = []
        original = model.save
        observada = self

        def save(obj, *args, **kwargs):
            observada.niveis.append(len(connection.savepoint_ids))
            return original(obj, *args, **kwargs)

        monkeypatch.setattr(model, "save", save)


@pytest.mark.spec("SRV-CTR-011")
def test_salvar_sem_relacoes_grava_sem_transacao(monkeypatch):
    observada = GravacaoObservada(monkeypatch, RegiaoMunicipal)
    antes = len(connection.savepoint_ids)

    ServicoDoModel().salvar(None, RegiaoMunicipal(nome="Centro", tipo="AU"), {}, True)

    assert observada.niveis == [antes]
    assert RegiaoMunicipal.objects.filter(nome="Centro").exists()


@pytest.mark.spec("SRV-CTR-011")
def test_salvar_com_relacoes_grava_numa_transacao(monkeypatch):
    partido = Partido.objects.create(sigla="UM", nome="Um")
    observada = GravacaoObservada(monkeypatch, Bloco)
    antes = len(connection.savepoint_ids)

    bloco = ServicoDoModel().salvar(
        None,
        Bloco(nome="Bloco", data_criacao=datetime.date(2026, 1, 1)),
        {"partidos": [partido]},
        True,
    )

    assert observada.niveis == [antes + 1]
    assert list(bloco.partidos.all()) == [partido]


@pytest.mark.spec("SRV-CTR-018", "SRV-CTR-026")
def test_sobrescreve_distingue_o_metodo_proprio_do_padrao():
    assert not ServicoDoModel().sobrescreve("validar")
    assert not CmjServicoDoModel().sobrescreve("validar")
    assert CmjServicoDoModel().sobrescreve("salvar")
    assert ServicoQueRecusa().sobrescreve("validar")
    assert not ServicoQueRecusa().sobrescreve("visiveis")


@pytest.mark.spec("SRV-CTR-012")
def test_excluir_padrao_apaga_o_registro():
    regiao = RegiaoMunicipal.objects.create(nome="Centro", tipo="AU")

    ServicoDoModel().excluir(None, regiao)

    assert not RegiaoMunicipal.objects.filter(nome="Centro").exists()


@pytest.mark.spec("SRV-CTR-005")
def test_servico_conhece_o_model_em_que_e_declarado():
    class Dono:
        service = ServicoDoModel()

    assert Dono.service.model is Dono
    # sem instância única: cada declaração tem o seu serviço
    assert ServicoDoModel() is not ServicoDoModel()


@pytest.mark.spec("SRV-CTR-001", "SRV-CTR-003")
def test_resolvedor_entrega_o_servico_que_adere_ao_contrato(monkeypatch):
    proprio = ServicoQueRecusa()
    monkeypatch.setattr(RegiaoMunicipal, "service", proprio, raising=False)
    resolvedor = ResolvedorDeServico()

    assert resolvedor.servico(RegiaoMunicipal) is proprio


@pytest.mark.spec("SRV-CTR-001", "SRV-CTR-003", "SRV-CTR-005")
def test_resolvedor_entrega_o_servico_nulo_a_quem_nao_adere():
    resolvedor = ResolvedorDeServico()

    # a emenda tem serviço, mas ele não herda da base: segue sem o contrato
    da_emenda = resolvedor.servico(EmendaLoa)
    assert da_emenda is not EmendaLoa.service
    assert type(da_emenda) is ServicoDoModel
    assert da_emenda.model is EmendaLoa

    do_partido = resolvedor.servico(Partido)
    assert do_partido.model is Partido
    assert resolvedor.servico(Partido) is do_partido
    assert do_partido is not da_emenda


@pytest.mark.spec("SRV-CTR-003", "SRV-CTR-015")
def test_servico_nulo_vem_das_settings(settings):
    assert isinstance(
        ResolvedorDeServico.from_settings().servico(Partido), CmjServicoDoModel
    )

    del settings.AUTOBASE
    assert type(ResolvedorDeServico.from_settings().servico(Partido)) is ServicoDoModel


@pytest.mark.spec("SRV-CTR-003")
def test_servico_global_invalido_interrompe(settings):
    settings.AUTOBASE = {
        "GLOBAL_SERVICE": "cmj.loa.services.s_emendaloa.EmendaLoaService"
    }
    with pytest.raises(ImproperlyConfigured, match="não herda de ServicoDoModel"):
        ResolvedorDeServico.from_settings()

    settings.AUTOBASE = {"GLOBAL_SERVICE": "autobase.modulo_que_nao_existe.Servico"}
    with pytest.raises(ImproperlyConfigured, match="não pôde ser importado"):
        ResolvedorDeServico.from_settings()


@pytest.mark.spec("SRV-CTR-015")
def test_autobase_nao_importa_sapl_nem_cmj():
    importados = [
        (arquivo, modulo)
        for arquivo, modulo in ArquivosDoPacote(PACOTE).modulos_importados()
        if modulo.split(".")[0] in ("sapl", "cmj")
    ]
    assert importados == []


def test_autobase_nao_tem_funcao_solta():
    """Código novo em classes, com padrões de projeto (CLAUDE.md, Convenções do
    backend)."""
    assert list(ArquivosDoPacote(PACOTE).funcoes_soltas()) == []
