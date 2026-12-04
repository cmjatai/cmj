"""Município monitorado (docs/specs/transferegov/coleta.md, TGV-COL-005, 006, 015 e
016)."""

from django.db import models
from django.utils.translation import gettext_lazy as _

from cmj.transferegov.services.s_registros import ServicoDeRegistroDoTransferegov


class MunicipioMonitorado(models.Model):
    """Um município da abrangência. Só o serviço da abrangência grava; deixar de
    monitorar desativa, sem apagar."""

    municipio = models.OneToOneField(
        "core.Municipio",
        verbose_name=_("município"),
        related_name="monitoramento_transferegov",
        on_delete=models.PROTECT,
    )
    ativo = models.BooleanField(verbose_name=_("ativo"), default=True)
    unidades_ted = models.JSONField(
        verbose_name=_("unidades do TED"), default=list, blank=True
    )
    monitorado_desde = models.DateTimeField(
        verbose_name=_("monitorado desde"), auto_now_add=True
    )
    modificado_em = models.DateTimeField(verbose_name=_("modificado em"), auto_now=True)

    service = ServicoDeRegistroDoTransferegov()

    class Meta:
        verbose_name = _("Município monitorado")
        verbose_name_plural = _("Municípios monitorados")
        ordering = ("municipio_id",)

    def __str__(self):
        return f"{self.municipio_id}"
