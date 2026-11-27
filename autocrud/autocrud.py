import logging

from django.db.models.base import ModelBase
from django.urls import re_path
from django.utils.decorators import classonlymethod
from django.utils.translation import gettext_lazy as _
from django.views.generic import (
    CreateView,
    DeleteView,
    DetailView,
    ListView,
    UpdateView,
)

logger = logging.getLogger(__name__)

ACTION_LIST, ACTION_DETAIL, ACTION_CREATE, ACTION_UPDATE, ACTION_DELETE = (
    "list",
    "detail",
    "create",
    "update",
    "delete",
)


RP_LIST, RP_DETAIL, RP_ADD, RP_CHANGE, RP_DELETE = (
    ".list_",
    ".detail_",
    ".add_",
    ".change_",
    ".delete_",
)


class CrudBaseMixin:

    @classmethod
    def url_name(cls, suffix):
        return "%s_%s" % (cls.model._meta.model_name, suffix)


class CrudListView(ListView):

    @classmethod
    def get_url_regex(cls):
        return r"^$"


class CrudDetailView(DetailView):

    @classmethod
    def get_url_regex(cls):
        return r"^(?P<pk>\d+)$"


class CrudCreateView(CreateView):
    @classmethod
    def get_url_regex(cls):
        return r"^novo$"


class CrudUpdateView(UpdateView):
    @classmethod
    def get_url_regex(cls):
        return r"^(?P<pk>\d+)/editar$"


class CrudDeleteView(DeleteView):
    @classmethod
    def get_url_regex(cls):
        return r"^(?P<pk>\d+)/apagar$"


class CrudType:
    __type__ = True

    BaseMixin = CrudBaseMixin
    ListView = CrudListView
    CreateView = CrudCreateView
    DetailView = CrudDetailView
    UpdateView = CrudUpdateView
    DeleteView = CrudDeleteView
    help_topic = ""
    frontend = ""

    class PublicMixin:
        permission_required = []
        public = []

    @classonlymethod
    def _build_base(cls, _model):

        def _add_base(view):

            if not view:
                return

            if not cls.__type__:
                return view

            pr = (
                set(view.permission_required)
                if hasattr(view, "permission_required")
                else set()
            )

            if (
                hasattr(view, "permission_required")
                and view.permission_required
                and hasattr(cls, "public")
                and cls.public
            ):

                # print(view.permission_required, view)
                # print(cls.public, cls)

                pr = pr - set(cls.public)

            class Crud(cls.BaseMixin, view):
                permission_required = tuple(pr)
                model = _model
                crud = cls

            Crud.__name__ = view.__name__
            return Crud

        # if 'EmendaLoaCrud' in str(cls):
        #    print('EmendaLoaCrud')

        CrudListView = _add_base(cls.ListView)
        CrudCreateView = _add_base(cls.CreateView)
        CrudDetailView = _add_base(cls.DetailView)
        CrudUpdateView = _add_base(cls.UpdateView)
        CrudDeleteView = _add_base(cls.DeleteView)

        cruds = (
            CrudListView,
            CrudCreateView,
            CrudDetailView,
            CrudUpdateView,
            CrudDeleteView,
        )

        if cls.__type__:

            class CRUD(cls):
                __type__ = False
                ListView = CrudListView
                CreateView = CrudCreateView
                DetailView = CrudDetailView
                UpdateView = CrudUpdateView
                DeleteView = CrudDeleteView

                @classonlymethod
                def get_urls(cls):
                    cruds_base = [
                        [
                            CrudListView.get_url_regex() if CrudListView else None,
                            CrudListView,
                            ACTION_LIST,
                        ],
                        [
                            CrudCreateView.get_url_regex() if CrudCreateView else None,
                            CrudCreateView,
                            ACTION_CREATE,
                        ],
                        [
                            CrudDetailView.get_url_regex() if CrudDetailView else None,
                            CrudDetailView,
                            ACTION_DETAIL,
                        ],
                        [
                            CrudUpdateView.get_url_regex() if CrudUpdateView else None,
                            CrudUpdateView,
                            ACTION_UPDATE,
                        ],
                        [
                            CrudDeleteView.get_url_regex() if CrudDeleteView else None,
                            CrudDeleteView,
                            ACTION_DELETE,
                        ],
                    ]

                    cruds = []
                    for crud in cruds_base:
                        if crud[0]:
                            cruds.append(crud)
                            if not isinstance(crud[0], tuple):
                                crud[0] = ((crud[0], ""),)

                    urls = []
                    for regex_list, view, suffix in cruds:
                        for regex, suf in regex_list:
                            suf = f"{suffix}_{suf}" if suf else suffix
                            u = re_path(regex, view.as_view(), name=view.url_name(suf))
                            urls.append(u)

                    return urls

            for c in cruds:
                if c:
                    c.crud = CRUD

        return CRUD if cls.__type__ else cls

    @classonlymethod
    def build(cls, _model, _model_set=None):

        ModelCrud = cls._build_base(_model)
        ModelCrud.__name__ = "%sCrud" % _model.__name__
        return ModelCrud


class AutoCrudConstructor:

    _built_sets = {}

    @classmethod
    def get_urls(cls):
        urls = []
        for app, models in cls._built_sets.items():
            for model, crud in models.items():
                if hasattr(crud, "get_urls"):
                    urls.extend(crud.get_urls())
        return urls

    @classmethod
    def build_class(
        cls,
        apps_or_models,
    ):

        built_sets = {}

        def build(_model):

            def create_crud_class():
                crud = CrudType.build(_model, None)
                return crud

            crud = create_crud_class()
            crud.__name__ = "%sModelCrud" % _model.__name__
            return crud

        for am in apps_or_models:

            if isinstance(am, ModelBase):
                app = am._meta.app_config
            else:
                app = am

            if app not in cls._built_sets:
                cls._built_sets[app] = {}

            if am != app:
                cls._built_sets[app][am] = build(am)
                continue

            for model in app.get_models():
                cls._built_sets[app][model] = build(model)

        return cls


# decorator para recuperar e transformar o default
class customize_crud(object):

    def __init__(self, model):
        self.model = model

    def __call__(self, cls):

        class _Crud(
            cls,
            AutoCrudConstructor._built_sets[self.model._meta.app_config][self.model],
        ):
            constructor = AutoCrudConstructor

        if hasattr(_Crud, "build"):
            _Crud = _Crud.build(self.model)

        AutoCrudConstructor._built_sets[self.model._meta.app_config][self.model] = _Crud
        return _Crud
