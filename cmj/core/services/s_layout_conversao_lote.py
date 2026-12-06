"""Conversão dos layouts do legado de um app inteiro, com a gravação dos rascunhos.

O ``s_layout_conversao_model.py`` converte um model; aqui fica o que o command
``layout_converte`` faz com isso: escolher os models do app, gravar cada rascunho numa pasta
de saída e juntar os relatórios.

Cada peça tem um papel, nomeado pelo padrão de projeto que ela segue:

- ``PastaDeRascunhos`` (Repository): os arquivos de rascunho na pasta de saída, com as regras
  de onde e do que se pode gravar.
- ``ResultadoDoModel`` e ``ResultadoDoApp`` (Value Object): o que aconteceu com cada model e
  com o app, com a saída em texto.
- ``ConversaoDeApp`` (Service): converte e grava os models pedidos; o erro de um model não
  interrompe os outros.
- ``ErroDeUso``, ``RecusaDeGravacao``, ``AlvoInexistente`` e ``LayoutIlegivel``: os erros do
  pedido, que o command mostra como ``CommandError``.
"""

from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import yaml
from django.apps import apps
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.template import TemplateDoesNotExist, TemplateSyntaxError

from cmj.core.services.s_layout_conversao import Categoria
from cmj.core.services.s_layout_conversao_model import (
    ConversorDeModel,
    RascunhoDoModel,
)


class ErroDeUso(Exception):
    """O pedido não pode ser atendido como foi feito."""


class RecusaDeGravacao(ErroDeUso):
    """A pasta de saída ou o arquivo não pode ser gravado."""


class AlvoInexistente(ErroDeUso):
    """O app ou o model pedido não existe."""


class LayoutIlegivel(ErroDeUso):
    """O ``layouts.yaml`` do app não pôde ser lido, e os models dele não foram escolhidos."""


class PastaDeRascunhos:
    """Repository: os arquivos de rascunho de uma pasta de saída, um por model, em
    ``<pasta>/<app_label>/<model_name>_layout.yaml``.

    As regras de gravação:

    - o nome do arquivo sai do ``_meta`` do model, e nunca de texto digitado; o caminho
      resolvido, com os links simbólicos seguidos, tem de ficar dentro da pasta;
    - nada é gravado dentro da pasta de templates do projeto, a menos que a pasta de saída
      seja exatamente a dos layouts da version 3 e a gravação no repositório tenha sido
      pedida (``no_repositorio``);
    - arquivo que já existe só é trocado com ``sobrescrever``;
    - a pasta de saída escrita como texto vazio é recusada: resolvida, seria a pasta
      corrente, que quem a deixou vazia não escolheu.

    ``templates`` é a pasta de templates do projeto e ``yamls``, a dos layouts da version 3
    dentro dela; ``from_settings`` as tira do projeto.
    """

    MODELO_DO_NOME = "{model_name}_layout.yaml"

    def __init__(
        self, pasta, templates, yamls, sobrescrever=False, no_repositorio=False
    ):
        if isinstance(pasta, str) and not pasta.strip():
            raise RecusaDeGravacao(
                "a pasta de saída está vazia: diga em que pasta gravar os rascunhos"
            )
        self.pasta = Path(pasta).resolve()
        self.templates = Path(templates).resolve()
        self.yamls = Path(yamls).resolve()
        self.sobrescrever = sobrescrever
        self.no_repositorio = no_repositorio
        self.conferir(self.pasta)

    @classmethod
    def from_settings(cls, pasta, sobrescrever=False, no_repositorio=False):
        templates = Path(str(settings.PROJECT_DIR)) / "_templates"
        yamls = templates / "v8" / "yamls"
        return cls(pasta, templates, yamls, sobrescrever, no_repositorio)

    def caminho(self, model):
        """O arquivo do rascunho do model, pelo ``_meta`` dele."""
        meta = model._meta
        nome = self.MODELO_DO_NOME.format(model_name=meta.model_name)
        return self.pasta / meta.app_label / nome

    def gravar(self, model, texto):
        """Grava o rascunho do model e devolve o caminho do arquivo."""
        destino = self.caminho(model)
        real = destino.resolve()
        if not real.is_relative_to(self.pasta):
            raise RecusaDeGravacao(
                f"{destino} fica fora da pasta de saída {self.pasta}"
            )
        self.conferir(real)
        real.parent.mkdir(parents=True, exist_ok=True)
        try:
            with open(real, "w" if self.sobrescrever else "x", encoding="utf-8") as f:
                f.write(texto)
        except FileExistsError as erro:
            raise RecusaDeGravacao(
                f"{destino} já existe, e só é trocado com a opção de sobrescrever"
            ) from erro
        return destino

    def conferir(self, caminho):
        """Recusa o caminho que fica dentro da pasta de templates do projeto, a não ser na
        gravação pedida para a pasta dos layouts da version 3."""
        if not self.dentro(caminho, self.templates):
            return
        if self.no_repositorio and self.pasta == self.yamls:
            return
        raise RecusaDeGravacao(
            f"{caminho} fica dentro de {self.templates}: o rascunho só é gravado nos "
            f"templates do projeto com a pasta de saída {self.yamls} e a opção de "
            "gravar no repositório"
        )

    @staticmethod
    def dentro(caminho, pasta):
        return caminho == pasta or pasta in caminho.parents


@dataclass(frozen=True)
class ResultadoDoModel:
    """Value Object: o que aconteceu com um model: o rascunho e o arquivo gravado, ou o
    erro. O model sem o que converter tem rascunho e não tem arquivo."""

    model: type
    rascunho: RascunhoDoModel | None = None
    arquivo: Path | None = None
    erro: str = ""

    RECUO = "  "

    @property
    def convertido(self):
        return self.arquivo is not None

    def texto(self):
        linhas = [self.model._meta.label]
        if self.erro:
            linhas.append(f"{self.RECUO}ERRO: {self.erro}")
            return "\n".join(linhas)
        crud = (
            self.rascunho.crud or "nenhum (o nome do model é a chave de todas as telas)"
        )
        linhas.append(f"{self.RECUO}CRUD do legado: {crud}")
        if self.convertido:
            partes = ", ".join(self.rascunho.partes)
            linhas.append(f"{self.RECUO}arquivo: {self.arquivo} ({partes})")
        else:
            linhas.append(
                f"{self.RECUO}nada a converter: o legado não deu parte nenhuma, e vale "
                "o layout padrão; arquivo não gravado"
            )
        linhas.append(self.rascunho.relatorio.texto(self.RECUO))
        return "\n".join(linhas)


@dataclass(frozen=True)
class ResultadoDoApp:
    """Value Object: os resultados dos models de um app e as chaves do ``layouts.yaml`` que
    nenhuma view das rotas declara e nenhum model reconhece pelo nome."""

    app_label: str
    resultados: tuple = ()
    chaves_sem_model: tuple = ()

    @property
    def convertidos(self):
        return tuple(r for r in self.resultados if r.convertido)

    @property
    def com_erro(self):
        return tuple(r for r in self.resultados if r.erro)

    @property
    def sem_o_que_converter(self):
        return tuple(r for r in self.resultados if not r.erro and not r.convertido)

    def contagem(self):
        """``{categoria: quantidade}`` dos avisos de todos os models, na ordem das
        categorias do relatório."""
        soma = Counter()
        for resultado in self.resultados:
            if resultado.rascunho is not None:
                soma.update(resultado.rascunho.relatorio.contagem())
        return {
            categoria: soma[categoria] for categoria in Categoria if soma[categoria]
        }

    def resumo(self):
        avisos = ", ".join(
            f"{categoria.value}: {quantidade}"
            for categoria, quantidade in self.contagem().items()
        )
        return (
            f"{self.app_label}: {len(self.convertidos)} convertido(s), "
            f"{len(self.com_erro)} com erro, {len(self.sem_o_que_converter)} sem o que "
            f"converter; avisos por categoria: {avisos or 'nenhum'}"
        )

    def texto(self):
        blocos = [resultado.texto() for resultado in self.resultados]
        if self.chaves_sem_model:
            blocos.append(
                f"{self.app_label}: chaves do layouts.yaml que nenhuma view das rotas "
                "declara e nenhum model reconhece pelo nome (podem ser lidas em tempo "
                f"de execução ou por outro código): {', '.join(self.chaves_sem_model)}"
            )
        blocos.append(self.resumo())
        return "\n\n".join(blocos)


class ConversaoDeApp:
    """Service: converte os layouts do legado dos models de um app e grava os rascunhos na
    pasta de saída.

    Sem o nome do model, converte todos os models do app que têm CRUD do legado ou chave no
    ``layouts.yaml``. O app e o model vêm do ``registro`` de apps do Django. O model cuja
    conversão ou gravação falha fica com o erro no resultado, e os outros seguem. O
    ``layouts.yaml`` que não pode ser lido impede a escolha dos models do app: é erro do
    pedido (``LayoutIlegivel``), com o nome do arquivo, e quem percorre vários apps segue
    para o próximo.

    As colaboradoras: o ``conversor`` (``ConversorDeModel``), a ``pasta``
    (``PastaDeRascunhos``) e o ``registro``.
    """

    # o que a conversão e a gravação de um model levantam quando o recusam
    ERROS = (
        ValueError,
        KeyError,
        ImproperlyConfigured,
        yaml.YAMLError,
        TemplateSyntaxError,
        TemplateDoesNotExist,
        RecusaDeGravacao,
        OSError,
    )
    # o que a leitura do layouts.yaml de um app levanta quando o arquivo não é o esperado
    ERROS_DE_LEITURA = (ValueError, yaml.YAMLError, TemplateSyntaxError, OSError)

    def __init__(self, conversor, pasta, registro=apps):
        self.conversor = conversor
        self.pasta = pasta
        self.registro = registro

    @classmethod
    def from_settings(cls, pasta, sobrescrever=False, no_repositorio=False):
        return cls(
            ConversorDeModel.from_settings(),
            PastaDeRascunhos.from_settings(pasta, sobrescrever, no_repositorio),
        )

    def executar(self, app_label, nome_do_model=None):
        """O ``ResultadoDoApp`` da conversão do model pedido, ou de todos os do app."""
        config = self.app(app_label)
        if nome_do_model is None:
            models, chaves_sem_model = self.do_app_inteiro(config)
        else:
            models, chaves_sem_model = (self.model(config, nome_do_model),), ()
        return ResultadoDoApp(
            app_label=config.label,
            resultados=tuple(self.do_model(model) for model in models),
            chaves_sem_model=chaves_sem_model,
        )

    def app(self, app_label):
        try:
            return self.registro.get_app_config(app_label)
        except LookupError as erro:
            raise AlvoInexistente(
                f"não há app instalado com o label {app_label!r}"
            ) from erro

    def model(self, config, nome_do_model):
        """O model pedido pelo nome; o nome vazio também é model que o app não tem."""
        try:
            return config.get_model(nome_do_model)
        except LookupError as erro:
            raise AlvoInexistente(
                f"o app {config.label} não tem o model {nome_do_model!r}"
            ) from erro

    def do_app_inteiro(self, config):
        """``(models, chaves sem model)`` do app: os models com CRUD do legado ou chave no
        ``layouts.yaml`` e as chaves que nenhuma view declara e nenhum model reconhece. As
        duas respostas dependem do ``layouts.yaml`` do app, lido antes delas."""
        self.conferir_leitura(config.label)
        models = tuple(
            model
            for model in config.get_models()
            if self.conversor.tem_o_que_converter(model)
        )
        return models, self.conversor.chaves_sem_model(config.label)

    def conferir_leitura(self, app_label):
        """Lê o ``layouts.yaml`` do app antes da escolha dos models: o arquivo que não pode
        ser lido vira erro do pedido, com o nome dele, e não exceção sem tratamento. O app
        sem o arquivo não é erro: só os models com CRUD do legado são convertidos."""
        try:
            self.conversor.chaves_do_app(app_label)
        except self.ERROS_DE_LEITURA as erro:
            raise LayoutIlegivel(
                f"{self.conversor.arquivo_do_legado(app_label)} não pôde ser lido "
                f"({type(erro).__name__}: {erro}): nenhum model do app {app_label} foi "
                "convertido"
            ) from erro

    def do_model(self, model):
        try:
            rascunho = self.conversor.converter(model)
            arquivo = None
            if not rascunho.vazio:
                arquivo = self.pasta.gravar(model, rascunho.texto)
        except self.ERROS as erro:
            return ResultadoDoModel(model, erro=f"{type(erro).__name__}: {erro}")
        return ResultadoDoModel(model, rascunho=rascunho, arquivo=arquivo)
