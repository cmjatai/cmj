"""Tipos de zona e zonas (docs/specs/zoneamento/dados.md, ZON-DAD-003 a 005 e 010)."""

from django.db import models
from django.utils.translation import gettext_lazy as _

from cmj.zoneamento.services.s_registros import ServicoDeRegistroDoZoneamento


class TipoDeZona(models.Model):
    """A sigla da lei, como ZR-01 ou ZE, com a cor do mapa."""

    class Grupo(models.TextChoices):
        ARTIGO_5 = "art5", _("Art. 5º da Lei 3.068/2010")
        OUTRAS_LEIS = "outras", _("Outras leis")

    sigla = models.CharField(verbose_name=_("sigla"), max_length=10, unique=True)
    nome = models.CharField(verbose_name=_("nome"), max_length=120)
    ordem = models.PositiveSmallIntegerField(verbose_name=_("ordem"))
    cor = models.CharField(
        verbose_name=_("cor"),
        max_length=40,
        help_text=_("Nome do token de cor do design system."),
    )
    grupo = models.CharField(
        verbose_name=_("grupo"),
        max_length=10,
        choices=Grupo.choices,
        default=Grupo.ARTIGO_5,
    )

    service = ServicoDeRegistroDoZoneamento()

    class Meta:
        verbose_name = _("Tipo de zona")
        verbose_name_plural = _("Tipos de zona")
        ordering = ("ordem",)

    def __str__(self):
        return f"{self.sigla} - {self.nome}"


class Zona(models.Model):
    """Uma área com um tipo e o dispositivo da lei que a cria. A faixa é a zona criada por
    exclusão dentro do memorial de outra."""

    tipo = models.ForeignKey(
        TipoDeZona,
        verbose_name=_("tipo"),
        related_name="zonas",
        on_delete=models.PROTECT,
    )
    nome = models.CharField(verbose_name=_("nome"), max_length=160)
    slug = models.SlugField(
        verbose_name=_("endereço curto"), max_length=80, unique=True
    )
    ordem = models.PositiveSmallIntegerField(verbose_name=_("ordem"))
    faixa = models.BooleanField(verbose_name=_("faixa por exclusão"), default=False)
    citacao = models.CharField(
        verbose_name=_("via ou área citada"),
        max_length=120,
        blank=True,
        help_text=_("Como o texto da lei cita a faixa; serve para achar o trecho."),
    )
    # SET_NULL: o zoneamento não impede a edição do texto na compilação (ZON-DAD-004)
    dispositivo = models.ForeignKey(
        "compilacao.Dispositivo",
        verbose_name=_("dispositivo da lei"),
        related_name="+",
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
    )
    recortavel = models.BooleanField(
        verbose_name=_("reparte a cidade"),
        default=True,
        help_text=_(
            "Perde a área que outra zona ganha; desmarcada, é desenhada por cima das "
            "outras."
        ),
    )
    criada_em = models.ForeignKey(
        "zoneamento.ArquivoDeZoneamento",
        verbose_name=_("criada na revisão do arquivo"),
        related_name="zonas_criadas",
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
    )

    service = ServicoDeRegistroDoZoneamento()

    class Meta:
        verbose_name = _("Zona")
        verbose_name_plural = _("Zonas")
        ordering = ("tipo__ordem", "ordem")

    def __str__(self):
        return self.nome
