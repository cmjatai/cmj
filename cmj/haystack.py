import logging

from celery_haystack.signals import CelerySignalProcessor
from django.apps import apps
from django.conf import settings
from django.core import serializers
from django.db.models.base import Model
from haystack.constants import DEFAULT_ALIAS
from haystack.routers import DefaultRouter

from cmj.diarios.models import DiarioOficial
from cmj.sigad.models import Documento
from sapl.materia.models import DocumentoAcessorio, MateriaLegislativa
from sapl.norma.models import NormaJuridica
from sapl.protocoloadm.models import DocumentoAdministrativo
from sapl.sessao.models import SessaoPlenaria

logger = logging.getLogger(__name__)

MODELS_SOLR_DEFAULT = (
    DiarioOficial,
    Documento,
    DocumentoAdministrativo,
    DocumentoAcessorio,
    MateriaLegislativa,
    NormaJuridica,
    SessaoPlenaria,
)

# Os dos módulos opcionais deste servidor, cada um na conexão do módulo
# (docs/specs/infra/perfis.md)
MODELS_SOLR_DOS_MODULOS = tuple(
    (apps.get_model(nome), modulo.conexao_do_solr)
    for modulo in settings.MODULOS_ATIVOS
    for nome in modulo.models_no_solr
)

CONEXAO_DO_MODEL = (
    *((model, DEFAULT_ALIAS) for model in MODELS_SOLR_DEFAULT),
    *MODELS_SOLR_DOS_MODULOS,
)


class CelerySignalProcessor(CelerySignalProcessor):

    def enqueue_save(self, sender, instance, **kwargs):

        if not any(sender == model for model, conexao in CONEXAO_DO_MODEL):
            return

        action = "update"
        if isinstance(instance, Documento):
            if instance.visibilidade != Documento.STATUS_PUBLIC:
                action = "delete"

        update_fields = kwargs.get("update_fields", []) or []
        if "checkcheck" in update_fields and len(update_fields) == 1:
            return

        return self.enqueue(action, instance, sender, **kwargs)

    def enqueue_delete(self, sender, instance, **kwargs):
        return self.enqueue("delete", instance, sender, **kwargs)


class CmjDefaultRouter(DefaultRouter):

    def for_write(self, **hints):
        return self.for_rw(**hints)

    def for_read(self, **hints):
        return self.for_rw(**hints)

    def for_rw(self, **hints):
        # logger.debug(hints)
        if not hints:
            return DEFAULT_ALIAS

        if "instance" in hints:
            return self.conexao_do_model(hints["instance"]._meta.model)
        elif "index" in hints:
            return self.conexao_do_model(hints["index"].model)
        elif "models" in hints:
            m = hints["models"]
            if m and not isinstance(m, Model):
                m = m[0]
            return self.conexao_do_model(m)
        return DEFAULT_ALIAS

    @staticmethod
    def conexao_do_model(m):
        for model, conexao in CONEXAO_DO_MODEL:
            if m == model:
                return conexao
        return None
