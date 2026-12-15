from django.conf import settings
from django.contrib import messages
from django.db.models.query import QuerySet
from django.forms import ChoiceField, ValidationError
from django.http import HttpResponseRedirect
from django.urls.base import reverse
from django.utils.encoding import force_str
from django.utils.html import format_html
from django.utils.safestring import mark_safe
from django.utils.translation import gettext_lazy as _
from haystack.views import SearchView

from cmj.core.models import AreaTrabalho
from cmj.mixins import AudigLogFilterMixin, MultiFormatOutputMixin
from cmj.search.forms import CmjSearchForm, MateriaSearchForm, NormaSearchForm
from cmj.search.services.s_model_fixo import ModelFixoDaPesquisa
from cmj.utils import make_pagination
from sapl.base.models import Autor
from sapl.materia.models import MateriaLegislativa
from sapl.materia.views import tipos_autores_materias
from sapl.norma.models import NormaJuridica
from sapl.protocoloadm.models import DocumentoAdministrativo
from sapl.utils import show_results_filter_set


class CmjSearchView(AudigLogFilterMixin, SearchView):
    results_per_page = 20
    model_fixo = ModelFixoDaPesquisa.from_settings()

    def __call__(self, request):
        call = SearchView.__call__(self, request)
        self.log(request)
        return call

    def __init__(
        self,
        template=None,
        load_all=True,
        form_class=None,
        searchqueryset=None,
        results_per_page=None,
    ):
        super().__init__(
            template=template,
            load_all=load_all,
            form_class=CmjSearchForm,
            searchqueryset=None,
            results_per_page=results_per_page,
        )

    def build_form(self, form_kwargs=None):

        user = self.request.user
        kwargs = {
            "workspaces": None,
            "user": user,
            "load_all": self.load_all,
        }

        # PADM-ACS-041: as áreas são as que o usuário alcança pela regra única dos
        # documentos administrativos
        kwargs["workspaces"] = AreaTrabalho.objects.filter(
            id__in=DocumentoAdministrativo.service.acesso(user).areas
        )

        if form_kwargs:
            kwargs.update(form_kwargs)

        data = self.request.GET or self.request.POST

        if self.searchqueryset is not None:
            kwargs["searchqueryset"] = self.searchqueryset

        return self.form_class(data, **kwargs)

    def get_context(self):
        context = super().get_context()
        # context['title'] = _('Pesquisa Geral')

        data = self.request.GET or self.request.POST

        context["model_fixo"] = self.model_fixo.nome_plural(data)

        data = data.copy()
        if "csrfmiddlewaretoken" in data:
            del data["csrfmiddlewaretoken"]

        if "models" in data:
            models = data.getlist("models")
        else:
            models = []

        context["models"] = ""
        context["is_paginated"] = True

        page_obj = context["page"]
        context["page_obj"] = page_obj
        paginator = context["paginator"]
        context["page_range"] = make_pagination(page_obj.number, paginator.num_pages)

        if "page" in data:
            del data["page"]

        context["filter_url"] = ("&" + data.urlencode()) if len(data) > 0 else ""

        for m in models:
            context["models"] = context["models"] + "&models=" + m
        return context


class InfoFilterMixin:

    @staticmethod
    def _infofilter_item(label, valor):
        # Rótulo e valor saem como texto; a marcação é só o negrito.
        return format_html("<strong>{}:</strong> {}", label, valor)

    def infofilter(self, data, form=None, model=None):
        if form is not None:
            self.form = form
        cd = self.form.cleaned_data if self.form.is_valid() else {}

        filters = []

        for k, v in cd.items():

            if not v:
                continue

            if k in ("ordenacao", "tipo_listagem"):
                continue

            label = self.form.fields[k].label if k in self.form.fields else k

            queryset = getattr(self.form.fields[k], "queryset", None)

            if k == "autoria_is":
                filtro = self._infofilter_item(label, Autor.objects.get(id=v).nome)
            elif queryset is not None:
                if not isinstance(v, (list, tuple, QuerySet)):
                    v = [v]
                if v and not isinstance(v[0], int):
                    v = [x.id for x in v]
                items = queryset.filter(id__in=v)
                filtro = self._infofilter_item(
                    label, " / ".join([str(x) for x in items])
                )
            elif isinstance(v, bool):
                filtro = self._infofilter_item(label, "Sim" if v else "Não")
            elif isinstance(self.form.fields[k], ChoiceField):
                choices_dict = {
                    str(key): value for key, value in self.form.fields[k].choices
                }

                if not isinstance(v, (list, tuple)):
                    v = [v]
                filtro = self._infofilter_item(
                    label,
                    " / ".join([str(choices_dict.get(str(x), str(x))) for x in v]),
                )
            elif "__in" in k and isinstance(v, (list, tuple)):
                try:
                    field = k.split("__in")[0]
                    # field presente no model e é um choice?
                    fields_names = (
                        [f.name for f in model._meta.get_fields()] if model else []
                    )
                    if field in fields_names:
                        model_field = model._meta.get_field(field)
                        if hasattr(model_field, "choices") and model_field.choices:
                            choices_dict = {
                                str(key): value for key, value in model_field.choices
                            }
                            filtro = self._infofilter_item(
                                label,
                                " / ".join(
                                    [str(choices_dict.get(str(x), str(x))) for x in v]
                                ),
                            )
                        else:
                            filtro = self._infofilter_item(
                                label, ", ".join([str(x) for x in v])
                            )
                except Exception as e:
                    filtro = self._infofilter_item(
                        label, ", ".join([str(x) for x in v])
                    )
            else:
                filtro = self._infofilter_item(label, v)

            filters.append(filtro)

        if filters:
            filters.insert(0, "<strong>FILTROS APLICADOS</strong>")
            filters.append("")

        return mark_safe("<br>".join(filters))


class MateriaSearchView(
    AudigLogFilterMixin,
    MultiFormatOutputMixin,
    InfoFilterMixin,
    SearchView,
):
    results_per_page = 20
    template = "search/materialegislativa_search.html"

    formats_export = "csv", "xlsx", "json", "pdf"

    model = MateriaLegislativa
    fields_base_report = [
        "id",
        "ano",
        "numero",
        "tipo__sigla",
        "tipo__descricao",
        "autoria__autor__nome",
        "texto_original",
        "ementa",
    ]

    queryset_values_for_formats = {
        "csv": True,
        "xlsx": True,
        "json": True,
        "pdf": False,
    }

    fields_pdf_report = [
        "epigrafe_ementa",
        "autores_for_pdf",
    ]

    fields_report = {
        "csv": fields_base_report,
        "xlsx": fields_base_report,
        "json": fields_base_report,
        "pdf": fields_pdf_report,
    }

    def __call__(self, request):
        call = SearchView.__call__(self, request)
        self.log(request)
        return call

    def __init__(
        self,
        template=None,
        load_all=True,
        form_class=None,
        searchqueryset=None,
        results_per_page=None,
    ):
        super().__init__(
            template=template,
            load_all=load_all,
            form_class=MateriaSearchForm,
            searchqueryset=None,
            results_per_page=results_per_page,
        )

    def get_context(self):
        context = super().get_context()

        data = self.request.GET or self.request.POST
        context["show_results"] = len(data) > 0
        context["view"] = self.view_actions()

        if not data:
            del context["view"]["search_url"]
            context["view"][
                "tipos_autores_materias"
            ] = (
                self.tipo_autores_materias
            )  # não chamar a função aqui para n fazer query desnecessária
            return context

        data = data.copy()

        context["infofilter"] = self.infofilter(data)

        if "csrfmiddlewaretoken" in data:
            del data["csrfmiddlewaretoken"]

        if "page" in data:
            del data["page"]

        page = context["page"]
        context["page_obj"] = page
        paginator = context["paginator"]
        context["page_range"] = make_pagination(page.number, paginator.num_pages)
        context["is_paginated"] = True

        context["path"] = f" materialegislativa-search"

        context["filter_url"] = ("&" + data.urlencode()) if len(data) > 0 else ""

        return context

    def build_form(self, form_kwargs=None):

        kwargs = {
            "load_all": self.load_all,
        }

        if form_kwargs:
            kwargs.update(form_kwargs)

        data = self.request.GET or self.request.POST

        if self.searchqueryset is not None:
            kwargs["searchqueryset"] = self.searchqueryset

        return self.form_class(data, **kwargs)

    def view_actions(self):
        u = self.request.user
        return {
            "search_url": "?",
            "verbose_name": _("Materia Legislativa"),
            "create_url": (
                ""
                if u.is_anonymous or not u.has_perm("materia.add_materialegislativa")
                else reverse("sapl.materia:materialegislativa_create")
            ),
        }

    def tipo_autores_materias(self):
        acesso_rapido_list = list(
            tipos_autores_materias(None, restricao_regimental=False).items()
        )

        acesso_rapido_list.sort(key=lambda tup: tup[0].sequencia_regimental)

        return acesso_rapido_list

    def hook_epigrafe_ementa(self, obj):
        # CORE-MFO-024: a marcação é só a do gancho; os textos saem escapados
        return format_html(
            '<a href="{}">{}</a><br>{}',
            self.hook_texto_original(obj),
            obj.epigrafe,
            obj.ementa,
        )

    def hook_header_autores_for_pdf(self):
        return force_str(_("Autores"))

    def hook_autores_for_pdf(self, obj):
        autores = list(obj.autores.values_list("nome", flat=True))
        autores = [
            format_html('<span class="whitespace">{}</span>', x) for x in autores
        ]
        return autores

    def hook_header_epigrafe_ementa(self):
        return force_str(_("Epígrafe / Ementa"))

    def hook_header_texto_original(self):
        return force_str(_("Link para Matéria Legislativa"))

    def hook_texto_original(self, obj):
        id = obj["id"] if isinstance(obj, dict) else obj.id
        return f"{settings.BASE_URL}/materia/{id}"

    def render_to_pdf(self, context):
        # CORE-MFO-030: os filtros do PDF são os da página, montados pelo
        # InfoFilterMixin, que escapa rótulos e valores
        context["filters"] = self.infofilter(self.request.GET)
        return super().render_to_pdf(context)

    def to_json(self, context, for_format="json"):
        if context["object_list"].count() > 5000:
            raise ValidationError(
                _(
                    "O número máximo de resultados para exportação em PDF é de 5000 registros. "
                    "Por favor, refine sua pesquisa."
                )
            )
        return super().to_json(context, for_format)

    def create_response(self):

        try:
            return super().create_response()
        except ValidationError as e:
            messages.error(self.request, e.message)
            return HttpResponseRedirect(reverse("cmj.search:materia_haystack_search"))


class NormaSearchView(
    AudigLogFilterMixin,
    MultiFormatOutputMixin,
    InfoFilterMixin,
    SearchView,
):
    results_per_page = 50
    template = "search/normajuridica_search.html"

    model = NormaJuridica

    formats_export = "csv", "xlsx", "json", "pdf"

    queryset_values_for_formats = {
        "csv": True,
        "xlsx": True,
        "json": True,
        "pdf": False,
    }

    fields_base_report = [
        "id",
        "ano",
        "numero",
        "tipo__sigla",
        "tipo__descricao",
        "texto_integral",
        "ementa",
    ]
    fields_report = {
        "csv": fields_base_report,
        "xlsx": fields_base_report,
        "json": fields_base_report,
        "pdf": [
            "ano",
            "numero",
            "epigrafe_ementa",
        ],
    }

    def hook_header_texto_integral(self):
        return force_str(_("Link para Norma"))

    def hook_texto_integral(self, obj):
        id = obj["id"] if isinstance(obj, dict) else obj.id
        return f"{settings.BASE_URL}/norma/{id}"

    def hook_header_epigrafe_ementa(self):
        return force_str(_("Epígrafe / Ementa"))

    def hook_epigrafe_ementa(self, obj):
        # CORE-MFO-024: a marcação é só a do gancho; os textos saem escapados
        return format_html(
            '<a href="{}">{}</a><br>{}',
            self.hook_texto_integral(obj),
            obj.epigrafe,
            obj.ementa,
        )

    def __call__(self, request):
        call = SearchView.__call__(self, request)
        self.log(request)
        return call

    def __init__(
        self,
        template=None,
        load_all=True,
        form_class=None,
        searchqueryset=None,
        results_per_page=None,
    ):
        super().__init__(
            template=template,
            load_all=load_all,
            form_class=NormaSearchForm,
            searchqueryset=None,
            results_per_page=results_per_page,
        )

    def build_form(self, form_kwargs=None):

        kwargs = {
            "load_all": self.load_all,
        }

        if form_kwargs:
            kwargs.update(form_kwargs)

        data = self.request.GET or self.request.POST

        if self.searchqueryset is not None:
            kwargs["searchqueryset"] = self.searchqueryset

        if data and "q" not in data:
            data = data.copy()
            data.update({"q": ""})

        return self.form_class(data, **kwargs)

    def urls(self):
        u = self.request.user
        return {
            "search_url": "?",
            "verbose_name": _("Norma Jurídica"),
            "create_url": (
                ""
                if u.is_anonymous or not u.has_perm("norma.add_normajuridica")
                else reverse("sapl.norma:normajuridica_create")
            ),
        }

    def get_context(self):
        context = super().get_context()

        data = self.request.GET or self.request.POST
        context["show_results"] = len(data) > 0
        context["view"] = self.urls()

        context["infofilter"] = self.infofilter(data)
        if not data:
            del context["view"]["search_url"]
            return context

        data = data.copy()
        if "csrfmiddlewaretoken" in data:
            del data["csrfmiddlewaretoken"]

        context["is_paginated"] = True

        page_obj = context["page"]
        context["page_obj"] = page_obj
        paginator = context["paginator"]
        context["page_range"] = make_pagination(page_obj.number, paginator.num_pages)

        if "page" in data:
            del data["page"]

        context["view"] = self.urls()

        object_list = context["page"].object_list
        NormaJuridica.objects.filter(
            id__in=[obj.pk for obj in object_list]
        ).select_related("tipo")

        qr = self.request.GET.copy()
        context["show_results"] = show_results_filter_set(qr)
        if not context["show_results"]:
            del context["view"]["search_url"]

        context["filter_url"] = ("&" + data.urlencode()) if len(data) > 0 else ""

        return context
