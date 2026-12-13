import decimal
import logging
import re
import shlex
import ssl
import subprocess
import threading
from collections import defaultdict
from datetime import date, datetime, timedelta
from functools import wraps
from unicodedata import normalize as unicodedata_normalize

from bs4 import BeautifulSoup as bs4
from crispy_forms.bootstrap import Alert
from django import forms
from django.apps import apps
from django.conf import settings
from django.contrib import admin
from django.core.cache import cache
from django.core.files.storage import FileSystemStorage
from django.core.mail.backends.smtp import EmailBackend
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import connection
from django.db.models.signals import (
    m2m_changed,
    post_delete,
    post_init,
    post_migrate,
    post_save,
    pre_delete,
    pre_init,
    pre_migrate,
    pre_save,
)
from django.forms import TextInput
from django.template.loaders.filesystem import Loader
from django.urls.base import resolve
from django.utils import formats, timezone
from django.utils.functional import cached_property
from django.utils.safestring import SafeString
from django.utils.translation import gettext_lazy as _
from easy_thumbnails import source_generators
from num2words import num2words
from unipath.path import Path

from cmj.celery import app as celery_app

logger = logging.getLogger(__name__)

PERCENTAGE_VALIDATOR = [MinValueValidator(0), MaxValueValidator(100)]

media_protected_storage = FileSystemStorage(
    location=str(settings.MEDIA_PROTECTED_ROOT), base_url="DO_NOT_USE"
)


media_cache_storage = FileSystemStorage(
    location=str(settings.MEDIA_CACHE_ROOT), base_url="DO_NOT_USE"
)


def valor_por_extenso(valor):
    return num2words(valor, to="currency", lang="pt_BR")


def clear_redis_key_contains(key, contain):
    import redis

    r = redis.Redis.from_url(settings.CELERY_BROKER_URL)
    items = r.lrange(key, 0, -1)
    removeds = 0
    for i, v in enumerate(items):
        if contain.encode() in v:
            r.lrem(key, 0, v)
            removeds += 1
    return removeds


def delete_django_cache_pattern(pattern: str):
    try:
        client = cache._cache.get_client()

        pattern = pattern.strip("*")
        full_pattern = f"*{pattern}*"

        cursor = 0
        while True:
            cursor, keys = client.scan(cursor, match=full_pattern, count=100)
            if keys:
                client.unlink(*keys)
            if cursor == 0:
                break
    except Exception as e:
        logger.error(f"Erro ao deletar cache com padrão '{pattern}': {str(e)}")


def get_celery_worker_status():
    i = celery_app.control.inspect()
    reserved = i.reserved()
    availability = i.ping()
    stats = i.stats()
    registered_tasks = i.registered()
    active_tasks = i.active()
    scheduled_tasks = i.scheduled()
    result = {
        "reserved": reserved or {},
        "availability": availability or {},
        "stats": stats or {},
        "registered_tasks": registered_tasks or {},
        "active_tasks": active_tasks or {},
        "scheduled_tasks": scheduled_tasks or {},
    }
    return result


def start_task(task_name, task, eta, expires=86400, _logger=logger):

    s_tasks = get_celery_worker_status().get("scheduled_tasks", {})

    s_tasks = [
        t["request"]["name"]
        for k, v in s_tasks.items()
        for t in v
        if "request" in t and "name" in t["request"]
    ]

    if task_name not in s_tasks:
        _logger.info(f"START TRUE {task_name} {eta}")
        expires = eta + timedelta(seconds=expires)
        task.apply_async(eta=eta, expires=expires)
        return True
    _logger.info(f"START FALSE {task_name} {eta}")
    return False


def pil_image(source, exif_orientation=False, **options):
    return source_generators.pil_image(source, exif_orientation, **options)


def clear_thumbnails_cache(queryset, field, time_create=0):

    now = datetime.now()
    for r in queryset:
        assert hasattr(r, field), _("Objeto da listagem não possui o campo informado")

        if not getattr(r, field):
            continue

        path = Path(getattr(r, field).path)
        cache_files = path.parent.walk()

        for cf in cache_files:
            if cf == path:
                continue

            if time_create:
                data_arquivo = datetime.fromtimestamp(cf.mtime())

                if now - data_arquivo < timedelta(time_create):
                    continue
            cf.remove()


DECIMAL_PLACES = {i: (decimal.Decimal(10) ** -i) for i in range(0, 10)}


def quantize(
    value, decimal_places=2, rounding=decimal.ROUND_HALF_DOWN
) -> decimal.Decimal:
    return value.quantize(
        (
            DECIMAL_PLACES[decimal_places]
            if isinstance(decimal_places, int)
            else decimal_places
        ),
        rounding=rounding,
    )


def decimal2str(
    value,
    decimal_places=2,
    rounding=decimal.ROUND_HALF_DOWN,
    force_grouping=True,
    use_l10n=True,
) -> str:
    try:
        value = quantize(
            value or decimal.Decimal("0"),
            decimal_places=DECIMAL_PLACES[decimal_places],
            rounding=rounding,
        )

        return formats.number_format(
            value,
            decimal_pos=decimal_places,
            use_l10n=use_l10n,
            force_grouping=force_grouping,
        )
    except Exception as e:
        # Log the error
        logger.error(
            f"Erro ao formatar o valor {value} com {decimal_places} casas decimais. "
            f"Valor deve ser um Decimal ou um número válido. Erro: {str(e)}"
        )
        return str(value)


def str2decimal(value: str) -> decimal.Decimal:

    value = value or "0,00"

    try:
        if value and "." in value and "," in value:
            if value.rindex(",") > value.rindex("."):
                value = value.replace(".", "").replace(",", ".")
            else:
                value = value.replace(",", "")
        elif value and "," in value:
            value = value.replace(",", ".")

        value = decimal.Decimal(value)
    except:
        value = decimal.Decimal("0.00")

    return value


def normalize(txt):
    return unicodedata_normalize("NFKD", txt).encode("ASCII", "ignore").decode("ASCII")


def clean_text(text, _normalizes=None):
    txt = text
    try:
        normalizes = _normalizes or (
            (r"\t", "\n"),  # tab antes de nova linha
            (r"\n ?\d+ ?/ ?\d+ ?\n", "\n"),  # numeração de páginas
            (r"[ ]{2,}", " "),  # espaços duplos
            (r" \n", "\n"),  # espaço antes de nova linha
            # ('([^\.]|\S)\n(\S)', r'\1 \2'),
            (r"(\w)\n(.)", r"\1 \2"),  # letra antes de nova linha
            (r"(,|\.)\n(.)", r"\1 \2"),  # vírgula ou ponto antes de nova linha
            # ('()\n()', r'\1 \2'),
            (r"\n\n", "\n"),  # nova linha duplas
            (r"-\n", "-"),  # hífen no final da linha
            (r"^\n", ""),  # nova linha no início
            ("–", "-"),  # travessão para hífen
            ("•", "*"),  # bullet para asterisco
            ("[“”]", '"'),  # aspas duplas
            # ('', ''),
            # ('', ''),
            # ('', ''),
            # ('', ''),
            # ('', ''),
        )

        for regex, new in normalizes:
            search = re.search(regex, text)
            while search:
                text = re.sub(regex, new, text)
                search = re.search(regex, text)
        return text
    except:
        return txt


def get_settings_auth_user_model():
    return getattr(settings, "AUTH_USER_MODEL", "auth.User")


def register_all_models_in_admin(module_name, exceto=()):
    """``exceto``: nomes dos models que não vão para o admin do Django."""
    appname = module_name.split(".")
    appname = appname[1] if appname[0] == "cmj" else appname[0]
    app = apps.get_app_config(appname)

    for model in app.get_models():
        if model.__name__ in exceto:
            continue
        if not admin.site.is_registered(model):
            admin.site.register(model)


def from_to(start, end):
    return list(range(start, end + 1))


def make_pagination(index, num_pages):
    """Make a list of adjacent page ranges interspersed with "None"s

    The list starts with [1, 2] and end with [num_pages-1, num_pages].
    The list includes [index-1, index, index+1]
    "None"s separate those ranges and mean ellipsis (...)

    Example:  [1, 2, None, 10, 11, 12, None, 29, 30]
    """

    PAGINATION_LENGTH = 10
    if num_pages <= PAGINATION_LENGTH:
        return from_to(1, num_pages)
    else:
        if index - 1 <= 5:
            tail = [num_pages - 1, num_pages]
            head = from_to(1, PAGINATION_LENGTH - 3)
        else:
            if index + 1 >= num_pages - 3:
                tail = from_to(index - 1, num_pages)
            else:
                tail = [index - 1, index, index + 1, None, num_pages - 1, num_pages]
            head = from_to(1, PAGINATION_LENGTH - len(tail) - 1)
        return head + [None] + tail


def xstr(s):
    return "" if s is None else str(s)


def get_client_ip(request):
    x_forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR")
    if x_forwarded_for:
        ip = x_forwarded_for.split(",")[0]
    else:
        ip = request.META.get("REMOTE_ADDR")
    return ip


def get_base_url(request):
    # TODO substituir por Site.objects.get_current().domain
    # from django.contrib.sites.models import Site

    current_domain = request.get_host()
    protocol = "https" if request.is_secure() else "http"
    return "{0}://{1}".format(protocol, current_domain)


def create_barcode(value):
    """
    creates a base64 encoded barcode PNG image
    """
    """from base64 import b64encode
    from reportlab.graphics.barcode import createBarcodeDrawing

    barcode = createBarcodeDrawing('Code128',
                                   value=value,
                                   barWidth=170,
                                   height=50,
                                   fontSize=2,
                                   humanReadable=True)
    data = b64encode(barcode.asString('png'))
    return data.decode('utf-8')"""


def CHOICE_SIGNEDS():
    return [
        ("", "Ambos"),
        (1, "Documentos Com Assinatura Digital"),
        (0, "Documentos Sem Assinatura Digital"),
    ]


YES_NO_CHOICES = [(True, _("Sim")), (False, _("Não"))]


NONE_YES_NO_CHOICES = [(None, _("---------")), (True, _("Sim")), (False, _("Não"))]


def listify(function):
    @wraps(function)
    def f(*args, **kwargs):
        return list(function(*args, **kwargs))

    return f


UF = [
    ("AC", "Acre"),
    ("AL", "Alagoas"),
    ("AP", "Amapá"),
    ("AM", "Amazonas"),
    ("BA", "Bahia"),
    ("CE", "Ceará"),
    ("DF", "Distrito Federal"),
    ("ES", "Espírito Santo"),
    ("GO", "Goiás"),
    ("MA", "Maranhão"),
    ("MT", "Mato Grosso"),
    ("MS", "Mato Grosso do Sul"),
    ("MG", "Minas Gerais"),
    ("PR", "Paraná"),
    ("PB", "Paraíba"),
    ("PA", "Pará"),
    ("PE", "Pernambuco"),
    ("PI", "Piauí"),
    ("RJ", "Rio de Janeiro"),
    ("RN", "Rio Grande do Norte"),
    ("RS", "Rio Grande do Sul"),
    ("RO", "Rondônia"),
    ("RR", "Roraima"),
    ("SC", "Santa Catarina"),
    ("SE", "Sergipe"),
    ("SP", "São Paulo"),
    ("TO", "Tocantins"),
    ("EX", "Exterior"),
]

RANGE_ANOS = [(year, year) for year in range(date.today().year, 1889, -1)]

RANGE_MESES = [
    (1, "Janeiro"),
    (2, "Fevereiro"),
    (3, "Março"),
    (4, "Abril"),
    (5, "Maio"),
    (6, "Junho"),
    (7, "Julho"),
    (8, "Agosto"),
    (9, "Setembro"),
    (10, "Outubro"),
    (11, "Novembro"),
    (12, "Dezembro"),
]

RANGE_DIAS_MES = [(n, n) for n in range(1, 32)]


def intervalos_tem_intersecao(a_inicio, a_fim, b_inicio, b_fim):
    maior_inicio = max(a_inicio, b_inicio)
    menor_fim = min(a_fim, b_fim)
    return maior_inicio <= menor_fim


def texto_upload_path(instance, filename, subpath="", pk_first=False, _prefix="public"):

    filename = re.sub(r"\s", "_", normalize(filename.strip()).lower())

    prefix = _prefix

    str_path = "./cmj/%(prefix)s/%(model_name)s/" "%(subpath)s/%(pk)s/%(filename)s"

    if pk_first:
        str_path = "./cmj/%(prefix)s/%(model_name)s/" "%(pk)s/%(subpath)s/%(filename)s"

    if subpath is None:
        subpath = "_"

    path = str_path % {
        "prefix": prefix,
        "model_name": instance._meta.model_name,
        "pk": instance.pk,
        "subpath": subpath,
        "filename": filename,
    }

    return path


def period2dict(period):

    ISO8601_PERIOD_REGEX = re.compile(
        r"^(?P<sign>[+-])?"
        r"P(?!\b)"
        r"(?P<years>[0-9]+Y)?"
        r"(?P<months>[0-9]+M)?"
        r"(?P<weeks>[0-9]+W)?"
        r"(?P<days>[0-9]+D)?"
        r"((?P<separator>T)(?P<hours>[0-9]+H)?"
        r"(?P<minutes>[0-9]+M)?"
        r"(?P<seconds>[0-9]+S)?)?$"
    )

    m = ISO8601_PERIOD_REGEX.match(period)
    if not m:
        return {}
    groups = m.groupdict()

    for k, v in groups.items():
        if k not in ("separator", "sign"):
            if v is None:
                groups[k] = "0n"
            groups[k] = int(groups[k][:-1])
    return groups


def time_of_period(period):

    pd = period2dict(period)

    if not pd:
        return ""

    pd["hours"] = int(pd["hours"]) if pd["hours"] else 0

    pd["hours"] += int(pd["years"]) * 8760 if "years" in pd and pd["years"] else 0

    pd["hours"] += int(pd["months"]) * 720 if "months" in pd and pd["months"] else 0

    pd["hours"] += int(pd["weeks"]) * 168 if "weeks" in pd and pd["weeks"] else 0

    pd["hours"] += int(pd["days"]) * 24 if "days" in pd and pd["days"] else 0

    r = "{hours}{separator1}{minutes:02d}:{seconds:02d}".format(
        hours=pd["hours"] if pd["hours"] else "",
        separator1=":" if pd["hours"] else "",
        minutes=pd["minutes"],
        seconds=pd["seconds"],
    )
    seconds = pd["hours"] * 3600 + pd["minutes"] * 60 + pd["seconds"]
    return r, seconds


def run_sql(sql, params=None):
    result = []
    with connection.cursor() as cursor:
        result = cursor.execute(sql, params or [])
        try:
            result = cursor.fetchall()
        except Exception as e:
            pass
    return result

    # if settings.DEBUG:
    #    print(rows)


def get_breadcrumb_classes(context, request=None, response=None):
    if not context or not request or request.path == "/":
        return response

    from cmj.sigad.models import Classe, Documento

    # Fix: head_title deve ser inicializado antes do bloco condicional para
    # evitar NameError quando head_title_sufix já está presente no contexto.
    head_title = ""
    try:
        head_title_sufix = context.get("head_title_sufix", "")
        if not head_title_sufix and "title" in context:
            title = context.get("title", "")
            if isinstance(title, str):
                if "<" in title or ">" in title:
                    head_title = bs4(title, "html.parser").get_text()
                else:
                    head_title = title
            else:
                head_title = str(title)
        context.update(
            {
                "head_title_sufix": head_title_sufix or head_title or "",
            }
        )
    except Exception:
        pass

    obj = context.get("object", None)
    view = context.get("view", None)
    parent_object = (
        view.parent_object if view and hasattr(view, "parent_object") else None
    )

    if obj and (isinstance(obj, Classe) or isinstance(obj, Documento)):
        context.update(
            {
                "title": obj,
                "subtitle": obj.subtitle,
                "breadcrumb_classes": obj.classes_parents_and_me,
                "head_title_sufix": obj.apelido or obj.titulo,
            }
        )
        if isinstance(obj, Documento) or (
            isinstance(obj, Classe) and not obj.url_redirect
        ):
            return response

    path = request.path
    full_path = request.get_full_path()

    # Coleta candidatos de busca com deduplicação via set.
    # paths contém tanto caminhos de URL quanto nomes de view,
    # pois url_redirect suporta ambos os formatos.
    seen_candidates = set()
    paths = []

    def _add_candidate(type_path, candidate):
        if candidate and candidate not in seen_candidates:
            seen_candidates.add(candidate)
            paths.append((type_path, candidate))

    _add_candidate("fpath", full_path)
    _add_candidate("path", path)

    try:
        resolve_match = resolve(path)
        _add_candidate("view_master", str(resolve_match.view_name))
    except Exception:
        pass

    # Fix: a variável p era reutilizada como segmento E como subpath,
    # e a checagem `p in paths` comparava string contra lista de tuplas.
    # Agora percorre de trás para frente removendo o último segmento a cada
    # iteração e deduplica via seen_candidates.
    path_parts = path.split("/")
    for i in range(1, len(path_parts)):
        sub_path = "/".join(path_parts[: len(path_parts) - i])
        if not sub_path:
            continue
        try:
            resolve_match = resolve(sub_path)
            _add_candidate("view_slave", str(resolve_match.view_name))
        except Exception:
            pass

    for type_path, candidate in paths:
        classes_redirect = list(
            Classe.objects.qs_classes_publicas()
            .filter(url_redirect__istartswith=candidate)
            .select_related(
                "parent",
                "parent__parent",
                "parent__parent__parent",
                "raiz",
            )
            .order_by("-pntp", "raiz__codigo", "codigo")
        )

        full_redirects = [x for x in classes_redirect if x.url_redirect == candidate]

        if full_redirects:
            classes_redirect = full_redirects

        if classes_redirect:
            breads = classes_redirect[0].classes_parents_and_me
            if parent_object:
                breads.append(parent_object)
            if obj:
                breads.append(obj)
            context.update({"breadcrumb_classes": breads})
            if not obj and type_path != "view_slave":
                context.update(
                    {
                        "title": classes_redirect[0],
                        "subtitle": classes_redirect[0].subtitle,
                        "head_title_sufix": classes_redirect[0].apelido
                        or classes_redirect[0].titulo,
                    }
                )
            return response

    documento = Documento.objects.filter(slug=path[1:]).first()
    if documento:
        context.update(
            {"title": documento, "breadcrumb_classes": documento.classes_parents_and_me}
        )

    return response


class ProcessoExterno(object):

    returncode = None
    stdout = None
    stderr = None

    def __init__(self, cmd, logger, silent=True):
        self.cmd = cmd
        self.process = None
        self.logger = logger
        if silent:
            self.logger = lambda msg: None

    def _logger(self, msg, level="info"):
        # se logger é uma função
        if callable(self.logger):
            self.logger(msg)
        else:
            if level == "info":
                self.logger.info(msg)
            elif level == "error":
                self.logger.error(msg)
            elif level == "warning":
                self.logger.warning(msg)

    def run(self, timeout):

        argv = self.cmd
        if not isinstance(argv, str):
            argv = " ".join(argv)
        argv = shlex.split(argv)

        def target():
            self._logger("Thread started")
            self.process = subprocess.Popen(
                argv,
                shell=False,
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
            self.stdout, self.stderr = self.process.communicate()
            self.returncode = self.process.returncode
            self._logger(f"Return code: {self.returncode}")
            self._logger(f"Stderr: {self.stderr}")
            self._logger(f"Stdout: {self.stdout}")
            self._logger("Thread finished: end")

        thread = threading.Thread(target=target)
        thread.start()

        thread.join(timeout)
        if thread.is_alive():
            self._logger("Killed process")
            self.process.kill()
            return None
            # thread.join()

        return self.returncode, self.stdout, self.stderr


# logger = logging.getLogger(__name__)
# cmd = "ls -la"
# p = ProcessoExterno(cmd, logger)
# r = p.run(60)


class CmjLoader(Loader):

    def get_dirs(self):
        return self.dirs if self.dirs is not None else self.engine.dirs


class Manutencao(object):

    def desativa_signals(self, app_signal=None):

        disabled_signals = [
            pre_init,
            post_init,
            pre_save,
            post_save,
            pre_delete,
            post_delete,
            pre_migrate,
            post_migrate,
            m2m_changed,
        ]
        for s in disabled_signals:
            for r in s.receivers:
                continue
                print(r)
            s.receivers = []

        return

        for app in apps.get_app_configs():
            if not app.name.startswith("cmj") and not app.name.startswith("sapl"):
                continue

            for m in app.get_models():
                for s in disabled_signals:
                    rs = s._live_receivers(m)
                    if rs:
                        for r in rs:
                            if s.disconnect(receiver=r, sender=m):
                                print(m, s, r)

    def desativa_auto_now(self):
        from cmj.core.models import AuditLog

        for app in apps.get_app_configs():

            if not app.name.startswith("cmj") and not app.name.startswith("sapl"):
                continue

            for m in app.get_models():
                if m == AuditLog:
                    continue

                for f in m._meta.get_fields():
                    dua = f
                    # print(dua)

                    if hasattr(dua, "auto_now"):
                        dua._auto_now = dua.auto_now
                        dua.auto_now = False

                    if hasattr(dua, "auto_now_add"):
                        dua._auto_now_add = dua.auto_now_add
                        dua.auto_now_add = False

    def ativa_auto_now(self):
        from cmj.core.models import AuditLog

        for app in apps.get_app_configs():

            if not app.name.startswith("cmj") and not app.name.startswith("sapl"):
                continue

            for m in app.get_models():
                if m == AuditLog:
                    continue

                for f in m._meta.get_fields():
                    dua = f
                    # print(dua)

                    if hasattr(dua, "_auto_now"):
                        dua.auto_now = dua._auto_now

                    if hasattr(dua, "_auto_now_add"):
                        dua.auto_now_add = dua._auto_now_add


class DisableSignals(object):
    def __init__(self, disabled_signals=None):
        self.stashed_signals = defaultdict(list)
        self.disabled_signals = disabled_signals or [
            pre_init,
            post_init,
            pre_save,
            post_save,
            pre_delete,
            post_delete,
            pre_migrate,
            post_migrate,
            m2m_changed,
        ]

    def __enter__(self):
        for signal in self.disabled_signals:
            self.disconnect(signal)

    def __exit__(self, exc_type, exc_val, exc_tb):
        keys = list(self.stashed_signals.keys())
        for signal in keys:
            self.reconnect(signal)

    def disconnect(self, signal):
        self.stashed_signals[signal] = signal.receivers
        signal.receivers = []

    def reconnect(self, signal):
        signal.receivers = self.stashed_signals.get(signal, [])
        del self.stashed_signals[signal]
        signal.sender_receivers_cache.clear()


class TimeExecution(object):
    def __init__(self, print_date=False, label="TimeExecution"):
        self.print_date = print_date
        self.label = label

    def __enter__(self):
        self.start = timezone.localtime()
        if self.print_date:
            print(self.label)
            print(self.start)
        logger.debug(f"TimeExecution: {str(self.start)}")

    def __exit__(self, exc_type, exc_val, exc_tb):
        end = timezone.localtime()
        if self.print_date:
            print(end)
        logger.debug(f"TimeExecution: {str(end - self.start)}")


class CmjEmailBackend(EmailBackend):

    @cached_property
    def ssl_context(self):
        if self.ssl_certfile or self.ssl_keyfile:
            ssl_context = ssl.SSLContext(protocol=ssl.PROTOCOL_TLS_CLIENT)
            ssl_context.load_cert_chain(self.ssl_certfile, self.ssl_keyfile)
            return ssl_context
        else:
            ssl_context = ssl.create_default_context()
            ssl_context.check_hostname = False
            ssl_context.verify_mode


class AlertSafe(Alert):

    def __init__(
        self,
        content,
        dismiss=True,
        block=False,
        css_id=None,
        css_class=None,
        template=None,
        **kwargs,
    ):
        super().__init__(
            SafeString(content), dismiss, block, css_id, css_class, template, **kwargs
        )


class DecimalInput(TextInput):

    def get_context(self, name, value, attrs):
        context = TextInput.get_context(self, name, value, attrs)
        widget = context.get("widget", None)
        attrs = widget.get("attrs", None) if widget else None
        if attrs:
            css_class = attrs.get("class", "")
            attrs.update({"class": f"{css_class} text-right"})
        return context


class DecimalField(forms.DecimalField):
    widget = DecimalInput

    def to_python(self, value):
        if value and "." in value and "," in value:
            if value.rindex(",") > value.rindex("."):
                value = value.replace(".", "").replace(",", ".")
            else:
                value = value.replace(",", "")
        elif value and "," in value:
            value = value.replace(",", ".")

        value = forms.DecimalField.to_python(self, value)
        return value
