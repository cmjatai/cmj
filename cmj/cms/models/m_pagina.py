"""Página e bloco (docs/specs/cms/modelo.md, CMS-MOD-030 a 041)."""

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from cmj.cms.models.m_base import RegistroDoCms, Visibilidade
from cmj.cms.services.s_leitura import (
    ServicoDaPagina,
    ServicoDoBloco,
    ServicoDoItemDeGaleria,
)


class Pagina(RegistroDoCms):

    class Tipo(models.TextChoices):
        NOTICIA = "noticia", _("Notícia")
        PAGINA = "pagina", _("Página")
        GALERIA = "galeria", _("Galeria")
        VIDEO = "video", _("Vídeo")
        AUDIO = "audio", _("Áudio")

    secao = models.ForeignKey(
        "cms.Secao",
        verbose_name=_("seção"),
        related_name="paginas",
        on_delete=models.PROTECT,
    )
    tipo = models.CharField(
        verbose_name=_("tipo"), max_length=20, choices=Tipo.choices, default=Tipo.PAGINA
    )
    titulo = models.CharField(verbose_name=_("título"), max_length=250)
    descricao = models.TextField(verbose_name=_("descrição"), blank=True, default="")
    autor = models.CharField(
        verbose_name=_("autor"), max_length=250, blank=True, default=""
    )
    visibilidade = models.PositiveSmallIntegerField(
        verbose_name=_("visibilidade"),
        choices=Visibilidade.choices,
        default=Visibilidade.PRIVADA,
    )
    inicio = models.DateTimeField(
        verbose_name=_("início da publicação"), blank=True, null=True
    )
    fim = models.DateTimeField(
        verbose_name=_("fim da publicação"), blank=True, null=True
    )
    listar = models.BooleanField(verbose_name=_("aparece nas listagens"), default=True)
    envio = models.JSONField(
        verbose_name=_("estado de envio às redes sociais"),
        blank=True,
        default=dict,
        editable=False,
    )
    video = models.ForeignKey(
        "videos.Video",
        verbose_name=_("vídeo do canal"),
        related_name="paginas_do_cms",
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
    )
    parlamentares = models.ManyToManyField(
        "parlamentares.Parlamentar",
        verbose_name=_("parlamentares"),
        related_name="paginas_do_cms",
        blank=True,
    )
    materias = models.ManyToManyField(
        "materia.MateriaLegislativa",
        verbose_name=_("matérias legislativas"),
        related_name="paginas_do_cms",
        blank=True,
    )
    secoes_relacionadas = models.ManyToManyField(
        "cms.Secao",
        verbose_name=_("seções relacionadas"),
        related_name="paginas_relacionadas",
        blank=True,
    )

    class Meta(RegistroDoCms.Meta):
        verbose_name = _("Página")
        verbose_name_plural = _("Páginas")
        ordering = ("-inicio", "-id")
        permissions = (
            # vale para seções e páginas (docs/specs/cms/api-acesso.md, CMS-API-001)
            ("ler_conteudo_restrito", _("Ler conteúdo restrito do CMS")),
        )
        constraints = RegistroDoCms.Meta.constraints + [
            models.CheckConstraint(
                condition=Q(fim__isnull=True)
                | Q(inicio__isnull=True)
                | Q(fim__gt=models.F("inicio")),
                name="cms_pagina_fim_depois_do_inicio",
            ),
        ]

    service = ServicoDaPagina()

    def __str__(self):
        return self.titulo


class Bloco(RegistroDoCms):

    class Tipo(models.TextChoices):
        TEXTO = "texto", _("Texto")
        IMAGEM = "imagem", _("Imagem")
        GALERIA = "galeria", _("Galeria")
        INCORPORACAO = "incorporacao", _("Incorporação")
        ARQUIVO = "arquivo", _("Arquivo")

    class Largura(models.TextChoices):
        NORMAL = "normal", _("Normal")
        ESTENDIDA = "estendida", _("Estendida")

    class Alinhamento(models.TextChoices):
        ESQUERDA = "esquerda", _("À esquerda")
        JUSTIFICADO = "justificado", _("Largura do texto")
        DIREITA = "direita", _("À direita")
        CENTRO = "centro", _("Ao centro")
        EXPANDIDO = "expandido", _("Largura total")

    pagina = models.ForeignKey(
        "cms.Pagina",
        verbose_name=_("página"),
        related_name="blocos",
        on_delete=models.CASCADE,
    )
    ordem = models.PositiveIntegerField(verbose_name=_("ordem"))
    tipo = models.CharField(verbose_name=_("tipo"), max_length=20, choices=Tipo.choices)
    largura = models.CharField(
        verbose_name=_("largura"),
        max_length=20,
        choices=Largura.choices,
        default=Largura.NORMAL,
    )
    titulo = models.CharField(
        verbose_name=_("título"), max_length=250, blank=True, default=""
    )
    descricao = models.TextField(verbose_name=_("descrição"), blank=True, default="")
    autor = models.CharField(
        verbose_name=_("autor"), max_length=250, blank=True, default=""
    )
    texto = models.TextField(verbose_name=_("texto"), blank=True, default="")
    midia = models.ForeignKey(
        "cms.Midia",
        verbose_name=_("mídia"),
        related_name="blocos",
        on_delete=models.PROTECT,
        blank=True,
        null=True,
    )
    alinhamento = models.CharField(
        verbose_name=_("alinhamento"),
        max_length=20,
        choices=Alinhamento.choices,
        blank=True,
        default="",
    )
    endereco = models.URLField(
        verbose_name=_("endereço do conteúdo incorporado"),
        max_length=500,
        blank=True,
        default="",
    )
    video = models.ForeignKey(
        "videos.Video",
        verbose_name=_("vídeo do canal"),
        related_name="blocos_do_cms",
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
    )

    class Meta(RegistroDoCms.Meta):
        verbose_name = _("Bloco")
        verbose_name_plural = _("Blocos")
        ordering = ("pagina_id", "ordem")
        # O banco garante a ordem única na página e que cada bloco tem só os dados do
        # tipo dele (CMS-MOD-034 e 041).
        constraints = RegistroDoCms.Meta.constraints + [
            models.UniqueConstraint(
                fields=["pagina", "ordem"], name="cms_bloco_ordem_unica_na_pagina"
            ),
            models.CheckConstraint(
                condition=(
                    Q(tipo="texto")
                    & Q(midia__isnull=True)
                    & Q(endereco="")
                    & Q(video__isnull=True)
                    & Q(alinhamento="")
                )
                | (
                    Q(tipo="imagem")
                    & Q(midia__isnull=False)
                    & Q(texto="")
                    & Q(endereco="")
                    & Q(video__isnull=True)
                )
                | (
                    Q(tipo="arquivo")
                    & Q(midia__isnull=False)
                    & Q(texto="")
                    & Q(endereco="")
                    & Q(video__isnull=True)
                    & Q(alinhamento="")
                )
                | (
                    Q(tipo="incorporacao")
                    & ~Q(endereco="")
                    & Q(midia__isnull=True)
                    & Q(texto="")
                    & Q(alinhamento="")
                )
                | (
                    Q(tipo="galeria")
                    & Q(midia__isnull=True)
                    & Q(texto="")
                    & Q(endereco="")
                    & Q(video__isnull=True)
                    & Q(alinhamento="")
                ),
                name="cms_bloco_so_os_dados_do_tipo",
            ),
        ]

    service = ServicoDoBloco()

    def __str__(self):
        return f"{self.get_tipo_display()} {self.ordem}"


class ItemDeGaleria(RegistroDoCms):
    """Citação ordenada de uma mídia por um bloco de galeria. A mesma mídia pode ser
    citada por várias galerias (CMS-MOD-040)."""

    bloco = models.ForeignKey(
        Bloco,
        verbose_name=_("bloco de galeria"),
        related_name="itens",
        on_delete=models.CASCADE,
    )
    midia = models.ForeignKey(
        "cms.Midia",
        verbose_name=_("mídia"),
        related_name="itens_de_galeria",
        on_delete=models.PROTECT,
    )
    ordem = models.PositiveIntegerField(verbose_name=_("ordem"))
    titulo = models.CharField(
        verbose_name=_("título"), max_length=250, blank=True, default=""
    )
    descricao = models.TextField(verbose_name=_("descrição"), blank=True, default="")
    autor = models.CharField(
        verbose_name=_("autor"), max_length=250, blank=True, default=""
    )

    class Meta(RegistroDoCms.Meta):
        verbose_name = _("Item de galeria")
        verbose_name_plural = _("Itens de galeria")
        ordering = ("bloco", "ordem")
        constraints = RegistroDoCms.Meta.constraints + [
            models.UniqueConstraint(
                fields=["bloco", "ordem"], name="cms_itemdegaleria_ordem_unica"
            ),
        ]

    service = ServicoDoItemDeGaleria()

    def clean(self):
        if self.bloco_id and self.bloco.tipo != Bloco.Tipo.GALERIA:
            raise ValidationError({"bloco": _("O bloco não é de galeria.")})

    def __str__(self):
        return self.titulo or f"Item {self.ordem}"
