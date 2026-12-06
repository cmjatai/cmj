"""Trilha de rota (docs/specs/cms/modelo.md, CMS-MOD-070, 071 e 073;
docs/specs/cms/trilhas.md, CMS-TRI-001 a 004)."""

from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from cmj.cms.services.s_trilha_registro import ServicoDaTrilhaDeRota


class TrilhaDeRota(models.Model):
    """Diz, para uma rota ou para um namespace inteiro, sob qual item de navegação a
    tela se pendura. É próprio do cms: não tem origem no sigad, e o migrador não o
    altera."""

    class Alcance(models.TextChoices):
        ROTA = "rota", _("Rota")
        NAMESPACE = "namespace", _("Namespace")

    alcance = models.CharField(
        verbose_name=_("alcance"),
        max_length=10,
        choices=Alcance.choices,
        default=Alcance.ROTA,
    )
    nome = models.CharField(verbose_name=_("rota ou namespace"), max_length=200)
    parametros = models.CharField(
        verbose_name=_("parâmetros"),
        max_length=500,
        blank=True,
        default="",
        help_text=_("Pares chave=valor, ligados por &. Opcional."),
    )
    ancora = models.ForeignKey(
        "cms.ItemDeNavegacao",
        verbose_name=_("âncora"),
        related_name="trilhas",
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        help_text=_(
            "Item de navegação sob o qual a tela fica. Vazio: direto no Início."
        ),
    )
    rotulo = models.CharField(
        verbose_name=_("rótulo"),
        max_length=250,
        blank=True,
        default="",
        help_text=_("Substitui o título da tela na trilha. Opcional."),
    )
    ativo = models.BooleanField(verbose_name=_("ativo"), default=True)
    created = models.DateTimeField(
        verbose_name=_("criado em"), default=timezone.now, editable=False
    )
    modified = models.DateTimeField(
        verbose_name=_("alterado em"), auto_now=True, editable=False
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

    class Meta:
        verbose_name = _("Trilha de rota")
        verbose_name_plural = _("Trilhas de rota")
        ordering = ("nome", "parametros")
        constraints = [
            models.UniqueConstraint(
                fields=["alcance", "nome", "parametros"],
                name="cms_trilhaderota_unica",
            ),
        ]

    service = ServicoDaTrilhaDeRota()

    def __str__(self):
        return f"{self.nome}?{self.parametros}" if self.parametros else self.nome
