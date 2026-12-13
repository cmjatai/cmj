"""Desenhos das zonas (docs/specs/zoneamento/dados.md, ZON-DAD-006 a 008;
docs/specs/zoneamento/atualizacao.md, ZON-ATU-051 e 052)."""

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from cmj.zoneamento.models.m_zona import Zona
from cmj.zoneamento.services.s_desenho import ServicoDoDesenho


class DesenhoDaZona(models.Model):
    """Uma versão do polígono de uma zona. Publicar outra marca esta como substituída;
    nenhuma é apagada nem tem a geometria alterada."""

    class Origem(models.TextChoices):
        BASE = "base", _("Desenho em CAD da Prefeitura")
        COORDENADAS = "coordenadas", _("Coordenadas da lei")
        MEMORIAL = "memorial", _("Vias do memorial")
        MAPA = "mapa", _("Mapa da Prefeitura em PDF")
        ARQUIVO = "arquivo", _("Arquivo enviado")

    class Situacao(models.TextChoices):
        RASCUNHO = "rascunho", _("Rascunho")
        PUBLICADO = "publicado", _("Publicado")
        SUBSTITUIDO = "substituido", _("Substituído")

    class Conferencia(models.TextChoices):
        EM_CONFERENCIA = "em_conferencia", _("Em conferência")
        CONFERIDA = "conferida", _("Conferida")
        DIVERGENTE = "divergente", _("Divergente")

    zona = models.ForeignKey(
        Zona,
        verbose_name=_("zona"),
        related_name="desenhos",
        on_delete=models.PROTECT,
    )
    geometria = models.JSONField(
        verbose_name=_("geometria"),
        help_text=_("MultiPolygon em GeoJSON, longitude e latitude SIRGAS 2000."),
    )
    pintura = models.JSONField(
        verbose_name=_("área pintada"),
        blank=True,
        null=True,
        help_text=_(
            "A parte que pinta por cima das outras zonas; vazio é a geometria inteira."
        ),
    )
    prevalece = models.JSONField(
        verbose_name=_("área dada por arquivo"),
        blank=True,
        null=True,
        help_text=_(
            "Ali a zona pinta desde a publicação, mesmo onde a redação de outra é mais "
            "nova que a dela (ZON-ATU-039)."
        ),
    )
    hectares = models.DecimalField(
        verbose_name=_("área em hectares"), max_digits=10, decimal_places=1, default=0
    )
    origem = models.CharField(
        verbose_name=_("origem"), max_length=12, choices=Origem.choices
    )
    fonte = models.CharField(verbose_name=_("fonte"), max_length=255)
    leis_aplicadas = models.JSONField(
        verbose_name=_("leis aplicadas sobre a base"), default=list, blank=True
    )
    impressao_digital = models.CharField(
        verbose_name=_("impressão digital do texto"), max_length=64, blank=True
    )
    situacao = models.CharField(
        verbose_name=_("situação"),
        max_length=12,
        choices=Situacao.choices,
        default=Situacao.RASCUNHO,
    )
    conferencia = models.CharField(
        verbose_name=_("conferência"),
        max_length=16,
        choices=Conferencia.choices,
        default=Conferencia.EM_CONFERENCIA,
    )
    observacao = models.TextField(verbose_name=_("observação"), blank=True)
    impressao_conferida = models.CharField(
        verbose_name=_("impressão digital do texto conferido"),
        max_length=64,
        blank=True,
        default="",
        # a versão anterior, se voltar com o banco já migrado, grava sem esta coluna
        db_default="",
        help_text=_("Vazio enquanto ninguém conferiu o desenho."),
    )
    conferido_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("conferido por"),
        related_name="+",
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
    )
    conferido_em = models.DateTimeField(
        verbose_name=_("conferido em"), blank=True, null=True
    )
    anotado_em = models.DateTimeField(
        verbose_name=_("anotado em"),
        blank=True,
        null=True,
        help_text=_(
            "A última vez que uma pessoa mexeu na conferência ou na observação. Vazio: as "
            "duas são dos dados do sistema (ZON-ATU-056)."
        ),
    )
    criado_em = models.DateTimeField(verbose_name=_("criado em"), auto_now_add=True)
    modificado_em = models.DateTimeField(verbose_name=_("modificado em"), auto_now=True)
    publicado_em = models.DateTimeField(
        verbose_name=_("publicado em"), blank=True, null=True
    )

    service = ServicoDoDesenho()

    class Meta:
        verbose_name = _("Desenho da zona")
        verbose_name_plural = _("Desenhos das zonas")
        ordering = ("zona", "-criado_em")
        constraints = [
            models.UniqueConstraint(
                fields=("zona",),
                condition=models.Q(situacao="publicado"),
                name="zoneamento_um_desenho_publicado",
            )
        ]

    def __str__(self):
        return f"{self.zona} ({self.get_situacao_display()})"

    @property
    def impressao_valida(self):
        """A do texto com que o desenho foi comparado por último: o que uma pessoa conferiu
        ou, antes disso, o de quando ele foi feito (ZON-ATU-052)."""
        return self.impressao_conferida or self.impressao_digital
