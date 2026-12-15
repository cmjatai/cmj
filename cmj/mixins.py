import logging

import pymupdf
from crispy_forms.helper import FormHelper
from crispy_forms.layout import Div, Fieldset
from django.apps import apps
from django.conf import settings
from django.contrib import messages
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import models
from django.db.models.deletion import PROTECT
from django.http.response import HttpResponse, HttpResponseRedirect
from django.shortcuts import render
from django.template.loader import render_to_string
from django.urls.base import reverse
from django.utils import formats
from django.utils.html import conditional_escape
from django.utils.translation import gettext_lazy as _
from haystack.models import SearchResult
from model_utils.choices import Choices
from pdfminer.high_level import extract_text

from cmj.core.services.s_exportacao import (
    GeradorCsv,
    GeradorJson,
    GeradorPdf,
    GeradorXlsx,
    MontadorDoRelatorio,
    PedidoDeExportacao,
    PoliticaDeExportacao,
    VerificacaoDispensada,
    VerificacaoRecaptcha,
)
from cmj.utils import get_settings_auth_user_model, normalize, run_sql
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
    """Onde fica o plugin java de assinatura; quem o roda é o serviço de assinatura
    (``cmj/core/services/s_assinatura_pdf.py``, docs/specs/core/assinatura-pdf.md)."""

    plugin_path = (
        settings.PROJECT_DIR.child("scripts")
        .child("java")
        .child("PluginSignPortalCMJ")
        .child("jar")
        .child("PluginSignPortalCMJ.jar")
    )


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
    confirmado. Sem a chave, o Google recusaria: nem é consultado
    (INFRA-PRF-049).
    """
    import json

    import urllib3

    if not settings.GOOGLE_RECAPTCHA_SECRET_KEY:
        return False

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
    # Strategies com ``aplicar(html)``, aplicadas em ordem ao HTML antes do
    # WeasyPrint (cmj/core/services/s_html_para_pdf.py).
    ajustes_do_html = ()

    def render_to_response(self, context, **response_kwargs):
        base_url = pdf_base_url(self.request)

        context = self.get_context_data()

        template = render_to_string(self.template_name, context)
        for ajuste in self.ajustes_do_html:
            template = ajuste.aplicar(template)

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
    """Exportação do resultado da tela em CSV, XLSX, JSON e PDF
    (``docs/specs/core/saida-multiformato.md``).

    A tela declara ``formats_export``, ``fields_report`` (os campos de cada
    formato), ``queryset_values_for_formats`` e, se quiser, os ganchos
    ``hook_<campo>(obj)`` e ``hook_header_<campo>()``. Quem não tem a permissão
    ``list_`` do model passa pela verificação reCAPTCHA antes de exportar e tem
    teto de linhas no PDF. As peças vêm de ``cmj.core.services.s_exportacao`` e
    podem ser trocadas em ``get_exportacao_politica``,
    ``get_exportacao_verificacao`` e ``get_exportacao_nome``.

    ``exportacao_apelidos`` aceita parâmetros antigos da tela como pedido de um
    formato (CORE-MFO-031), e ``exportacao_com_escolha`` liga a página de
    escolha do formato em ``?exportar`` (CORE-MFO-032), com o rótulo de cada
    botão em ``exportacao_rotulos`` (CORE-MFO-034), o título de
    ``get_exportacao_titulo`` (CORE-MFO-035) e, em
    ``exportacao_formatos_de_pagina``, os formatos que trocam a página em vez
    de baixar um arquivo (CORE-MFO-036).
    """

    formats_export = "csv", "xlsx", "json"

    queryset_values_for_formats = {
        "csv": True,
        "xlsx": True,
        "json": True,
        "pdf": True,
    }

    exportacao_template_verificacao = "crud/gate.html"
    exportacao_apelidos = {}
    exportacao_com_escolha = False
    exportacao_rotulos = {}
    exportacao_formatos_de_pagina = ()

    class ValueResult(SearchResult):
        def _get_object(self):
            return None

        object = property(_get_object, SearchResult._set_object)

    # ------------------------------------------------------ peças trocáveis

    def get_exportacao_politica(self):
        return PoliticaDeExportacao.from_settings()

    def get_exportacao_verificacao(self):
        return VerificacaoRecaptcha.from_settings(confirmar=recaptcha_confirmado)

    def get_exportacao_titulo(self):
        """Título da página de escolha do formato (CORE-MFO-035)."""
        return _("Exportar %(itens)s") % {"itens": self.model._meta.verbose_name_plural}

    def get_exportacao_nome(self):
        """Nome do arquivo, sem a extensão: ``portalcmj_<nome da rota>``
        (CORE-MFO-012, 013, 014 e 017)."""
        rota = getattr(self.request, "resolver_match", None)
        nome = getattr(rota, "url_name", None) or "relatorio"
        return f"portalcmj_{nome}"

    # ------------------------------------------------------------- entrada

    def _pedido(self):
        return PedidoDeExportacao.da_requisicao(
            self.request, apelidos=self.exportacao_apelidos
        )

    def formato_da_exportacao(self):
        """O formato pedido, ou vazio (CORE-MFO-002 e 031)."""
        return self._pedido().formato

    def dispatch(self, request, *args, **kwargs):
        # CORE-MFO-032: a página de escolha do formato, para quem a tela liga
        pedido = self._pedido()
        if (
            self.exportacao_com_escolha
            and pedido.escolha
            and not pedido.formato
            and request.method == "GET"
        ):
            return self._pagina_de_exportacao(pedido, self._verificacao_exigida())

        # CORE-MFO-027: formato inválido e verificação antes do método da
        # view; o restante da cadeia de dispatch (permissões) segue depois
        barrada = self._exportacao_barrada()
        if barrada is not None:
            return barrada
        return super().dispatch(request, *args, **kwargs)

    def post(self, request, *args, **kwargs):
        """O POST da página de verificação, já aceito no ``dispatch``, segue
        pelo ``get`` da view (CORE-MFO-027)."""
        if self.formato_da_exportacao():
            return self.get(request, *args, **kwargs)
        post = getattr(super(), "post", None)
        if post is None:
            return self.http_method_not_allowed(request, *args, **kwargs)
        return post(request, *args, **kwargs)

    def create_response(self):
        """Resposta das ``SearchView`` do Haystack, que não têm ``dispatch``."""
        pedido = self._pedido()

        if not pedido.formato:
            context = self.get_context()
            context.update({"formats_export": self.formats_export})
            return render(self.request, self.template, context)

        barrada = self._exportacao_barrada()
        if barrada is not None:
            return barrada

        items = self.results.result_class(
            MultiFormatOutputMixin.ValueResult
        ).values_list("pk_i", flat=True)
        items.query.highlight = False
        ordem = list(items)

        context = {
            "object_list": self.model.objects.filter(id__in=ordem),
            # CORE-MFO-008: as linhas seguem a ordem da busca
            "exportacao_ordem": ordem,
        }
        context["title"] = self._titulo_padrao()

        barrada = self._exportacao_acima_do_teto(pedido, context["object_list"])
        if barrada is not None:
            return barrada

        return getattr(self, f"render_to_{pedido.formato}")(context)

    def render_to_response(self, context, **response_kwargs):

        context.update({"formats_export": self.formats_export})
        context["title"] = context.get("title", self._titulo_padrao())

        pedido = self._pedido()
        if not pedido.formato:
            return super().render_to_response(context, **response_kwargs)

        # a verificação já passou no dispatch; aqui só o formato, para nunca
        # chamar um render_to_<x> fora de formats_export
        barrada = self._formato_invalido(pedido)
        if barrada is not None:
            return barrada

        # CORE-MFO-006: a exportação recebe uma cópia do contexto, com as
        # listas sem o fatiamento da paginação, mesmo que a página já tenha
        # sido lida; o contexto da tela continua com a página
        exportacao = self._contexto_sem_paginacao(context)

        barrada = self._exportacao_acima_do_teto(pedido, exportacao["object_list"])
        if barrada is not None:
            return barrada

        return getattr(self, f"render_to_{pedido.formato}")(exportacao)

    @staticmethod
    def _contexto_sem_paginacao(context):
        listas = context.get("multi_object_list") or [("", context["object_list"])]
        copias = {}
        for _, lista in listas:
            copia = lista
            if hasattr(lista, "query"):
                copia = lista.all()
                copia.query.clear_limits()
            copias[id(lista)] = copia

        exportacao = dict(context)
        exportacao["multi_object_list"] = [(s, copias[id(l)]) for s, l in listas]
        objetos = context["object_list"]
        exportacao["object_list"] = copias.get(id(objetos), objetos)
        return exportacao

    # ----------------------------------------------------------- barreiras

    def _verificacao_exigida(self):
        """A verificação que o usuário precisa fazer, ou a dispensada (Null
        Object) para quem a política libera (CORE-MFO-025)."""
        verificacao = self.get_exportacao_verificacao()
        if not verificacao.exige_pagina:
            return verificacao
        if not self.get_exportacao_politica().exige_verificacao(
            self.request.user, self.model
        ):
            return VerificacaoDispensada()
        return verificacao

    def _exportacao_barrada(self):
        """A resposta que impede a exportação agora: formato inválido
        (CORE-MFO-003) ou página de verificação (CORE-MFO-025). ``None``
        deixa seguir."""
        pedido = self._pedido()
        if not pedido.formato:
            return None

        barrada = self._formato_invalido(pedido)
        if barrada is not None:
            return barrada

        verificacao = self._verificacao_exigida()
        if not verificacao.exige_pagina:
            return None

        erro = ""
        if self.request.method == "POST":
            erro = verificacao.erro(self.request)
            if not erro:
                return None
        return self._pagina_de_exportacao(pedido, verificacao, erro)

    def _formato_invalido(self, pedido):
        """CORE-MFO-003: formato fora de ``formats_export`` volta à tela com
        uma mensagem."""
        if pedido.formato in self.formats_export:
            return None
        messages.error(self.request, _("Formato de exportação inválido."))
        return HttpResponseRedirect(pedido.url_de_retorno)

    def _pagina_de_exportacao(self, pedido, verificacao, erro=""):
        """A página que envia um POST ao mesmo endereço, com os filtros na
        query string: a do reCAPTCHA de um formato (CORE-MFO-026) ou, com
        ``exportacao_com_escolha`` e ``?exportar``, a de escolha, com um botão
        por formato e o reCAPTCHA só para quem precisa (CORE-MFO-032)."""
        itens = self.model._meta.verbose_name_plural
        botoes = None
        if self.exportacao_com_escolha and pedido.escolha:
            titulo = self.get_exportacao_titulo()
            # CORE-MFO-034: o rótulo do botão é o da tela ou o formato
            botoes = [
                (formato, self.exportacao_rotulos.get(formato, formato.upper()))
                for formato in self.formats_export
            ]
            botao = ""
        else:
            formato = pedido.formato.upper()
            titulo = _("Exportar %(itens)s em %(formato)s") % {
                "itens": itens,
                "formato": formato,
            }
            botao = _("Baixar %(formato)s") % {"formato": formato}
        context = {
            "recaptcha_site_key": verificacao.chave_do_site,
            "form_action": self.request.get_full_path(),
            "error": erro,
            "recaptcha_gate_title": conditional_escape(titulo),
            "recaptcha_gate_button": botao,
            "exportacao_botoes": botoes,
            "exportacao_sem_verificacao": not verificacao.exige_pagina,
            "recaptcha_return_url": pedido.url_de_retorno,
            "recaptcha_gate_download": True,
            # CORE-MFO-036: o botão de um formato que troca a página não avisa
            # de download
            "exportacao_formatos_de_pagina": self.exportacao_formatos_de_pagina,
        }
        return render(self.request, self.exportacao_template_verificacao, context)

    def _exportacao_acima_do_teto(self, pedido, object_list):
        """CORE-MFO-029: PDF acima do teto volta à tela com um aviso."""
        politica = self.get_exportacao_politica()
        if not politica.passa_do_teto(
            pedido.formato, self.request.user, self.model, object_list
        ):
            return None
        messages.warning(
            self.request,
            _(
                "O resultado passa de %(limite)s registros, o máximo para "
                "exportar em PDF. Refine a pesquisa ou exporte em CSV, XLSX "
                "ou JSON."
            )
            % {
                "limite": formats.number_format(
                    politica.limite_pdf, force_grouping=True
                )
            },
        )
        return HttpResponseRedirect(pedido.url_de_retorno)

    # ------------------------------------------------------------ formatos

    def _titulo_padrao(self):
        return "Relatório - {}".format(self.model._meta.verbose_name_plural)

    def _relatorio(self, context, formato):
        montador = MontadorDoRelatorio(
            self.model,
            self.fields_report[formato],
            ganchos=self,
            usar_values=self.queryset_values_for_formats.get(formato, True),
        )
        return montador.montar(
            context["object_list"], ordem=context.get("exportacao_ordem")
        )

    def to_json(self, context, for_format="json"):
        json_results = self._relatorio(context, for_format).como_json()
        context.update({"json_results": json_results})
        return json_results

    def render_to_json(self, context):
        return GeradorJson().gerar(self.to_json(context), self.get_exportacao_nome())

    def render_to_csv(self, context):
        return GeradorCsv().gerar(
            self._relatorio(context, "csv"), self.get_exportacao_nome()
        )

    def render_to_xlsx(self, context):
        return GeradorXlsx().gerar(
            self._relatorio(context, "xlsx"), self.get_exportacao_nome()
        )

    def render_to_pdf(self, context):
        base_url = pdf_base_url(self.request)

        self.to_json(context, for_format="pdf")
        html = render_to_string(self.get_template_pdf(), context)
        return GeradorPdf(make_pdf).gerar_do_html(
            html, base_url, self.get_exportacao_nome()
        )

    def get_template_pdf(self) -> str:
        prefix = type(self).__name__
        return [
            f"relatorios/pdf/{prefix}_pdf.html",
            f"relatorios/pdf/json_to_pdf.html",
        ]
