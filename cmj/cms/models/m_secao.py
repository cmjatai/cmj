"""Seção: nó da árvore de conteúdo (docs/specs/cms/modelo.md, CMS-MOD-010 a 017)."""

from django.db import models
from django.db.models import F, Q
from django.utils.translation import gettext_lazy as _

from cmj.cms.models.m_base import RegistroDoCms, Visibilidade
from cmj.cms.services.s_leitura import ServicoDaSecao


class Secao(RegistroDoCms):

    class Apresentacao(models.TextChoices):
        LISTA = "lista", _("Lista de notícias")
        GALERIAS = "galerias", _("Galerias")
        VIDEOS = "videos", _("Vídeos")
        AUDIOS = "audios", _("Áudios")
        SUBSITE = "subsite", _("Subsite")
        PAGINA_UNICA = "pagina_unica", _("Página única")
        PARLAMENTAR = "parlamentar", _("Página de parlamentar")
        PARLAMENTARES = "parlamentares", _("Lista de parlamentares")
        TRANSPARENCIA = "transparencia", _("Transparência")
        MAPA = "mapa", _("Mapa do site")
        ACERVO = "acervo", _("Acervo de imagens")

    class Tema(models.TextChoices):
        PADRAO = "padrao", _("Padrão")
        EGEL = "egel", _("Escola do Legislativo")
        PROCURADORIA_DA_MULHER = "procuradoria-da-mulher", _("Procuradoria da Mulher")

    VISIBILIDADES = [
        (Visibilidade.PUBLICA.value, Visibilidade.PUBLICA.label),
        (Visibilidade.RESTRITA.value, Visibilidade.RESTRITA.label),
    ]

    pai = models.ForeignKey(
        "self",
        verbose_name=_("seção acima"),
        related_name="filhas",
        on_delete=models.PROTECT,
        blank=True,
        null=True,
    )
    chave = models.CharField(
        verbose_name=_("chave"), max_length=60, blank=True, null=True, unique=True
    )
    titulo = models.CharField(verbose_name=_("título"), max_length=250)
    rotulo = models.CharField(
        verbose_name=_("rótulo curto"), max_length=250, blank=True, default=""
    )
    subtitulo = models.CharField(
        verbose_name=_("subtítulo"), max_length=250, blank=True, default=""
    )
    descricao = models.TextField(verbose_name=_("descrição"), blank=True, default="")
    ordem = models.PositiveIntegerField(verbose_name=_("ordem"), default=0)
    visibilidade = models.PositiveSmallIntegerField(
        verbose_name=_("visibilidade"),
        choices=VISIBILIDADES,
        default=Visibilidade.RESTRITA,
    )
    visibilidade_efetiva = models.PositiveSmallIntegerField(
        verbose_name=_("visibilidade efetiva"),
        choices=VISIBILIDADES,
        default=Visibilidade.RESTRITA,
        editable=False,
    )
    apresentacao = models.CharField(
        verbose_name=_("apresentação"),
        max_length=20,
        choices=Apresentacao.choices,
        default=Apresentacao.LISTA,
    )
    tipo_padrao = models.CharField(
        verbose_name=_("tipo padrão das páginas"),
        max_length=20,
        blank=True,
        default="",
    )
    tema = models.CharField(
        verbose_name=_("tema"),
        max_length=30,
        choices=Tema.choices,
        blank=True,
        default="",
    )
    destino = models.CharField(
        verbose_name=_("destino do redirecionamento"),
        max_length=1024,
        blank=True,
        default="",
        help_text=_(
            "Caminho do portal ou endereço http(s) para onde o endereço da seção leva."
        ),
    )
    capa = models.ForeignKey(
        "cms.Pagina",
        verbose_name=_("página de capa"),
        related_name="capa_de",
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
    )
    parlamentar = models.OneToOneField(
        "parlamentares.Parlamentar",
        verbose_name=_("parlamentar"),
        related_name="secao_do_cms",
        on_delete=models.PROTECT,
        blank=True,
        null=True,
    )

    class Meta(RegistroDoCms.Meta):
        verbose_name = _("Seção")
        verbose_name_plural = _("Seções")
        ordering = ("ordem", "id")
        constraints = RegistroDoCms.Meta.constraints + [
            models.CheckConstraint(
                condition=Q(pai__isnull=True) | ~Q(pai=F("id")),
                name="cms_secao_nao_e_pai_de_si",
            ),
        ]

    service = ServicoDaSecao()

    def __str__(self):
        return self.rotulo or self.titulo
