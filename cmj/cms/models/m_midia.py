"""Mídia e versões (docs/specs/cms/modelo.md, CMS-MOD-050 a 054)."""

from django.db import models
from django.utils.translation import gettext_lazy as _

from cmj.cms.models.m_base import RegistroDoCms
from cmj.cms.services.s_leitura import (
    ServicoDaMidia,
    ServicoDaVersaoDeMidia,
    ServicoDoAlbum,
)


class Album(RegistroDoCms):
    """Conjunto interno de mídias, do acervo de imagens. Não é página: nenhuma tela
    pública o mostra, e uma imagem dele só chega ao público quando uma página a cita
    (CMS-MOD-053)."""

    secao = models.ForeignKey(
        "cms.Secao",
        verbose_name=_("seção"),
        related_name="albuns",
        on_delete=models.PROTECT,
        blank=True,
        null=True,
    )
    titulo = models.CharField(verbose_name=_("título"), max_length=250)
    descricao = models.TextField(verbose_name=_("descrição"), blank=True, default="")
    data = models.DateTimeField(verbose_name=_("data"), blank=True, null=True)
    # impressão digital do álbum inteiro, com as mídias, como o migrador o projetou: sem
    # mudança nela, a cópia do álbum não regrava nada (docs/specs/cms/acervo.md,
    # CMS-ACV-005)
    acervo_digital = models.CharField(
        max_length=32, blank=True, default="", editable=False
    )

    class Meta(RegistroDoCms.Meta):
        verbose_name = _("Álbum")
        verbose_name_plural = _("Álbuns")
        ordering = ("-data", "-id")

    service = ServicoDoAlbum()

    def __str__(self):
        return self.titulo


class Midia(RegistroDoCms):
    titulo = models.CharField(
        verbose_name=_("título"), max_length=250, blank=True, default=""
    )
    descricao = models.TextField(verbose_name=_("descrição"), blank=True, default="")
    credito = models.CharField(
        verbose_name=_("crédito"), max_length=250, blank=True, default=""
    )
    # uma mídia pertence a no máximo um álbum; a enviada direto para uma página não tem
    album = models.ForeignKey(
        Album,
        verbose_name=_("álbum"),
        related_name="midias",
        on_delete=models.PROTECT,
        blank=True,
        null=True,
    )
    ordem = models.PositiveIntegerField(verbose_name=_("ordem no álbum"), default=0)

    class Meta(RegistroDoCms.Meta):
        verbose_name = _("Mídia")
        verbose_name_plural = _("Mídias")

    service = ServicoDaMidia()

    def __str__(self):
        return self.titulo or f"Mídia {self.pk}"


class VersaoDeMidia(RegistroDoCms):
    """Uma versão do arquivo de uma mídia. A versão em uso é a mais recente.

    O caminho do arquivo é texto, e não campo de arquivo: gravar o registro não abre,
    não move nem lê arquivo, e o registro não carrega chave de armazenamento externo
    (CMS-MOD-051 e 052). Quem enviou e quando ficam em ``owner`` e ``created``.
    """

    midia = models.ForeignKey(
        "cms.Midia",
        verbose_name=_("mídia"),
        related_name="versoes",
        on_delete=models.CASCADE,
    )
    arquivo = models.CharField(
        verbose_name=_("caminho do arquivo no armazenamento"), max_length=500
    )
    tipo_conteudo = models.CharField(
        verbose_name=_("tipo do conteúdo"), max_length=250, blank=True, default=""
    )
    # as larguras já examinadas, num texto de formato fechado, como "256=ok;512=original":
    # "ok" (tem miniatura), "original" (não precisa) ou "sem" (não pode ter). É texto, e
    # não JSON, para o registro não ter campo livre (docs/specs/cms/midia.md,
    # CMS-MID-032; modelo.md, CMS-MOD-052)
    miniaturas = models.CharField(
        verbose_name=_("larguras com miniatura"),
        max_length=120,
        blank=True,
        default="",
        editable=False,
    )

    class Meta(RegistroDoCms.Meta):
        verbose_name = _("Versão de mídia")
        verbose_name_plural = _("Versões de mídia")
        ordering = ("midia_id", "-created", "-id")

    service = ServicoDaVersaoDeMidia()

    def __str__(self):
        # o texto que identifica o registro sai na API: não leva o caminho do arquivo
        return f"{self.tipo_conteudo or 'versão'} {self.pk}"
