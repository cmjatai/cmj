"""Destaque e item de destaque (docs/specs/cms/modelo.md, CMS-MOD-080 e 081;
docs/specs/cms/capa-destaques.md, CMS-CAP-001 a 003)."""

from django.db import models
from django.utils.translation import gettext_lazy as _

from cmj.cms.models.m_base import RegistroDoCms
from cmj.cms.services.s_leitura import ServicoDoDestaque, ServicoDoItemDeDestaque


class Destaque(RegistroDoCms):
    """Lista nomeada e ordenada de páginas, escolhida à mão, achada pela chave."""

    chave = models.SlugField(verbose_name=_("chave"), max_length=60, unique=True)
    titulo = models.CharField(verbose_name=_("título"), max_length=250)

    class Meta(RegistroDoCms.Meta):
        verbose_name = _("Destaque")
        verbose_name_plural = _("Destaques")
        ordering = ("chave",)

    service = ServicoDoDestaque()

    def __str__(self):
        return self.titulo or self.chave


class ItemDeDestaque(RegistroDoCms):
    destaque = models.ForeignKey(
        Destaque,
        verbose_name=_("destaque"),
        related_name="itens",
        on_delete=models.CASCADE,
    )
    pagina = models.ForeignKey(
        "cms.Pagina",
        verbose_name=_("página"),
        related_name="itens_de_destaque",
        on_delete=models.CASCADE,
    )
    ordem = models.PositiveIntegerField(verbose_name=_("ordem"), default=0)

    class Meta(RegistroDoCms.Meta):
        verbose_name = _("Item de destaque")
        verbose_name_plural = _("Itens de destaque")
        ordering = ("destaque", "ordem", "id")
        constraints = RegistroDoCms.Meta.constraints + [
            models.UniqueConstraint(
                fields=["destaque", "pagina"], name="cms_itemdedestaque_pagina_unica"
            ),
            models.UniqueConstraint(
                fields=["destaque", "ordem"], name="cms_itemdedestaque_ordem_unica"
            ),
        ]

    service = ServicoDoItemDeDestaque()

    def __str__(self):
        return f"{self.destaque_id}: {self.ordem}"
