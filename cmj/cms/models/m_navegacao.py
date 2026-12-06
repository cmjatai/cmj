"""Navegação, item de navegação e atalho (docs/specs/cms/modelo.md, CMS-MOD-060 a 068;
docs/specs/cms/navegacao.md, CMS-NAV-001 a 006)."""

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from cmj.cms.models.m_base import RegistroDoCms
from cmj.cms.services.s_navegacao import (
    ServicoDaNavegacao,
    ServicoDoAtalho,
    ServicoDoItemDeNavegacao,
)


class Navegacao(RegistroDoCms):
    """Árvore nomeada de itens: o menu geral, a Transparência, o Acesso Rápido."""

    chave = models.SlugField(verbose_name=_("chave"), max_length=60, unique=True)
    titulo = models.CharField(verbose_name=_("título"), max_length=250)
    raiz = models.ForeignKey(
        "cms.Atalho",
        verbose_name=_("atalho de raiz"),
        related_name="navegacoes",
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        help_text=_(
            "Para onde leva a própria navegação. É o primeiro nível, depois do Início, "
            "da trilha das telas penduradas nela."
        ),
    )

    class Meta(RegistroDoCms.Meta):
        verbose_name = _("Navegação")
        verbose_name_plural = _("Navegações")
        ordering = ("id",)

    service = ServicoDaNavegacao()

    def __str__(self):
        return self.titulo or self.chave


class Atalho(RegistroDoCms):
    """Destino nomeado e reutilizável: o mesmo atalho serve a vários itens."""

    rotulo = models.CharField(verbose_name=_("rótulo"), max_length=250)
    # HTML, pela política do cms, sem limite de tamanho (docs/specs/cms/transparencia.md,
    # D6)
    subtitulo = models.TextField(verbose_name=_("subtítulo"), blank=True, default="")
    descricao = models.TextField(verbose_name=_("descrição"), blank=True, default="")
    icone = models.CharField(
        verbose_name=_("ícone"), max_length=50, blank=True, default=""
    )
    codigo_de_transparencia = models.CharField(
        verbose_name=_("código de transparência"),
        max_length=60,
        blank=True,
        default="",
    )
    secao = models.ForeignKey(
        "cms.Secao",
        verbose_name=_("seção"),
        related_name="atalhos",
        on_delete=models.CASCADE,
        blank=True,
        null=True,
    )
    pagina = models.ForeignKey(
        "cms.Pagina",
        verbose_name=_("página"),
        related_name="atalhos",
        on_delete=models.CASCADE,
        blank=True,
        null=True,
    )
    caminho = models.CharField(
        verbose_name=_("caminho do portal"), max_length=1024, blank=True, default=""
    )
    externo = models.CharField(
        verbose_name=_("endereço externo"), max_length=1024, blank=True, default=""
    )

    class Meta(RegistroDoCms.Meta):
        verbose_name = _("Atalho")
        verbose_name_plural = _("Atalhos")
        ordering = ("rotulo", "id")
        constraints = RegistroDoCms.Meta.constraints + [
            models.CheckConstraint(
                condition=(
                    Q(secao__isnull=False, pagina__isnull=True, caminho="", externo="")
                    | Q(
                        secao__isnull=True, pagina__isnull=False, caminho="", externo=""
                    )
                    | (
                        Q(secao__isnull=True, pagina__isnull=True, externo="")
                        & Q(caminho__startswith="/")
                    )
                    | (
                        Q(secao__isnull=True, pagina__isnull=True, caminho="")
                        & ~Q(externo="")
                    )
                ),
                name="cms_atalho_um_alvo_so",
            ),
        ]

    service = ServicoDoAtalho()

    def __str__(self):
        return self.rotulo


class ItemDeNavegacao(RegistroDoCms):
    class Tipo(models.TextChoices):
        ATALHO = "atalho", _("Atalho")
        GRUPO = "grupo", _("Grupo")
        CABECALHO = "cabecalho", _("Cabeçalho")
        SEPARADOR = "separador", _("Separador")

    navegacao = models.ForeignKey(
        Navegacao,
        verbose_name=_("navegação"),
        related_name="itens",
        on_delete=models.CASCADE,
    )
    pai = models.ForeignKey(
        "self",
        verbose_name=_("item pai"),
        related_name="filhos",
        on_delete=models.CASCADE,
        blank=True,
        null=True,
    )
    ordem = models.PositiveIntegerField(verbose_name=_("ordem"), default=0)
    tipo = models.CharField(
        verbose_name=_("tipo"), max_length=10, choices=Tipo.choices, default=Tipo.ATALHO
    )
    atalho = models.ForeignKey(
        Atalho,
        verbose_name=_("atalho"),
        related_name="itens",
        on_delete=models.PROTECT,
        blank=True,
        null=True,
    )
    rotulo = models.CharField(
        verbose_name=_("rótulo"), max_length=250, blank=True, default=""
    )
    ativo = models.BooleanField(verbose_name=_("ativo"), default=True)
    coluna = models.PositiveSmallIntegerField(
        verbose_name=_("coluna no Acesso à Informação"), blank=True, null=True
    )

    class Meta(RegistroDoCms.Meta):
        verbose_name = _("Item de navegação")
        verbose_name_plural = _("Itens de navegação")
        ordering = ("navegacao", "ordem", "id")
        constraints = RegistroDoCms.Meta.constraints + [
            models.CheckConstraint(
                condition=Q(tipo="atalho", atalho__isnull=False)
                | (~Q(tipo="atalho") & Q(atalho__isnull=True)),
                name="cms_itemdenavegacao_so_atalho_aponta_atalho",
            ),
            models.CheckConstraint(
                condition=Q(pai__isnull=True) | ~Q(pai=models.F("id")),
                name="cms_itemdenavegacao_nao_e_pai_de_si",
            ),
        ]

    service = ServicoDoItemDeNavegacao()

    def clean(self):
        if self.pai_id and self.pai.navegacao_id != self.navegacao_id:
            raise ValidationError({"pai": _("O item pai é de outra navegação.")})

    def __str__(self):
        return self.rotulo or (str(self.atalho) if self.atalho_id else self.tipo)
