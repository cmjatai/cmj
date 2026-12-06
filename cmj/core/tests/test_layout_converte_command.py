"""Command ``layout_converte`` e a gravação dos rascunhos do layout version 3
(cmj/core/management/commands/layout_converte.py e
cmj/core/services/s_layout_conversao_lote.py).

Os testes do command leem o CRUD do legado e o ``layouts.yaml`` vivos do app ``agenda``
(``_templates/v2018/agenda``), que é o que o command converte. Só afirmam o que é do command:
onde grava, o que recusa e o que imprime. Quando o app for migrado e o legado dele sair, troque
o app por outro ainda no legado.
"""

from io import StringIO
from pathlib import Path

import pytest
import yaml
from django.conf import settings
from django.core.management import call_command
from django.core.management.base import CommandError

from cmj.agenda.models import Evento, TipoEvento
from cmj.core.services import s_layout_conversao_lote
from cmj.core.services.s_layout_conversao import LeitorDeLayoutLegado
from cmj.core.services.s_layout_conversao_lote import (
    AlvoInexistente,
    ConversaoDeApp,
    PastaDeRascunhos,
    RecusaDeGravacao,
)
from cmj.core.services.s_layout_conversao_model import ConversorDeModel

pytestmark = pytest.mark.django_db

TEMPLATES = Path(str(settings.PROJECT_DIR), "_templates")


class Comando:
    """Chama o command e devolve o que ele imprimiu."""

    @staticmethod
    def rodar(*argumentos):
        saida = StringIO()
        call_command("layout_converte", *argumentos, stdout=saida)
        return saida.getvalue()


class ConversorQueRecusaUmModel(ConversorDeModel):
    """Conversor que falha num model, como o escritor diante de uma legenda que recusa, e
    converte os outros."""

    RECUSADO = TipoEvento

    def converter(self, model):
        if model is self.RECUSADO:
            raise ValueError("legenda que o escritor não sabe escrever: 'x'")
        return super().converter(model)


class LeituraQueFalha:
    """Leitura do ``layouts.yaml`` que levanta o erro de um YAML quebrado."""

    def __call__(self, nome):
        raise yaml.YAMLError("mapa aberto")


class ConversorQueNaoLeOLayout(ConversorDeModel):
    """Conversor do projeto diante de um ``layouts.yaml`` que não pode ser lido."""

    @classmethod
    def from_settings(cls, **colaboradoras):
        leitor = LeitorDeLayoutLegado(LeituraQueFalha())
        return super().from_settings(leitor=leitor, **colaboradoras)


class Pasta:
    """Pasta de rascunhos com os templates do projeto trocados por pastas do teste."""

    @staticmethod
    def em(raiz, saida, **opcoes):
        templates = raiz / "_templates"
        return PastaDeRascunhos(saida, templates, templates / "v8" / "yamls", **opcoes)


class Arvore:
    """Os arquivos de uma pasta, para conferir que nada foi gravado nela."""

    @staticmethod
    def de(pasta):
        return sorted(str(caminho) for caminho in pasta.rglob("*"))


# Command


def test_command_grava_o_rascunho_de_cada_model_na_pasta_de_saida(tmp_path):
    saida = Comando.rodar("--app", "agenda", "--saida", str(tmp_path))

    arquivo = tmp_path / "agenda" / "evento_layout.yaml"
    assert arquivo.is_file()
    assert (tmp_path / "agenda" / "tipoevento_layout.yaml").is_file()
    assert arquivo.read_text(encoding="utf-8").startswith("{% load i18n %}\n")
    assert "\nEvento:\n  version: 3\n" in arquivo.read_text(encoding="utf-8")
    # o relatório de cada model, com o arquivo gravado, e o resumo do app
    assert "agenda.Evento\n  CRUD do legado: cmj.agenda.views.EventoCrud\n" in saida
    assert f"  arquivo: {arquivo} (" in saida
    assert "agenda.TipoEvento\n" in saida
    assert "agenda: 2 convertido(s), 0 com erro" in saida


def test_command_com_model_converte_so_ele(tmp_path):
    saida = Comando.rodar(
        "--app", "agenda", "--model", "Evento", "--saida", str(tmp_path)
    )

    assert Arvore.de(tmp_path) == [
        str(tmp_path / "agenda"),
        str(tmp_path / "agenda" / "evento_layout.yaml"),
    ]
    assert "agenda.TipoEvento" not in saida


def test_command_nao_sobrescreve_sem_a_opcao(tmp_path):
    Comando.rodar("--app", "agenda", "--model", "Evento", "--saida", str(tmp_path))
    arquivo = tmp_path / "agenda" / "evento_layout.yaml"
    gravado = arquivo.read_text(encoding="utf-8")
    arquivo.write_text("revisado à mão\n", encoding="utf-8")

    with pytest.raises(CommandError, match=r"1 model\(s\) com erro: agenda.Evento"):
        Comando.rodar("--app", "agenda", "--model", "Evento", "--saida", str(tmp_path))
    assert arquivo.read_text(encoding="utf-8") == "revisado à mão\n"

    Comando.rodar(
        "--app",
        "agenda",
        "--model",
        "Evento",
        "--saida",
        str(tmp_path),
        "--sobrescrever",
    )
    assert arquivo.read_text(encoding="utf-8") == gravado


@pytest.mark.parametrize(
    "pasta, opcoes",
    [
        ("v8/yamls", ()),
        ("v8/yamls/rascunhos", ("--no-repositorio",)),
        ("v8", ("--no-repositorio",)),
        ("v2018", ("--no-repositorio", "--sobrescrever")),
        ("", ("--no-repositorio",)),
    ],
)
def test_command_recusa_gravar_nos_templates_do_projeto(
    tmp_path, settings, pasta, opcoes
):
    # a pasta do projeto é trocada pela do teste: o command acha os templates do projeto
    # pelas settings, e uma recusa que deixe de valer grava na pasta do teste, e não no
    # repositório
    settings.PROJECT_DIR = tmp_path
    templates = tmp_path / "_templates"

    with pytest.raises(CommandError, match="só é gravado nos templates do projeto"):
        Comando.rodar("--app", "agenda", "--saida", str(templates / pasta), *opcoes)

    assert Arvore.de(tmp_path) == []


def test_command_grava_nos_templates_com_a_pasta_dos_layouts_e_a_opcao(
    tmp_path, settings
):
    settings.PROJECT_DIR = tmp_path
    yamls = tmp_path / "_templates" / "v8" / "yamls"

    Comando.rodar(
        "--app",
        "agenda",
        "--model",
        "Evento",
        "--saida",
        str(yamls),
        "--no-repositorio",
    )

    assert (yamls / "agenda" / "evento_layout.yaml").is_file()


def test_pasta_de_rascunhos_do_projeto_protege_os_templates_do_projeto(tmp_path):
    # sem gravar: só a ligação com as settings do projeto
    pasta = PastaDeRascunhos.from_settings(tmp_path)

    assert pasta.templates == TEMPLATES.resolve()
    assert pasta.yamls == (TEMPLATES / "v8" / "yamls").resolve()
    assert TEMPLATES.is_dir()


def test_command_avisa_app_inexistente(tmp_path):
    with pytest.raises(
        CommandError, match="não há app instalado com o label 'nao_existe'"
    ):
        Comando.rodar("--app", "nao_existe", "--saida", str(tmp_path))

    assert Arvore.de(tmp_path) == []


@pytest.mark.parametrize("nome", ["NaoExiste", "../../fora", "Evento/../x"])
def test_command_avisa_model_inexistente(tmp_path, nome):
    saida = tmp_path / "saida"

    with pytest.raises(CommandError, match="o app agenda não tem o model"):
        Comando.rodar("--app", "agenda", "--model", nome, "--saida", str(saida))

    assert Arvore.de(tmp_path) == []


def test_command_recusa_model_vazio_em_vez_de_converter_o_app_inteiro(tmp_path):
    with pytest.raises(CommandError, match="o app agenda não tem o model ''"):
        Comando.rodar("--app", "agenda", "--model", "", "--saida", str(tmp_path))

    assert Arvore.de(tmp_path) == []


def test_command_exige_a_pasta_de_saida():
    with pytest.raises(CommandError, match="--saida"):
        Comando.rodar("--app", "agenda")


@pytest.mark.parametrize("vazia", ["", "   "])
def test_command_recusa_a_pasta_de_saida_vazia(tmp_path, monkeypatch, vazia):
    # a pasta vazia, resolvida, seria a pasta corrente; aqui ela é a do teste
    monkeypatch.chdir(tmp_path)

    with pytest.raises(CommandError, match="a pasta de saída está vazia"):
        Comando.rodar("--app", "agenda", "--saida", vazia)

    assert Arvore.de(tmp_path) == []


def test_command_avisa_o_layouts_yaml_que_nao_pode_ser_lido(tmp_path, monkeypatch):
    monkeypatch.setattr(
        s_layout_conversao_lote, "ConversorDeModel", ConversorQueNaoLeOLayout
    )

    with pytest.raises(CommandError) as erro:
        Comando.rodar("--app", "agenda", "--saida", str(tmp_path))

    assert str(erro.value) == (
        "agenda/layouts.yaml não pôde ser lido (YAMLError: mapa aberto): nenhum model "
        "do app agenda foi convertido"
    )
    assert Arvore.de(tmp_path) == []


def test_command_segue_adiante_quando_um_model_falha(tmp_path, monkeypatch):
    monkeypatch.setattr(
        s_layout_conversao_lote, "ConversorDeModel", ConversorQueRecusaUmModel
    )
    saida = StringIO()

    with pytest.raises(CommandError) as erro:
        call_command(
            "layout_converte", "--app", "agenda", "--saida", str(tmp_path), stdout=saida
        )

    assert str(erro.value) == "1 model(s) com erro: agenda.TipoEvento"
    assert erro.value.returncode != 0
    assert (
        "agenda.TipoEvento\n"
        "  ERRO: ValueError: legenda que o escritor não sabe escrever: 'x'"
    ) in saida.getvalue()
    # o outro model do app foi convertido e gravado
    assert (tmp_path / "agenda" / "evento_layout.yaml").is_file()
    assert not (tmp_path / "agenda" / "tipoevento_layout.yaml").exists()
    assert "agenda: 1 convertido(s), 1 com erro" in saida.getvalue()


# Serviço do lote


def test_conversao_de_app_recusa_app_e_model_que_o_registro_nao_tem(tmp_path):
    conversao = ConversaoDeApp.from_settings(tmp_path)

    with pytest.raises(AlvoInexistente):
        conversao.executar("nao_existe")
    with pytest.raises(AlvoInexistente):
        conversao.executar("agenda", "NaoExiste")
    with pytest.raises(AlvoInexistente):
        conversao.executar("agenda", "")


def test_conversao_de_app_devolve_o_resultado_de_cada_model(tmp_path):
    resultado = ConversaoDeApp.from_settings(tmp_path).executar("agenda")

    assert {r.model for r in resultado.resultados} == {Evento, TipoEvento}
    assert len(resultado.convertidos) == 2 and resultado.com_erro == ()
    assert all(r.arquivo.is_file() for r in resultado.convertidos)
    assert resultado.texto().endswith(resultado.resumo())


# Pasta de rascunhos


def test_pasta_grava_no_caminho_que_vem_do_meta_do_model(tmp_path):
    pasta = Pasta.em(tmp_path, tmp_path / "saida")

    arquivo = pasta.gravar(Evento, "texto\n")

    assert arquivo == (tmp_path / "saida" / "agenda" / "evento_layout.yaml").resolve()
    assert arquivo.read_text(encoding="utf-8") == "texto\n"


def test_pasta_nao_sobrescreve_sem_a_opcao(tmp_path):
    Pasta.em(tmp_path, tmp_path / "saida").gravar(Evento, "primeiro\n")

    with pytest.raises(RecusaDeGravacao, match="já existe"):
        Pasta.em(tmp_path, tmp_path / "saida").gravar(Evento, "segundo\n")
    arquivo = Pasta.em(tmp_path, tmp_path / "saida", sobrescrever=True).gravar(
        Evento, "terceiro\n"
    )

    assert arquivo.read_text(encoding="utf-8") == "terceiro\n"


def test_pasta_so_aceita_os_templates_na_pasta_dos_layouts_e_com_a_opcao(tmp_path):
    templates = tmp_path / "_templates"
    yamls = templates / "v8" / "yamls"

    for recusada, opcoes in (
        (yamls, {}),
        (templates, {"no_repositorio": True}),
        (templates / "v8", {"no_repositorio": True}),
        (yamls / "outra", {"no_repositorio": True}),
        (templates / "v2018", {"no_repositorio": True}),
    ):
        with pytest.raises(RecusaDeGravacao, match="só é gravado nos templates"):
            Pasta.em(tmp_path, recusada, **opcoes)
    assert not templates.exists()

    arquivo = Pasta.em(tmp_path, yamls, no_repositorio=True).gravar(Evento, "texto\n")

    assert arquivo == (yamls / "agenda" / "evento_layout.yaml").resolve()


@pytest.mark.parametrize("vazia", ["", " ", "\t"])
def test_pasta_recusa_a_pasta_de_saida_vazia(tmp_path, vazia):
    with pytest.raises(RecusaDeGravacao, match="a pasta de saída está vazia"):
        Pasta.em(tmp_path, vazia)


def test_pasta_nao_grava_fora_dela_por_link_simbolico(tmp_path):
    saida, fora = tmp_path / "saida", tmp_path / "fora"
    saida.mkdir()
    fora.mkdir()
    (saida / "agenda").symlink_to(fora, target_is_directory=True)

    with pytest.raises(RecusaDeGravacao, match="fica fora da pasta de saída"):
        Pasta.em(tmp_path, saida).gravar(Evento, "texto\n")

    assert Arvore.de(fora) == []


def test_pasta_nao_grava_nos_templates_por_link_simbolico(tmp_path):
    # a pasta de saída contém os templates do projeto, e o link leva o app para dentro deles
    templates = tmp_path / "_templates"
    templates.mkdir()
    (tmp_path / "agenda").symlink_to(templates, target_is_directory=True)

    with pytest.raises(RecusaDeGravacao, match="só é gravado nos templates"):
        Pasta.em(tmp_path, tmp_path).gravar(Evento, "texto\n")

    assert Arvore.de(templates) == []
