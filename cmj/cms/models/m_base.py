"""Base dos registros do cms (docs/specs/cms/modelo.md, CMS-MOD-001 a 004)."""

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class Visibilidade(models.IntegerChoices):
    """Estados de visibilidade, do menos ao mais restrito."""

    PUBLICA = 0, _("Pública")
    RESTRITA = 1, _("Restrita")
    PRIVADA = 99, _("Privada")


class RegistroDoCms(models.Model):
    """Base abstrata de todo registro do cms.

    Guarda quem criou, quem alterou por último e quando (CMS-MOD-001) e, no registro
    vindo do sigad, a origem e as impressões digitais que o migrador compara
    (CMS-MOD-002). As datas não são automáticas: o migrador grava as da origem.
    """

    created = models.DateTimeField(
        verbose_name=_("criado em"), default=timezone.now, editable=False
    )
    modified = models.DateTimeField(
        verbose_name=_("alterado em"), default=timezone.now, editable=False
    )
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("criado por"),
        related_name="+",
        on_delete=models.PROTECT,
        blank=True,
        null=True,
        editable=False,
    )
    modifier = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("alterado por"),
        related_name="+",
        on_delete=models.PROTECT,
        blank=True,
        null=True,
        editable=False,
    )
    origem_papel = models.CharField(
        verbose_name=_("origem"), max_length=60, blank=True, default="", editable=False
    )
    origem_id = models.PositiveBigIntegerField(
        verbose_name=_("id de origem"), blank=True, null=True, editable=False
    )
    origem_digital = models.CharField(
        max_length=48, blank=True, default="", editable=False
    )
    projecao_digital = models.CharField(
        max_length=32, blank=True, default="", editable=False
    )

    class Meta:
        abstract = True
        constraints = [
            models.UniqueConstraint(
                fields=["origem_papel", "origem_id"],
                condition=Q(origem_id__isnull=False),
                name="%(app_label)s_%(class)s_origem_unica",
            ),
        ]

    def save(self, *args, **kwargs):
        self.clean()
        self.modified = timezone.now()
        super().save(*args, **kwargs)
