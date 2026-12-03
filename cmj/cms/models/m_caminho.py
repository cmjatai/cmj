"""Caminho: cada endereço público do CMS (docs/specs/cms/modelo.md, CMS-MOD-020 a 026)."""

from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower
from django.utils.translation import gettext_lazy as _

from cmj.cms.models.m_base import RegistroDoCms
from cmj.cms.services.s_leitura import ServicoDoCaminho


class Caminho(RegistroDoCms):
    """Um endereço e o que ele abre: uma seção, uma página, uma mídia, um álbum do
    acervo ou um destino de redirecionamento. O endereço é guardado sem a barra
    inicial."""

    endereco = models.CharField(verbose_name=_("endereço"), max_length=500)
    canonico = models.BooleanField(verbose_name=_("canônico"), default=True)
    secao = models.ForeignKey(
        "cms.Secao",
        verbose_name=_("seção"),
        related_name="caminhos",
        on_delete=models.CASCADE,
        blank=True,
        null=True,
    )
    pagina = models.ForeignKey(
        "cms.Pagina",
        verbose_name=_("página"),
        related_name="caminhos",
        on_delete=models.CASCADE,
        blank=True,
        null=True,
    )
    midia = models.ForeignKey(
        "cms.Midia",
        verbose_name=_("mídia"),
        related_name="caminhos",
        on_delete=models.CASCADE,
        blank=True,
        null=True,
    )
    album = models.ForeignKey(
        "cms.Album",
        verbose_name=_("álbum"),
        related_name="caminhos",
        on_delete=models.CASCADE,
        blank=True,
        null=True,
    )
    destino = models.CharField(
        verbose_name=_("destino do redirecionamento"),
        max_length=500,
        blank=True,
        default="",
    )
    permanente = models.BooleanField(
        verbose_name=_("redirecionamento permanente"), default=False
    )

    class Meta(RegistroDoCms.Meta):
        verbose_name = _("Caminho")
        verbose_name_plural = _("Caminhos")
        ordering = ("endereco",)
        # O banco garante o endereço único, sem distinguir maiúsculas, um alvo só por
        # caminho e um canônico só por alvo (CMS-MOD-020 a 022 e 100).
        constraints = RegistroDoCms.Meta.constraints + [
            models.UniqueConstraint(
                Lower("endereco"), name="cms_caminho_endereco_unico"
            ),
            models.CheckConstraint(
                condition=(
                    Q(secao__isnull=False)
                    & Q(pagina__isnull=True)
                    & Q(midia__isnull=True)
                    & Q(album__isnull=True)
                    & Q(destino="")
                )
                | (
                    Q(secao__isnull=True)
                    & Q(pagina__isnull=False)
                    & Q(midia__isnull=True)
                    & Q(album__isnull=True)
                    & Q(destino="")
                )
                | (
                    Q(secao__isnull=True)
                    & Q(pagina__isnull=True)
                    & Q(midia__isnull=False)
                    & Q(album__isnull=True)
                    & Q(destino="")
                )
                | (
                    Q(secao__isnull=True)
                    & Q(pagina__isnull=True)
                    & Q(midia__isnull=True)
                    & Q(album__isnull=False)
                    & Q(destino="")
                )
                | (
                    Q(secao__isnull=True)
                    & Q(pagina__isnull=True)
                    & Q(midia__isnull=True)
                    & Q(album__isnull=True)
                    & ~Q(destino="")
                ),
                name="cms_caminho_um_alvo_so",
            ),
            models.UniqueConstraint(
                fields=["secao"],
                condition=Q(canonico=True, secao__isnull=False),
                name="cms_caminho_canonico_unico_da_secao",
            ),
            models.UniqueConstraint(
                fields=["pagina"],
                condition=Q(canonico=True, pagina__isnull=False),
                name="cms_caminho_canonico_unico_da_pagina",
            ),
            models.UniqueConstraint(
                fields=["midia"],
                condition=Q(canonico=True, midia__isnull=False),
                name="cms_caminho_canonico_unico_da_midia",
            ),
            models.UniqueConstraint(
                fields=["album"],
                condition=Q(canonico=True, album__isnull=False),
                name="cms_caminho_canonico_unico_do_album",
            ),
        ]

    service = ServicoDoCaminho()

    def __str__(self):
        return self.endereco
