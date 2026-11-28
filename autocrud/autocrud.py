"""Gerador de CRUD por model, irmão do ``autoapi``.

Cada peça tem um papel, nomeado pelo padrão de projeto que ela segue:

- ``AutoCrudConstructor`` (Registry): guarda o CRUD montado de cada model e entrega
  as rotas de um app.
- ``CrudType``: a declaração do CRUD e, depois de montada para um model, o contêiner
  das cinco views aninhadas.
- ``CrudBuilder`` (Builder): monta o CRUD de um model a partir de uma declaração e
  estende um CRUD montado com a classe de ``customize_crud``.
- ``ViewDeclarations`` (Strategy): o form e o filterset que uma view declara, como numa
  view do Django (``form_class`` ou ``fields``, ``filterset_class`` ou
  ``filterset_fields``).
- ``FormFactory`` e ``FilterSetFactory`` (Strategy): derivam, da classe achada pelo
  ``ConfiguredClassResolver`` do ``autobase``, a classe do model com o ``Meta``
  completo, com os campos e os filtros tirados do layout da view.
- ``CrudBaseMixin`` (Template Method): o que as views leem do contêiner e do serviço do
  model na hora da requisição.
- ``ServicoFormMixin`` e ``ServicoFilterSetMixin`` (Template Method): ligam qualquer form
  e qualquer filterset do CRUD ao serviço do model.
- ``LayoutFormMixin`` e ``LayoutFilterSetMixin`` (Template Method): dão ao form e ao
  filterset o diagrama da view, restrito aos campos que eles têm.
- ``customize_crud`` (Decorator): estende o CRUD registrado de um model.

O layout de cada tela vem dos arquivos version 3 (``autocrud.layouts``,
docs/specs/crud/layout.md). As regras de negócio ficam no serviço do model, que segue o
contrato do ``autobase`` (docs/specs/servico/contrato.md). O pacote é genérico: não importa
nada de ``sapl`` nem de ``cmj``.
"""

import django_filters
from django import forms
from django.apps import apps
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.mixins import PermissionRequiredMixin
from django.core.exceptions import (
    ImproperlyConfigured,
    PermissionDenied,
    ValidationError,
)
from django.db.models.base import ModelBase
from django.http import HttpResponseRedirect
from django.urls import include, re_path, reverse
from django.views.generic import CreateView, DeleteView, DetailView, UpdateView
from django_filters.filters import QuerySetRequestMixin
from django_filters.views import FilterView

from autobase.resolvers import ConfiguredClassResolver
from autobase.services import ResolvedorDeServico
from autocrud.layouts import Diagram, LayoutSource
from autocrud.model_fields import FilterNames, ModelFields
from autocrud.values import FieldBinder, TablePresenter, ValueBinder, ValuePresenter
from autocrud.widgets import InputClasses, NativeInputs

ACTION_LIST, ACTION_DETAIL, ACTION_CREATE, ACTION_UPDATE, ACTION_DELETE = (
    "list",
    "detail",
    "create",
    "update",
    "delete",
)

# Radicais de permissão: terminados em "_", viram <app_label><radical><model_name>
RP_LIST, RP_DETAIL, RP_ADD, RP_CHANGE, RP_DELETE = (
    ".list_",
    ".detail_",
    ".add_",
    ".change_",
    ".delete_",
)

# Marca o atributo que a classe de customização não declara (None é declaração válida)
MISSING = object()


class ServicoFormMixin:
    """Liga qualquer form do CRUD ao serviço do model (Template Method; SRV-CTR-017).

    Recebe da view o usuário e o serviço. As escolhas dos campos de relação vêm do
    ``opcoes`` do serviço, e um valor fora delas é recusado pelo próprio campo
    (SRV-CTR-023). O ``validar`` roda no ``_post_clean``, quando o Django já montou a
    instância com os dados, só se os campos estiverem válidos (o serviço vê dados
    coerentes) e só quando o serviço tem ``validar`` próprio. A recusa vai para os
    campos (SRV-CTR-025).
    """

    def __init__(self, *args, usuario=None, servico=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.usuario = usuario
        self.servico = servico or ResolvedorDeServico.from_settings().servico(
            self._meta.model
        )
        self.restringir_opcoes()

    def restringir_opcoes(self):
        for nome, campo in self.fields.items():
            if getattr(campo, "queryset", None) is not None:
                campo.queryset = self.servico.opcoes(self.usuario, nome, campo.queryset)

    def relacoes(self):
        """``{campo_m2m: [objetos]}`` com os dados limpos do form."""
        return {
            campo.name: self.cleaned_data[campo.name]
            for campo in self._meta.model._meta.many_to_many
            if campo.name in self.cleaned_data
        }

    def _post_clean(self):
        super()._post_clean()
        if self.errors or not self.servico.sobrescreve("validar"):
            return
        try:
            self.servico.validar(
                self.usuario,
                self.instance,
                self.relacoes(),
                self.instance._state.adding,
            )
        except ValidationError as erro:
            self.adicionar_erros(erro)

    def adicionar_erros(self, erro):
        """Erro de um campo que o form não tem vai para os erros gerais do form."""
        if not hasattr(erro, "error_dict"):
            self.add_error(None, erro)
            return
        for campo, erros in erro.error_dict.items():
            self.add_error(campo if campo in self.fields else None, erros)


class LayoutFormMixin:
    """Dá ao form o diagrama da view (Template Method; CRUD-LAY-012 e 013).

    O diagrama vem do layout (``crud_layout``, posto pela ``FormFactory``), restrito aos
    campos visíveis que o form tem, e os campos que ele não cita entram no fim. O form que
    define o próprio ``layout``, na classe ou no ``__init__``, fica com ele, como o
    ``layout_key = None`` do legado. Por isso esta classe não declara ``layout``.
    """

    crud_layout = None
    crud_input_classes = InputClasses()

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.crud_input_classes.apply(self.fields)
        if getattr(self, "layout", None) is None:
            self.layout = (self.crud_layout or Diagram()).adjusted_to(
                [campo.name for campo in self.visible_fields()]
            )

    @property
    def bound_layout(self):
        """O diagrama com o campo do form em cada célula, para o template."""
        return self.layout.with_cells(FieldBinder(self))


class ServicoFilterSetMixin:
    """Liga qualquer filterset do CRUD ao serviço do model (Template Method;
    CRUD-LAY-022): as escolhas de todo filtro de relação vêm do ``opcoes`` do serviço,
    com o usuário da requisição, como nos forms (SRV-CTR-023)."""

    def __init__(self, *args, servico=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.servico = servico or ResolvedorDeServico.from_settings().servico(
            self._meta.model
        )
        self.restringir_opcoes()

    def restringir_opcoes(self):
        usuario = getattr(self.request, "user", None)
        for filtro in self.filters.values():
            if isinstance(filtro, QuerySetRequestMixin) and filtro.queryset is not None:
                filtro.queryset = self.servico.opcoes(
                    usuario, filtro.field_name, filtro.get_queryset(self.request)
                )


class LayoutFilterSetMixin:
    """Dá ao filterset o diagrama da busca, restrito aos filtros que o form dele tem
    (Template Method; CRUD-LAY-016). Vem antes do ``ServicoFilterSetMixin`` na herança:
    o form é montado depois de as escolhas estarem restritas. O filterset que define o
    próprio ``layout`` fica com ele."""

    crud_layout = None
    crud_input_classes = InputClasses()

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.crud_input_classes.apply(self.form.fields)
        if getattr(self, "layout", None) is None:
            self.layout = (self.crud_layout or Diagram()).adjusted_to(
                [campo.name for campo in self.form.visible_fields()]
            )

    @property
    def bound_layout(self):
        """O diagrama da busca com o campo do form do filterset em cada célula."""
        return self.layout.with_cells(FieldBinder(self.form))


class CrudActions:
    """Strategy: as ações que o usuário pode fazer, pelas mesmas regras que protegem as
    views (CRUD-TEL-030): a view existe, o usuário tem a permissão dela (ou a ação é
    pública) e o ``pode`` do serviço permite, com o registro quando a ação é sobre um.
    Sem o registro, numa ação sobre registro, vale só a permissão do model: é o caso do
    link de cada linha da tabela, que a view do detalhe confere de novo.

    Esconder o botão não protege nada: cada view confere o acesso por conta própria.
    """

    def __init__(self, crud, user, url_for):
        self.crud = crud
        self.user = user
        self.url_for = url_for

    def allowed(self, action, obj=None):
        if not self.crud.has_view(action):
            return False
        view = self.crud.get_view(action)
        public = set(self.crud.public)
        perms = tuple(
            self.crud.permission(radical)
            for radical in view.permission_required
            if radical not in public
        )
        if not self.user.has_perms(perms):
            return False
        if view.acts_on_object and obj is None:
            return True
        target = obj if view.acts_on_object else None
        return bool(self.crud.get_servico().pode(self.user, action, target))

    def url(self, action, obj=None):
        if not self.allowed(action, obj):
            return ""
        if self.crud.get_view(action).acts_on_object:
            return self.url_for(action, pk=obj.pk) if obj is not None else ""
        return self.url_for(action)

    def urls(self, obj=None):
        """``{ação: endereço}``, com endereço vazio para a ação que o usuário não pode."""
        return {action: self.url(action, obj) for action, _attr in self.crud.VIEWS}

    def row_url(self, obj):
        """Endereço do detalhe de uma linha da tabela, pela permissão do model."""
        if not self.allowed(ACTION_DETAIL):
            return ""
        return self.url_for(ACTION_DETAIL, pk=obj.pk)


class CrudBaseMixin(PermissionRequiredMixin):
    """Base das views do CRUD (Template Method).

    O que pertence ao contêiner (``public``, ``help_topic``, forms, filterset, layout) é lido
    de ``self.crud`` na hora da requisição, e não copiado para a view na montagem:
    assim uma customização do contêiner vale sem montar as views de novo.

    A permissão é fechada por padrão: cada view declara em ``permission_required`` os
    radicais ``RP_*`` da sua ação, e só o que o contêiner declara em ``public`` sai da
    conferência. Depois dela, o ``pode`` do serviço só restringe: pela ação, nas views
    sem registro, e pelo registro, nas demais (SRV-CTR-007 e 022). Os registros que a
    view alcança são os ``visiveis`` do serviço (SRV-CTR-020 e 021). O serviço recebe
    sempre o usuário da requisição (SRV-CTR-024).
    """

    crud = None
    action = None
    permission_required = ()
    url_regex = None
    # a ação é sobre um registro: o pode é perguntado com ele, no get_object
    acts_on_object = False

    @classmethod
    def url_name(cls, suffix):
        return f"{cls.model._meta.model_name}_{suffix}"

    @classmethod
    def get_url_regex(cls):
        """Ponto de customização da rota: um regex, ou uma tupla de pares
        ``(regex, sufixo)`` para mais de uma rota, como no Crud do legado."""
        return cls.url_regex

    @classmethod
    def get_url_regexes(cls):
        regex = cls.get_url_regex()
        if not regex:
            return ()
        if isinstance(regex, str):
            return ((regex, ""),)
        return tuple(regex)

    @property
    def servico(self):
        return self.crud.get_servico()

    def get_permission_required(self):
        public = set(self.crud.public)
        return tuple(
            self.crud.permission(radical)
            for radical in self.permission_required
            if radical not in public
        )

    def has_permission(self):
        if not super().has_permission():
            return False
        return self.acts_on_object or self.servico.pode(self.request.user, self.action)

    def get_queryset(self):
        return self.servico.visiveis(self.request.user, super().get_queryset())

    def get_object(self, queryset=None):
        obj = super().get_object(queryset)
        if not self.servico.pode(self.request.user, self.action, obj):
            raise PermissionDenied
        return obj

    def get_crud_url(self, action, **kwargs):
        """URL de outra ação do mesmo CRUD, no namespace em que a requisição chegou."""
        match = self.request.resolver_match
        namespace = match.namespace if match else ""
        name = self.url_name(action)
        return reverse(f"{namespace}:{name}" if namespace else name, kwargs=kwargs)

    def get_template_names(self):
        """O ``template_name`` declarado na view vence, como no Django (CRUD-GER-010).
        Sem ele, só os nomes do CRUD gerado (CRUD-TEL-005): os padrão das views genéricas
        do Django colidem com templates do legado."""
        if self.template_name:
            return [self.template_name]
        meta = self.model._meta
        base = self.crud.template_dir
        return [
            f"{base}/{meta.app_label}/{meta.model_name}/{self.action}.html",
            f"{base}/{self.action}.html",
        ]

    def get_actions(self):
        return CrudActions(self.crud, self.request.user, self.get_crud_url)

    def get_context_data(self, **kwargs):
        actions = self.get_actions()
        kwargs.setdefault("crud", self.crud)
        kwargs.setdefault("help_topic", self.crud.help_topic)
        kwargs.setdefault("verbose_name", self.model._meta.verbose_name)
        kwargs.setdefault("verbose_name_plural", self.model._meta.verbose_name_plural)
        kwargs.setdefault("actions", actions)
        kwargs.setdefault("urls", actions.urls(getattr(self, "object", None)))
        return super().get_context_data(**kwargs)


class CrudFormViewMixin:
    """Criação e alteração: o form é o da ação, montado pelo contêiner do diagrama da
    view (CRUD-LAY-011), e recebe o usuário e o serviço (SRV-CTR-017); a gravação é a do
    serviço (SRV-CTR-011), e o sucesso leva ao detalhe, ou à lista quando o CRUD não tem
    detalhe."""

    def get_form_class(self):
        return self.crud.get_form_class(self.action)

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs.update(usuario=self.request.user, servico=self.servico)
        return kwargs

    success_message = "Registro salvo."

    def form_valid(self, form):
        criando = form.instance._state.adding
        try:
            self.object = self.servico.salvar(
                self.request.user, form.instance, form.relacoes(), criando
            )
        except ValidationError as erro:
            # recusa tardia, na gravação: aparece como a do validar
            form.adicionar_erros(erro)
            return self.form_invalid(form)
        messages.success(self.request, self.success_message)
        return HttpResponseRedirect(self.get_success_url())

    def get_success_url(self):
        """O ``success_url`` declarado na view vence, com os campos do registro, como no
        Django (CRUD-GER-011)."""
        if self.success_url:
            return self.success_url.format(**self.object.__dict__)
        if self.crud.has_view(ACTION_DETAIL):
            return self.get_crud_url(ACTION_DETAIL, pk=self.object.pk)
        return self.get_crud_url(ACTION_LIST)


class CrudListView(CrudBaseMixin, FilterView):
    """Listagem sobre o ``FilterView`` do django-filter (CRUD-LAY-014): o filterset do
    contêiner, com os dados da query string, sobre os registros visíveis; com filtro
    inválido, a lista sai vazia. O filterset vai ao contexto como ``filter``, e a tabela
    do layout como ``table`` (CRUD-LAY-017)."""

    action = ACTION_LIST
    permission_required = (RP_LIST,)
    url_regex = r"^$"
    # nunca mais que uma página, nem com parâmetro na query string (CRUD-TEL-011 e 044)
    paginate_by = 20
    # sem o ALL_FIELDS do django-filter: só o declarado na view conta (CRUD-GER-009)
    filterset_fields = None

    def get_filterset_class(self):
        return self.crud.filterset_class

    def get_filterset_kwargs(self, filterset_class):
        kwargs = super().get_filterset_kwargs(filterset_class)
        kwargs["servico"] = self.servico
        return kwargs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        table = self.crud.layout.listing.table
        presenter = TablePresenter(self.crud.presenter(), table)
        context.setdefault("table", table)
        context.setdefault("table_headers", presenter.headers(self.model))
        context.setdefault(
            "table_rows",
            presenter.rows(context["object_list"], context["actions"].row_url),
        )
        if context.get("is_paginated"):
            page = context["page_obj"]
            context.setdefault(
                "page_range",
                list(page.paginator.get_elided_page_range(page.number)),
            )
        return context


class CrudDetailView(CrudBaseMixin, DetailView):
    """O detalhe leva ao contexto o diagrama dele, como ``layout`` (CRUD-LAY-010)."""

    action = ACTION_DETAIL
    permission_required = (RP_DETAIL,)
    url_regex = r"^(?P<pk>\d+)/$"
    acts_on_object = True

    def get_context_data(self, **kwargs):
        layout = self.crud.layout.detail
        kwargs.setdefault("layout", layout)
        kwargs.setdefault(
            "detail_values",
            layout.with_cells(ValueBinder(self.crud.presenter(), self.object)),
        )
        return super().get_context_data(**kwargs)


class CrudCreateView(CrudFormViewMixin, CrudBaseMixin, CreateView):
    action = ACTION_CREATE
    permission_required = (RP_ADD,)
    url_regex = r"^novo/$"

    def get_initial(self):
        return {**super().get_initial(), **self.servico.iniciais(self.request.user)}


class CrudUpdateView(CrudFormViewMixin, CrudBaseMixin, UpdateView):
    action = ACTION_UPDATE
    permission_required = (RP_CHANGE,)
    url_regex = r"^(?P<pk>\d+)/editar/$"
    acts_on_object = True

    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)


class CrudDeleteView(CrudBaseMixin, DeleteView):
    action = ACTION_DELETE
    permission_required = (RP_DELETE,)
    url_regex = r"^(?P<pk>\d+)/apagar/$"
    acts_on_object = True
    success_message = "Registro excluído."

    def get_success_url(self):
        if self.success_url:
            return self.success_url.format(**self.object.__dict__)
        return self.get_crud_url(ACTION_LIST)

    def get_context_data(self, **kwargs):
        layout = self.crud.layout.detail
        kwargs.setdefault(
            "detail_values",
            layout.with_cells(ValueBinder(self.crud.presenter(), self.object)),
        )
        return super().get_context_data(**kwargs)

    def form_valid(self, form):
        success_url = self.get_success_url()
        try:
            self.servico.excluir(self.request.user, self.object)
        except ValidationError as erro:
            form.add_error(None, erro.messages)
            return self.form_invalid(form)
        messages.success(self.request, self.success_message)
        return HttpResponseRedirect(success_url)


class CrudType:
    """Declaração do CRUD e, depois de montada para um model, o contêiner das views.

    As cinco views ficam aninhadas. ``None`` no lugar de uma view tira a ação do CRUD.
    ``BaseMixin`` entra em todas as views que ainda não o herdam.

    Na declaração, ``form_class`` e ``filterset_class`` são as bases. No contêiner
    montado, ``layout`` é o layout do model (``autocrud.layouts.ModelLayout``),
    ``form_classes`` tem o form de cada ação de form, montado do diagrama dela, e
    ``filterset_class`` é o filterset montado da busca.
    """

    model = None
    builder = None
    help_topic = ""
    public = ()
    # trecho de regex da rota do model; sem ele, vale o model_name
    url_prefix = None
    template_dir = "autocrud"
    form_class = None
    filterset_class = None
    layout = None
    form_classes = None

    BaseMixin = CrudBaseMixin
    ListView = CrudListView
    CreateView = CrudCreateView
    DetailView = CrudDetailView
    UpdateView = CrudUpdateView
    DeleteView = CrudDeleteView

    # ordem das rotas: "novo" antes do detalhe, como no legado
    VIEWS = (
        (ACTION_LIST, "ListView"),
        (ACTION_CREATE, "CreateView"),
        (ACTION_DETAIL, "DetailView"),
        (ACTION_UPDATE, "UpdateView"),
        (ACTION_DELETE, "DeleteView"),
    )

    @classmethod
    def build_for(cls, model):
        """Monta esta declaração para ``model`` com a configuração padrão, fora do
        registro."""
        return CrudBuilder.from_settings(crud_type=cls).build(model)

    @classmethod
    def get_servico(cls):
        """Serviço do model, ou o serviço nulo se o model não adere ao contrato."""
        return cls.builder.servicos.servico(cls.model)

    @classmethod
    def permission(cls, radical):
        if radical.endswith("_"):
            meta = cls.model._meta
            return f"{meta.app_label}{radical}{meta.model_name}"
        return radical

    @classmethod
    def get_form_class(cls, action):
        return cls.form_classes[action]

    @classmethod
    def presenter(cls):
        """Valores das células, com as funções de exibição deste contêiner."""
        return ValuePresenter(cls())

    @classmethod
    def check_display_functions(cls):
        """Toda função de exibição citada no detalhe e na tabela tem o método
        ``exibir_<funcao>`` no contêiner (CRUD-TEL-022). Roda ao montar as rotas, depois
        das customizações."""
        if cls.layout is None:
            return
        cells = [*cls.layout.detail.cells(), *cls.layout.listing.table.cells()]
        missing = sorted(
            {
                cell.display
                for cell in cells
                if cell.display and not hasattr(cls, f"exibir_{cell.display}")
            }
        )
        if missing:
            nomes = ", ".join(f"exibir_{nome}" for nome in missing)
            raise ImproperlyConfigured(
                f"autocrud: o CRUD de {cls.model._meta.label} cita no layout "
                f"funções de exibição que o contêiner não tem: {nomes}"
            )

    @classmethod
    def get_view(cls, action):
        return getattr(cls, dict(cls.VIEWS)[action])

    @classmethod
    def has_view(cls, action):
        return cls.get_view(action) is not None

    @classmethod
    def get_url_prefix(cls):
        return cls.url_prefix or cls.model._meta.model_name

    @classmethod
    def get_urls(cls):
        """Rotas das views deste contêiner, lidas na hora da chamada: uma customização
        feita depois da montagem aparece aqui."""
        cls.check_display_functions()
        urls = []
        for action, attr in cls.VIEWS:
            view = getattr(cls, attr)
            if view is None:
                continue
            for regex, suffix in view.get_url_regexes():
                name = view.url_name(f"{action}_{suffix}" if suffix else action)
                urls.append(re_path(regex, view.as_view(), name=name))
        return urls


class ModelClassFactory:
    """Strategy: deriva da classe base (a declarada, ou a que o
    ``ConfiguredClassResolver`` achar) a classe do model, com o ``Meta`` completo: o
    model, se faltar, e os campos tirados do diagrama da view, se a base não declarar
    ``fields`` nem ``exclude``. Os ``fields`` informados, os que a view declara, vencem os
    da base, como no ``modelform_factory`` do Django. O diagrama vai junto, em
    ``crud_layout``, e os mixins de ``bases`` entram na frente da base que ainda não os
    herda."""

    mixins = ()

    def __init__(self, resolver, input_classes=None):
        self.resolver = resolver
        self.input_classes = input_classes or InputClasses()

    def build(self, model, base=None, layout=None, fields=None):
        layout = layout or Diagram()
        base = base or self.resolver.resolve(model)
        self.resolver.check_declared_model(base, model, self.resolver.origem)
        meta_base = getattr(base, "Meta", object)
        meta = type(
            "Meta", (meta_base,), self.meta_attrs(model, meta_base, layout, fields)
        )
        name = f"{model._meta.object_name}{self.resolver.suffix}"
        # a classe nasce aqui, e não no módulo da base
        attrs = {
            "Meta": meta,
            "crud_layout": layout,
            "crud_input_classes": self.input_classes,
            "__module__": __name__,
            "__qualname__": name,
        }
        return type(name, self.bases(base), attrs)

    def bases(self, base):
        return (*(m for m in self.mixins if not issubclass(base, m)), base)

    def meta_attrs(self, model, meta_base, layout, fields=None):
        attrs = {}
        if getattr(meta_base, "model", None) is None:
            attrs["model"] = model
        if fields is not None:
            attrs["fields"] = fields
        elif not hasattr(meta_base, "fields") and not hasattr(meta_base, "exclude"):
            attrs["fields"] = self.default_fields(model, layout)
        return attrs

    def default_fields(self, model, layout):
        raise NotImplementedError


class FormFactory(ModelClassFactory):
    """Form padrão: os nomes do diagrama que são campos editáveis do model, na ordem do
    diagrama; os demais (relações reversas, caminhos, funções de exibição) ficam fora
    (CRUD-LAY-011). O form, seja qual for a base, leva o mixin do contrato (SRV-CTR-017)
    e o do layout."""

    mixins = (ServicoFormMixin, LayoutFormMixin)

    def __init__(self, resolver, fields=None, inputs=None, input_classes=None):
        super().__init__(resolver, input_classes)
        self.fields = fields or ModelFields()
        self.inputs = inputs or NativeInputs()

    def default_fields(self, model, layout):
        editable = set(self.fields.editable(model))
        return [name for name in dict.fromkeys(layout.names()) if name in editable]

    def meta_attrs(self, model, meta_base, layout, fields=None):
        """No form padrão, data e hora com o tipo nativo do HTML (CRUD-TEL-017); o widget
        que a base declara vence."""
        attrs = super().meta_attrs(model, meta_base, layout, fields)
        if "fields" in attrs:
            names = attrs["fields"]
            if names == forms.ALL_FIELDS:
                names = self.fields.editable(model)
            attrs["widgets"] = {
                **self.inputs.widgets(model, names),
                **getattr(meta_base, "widgets", {}),
            }
        return attrs


class FilterSetFactory(ModelClassFactory):
    """Filterset padrão: um filtro para cada nome da busca no formato do django-filter,
    ``campo`` ou ``campo__lookup`` (CRUD-LAY-015). O diagrama da busca vem antes do
    contrato na herança (``LayoutFilterSetMixin``)."""

    mixins = (LayoutFilterSetMixin, ServicoFilterSetMixin)

    def __init__(self, resolver, filter_names=None, inputs=None, input_classes=None):
        super().__init__(resolver, input_classes)
        self.filter_names = filter_names or FilterNames()
        self.inputs = inputs or NativeInputs()

    def default_fields(self, model, layout):
        return self.filter_names.fields_for(model, layout.names())

    def meta_attrs(self, model, meta_base, layout, fields=None):
        """Nos filtros gerados, data e hora com o tipo nativo do HTML (CRUD-TEL-017)."""
        attrs = super().meta_attrs(model, meta_base, layout, fields)
        if "fields" in attrs:
            attrs["filter_overrides"] = {
                **self.inputs.filter_overrides(),
                **getattr(meta_base, "filter_overrides", {}),
            }
        return attrs


class ViewDeclarations:
    """Strategy: a classe e os campos que uma view do CRUD declara para o form ou para o
    filterset dela, como numa view do Django (CRUD-GER-008 e 009): ``form_class`` ou
    ``fields`` na criação e na alteração, ``filterset_class`` ou ``filterset_fields`` na
    listagem. Vale o que a view tiver na cadeia dela, então a declaração de uma
    customização acumulada continua valendo. Declarar os dois do par interrompe a
    montagem, como o Django recusa ``form_class`` com ``fields``."""

    def __init__(self, class_attr, fields_attr):
        self.class_attr = class_attr
        self.fields_attr = fields_attr

    def of(self, crud, view):
        """``(classe, campos)`` declarados pela view; ``None`` no que ela não declara."""
        if view is None:
            return None, None
        klass = getattr(view, self.class_attr, None)
        fields = getattr(view, self.fields_attr, None)
        if klass is not None and fields is not None:
            raise ImproperlyConfigured(
                f"autocrud: a {view.__name__} do CRUD de {crud.model._meta.label} "
                f"declara {self.class_attr} e {self.fields_attr}; declare só um."
            )
        return klass, fields

    def declares(self, crud, view):
        return self.of(crud, view) != (None, None)


class CrudBuilder:
    """Builder: monta o CRUD de um model a partir de uma declaração (``build``) e
    estende um CRUD montado com a classe de ``customize_crud`` (``extend``).

    Nenhuma classe que já esteja no registro é alterada: toda montagem e toda extensão
    criam classes novas, e as views apontam para o contêiner a que pertencem.

    Recebe as colaboradoras prontas: a declaração padrão, as fábricas de form e de
    filterset, o resolvedor de serviço e a fonte dos layouts, que lê cada arquivo uma vez
    por montagem (CRUD-LAY-003). O form de cada ação e o filterset saem das views já
    montadas: o que a view declara vence o que o contêiner declara (CRUD-GER-008 e 009).
    """

    FORM_ACTIONS = (ACTION_CREATE, ACTION_UPDATE)

    def __init__(
        self,
        crud_type,
        form_factory,
        filterset_factory,
        servicos,
        layouts,
        form_declarations=None,
        filterset_declarations=None,
    ):
        self.crud_type = crud_type
        self.form_factory = form_factory
        self.filterset_factory = filterset_factory
        self.servicos = servicos
        self.layouts = layouts
        self.form_declarations = form_declarations or ViewDeclarations(
            "form_class", "fields"
        )
        self.filterset_declarations = filterset_declarations or ViewDeclarations(
            "filterset_class", "filterset_fields"
        )

    @classmethod
    def from_settings(
        cls,
        crud_type=None,
        form_module=None,
        filter_module=None,
        form_mixin=None,
        filterset_mixin=None,
    ):
        """Builder com a configuração de ``settings.AUTOCRUD``; cada argumento
        informado substitui a entrada correspondente."""
        config = getattr(settings, "AUTOCRUD", None) or {}
        form_resolver = ConfiguredClassResolver(
            "Form",
            modules=form_module or config.get("DEFAULT_FORM_MODULE"),
            default=form_mixin or config.get("GLOBAL_FORM_MIXIN") or forms.ModelForm,
            origem="autocrud",
        )
        filterset_resolver = ConfiguredClassResolver(
            "FilterSet",
            modules=filter_module or config.get("DEFAULT_FILTER_MODULE"),
            default=filterset_mixin
            or config.get("GLOBAL_FILTERSET_MIXIN")
            or django_filters.FilterSet,
            origem="autocrud",
        )
        input_classes = InputClasses(config.get("INPUT_CLASS") or "")
        return cls(
            crud_type or cls.configured_crud_type(config),
            FormFactory(form_resolver, input_classes=input_classes),
            FilterSetFactory(filterset_resolver, input_classes=input_classes),
            ResolvedorDeServico.from_settings(),
            LayoutSource.from_settings(),
        )

    @staticmethod
    def configured_crud_type(config):
        """O tipo de CRUD de ``settings.AUTOCRUD["CRUD_TYPE"]``, ou o ``CrudType``
        (CRUD-TEL-003)."""
        path = config.get("CRUD_TYPE")
        if not path:
            return CrudType
        crud_type = ConfiguredClassResolver.import_class(path)
        if not (isinstance(crud_type, type) and issubclass(crud_type, CrudType)):
            raise ImproperlyConfigured(
                f"autocrud: o tipo de CRUD {path} não herda de CrudType."
            )
        return crud_type

    def build(self, model, declaration=None):
        declaration = declaration or self.crud_type
        name = f"{model.__name__}Crud"
        crud = self.new_class(
            name,
            (declaration,),
            {"model": model, "builder": self, "layout": self.layouts.layout_for(model)},
            declaration.__module__,
        )
        for _action, attr in crud.VIEWS:
            setattr(crud, attr, self.build_view(crud, getattr(declaration, attr)))
        crud.form_classes = self.build_forms(crud)
        crud.filterset_class = self.build_filterset(crud, declaration.filterset_class)
        return crud

    def build_forms(self, crud, base=None):
        """Um form para cada ação de form, do diagrama dela (CRUD-LAY-011): o que a view
        declara (``form_class``, ou ``fields`` sobre a base padrão) ou a base do
        contêiner, ``base`` ou o ``form_class`` dele (CRUD-GER-008)."""
        container_base = crud.form_class if base is None else base
        forms_by_action = {}
        for action in self.FORM_ACTIONS:
            base, fields = self.form_declarations.of(crud, crud.get_view(action))
            if base is None and fields is None:
                base = container_base
            forms_by_action[action] = self.form_factory.build(
                crud.model, base, crud.layout.for_action(action), fields=fields
            )
        return forms_by_action

    def build_filterset(self, crud, base):
        """O filterset da busca: o que a ``ListView`` declara (``filterset_class``, ou
        ``filterset_fields`` sobre a base padrão) ou ``base``, a do contêiner
        (CRUD-GER-009)."""
        declared, fields = self.filterset_declarations.of(crud, crud.ListView)
        if declared is not None or fields is not None:
            base = declared
        return self.filterset_factory.build(
            crud.model, base, crud.layout.listing.search, fields=fields
        )

    def build_view(self, crud, view):
        if view is None:
            return None
        bases = (view,) if issubclass(view, crud.BaseMixin) else (crud.BaseMixin, view)
        return self.new_view(crud, view.__name__, bases)

    def extend(self, built, declared):
        """CRUD novo com a classe ``declared`` sobre o CRUD ``built``: o contêiner herda
        dos dois, e cada view declarada é combinada com a view montada correspondente,
        com o que foi declarado na frente."""
        crud = self.new_class(
            built.__name__, (declared, built), {}, declared.__module__
        )

        for _action, attr in crud.VIEWS:
            view = self.extend_view(
                crud, getattr(built, attr), self.declared_attr(declared, built, attr)
            )
            setattr(crud, attr, view)

        # form e filterset saem das views já estendidas: a declaração da view vence a do
        # contêiner, inclusive a de uma customização anterior (CRUD-GER-008 e 009)
        own_form = self.declared_attr(declared, built, "form_class")
        if own_form is not MISSING or any(
            self.form_declarations.declares(crud, crud.get_view(action))
            for action in self.FORM_ACTIONS
        ):
            crud.form_classes = self.build_forms(crud)
        own_filterset = self.declared_attr(declared, built, "filterset_class")
        if own_filterset is not MISSING or self.filterset_declarations.declares(
            crud, crud.ListView
        ):
            base = own_filterset if own_filterset is not MISSING else None
            crud.filterset_class = self.build_filterset(crud, base)

        # gancho opcional, como o build do @customize do autoapi
        if self.declared_attr(declared, built, "build") is not MISSING:
            crud = crud.build()
        return crud

    def extend_view(self, crud, built_view, declared_view):
        if declared_view is None:
            return None
        if declared_view is MISSING:
            if built_view is None:
                return None
            declared_view = None

        bases = [declared_view] if declared_view else []
        if built_view and not (declared_view and issubclass(declared_view, built_view)):
            bases.append(built_view)

        # um BaseMixin novo, ou uma view declarada sem view montada, precisa da base do
        # CRUD; ela vem antes da view genérica, para a permissão ser conferida primeiro
        if not any(issubclass(base, crud.BaseMixin) for base in bases):
            position = bases.index(built_view) if built_view in bases else 0
            bases.insert(position, crud.BaseMixin)

        name = (built_view or declared_view).__name__
        return self.new_view(crud, name, tuple(bases))

    def new_view(self, crud, name, bases):
        return self.new_class(
            name,
            bases,
            {"model": crud.model, "crud": crud},
            crud.__module__,
            qualname=f"{crud.__qualname__}.{name}",
        )

    @staticmethod
    def declared_attr(declared, built, name):
        """Atributo que a classe de customização declara, sem contar o que ela herda da
        cadeia do CRUD montado (o próprio ``CrudType`` incluído)."""
        for klass in declared.__mro__:
            if klass in built.__mro__:
                break
            if name in klass.__dict__:
                return klass.__dict__[name]
        return MISSING

    @staticmethod
    def new_class(name, bases, attrs, module, qualname=None):
        attrs = {**attrs, "__module__": module, "__qualname__": qualname or name}
        return type(name, bases, attrs)


class AutoCrudConstructor:
    """Registry dos CRUDs montados, por app e por model, como o
    ``ApiViewSetConstrutor``.

    O registro guarda o contêiner montado, com as views. As rotas saem dele na hora da
    chamada de ``get_urls``, então uma customização feita depois do ``build_class``
    chega às URLs.
    """

    _built_sets = {}

    @classmethod
    def build_class(
        cls,
        apps_or_models,
        FORM_MODULE=None,
        FILTER_MODULE=None,
        FORM_MIXIN=None,
        FILTERSET_MIXIN=None,
        crud_type=None,
    ):
        builder = CrudBuilder.from_settings(
            crud_type=crud_type,
            form_module=FORM_MODULE,
            filter_module=FILTER_MODULE,
            form_mixin=FORM_MIXIN,
            filterset_mixin=FILTERSET_MIXIN,
        )
        for model in cls.models_of(apps_or_models):
            cls.register(model, builder.build(model))
        return cls

    @staticmethod
    def models_of(apps_or_models):
        """Models de uma lista de ``AppConfig`` ou de models."""
        for app_or_model in apps_or_models:
            if isinstance(app_or_model, ModelBase):
                yield app_or_model
            else:
                yield from app_or_model.get_models()

    @classmethod
    def register(cls, model, crud):
        cls._built_sets.setdefault(model._meta.app_config, {})[model] = crud

    @classmethod
    def get_crud_for_model(cls, model):
        return cls._built_sets[model._meta.app_config][model]

    @classmethod
    def get_urls(cls, app_label):
        """Rotas dos CRUDs de um app, cada model sob ``<model_name>/`` (ou o
        ``url_prefix`` do contêiner). O ``urls.py`` do app as inclui sob o prefixo e no
        namespace dele."""
        app_config = apps.get_app_config(app_label)
        return [
            re_path(rf"^{crud.get_url_prefix()}/", include(crud.get_urls()))
            for crud in cls._built_sets.get(app_config, {}).values()
        ]


class customize_crud:
    """Decorator: estende o CRUD registrado do model com a classe decorada e põe o
    resultado no registro, como o ``@customize`` do ``autoapi``.

    A classe decorada pode declarar atributos do contêiner (``public``, ``help_topic``,
    ``url_prefix``, ``form_class``, ``filterset_class``, ``BaseMixin``) e views
    aninhadas (docs/specs/crud/gerador.md). Cada view declarada é uma view do Django
    combinada com a montada, na frente dela: ``class ListView: paginate_by = 7`` basta,
    e vale qualquer atributo ou método, inclusive ``form_class`` e ``fields`` na
    criação e na alteração, ``filterset_class`` e ``filterset_fields`` na listagem,
    ``template_name`` e ``success_url``. A view pode herdar, como no ``Crud`` do legado,
    da view genérica do tipo do CRUD (``class CreateView(CrudType.CreateView)``) ou da
    montada (``AutoCrudConstructor.get_crud_for_model(M).ListView``), e a classe decorada
    pode herdar do tipo do CRUD. ``ListView = None`` tira a ação. Dois ``customize_crud``
    do mesmo model se acumulam.
    """

    constructor = AutoCrudConstructor

    def __init__(self, model):
        self.model = model

    def __call__(self, declared):
        built = self.constructor.get_crud_for_model(self.model)
        crud = built.builder.extend(built, declared)
        self.constructor.register(self.model, crud)
        return crud
