"""Registros do migrador (docs/specs/cms/modelo.md, CMS-MOD-095 a 097;
docs/specs/cms/operacao-migrador.md, CMS-OPE-001 a 005).

São do sistema: não têm dono nem origem, e por isso não herdam ``RegistroDoCms``.
"""

from django.db import models
from django.utils.translation import gettext_lazy as _

from cmj.cms.services.s_migrador import ServicoDoRegistroDoMigrador


class ExecucaoDoMigrador(models.Model):
    class PedidoPor(models.TextChoices):
        TASK = "task", _("Task periódica")
        COMMAND = "command", _("Command")

    class Resultado(models.TextChoices):
        CONCLUIDA = "concluida", _("Concluída")
        FALHOU = "falhou", _("Falhou")
        VERSAO_ANTIGA = "versao_antiga", _("Versão antiga do transformador")

    inicio = models.DateTimeField(verbose_name=_("início"))
    fim = models.DateTimeField(verbose_name=_("fim"))
    pedido_por = models.CharField(
        verbose_name=_("pedida por"), max_length=10, choices=PedidoPor.choices
    )
    versao_do_transformador = models.PositiveIntegerField(
        verbose_name=_("versão do transformador")
    )
    resultado = models.CharField(
        verbose_name=_("resultado"), max_length=15, choices=Resultado.choices
    )
    erro = models.CharField(
        verbose_name=_("classe do erro"), max_length=120, blank=True, default=""
    )
    lidos = models.PositiveIntegerField(verbose_name=_("lidos"), default=0)
    candidatos = models.PositiveIntegerField(verbose_name=_("candidatos"), default=0)
    gravados = models.PositiveIntegerField(verbose_name=_("gravados"), default=0)
    excluidos = models.PositiveIntegerField(verbose_name=_("excluídos"), default=0)
    falhas = models.PositiveIntegerField(verbose_name=_("falhas"), default=0)
    pendentes = models.PositiveIntegerField(verbose_name=_("pendentes"), default=0)
    exclusao_retida = models.BooleanField(
        verbose_name=_("exclusão retida"), default=False
    )
    geracao = models.PositiveBigIntegerField(
        verbose_name=_("geração do conteúdo"), default=0
    )

    service = ServicoDoRegistroDoMigrador()

    class Meta:
        verbose_name = _("Execução do migrador")
        verbose_name_plural = _("Execuções do migrador")
        ordering = ("-id",)
        indexes = [models.Index(fields=["fim"], name="cms_execucao_fim")]

    def __str__(self):
        return f"{self.inicio:%Y-%m-%d %H:%M:%S} {self.resultado}"


class Divergencia(models.Model):
    tipo = models.CharField(verbose_name=_("tipo"), max_length=60)
    origem_papel = models.CharField(verbose_name=_("origem"), max_length=60)
    origem_id = models.PositiveBigIntegerField(verbose_name=_("id de origem"))
    frase = models.CharField(verbose_name=_("frase"), max_length=250)
    raiz_papel = models.CharField(
        verbose_name=_("raiz examinada"), max_length=60, blank=True, default=""
    )
    raiz_id = models.PositiveBigIntegerField(
        verbose_name=_("id da raiz examinada"), blank=True, null=True
    )
    execucao = models.ForeignKey(
        ExecucaoDoMigrador,
        verbose_name=_("vista por último em"),
        related_name="divergencias",
        on_delete=models.PROTECT,
    )

    service = ServicoDoRegistroDoMigrador()

    class Meta:
        verbose_name = _("Divergência")
        verbose_name_plural = _("Divergências")
        ordering = ("tipo", "origem_papel", "origem_id")
        constraints = [
            models.UniqueConstraint(
                fields=["tipo", "origem_papel", "origem_id"],
                name="cms_divergencia_unica",
            ),
        ]
        indexes = [
            models.Index(fields=["raiz_papel", "raiz_id"], name="cms_divergencia_raiz")
        ]

    def __str__(self):
        return f"{self.tipo} {self.origem_papel} {self.origem_id}"
