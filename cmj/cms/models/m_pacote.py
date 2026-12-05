"""O pacote das fotos de uma galeria ou de um álbum do acervo
(docs/specs/cms/pacote-galeria.md)."""

from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from cmj.cms.models.m_base import RegistroDoCms
from cmj.cms.services.s_leitura import ServicoDoPacote


class Pacote(RegistroDoCms):
    """O pacote de um alvo, página ou álbum do acervo: um por alvo. Vale enquanto a
    impressão digital dele for a do conteúdo de agora (CMS-PAC-031). O caminho do arquivo
    é texto, como o da versão de mídia, e fica reservado ao superusuário na API."""

    class Estado(models.TextChoices):
        PRONTO = "pronto", _("Pronto")
        ACIMA_DO_LIMITE = "acima", _("Acima do limite")

    pagina = models.OneToOneField(
        "cms.Pagina",
        verbose_name=_("página"),
        related_name="pacote",
        on_delete=models.CASCADE,
        blank=True,
        null=True,
    )
    album = models.OneToOneField(
        "cms.Album",
        verbose_name=_("álbum"),
        related_name="pacote",
        on_delete=models.CASCADE,
        blank=True,
        null=True,
    )
    digital = models.CharField(verbose_name=_("impressão digital"), max_length=64)
    estado = models.CharField(
        verbose_name=_("estado"), max_length=10, choices=Estado.choices
    )
    motivo = models.CharField(
        verbose_name=_("motivo"), max_length=200, blank=True, default=""
    )
    caminho = models.CharField(
        verbose_name=_("caminho do arquivo no armazenamento"),
        max_length=500,
        blank=True,
        default="",
    )
    imagens = models.PositiveIntegerField(verbose_name=_("imagens"), default=0)
    tamanho = models.PositiveBigIntegerField(verbose_name=_("tamanho"), default=0)

    class Meta(RegistroDoCms.Meta):
        verbose_name = _("Pacote de fotos")
        verbose_name_plural = _("Pacotes de fotos")
        ordering = ("id",)
        constraints = [
            *RegistroDoCms.Meta.constraints,
            models.CheckConstraint(
                condition=(
                    Q(pagina__isnull=False, album__isnull=True)
                    | Q(pagina__isnull=True, album__isnull=False)
                ),
                name="cms_pacote_um_alvo",
            ),
        ]

    service = ServicoDoPacote()

    def __str__(self):
        # o texto que identifica o registro sai na API: não leva o caminho do arquivo
        return f"pacote {self.pk}"
