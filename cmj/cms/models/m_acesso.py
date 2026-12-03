"""Regra de acesso (docs/specs/cms/modelo.md, CMS-MOD-090 e 091)."""

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from cmj.cms.models.m_base import RegistroDoCms
from cmj.cms.services.s_acesso import ServicoDaRegraDeAcesso


class RegraDeAcesso(RegistroDoCms):
    """Liga um usuário a uma seção ou a uma página. Na seção, vale para ela, para as
    que estão abaixo e para as páginas de todas elas."""

    class Papel(models.TextChoices):
        LEITOR = "leitor", _("Leitor")
        EDITOR = "editor", _("Editor")

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("usuário"),
        related_name="regras_de_acesso_do_cms",
        on_delete=models.CASCADE,
    )
    secao = models.ForeignKey(
        "cms.Secao",
        verbose_name=_("seção"),
        related_name="regras_de_acesso",
        on_delete=models.CASCADE,
        blank=True,
        null=True,
    )
    pagina = models.ForeignKey(
        "cms.Pagina",
        verbose_name=_("página"),
        related_name="regras_de_acesso",
        on_delete=models.CASCADE,
        blank=True,
        null=True,
    )
    papel = models.CharField(
        verbose_name=_("papel"),
        max_length=10,
        choices=Papel.choices,
        default=Papel.LEITOR,
    )

    class Meta(RegistroDoCms.Meta):
        verbose_name = _("Regra de acesso")
        verbose_name_plural = _("Regras de acesso")
        ordering = ("id",)
        constraints = RegistroDoCms.Meta.constraints + [
            models.CheckConstraint(
                condition=Q(secao__isnull=False, pagina__isnull=True)
                | Q(secao__isnull=True, pagina__isnull=False),
                name="cms_regradeacesso_um_alvo",
            ),
            models.UniqueConstraint(
                fields=["usuario", "secao", "papel"],
                condition=Q(secao__isnull=False),
                name="cms_regradeacesso_unica_na_secao",
            ),
            models.UniqueConstraint(
                fields=["usuario", "pagina", "papel"],
                condition=Q(pagina__isnull=False),
                name="cms_regradeacesso_unica_na_pagina",
            ),
        ]

    service = ServicoDaRegraDeAcesso()

    def __str__(self):
        return f"{self.papel} {self.secao_id or self.pagina_id}"
