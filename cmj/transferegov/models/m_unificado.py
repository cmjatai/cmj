"""Registro unificado (docs/specs/transferegov/registro-unificado.md, TGV-UNI-001 a 005,
030 a 032 e 040).

Gravado só pela transformação, em lote e sem os sinais globais (TGV-UNI-053).
"""

from django.contrib.postgres.indexes import GinIndex, OpClass
from django.db import models
from django.db.models.functions import Upper
from django.utils.translation import gettext_lazy as _

from cmj.transferegov.coleta.catalogo import Modulo
from cmj.transferegov.models.m_coleta import Captura, VersaoDaCaptura
from cmj.transferegov.services.s_registros import ServicoDeRegistroDoTransferegov


class Transferencia(models.Model):
    """O registro unificado de uma captura de fonte de transferência."""

    class TipoDeRecebedor(models.TextChoices):
        MUNICIPIO = "municipio", _("Município")
        FUNDO_MUNICIPAL = "fundo_municipal", _("Fundo municipal")
        ENTIDADE = "entidade", _("Entidade")
        ORGAO_FEDERAL = "orgao_federal", _("Órgão federal")
        OUTRO = "outro", _("Outro")

    class Situacao(models.TextChoices):
        CADASTRADA = "cadastrada", _("Cadastrada")
        EM_ANALISE = "em_analise", _("Em análise")
        EM_COMPLEMENTACAO = "em_complementacao", _("Em complementação")
        APROVADA = "aprovada", _("Aprovada")
        ACEITA = "aceita", _("Aceita")
        EM_EXECUCAO = "em_execucao", _("Em execução")
        # do instrumento (docs/specs/transferegov/instrumento.md, TGV-INS-022)
        AGUARDANDO_CONTAS = "aguardando_contas", _("Aguardando prestação de contas")
        EM_PRESTACAO_CONTAS = "em_prestacao_contas", _("Em prestação de contas")
        CONCLUIDA = "concluida", _("Concluída")
        CONTAS_REJEITADAS = "contas_rejeitadas", _("Contas rejeitadas")
        REJEITADA = "rejeitada", _("Rejeitada")
        CANCELADA = "cancelada", _("Cancelada")
        OUTRA = "outra", _("Outra")

    captura = models.OneToOneField(
        Captura,
        verbose_name=_("captura"),
        related_name="transferencia",
        on_delete=models.PROTECT,
    )
    modulo = models.CharField(
        verbose_name=_("módulo"), max_length=20, choices=Modulo.choices
    )
    fonte = models.CharField(verbose_name=_("fonte"), max_length=80)
    chave = models.CharField(verbose_name=_("chave de origem"), max_length=64)

    uf = models.CharField(verbose_name=_("UF"), max_length=2)
    municipio = models.ForeignKey(
        "core.Municipio",
        verbose_name=_("município"),
        related_name="+",
        on_delete=models.PROTECT,
    )
    tipo_de_recebedor = models.CharField(
        verbose_name=_("tipo de recebedor"),
        max_length=20,
        choices=TipoDeRecebedor.choices,
    )
    recebedor = models.CharField(
        verbose_name=_("recebedor"), max_length=300, blank=True, default=""
    )
    orgao = models.CharField(
        verbose_name=_("órgão"), max_length=300, blank=True, default=""
    )
    programa = models.CharField(
        verbose_name=_("programa"), max_length=500, blank=True, default=""
    )
    modalidade = models.CharField(
        verbose_name=_("modalidade"), max_length=120, blank=True, default=""
    )
    situacao_na_fonte = models.CharField(
        verbose_name=_("situação na fonte"), max_length=200, blank=True, default=""
    )
    situacao = models.CharField(
        verbose_name=_("situação"), max_length=20, choices=Situacao.choices
    )
    parlamentar = models.CharField(
        verbose_name=_("parlamentar"), max_length=200, blank=True, default=""
    )
    emenda = models.CharField(
        verbose_name=_("emenda"), max_length=60, blank=True, default=""
    )
    ano = models.PositiveSmallIntegerField(verbose_name=_("ano"), blank=True, null=True)

    numero = models.CharField(
        verbose_name=_("número"), max_length=120, blank=True, default=""
    )
    objeto = models.TextField(verbose_name=_("objeto"), blank=True, default="")

    valor_global = models.DecimalField(
        verbose_name=_("valor global"),
        max_digits=18,
        decimal_places=2,
        blank=True,
        null=True,
    )
    valor_repasse = models.DecimalField(
        verbose_name=_("valor de repasse"),
        max_digits=18,
        decimal_places=2,
        blank=True,
        null=True,
    )
    valor_contrapartida = models.DecimalField(
        verbose_name=_("contrapartida"),
        max_digits=18,
        decimal_places=2,
        blank=True,
        null=True,
    )

    data_envio = models.DateField(verbose_name=_("envio"), blank=True, null=True)
    data_resultado = models.DateField(
        verbose_name=_("resultado da análise"), blank=True, null=True
    )
    data_celebracao = models.DateField(
        verbose_name=_("celebração ou aceite"), blank=True, null=True
    )
    vigencia_inicio = models.DateField(
        verbose_name=_("início da vigência"), blank=True, null=True
    )
    vigencia_fim = models.DateField(
        verbose_name=_("fim da vigência"), blank=True, null=True
    )
    vigencia_inconsistente = models.BooleanField(
        verbose_name=_("vigência inconsistente"), default=False
    )

    # execução financeira, fora do histórico
    # (docs/specs/transferegov/execucao-financeira.md, TGV-FIN-020 e 021)
    valor_empenhado = models.DecimalField(
        verbose_name=_("valor empenhado"),
        max_digits=18,
        decimal_places=2,
        blank=True,
        null=True,
    )
    valor_desembolsado = models.DecimalField(
        verbose_name=_("valor desembolsado"),
        max_digits=18,
        decimal_places=2,
        blank=True,
        null=True,
    )
    valor_executado = models.DecimalField(
        verbose_name=_("valor executado declarado"),
        max_digits=18,
        decimal_places=2,
        blank=True,
        null=True,
    )
    saldo_em_conta = models.DecimalField(
        verbose_name=_("saldo em conta"),
        max_digits=18,
        decimal_places=2,
        blank=True,
        null=True,
    )

    # programa (docs/specs/transferegov/programas.md, TGV-PRO-020)
    codigo_do_programa = models.CharField(
        verbose_name=_("código do programa"), max_length=60, blank=True, default=""
    )

    # instrumento (docs/specs/transferegov/instrumento.md, TGV-INS-021)
    numero_do_instrumento = models.CharField(
        verbose_name=_("número do instrumento"), max_length=120, blank=True, default=""
    )
    situacao_do_instrumento = models.CharField(
        verbose_name=_("situação do instrumento na fonte"),
        max_length=200,
        blank=True,
        default="",
    )
    data_assinatura = models.DateField(
        verbose_name=_("assinatura"), blank=True, null=True
    )
    data_publicacao = models.DateField(
        verbose_name=_("publicação"), blank=True, null=True
    )
    prazo_prestacao_contas = models.DateField(
        verbose_name=_("prazo da prestação de contas"), blank=True, null=True
    )

    search = models.TextField(verbose_name=_("texto de busca"), blank=True, default="")
    nao_convertidos = models.JSONField(
        verbose_name=_("campos que não se converteram"), default=list, blank=True
    )

    ausente_desde = models.DateTimeField(
        verbose_name=_("ausente da fonte desde"), blank=True, null=True
    )
    hash_da_captura = models.CharField(verbose_name=_("hash da captura"), max_length=64)
    hash_dos_detalhes = models.CharField(
        verbose_name=_("hash dos detalhes da captura"),
        max_length=64,
        blank=True,
        default="",
    )
    versao_do_normalizador = models.PositiveSmallIntegerField(
        verbose_name=_("versão do normalizador")
    )
    atualizada_em = models.DateTimeField(verbose_name=_("atualizada em"))

    service = ServicoDeRegistroDoTransferegov()

    class Meta:
        verbose_name = _("Transferência")
        verbose_name_plural = _("Transferências")
        ordering = ("municipio_id", "modulo", "chave")
        indexes = [
            models.Index(fields=["uf", "municipio"], name="tgv_transf_uf_municipio"),
            models.Index(fields=["modulo"], name="tgv_transf_modulo"),
            models.Index(fields=["tipo_de_recebedor"], name="tgv_transf_tipo_receb"),
            models.Index(fields=["recebedor"], name="tgv_transf_recebedor"),
            models.Index(fields=["orgao"], name="tgv_transf_orgao"),
            models.Index(fields=["programa"], name="tgv_transf_programa"),
            models.Index(fields=["modalidade"], name="tgv_transf_modalidade"),
            models.Index(fields=["situacao_na_fonte"], name="tgv_transf_sit_fonte"),
            models.Index(fields=["situacao"], name="tgv_transf_situacao"),
            models.Index(fields=["parlamentar"], name="tgv_transf_parlamentar"),
            models.Index(fields=["emenda"], name="tgv_transf_emenda"),
            models.Index(fields=["ano"], name="tgv_transf_ano"),
            # a busca textual do projeto (cmj.mixins.BuscaTextual): UPPER(search) LIKE
            GinIndex(
                OpClass(Upper("search"), name="gin_trgm_ops"),
                name="tgv_transf_search_trgm",
            ),
        ]

    def __str__(self):
        return f"{self.fonte} {self.chave}"


class EventoDaTransferencia(models.Model):
    """Um marco ou um período da linha do tempo. Derivado: é refeito inteiro a cada
    mudança da transferência (TGV-UNI-032)."""

    class Tipo(models.TextChoices):
        ENVIO = "envio", _("Envio")
        RESULTADO = "resultado", _("Resultado da análise")
        CELEBRACAO = "celebracao", _("Celebração ou aceite")
        ASSINATURA = "assinatura", _("Assinatura")
        PRAZO_CONTAS = "prazo_contas", _("Prazo da prestação de contas")
        VIGENCIA = "vigencia", _("Vigência")
        FIM_PROJETADO = "fim_projetado", _("Fim projetado")

    class Origem(models.TextChoices):
        FONTE = "fonte", _("Fonte")
        ESTIMADA = "estimada", _("Estimada")

    transferencia = models.ForeignKey(
        Transferencia,
        verbose_name=_("transferência"),
        related_name="eventos",
        on_delete=models.CASCADE,
    )
    tipo = models.CharField(verbose_name=_("tipo"), max_length=20, choices=Tipo.choices)
    inicio = models.DateField(verbose_name=_("início"), blank=True, null=True)
    fim = models.DateField(verbose_name=_("fim"), blank=True, null=True)
    origem = models.CharField(
        verbose_name=_("origem"), max_length=10, choices=Origem.choices
    )
    inconsistente = models.BooleanField(verbose_name=_("inconsistente"), default=False)

    service = ServicoDeRegistroDoTransferegov()

    class Meta:
        verbose_name = _("Evento da transferência")
        verbose_name_plural = _("Eventos da transferência")
        ordering = ("transferencia_id", "id")

    def __str__(self):
        return f"{self.transferencia_id} {self.tipo}"


class MudancaDaTransferencia(models.Model):
    """A troca do valor de um campo da transferência entre duas versões consecutivas da
    captura (TGV-UNI-040)."""

    transferencia = models.ForeignKey(
        Transferencia,
        verbose_name=_("transferência"),
        related_name="mudancas",
        on_delete=models.CASCADE,
    )
    campo = models.CharField(verbose_name=_("campo"), max_length=40)
    antes = models.TextField(verbose_name=_("valor anterior"), blank=True, default="")
    depois = models.TextField(verbose_name=_("valor novo"), blank=True, default="")
    em = models.DateTimeField(verbose_name=_("em"))
    versao = models.ForeignKey(
        VersaoDaCaptura,
        verbose_name=_("versão da captura"),
        related_name="+",
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
    )

    service = ServicoDeRegistroDoTransferegov()

    class Meta:
        verbose_name = _("Mudança da transferência")
        verbose_name_plural = _("Mudanças da transferência")
        ordering = ("transferencia_id", "em", "id")

    def __str__(self):
        return f"{self.transferencia_id} {self.campo}"


class MetaDaTransferencia(models.Model):
    """Uma meta do plano de trabalho da transferência. Derivada: é refeita inteira a cada
    transformação da transferência, como os eventos
    (docs/specs/transferegov/metas.md, TGV-MET-020 e 021)."""

    transferencia = models.ForeignKey(
        Transferencia,
        verbose_name=_("transferência"),
        related_name="metas",
        on_delete=models.CASCADE,
    )
    ordem = models.PositiveIntegerField(verbose_name=_("ordem"))
    numero = models.CharField(
        verbose_name=_("número"), max_length=60, blank=True, default=""
    )
    descricao = models.TextField(verbose_name=_("descrição"), blank=True, default="")
    inicio = models.DateField(verbose_name=_("início"), blank=True, null=True)
    fim = models.DateField(verbose_name=_("fim"), blank=True, null=True)
    valor = models.DecimalField(
        verbose_name=_("valor"),
        max_digits=18,
        decimal_places=2,
        blank=True,
        null=True,
    )

    service = ServicoDeRegistroDoTransferegov()

    class Meta:
        verbose_name = _("Meta da transferência")
        verbose_name_plural = _("Metas da transferência")
        ordering = ("transferencia_id", "ordem")

    def __str__(self):
        return f"{self.transferencia_id} meta {self.numero}"


class EtapaDaTransferencia(models.Model):
    """Uma etapa de uma meta da transferência. Derivada, como a meta
    (docs/specs/transferegov/metas.md, TGV-MET-020 e 021)."""

    meta = models.ForeignKey(
        MetaDaTransferencia,
        verbose_name=_("meta"),
        related_name="etapas",
        on_delete=models.CASCADE,
    )
    ordem = models.PositiveIntegerField(verbose_name=_("ordem"))
    numero = models.CharField(
        verbose_name=_("número"), max_length=60, blank=True, default=""
    )
    descricao = models.TextField(verbose_name=_("descrição"), blank=True, default="")
    inicio = models.DateField(verbose_name=_("início"), blank=True, null=True)
    fim = models.DateField(verbose_name=_("fim"), blank=True, null=True)
    valor = models.DecimalField(
        verbose_name=_("valor"),
        max_digits=18,
        decimal_places=2,
        blank=True,
        null=True,
    )

    service = ServicoDeRegistroDoTransferegov()

    class Meta:
        verbose_name = _("Etapa da transferência")
        verbose_name_plural = _("Etapas da transferência")
        ordering = ("meta_id", "ordem")

    def __str__(self):
        return f"{self.meta_id} etapa {self.numero}"


class EmendaDaTransferencia(models.Model):
    """Uma emenda parlamentar que financia a transferência. Derivada: é refeita inteira
    a cada transformação dela, como as metas
    (docs/specs/transferegov/emendas.md, TGV-EME-020 a 024)."""

    class Tipo(models.TextChoices):
        INDIVIDUAL = "individual", _("Individual")
        BANCADA = "bancada", _("Bancada")
        COMISSAO = "comissao", _("Comissão")
        RELATOR = "relator", _("Relator")
        OUTRO = "outro", _("Outro")

    transferencia = models.ForeignKey(
        Transferencia,
        verbose_name=_("transferência"),
        related_name="emendas",
        on_delete=models.CASCADE,
    )
    ordem = models.PositiveIntegerField(verbose_name=_("ordem"))
    numero = models.CharField(
        verbose_name=_("número"), max_length=60, blank=True, default=""
    )
    ano = models.PositiveSmallIntegerField(verbose_name=_("ano"), blank=True, null=True)
    parlamentar = models.CharField(
        verbose_name=_("parlamentar"), max_length=200, blank=True, default=""
    )
    chave_do_parlamentar = models.CharField(
        verbose_name=_("chave do parlamentar"),
        max_length=200,
        blank=True,
        default="",
        db_index=True,
    )
    tipo = models.CharField(
        verbose_name=_("tipo"),
        max_length=20,
        choices=Tipo.choices,
        blank=True,
        default="",
    )
    tipo_na_fonte = models.CharField(
        verbose_name=_("tipo na fonte"), max_length=60, blank=True, default=""
    )
    impositiva = models.BooleanField(
        verbose_name=_("impositiva"), blank=True, null=True
    )
    valor = models.DecimalField(
        verbose_name=_("valor"),
        max_digits=18,
        decimal_places=2,
        blank=True,
        null=True,
    )
    apoiadores = models.TextField(verbose_name=_("apoiadores"), blank=True, default="")

    service = ServicoDeRegistroDoTransferegov()

    class Meta:
        verbose_name = _("Emenda da transferência")
        verbose_name_plural = _("Emendas da transferência")
        ordering = ("transferencia_id", "ordem")

    def __str__(self):
        return f"{self.transferencia_id} emenda {self.numero}"


class TextoDaTransferencia(models.Model):
    """Um texto da justificativa da transferência. Derivado: é refeito inteiro a cada
    transformação dela (docs/specs/transferegov/justificativas.md, TGV-JUS-020 e 021).
    """

    class Tipo(models.TextChoices):
        JUSTIFICATIVA = "justificativa", _("Justificativa")
        DIAGNOSTICO = "diagnostico", _("Diagnóstico ou problema")
        OBJETIVOS = "objetivos", _("Objetivos")
        PUBLICO_ALVO = "publico_alvo", _("Público-alvo")
        RESULTADOS = "resultados", _("Resultados esperados")
        INTERESSES = "interesses", _("Interesses recíprocos")
        # docs/specs/transferegov/programas.md, TGV-PRO-022
        OBJETIVO_DO_PROGRAMA = "objetivo_programa", _("Objetivo do programa")

    transferencia = models.ForeignKey(
        Transferencia,
        verbose_name=_("transferência"),
        related_name="textos",
        on_delete=models.CASCADE,
    )
    ordem = models.PositiveIntegerField(verbose_name=_("ordem"))
    tipo = models.CharField(verbose_name=_("tipo"), max_length=20, choices=Tipo.choices)
    texto = models.TextField(verbose_name=_("texto"))

    service = ServicoDeRegistroDoTransferegov()

    class Meta:
        verbose_name = _("Texto da transferência")
        verbose_name_plural = _("Textos da transferência")
        ordering = ("transferencia_id", "ordem")

    def __str__(self):
        return f"{self.transferencia_id} {self.tipo}"


class AnaliseDaTransferencia(models.Model):
    """Uma análise da transferência, com o parecer. Derivada: é refeita inteira a cada
    transformação dela (docs/specs/transferegov/justificativas.md, TGV-JUS-020 e 022).
    """

    transferencia = models.ForeignKey(
        Transferencia,
        verbose_name=_("transferência"),
        related_name="analises",
        on_delete=models.CASCADE,
    )
    ordem = models.PositiveIntegerField(verbose_name=_("ordem"))
    data = models.DateField(verbose_name=_("data"), blank=True, null=True)
    tipo = models.CharField(
        verbose_name=_("tipo"), max_length=300, blank=True, default=""
    )
    resultado = models.CharField(
        verbose_name=_("resultado"), max_length=200, blank=True, default=""
    )
    parecer = models.TextField(verbose_name=_("parecer"), blank=True, default="")

    service = ServicoDeRegistroDoTransferegov()

    class Meta:
        verbose_name = _("Análise da transferência")
        verbose_name_plural = _("Análises da transferência")
        ordering = ("transferencia_id", "ordem")

    def __str__(self):
        return f"{self.transferencia_id} análise {self.ordem}"


class LancamentoDaTransferencia(models.Model):
    """Um documento financeiro da transferência: empenho, desembolso ou relatório de
    gestão. Derivado: é refeito inteiro a cada transformação dela
    (docs/specs/transferegov/execucao-financeira.md, TGV-FIN-022)."""

    class Tipo(models.TextChoices):
        EMPENHO = "empenho", _("Empenho")
        DESEMBOLSO = "desembolso", _("Desembolso")
        RELATORIO = "relatorio", _("Relatório de gestão")

    transferencia = models.ForeignKey(
        Transferencia,
        verbose_name=_("transferência"),
        related_name="lancamentos",
        on_delete=models.CASCADE,
    )
    ordem = models.PositiveIntegerField(verbose_name=_("ordem"))
    tipo = models.CharField(verbose_name=_("tipo"), max_length=20, choices=Tipo.choices)
    data = models.DateField(verbose_name=_("data"), blank=True, null=True)
    numero = models.CharField(
        verbose_name=_("número"), max_length=60, blank=True, default=""
    )
    situacao = models.CharField(
        verbose_name=_("situação"), max_length=200, blank=True, default=""
    )
    valor = models.DecimalField(
        verbose_name=_("valor"),
        max_digits=18,
        decimal_places=2,
        blank=True,
        null=True,
    )

    service = ServicoDeRegistroDoTransferegov()

    class Meta:
        verbose_name = _("Lançamento da transferência")
        verbose_name_plural = _("Lançamentos da transferência")
        ordering = ("transferencia_id", "ordem")

    def __str__(self):
        return f"{self.transferencia_id} {self.tipo} {self.numero}"
