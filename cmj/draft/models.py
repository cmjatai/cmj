import glob
import logging
import os
import re

from django.conf import settings
from django.core.serializers.json import DjangoJSONEncoder
from django.db import models, transaction
from django.db.models.deletion import CASCADE, PROTECT
from django.db.models.fields.json import JSONField
from django.utils.translation import gettext_lazy as _
from unipath import Path

from cmj.utils import get_settings_auth_user_model, normalize
from sapl.utils import PortalFileField

logger = logging.getLogger(__name__)


class Draft(models.Model):

    owner = models.ForeignKey(
        get_settings_auth_user_model(),
        verbose_name=_("owner"),
        related_name="+",
        on_delete=PROTECT,
    )

    created = models.DateTimeField(
        verbose_name=_("created"), editable=False, auto_now_add=True
    )

    descricao = models.TextField(
        verbose_name=_("Descrição"), blank=True, null=True, default=None
    )

    class Meta:
        # nome de quando o model era do arq; não muda (ARQ-DFT-141)
        db_table = "arq_draft"

        ordering = ("-created",)

        verbose_name = _("Draft")
        verbose_name_plural = _("Draft")

    def __str__(self):
        return self.descricao or f"Draft {self.pk}"

    def delete(self, using=None, keep_parents=False):
        root_path = Path(
            settings.MEDIA_ROOT, f"cmj/private/draftmidia/{self.owner.id}/{self.id}/"
        )
        # os arquivos só saem com o registro já fora do banco
        with transaction.atomic(using=using):
            Draft.objects.using(using).select_for_update().filter(pk=self.pk).first()
            apagados = models.Model.delete(self, using=using, keep_parents=keep_parents)
            transaction.on_commit(
                lambda: remove_files_and_folders(os.path.dirname(root_path)),
                using=using,
            )
        return apagados


def remove_files_and_folders(directory):

    list_elements = []
    try:
        list_elements = glob.glob(f"{directory}/**", recursive=True)
        list_elements_ocult = glob.glob(f"{directory}/.*", recursive=True)
        list_elements.extend(list_elements_ocult)
        list_elements.sort(reverse=True)
    except Exception as e:
        logger.error(f"Erro ao listar elementos de: {directory}. {e}")
        return

    for f in list_elements:
        try:
            if os.path.isfile(f):
                os.remove(f)
            elif os.path.isdir(f):
                os.rmdir(f)
        except Exception as e:
            logger.error(f"Erro na exclusão de: {f}. {e}")


def draftmidia_path(instance, filename):

    filename = re.sub(r"\s", "_", normalize(filename.strip()).lower())
    filename = filename.split(".")

    filename = "" if len(filename[-1]) > 4 else f".{filename[-1]}"

    str_path = "./cmj/private/%(model_name)s/%(owner)s/%(draft)s/%(filename)s"

    path = str_path % {
        "model_name": instance._meta.model_name,
        "owner": instance.draft.owner.id,
        "draft": instance.draft.id,
        "filename": f"{instance.id:09}{filename}",
    }

    return path


class DraftMidia(models.Model):

    METADATA_PDFA_NONE = 0
    METADATA_PDFA_AGND = 10
    METADATA_PDFA_PROC = 20
    METADATA_PDFA_PDFA = 99

    metadata = JSONField(
        verbose_name=_("Metadados"),
        blank=True,
        null=True,
        default=None,
        encoder=DjangoJSONEncoder,
    )

    draft = models.ForeignKey(
        Draft,
        verbose_name=_("Draft Midia"),
        related_name="draftmidia_set",
        on_delete=CASCADE,
    )

    sequencia = models.PositiveIntegerField(
        default=0,
        verbose_name=_("Sequência"),
    )

    created = models.DateTimeField(
        verbose_name=_("created"), editable=False, auto_now_add=True
    )

    arquivo = PortalFileField(
        blank=True,
        null=True,
        # storage=media_protected_storage,
        upload_to=draftmidia_path,
        verbose_name=_("Arquivo"),
        max_length=512,
    )
    # validators=[restringe_tipos_de_arquivo_midias])

    class Meta:
        # nome de quando o model era do arq; não muda (ARQ-DFT-141)
        db_table = "arq_draftmidia"

        ordering = (
            "draft",
            "sequencia",
        )

        verbose_name = _("Mídia")
        verbose_name_plural = _("Mídias")

    def delete(self, using=None, keep_parents=False):
        # os arquivos só saem com o registro já fora do banco
        with transaction.atomic(using=using):
            apagados = models.Model.delete(self, using=using, keep_parents=keep_parents)
            if self.arquivo:
                transaction.on_commit(self._apagar_arquivo, using=using)
        return apagados

    def _apagar_arquivo(self):
        self.clear_cache()
        self.arquivo.delete(save=False)

    def save(
        self, force_insert=False, force_update=False, using=None, update_fields=None
    ):

        if not self.pk and self.arquivo:
            self.clear_cache()
            arquivo = self.arquivo
            self.arquivo = None
            models.Model.save(
                self,
                force_insert=force_insert,
                force_update=force_update,
                using=using,
                update_fields=update_fields,
            )
            self.arquivo = arquivo

        return models.Model.save(
            self,
            force_insert=force_insert,
            force_update=force_update,
            using=using,
            update_fields=update_fields,
        )

    def clear_cache(self, page=None):
        try:
            fcache = glob.glob(
                f"{self.arquivo.path}-p{page:0>3}*"
                if page
                else f"{self.arquivo.path}*.png"
            )

            for f in fcache:
                os.remove(f)
        except Exception as e:
            logger.error(f"Erro ao limpar cache de: {self.arquivo.path}. {e}")
