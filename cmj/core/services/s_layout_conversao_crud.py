"""O CRUD do legado de um model, lido das rotas e das classes das views.

A conversão do layout de um model inteiro (``s_layout_conversao_model.py``) precisa saber de
que chave do ``layouts.yaml`` sai cada tela e de onde sai a tabela. No legado isso está nas
classes de CRUD (``sapl/crud/base.py``) e nas views delas (``sapl/crispy_layout_mixin.py``).

Cada peça tem um papel, nomeado pelo padrão de projeto que ela segue:

- ``CrudDoLegado`` (Value Object, e Null Object quando vazio): a classe de CRUD do legado de
  um model e as views de lista, detalhe, criação e alteração dela.
- ``LocalizadorDeCrudLegado`` (Repository): os CRUDs do legado, achados nas rotas, e as
  views das rotas que leem o ``layouts.yaml`` sem ser de um CRUD.
- ``Declaracao`` (Value Object) e ``ViewDoLegado`` (Adapter): o que a conversão lê da classe
  de uma view do legado, sem requisição.
- ``TemplatesDoProjeto`` (Adapter): se o carregador de templates acha um nome.
"""

import inspect
from dataclasses import dataclass
from functools import partial

from django.db import models
from django.template import TemplateDoesNotExist, loader
from django.urls import get_resolver

from sapl.crispy_layout_mixin import CrispyLayoutFormMixin
from sapl.crud.base import (
    Crud,
    CrudCreateView,
    CrudDetailView,
    CrudListView,
    CrudUpdateView,
)


@dataclass(frozen=True)
class CrudDoLegado:
    """Value Object: a classe de CRUD do legado de um model, como foi declarada, e as views
    dela que as rotas servem. Vazio (Null Object), o model não tem CRUD do legado, e o
    objeto vale ``False``. ``outros`` são os nomes dos outros CRUDs do legado do mesmo
    model, que a conversão não considera."""

    crud: type | None = None
    lista: type | None = None
    detalhe: type | None = None
    criacao: type | None = None
    alteracao: type | None = None
    outros: tuple = ()

    # a chave de view da version 3 e o campo deste objeto com a view do legado
    PAPEIS = {
        "ListView": "lista",
        "DetailView": "detalhe",
        "CreateView": "criacao",
        "UpdateView": "alteracao",
    }
    # o lugar da classe de CRUD com a view que a conversão não lê
    SEM_PAPEL = ("DeleteView",)
    # marca, no nome qualificado, a classe criada dentro de uma função
    LOCAL = "<locals>"

    def __bool__(self):
        return self.crud is not None

    @property
    def nome(self):
        """O nome da classe de CRUD; a montada por ``Crud.build``, que não tem nome próprio
        no módulo, sai como a classe que a montou (``sapl.crud.base.CrudAux.build``)."""
        if self.crud is None:
            return ""
        if self.LOCAL not in self.crud.__qualname__:
            return f"{self.crud.__module__}.{self.crud.__qualname__}"
        for classe in self.crud.__mro__:
            if self.LOCAL not in classe.__qualname__:
                return f"{classe.__module__}.{classe.__qualname__}.build"
        return self.crud.__qualname__

    def views(self):
        """``{chave de view da version 3: view do legado}``, só das views que o CRUD tem."""
        achadas = ((nome, getattr(self, papel)) for nome, papel in self.PAPEIS.items())
        return {nome: view for nome, view in achadas if view is not None}


class LocalizadorDeCrudLegado:
    """Repository: os CRUDs do legado (``sapl.crud.base``) de cada model, achados nas rotas
    pelas views que carregam ``crud``, com o conjunto de rotas percorrido uma vez.

    O ``resolver`` vem no construtor; o padrão é o do ``ROOT_URLCONF`` (``cmj.urls``), pedido
    só no primeiro uso. Um model pode ter mais de um CRUD do legado: o que vale é o
    declarado no app do model; depois, o que tem mais views; depois, o primeiro das rotas.

    A tela de cada view é o lugar que ela ocupa na classe de CRUD que carrega (``ListView``,
    ``DetailView``, ``CreateView`` ou ``UpdateView``), e não a classe de que herda: o
    ``Crud.get_urls`` serve qualquer classe posta nesses lugares, como a ``DetailView`` do
    Django ou a ``FilterView``. Só a view fora desses lugares é reconhecida pela herança.

    Guarda também as views das rotas que herdam o ``mixin`` do layout
    (``CrispyLayoutFormMixin``) sem ser de um CRUD: elas leem o ``layouts.yaml`` do app do
    model delas.
    """

    BASES = (
        ("lista", CrudListView),
        ("detalhe", CrudDetailView),
        ("criacao", CrudCreateView),
        ("alteracao", CrudUpdateView),
    )

    def __init__(self, resolver=None, mixin=CrispyLayoutFormMixin):
        self.resolver = resolver
        self.mixin = mixin
        self.indice = None
        self.soltas = None

    def do_model(self, model):
        """O CRUD do legado do model, ou o vazio."""
        achados = self.todos_do_model(model)
        if not achados:
            return CrudDoLegado()
        principal = min(achados, key=partial(self.preferencia, model))
        outros = tuple(achado.nome for achado in achados if achado is not principal)
        return CrudDoLegado(
            crud=principal.crud, outros=outros, **self.papeis(principal)
        )

    def todos_do_model(self, model):
        """Todos os CRUDs do legado do model, na ordem das rotas."""
        self.percorrer()
        return self.indice.get(model, ())

    def views_sem_crud(self, model):
        """As views das rotas que leem o ``layouts.yaml`` do app do model pelo mixin do
        layout sem ser de um CRUD do legado, na ordem das rotas."""
        self.percorrer()
        return self.soltas.get(model, ())

    def percorrer(self):
        if self.indice is None:
            self.indice, self.soltas = self.montar()

    def montar(self):
        """``({model: CRUDs do legado}, {model: views sem CRUD})``, das rotas."""
        por_model, soltas = {}, {}
        for view in self.views(self.resolver or get_resolver()):
            crud = getattr(view, "crud", None)
            if not (inspect.isclass(crud) and issubclass(crud, Crud)):
                self.guardar_solta(view, soltas)
                continue
            model = getattr(crud, "model", None)
            papel = self.papel(view)
            if papel is None or not self.e_model(model):
                continue
            views = por_model.setdefault(model, {}).setdefault(self.declarado(crud), {})
            views.setdefault(papel, view)
        indice = {
            model: tuple(
                CrudDoLegado(crud=crud, **views) for crud, views in cruds.items()
            )
            for model, cruds in por_model.items()
        }
        return indice, {model: tuple(views) for model, views in soltas.items()}

    def guardar_solta(self, view, soltas):
        model = getattr(view, "model", None)
        if not (issubclass(view, self.mixin) and self.e_model(model)):
            return
        views = soltas.setdefault(model, [])
        if view not in views:
            views.append(view)

    def views(self, resolver):
        """As classes das views de todas as rotas, com as incluídas."""
        for rota in resolver.url_patterns:
            if hasattr(rota, "url_patterns"):
                yield from self.views(rota)
                continue
            view = getattr(rota.callback, "view_class", None)
            if view is not None:
                yield view

    def papel(self, view):
        """O campo do ``CrudDoLegado`` em que a view entra, ou ``None`` quando a conversão
        não a lê. Vale o lugar da classe de CRUD em que a view está. A view que não está
        em lugar nenhum (a do ``get_urls`` próprio, que não refaz a classe de CRUD) fica
        com a tela da view base do legado de que herda."""
        lugares = {**CrudDoLegado.PAPEIS, **dict.fromkeys(CrudDoLegado.SEM_PAPEL)}
        for lugar, papel in lugares.items():
            if getattr(view.crud, lugar, None) is view:
                return papel
        for papel, base in self.BASES:
            if issubclass(view, base):
                return papel
        return None

    @staticmethod
    def e_model(model):
        return inspect.isclass(model) and issubclass(model, models.Model)

    @staticmethod
    def declarado(crud):
        """A classe de CRUD como foi declarada: o ``Crud.get_urls`` dá às views uma
        subclasse dela, com ``__type__ = False``, nova a cada chamada."""
        for classe in crud.__mro__:
            if vars(classe).get("__type__") is not False:
                return classe
        return crud

    @staticmethod
    def papeis(achado):
        return {papel: getattr(achado, papel) for papel in CrudDoLegado.PAPEIS.values()}

    @staticmethod
    def preferencia(model, achado):
        """Menor primeiro: o CRUD declarado no app do model e, depois, o de mais views."""
        do_app = achado.crud.__module__.startswith(f"{model._meta.app_config.name}.")
        return (not do_app, -len(achado.views()))


class TemplatesDoProjeto:
    """Adapter: diz se o carregador de templates do Django acha um nome, como a view o
    acharia ao responder. O template que existe e não compila conta como achado."""

    def __init__(self, carregador=loader):
        self.carregador = carregador

    def existe(self, nome):
        try:
            self.carregador.get_template(nome)
        except TemplateDoesNotExist:
            return False
        except Exception:
            # o arquivo existe: o erro é do conteúdo dele
            return True
        return True


@dataclass(frozen=True)
class Declaracao:
    """Value Object: um atributo como a view do legado o declara. ``declarada`` diz se há
    declaração; ``dinamica``, se ela é uma propriedade que só se calcula com a requisição ou
    com o registro; ``onde`` é a classe que a declara."""

    valor: object = None
    declarada: bool = False
    dinamica: bool = False
    onde: str = ""


class ViewDoLegado:
    """Adapter: o que a conversão precisa saber de uma view do CRUD do legado, lido da
    classe da view, sem requisição.

    O ``layout_key`` e o ``list_field_names`` são propriedades do ``CrispyLayoutFormMixin``
    que devolvem o que outra classe da view declara, ou o padrão. Aqui a declaração é
    procurada na ordem em que o Python e o mixin a acham: as classes da view antes do
    mixin; o ``list_field_names`` do CRUD; e as classes depois do mixin. A declaração que é
    propriedade é calculada numa instância sem requisição, e a que falha fica como dinâmica.

    As colaboradoras: o ``mixin`` do layout e os ``templates`` (``TemplatesDoProjeto``), que
    dizem se o carregador de templates acha um nome.
    """

    HOOK = "hook_"
    PASTA_DOS_TEMPLATES_DO_CRUD = "crud/"
    MODELO_DO_NOME_DA_CONVENCAO = "{app_label}/{model_name}{sufixo}.html"

    def __init__(self, view, mixin=CrispyLayoutFormMixin, templates=None):
        self.view = view
        self.mixin = mixin
        self.templates = templates or TemplatesDoProjeto()

    def layout_key(self):
        return self.declaracao("layout_key")

    def list_field_names(self):
        return self.declaracao("list_field_names", tambem_no_crud=True)

    def declaracao(self, atributo, tambem_no_crud=False):
        for classe in self.view.__mro__:
            if classe is self.mixin:
                crud = getattr(self.view, "crud", None)
                valor = getattr(crud, atributo, None) if tambem_no_crud else None
                if valor:
                    return Declaracao(valor, declarada=True, onde=self.lugar(crud))
            elif atributo in vars(classe):
                return self.lida(vars(classe)[atributo], classe)
        return Declaracao()

    def lida(self, valor, classe):
        onde = self.lugar(classe)
        if not isinstance(valor, property):
            return Declaracao(valor, declarada=True, onde=onde)
        try:
            valor = valor.fget(self.view.__new__(self.view))
        except Exception:
            # a propriedade lê a requisição ou o registro, que aqui não existem
            return Declaracao(declarada=True, dinamica=True, onde=onde)
        return Declaracao(valor, declarada=True, onde=onde)

    def hooks(self):
        """Os nomes dos métodos ``hook_*`` da view, em ordem."""
        return tuple(sorted(n for n in dir(self.view) if n.startswith(self.HOOK)))

    def tem_hook(self, nome):
        return hasattr(self.view, f"{self.HOOK}{nome}")

    def template_proprio(self):
        """O template da tela, quando não é um dos templates do CRUD do legado: o
        declarado ou, sem ele, o achado pelos nomes que a view dá."""
        return self.template_declarado() or self.template_achado()

    def template_declarado(self):
        """O ``template_name`` da view, quando não é um dos templates do CRUD do legado."""
        nome = getattr(self.view, "template_name", None)
        if not isinstance(nome, str) or not nome:
            return ""
        return "" if self.do_crud(nome) else nome

    def template_achado(self):
        """O template que a tela usa sem ``template_name``, quando não é um dos templates do
        CRUD do legado: o primeiro dos nomes que a view dá que o carregador de templates
        acha. O legado tenta o nome da convenção do Django (``<app>/<model>_list.html``,
        ``_detail.html``, ``_form.html``, ``_filter.html``) antes do ``crud/<tela>.html``
        (``CrudBaseMixin.get_template_names``)."""
        for nome in self.nomes_de_template():
            if self.templates.existe(nome):
                return "" if self.do_crud(nome) else nome
        return ""

    def nomes_de_template(self):
        """Os nomes que a view dá ao carregador de templates, na ordem em que ele os tenta,
        pedidos a uma instância sem requisição, sem registro e com a lista vazia do model.
        A view que não responde assim fica com o nome da convenção do Django."""
        model = getattr(self.view, "model", None)
        if not (inspect.isclass(model) and issubclass(model, models.Model)):
            return []
        try:
            instancia = self.view.__new__(self.view)
            instancia.object = None
            instancia.object_list = model._default_manager.none()
            return [nome for nome in instancia.get_template_names() if nome]
        except Exception:
            # o get_template_names lê a requisição ou o registro, que aqui não existem
            return [self.nome_da_convencao(model)]

    def nome_da_convencao(self, model):
        return self.MODELO_DO_NOME_DA_CONVENCAO.format(
            app_label=model._meta.app_label,
            model_name=model._meta.model_name,
            sufixo=getattr(self.view, "template_name_suffix", ""),
        )

    def do_crud(self, nome):
        return nome.startswith(self.PASTA_DOS_TEMPLATES_DO_CRUD)

    def filterset(self):
        return getattr(self.view, "filterset_class", None)

    def form(self):
        return getattr(self.view, "form_class", None)

    def form_de_busca(self):
        return getattr(self.view, "form_search_class", None)

    @staticmethod
    def lugar(classe):
        return f"{classe.__module__}.{classe.__qualname__}"
