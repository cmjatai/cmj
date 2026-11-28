import csv
import io
import logging

import pymupdf
from crispy_forms.helper import FormHelper
from crispy_forms.layout import Div, Fieldset
from django.apps import apps
from django.conf import settings
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import models
from django.db.models.deletion import PROTECT
from django.http.response import HttpResponse, JsonResponse
from django.shortcuts import render
from django.template.loader import render_to_string
from django.urls.base import reverse
from django.utils.translation import gettext_lazy as _
from haystack.models import SearchResult
from model_utils.choices import Choices
from pdfminer.high_level import extract_text
from xlsxwriter.workbook import Workbook as XlsxWorkbook

from cmj.utils import ProcessoExterno, get_settings_auth_user_model, normalize, run_sql
from cmj.utils.utils_report import make_pdf, pdf_base_url
from sapl import sanitize
from sapl.crispy_layout_mixin import SaplFormLayout, form_actions, to_row

logger = logging.getLogger(__name__)


class CmjChoices(Choices):

    def _process(self, choices, triple_collector=None, double_collector=None):
        Choices._process(
            self,
            choices,
            triple_collector=triple_collector,
            double_collector=double_collector,
        )

        self._triple_map = {
            value: {"component_tag": triple.replace("_", "-"), "text": text}
            for value, triple, text in self._triples
        }

        self._triple_map_component = {
            triple.replace("_", "-"): {"id": value, "text": text}
            for value, triple, text in self._triples
        }

    def triple(self, value):
        return self._triple_map[value]["component_tag"]

    @property
    def triple_map(self):
        return self._triple_map

    @property
    def triple_map_component(self):
        return self._triple_map_component

    def __add__(self, other):
        if isinstance(other, self.__class__):
            other = other._triples
        else:
            other = list(other)
        return CmjChoices(*(self._triples + other))

    def __radd__(self, other):
        # radd is never called for matching types, so we don't check here
        other = list(other)
        return CmjChoices(*(other + self._triples))


class PluginSignMixin:

    plugin_path = (
        settings.PROJECT_DIR.child("scripts")
        .child("java")
        .child("PluginSignPortalCMJ")
        .child("jar")
        .child("PluginSignPortalCMJ.jar")
    )

    _cmd_mask = [
        'java -jar "{plugin}"',
        "{comando}",  # 0
        '"{in_file}"',  # 1
        '"{certificado}"',  # 2
        '"{password}"',  # 3
        '"{data_ocorrencia}"',  # 4
        '"{hora_ocorrencia}"',  # 5
        '"{data_comando}"',  # 6
        '"{hora_comando}"',  # 7
        '"{titulopre}"',  # 8
        '"{titulo}"',  # 9
        '"{titulopos}"',  # 10
        "{x}",  # 11
        "{y}",  # 12
        "{w}",  # 13
        "{h}",  # 14
        '"{cor}"',  # 15
        "{compression}",  # 16
        "{debug}",  # 17
    ]

    cmd_mask = " ".join(_cmd_mask)

    def run(self, cmd=""):
        try:
            log = logger if not hasattr(self, "logger") else self.logger
            print(cmd)
            log.info(cmd)
            p = ProcessoExterno(cmd, log)
            r = p.run(timeout=300)
            return r
        except Exception as e:
            log.error(e)
            log.error(r)


class CheckCheckMixin:

    def is_checkcheck(self):

        if not hasattr(self, "object"):
            self.object = self.get_object()

        obj = self.object

        if hasattr(self, "crud") and hasattr(self.crud, "parent_field"):
            checkcheck = getattr(obj, self.crud.parent_field).checkcheck
        else:
            checkcheck = obj.checkcheck if hasattr(obj, "checkcheck") else False

        return checkcheck

    def _checkcheck(self, request):
        if self.is_checkcheck() and not request.user.is_superuser:
            raise PermissionDenied(
                "Documento já no arquivo morto, "
                "a edição é restrita ao gestor do sistema!"
            )

    def dispatch(self, request, *args, **kwargs):
        self._checkcheck(request)
        return super().dispatch(request, *args, **kwargs)


class BtnCertMixin:

    def btn_certidao(
        self,
        field_name,
        btn_title_public=_("Certidão de Publicação"),
        btn_title_admin=_("Gerar Certidão de Publicação"),
    ):

        btn = []
        if self.object.certidao and not self.request.user.has_perm(
            "core.add_certidaopublicacao"
        ):

            btn = [
                [
                    reverse(
                        "cmj.core:certidaopublicacao_detail",
                        kwargs={"pk": self.object.certidao.pk},
                    ),
                    "btn-success",
                    btn_title_public,
                ]
            ]

        elif self.request.user.has_perm("core.add_certidaopublicacao"):

            if not self.object.certidao:
                btn = [
                    [
                        reverse(
                            "cmj.core:certidaopublicacao_create",
                            kwargs={
                                "pk": self.kwargs["pk"],
                                "content_type": ContentType.objects.get_for_model(
                                    self.object._meta.model
                                ).id,
                                "field_name": field_name,
                            },
                        ),
                        "btn-primary",
                        _("Gerar Certidão de Publicação"),
                    ]
                ]
            else:
                btn = [
                    [
                        reverse(
                            "cmj.core:certidaopublicacao_detail",
                            kwargs={"pk": self.object.certidao.pk},
                        ),
                        "btn-success",
                        btn_title_public,
                    ],
                ]
                if self.request.user.is_superuser:
                    btn.append(
                        [
                            reverse(
                                "cmj.core:certidaopublicacao_create",
                                kwargs={
                                    "pk": self.kwargs["pk"],
                                    "content_type": ContentType.objects.get_for_model(
                                        self.object._meta.model
                                    ).id,
                                    "field_name": field_name,
                                },
                            ),
                            "btn-warning",
                            _("GERAR NOVA Certidão de Publicação"),
                        ]
                    )
        return btn


class CommonMixin(models.Model):

    _paginas = models.IntegerField(default=0, verbose_name=_("Número de Páginas"))

    FIELDFILE_NAME = ""

    class Meta:
        abstract = True

    @property
    def extract_epigrafe(self):

        if not self.FIELDFILE_NAME:
            raise Exception

        if not self.id:
            raise Exception

        try:
            for field in self.FIELDFILE_NAME:
                if not getattr(self, field):
                    return None

                path = getattr(self, field).path
                text = extract_text(path, maxpages=1)

                text = text.split("\n")

                text = map(lambda t: t.strip(), text)
                text = map(lambda t: t.upper(), text)
                text = list(text)

                return text[0]

        except Exception as e:
            return None

    @property
    def paginas(self):
        if not self.FIELDFILE_NAME:
            raise Exception

        if not self.id:
            raise Exception

        if self._paginas > 0:
            return self._paginas
        elif self._paginas == -1:
            return 0

        count_pages = 0
        try:
            for field in self.FIELDFILE_NAME:
                if not getattr(self, field):
                    return 0

                path = getattr(self, field).file.name

                if path.endswith(".pdf"):
                    pdf = pymupdf.open(path)
                    count_pages += pdf.page_count
                    getattr(self, field).file.close()
                elif ".doc" in path:
                    return 0

        except Exception as e:
            count_pages = -1

        finally:
            self._paginas = count_pages
            run_sql(
                "update {} set _paginas = {} where id = {};".format(
                    "%s_%s" % (self._meta.app_label, self._meta.model_name),
                    count_pages,
                    self.id,
                )
            )
            if count_pages == -1:
                return 0
            return count_pages


class CmjCleanMixin:

    def clean(self):
        """
        Check for instances with null values in unique_together fields.
        """
        from django.core.exceptions import ValidationError

        super(CmjCleanMixin, self).clean()

        for field_tuple in self._meta.unique_together[:]:
            unique_filter = {}
            unique_fields = []
            null_found = False
            for field_name in field_tuple:
                # O valor guardado (o id, numa relação): ler a relação obrigatória ainda
                # vazia levantaria RelatedObjectDoesNotExist, e o clean() roda mesmo com
                # campo obrigatório em branco (docs/specs/core/trecho.md, CORE-TRE-014).
                field_value = getattr(self, self._meta.get_field(field_name).attname)
                if field_value is None:
                    unique_filter["%s__isnull" % field_name] = True
                    null_found = True
                else:
                    unique_filter["%s" % field_name] = field_value
                    unique_fields.append(field_name)
            if null_found:
                unique_queryset = self.__class__.objects.filter(**unique_filter)
                if self.pk:
                    unique_queryset = unique_queryset.exclude(pk=self.pk)
                if unique_queryset.exists():
                    msg = self.unique_error_message(
                        self.__class__, tuple(unique_fields)
                    )
                    raise ValidationError(msg)


class CmjModelMixin(CmjCleanMixin, models.Model):
    # para migração
    """created = models.DateTimeField(
        verbose_name=_('created'),
        editable=True, auto_now_add=False)
    modified = models.DateTimeField(
        verbose_name=_('modified'), editable=True, auto_now=False)"""
    # para produção
    created = models.DateTimeField(
        verbose_name=_("created"), editable=False, auto_now_add=True
    )
    modified = models.DateTimeField(
        verbose_name=_("modified"), editable=False, auto_now=True
    )

    class Meta:
        abstract = True

    def save(
        self,
        force_insert=False,
        force_update=False,
        using=None,
        update_fields=None,
        clean=True,
    ):

        if clean:
            self.clean()

        return models.Model.save(
            self,
            force_insert=force_insert,
            force_update=force_update,
            using=using,
            update_fields=update_fields,
        )


class CmjAuditoriaModelMixin(CmjModelMixin):

    owner = models.ForeignKey(
        get_settings_auth_user_model(),
        verbose_name=_("owner"),
        related_name="+",
        on_delete=PROTECT,
    )
    modifier = models.ForeignKey(
        get_settings_auth_user_model(),
        verbose_name=_("modifier"),
        related_name="+",
        on_delete=PROTECT,
    )

    class Meta:
        abstract = True


class CmjSearchMixin(models.Model):
    """Campo ``search``, montado no ``save`` a partir de ``fields_search``: campo, caminho
    ``rel__campo``, relação múltipla (os itens, separados por espaço) ou método ``hook_*``.

    A relação múltipla só existe depois de gravada: na criação, o ``save`` roda antes dela,
    e na alteração, antes da nova. Quando ela muda, o ``BuscaDasRelacoes`` refaz o
    ``search``.
    """

    search = models.TextField(blank=True, default="")

    class Meta:
        abstract = True

    def save(
        self,
        force_insert=False,
        force_update=False,
        using=None,
        update_fields=None,
        auto_update_search=True,
    ):

        if auto_update_search and hasattr(self, "fields_search"):
            self.search = self.montar_search()
        self.search = normalize(self.search)

        return super(CmjSearchMixin, self).save(
            force_insert=force_insert,
            force_update=force_update,
            using=using,
            update_fields=update_fields,
        )

    def montar_search(self):
        search = ""
        for str_field in self.fields_search:
            if str_field.startswith("hook_") and str_field in dir(self):
                search += str(getattr(self, str_field)()) + " "
                continue
            valor = self.valor_de_busca(str_field)
            if valor is not None:
                search += valor + " "
        return search

    def valor_de_busca(self, str_field):
        """Texto de um item de ``fields_search``, ou ``None`` quando ele não entra: caminho
        que não se lê, ou relação múltipla de registro ainda não gravado."""
        fields = str_field.split("__")
        valor = self
        for field in fields:
            try:
                valor = getattr(valor, field)
            except Exception as e:
                logger.debug(
                    "search: %s não lido em %s(pk=%s): %s",
                    str_field,
                    type(self).__name__,
                    self.pk,
                    e,
                )
                return None
        if isinstance(valor, models.Manager):
            return " ".join(str(item) for item in valor.all())
        if len(fields) > 1 and not valor:
            return None
        return str(valor)


class BuscaDasRelacoes:
    """Refaz o ``search`` de um ``CmjSearchMixin`` quando muda uma relação múltipla que o
    ``fields_search`` dele cita, pelos dois lados da relação. O ``save`` não a alcança (veja
    o ``CmjSearchMixin``). Grava só o ``search``, por ``update``: é um índice, e a gravação não
    dispara os signals do ``save``, como a auditoria."""

    ACOES = ("post_add", "post_remove", "post_clear")

    def __call__(self, sender, instance, action, reverse, model, pk_set, **kwargs):
        if action not in self.ACOES:
            return
        if not reverse:
            if isinstance(instance, CmjSearchMixin):
                self.refazer([instance], sender)
        elif issubclass(model, CmjSearchMixin) and pk_set:
            self.refazer(model.objects.filter(pk__in=pk_set), sender)

    def refazer(self, registros, through):
        for registro in registros:
            if not self.cita(registro, through):
                continue
            registro.search = normalize(registro.montar_search())
            type(registro).objects.filter(pk=registro.pk).update(search=registro.search)

    @staticmethod
    def cita(registro, through):
        if not hasattr(registro, "fields_search"):
            return False
        relacoes = {
            campo.name
            for campo in registro._meta.many_to_many
            if campo.remote_field.through is through
        }
        citados = {caminho.split("__")[0] for caminho in registro.fields_search}
        return bool(relacoes & citados)


models.signals.m2m_changed.connect(
    BuscaDasRelacoes(), weak=False, dispatch_uid="cmj_busca_das_relacoes"
)


class BuscaTextual:
    """A busca padrão no ``search`` do ``CmjSearchMixin``: o texto se divide em palavras,
    sem acento, e cada uma tem de estar no ``search``.

    O ``search`` já é gravado sem acento (``normalize`` no ``save``), então a palavra também
    é normalizada aqui, no Python, e a comparação é ``search__icontains``, que vira
    ``UPPER(search) LIKE``: é a expressão do índice trigram do model (``GinIndex`` com
    ``OpClass(Upper("search"), name="gin_trgm_ops")``), e o banco o usa.
    """

    def palavras(self, texto):
        return normalize(str(texto or "")).split()

    def filtrar(self, queryset, texto):
        palavras = self.palavras(texto)
        if not palavras:
            return queryset
        condicao = models.Q()
        for palavra in palavras:
            condicao &= models.Q(search__icontains=palavra)
        return queryset.filter(condicao)


RECAPTCHA_VERIFY_URL = "https://www.google.com/recaptcha/api/siteverify"
# segundos de espera pela resposta do Google
RECAPTCHA_VERIFY_TIMEOUT = 5.0


def recaptcha_confirmado(
    resposta, url=RECAPTCHA_VERIFY_URL, timeout=RECAPTCHA_VERIFY_TIMEOUT
):
    """Pergunta ao Google se a resposta do reCAPTCHA vale.

    A chave e a resposta vão no corpo da requisição, não na URL, com tempo
    limite e sem novas tentativas, para o worker não ficar preso. Qualquer
    falha (rede, tempo esgotado, resposta fora do formato) conta como não
    confirmado.
    """
    import json

    import urllib3

    http = urllib3.PoolManager()
    try:
        r = http.request(
            "POST",
            url,
            fields={
                "secret": settings.GOOGLE_RECAPTCHA_SECRET_KEY,
                "response": resposta,
            },
            encode_multipart=False,
            timeout=timeout,
            retries=False,
        )
        jdata = json.loads(r.data.decode("utf-8"))
    except Exception:
        return False
    return isinstance(jdata, dict) and bool(jdata.get("success"))


class GoogleRecapthaFormMixin:

    def __init__(self, *args, **kwargs):

        title_label = kwargs.pop("title_label")
        action_label = kwargs.pop("action_label")

        row1 = to_row(
            [
                (
                    Div(
                        css_class="g-recaptcha float-right",  # if not settings.DEBUG else '',
                        data_sitekey=settings.GOOGLE_RECAPTCHA_SITE_KEY,
                    ),
                    5,
                ),
                ("email", 7),
            ]
        )

        self.helper = FormHelper()
        self.helper.layout = SaplFormLayout(
            Fieldset(title_label, row1), actions=form_actions(label=action_label)
        )

        super().__init__(*args, **kwargs)

    def clean(self):

        super().clean()

        cd = self.cleaned_data

        recaptcha = self.data.get("g-recaptcha-response", "")
        if not recaptcha:
            raise ValidationError(_("Verificação do reCAPTCHA não efetuada."))

        if recaptcha_confirmado(recaptcha):
            return cd
        else:
            raise ValidationError(_("Ocorreu um erro na validação do reCAPTCHA."))

        return cd


class GoogleRecapthaViewMixin:
    """
    Mixin que adiciona proteção reCAPTCHA baseada em parâmetro de disparo.

    Atributos configuráveis na subclasse:
      recaptcha_trigger_param   — nome do parâmetro GET que ativa o gate (ex: "print")
      recaptcha_trigger_value   — valor esperado do parâmetro (ex: "True");
                                  None aceita qualquer valor não-nulo
      recaptcha_gate_title      — título exibido no gate HTML
      recaptcha_success_method  — nome do método a chamar após validação bem-sucedida

    Fluxo automático via dispatch():
      GET  com parâmetro → exibe gate (ou chama success_method direto em DEBUG)
      POST com parâmetro → valida reCAPTCHA → chama success_method em caso de sucesso
    """

    recaptcha_trigger_param = None
    recaptcha_trigger_value = None
    recaptcha_gate_title = _("Verificação de Segurança")
    recaptcha_gate_button = _("Acessar Conteúdo")
    recaptcha_success_method = None
    recaptcha_return_url = "/"
    recaptcha_verify_url = RECAPTCHA_VERIFY_URL
    recaptcha_verify_timeout = RECAPTCHA_VERIFY_TIMEOUT

    recaptcha_gate_template = "crud/gate.html"

    def _is_recaptcha_triggered(self, request):
        if not self.recaptcha_trigger_param:
            return False
        param_val = request.GET.get(self.recaptcha_trigger_param)
        if param_val is None:
            return False
        if self.recaptcha_trigger_value is None:
            return True
        return param_val == self.recaptcha_trigger_value

    def _recaptcha_gate(self, request, error=None):
        context = {
            "recaptcha_site_key": settings.GOOGLE_RECAPTCHA_SITE_KEY,
            "form_action": request.get_full_path(),
            "error": error,
            "recaptcha_gate_title": self.recaptcha_gate_title,
            "recaptcha_gate_button": self.recaptcha_gate_button,
            "recaptcha_return_url": self.recaptcha_return_url,
        }
        return self.response_class(
            request=request,
            template=[self.recaptcha_gate_template],
            context=context,
            using=self.template_engine,
        )

    def _validate_recaptcha(self, request):

        recaptcha = request.POST.get("g-recaptcha-response", "")
        if not recaptcha:
            raise ValidationError(_("Verificação do reCAPTCHA não efetuada."))

        if recaptcha_confirmado(
            recaptcha,
            url=self.recaptcha_verify_url,
            timeout=self.recaptcha_verify_timeout,
        ):
            return True
        else:
            raise ValidationError(_("Ocorreu um erro na validação do reCAPTCHA."))

    def dispatch(self, request, *args, **kwargs):
        if self._is_recaptcha_triggered(request):
            if request.method == "GET":
                # em desenvolvimento (DEBUG) o gate é dispensado: o conteúdo
                # sai direto, sem reCAPTCHA
                if settings.DEBUG and self.recaptcha_success_method:
                    return getattr(self, self.recaptcha_success_method)(
                        request, *args, **kwargs
                    )
                return self._recaptcha_gate(request)
            elif request.method == "POST":
                try:
                    self._validate_recaptcha(request)
                except ValidationError as e:
                    msg = e.messages[0] if e.messages else str(e)
                    return self._recaptcha_gate(request, error=msg)
                if self.recaptcha_success_method:
                    return getattr(self, self.recaptcha_success_method)(
                        request, *args, **kwargs
                    )
        return super().dispatch(request, *args, **kwargs)


class AudigLogFilterMixin:

    def dispatch(self, request, *args, **kwargs):
        dispach = super().dispatch(request, *args, **kwargs)
        self.log(request, *args, **kwargs)
        return dispach

    def log(self, request, *args, **kwargs):

        try:
            md = {}
            if not hasattr(self, "form") or not self.form:
                data = request.GET or request.POST
                data = data.lists()
                for k, v in data:

                    if k not in ["q"]:
                        continue

                    v = list(filter(lambda i: i, v))
                    v = sanitize.sanitize_html(v)

                    md[k] = v[0] if len(v) == 1 else v
            else:
                md = {}
                for k, v in getattr(self.form, "cleaned_data", {}).items():

                    if not v:
                        continue
                    if k in ("ordenacao", "tipo_listagem"):
                        continue

                    v = list(v)
                    v = list(filter(lambda i: i, v))

                    md[k] = v[0] if len(v) == 1 else v

            if md:
                AuditLog = apps.get_model("core", "auditlog")
                al = AuditLog()
                al.user = None if request.user.is_anonymous else request.user
                al.email = "" if request.user.is_anonymous else request.user.email
                al.operation = "P"
                al.obj_id = 0

                if hasattr(self, "model"):
                    al.model_name = self.model._meta.model_name
                    al.app_name = self.model._meta.app_label
                else:
                    if "models" in md and isinstance(md["models"], str):
                        md["models"] = [
                            md["models"],
                        ]

                al.obj = {
                    "params": md,
                }
                try:
                    al.obj["HTTP_X_REAL_IP"] = request.META.get("HTTP_X_REAL_IP", "")
                    al.obj["HTTP_USER_AGENT"] = request.META.get("HTTP_USER_AGENT", "")
                    # logger.info(dict(request.META))
                except:
                    pass

                al.save()
        except Exception as e:
            logger.error("Error saving auditing log object")
            logger.error(e)


class PdfOutputMixin:
    def render_to_response(self, context, **response_kwargs):
        base_url = pdf_base_url(self.request)

        context = self.get_context_data()

        template = render_to_string(self.template_name, context)

        pdf_file = make_pdf(base_url=base_url, main_template=template)

        if not hasattr(self, "filename_template_name"):
            filename = self.template_name.split("/")[-1].replace(".html", "")
            filename = f'{filename}_{self.kwargs.get("pk","")}.pdf'
        else:
            filename = self.filename_template_name

        response = HttpResponse(pdf_file, content_type="application/pdf")
        response["Content-Disposition"] = f'inline; filename="{filename}"'
        response["Cache-Control"] = "no-cache"
        response["Pragma"] = "no-cache"
        response["Expires"] = 0
        return response


class MultiFormatOutputMixin:

    formats_export = "csv", "xlsx", "json"

    queryset_values_for_formats = {
        "csv": True,
        "xlsx": True,
        "json": True,
        "pdf": True,
    }

    class ValueResult(SearchResult):
        def _get_object(self):
            return None

        object = property(_get_object, SearchResult._set_object)

    def create_response(self):
        # response for SearchView

        context = {}  # super().get_context()

        format_result = getattr(self.request, self.request.method).get("format", None)

        if format_result:
            if format_result not in self.formats_export:
                raise ValidationError("Formato Inválido e/ou não implementado!")

            items = self.results.result_class(
                MultiFormatOutputMixin.ValueResult
            ).values_list("pk_i", flat=True)
            items.query.highlight = False

            objs = list(map(lambda x: x, items))
            items = self.model.objects.filter(id__in=objs)

            context["object_list"] = items

            context["title"] = context.get(
                "title", "Relatório - {}".format(self.model._meta.verbose_name_plural)
            )

            rendered = getattr(self, f"render_to_{format_result}")(context)
            return rendered

        context = self.get_context()

        context.update({"formats_export": self.formats_export})

        return render(self.request, self.template, context)

    def render_to_response(self, context, **response_kwargs):

        context.update({"formats_export": self.formats_export})

        context["title"] = context.get(
            "title", "Relatório - {}".format(self.model._meta.verbose_name_plural)
        )

        format_result = getattr(self.request, self.request.method).get("format", None)

        if format_result:
            if format_result not in self.formats_export:
                raise ValidationError("Formato Inválido e/ou não implementado!")

            if "multi_object_list" not in context:
                context["multi_object_list"] = [
                    ("", context["object_list"]),
                ]

            for subtitulo, ol in context["multi_object_list"]:
                ol.query.low_mark = 0
                ol.query.high_mark = None

            return getattr(self, f"render_to_{format_result}")(context)

        return super().render_to_response(context, **response_kwargs)

    def to_json(self, context, for_format="json"):

        object_list = context["object_list"]

        if self.queryset_values_for_formats[for_format]:
            object_list = object_list.values(*self.fields_report[for_format])

        data = []
        for obj in object_list:
            wr = list(self._write_row(obj, for_format))
            data.append(wr)

        json_results = {
            "headers": dict(
                map(
                    lambda i, j: (i, j if isinstance(j, tuple) else (j,)),
                    self.fields_report[for_format],
                    self._headers(for_format),
                )
            ),
            "results": data,
        }
        context.update({"json_results": json_results})
        return json_results

    def render_to_json(self, context):
        json_results = self.to_json(context)
        response = JsonResponse(json_results)
        response["Content-Disposition"] = (
            f'attachment; filename="portalcmj_{self.request.resolver_match.url_name}.json"'
        )
        response["Cache-Control"] = "no-cache"
        response["Pragma"] = "no-cache"
        response["Expires"] = 0

        return response

    def render_to_csv(self, context):
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = (
            f'attachment; filename="portalcmj_{self.request.resolver_match.url_name}.csv"'
        )
        response["Cache-Control"] = "no-cache"
        response["Pragma"] = "no-cache"
        response["Expires"] = 0
        writer = csv.writer(response, delimiter=";", quoting=csv.QUOTE_NONNUMERIC)

        object_list = context["object_list"]

        if self.queryset_values_for_formats["csv"]:
            object_list = object_list.values(*self.fields_report["csv"])

        data = [
            [list(self._headers("csv"))],
        ]
        for obj in object_list:
            wr = list(self._write_row(obj, "csv"))
            if wr[0][0] != data[-1][0][0][0]:
                data.append([wr])
            else:
                data[-1].append(wr)

        for mri, multirows in enumerate(data):
            if len(multirows[0]) == 1:
                writer.writerow(multirows[0][0])
            else:
                v = multirows[0]
                for ri, cols in enumerate(multirows[1:]):
                    for rc, cell in enumerate(cols[0]):
                        if v[rc] != cell:
                            v[rc] = f"{v[rc]}\r\n{cell}"

                row = list(
                    map(lambda i: i[0] if isinstance(i, tuple) else i, multirows[0])
                )

                writer.writerow(row)

        return response

    def render_to_xlsx(self, context):

        object_list = context["object_list"]

        if self.queryset_values_for_formats["xlsx"]:
            object_list = object_list.values(*self.fields_report["xlsx"])

        data = [
            [list(self._headers("xlsx"))],
        ]
        for obj in object_list:
            wr = list(self._write_row(obj, "xlsx"))
            if wr[0][0] != data[-1][0][0][0]:
                data.append([wr])
            else:
                data[-1].append(wr)

        output = io.BytesIO()
        wb = XlsxWorkbook(output, {"in_memory": True})

        ws = wb.add_worksheet()

        for mri, multirows in enumerate(data):
            if len(multirows[0]) == 1:
                for rc, cell in enumerate(multirows[0][0]):
                    ws.write(mri, rc, cell)
            else:
                v = multirows[0]
                for ri, cols in enumerate(multirows[1:]):
                    for rc, cell in enumerate(cols[0]):
                        if v[rc] != cell:
                            v[rc] = f"{v[rc]}\r\n{cell}"

                for rc, cell in enumerate(v):
                    ws.write(mri, rc, cell[0])
        ws.autofit()
        wb.close()

        output.seek(0)

        response = HttpResponse(
            output.read(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        response["Content-Disposition"] = (
            f'attachment; filename="portalcmj_{self.request.resolver_match.url_name}.xlsx"'
        )
        response["Cache-Control"] = "no-cache"
        response["Pragma"] = "no-cache"
        response["Expires"] = 0

        output.close()

        return response

    def _write_row(self, obj, format_result):

        for fname in self.fields_report[format_result]:

            if hasattr(self, f"hook_{fname}"):
                v = getattr(self, f"hook_{fname}")(obj)
                if isinstance(v, (tuple, list)):
                    yield v
                else:
                    yield (v, "", "")
                continue

            if isinstance(obj, dict):
                yield (obj[fname], "", "")
                continue

            fname = fname.split("__")

            v = obj
            for fp in fname:
                # print(fp)

                v = getattr(v, fp)

                if hasattr(v, "all"):
                    v = " - ".join(map(lambda x: str(x), v.all()))

            yield (v, "", "")

    def _headers(self, format_result):

        for fname in self.fields_report[format_result]:

            verbose_name = []

            if hasattr(self, f"hook_header_{fname}"):
                h = getattr(self, f"hook_header_{fname}")()
                yield h
                continue

            fname = fname.split("__")
            if fname[0] == "object":
                fname = fname[1:]

            m = self.model
            for fp in fname:

                f = m._meta.get_field(fp)

                vn = str(f.verbose_name) if hasattr(f, "verbose_name") else fp
                if f.is_relation:
                    m = f.related_model
                    if m == self.model:
                        m = f.field.model

                    if vn == fp:
                        vn = str(m._meta.verbose_name_plural)
                verbose_name.append(vn.strip())

            verbose_name = "/".join(verbose_name).strip()
            yield (f"{verbose_name}", "")

    def render_to_pdf(self, context):
        base_url = pdf_base_url(self.request)

        template_pdf = self.get_template_pdf()

        self.to_json(context, for_format="pdf")
        template = render_to_string(template_pdf, context)
        pdf_file = make_pdf(base_url=base_url, main_template=template)

        response = HttpResponse(content_type="application/pdf;")
        response["Content-Disposition"] = "inline; filename=relatorio.pdf"
        response["Cache-Control"] = "no-cache"
        response["Pragma"] = "no-cache"
        response["Expires"] = "0"
        response["Content-Length"] = len(pdf_file)
        response["Content-Type"] = "application/pdf"
        response["Content-Transfer-Encoding"] = "binary"
        response.write(pdf_file)
        return response

    def get_template_pdf(self) -> str:
        prefix = type(self).__name__
        return [
            f"relatorios/pdf/{prefix}_pdf.html",
            f"relatorios/pdf/json_to_pdf.html",
        ]
