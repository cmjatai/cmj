import inspect
import logging

from django.conf import settings
from django.contrib.contenttypes.models import ContentType
from django.core.cache import cache
from django.core.cache.utils import make_template_fragment_key
from django.db.models.fields import TextField
from django.db.models.signals import post_delete, post_migrate, post_save, pre_save
from django.db.utils import DEFAULT_DB_ALIAS
from django.dispatch import receiver
from django.utils.translation import gettext_lazy as _

from sapl.base.models import Autor, CasaLegislativa
from sapl.base.models import TipoAutor as modelTipoAutor
from sapl.base.services.s_casa_legislativa import CacheDaCasaLegislativa
from sapl.materia.models import Tramitacao
from sapl.protocoloadm.models import TramitacaoAdministrativo
from sapl.sanitize import sanitize_field
from sapl.utils import get_base_url, models_with_gr_for_model

from .tasks import task_envia_email_tramitacao

logger = logging.getLogger(__name__)

_text_fields_cache = {}
PORTALCMJ_APP_LABELS = frozenset(
    app.rsplit(".", 1)[-1] for app in settings.BUSINESS_APPS
)


def get_text_fields(model):
    try:
        return _text_fields_cache[model]
    except KeyError:
        fields = [f.name for f in model._meta.fields if isinstance(f, TextField)]
        _text_fields_cache[model] = fields
        return fields


@receiver(pre_save, dispatch_uid="signal_sanitize_textfields_pre_save_signal")
def signal_sanitize_textfields_pre_save_signal(sender, instance, **kwargs):
    """Remove HTML/JavaScript perigoso de todo TextField dos modelos do SAPL e do Portal CMJ.

    Cobre forms, a API do autoapi, o admin e o shell num único ponto.
    Ver sapl.sanitize para as políticas por campo.
    """
    # loaddata (inclusive dentro de migrations) grava o objeto literalmente
    if kwargs.get("raw"):
        return
    if sender._meta.app_label not in PORTALCMJ_APP_LABELS:
        return

    for fieldname in get_text_fields(sender):
        value = getattr(instance, fieldname, None)
        if not value:
            continue
        sanitized = sanitize_field(sender, fieldname, value, instance=instance)
        if sanitized != value:
            setattr(instance, fieldname, sanitized)


@receiver([post_save, post_delete])
def signal_materia_materialegislativa_disable_cache(sender, **kwargs):
    if sender and hasattr(sender, "_meta"):
        if sender._meta.app_label in ("materia", "sessao", "norma"):
            try:

                # keys com cache semanal

                key = make_template_fragment_key("portalcmj_tc_pesquisar_materia")
                cache.delete(key)

                inst = kwargs.get("instance", {})
                inst_original = inst
                if inst:
                    if hasattr(inst, "materia_id") and inst.materia_id:
                        inst = inst.materia_id
                    elif (
                        hasattr(inst, "materia")
                        and inst.materia
                        and hasattr(inst.materia, "id")
                    ):
                        inst = inst.materia.id
                    elif (
                        hasattr(inst, "materia_principal")
                        and inst.materia_principal
                        and hasattr(inst.materia_principal, "id")
                    ):
                        inst = inst.materia_principal.id
                    elif (
                        hasattr(inst, "materia_anexada")
                        and inst.materia_anexada
                        and hasattr(inst.materia_anexada, "id")
                    ):
                        inst = inst.materia_anexada.id
                    elif hasattr(inst, "id"):
                        inst = inst.id
                    else:
                        inst = None

                    if inst:
                        key = make_template_fragment_key("m.ml.l", [inst])
                        cache.delete(key)

                    # Anexada afeta o cartão das duas pontas da relação
                    anexada_id = getattr(inst_original, "materia_anexada_id", None)
                    if anexada_id and anexada_id != inst:
                        cache.delete(make_template_fragment_key("m.ml.l", [anexada_id]))

            except Exception as e:
                # logger.error(
                #    "Erro ao tentar invalidar cache de matéria: {}".format(e))
                pass


# Alterar ou excluir o cadastro da casa limpa o casa_cache() (V8-SHELL-063).
_cache_da_casa = CacheDaCasaLegislativa.from_settings()
for _nome, _sinal in (("post_save", post_save), ("post_delete", post_delete)):
    _sinal.connect(
        _cache_da_casa.invalidar,
        sender=CasaLegislativa,
        weak=False,
        dispatch_uid=f"casa_legislativa_invalida_cache_{_nome}",
    )


@receiver(post_save, sender=Tramitacao)
@receiver(post_save, sender=TramitacaoAdministrativo)
def signal_materia_tramitacao(sender, **kwargs):

    tramitacao = kwargs.get("instance")

    if isinstance(tramitacao, Tramitacao):
        tipo = "materia"
        doc_mat = tramitacao.materia
    else:
        tipo = "documento"
        doc_mat = tramitacao.documento

    pilha_de_execucao = inspect.stack()
    for i in pilha_de_execucao:
        if i.function == "migrate":
            return
        request = i.frame.f_locals.get("request", None)
        if request:
            break

    if not request:
        logger.warning("Email não enviado, objeto request é None.")
        return

    kwargs = {
        "base_url": get_base_url(request),
        "tipo": tipo,
        "doc_mat_id": doc_mat.id,
        "tramitacao_status_id": tramitacao.status.id,
        "tramitacao_unidade_tramitacao_destino_id": tramitacao.unidade_tramitacao_destino.id,
    }

    task_envia_email_tramitacao.delay(kwargs)


@receiver(post_delete, sender=Tramitacao)
@receiver(post_delete, sender=TramitacaoAdministrativo)
def status_tramitacao_materia(sender, instance, **kwargs):
    if sender == Tramitacao:
        if instance.status.indicador == "F":
            materia = instance.materia
            materia.em_tramitacao = True
            materia.save()
    elif sender == TramitacaoAdministrativo:
        if instance.status.indicador == "F":
            documento = instance.documento
            documento.tramitacao = True
            documento.save()


@receiver(post_migrate, dispatch_uid="signal_cria_models_tipo_autor")
def signal_cria_models_tipo_autor(
    app_config=None, verbosity=2, interactive=True, using=DEFAULT_DB_ALIAS, **kwargs
):

    models = models_with_gr_for_model(Autor)

    print(
        "\n\033[93m\033[1m{}\033[0m".format(
            _("Atualizando registros TipoAutor do SAPL:")
        )
    )
    TipoAutor = modelTipoAutor
    for model in models:
        content_type = ContentType.objects.get_for_model(model)
        tipo_autor = TipoAutor.objects.filter(content_type=content_type.id).exists()

        if tipo_autor:
            msg1 = "Carga de {} não efetuada.".format(TipoAutor._meta.verbose_name)
            msg2 = " Já Existe um {} {} relacionado...".format(
                TipoAutor._meta.verbose_name, model._meta.verbose_name
            )
            msg = "  {}{}".format(msg1, msg2)
        else:
            novo_autor = TipoAutor()
            novo_autor.content_type_id = content_type.id
            novo_autor.descricao = model._meta.verbose_name
            novo_autor.save()
            msg1 = "Carga de {} efetuada.".format(TipoAutor._meta.verbose_name)
            msg2 = " {} {} criado...".format(
                TipoAutor._meta.verbose_name, content_type.model
            )
            msg = "  {}{}".format(msg1, msg2)
        print(msg)

    # Disconecta função para evitar a chamada repetidas vezes.
    post_migrate.disconnect(dispatch_uid="signal_cria_models_tipo_autor")
