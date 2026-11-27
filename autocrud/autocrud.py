"""Gerador de CRUD por model, irmão do ``autoapi``.

Cada peça tem um papel, nomeado pelo padrão de projeto que ela segue:

- ``AutoCrudConstructor`` (Registry): guarda o CRUD montado de cada model e entrega
  as rotas de um app.
- ``CrudType``: a declaração do CRUD e, depois de montada para um model, o contêiner
  das cinco views aninhadas.
- ``CrudBuilder`` (Builder): monta o CRUD de um model a partir de uma declaração e
  estende um CRUD montado com a classe de ``customize_crud``.
- ``FormFactory`` e ``FilterSetFactory`` (Strategy): derivam, da classe achada pelo
  ``ConfiguredClassResolver`` do ``autobase``, a classe do model com o ``Meta``
  completo.
- ``CrudBaseMixin`` (Template Method): o que as views leem do contêiner e do serviço do
  model na hora da requisição.
- ``ServicoFormMixin`` (Template Method): liga qualquer form do CRUD ao serviço do model.
- ``customize_crud`` (Decorator): estende o CRUD registrado de um model.

As regras de negócio ficam no serviço do model, que segue o contrato do ``autobase``
(docs/specs/servico/contrato.md). O pacote é genérico: não importa nada de ``sapl`` nem
de ``cmj``.
"""

import django_filters
from django import forms
from django.apps import apps
from django.conf import settings
from django.contrib.auth.mixins import PermissionRequiredMixin
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models.base import ModelBase
from django.http import HttpResponseRedirect
from django.urls import include, re_path, reverse
from django.views.generic import (
    CreateView,
    DeleteView,
    DetailView,
    ListView,
    UpdateView,
)

from autobase.resolvers import ConfiguredClassResolver
from autobase.services import ResolvedorDeServico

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


class CrudBaseMixin(PermissionRequiredMixin):
    """Base das views do CRUD (Template Method).

    O que pertence ao contêiner (``public``, ``help_topic``, form, filterset) é lido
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
        names = super().get_template_names()
        return [*names, f"{self.crud.template_dir}/{self.action}.html"]

    def get_context_data(self, **kwargs):
        kwargs.setdefault("crud", self.crud)
        kwargs.setdefault("help_topic", self.crud.help_topic)
        kwargs.setdefault("verbose_name", self.model._meta.verbose_name)
        kwargs.setdefault("verbose_name_plural", self.model._meta.verbose_name_plural)
        return super().get_context_data(**kwargs)


class CrudFormViewMixin:
    """Criação e alteração: o form é o do contêiner e recebe o usuário e o serviço
    (SRV-CTR-017); a gravação é a do serviço (SRV-CTR-011), e o sucesso leva ao detalhe,
    ou à lista quando o CRUD não tem detalhe."""

    def get_form_class(self):
        return self.crud.form_class

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs.update(usuario=self.request.user, servico=self.servico)
        return kwargs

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
        return HttpResponseRedirect(self.get_success_url())

    def get_success_url(self):
        if self.crud.has_view(ACTION_DETAIL):
            return self.get_crud_url(ACTION_DETAIL, pk=self.object.pk)
        return self.get_crud_url(ACTION_LIST)


class CrudListView(CrudBaseMixin, ListView):
    action = ACTION_LIST
    permission_required = (RP_LIST,)
    url_regex = r"^$"

    def get_filterset(self, queryset):
        return self.crud.filterset_class(
            self.request.GET or None, queryset=queryset, request=self.request
        )

    def get_queryset(self):
        # como o FilterView do django-filter: filtro inválido não lista nada
        self.filterset = self.get_filterset(super().get_queryset())
        if self.filterset.is_bound and not self.filterset.is_valid():
            return self.filterset.queryset.none()
        return self.filterset.qs

    def get_context_data(self, **kwargs):
        kwargs.setdefault("filterset", self.filterset)
        return super().get_context_data(**kwargs)


class CrudDetailView(CrudBaseMixin, DetailView):
    action = ACTION_DETAIL
    permission_required = (RP_DETAIL,)
    url_regex = r"^(?P<pk>\d+)$"
    acts_on_object = True


class CrudCreateView(CrudFormViewMixin, CrudBaseMixin, CreateView):
    action = ACTION_CREATE
    permission_required = (RP_ADD,)
    url_regex = r"^novo$"

    def get_initial(self):
        return {**super().get_initial(), **self.servico.iniciais(self.request.user)}


class CrudUpdateView(CrudFormViewMixin, CrudBaseMixin, UpdateView):
    action = ACTION_UPDATE
    permission_required = (RP_CHANGE,)
    url_regex = r"^(?P<pk>\d+)/editar$"
    acts_on_object = True


class CrudDeleteView(CrudBaseMixin, DeleteView):
    action = ACTION_DELETE
    permission_required = (RP_DELETE,)
    url_regex = r"^(?P<pk>\d+)/apagar$"
    acts_on_object = True

    def get_success_url(self):
        return self.get_crud_url(ACTION_LIST)

    def form_valid(self, form):
        success_url = self.get_success_url()
        try:
            self.servico.excluir(self.request.user, self.object)
        except ValidationError as erro:
            form.add_error(None, erro.messages)
            return self.form_invalid(form)
        return HttpResponseRedirect(success_url)


class CrudType:
    """Declaração do CRUD e, depois de montada para um model, o contêiner das views.

    As cinco views ficam aninhadas. ``None`` no lugar de uma view tira a ação do CRUD.
    ``BaseMixin`` entra em todas as views que ainda não o herdam.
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
    model, se faltar, e os campos padrão, se a base não declarar ``fields`` nem
    ``exclude``."""

    default_fields = None

    def __init__(self, resolver):
        self.resolver = resolver

    def build(self, model, base=None):
        base = base or self.resolver.resolve(model)
        self.resolver.check_declared_model(base, model, self.resolver.origem)
        meta_base = getattr(base, "Meta", object)
        meta = type("Meta", (meta_base,), self.meta_attrs(model, meta_base))
        name = f"{model._meta.object_name}{self.resolver.suffix}"
        # a classe nasce aqui, e não no módulo da base
        attrs = {"Meta": meta, "__module__": __name__, "__qualname__": name}
        return type(name, self.bases(base), attrs)

    def bases(self, base):
        return (base,)

    def meta_attrs(self, model, meta_base):
        attrs = {}
        if getattr(meta_base, "model", None) is None:
            attrs["model"] = model
        if not hasattr(meta_base, "fields") and not hasattr(meta_base, "exclude"):
            attrs["fields"] = self.default_fields
        return attrs


class FormFactory(ModelClassFactory):
    """Form padrão: todos os campos editáveis do model. O layout do ``layouts.yaml``
    entra depois, como outra estratégia."""

    default_fields = "__all__"

    def bases(self, base):
        """O form, seja qual for a base, leva o mixin do contrato (SRV-CTR-017)."""
        if issubclass(base, ServicoFormMixin):
            return (base,)
        return (ServicoFormMixin, base)


class FilterSetFactory(ModelClassFactory):
    """Filterset padrão: nenhum filtro gerado sem declaração, o que evita erro com tipos
    de campo que o django-filter não conhece."""

    default_fields = ()


class CrudBuilder:
    """Builder: monta o CRUD de um model a partir de uma declaração (``build``) e
    estende um CRUD montado com a classe de ``customize_crud`` (``extend``).

    Nenhuma classe que já esteja no registro é alterada: toda montagem e toda extensão
    criam classes novas, e as views apontam para o contêiner a que pertencem.
    """

    def __init__(self, crud_type, form_factory, filterset_factory, servicos):
        self.crud_type = crud_type
        self.form_factory = form_factory
        self.filterset_factory = filterset_factory
        self.servicos = servicos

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
        return cls(
            crud_type or CrudType,
            FormFactory(form_resolver),
            FilterSetFactory(filterset_resolver),
            ResolvedorDeServico.from_settings(),
        )

    def build(self, model, declaration=None):
        declaration = declaration or self.crud_type
        name = f"{model.__name__}Crud"
        crud = self.new_class(
            name,
            (declaration,),
            {"model": model, "builder": self},
            declaration.__module__,
        )
        crud.form_class = self.form_factory.build(model, declaration.form_class)
        crud.filterset_class = self.filterset_factory.build(
            model, declaration.filterset_class
        )
        for _action, attr in crud.VIEWS:
            setattr(crud, attr, self.build_view(crud, getattr(declaration, attr)))
        return crud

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

        factories = {
            "form_class": self.form_factory,
            "filterset_class": self.filterset_factory,
        }
        for attr, factory in factories.items():
            own = self.declared_attr(declared, built, attr)
            if own is not MISSING:
                setattr(crud, attr, factory.build(built.model, own))

        for _action, attr in crud.VIEWS:
            view = self.extend_view(
                crud, getattr(built, attr), self.declared_attr(declared, built, attr)
            )
            setattr(crud, attr, view)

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
    aninhadas. Cada view declarada é combinada com a montada:
    ``class ListView: paginate_by = 7`` basta. Uma view derivada da montada
    (``class ListView(AutoCrudConstructor.get_crud_for_model(M).ListView)``) também
    serve. ``ListView = None`` tira a ação. Dois ``customize_crud`` do mesmo model se
    acumulam.
    """

    constructor = AutoCrudConstructor

    def __init__(self, model):
        self.model = model

    def __call__(self, declared):
        built = self.constructor.get_crud_for_model(self.model)
        crud = built.builder.extend(built, declared)
        self.constructor.register(self.model, crud)
        return crud
