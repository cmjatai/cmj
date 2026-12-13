"""O arquivo enviado, as mudanças que ele traz e as publicações
(docs/specs/zoneamento/atualizacao.md, ZON-ATU-001 a 006, 020 a 049)."""

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from cmj.zoneamento.models.m_desenho import DesenhoDaZona
from cmj.zoneamento.models.m_zona import Zona
from cmj.zoneamento.services.s_arquivo import ServicoDoArquivo
from cmj.zoneamento.services.s_mudanca import ServicoDaMudanca
from cmj.zoneamento.services.s_publicacao import ServicoDaPublicacao


class ArquivoDeZoneamento(models.Model):
    """Um envio, com o que foi lido dele. O original fica no armazenamento protegido, e aqui
    só o caminho (ZON-ATU-084): o model não tem campo de arquivo, para os signals globais de
    arquivo assinado não o alcançarem."""

    class Formato(models.TextChoices):
        DWG = "dwg", _("DWG")
        DXF = "dxf", _("DXF")
        GEOJSON = "geojson", _("GeoJSON")

    class Situacao(models.TextChoices):
        RECEBIDO = "recebido", _("Recebido")
        LENDO = "lendo", _("Lendo")
        A_COMPLETAR = "a_completar", _("A completar")
        EM_REVISAO = "em_revisao", _("Em revisão")
        PUBLICANDO = "publicando", _("Publicando")
        PUBLICADO = "publicado", _("Publicado")
        SEM_MUDANCAS = "sem_mudancas", _("Sem mudanças")
        REFERENCIA = "referencia", _("Referência")
        DESCARTADO = "descartado", _("Descartado")
        FALHOU = "falhou", _("Com falha")

    titulo = models.CharField(verbose_name=_("título"), max_length=160)
    data = models.DateField(
        verbose_name=_("data do desenho"),
        help_text=_("A que data o desenho se refere, e não a do envio."),
    )
    formato = models.CharField(
        verbose_name=_("formato"), max_length=8, choices=Formato.choices
    )
    nome = models.CharField(verbose_name=_("nome do arquivo"), max_length=255)
    caminho = models.CharField(verbose_name=_("caminho"), max_length=200, unique=True)
    tamanho = models.PositiveIntegerField(verbose_name=_("tamanho em bytes"))
    sha256 = models.CharField(
        verbose_name=_("resumo criptográfico"), max_length=64, unique=True
    )
    situacao = models.CharField(
        verbose_name=_("situação"),
        max_length=12,
        choices=Situacao.choices,
        default=Situacao.RECEBIDO,
    )
    situacao_desde = models.DateTimeField(verbose_name=_("nesta situação desde"))
    mensagem = models.CharField(
        verbose_name=_("explicação"), max_length=500, blank=True
    )
    escolhas = models.JSONField(
        verbose_name=_("camadas e tipos escolhidos"), default=dict, blank=True
    )
    leitura = models.JSONField(
        verbose_name=_("resumo da leitura"), default=dict, blank=True
    )
    desenho = models.JSONField(
        verbose_name=_("áreas lidas"),
        default=list,
        blank=True,
        help_text=_("Cada área com o tipo e os contornos em UTM."),
    )
    anterior = models.ForeignKey(
        "self",
        verbose_name=_("comparado com"),
        related_name="seguintes",
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
    )
    enviado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("enviado por"),
        related_name="+",
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
    )
    enviado_em = models.DateTimeField(verbose_name=_("enviado em"), auto_now_add=True)
    publicacao_pedida_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("publicação pedida por"),
        related_name="+",
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
    )

    service = ServicoDoArquivo()

    class Meta:
        verbose_name = _("Arquivo de zoneamento")
        verbose_name_plural = _("Arquivos de zoneamento")
        ordering = ("-enviado_em", "-pk")

    def __str__(self):
        return self.titulo

    @property
    def completo(self):
        """Traz a cidade inteira; o GeoJSON só vale dentro das áreas dele."""
        return self.formato != self.Formato.GEOJSON


class PublicacaoDoZoneamento(models.Model):
    """As mudanças aceitas de um arquivo, aplicadas ao mapa de uma vez."""

    arquivo = models.ForeignKey(
        ArquivoDeZoneamento,
        verbose_name=_("arquivo"),
        related_name="publicacoes",
        on_delete=models.PROTECT,
    )
    publicada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("publicada por"),
        related_name="+",
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
    )
    publicada_em = models.DateTimeField(
        verbose_name=_("publicada em"), auto_now_add=True
    )
    volta_pedida_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("volta pedida por"),
        related_name="+",
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
    )
    desfeita_em = models.DateTimeField(
        verbose_name=_("desfeita em"), blank=True, null=True
    )

    service = ServicoDaPublicacao()

    class Meta:
        verbose_name = _("Publicação do zoneamento")
        verbose_name_plural = _("Publicações do zoneamento")
        ordering = ("-pk",)

    def __str__(self):
        return f"{self.arquivo} ({self.pk})"


class TrocaDeDesenho(models.Model):
    """O que uma publicação fez com uma zona. Sem ``anterior``, a zona nasceu nela; sem
    ``novo``, saiu do mapa. É por aqui que se desfaz (ZON-ATU-045)."""

    publicacao = models.ForeignKey(
        PublicacaoDoZoneamento,
        verbose_name=_("publicação"),
        related_name="trocas",
        on_delete=models.CASCADE,
    )
    zona = models.ForeignKey(
        Zona, verbose_name=_("zona"), related_name="+", on_delete=models.PROTECT
    )
    anterior = models.ForeignKey(
        DesenhoDaZona,
        verbose_name=_("desenho anterior"),
        related_name="+",
        blank=True,
        null=True,
        on_delete=models.PROTECT,
    )
    novo = models.ForeignKey(
        DesenhoDaZona,
        verbose_name=_("desenho novo"),
        related_name="+",
        blank=True,
        null=True,
        on_delete=models.PROTECT,
    )

    service = ServicoDaPublicacao()

    class Meta:
        verbose_name = _("Troca de desenho")
        verbose_name_plural = _("Trocas de desenho")
        ordering = ("pk",)
        constraints = [
            models.UniqueConstraint(
                fields=("publicacao", "zona"), name="zoneamento_uma_troca_por_zona"
            )
        ]

    def __str__(self):
        return str(self.zona)


class MudancaDoArquivo(models.Model):
    """Uma área que tem um tipo no arquivo e outro no anterior, com a decisão da pessoa."""

    class Decisao(models.TextChoices):
        PENDENTE = "pendente", _("Sem decisão")
        ACEITA = "aceita", _("Aceita")
        RECUSADA = "recusada", _("Recusada")

    arquivo = models.ForeignKey(
        ArquivoDeZoneamento,
        verbose_name=_("arquivo"),
        related_name="mudancas",
        on_delete=models.CASCADE,
    )
    ordem = models.PositiveIntegerField(verbose_name=_("ordem"))
    de = models.CharField(verbose_name=_("tipo de antes"), max_length=10, blank=True)
    para = models.CharField(verbose_name=_("tipo de agora"), max_length=10, blank=True)
    geometria = models.JSONField(verbose_name=_("geometria"))
    hectares = models.DecimalField(
        verbose_name=_("área em hectares"), max_digits=10, decimal_places=2
    )
    diverge = models.BooleanField(
        verbose_name=_("o mapa já diferia do arquivo anterior"), default=False
    )
    atingidas = models.JSONField(
        verbose_name=_("zonas que perdem área"),
        default=list,
        blank=True,
        help_text=_("Cada uma com a chave da zona e os hectares."),
    )
    sobrepostas = models.JSONField(
        verbose_name=_("zonas que continuam ali"),
        default=list,
        blank=True,
        help_text=_(
            "As desenhadas por cima das outras, com a chave e se é ela que aparece no mapa."
        ),
    )
    indicada = models.ForeignKey(
        Zona,
        verbose_name=_("zona que o arquivo indica"),
        related_name="+",
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
    )
    sugestoes = models.JSONField(
        verbose_name=_("destinos possíveis"), default=list, blank=True
    )
    decisao = models.CharField(
        verbose_name=_("decisão"),
        max_length=8,
        choices=Decisao.choices,
        default=Decisao.PENDENTE,
    )
    destino = models.ForeignKey(
        Zona,
        verbose_name=_("destino"),
        related_name="+",
        blank=True,
        null=True,
        on_delete=models.PROTECT,
    )
    lei = models.CharField(verbose_name=_("lei que ampara"), max_length=160, blank=True)
    decidido_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("decidido por"),
        related_name="+",
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
    )
    decidido_em = models.DateTimeField(
        verbose_name=_("decidido em"), blank=True, null=True
    )
    publicacao = models.ForeignKey(
        PublicacaoDoZoneamento,
        verbose_name=_("publicação"),
        related_name="mudancas",
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
    )

    service = ServicoDaMudanca()

    class Meta:
        verbose_name = _("Mudança do arquivo")
        verbose_name_plural = _("Mudanças dos arquivos")
        ordering = ("arquivo", "ordem")
        constraints = [
            models.UniqueConstraint(
                fields=("arquivo", "ordem"), name="zoneamento_ordem_da_mudanca"
            )
        ]

    def __str__(self):
        return f"{self.de or '-'} -> {self.para or '-'} ({self.hectares} ha)"
