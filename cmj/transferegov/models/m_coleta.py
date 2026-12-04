"""Registros da coleta (docs/specs/transferegov/coleta.md, TGV-COL-005, 006, 040, 041,
060 e 061).

São gravados só pela coleta, em lote e por atualização de queryset, sem os sinais
globais (TGV-COL-054).
"""

from django.db import models
from django.utils.translation import gettext_lazy as _

from cmj.transferegov.coleta.catalogo import Modulo
from cmj.transferegov.services.s_registros import ServicoDeRegistroDoTransferegov


class ExecucaoDaColeta(models.Model):
    class PedidaPor(models.TextChoices):
        TASK = "task", _("Task periódica")
        COMMAND = "command", _("Command")

    class Resultado(models.TextChoices):
        EM_ANDAMENTO = "em_andamento", _("Em andamento")
        CONCLUIDA = "concluida", _("Concluída")
        CONCLUIDA_COM_FALHAS = "concluida_com_falhas", _("Concluída com falhas")
        ORCAMENTO_EXCEDIDO = "orcamento_excedido", _("Orçamento excedido")
        ABRANGENCIA_ACIMA_DO_TETO = "abrangencia_acima_do_teto", _(
            "Abrangência acima do teto"
        )

    inicio = models.DateTimeField(verbose_name=_("início"))
    fim = models.DateTimeField(verbose_name=_("fim"), blank=True, null=True)
    pedida_por = models.CharField(
        verbose_name=_("pedida por"), max_length=10, choices=PedidaPor.choices
    )
    resultado = models.CharField(
        verbose_name=_("resultado"),
        max_length=30,
        choices=Resultado.choices,
        default=Resultado.EM_ANDAMENTO,
    )
    chamadas = models.PositiveIntegerField(verbose_name=_("chamadas"), default=0)
    mensagem = models.CharField(
        verbose_name=_("mensagem"), max_length=250, blank=True, default=""
    )

    service = ServicoDeRegistroDoTransferegov()

    class Meta:
        verbose_name = _("Execução da coleta")
        verbose_name_plural = _("Execuções da coleta")
        ordering = ("-id",)
        indexes = [models.Index(fields=["fim"], name="transferegov_execucao_fim")]

    def __str__(self):
        return f"{self.inicio:%Y-%m-%d %H:%M:%S} {self.resultado}"


class ResultadoDaColeta(models.Model):
    """O resultado de uma unidade de coleta (um módulo de um município) numa execução."""

    class Situacao(models.TextChoices):
        COLETADA = "coletada", _("Coletada")
        SEM_CARGA_NOVA = "sem_carga_nova", _("Sem carga nova na fonte")
        FALHOU = "falhou", _("Falhou")
        TETO_EXCEDIDO = "teto_excedido", _("Teto excedido")
        AUSENCIA_RETIDA = "ausencia_retida", _("Ausência retida")
        ORCAMENTO_EXCEDIDO = "orcamento_excedido", _("Orçamento excedido")

    execucao = models.ForeignKey(
        ExecucaoDaColeta,
        verbose_name=_("execução"),
        related_name="resultados",
        on_delete=models.CASCADE,
    )
    modulo = models.CharField(
        verbose_name=_("módulo"), max_length=20, choices=Modulo.choices
    )
    municipio = models.ForeignKey(
        "core.Municipio",
        verbose_name=_("município"),
        related_name="+",
        on_delete=models.PROTECT,
    )
    situacao = models.CharField(
        verbose_name=_("situação"), max_length=20, choices=Situacao.choices
    )
    data_da_fonte = models.CharField(
        verbose_name=_("data da fonte"), max_length=40, blank=True, default=""
    )
    consultas = models.PositiveIntegerField(verbose_name=_("consultas"), default=0)
    paginas = models.PositiveIntegerField(verbose_name=_("páginas"), default=0)
    chamadas = models.PositiveIntegerField(verbose_name=_("chamadas"), default=0)
    lidos = models.PositiveIntegerField(verbose_name=_("lidos"), default=0)
    novos = models.PositiveIntegerField(verbose_name=_("novos"), default=0)
    alterados = models.PositiveIntegerField(verbose_name=_("alterados"), default=0)
    ausentes = models.PositiveIntegerField(verbose_name=_("ausentes"), default=0)
    descartados = models.PositiveIntegerField(verbose_name=_("descartados"), default=0)
    repetidos = models.PositiveIntegerField(verbose_name=_("repetidos"), default=0)
    transferencias_criadas = models.PositiveIntegerField(
        verbose_name=_("transferências criadas"), default=0
    )
    transferencias_alteradas = models.PositiveIntegerField(
        verbose_name=_("transferências alteradas"), default=0
    )
    mensagem = models.CharField(
        verbose_name=_("mensagem"), max_length=250, blank=True, default=""
    )

    service = ServicoDeRegistroDoTransferegov()

    class Meta:
        verbose_name = _("Resultado da coleta")
        verbose_name_plural = _("Resultados da coleta")
        ordering = ("-execucao_id", "modulo", "municipio_id")
        indexes = [
            models.Index(
                fields=["modulo", "municipio", "situacao"],
                name="transferegov_resultado_unid",
            )
        ]

    def __str__(self):
        return f"{self.modulo} {self.municipio_id} {self.situacao}"


class Captura(models.Model):
    """A cópia local de um registro de uma fonte (TGV-COL-040)."""

    fonte = models.CharField(verbose_name=_("fonte"), max_length=80)
    modulo = models.CharField(
        verbose_name=_("módulo"), max_length=20, choices=Modulo.choices
    )
    chave = models.CharField(verbose_name=_("chave"), max_length=64)
    municipio = models.ForeignKey(
        "core.Municipio",
        verbose_name=_("município"),
        related_name="+",
        on_delete=models.PROTECT,
    )
    conteudo = models.JSONField(verbose_name=_("conteúdo"))
    hash = models.CharField(verbose_name=_("hash do conteúdo"), max_length=64)
    vista_primeiro_em = models.DateTimeField(
        verbose_name=_("vista pela primeira vez em")
    )
    vista_por_ultimo_em = models.DateTimeField(
        verbose_name=_("vista pela última vez em")
    )
    execucao = models.ForeignKey(
        ExecucaoDaColeta,
        verbose_name=_("vista pela última vez na execução"),
        related_name="+",
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
    )
    ausente_desde = models.DateTimeField(
        verbose_name=_("ausente da fonte desde"), blank=True, null=True
    )
    # detalhes (docs/specs/transferegov/instrumento.md, TGV-INS-006 e 007)
    pai = models.ForeignKey(
        "self",
        verbose_name=_("captura principal"),
        related_name="detalhes",
        blank=True,
        null=True,
        on_delete=models.PROTECT,
    )
    hash_dos_detalhes = models.CharField(
        verbose_name=_("hash dos detalhes"), max_length=64, blank=True, default=""
    )

    service = ServicoDeRegistroDoTransferegov()

    class Meta:
        verbose_name = _("Captura")
        verbose_name_plural = _("Capturas")
        ordering = ("fonte", "chave")
        constraints = [
            models.UniqueConstraint(
                fields=["fonte", "chave"], name="transferegov_captura_unica"
            ),
        ]
        indexes = [
            models.Index(
                fields=["fonte", "municipio"], name="transferegov_captura_fonte_mun"
            )
        ]

    def __str__(self):
        return f"{self.fonte} {self.chave}"


class VersaoDaCaptura(models.Model):
    """Cada conteúdo distinto que uma captura já teve (TGV-COL-041)."""

    captura = models.ForeignKey(
        Captura,
        verbose_name=_("captura"),
        related_name="versoes",
        on_delete=models.PROTECT,
    )
    conteudo = models.JSONField(verbose_name=_("conteúdo"))
    hash = models.CharField(verbose_name=_("hash do conteúdo"), max_length=64)
    capturada_em = models.DateTimeField(verbose_name=_("capturada em"))
    execucao = models.ForeignKey(
        ExecucaoDaColeta,
        verbose_name=_("execução"),
        related_name="+",
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
    )

    service = ServicoDeRegistroDoTransferegov()

    class Meta:
        verbose_name = _("Versão da captura")
        verbose_name_plural = _("Versões da captura")
        ordering = ("captura_id", "id")

    def __str__(self):
        return f"{self.captura_id} {self.capturada_em:%Y-%m-%d %H:%M:%S}"
