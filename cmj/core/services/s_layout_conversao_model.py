"""Conversão do layout de um model inteiro do legado para a version 3 do CRUD gerado.

O ``s_layout_conversao.py`` converte uma chave do ``layouts.yaml`` e escreve o arquivo. Aqui
fica o que depende do CRUD do legado do model (``s_layout_conversao_crud.py``): de que chave
sai cada tela, de onde sai a tabela, a busca, o que sai do rascunho e o que sobra para a
revisão humana. O resultado é o rascunho do arquivo
``_templates/v8/yamls/<app_label>/<model_name>_layout.yaml`` (docs/specs/crud/layout.md).

Cada peça tem um papel, nomeado pelo padrão de projeto que ela segue:

- ``CamposRecusados`` (Specification): os nomes que não entram no rascunho.
- ``NomeNoModel`` (Service, sem estado): o que um nome é no model.
- ``Anotacoes`` e ``Recusas`` (Collecting Parameter): o que a conversão acumula para o
  relatório.
- ``TabelaDoLegado`` (Builder): a tabela da version 3, das colunas da listagem do legado.
- ``ChavesSemUso`` (Service): as chaves do ``layouts.yaml`` que nenhuma view das rotas
  declara.
- ``LeituraDoRascunho`` (Adapter): o rascunho lido como o ``autocrud`` lê o arquivo.
- ``RascunhoDoModel`` (Value Object): o texto, o layout e o relatório de um model.
- ``ConversorDeModel`` (Service): a conversão do model inteiro.
"""

import inspect
from dataclasses import dataclass

import yaml
from django.apps import apps
from django.conf import settings
from django.core.exceptions import FieldDoesNotExist
from django.template import TemplateDoesNotExist

from autocrud.layouts import (
    DefaultLayoutFactory,
    Diagram,
    LayoutParser,
    LayoutPath,
    ListLayout,
    ModelLayout,
    UniqueKeyLoader,
)
from autocrud.model_fields import ModelFields
from cmj.core.services.s_layout_conversao import (
    Categoria,
    ConversorDeLayout,
    EscritorDeLayout,
    LeitorDeLayoutLegado,
    RelatorioDeConversao,
    RenderizacaoDeTemplate,
)
from cmj.core.services.s_layout_conversao_crud import (
    CrudDoLegado,
    LocalizadorDeCrudLegado,
    ViewDoLegado,
)
from cmj.mixins import CmjSearchMixin
from cmj.v8.autocrud_exibicao import ExibicaoDoLegadoMixin
from sapl.crud.base import ListWithSearchForm


class CamposRecusados:
    """Specification: os nomes que não entram no rascunho da version 3, por dois motivos
    diferentes, que o relatório separa:

    - o campo que o servidor preenche, pelo nome da célula: a version 3 nunca o mostra no
      detalhe, nos forms nem na tabela, mesmo citado no layout (CRUD-LAY-024), e o
      ``autocrud`` o tira ao ler o arquivo;
    - a relação com o model de usuário, também quando o caminho passa por ela
      (``owner__email``): a version 3 a aceita quando o layout a cita (CRUD-LAY-021), e o
      conversor a tira por cautela, para que a lista de usuários só chegue a uma tela por
      decisão de quem revisa o rascunho.

    ``do_servidor`` são os nomes dos campos do servidor; ``campos``, o ``ModelFields`` do
    ``autocrud``, que sabe qual é o model de usuário; e ``nomes``, o ``NomeNoModel``, que
    segue as relações do caminho.
    """

    SERVIDOR = "campo que o servidor preenche"
    USUARIO = "relação com o model de usuário"
    EXPLICACOES = {
        SERVIDOR: (
            "a version 3 nunca o mostra no detalhe, nos forms nem na tabela, mesmo "
            "citado no layout (CRUD-LAY-024)"
        ),
        USUARIO: (
            "tirada por cautela do conversor: a version 3 a aceita quando o layout a "
            "cita (CRUD-LAY-021), e basta devolvê-la ao arquivo se a tela precisar dela"
        ),
    }

    def __init__(self, do_servidor=(), campos=None, nomes=None):
        self.do_servidor = frozenset(do_servidor)
        self.campos = campos or ModelFields()
        self.nomes = nomes or NomeNoModel()

    @classmethod
    def from_settings(cls):
        config = getattr(settings, "AUTOCRUD", None) or {}
        return cls(config.get("SERVER_FIELDS") or ())

    def motivo(self, model, nome):
        """O motivo da recusa do nome, ou vazio quando ele entra."""
        if nome in self.do_servidor:
            return self.SERVIDOR
        atual = model
        for parte in nome.split("__"):
            if atual is None:
                break
            if self.campos.is_user_relation(atual, parte):
                return self.USUARIO
            atual = self.nomes.relacionado(atual, parte)
        return ""

    def explicacao(self, motivo):
        """O que a revisão precisa saber do motivo: se a version 3 recusa o campo ou se a
        retirada é só do conversor."""
        return self.EXPLICACOES[motivo]


class NomeNoModel:
    """Service, sem estado: o que um nome de coluna é no model, para dizer se a version 3 o
    mostra (CRUD-TEL-020 e 046): campo ou caminho de campos, atributo ou propriedade, método
    (que a version 3 não chama) ou nome que o model não tem. Diz também a que model uma
    relação leva."""

    CAMPO = "campo"
    ATRIBUTO = "atributo"
    METODO = "método"
    DESCONHECIDO = "desconhecido"
    REGISTRO = DefaultLayoutFactory.RECORD
    AUSENTE = object()

    def tipo(self, model, nome):
        if nome == self.REGISTRO:
            return self.CAMPO
        atual = model
        for parte in nome.split("__"):
            if atual is None:
                return self.DESCONHECIDO
            if self.campo(atual, parte) is None:
                return self.do_atributo(atual, parte)
            atual = self.relacionado(atual, parte)
        return self.CAMPO

    def do_atributo(self, model, nome):
        atributo = inspect.getattr_static(model, nome, self.AUSENTE)
        if atributo is self.AUSENTE:
            return self.DESCONHECIDO
        if inspect.isfunction(atributo) or isinstance(
            atributo, (staticmethod, classmethod)
        ):
            return self.METODO
        return self.ATRIBUTO

    @staticmethod
    def campo(model, nome):
        try:
            return model._meta.get_field(nome)
        except FieldDoesNotExist:
            return None

    @classmethod
    def relacionado(cls, model, nome):
        """O model a que a relação ``nome`` leva, ou ``None``."""
        campo = cls.campo(model, nome)
        if campo is None or not campo.is_relation:
            return None
        return campo.related_model


class Anotacoes:
    """Collecting Parameter: os avisos e as pendências que a conversão de um model acumula,
    passados de método a método; no fim viram o ``RelatorioDeConversao``."""

    def __init__(self):
        self.avisos = []
        self.revisoes = []

    def anotar(self, categoria, texto):
        self.revisoes.append((categoria, texto))

    def relatorio(self):
        return RelatorioDeConversao(tuple(self.avisos), tuple(self.revisoes))


class Recusas:
    """Collecting Parameter: os campos tirados do rascunho de um model, com o motivo e os
    lugares de onde cada um saiu. No fim, um aviso por campo."""

    def __init__(self, model, recusados):
        self.model = model
        self.recusados = recusados
        self.saidas = {}

    def recusa(self, nome, lugar):
        """Se o nome é recusado; guarda o lugar de onde ele sai."""
        motivo = self.recusados.motivo(self.model, nome)
        if not motivo:
            return False
        lugares = self.saidas.setdefault(nome, (motivo, []))[1]
        if lugar not in lugares:
            lugares.append(lugar)
        return True

    def sem_recusados(self, lugar, diagrama):
        """O diagrama sem os nomes recusados; ``None`` continua ``None``."""
        if diagrama is None:
            return None
        nomes = dict.fromkeys(diagrama.names())
        return diagrama.excluding([nome for nome in nomes if self.recusa(nome, lugar)])

    def anotar(self, notas):
        for nome, (motivo, lugares) in self.saidas.items():
            notas.anotar(
                Categoria.RECUSADO,
                f"{nome} ({motivo}) saiu do rascunho: estava em {', '.join(lugares)}; "
                f"{self.recusados.explicacao(motivo)}",
            )


class TabelaDoLegado:
    """Builder: a tabela da version 3 (CRUD-LAY-017) a partir das colunas da listagem do
    legado, que vêm do ``list_field_names`` declarado ou do primeiro fieldset do layout.

    Cada coluna é a lista dos textos das suas células (``nome`` ou ``nome|funcao``). A
    tupla do legado vira uma coluna com mais de um nome. O que a version 3 recusa sai, e o
    que ela não mostra fica na tabela, com aviso: método do model e nome que o model não
    tem, que no legado um ``hook_*`` da listagem costuma preencher.
    """

    LUGAR = "tabela"

    def __init__(self, parser=None, nomes=None):
        self.parser = parser or LayoutParser()
        self.nomes = nomes or NomeNoModel()

    def das_declaradas(self, declaradas, notas):
        """As colunas do ``list_field_names``: cada item é um nome ou uma tupla de nomes."""
        if isinstance(declaradas, str) or not isinstance(declaradas, (list, tuple)):
            raise ValueError(
                f"list_field_names que não é lista nem tupla: {declaradas!r}"
            )
        colunas = []
        for item in declaradas:
            if isinstance(item, (list, tuple)):
                colunas.append(self.da_tupla(item, notas))
            else:
                colunas.append([self.nome(item)])
        return colunas

    def da_tupla(self, tupla, notas):
        coluna = [self.nome(nome) for nome in tupla if nome]
        if len(tupla) < 2:
            return coluna
        aviso = (
            f"coluna combinada {tuple(tupla)!r}: virou uma coluna com os campos na mesma "
            "célula (CRUD-LAY-017); o legado os separava com ' / ', ou com quebra de "
            "linha nas relações múltiplas"
        )
        if len(coluna) < len(tupla):
            aviso += "; o item vazio, que no legado quebrava a linha, saiu"
        notas.anotar(Categoria.TABELA, aviso)
        return coluna

    @staticmethod
    def nome(nome):
        if not isinstance(nome, str) or len(nome.split()) != 1:
            raise ValueError(f"nome de coluna que a tabela não aceita: {nome!r}")
        return nome

    @staticmethod
    def do_primeiro_fieldset(diagrama):
        """Uma coluna por célula do primeiro fieldset, como a listagem do legado sem
        ``list_field_names``; a largura da célula não vale na tabela."""
        fieldsets = [f for grupo in diagrama.children for f in grupo.children]
        if not fieldsets:
            return []
        return [
            [f"{celula.name}|{celula.display}" if celula.display else celula.name]
            for celula in fieldsets[0].cells()
        ]

    def montar(self, model, colunas, lista, recusas, notas, caminho):
        """A ``Table`` das colunas, ou ``None`` se não sobra coluna. ``lista`` é a
        ``ViewDoLegado`` da listagem, ou ``None``."""
        mantidas = []
        for coluna in colunas:
            celulas = [
                texto
                for texto in coluna
                if not recusas.recusa(texto.partition("|")[0], self.LUGAR)
            ]
            for texto in celulas:
                self.anotar_o_que_nao_aparece(model, texto, lista, notas)
            if celulas:
                mantidas.append(" ".join(celulas))
        if not mantidas:
            return None
        return self.parser.table(mantidas, caminho)

    def anotar_o_que_nao_aparece(self, model, texto, lista, notas):
        nome, _, funcao = texto.partition("|")
        if funcao:
            return
        tipo = self.nomes.tipo(model, nome)
        if tipo == NomeNoModel.METODO:
            problema = (
                "é método do model, e a version 3 não chama método do registro "
                "(CRUD-TEL-046)"
            )
        elif tipo == NomeNoModel.DESCONHECIDO:
            problema = "não é campo nem atributo do model"
        else:
            return
        if lista is not None and lista.tem_hook(nome):
            problema += f"; no legado o valor vem do hook_{nome} da listagem"
        notas.anotar(
            Categoria.TABELA,
            f"a coluna {nome} {problema}: ficou na tabela, e a célula sai vazia até uma "
            "função de exibição cuidar dela",
        )


class ChavesSemUso:
    """Service: as chaves do ``layouts.yaml`` de um app que nenhuma view das rotas declara,
    as de forma fora do padrão (``<Model>LayoutForForm``). Cada uma vai para o model do app
    cujo nome a começa, o de nome mais longo; as demais ficam sem model.

    Conta como usada a chave de cada view de todos os CRUDs do legado dos models do app, a
    das views das rotas que leem o ``layouts.yaml`` pelo mixin do layout sem ser de um CRUD
    e o nome do model sem CRUD do legado. O que sobra não é, por isso, chave morta: a
    chave que a view atribui em tempo de execução (``self.layout_key = ...``) e a que outro
    código lê não aparecem nas classes das views.

    As colaboradoras: o ``leitor`` do ``layouts.yaml``, o ``localizador`` dos CRUDs e das
    views sem CRUD, o ``registro`` de apps do Django e o ``adaptador`` da view do legado.
    """

    def __init__(self, leitor, localizador, registro=apps, adaptador=ViewDoLegado):
        self.leitor = leitor
        self.localizador = localizador
        self.registro = registro
        self.adaptador = adaptador
        self.por_app = {}

    def do_model(self, model):
        return self.do_app(model._meta.app_label).get(model, ())

    def sem_model(self, app_label):
        return self.do_app(app_label).get(None, ())

    def do_app(self, app_label):
        if app_label not in self.por_app:
            self.por_app[app_label] = self.repartidas(app_label)
        return self.por_app[app_label]

    def repartidas(self, app_label):
        """``{model, ou None: chaves sem uso}``."""
        try:
            chaves = self.leitor.chaves(app_label)
        except TemplateDoesNotExist:
            return {}
        do_app = list(self.registro.get_app_config(app_label).get_models())
        usadas = set()
        for model in do_app:
            usadas.update(self.usadas(model))
        mais_longo_primeiro = sorted(do_app, key=self.tamanho_do_nome, reverse=True)
        repartidas = {}
        for chave in chaves:
            if chave not in usadas:
                dono = self.dono(str(chave), mais_longo_primeiro)
                repartidas[dono] = (*repartidas.get(dono, ()), str(chave))
        return repartidas

    def usadas(self, model):
        cruds = self.localizador.todos_do_model(model)
        if not cruds:
            yield model.__name__
        views = [view for crud in cruds for view in crud.views().values()]
        for view in (*views, *self.localizador.views_sem_crud(model)):
            chave = self.adaptador(view).layout_key()
            if not chave.declarada or chave.dinamica:
                yield model.__name__
            elif chave.valor:
                yield str(chave.valor)

    @staticmethod
    def dono(chave, models):
        for model in models:
            if chave.startswith(model.__name__):
                return model
        return None

    @staticmethod
    def tamanho_do_nome(model):
        return len(model.__name__)


class LeituraDoRascunho:
    """Adapter: lê o texto de um rascunho como o ``LayoutFile`` e o ``LayoutSource`` do
    ``autocrud`` leem o arquivo de um model: renderizado como template do Django, sem
    contexto, lido como YAML pelo leitor que recusa chave repetida e interpretado pelo
    ``LayoutParser``, com o layout padrão do model nas partes ausentes."""

    def __init__(self, renderizacao=None, parser=None, padrao=None):
        self.renderizacao = renderizacao or RenderizacaoDeTemplate()
        self.parser = parser or LayoutParser()
        self.padrao = padrao or DefaultLayoutFactory()

    def layout(self, model, texto, origem):
        conteudo = yaml.load(self.renderizacao(texto), Loader=UniqueKeyLoader)
        chave = model.__name__
        if not isinstance(conteudo, dict) or list(conteudo) != [chave]:
            raise ValueError(f"{origem}: o rascunho deve ter só a chave {chave}")
        caminho = LayoutPath(origem).child(chave)
        return self.parser.parse(conteudo[chave], self.padrao.build(model), caminho)

    def esperado(self, model, views, busca, tabela, origem):
        """O layout que o rascunho tem de dar: as partes escritas e, nas ausentes, o que a
        version 3 põe no lugar (CRUD-LAY-006 e 018)."""
        padrao = self.padrao.build(model)
        detalhe = views.get("DetailView", padrao.detail)
        return ModelLayout(
            listing=ListLayout(
                search=padrao.listing.search if busca is None else busca,
                table=padrao.listing.table if tabela is None else tabela,
            ),
            detail=detalhe,
            create=views.get("CreateView", detalhe),
            update=views.get("UpdateView", detalhe),
            origin=origem,
        )


@dataclass(frozen=True)
class RascunhoDoModel:
    """Value Object: o rascunho da version 3 de um model. ``texto`` é o do arquivo;
    ``layout``, o que o ``autocrud`` lê dele; ``partes``, o que o legado deu para escrever
    (as chaves de view e as partes da listagem), vazio quando o model não tem o que
    converter; ``crud``, o nome do CRUD do legado, vazio sem ele."""

    model: type
    texto: str
    layout: ModelLayout
    relatorio: RelatorioDeConversao
    partes: tuple = ()
    crud: str = ""

    @property
    def vazio(self):
        return not self.partes


class ConversorDeModel:
    """Service: converte o layout do legado de um model inteiro no rascunho do arquivo da
    version 3 dele, para revisão humana. Decide a chave de cada tela, as chaves de view a
    escrever e a busca, e entrega às colaboradoras a conversão de cada chave, a tabela, o
    que sai do rascunho, as chaves sem uso, a escrita e a leitura de volta.

    - **Chave de cada tela:** o ``layout_key`` da view do CRUD do legado; sem CRUD do
      legado, o nome do model em todas as telas. View com ``layout_key`` vazio não tem
      diagrama (o form monta o layout no ``__init__``), e a que o calcula na requisição
      fica com o nome do model; as duas vão para o relatório.
    - **Chaves de view escritas:** o mínimo. O ``DetailView`` leva o diagrama do detalhe, e
      ``CreateView`` e ``UpdateView`` só são escritas quando diferem dele: sem elas, a
      version 3 usa o do ``DetailView`` (CRUD-LAY-006).
    - **Tabela:** do ``list_field_names`` do legado; sem ele, do primeiro fieldset da chave
      da listagem (``TabelaDoLegado``).
    - **Busca:** a busca textual no ``search``, quando o model usa o ``CmjSearchMixin``;
      sem ele, fica de fora, com aviso. O form de busca da listagem do legado
      (``form_search_class``) com campos além dos da busca padrão dele (``q`` e ``o``)
      vai para o relatório nos dois casos: esses filtros não entram no rascunho.
    - **O que sai do rascunho:** o campo do servidor, que a version 3 recusa, e a relação
      com o model de usuário, que o conversor tira por cautela, saem dos diagramas e da
      tabela, com um aviso por campo, que diz o motivo (``CamposRecusados``).

    O texto escrito é lido de volta como o ``autocrud`` lê o arquivo, e a conversão é
    interrompida com ``ValueError`` se o layout lido não for o que se quis escrever.

    As colaboradoras vêm no construtor; ``from_settings`` monta as do projeto.
    """

    LEGENDA_DA_BUSCA = "Pesquisar"
    CAMPO_DA_BUSCA = "search"
    DETALHE = "DetailView"
    LISTAGEM = "ListView"
    HERDAM_DO_DETALHE = ("CreateView", "UpdateView")

    def __init__(
        self,
        leitor=None,
        conversor=None,
        localizador=None,
        recusados=None,
        tabela=None,
        sem_uso=None,
        leitura=None,
        exibicao=ExibicaoDoLegadoMixin,
        mixin_da_busca=CmjSearchMixin,
        escritor=EscritorDeLayout,
        adaptador=ViewDoLegado,
        busca_do_legado=ListWithSearchForm,
    ):
        self.leitor = leitor or LeitorDeLayoutLegado()
        self.conversor = conversor or ConversorDeLayout()
        self.localizador = localizador or LocalizadorDeCrudLegado()
        self.recusados = recusados or CamposRecusados()
        self.tabela = tabela or TabelaDoLegado()
        self.sem_uso = sem_uso or ChavesSemUso(
            self.leitor, self.localizador, adaptador=adaptador
        )
        self.leitura = leitura or LeituraDoRascunho()
        self.exibicao = exibicao
        self.mixin_da_busca = mixin_da_busca
        self.escritor = escritor
        self.adaptador = adaptador
        self.busca_do_legado = busca_do_legado

    @classmethod
    def from_settings(cls, **colaboradoras):
        """O conversor do projeto: os campos do servidor de ``settings.AUTOCRUD``, as rotas
        do ``ROOT_URLCONF`` e os ``layouts.yaml`` achados pelo carregador de templates.
        """
        colaboradoras.setdefault("recusados", CamposRecusados.from_settings())
        return cls(**colaboradoras)

    # O que o lote pergunta sobre o app

    def tem_o_que_converter(self, model):
        """Se o model tem CRUD do legado ou chave no ``layouts.yaml``: a do nome dele, ou
        uma que nenhuma view declara e que o nome dele começa, e que só o relatório do
        model mostra."""
        if self.localizador.do_model(model) or self.sem_uso.do_model(model):
            return True
        return model.__name__ in self.chaves_do_app(model._meta.app_label)

    def chaves_do_app(self, app_label):
        """As chaves do ``layouts.yaml`` do app, ou nenhuma quando o app não tem o arquivo.
        O arquivo que existe e não pode ser lido levanta o erro da leitura."""
        try:
            return self.leitor.chaves(app_label)
        except TemplateDoesNotExist:
            return ()

    def arquivo_do_legado(self, app_label):
        """O nome do ``layouts.yaml`` do app, como as mensagens o citam."""
        return self.leitor.nome(app_label)

    def chaves_sem_model(self, app_label):
        """As chaves do ``layouts.yaml`` do app que nenhuma view das rotas declara e que
        nenhum model do app reconhece pelo nome."""
        return self.sem_uso.sem_model(app_label)

    # A conversão

    def converter(self, model):
        """O ``RascunhoDoModel`` do model."""
        notas = Anotacoes()
        legado = self.localizador.do_model(model)
        telas = {nome: self.adaptador(v) for nome, v in legado.views().items()}
        self.anotar_crud(legado, telas, notas)

        chaves = self.chaves(model, legado, telas, notas)
        declaradas = self.colunas_declaradas(telas.get(self.LISTAGEM), notas)
        if declaradas is not None:
            # a listagem com colunas declaradas não lê a chave dela
            chaves.pop(self.LISTAGEM, None)
        convertidas = self.convertidas(model, chaves, notas)
        originais = {
            nome: self.diagrama(chaves.get(nome), convertidas)
            for nome in EscritorDeLayout.VIEWS_DE_DIAGRAMA
        }
        self.anotar_forms(telas, chaves, originais, notas)

        recusas = Recusas(model, self.recusados)
        diagramas = {
            nome: self.com_conteudo(nome, recusas.sem_recusados(nome, diagrama), notas)
            for nome, diagrama in originais.items()
        }
        tabela = None
        if not legado or self.LISTAGEM in telas:
            colunas = declaradas
            if colunas is None:
                colunas = self.colunas_do_layout(chaves, convertidas, notas)
            tabela = self.tabela_do_model(
                model, colunas, telas.get(self.LISTAGEM), recusas, notas
            )
        recusas.anotar(notas)

        views = self.views_a_escrever(diagramas, notas)
        busca = self.busca(model, telas, notas)
        self.anotar_exibicao(views, tabela, notas)
        self.anotar_views(telas, notas)
        for chave in self.sem_uso.do_model(model):
            notas.anotar(Categoria.CHAVE_SEM_USO, chave)

        origem = self.origem(model)
        texto = self.escrito(model, views, busca, tabela)
        esperado = self.leitura.esperado(model, views, busca, tabela, origem)
        if self.leitura.layout(model, texto, origem) != esperado:
            raise ValueError(
                f"{origem}: o rascunho escrito não volta igual pelo LayoutParser"
            )
        return RascunhoDoModel(
            model=model,
            texto=texto,
            layout=esperado,
            relatorio=notas.relatorio(),
            partes=self.partes(views, busca, tabela),
            crud=legado.nome,
        )

    @staticmethod
    def origem(model):
        """O nome do arquivo do rascunho, como as mensagens o citam."""
        meta = model._meta
        return f"{meta.app_label}/{meta.model_name}_layout.yaml"

    def anotar_crud(self, legado, telas, notas):
        if not legado:
            return
        for outro in legado.outros:
            notas.anotar(
                Categoria.CRUD,
                f"o model tem outro CRUD do legado, que o rascunho não considera: {outro}",
            )
        for nome in CrudDoLegado.PAPEIS:
            if nome not in telas:
                notas.anotar(Categoria.CRUD, f"o CRUD do legado não tem {nome}")
        conjunto = getattr(legado.crud, "model_set", None)
        if conjunto:
            notas.anotar(
                Categoria.CRUD,
                f"o detalhe do legado lista os registros de {conjunto} (model_set), o "
                "que a version 3 não tem",
            )

    def chaves(self, model, legado, telas, notas):
        """``{chave de view: chave do layouts.yaml, ou None}`` das telas que existem."""
        padrao = model.__name__
        if not legado:
            return dict.fromkeys(CrudDoLegado.PAPEIS, padrao)
        chaves = {}
        for nome, tela in telas.items():
            declarada = tela.layout_key()
            if declarada.dinamica:
                notas.anotar(
                    Categoria.DINAMICO,
                    f"{nome}: o layout_key é calculado na requisição "
                    f"({declarada.onde}); o rascunho usa a chave {padrao}",
                )
                chaves[nome] = padrao
            elif not declarada.declarada:
                chaves[nome] = padrao
            elif declarada.valor:
                chaves[nome] = str(declarada.valor)
            else:
                notas.anotar(
                    Categoria.SEM_LAYOUT, self.aviso_de_sem_layout(nome, declarada)
                )
                chaves[nome] = None
        return chaves

    def aviso_de_sem_layout(self, nome, declarada):
        aviso = (
            f"{nome}: layout_key = {declarada.valor!r} em {declarada.onde}; a tela não "
            "lê o layouts.yaml, e o rascunho não tem o diagrama dela"
        )
        if nome in self.HERDAM_DO_DETALHE:
            aviso += (
                ": a version 3 usa o do DetailView (CRUD-LAY-006), e o form próprio que "
                "define o layout fica com o dele (CRUD-LAY-013)"
            )
        return aviso

    def convertidas(self, model, chaves, notas):
        """``{chave: (diagrama, versão)}`` de cada chave distinta que o ``layouts.yaml``
        tem; a que ele não tem vai para o relatório."""
        app_label = model._meta.app_label
        arquivo = self.leitor.nome(app_label)
        convertidas = {}
        for chave in dict.fromkeys(c for c in chaves.values() if c):
            try:
                corpo, versao = self.leitor.ler(app_label, chave)
            except (KeyError, TemplateDoesNotExist):
                telas = ", ".join(n for n, c in chaves.items() if c == chave)
                notas.anotar(
                    Categoria.CHAVE_AUSENTE,
                    f"{arquivo} não tem a chave {chave}, que o legado lê em {telas}",
                )
                continue
            diagrama, relatorio = self.conversor.converter(
                corpo, versao, chave, origem=arquivo
            )
            notas.avisos.extend(relatorio.avisos)
            convertidas[chave] = (diagrama, versao)
        return convertidas

    @staticmethod
    def diagrama(chave, convertidas):
        return convertidas[chave][0] if chave in convertidas else None

    @staticmethod
    def com_conteudo(nome, diagrama, notas):
        """O diagrama, ou ``None`` quando não sobrou nada nele: a parte vazia do arquivo
        seria trocada pela do layout padrão (CRUD-LAY-018)."""
        if diagrama is None or diagrama.children:
            return diagrama
        notas.anotar(
            Categoria.RECUSADO,
            f"{nome}: o diagrama ficou vazio sem os campos tirados, e não foi escrito",
        )
        return None

    def anotar_forms(self, telas, chaves, originais, notas):
        """Form próprio da criação e da alteração com campos que o layout da tela não
        cita. Só os campos que a classe do form declara: os que o ``__init__`` cria não
        aparecem aqui."""
        for nome in self.HERDAM_DO_DETALHE:
            form = telas[nome].form() if nome in telas else None
            diagrama = originais.get(nome)
            if form is None or diagrama is None:
                continue
            citados = set(diagrama.names())
            fora = [c for c in getattr(form, "base_fields", {}) if c not in citados]
            if fora:
                notas.anotar(
                    Categoria.FORM,
                    f"{nome}: o form {form.__name__} tem campos que a chave "
                    f"{chaves[nome]} não cita: {', '.join(fora)}",
                )

    def tabela_do_model(self, model, colunas, lista, recusas, notas):
        """A ``Table`` do rascunho, ou ``None`` quando o legado não dá coluna nenhuma."""
        caminho = LayoutPath(self.origem(model)).child(self.LISTAGEM)
        tabela = self.tabela.montar(model, colunas, lista, recusas, notas, caminho)
        if tabela is None:
            notas.anotar(
                Categoria.TABELA,
                "o legado não deu coluna para a tabela: vale a do layout padrão, com o "
                "registro (CRUD-LAY-018)",
            )
        return tabela

    def colunas_declaradas(self, lista, notas):
        """As colunas do ``list_field_names``, ou ``None`` sem ele."""
        if lista is None:
            return None
        declarada = lista.list_field_names()
        if declarada.dinamica:
            notas.anotar(
                Categoria.DINAMICO,
                "ListView: o list_field_names é calculado na requisição "
                f"({declarada.onde}); a tabela do rascunho sai do primeiro fieldset",
            )
            return None
        if not declarada.declarada or not declarada.valor:
            return None
        return self.tabela.das_declaradas(declarada.valor, notas)

    def colunas_do_layout(self, chaves, convertidas, notas):
        """As colunas do primeiro fieldset da chave da listagem."""
        chave = chaves.get(self.LISTAGEM)
        if chave not in convertidas:
            return []
        diagrama, versao = convertidas[chave]
        if versao != LeitorDeLayoutLegado.VERSAO_PADRAO:
            notas.anotar(
                Categoria.TABELA,
                f"a chave {chave} é version {versao}, e a listagem do legado só tira as "
                "colunas do primeiro fieldset na version 1; a tabela do rascunho usa o "
                "primeiro fieldset do primeiro grupo",
            )
        return self.tabela.do_primeiro_fieldset(diagrama)

    def views_a_escrever(self, diagramas, notas):
        """``{chave de view: diagrama}``, o mínimo que reproduz o legado."""
        detalhe = diagramas.get(self.DETALHE)
        views = {} if detalhe is None else {self.DETALHE: detalhe}
        for nome in self.HERDAM_DO_DETALHE:
            diagrama = diagramas.get(nome)
            if diagrama is not None and diagrama != detalhe:
                views[nome] = diagrama
        if views and detalhe is None:
            notas.anotar(
                Categoria.CRUD,
                "o legado não deu diagrama para o DetailView: vale nele o layout "
                "padrão, o mesmo que a tela sem chave própria usa (CRUD-LAY-018)",
            )
        return views

    def busca(self, model, telas, notas):
        """O diagrama da busca textual no ``search``, ou ``None`` sem o mixin dela."""
        lista = telas.get(self.LISTAGEM)
        form = lista.form_de_busca() if lista is not None else None
        self.anotar_filtros_do_form_de_busca(form, notas)
        if issubclass(model, self.mixin_da_busca):
            return Diagram.of_fields([self.CAMPO_DA_BUSCA], self.LEGENDA_DA_BUSCA)
        aviso = (
            f"o model não usa o {self.mixin_da_busca.__name__}: a busca ficou de fora "
            "do rascunho, e a listagem sai sem filtros"
        )
        if form is not None:
            aviso += (
                f"; a listagem do legado busca pelo campo q ({form.__name__}, "
                "form_search_class)"
            )
        notas.anotar(Categoria.BUSCA, aviso)
        return None

    def anotar_filtros_do_form_de_busca(self, form, notas):
        """Os campos que o form de busca da listagem do legado declara além dos da busca
        padrão do legado (``q`` e ``o``): são filtros que o rascunho não leva, com ou sem
        o mixin da busca. Só os campos que a classe do form declara."""
        if form is None:
            return
        padrao = getattr(self.busca_do_legado, "base_fields", {})
        filtros = [c for c in getattr(form, "base_fields", {}) if c not in padrao]
        if filtros:
            notas.anotar(
                Categoria.BUSCA,
                f"o form de busca da listagem do legado ({form.__name__}, "
                f"form_search_class) tem filtros além da busca textual, que o rascunho "
                f"não leva: {', '.join(filtros)}",
            )

    def anotar_exibicao(self, views, tabela, notas):
        """Cada célula com função de exibição, com os lugares em que aparece, e se o
        ``ExibicaoDoLegadoMixin`` já tem a função."""
        lugares = {}
        partes = dict(views)
        if tabela is not None:
            partes[TabelaDoLegado.LUGAR] = tabela
        for lugar, parte in partes.items():
            for celula in parte.cells():
                if celula.display:
                    achados = lugares.setdefault((celula.name, celula.display), [])
                    if lugar not in achados:
                        achados.append(lugar)
        for (nome, funcao), achados in lugares.items():
            metodo = f"exibir_{funcao}"
            if callable(getattr(self.exibicao, metodo, None)):
                situacao = f"coberta pelo {self.exibicao.__name__} ({metodo})"
            else:
                situacao = (
                    f"a escrever: o contêiner do CRUD precisa de {metodo}(obj, nome)"
                )
            notas.anotar(
                Categoria.EXIBICAO,
                f"{nome}|{funcao} ({', '.join(achados)}): {situacao}",
            )

    def anotar_views(self, telas, notas):
        for nome, tela in telas.items():
            hooks = tela.hooks()
            if hooks:
                notas.anotar(Categoria.HOOK, f"{nome}: {', '.join(hooks)}")
            template = self.template_da_tela(tela)
            if template:
                notas.anotar(Categoria.TEMPLATE, f"{nome}: {template}")
            filterset = tela.filterset()
            if filterset is not None:
                notas.anotar(Categoria.FILTERSET, f"{nome}: {tela.lugar(filterset)}")

    @staticmethod
    def template_da_tela(tela):
        """O template próprio da tela, para o relatório: o ``template_name`` declarado ou,
        sem ele, o que a tela acha fora dos templates do CRUD do legado, com a ressalva
        de que não está declarado."""
        declarado = tela.template_declarado()
        if declarado:
            return declarado
        achado = tela.template_achado()
        if not achado:
            return ""
        return (
            f"{achado} (sem template_name: é o nome que a view dá ao carregador de "
            "templates, pela convenção de nome do Django ou por get_template_names "
            "próprio)"
        )

    def escrito(self, model, views, busca, tabela):
        escritor = self.escritor(model._meta.app_label, model.__name__)
        for nome, diagrama in views.items():
            escritor.com_diagrama(nome, diagrama)
        if busca is not None:
            escritor.com_busca(busca)
        if tabela is not None:
            escritor.com_tabela(tabela)
        return escritor.escrever()

    def partes(self, views, busca, tabela):
        partes = []
        if busca is not None:
            partes.append(f"{self.LISTAGEM}.{EscritorDeLayout.BUSCA}")
        if tabela is not None:
            partes.append(f"{self.LISTAGEM}.{EscritorDeLayout.TABELA}")
        return (*partes, *(v for v in LayoutParser.VIEWS if v in views))
