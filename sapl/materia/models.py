import glob
import hashlib
import logging
import os
import tempfile
import time
import zipfile
from datetime import datetime, timedelta

import requests
from django.conf import settings
from django.contrib.auth.models import Group
from django.contrib.contenttypes.fields import GenericRelation
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.core.serializers.json import DjangoJSONEncoder
from django.db import models, transaction
from django.db.models import F, Max, Q
from django.db.models.deletion import PROTECT
from django.db.models.fields.json import JSONField
from django.db.models.functions import Concat
from django.template import defaultfilters
from django.urls import reverse
from django.utils import formats, timezone
from django.utils.text import slugify
from django.utils.translation import gettext_lazy as _
from model_utils import Choices
from weasyprint import HTML

from cmj.core.models import CertidaoPublicacao
from cmj.diarios.models import VinculoDocDiarioOficial
from cmj.mixins import CommonMixin
from cmj.utils import media_cache_storage
from cmj.utils.utils_files import restringe_tipos_de_arquivo_txt
from cmj.utils.utils_report import pdf_url_fetcher
from sapl.base.models import SEQUENCIA_NUMERACAO_PROTOCOLO
from sapl.base.models import AppConfig as BaseAppConfig
from sapl.base.models import Autor, Metadata, TipoAutor
from sapl.comissoes.models import Comissao, Reuniao
from sapl.compilacao.models import PerfilEstruturalTextoArticulado, TextoArticulado
from sapl.materia.services.s_proposicao import ServicoDaProposicao
from sapl.parlamentares.models import Legislatura, Parlamentar
from sapl.utils import (
    RANGE_ANOS,
    YES_NO_CHOICES,
    OverwriteStorage,
    PortalFileField,
    SaplGenericForeignKey,
    SaplGenericRelation,
    gerar_hash_arquivo,
    get_settings_auth_user_model,
    texto_upload_path,
)

logger = logging.getLogger(__name__)

EM_TRAMITACAO = [(1, "Sim"), (0, "Não")]


def grupo_autor():
    try:
        grupo = Group.objects.get(name="Autor")
    except Group.DoesNotExist:
        return None
    return grupo.id


class TipoProposicao(models.Model):
    descricao = models.CharField(
        max_length=50,
        verbose_name=_("Descrição"),
        unique=True,
        error_messages={
            "unique": _("Já existe um Tipo de Proposição com esta descrição.")
        },
    )

    exige_assinatura_digital = models.BooleanField(
        default=True,
        verbose_name=_("Exigir Assinatura Digital"),
    )

    content_type = models.ForeignKey(
        ContentType,
        default=None,
        on_delete=models.PROTECT,
        verbose_name=_("Conversão de Meta-Tipos"),
        help_text=_("""
        Quando uma proposição é incorporada, ela é convertida de proposição
        para outro elemento dentro do Sapl. Existem alguns elementos que
        uma proposição pode se tornar. Defina este meta-tipo e em seguida
        escolha um Tipo Correspondente!
        """),
    )
    object_id = models.PositiveIntegerField(blank=True, null=True, default=None)
    tipo_conteudo_related = SaplGenericForeignKey(
        "content_type", "object_id", verbose_name=_("Tipo Correspondente")
    )

    tipo_autores = models.ManyToManyField(
        TipoAutor,
        blank=True,
        verbose_name=_("Tipos de Autores"),
        help_text=_("""
                    Tipo de Autores que pode enviar este tipo de Proposição.
                    """),
    )
    perfis = models.ManyToManyField(
        PerfilEstruturalTextoArticulado,
        blank=True,
        verbose_name=_("Perfis Estruturais de Textos Articulados"),
        help_text=_("""
                    Mesmo que em Configurações da Aplicação nas
                    Tabelas Auxiliares esteja definido que Proposições possam
                    utilizar Textos Articulados, ao gerar uma proposição,
                    a solução de Textos Articulados será disponibilizada se
                    o Tipo escolhido para a Proposição estiver associado a ao
                    menos um Perfil Estrutural de Texto Articulado.
                    """),
    )

    class Meta:
        verbose_name = _("Tipo de Proposição")
        verbose_name_plural = _("Tipos de Proposições")
        ordering = ["id"]

    def __str__(self):
        return self.descricao


class TipoMateriaManager(models.Manager):

    def reordene(self, exclude_pk=None):
        tipos = self.get_queryset()
        if exclude_pk:
            tipos = tipos.exclude(pk=exclude_pk)
        for sr, t in enumerate(tipos, 1):
            t.sequencia_regimental = sr
            t.save()

    def reposicione(self, pk, idx):
        tipos = self.reordene(exclude_pk=pk)

        self.get_queryset().filter(sequencia_regimental__gte=idx).update(
            sequencia_regimental=models.F("sequencia_regimental") + 1
        )

        self.get_queryset().filter(pk=pk).update(sequencia_regimental=idx)


AGRUPAMENTO_TIPOS_MATERIAS = (
    ("1", _("Nível 1")),
    ("2", _("Nível 2")),
    ("3", _("Nível 3")),
    ("4", _("Nível 4")),
    ("5", _("Nível 5")),
    ("6", _("Nível 6")),
    ("7", _("Nível 7")),
    ("8", _("Nível 8")),
    ("9", _("Nível 9")),
)


class TipoMateriaLegislativa(models.Model):
    objects = TipoMateriaManager()
    sigla = models.CharField(max_length=5, verbose_name=_("Sigla"))
    descricao = models.CharField(max_length=50, verbose_name=_("Descrição "))
    # XXX o que é isso ?
    num_automatica = models.BooleanField(default=False)
    # XXX o que é isso ?
    quorum_minimo_votacao = models.PositiveIntegerField(blank=True, null=True)

    limite_por_autor_tramitando = models.PositiveIntegerField(
        blank=True,
        null=True,
        default=0,
        verbose_name=_("Limitar Protocolo por Autor"),
    )

    limite_minimo_coletivo = models.PositiveIntegerField(
        blank=True,
        null=True,
        default=0,
        verbose_name=_("Não Impõe Limites de Protocolo acima deste valor"),
    )

    tipo_proposicao = SaplGenericRelation(
        TipoProposicao,
        related_query_name="tipomaterialegislativa_set",
        fields_search=(("descricao", "__icontains"), ("sigla", "__icontains")),
    )

    nivel_agrupamento = models.CharField(
        max_length=1,
        blank=True,
        verbose_name=_("Nível de Agrupamento"),
        choices=AGRUPAMENTO_TIPOS_MATERIAS,
    )

    sequencia_numeracao = models.CharField(
        max_length=1,
        blank=True,
        verbose_name=_("Sequência de numeração"),
        choices=SEQUENCIA_NUMERACAO_PROTOCOLO,
    )

    sequencia_regimental = models.PositiveIntegerField(
        default=0,
        verbose_name=_("Sequência Regimental"),
        help_text=_(
            "A sequência regimental diz respeito ao que define "
            "o regimento da Casa Legislativa sobre qual a ordem "
            "de entrada das proposições nas Sessões Plenárias."
        ),
    )

    turnos_aprovacao = models.PositiveIntegerField(
        default=1,
        verbose_name=_("Turnos para aprovação."),
    )

    prompt = models.TextField(blank=True, verbose_name=_("Prompt para Análise de IA."))

    class Meta:
        verbose_name = _("Tipo de Matéria Legislativa")
        verbose_name_plural = _("Tipos de Matérias Legislativas")
        ordering = ["sequencia_regimental", "descricao"]

    def __str__(self):
        return self.descricao


class RegimeTramitacao(models.Model):
    descricao = models.CharField(max_length=50, verbose_name=_("Descrição"))

    sequencia_regimental = models.PositiveIntegerField(
        default=0,
        verbose_name=_("Sequência Regimental"),
        help_text=_(
            "A sequência regimental diz respeito ao que define "
            "o regimento da Casa Legislativa sobre qual a ordem "
            "de entrada das proposições nas Sessões Plenárias."
        ),
    )

    class Meta:
        verbose_name = _("Regime de Tramitação")
        verbose_name_plural = _("Regimes de Tramitação")
        ordering = ["id"]

    def __str__(self):
        return self.descricao


class Origem(models.Model):
    sigla = models.CharField(max_length=10, verbose_name=_("Sigla"))
    nome = models.CharField(max_length=50, verbose_name=_("Nome"))

    class Meta:
        verbose_name = _("Origem")
        verbose_name_plural = _("Origens")
        ordering = ["id"]

    def __str__(self):
        return self.nome


TIPO_APRESENTACAO_CHOICES = Choices(
    ("O", "oral", _("Oral")), ("E", "escrita", _("Escrita"))
)


def materia_upload_path(instance, filename):
    return texto_upload_path(instance, filename, subpath=instance.ano)


def anexo_upload_path(instance, filename):
    return texto_upload_path(instance, filename, subpath=instance.materia.ano)


class MateriaLegislativaManager(models.Manager):

    use_for_related_fields = True

    def materias_anexadas(self):
        return self.get_anexacao("filter").annotate(
            data_anexacao=F("materia_anexada_set__data_anexacao")
        )

    def materias_desanexadas(self):
        return self.get_anexacao("exclude").annotate(
            data_desanexacao=F("materia_anexada_set__data_desanexacao")
        )

    def get_anexacao(self, type_select):
        return getattr(self.get_queryset(), type_select)(
            Q(materia_anexada_set__data_desanexacao__isnull=True)
            | Q(materia_anexada_set__data_desanexacao__gt=timezone.now())
        )

    def materias_anexadas_ordem_crescente(self):
        return self.materias_anexadas().order_by(
            "tipo__sequencia_regimental", "ano", "numero"
        )


class MateriaLegislativa(CommonMixin):

    objects = MateriaLegislativaManager()

    FIELDFILE_NAME = ("texto_original",)

    metadata = JSONField(
        verbose_name=_("Metadados"),
        blank=True,
        null=True,
        default=None,
        encoder=DjangoJSONEncoder,
    )

    tipo = models.ForeignKey(
        TipoMateriaLegislativa,
        on_delete=models.PROTECT,
        verbose_name=TipoMateriaLegislativa._meta.verbose_name,
    )
    numero = models.PositiveIntegerField(verbose_name=_("Número"))
    ano = models.PositiveSmallIntegerField(verbose_name=_("Ano"), choices=RANGE_ANOS)
    numero_protocolo = models.PositiveIntegerField(
        blank=True, null=True, verbose_name=_("Número do Protocolo")
    )
    data_apresentacao = models.DateField(verbose_name=_("Data de Apresentação"))
    tipo_apresentacao = models.CharField(
        max_length=1,
        blank=True,
        verbose_name=_("Tipo de Apresentação"),
        choices=TIPO_APRESENTACAO_CHOICES,
    )
    regime_tramitacao = models.ForeignKey(
        RegimeTramitacao, on_delete=models.PROTECT, verbose_name=_("Regime Tramitação")
    )
    data_publicacao = models.DateField(
        blank=True, null=True, verbose_name=_("Data de Publicação")
    )
    tipo_origem_externa = models.ForeignKey(
        TipoMateriaLegislativa,
        blank=True,
        null=True,
        related_name="tipo_origem_externa_set",
        on_delete=models.PROTECT,
        verbose_name=_("Tipo"),
    )
    numero_origem_externa = models.CharField(
        max_length=10, blank=True, verbose_name=_("Número")
    )
    ano_origem_externa = models.PositiveSmallIntegerField(
        blank=True, null=True, verbose_name=_("Ano"), choices=RANGE_ANOS
    )
    data_origem_externa = models.DateField(
        blank=True, null=True, verbose_name=_("Data")
    )
    local_origem_externa = models.ForeignKey(
        Origem,
        blank=True,
        null=True,
        on_delete=models.PROTECT,
        verbose_name=_("Local de Origem"),
    )
    apelido = models.CharField(max_length=50, blank=True, verbose_name=_("Apelido"))
    dias_prazo = models.PositiveIntegerField(
        blank=True, null=True, verbose_name=_("Dias Prazo")
    )
    data_fim_prazo = models.DateField(
        blank=True, null=True, verbose_name=_("Data Fim Prazo")
    )
    em_tramitacao = models.BooleanField(
        verbose_name=_("Em Tramitação?"), default=False, choices=YES_NO_CHOICES
    )
    polemica = models.BooleanField(
        null=True, blank=True, verbose_name=_("Matéria Polêmica?")
    )
    objeto = models.CharField(max_length=150, blank=True, verbose_name=_("Objeto"))
    complementar = models.BooleanField(
        null=True, blank=True, verbose_name=_("É Complementar?")
    )
    ementa = models.TextField(verbose_name=_("Ementa"))
    indexacao = models.TextField(blank=True, verbose_name=_("Indexação"))
    observacao = models.TextField(blank=True, verbose_name=_("Observação"))
    resultado = models.TextField(blank=True)
    # XXX novo

    anexadas = models.ManyToManyField(
        "self",
        blank=True,
        through="Anexada",
        symmetrical=False,
        related_name="anexo_de",
        through_fields=("materia_principal", "materia_anexada"),
    )

    similaridades = models.ManyToManyField(
        "self",
        blank=True,
        through="AnaliseSimilaridade",
        symmetrical=False,
        related_name="similaridade_set",
        through_fields=("materia_1", "materia_2"),
    )

    assuntos = models.ManyToManyField(
        "AssuntoMateria",
        blank=True,
        through="MateriaAssunto",
        symmetrical=False,
        through_fields=("materia", "assunto"),
    )
    texto_original = PortalFileField(
        blank=True,
        null=True,
        upload_to=materia_upload_path,
        verbose_name=_("Texto Original"),
        storage=OverwriteStorage(),
        validators=[restringe_tipos_de_arquivo_txt],
        max_length=512,
    )

    autores = models.ManyToManyField(
        Autor,
        through="Autoria",
        through_fields=("materia", "autor"),
        symmetrical=False,
    )

    data_ultima_atualizacao = models.DateTimeField(
        blank=True, null=True, auto_now=True, verbose_name=_("Data")
    )

    user = models.ForeignKey(
        get_settings_auth_user_model(),
        verbose_name=_("Usuário"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
    )
    ip = models.CharField(verbose_name=_("IP"), max_length=30, blank=True, default="")

    arquivado = models.BooleanField(
        verbose_name=_("Arquivamento completo?"), default=False, choices=YES_NO_CHOICES
    )

    checkcheck = models.BooleanField(
        verbose_name=_("Processo Legislativo Auditado?"),
        default=False,
        choices=YES_NO_CHOICES,
    )

    url_video = models.URLField(
        max_length=150,
        blank=True,
        verbose_name=_("URL Arquivo Vídeo (Formatos MP4 / FLV / WebM)"),
    )

    texto_articulado = GenericRelation(
        TextoArticulado, related_query_name="texto_articulado"
    )

    proposicao = GenericRelation("Proposicao", related_query_name="proposicao")

    protocolo_gr = GenericRelation(
        "protocoloadm.Protocolo",
        object_id_field="conteudo_object_id",
        content_type_field="conteudo_content_type",
        related_query_name="protocolo_gr",
    )

    _certidao = GenericRelation(
        CertidaoPublicacao, related_query_name="materialegislativa_cert"
    )

    _metadata_model = GenericRelation(
        Metadata, related_query_name="materialegislativa_metadata"
    )

    _diario = GenericRelation(
        VinculoDocDiarioOficial, related_query_name="materialegislativa_diario"
    )

    class Meta:
        verbose_name = _("Matéria Legislativa")
        verbose_name_plural = _("Matérias Legislativas")
        # unique_together = (("tipo", "numero", "ano"),)
        ordering = ["-id"]
        permissions = (
            ("can_access_impressos", "Can access impressos"),
            ("can_check_complete", "Pode checar conclusão de processo"),
        )
        indexes = [
            models.Index(fields=["-em_tramitacao"]),
            models.Index(fields=["-data_apresentacao"]),
            models.Index(fields=["-data_apresentacao", "-id"]),
        ]

    @property
    def __descr__(self):
        return str(self.ementa)

    @property
    def render_description(self):
        return str(self.ementa)

    @property
    def certidao(self):
        return self._certidao.order_by("-id").first()

    @property
    def metadata_model(self):
        return self._metadata_model.order_by("-id").first()

    @property
    def diariosoficiais(self):
        return self._diario.all()

    @property
    def diariooficial(self):
        try:
            return self._diario.all().first().diario
        except:
            return None

    def __str__(self):
        return _("%(tipo)s nº %(numero)s de %(ano)s") % {
            "tipo": self.tipo,
            "numero": self.numero,
            "ano": self.ano,
        }

    @property
    def is_signed(self):
        try:
            return (
                self.metadata
                and self.metadata["signs"]
                and self.metadata["signs"]["texto_original"]
                and self.metadata["signs"]["texto_original"]["signs"]
            )
        except:
            return False

    @property
    def epigrafe(self):
        return _("%(tipo)s nº %(numero)s de %(data)s") % {
            "tipo": self.tipo,
            "numero": self.numero,
            "data": defaultfilters.date(self.data_apresentacao, r"d \d\e F \d\e Y"),
        }

    @property
    def epigrafe_short(self):
        return "{} {:03d}/{}".format(self.tipo.sigla, self.numero, self.ano)

    def data_entrada_protocolo(self):
        """
        hack: recuperar a data de entrada do protocolo sem gerar
        dependência circular
        """
        from sapl.protocoloadm.models import Protocolo

        if self.ano and self.numero_protocolo:
            protocolo = Protocolo.objects.filter(
                ano=self.ano, numero=self.numero_protocolo
            ).first()
            if protocolo:
                if protocolo.timestamp:
                    return protocolo.timestamp.date()
                elif protocolo.timestamp_data_hora_manual:
                    return protocolo.timestamp_data_hora_manual.date()
                elif protocolo.data:
                    return protocolo.data

            return ""

    def delete(self, using=None, keep_parents=False):
        if self.texto_original:
            self.texto_original.delete()

        for p in self.proposicao.all():
            p.conteudo_gerado_related = None
            p.cancelado = True
            p.save()

        for p in self.protocolo_gr.all():
            p.conteudo_protocolado = None
            p.save()

        return models.Model.delete(self, using=using, keep_parents=keep_parents)

    def save(
        self, force_insert=False, force_update=False, using=None, update_fields=None
    ):

        if not self.pk and self.texto_original:
            texto_original = self.texto_original
            self.texto_original = None
            models.Model.save(
                self,
                force_insert=force_insert,
                force_update=force_update,
                using=using,
                update_fields=update_fields,
            )
            self.texto_original = texto_original

        if self.texto_original:
            self.clear_cache()

        return models.Model.save(
            self,
            force_insert=force_insert,
            force_update=force_update,
            using=using,
            update_fields=update_fields,
        )

    @property
    def autografos(self):
        return self.normajuridica_set.filter(tipo_id=27)

    @property
    def normajuridicas(self):
        return self.normajuridica_set.exclude(tipo_id=27)

    def normajuridica(self):
        return self.normajuridica_set.exclude(tipo_id=27).first()

    def autografosvinculado_a_normajuridica(self):
        nr = (
            self.normajuridica_set.exclude(tipo_id=27)
            .first()
            .norma_principal.filter(norma_relacionada__tipo_id=27)
        )
        return nr

    @property
    def ultima_tramitacao(self):
        return self.tramitacao_set.first()

    def ultima_tramitacao_id(self):
        ultima = self.ultima_tramitacao
        if ultima:
            return ultima.id
        else:
            return None

    def autores_coautores(self):
        autorias = [
            autoria.autor
            for autoria in Autoria.objects.autores_coautores().filter(materia=self)
        ]
        return autorias

    @transaction.atomic
    def homologar(self, refazer=False, x=193, y=50):
        """Protocola, vincula os autores e grava os selos de protocolo e de votação.

        ``refazer`` (superusuário): refaz tudo a partir do original, como o SP e o
        SV da ordem do dia. Sem ele, só faz o que ainda falta: protocolo, autoria,
        selo de protocolo e selos de votação existentes são mantidos. Devolve as
        falhas (CORE-ASS-009).
        """
        from cmj.core.services.s_assinatura_pdf import AssinadorDePdf
        from sapl.protocoloadm.models import Protocolo
        from sapl.sessao.tasks import task_add_selo_votacao_function

        protocolo = self.protocolo_gr.first()

        # tem assinaturas eletrônicas?
        metadata = self.metadata or {}
        assinaturas = (
            metadata.get("signs", {}).get("texto_original", {}).get("signs", [])
        )
        assinantes = map(lambda x: x[0], assinaturas)

        # obtendo autores via assinantes das assinaturas eletrônicas
        # e criando as autorias correspondentes caso não existam ainda
        autores_via_assinantes = []
        if assinantes:
            autores_via_assinantes = Autor.objects.filter(
                content_type=ContentType.objects.get_for_model(Parlamentar),
                parlamentar_set__nome_completo__in=assinantes,
            )

            if refazer:
                # limpando autorias existentes para evitar duplicidade
                Autoria.objects.filter(
                    materia=self, autor__in=autores_via_assinantes
                ).delete()

        for a in autores_via_assinantes:
            Autoria.objects.get_or_create(
                materia=self, autor=a, defaults={"primeiro_autor": True}
            )

        autores = self.autores.all()
        autor = autores.first()

        if not protocolo:
            numeracao = BaseAppConfig.attr("sequencia_numeracao_protocolo")
            p = Protocolo()
            p.numero = Protocolo.get_proximo_numero_protocolo(numeracao=numeracao)
            p.ano = self.ano
            p.timestamp_data_hora_manual = timezone.now()
            p.timestamp = timezone.now()
            p.tipo_protocolo = 1
            p.tipo_processo = 1
            p.interessado = str(autor) if autor else ""
            p.email = ""
            p.autor = autor if autor else None
            p.assunto_ementa = self.ementa
            p.tipo_content_type = ContentType.objects.get_for_model(
                TipoMateriaLegislativa
            )
            p.tipo_object_id = self.tipo_id
            p.conteudo_content_type = ContentType.objects.get_for_model(
                MateriaLegislativa
            )
            p.conteudo_object_id = self.id
            p.numero_paginas = self.paginas
            p.save()
            protocolo = p

        # protocolo sem timestamp (informado à mão): vale a data dele, se houver
        data_protocolo = (
            protocolo.timestamp.date() if protocolo.timestamp else protocolo.data
        )
        if not self.numero_protocolo or (
            data_protocolo and self.data_apresentacao != data_protocolo
        ):
            self.numero_protocolo = protocolo.numero
            if data_protocolo:
                self.data_apresentacao = protocolo.timestamp or protocolo.data
            self.save()

        assinador = AssinadorDePdf.from_settings()
        falhas = []
        if self.metadata is None:
            self.metadata = {}
        if refazer:
            self.metadata["selos"] = {}
        selo_ja_gravado = "cert_protocolo" in self.metadata.get("selos", {})

        for field_file in () if selo_ja_gravado else self.FIELDFILE_NAME:
            arquivo = getattr(self, field_file)

            params = {
                "data_ocorrencia": formats.date_format(
                    (
                        timezone.localtime(protocolo.timestamp)
                        if protocolo.timestamp
                        else protocolo.data
                    ),
                    "d/m/Y",
                ),
                "hora_ocorrencia": formats.date_format(
                    (
                        timezone.localtime(protocolo.timestamp)
                        if protocolo.timestamp
                        else protocolo.hora
                    ),
                    "H:i",
                ),
                "data_comando": formats.date_format(timezone.localtime(), "d/m/Y"),
                "hora_comando": formats.date_format(timezone.localtime(), "H:i"),
                "titulopre": "Protocolo: {}/{}".format(protocolo.numero, protocolo.ano),
                "titulo": self.epigrafe_short,
                "titulopos": "",
                "x": x,
                "y": y,
                "w": 12,
                "h": 60,
                "cor": "0, 76, 64, 255",
            }

            resultado = assinador.assinar(
                "cert_protocolo",
                arquivo.path,
                params,
                original=arquivo.original_path if refazer else None,
            )
            if not resultado.confirmada:
                falhas.append(resultado.motivo)
                continue
            params["compression"] = resultado.compressao
            self.metadata.setdefault("selos", {})["cert_protocolo"] = params

        if falhas:
            return falhas

        self.save()

        # CORE-ASS-009: com o protocolo novo confirmado, os selos das votações são refeitos
        if refazer:
            self.registrovotacao_set.all().update(selo_votacao=False)
        # a falha de um selo de votação aparece ao operador, sem desfazer o protocolo
        return (
            task_add_selo_votacao_function(
                list(self.registrovotacao_set.values_list("id", flat=True))
            )
            or []
        )

    def clear_cache(self, page=None, error=0):
        try:
            fcache = glob.glob(
                f"{self.texto_original.path}-p{page:0>3}*"
                if page
                else f"{self.texto_original.path}*.png"
            )

            for f in fcache:
                os.remove(f)

        except Exception as e:
            if not error:
                error = 1
            logger.error(f"Erro ao limpar cache de: {self.texto_original.path}. {e}")

        if error == 1:
            time.sleep(3)
            self.clear_cache(page=page, error=2)

    def zip_process(self, original=False, force=False):
        from sapl.sessao.models import OrdemDia, SessaoPlenaria

        ff = "original_path" if original else "path"

        opt = self._meta

        materias = set()

        # Coleta todas as matérias relacionadas, recursivamente em anexadas e anexo_de
        def collect_related(m):
            if m in materias:
                return
            materias.add(m)

            for a in m.materia_principal_set.filter(data_desanexacao__isnull=True):
                collect_related(a.materia_anexada)

            for a in m.materia_anexada_set.filter(data_desanexacao__isnull=True):
                collect_related(a.materia_principal)

        collect_related(self)

        m_paths = {}

        principal = self

        def get_anexadas_from(m, prefixo="", parents=[]):
            if m.id in parents:
                return
            parents.append(m.id)

            p = getattr(m.texto_original, ff)

            if hasattr(m, "emendaloa"):
                arcname = "{}-{}-{}--{}".format(prefixo, m.ano, m.numero, m.id)
                arcname = slugify(arcname)
                unidade_orcamentaria = (
                    f"{m.emendaloa.unidade.codigo}-{m.emendaloa.unidade.especificacao}"
                )
                unidade_orcamentaria = slugify(unidade_orcamentaria)
                arcname = f"{unidade_orcamentaria}/{arcname}"
            else:
                arcname = "{}-ML-{}-{}-{}-{}-{}".format(
                    prefixo,
                    m.ano,
                    m.numero,
                    m.tipo.sigla,
                    m.tipo.descricao,
                    m.id,
                )
                arcname = slugify(arcname)

            m_paths[p] = (
                m,
                prefixo,
                p,
                arcname,
                datetime.combine(m.data_apresentacao, datetime.min.time()),
            )

        # Adiciona a própria matéria, suas anexadas e seus docs acessórios
        try:
            for m in materias:
                get_anexadas_from(m)
        except Exception as e:
            logger.error(f"Erro ao adicionar matéria e anexadas para zip: {e}")

        m_paths_temp = list(m_paths.values())
        m_paths_temp.sort(key=lambda x: x[-1])
        materia_root = m_paths_temp[0][0]

        use_cache = True

        if materia_root.checkcheck or materia_root.normajuridicas:
            now = timezone.localtime()
            if not materia_root.normajuridicas:
                if materia_root.data_apresentacao > (now - timedelta(days=30)).date():
                    use_cache = False
            else:
                norma = materia_root.normajuridicas.first()
                if (norma.data_publicacao or norma.data) > (
                    now - timedelta(days=15)
                ).date():
                    use_cache = False

            if use_cache:
                path_cache = "{}-{}-{}".format(
                    opt.app_label,
                    opt.model_name,
                    f"cache-{materia_root.ano}-{materia_root.tipo.sigla}-{materia_root.numero}-{materia_root.id}",
                )

                path_cache = slugify(path_cache)
                path_cache += ".zip"

                if not force and media_cache_storage.exists(path_cache):
                    return materia_root, media_cache_storage.path(path_cache)
                elif force and media_cache_storage.exists(path_cache):
                    media_cache_storage.delete(path_cache)

        try:
            for m in materias:
                # utilizar lib requests e baixar a ata eletronicamente, salvando em um arquivo temporário para adicionar ao zip
                url = reverse(
                    "sapl.materia:materia_legislativa_espelho",
                    args=[m.id],
                )
                url = f"{settings.BASE_URL}{url}"

                response = requests.get(url)
                response.raise_for_status()

                arcname = f"MateriaEspelho-{m.id}"
                arcname = slugify(arcname)
                with tempfile.NamedTemporaryFile(
                    delete=False, suffix=".pdf"
                ) as tmp_espelho:
                    tmp_espelho.write(response.content)
                    tmp_espelho.flush()
                    m_paths[tmp_espelho.name] = (
                        m,
                        "MateriaEspelho",
                        tmp_espelho.name,
                        arcname,
                        datetime.combine(m.data_apresentacao, datetime.min.time())
                        + timedelta(seconds=1),
                    )
        except Exception as e:
            logger.error(f"Erro ao gerar espelhos: {e}")

        def get_docs_acessorios_from(m, prefixo="", parents=[]):
            if m.id in parents:
                return
            parents.append(m.id)

            for d in m.documentoacessorio_set.all():
                p = getattr(d.arquivo, ff)
                arcname = "{}-DA-{}-{}-{}-{}".format(
                    prefixo, d.ano, d.tipo.descricao, d.nome, d.id
                )
                arcname = slugify(arcname)
                m_paths[p] = (
                    d,
                    prefixo,
                    p,
                    arcname,
                    datetime.combine(d.data, datetime.min.time())
                    + timedelta(seconds=2),
                )

        # Adiciona a própria matéria, suas anexadas e seus docs acessórios
        try:
            for m in materias:
                get_docs_acessorios_from(m)
        except Exception as e:
            logger.error(f"Erro ao adicionar documentos acessórios para zip: {e}")

        for m in materias:
            for df in m.diariosoficiais:
                if df.diario.arquivo:
                    p = getattr(df.diario.arquivo, ff)
                    arcname = f"DiarioOficial-Publicacao-Materia-{df.diario.id}"
                    arcname = slugify(arcname)
                    m_paths[p] = (
                        df.diario,
                        "DiarioOficial",
                        p,
                        arcname,
                        datetime.combine(df.diario.data, datetime.min.time()),
                    )

        # Adiciona os documentos administrativos relacionados à matéria e seus anexados
        def get_docadm_anexados_from(d, prefixo="", parents=[]):
            if d.id in parents:
                return
            parents.append(d.id)

            arcname = "{}-{}-{}-{}-{}-{}-{}".format(
                prefixo,
                "DA",
                d.ano,
                d.numero,
                d.tipo.sigla,
                d.tipo.descricao,
                d.id,
            )
            arcname = slugify(arcname)

            if d.texto_integral:
                p = getattr(d.texto_integral, ff)
                m_paths[p] = (
                    d,
                    "DocAdm",
                    p,
                    arcname,
                    datetime.combine(d.data, datetime.min.time())
                    + timedelta(seconds=2),
                )

            for danex in d.anexados.all():
                get_docadm_anexados_from(danex, prefixo=prefixo, parents=parents)

        try:
            for m in materias:
                docs_associacao_direta = list(m.documentoadministrativo_set.all())
                docs_vinculados = list(
                    map(lambda v: v.documento, m.vinculodocadminmateria_set.all())
                )

                for d in docs_associacao_direta + docs_vinculados:
                    get_docadm_anexados_from(d)
        except Exception as e:
            logger.error(f"Erro ao adicionar documentos administrativos para zip: {e}")

        try:
            # Captura as atas das reuniões com registro de votação aprovada/reprovadas
            for m in materias:
                for ordem in OrdemDia.objects.filter(materia=m).exclude(
                    registrovotacao_set__tipo_resultado_votacao__natureza="P"
                ):
                    arcname = f"SessaoPlenaria-{ordem.sessao_plenaria.id}"
                    arcname = slugify(arcname)
                    if ordem.sessao_plenaria.upload_ata:
                        p = getattr(ordem.sessao_plenaria.upload_ata, ff)
                        m_paths[p] = (
                            ordem.sessao_plenaria,
                            "SessaoPlenaria",
                            p,
                            arcname,
                            datetime.combine(
                                ordem.sessao_plenaria.data_inicio, datetime.min.time()
                            )
                            + timedelta(seconds=2),
                        )
                    else:
                        # utilizar lib requests e baixar a ata eletronicamente, salvando em um arquivo temporário para adicionar ao zip
                        url = reverse(
                            "sapl.sessao:resumo_ata_pdf",
                            args=[ordem.sessao_plenaria.id],
                        )
                        url = f"{settings.BASE_URL}{url}"

                        try:
                            response = requests.get(url)
                            response.raise_for_status()

                            with tempfile.NamedTemporaryFile(
                                delete=False, suffix=".pdf"
                            ) as tmp_ata:
                                tmp_ata.write(response.content)
                                tmp_ata.flush()
                                m_paths[tmp_ata.name] = (
                                    ordem.sessao_plenaria,
                                    "SessaoPlenaria",
                                    tmp_ata.name,
                                    arcname,
                                    datetime.combine(
                                        ordem.sessao_plenaria.data_inicio,
                                        datetime.min.time(),
                                    )
                                    + timedelta(seconds=2),
                                )
                        except Exception as e:
                            logger.error(
                                f"Erro ao baixar ata da sessão plenária para zip: {e}"
                            )
        except Exception as e:
            logger.error(f"Erro ao adicionar atas das reuniões para zip: {e}")

        for m in materias:
            for a in m.autografos:
                if a.texto_integral:
                    p = getattr(a.texto_integral, ff)
                    arcname = f"{a.epigrafe}-{a.id}"
                    arcname = slugify(arcname)
                    m_paths[p] = (
                        a,
                        "Autografo",
                        p,
                        arcname,
                        datetime.combine(a.data, datetime.min.time())
                        + timedelta(seconds=2),
                    )

        for m in materias:
            for n in m.normajuridicas:
                if n.texto_integral:
                    p = getattr(n.texto_integral, ff)
                    arcname = f"{n.epigrafe}-{n.id}"
                    arcname = slugify(arcname)
                    m_paths[p] = (
                        n,
                        "NormaJuridica",
                        p,
                        arcname,
                        datetime.combine(
                            (n.data_publicacao or n.data), datetime.min.time()
                        )
                        + timedelta(seconds=2),
                    )
                for d in n.diariosoficiais.all():
                    if d.diario.arquivo:
                        p = getattr(d.diario.arquivo, ff)
                        arcname = f"DiarioOficial-Publicacao-Norma-{d.diario.id}"
                        arcname = slugify(arcname)
                        m_paths[p] = (
                            d.diario,
                            "DiarioOficial",
                            p,
                            arcname,
                            datetime.combine(d.diario.data, datetime.min.time())
                            + timedelta(seconds=2),
                        )
                continue

                # TODO: gerar PDF do texto articulado
                if n.texto_articulado.exists():
                    ta = n.texto_articulado.first()
                    if ta and not ta.privacidade:
                        arcname = f"{n.epigrafe}-compilada-{ta.id}"
                        arcname = slugify(arcname)
                        url = reverse("sapl.compilacao:ta_text", args=[ta.id])
                        url = f"{settings.BASE_URL}{url}?print"

                        try:
                            response = requests.get(url)
                            response.raise_for_status()
                            with tempfile.NamedTemporaryFile(
                                delete=False, suffix=".pdf"
                            ) as tmp_ta:
                                html = response.content
                                # LOA-LST-082: todo PDF só busca data: e
                                # recursos do próprio portal
                                pdf = HTML(
                                    string=html,
                                    base_url=settings.BASE_URL,
                                    url_fetcher=pdf_url_fetcher(),
                                ).write_pdf(media_type="print")
                                tmp_ta.write(pdf)
                                tmp_ta.flush()
                                m_paths[tmp_ta.name] = (
                                    ta,
                                    "TextoArticulado",
                                    tmp_ta.name,
                                    arcname,
                                    datetime.combine(ta.data, datetime.min.time()),
                                )
                        except Exception as e:
                            logger.error(
                                f"Erro ao gerar PDF do texto articulado para zip: {e}"
                            )

        m_paths = list(m_paths.values())
        m_paths.sort(key=lambda x: x[-1])
        materia_root = None

        for i, prefixo, path, arcname, _ in m_paths:
            if isinstance(i, self.__class__):
                materia_root = i
                break

        def calc_hash(paths):
            hash_input = "".join(
                [
                    f"{i.id}-{prefixo}-{os.path.getmtime(path)}"
                    for i, prefixo, path, arqname, _ in paths
                ]
            ).encode("utf-8")
            md5 = hashlib.md5()
            md5.update(hash_input)
            return md5.hexdigest()

        if use_cache and (materia_root.checkcheck or materia_root.normajuridicas):
            hash_files = ""
        else:
            hash_files = calc_hash(m_paths)

        opt = self._meta

        path_cache_prefix = "{}-{}-{}".format(
            opt.app_label,
            opt.model_name,
            f"cache-{materia_root.ano}-{materia_root.tipo.sigla}-{materia_root.numero}-{materia_root.id}",
        )

        path_cache = slugify(path_cache_prefix + hash_files)
        path_cache += ".zip"

        if use_cache and not force and media_cache_storage.exists(path_cache):
            return materia_root, media_cache_storage.path(path_cache)
        elif force and media_cache_storage.exists(path_cache):
            media_cache_storage.delete(path_cache)

        # apagar tudo que começa com path_cache_prefix
        for filename in media_cache_storage.listdir("")[1]:
            if filename.startswith(slugify(path_cache_prefix)):
                media_cache_storage.delete(filename)

        # create manifest file for the zip archive
        idx = 1
        manifest_content = ""
        for i, prefixo, path, arcname, _ in m_paths:
            arcname = f'{idx:03}-{arcname}.{path.split(".")[-1] or "pdf"}'
            manifest_content += f"{arcname}\n      {i}\n"
            idx += 1

        with tempfile.SpooledTemporaryFile(max_size=512000000) as tmp:

            with zipfile.ZipFile(tmp, "w") as file:

                # add manifest file to the zip archive
                info = zipfile.ZipInfo("000-manifest.txt")
                info.date_time = time.localtime()[:6]
                info.compress_type = zipfile.ZIP_DEFLATED
                file.writestr(info, manifest_content)

                dt = time.localtime()[:6]
                idx = 1
                for i, prefixo, path, arcname, _ in m_paths:
                    arcname = f'{idx:03}-{arcname}.{path.split(".")[-1] or "pdf"}'
                    info = zipfile.ZipInfo(arcname)
                    info.date_time = dt
                    info.compress_type = zipfile.ZIP_DEFLATED
                    with open(path, "rb") as f:
                        file.writestr(info, f.read())
                    idx += 1
            tmp.seek(0)

            media_cache_storage.save(path_cache, tmp)
        return materia_root, media_cache_storage.path(path_cache)

    def pdf_generate_from_zip_process(self, original=False, force=False):
        materia_root, media_cache_zip_process = self.zip_process(original, force=force)

        # abrir aquivo zipado e criar um pdf merge de todos os pdfs de dentro do zip utilizando pymupdf
        from io import BytesIO

        import pymupdf  # PyMuPDF

        pdf_output = pymupdf.open()

        with zipfile.ZipFile(media_cache_zip_process, "r") as zip_file:
            for file_name in zip_file.namelist():
                if file_name.lower().endswith(".pdf"):
                    with zip_file.open(file_name) as f:
                        pdf_input = pymupdf.open(stream=f.read(), filetype="pdf")
                        pdf_input.bake()
                        pdf_output.insert_pdf(pdf_input)

        output_path = media_cache_zip_process.replace(".zip", ".pdf")
        pdf_output.save(output_path, garbage=4, deflate=True)
        pdf_output.close()

        return materia_root, output_path

    @staticmethod
    def get_proximo_numero(tipo, ano=None, numero_candidato=None):
        """
        Retorna o próximo número disponível para uma MateriaLegislativa
        baseado no tipo e nas configurações de numeração.

        IMPORTANTE: Este método utiliza select_for_update() e DEVE ser
        chamado dentro de uma transação (transaction.atomic) para garantir
        proteção contra race conditions em acessos concorrentes.

        Args:
            tipo: TipoMateriaLegislativa ou int/str - o tipo da matéria
            ano: int - o ano da matéria (default: ano atual)
            numero_candidato: int - número candidato/desejado (opcional).
                Se fornecido e disponível, será retornado. Caso contrário,
                retorna o próximo sequencial.

        Returns:
            tuple[int, int]: Uma tupla contendo (numero, ano) da matéria.
        """

        if ano is None:
            ano = timezone.now().year

        # Obtém a configuração de numeração
        numeracao = None
        try:
            numeracao = BaseAppConfig.attr("sequencia_numeracao_protocolo")
        except AttributeError:
            pass

        if not isinstance(tipo, TipoMateriaLegislativa):
            if tipo is None:
                raise ValidationError(_("O tipo é obrigatório."))

            try:
                tipo_id = int(tipo)
            except (ValueError, TypeError):
                raise ValidationError(_("Tipo inválido: '%s'") % tipo)

            try:
                tipo = TipoMateriaLegislativa.objects.get(pk=tipo_id)
            except TipoMateriaLegislativa.DoesNotExist:
                raise TipoMateriaLegislativa.DoesNotExist(
                    _("TipoMateriaLegislativa with pk '%s' does not exist.") % tipo_id
                )

        # Lock na linha do TipoMateriaLegislativa para serializar
        # gerações concorrentes de número do mesmo tipo.
        # Requer que o chamador esteja dentro de transaction.atomic().
        TipoMateriaLegislativa.objects.select_for_update().get(pk=tipo.pk)

        # O tipo pode sobrescrever a configuração global
        if tipo.sequencia_numeracao:
            numeracao = tipo.sequencia_numeracao

        # Calcula o próximo número baseado no tipo de numeração
        materias_select_for_update = MateriaLegislativa.objects.select_for_update()
        if numeracao == "A":  # Por ano
            numero = materias_select_for_update.filter(ano=ano, tipo=tipo).aggregate(
                Max("numero")
            )
        elif numeracao == "L":  # Por legislatura
            legislatura = Legislatura.objects.filter(
                data_inicio__year__lte=ano, data_fim__year__gte=ano
            ).first()
            if legislatura:
                data_inicio = legislatura.data_inicio
                data_fim = legislatura.data_fim
                numero = materias_select_for_update.filter(
                    data_apresentacao__gte=data_inicio,
                    data_apresentacao__lte=data_fim,
                    tipo=tipo,
                ).aggregate(Max("numero"))
            else:
                numero = {"numero__max": 0}
        elif numeracao == "U":  # Único/Universal
            numero = materias_select_for_update.filter(tipo=tipo).aggregate(
                Max("numero")
            )
        else:
            numero = {"numero__max": 0}

        # Converte o número candidato para inteiro, se possível
        numero_candidato_int = None
        if numero_candidato is not None:
            try:
                numero_candidato_int = int(numero_candidato)
            except (TypeError, ValueError):
                numero_candidato_int = None

        # Verifica se o número candidato está disponível
        if (
            numero_candidato_int is not None
            and not materias_select_for_update.filter(
                tipo=tipo, ano=ano, numero=numero_candidato_int
            ).exists()
        ):
            return numero_candidato_int, ano

        # Retorna o próximo número sequencial
        max_numero = numero["numero__max"]
        return ((max_numero + 1) if max_numero else 1), ano


class AutoriaManager(models.Manager):

    use_for_related_fields = True

    def autores_coautores(self):
        return self.get_queryset().order_by("-primeiro_autor", "autor__nome")


class Autoria(models.Model):

    objects = AutoriaManager()

    autor = models.ForeignKey(Autor, verbose_name=_("Autor"), on_delete=models.PROTECT)
    materia = models.ForeignKey(
        MateriaLegislativa,
        on_delete=models.CASCADE,
        verbose_name=_("Matéria Legislativa"),
    )
    primeiro_autor = models.BooleanField(
        verbose_name=_("Primeiro Autor"), choices=YES_NO_CHOICES, default=False
    )

    class Meta:
        verbose_name = _("Autoria")
        verbose_name_plural = _("Autorias")
        unique_together = (("autor", "materia"),)
        ordering = ("-primeiro_autor", "autor__nome")

    def __str__(self):
        return _("Autoria: %(autor)s - %(materia)s") % {
            "autor": self.autor,
            "materia": self.materia,
        }


class AcompanhamentoMateria(models.Model):
    usuario = models.CharField(max_length=50)
    materia = models.ForeignKey(MateriaLegislativa, on_delete=models.CASCADE)
    email = models.EmailField(max_length=100, verbose_name=_("E-mail"))
    data_cadastro = models.DateField(auto_now_add=True)
    hash = models.CharField(max_length=8)
    confirmado = models.BooleanField(default=False)

    class Meta:
        verbose_name = _("Acompanhamento de Matéria")
        verbose_name_plural = _("Acompanhamentos de Matéria")
        ordering = ["id"]

    def __str__(self):
        if self.data_cadastro is None:
            return _("%(materia)s - %(email)s") % {
                "materia": self.materia,
                "email": self.email,
            }
        else:
            return _("%(materia)s - %(email)s - Registrado em: %(data)s") % {
                "materia": self.materia,
                "email": self.email,
                "data": str(self.data_cadastro.strftime("%d/%m/%Y")),
            }


class PautaReuniao(models.Model):
    reuniao = models.ForeignKey(
        Reuniao,
        related_name="reuniao_set",
        on_delete=models.CASCADE,
        verbose_name=_("Reunião"),
    )
    materia = models.ForeignKey(
        MateriaLegislativa,
        related_name="materia_set",
        verbose_name=_("Matéria"),
        on_delete=PROTECT,
    )

    class Meta:
        verbose_name = _("Matéria da Pauta")
        verbose_name_plural = "Matérias da Pauta"
        ordering = ["id"]

    def __str__(self):
        return _("Reunião: %(reuniao)s" " - Matéria: %(materia)s") % {
            "reuniao": self.reuniao,
            "materia": self.materia,
        }


class Anexada(models.Model):
    materia_principal = models.ForeignKey(
        MateriaLegislativa,
        related_name="materia_principal_set",
        on_delete=models.CASCADE,
        verbose_name=_("Matéria Principal"),
    )
    materia_anexada = models.ForeignKey(
        MateriaLegislativa,
        related_name="materia_anexada_set",
        on_delete=models.CASCADE,
        verbose_name=_("Matéria Anexada"),
    )
    data_anexacao = models.DateField(verbose_name=_("Data Anexação"))
    data_desanexacao = models.DateField(
        blank=True, null=True, verbose_name=_("Data Desanexação")
    )

    class Meta:
        verbose_name = _("Anexada")
        verbose_name_plural = _("Anexadas")
        ordering = ["id"]

    def __str__(self):
        return _(
            "Principal: %(materia_principal)s" " - Anexada: %(materia_anexada)s"
        ) % {
            "materia_principal": self.materia_principal,
            "materia_anexada": self.materia_anexada,
        }


class AssuntoMateria(models.Model):
    assunto = models.CharField(max_length=50, verbose_name=_("Assunto"))
    dispositivo = models.CharField(
        max_length=200, blank=True, verbose_name=_("Descrição do Dispositivo Legal")
    )

    class Meta:
        verbose_name = _("Assunto de Matéria")
        verbose_name_plural = _("Assuntos de Matéria")
        ordering = ["assunto"]

    def __str__(self):
        return self.assunto


class DespachoInicial(models.Model):
    materia = models.ForeignKey(
        MateriaLegislativa, related_name="despachoinicial_set", on_delete=models.CASCADE
    )
    comissao = models.ForeignKey(
        Comissao, on_delete=models.CASCADE, verbose_name="Comissão"
    )

    class Meta:
        verbose_name = _("Despacho Inicial")
        verbose_name_plural = _("Despachos Iniciais")
        ordering = ["id"]

    def __str__(self):
        return _("%(materia)s - %(comissao)s") % {
            "materia": self.materia,
            "comissao": self.comissao,
        }


class TipoDocumento(models.Model):
    descricao = models.CharField(max_length=50, verbose_name=_("Tipo Documento"))

    tipo_proposicao = SaplGenericRelation(
        TipoProposicao,
        related_query_name="tipodocumento_set",
        fields_search=(("descricao", "__icontains"),),
    )

    limite_por_autor_tramitando = models.PositiveIntegerField(
        blank=True,
        null=True,
        default=0,
        verbose_name=_("Limitar Protocolo por Autor"),
    )

    limite_minimo_coletivo = models.PositiveIntegerField(
        blank=True,
        null=True,
        default=0,
        verbose_name=_("Não Impõe Limites de Protocolo acima deste valor"),
    )

    class Meta:
        verbose_name = _("Tipo de Documento")
        verbose_name_plural = _("Tipos de Documento")
        ordering = ["descricao"]

    def __str__(self):
        return self.descricao


class DocumentoAcessorio(CommonMixin):
    FIELDFILE_NAME = ("arquivo",)

    metadata = JSONField(
        verbose_name=_("Metadados"),
        blank=True,
        null=True,
        default=None,
        encoder=DjangoJSONEncoder,
    )

    materia = models.ForeignKey(MateriaLegislativa, on_delete=models.CASCADE)
    tipo = models.ForeignKey(
        TipoDocumento, on_delete=models.PROTECT, verbose_name=_("Tipo")
    )
    nome = models.CharField(max_length=50, verbose_name=_("Título do Documento"))

    data = models.DateField(blank=True, null=True, default=None, verbose_name=_("Data"))
    autor = models.CharField(max_length=200, blank=True, verbose_name=_("Autor"))
    ementa = models.TextField(blank=True, verbose_name=_("Ementa"))
    indexacao = models.TextField(blank=True)
    arquivo = PortalFileField(
        blank=True,
        null=True,
        upload_to=anexo_upload_path,
        verbose_name=_("Texto Integral"),
        storage=OverwriteStorage(),
        validators=[restringe_tipos_de_arquivo_txt],
        max_length=512,
    )

    proposicao = GenericRelation("Proposicao", related_query_name="proposicao")

    protocolo_gr = GenericRelation(
        "protocoloadm.Protocolo",
        object_id_field="conteudo_object_id",
        content_type_field="conteudo_content_type",
        related_query_name="protocolo_gr",
    )

    data_ultima_atualizacao = models.DateTimeField(
        blank=True, null=True, auto_now=True, verbose_name=_("Data")
    )

    @property
    def ano(self):
        return self.data.year

    @property
    def epigrafe_short(self):
        return self.nome

    class Meta:
        verbose_name = _("Documento Acessório")
        verbose_name_plural = _("Documentos Acessórios")
        ordering = "data", "id"

    @property
    def is_signed(self):
        try:
            return (
                self.metadata
                and self.metadata["signs"]
                and self.metadata["signs"]["arquivo"]
                and self.metadata["signs"]["arquivo"]["signs"]
            )
        except:
            return False

    def __str__(self):
        return _("%(tipo)s - %(nome)s de %(data)s por %(autor)s") % {
            "tipo": self.tipo,
            "nome": self.nome,
            "data": (
                formats.date_format(self.data, "SHORT_DATE_FORMAT") if self.data else ""
            ),
            "autor": self.autor,
        }

    def delete(self, using=None, keep_parents=False):

        for p in self.proposicao.all():
            p.conteudo_gerado_related = None
            p.save()

        for p in self.protocolo_gr.all():
            p.conteudo_protocolado = None
            p.save()

        arquivo = self.arquivo

        try:
            r = models.Model.delete(self, using=using, keep_parents=keep_parents)
        except Exception as e:

            for p in self.proposicao.all():
                p.conteudo_gerado_related = self
                p.save()
            raise Exception(e)

        if arquivo:
            arquivo.delete(save=False)

        return r

    def save(
        self, force_insert=False, force_update=False, using=None, update_fields=None
    ):

        if not self.pk and self.arquivo:
            arquivo = self.arquivo
            self.arquivo = None
            models.Model.save(
                self,
                force_insert=force_insert,
                force_update=force_update,
                using=using,
                update_fields=update_fields,
            )
            self.arquivo = arquivo

        return models.Model.save(
            self,
            force_insert=force_insert,
            force_update=force_update,
            using=using,
            update_fields=update_fields,
        )


class MateriaAssunto(models.Model):
    assunto = models.ForeignKey(
        AssuntoMateria, on_delete=models.CASCADE, verbose_name=_("Assunto")
    )
    materia = models.ForeignKey(
        MateriaLegislativa, on_delete=models.CASCADE, verbose_name=_("Matéria")
    )

    class Meta:
        verbose_name = _("Relação Matéria - Assunto")
        verbose_name_plural = _("Relações Matéria - Assunto")
        ordering = ["assunto__assunto"]

    def __str__(self):
        return _("%(materia)s - %(assunto)s") % {
            "materia": self.materia,
            "assunto": self.assunto,
        }


class Numeracao(models.Model):
    materia = models.ForeignKey(MateriaLegislativa, on_delete=models.CASCADE)
    tipo_materia = models.ForeignKey(
        TipoMateriaLegislativa,
        on_delete=models.PROTECT,
        verbose_name=_("Tipo de Matéria"),
    )
    numero_materia = models.CharField(max_length=5, verbose_name=_("Número"))
    ano_materia = models.PositiveSmallIntegerField(
        verbose_name=_("Ano"), choices=RANGE_ANOS
    )
    data_materia = models.DateField(verbose_name=_("Data"), null=True)

    class Meta:
        verbose_name = _("Numeração")
        verbose_name_plural = _("Numerações")
        ordering = (
            "materia",
            "tipo_materia",
            "numero_materia",
            "ano_materia",
            "data_materia",
        )

    def __str__(self):
        return _("%(numero)s/%(ano)s") % {
            "numero": self.numero_materia,
            "ano": self.ano_materia,
        }


class Orgao(models.Model):
    nome = models.CharField(max_length=60, verbose_name=_("Nome"))
    sigla = models.CharField(max_length=10, verbose_name=_("Sigla"))
    unidade_deliberativa = models.BooleanField(
        choices=YES_NO_CHOICES, verbose_name=(_("Unidade Deliberativa")), default=False
    )
    endereco = models.CharField(max_length=100, blank=True, verbose_name=_("Endereço"))
    telefone = models.CharField(max_length=50, blank=True, verbose_name=_("Telefone"))

    autor = SaplGenericRelation(
        Autor,
        related_query_name="orgao_set",
        fields_search=(("nome", "__icontains"), ("sigla", "__icontains")),
    )

    class Meta:
        verbose_name = _("Órgão")
        verbose_name_plural = _("Órgãos")
        ordering = ["nome"]

    def __str__(self):
        return _("%(nome)s - %(sigla)s") % {"nome": self.nome, "sigla": self.sigla}


class TipoFimRelatoria(models.Model):
    descricao = models.CharField(max_length=50, verbose_name=_("Tipo Fim Relatoria"))

    class Meta:
        verbose_name = _("Tipo Fim de Relatoria")
        verbose_name_plural = _("Tipos Fim de Relatoria")
        ordering = ["id"]

    def __str__(self):
        return self.descricao


class Relatoria(models.Model):
    materia = models.ForeignKey(MateriaLegislativa, on_delete=models.CASCADE)
    parlamentar = models.ForeignKey(
        Parlamentar, on_delete=models.CASCADE, verbose_name=_("Parlamentar")
    )
    tipo_fim_relatoria = models.ForeignKey(
        TipoFimRelatoria,
        blank=True,
        null=True,
        on_delete=models.PROTECT,
        verbose_name=_("Motivo Fim Relatoria"),
    )
    comissao = models.ForeignKey(
        Comissao,
        blank=True,
        null=True,
        on_delete=models.CASCADE,
        verbose_name=_("Comissão"),
    )
    data_designacao_relator = models.DateField(verbose_name=_("Data Designação"))
    data_destituicao_relator = models.DateField(
        blank=True, null=True, verbose_name=_("Data Destituição")
    )

    class Meta:
        verbose_name = _("Relatoria")
        verbose_name_plural = _("Relatorias")
        ordering = ["id"]

    def __str__(self):
        if self.tipo_fim_relatoria:
            return _("%(materia)s - %(tipo)s - %(data)s") % {
                "materia": self.materia,
                "tipo": self.tipo_fim_relatoria,
                "data": self.data_designacao_relator.strftime("%d/%m/%Y"),
            }
        else:
            return _("%(materia)s - %(data)s") % {
                "materia": self.materia,
                "data": self.data_designacao_relator.strftime("%d/%m/%Y"),
            }


class Parecer(models.Model):
    relatoria = models.ForeignKey(Relatoria, on_delete=models.CASCADE)
    materia = models.ForeignKey(MateriaLegislativa, on_delete=models.CASCADE)
    tipo_conclusao = models.CharField(max_length=3, blank=True)
    tipo_apresentacao = models.CharField(
        max_length=1, choices=TIPO_APRESENTACAO_CHOICES
    )
    parecer = models.TextField(blank=True)

    class Meta:
        verbose_name = _("Parecer")
        verbose_name_plural = _("Pareceres")
        ordering = ["id"]

    def __str__(self):
        return _("%(relatoria)s - %(tipo)s") % {
            "relatoria": self.relatoria,
            "tipo": self.tipo_apresentacao,
        }


class Proposicao(CommonMixin):

    FIELDFILE_NAME = ("texto_original",)

    service = ServicoDaProposicao()

    metadata = JSONField(
        verbose_name=_("Metadados"),
        blank=True,
        null=True,
        default=None,
        encoder=DjangoJSONEncoder,
    )

    autor = models.ForeignKey(Autor, null=True, blank=True, on_delete=models.PROTECT)
    tipo = models.ForeignKey(
        TipoProposicao,
        on_delete=models.PROTECT,
        blank=False,
        null=True,
        verbose_name=_("Tipo"),
    )

    # XXX data_envio was not null, but actual data said otherwise!!!
    data_envio = models.DateTimeField(
        blank=False, null=True, verbose_name=_("Data de Envio")
    )
    data_recebimento = models.DateTimeField(
        blank=True, null=True, verbose_name=_("Data de Recebimento")
    )
    data_devolucao = models.DateTimeField(
        blank=True, null=True, verbose_name=_("Data de Devolução")
    )

    descricao = models.TextField(verbose_name=_("Descrição"))
    justificativa_devolucao = models.CharField(
        max_length=200, blank=True, verbose_name=_("Justificativa da Devolução")
    )

    ano = models.PositiveSmallIntegerField(
        verbose_name=_("Ano"), default=None, blank=True, null=True, choices=RANGE_ANOS
    )

    numero_proposicao = models.PositiveIntegerField(
        blank=True, null=True, verbose_name=_("Número")
    )

    numero_materia_futuro = models.PositiveIntegerField(
        blank=True, null=True, verbose_name=_("Número Matéria")
    )

    hash_code = models.CharField(
        verbose_name=_("Código do Documento"), max_length=200, blank=True
    )

    """
    FIXME Campo não é necessário na modelagem e implementação atual para o
    módulo de proposições.
    E - Enviada é tratado pela condição do campo data_envio - se None n enviado
        se possui uma data, enviada
    R - Recebida é uma condição do campo data_recebimento - se None não receb.
        se possui uma data, enviada, recebida e incorporada
    I - A incorporação é automática ao ser recebida

    e ainda possui a condição de Devolvida onde o campo data_devolucao é
    direfente de None, fornecedo a informação para o usuário da data que o
    responsável devolveu bem como a justificativa da devolução.
    Essa informação fica disponível para o Autor até que ele envie novamente
    sua proposição ou resolva excluir.
    """
    # ind_enviado and ind_devolvido collapsed as char field (status)
    status = models.CharField(
        blank=True,
        max_length=1,
        choices=(("E", "Enviada"), ("R", "Recebida"), ("I", "Incorporada")),
        verbose_name=_("Status Proposição"),
    )

    texto_original = PortalFileField(
        upload_to=materia_upload_path,
        blank=True,
        null=True,
        verbose_name=_("Texto Original"),
        storage=OverwriteStorage(),
        validators=[restringe_tipos_de_arquivo_txt],
        max_length=512,
    )

    texto_articulado = GenericRelation(
        TextoArticulado, related_query_name="texto_articulado"
    )

    materia_de_vinculo = models.ForeignKey(
        MateriaLegislativa,
        blank=True,
        null=True,
        on_delete=models.CASCADE,
        verbose_name=_("Matéria anexadora"),
        related_name=_("proposicao_set"),
    )

    proposicao_vinculada = models.ForeignKey(
        "self",
        blank=True,
        null=True,
        on_delete=models.CASCADE,
        verbose_name=_("Proposição Vinculada"),
        related_name=_("proposicao_vinculada_set"),
    )

    content_type = models.ForeignKey(
        ContentType,
        default=None,
        blank=True,
        null=True,
        verbose_name=_("Tipo de Material Gerado"),
        on_delete=PROTECT,
    )
    object_id = models.PositiveIntegerField(blank=True, null=True, default=None)
    conteudo_gerado_related = SaplGenericForeignKey(
        "content_type", "object_id", verbose_name=_("Conteúdo Gerado")
    )

    observacao = models.TextField(blank=True, verbose_name=_("Observação"))
    cancelado = models.BooleanField(
        verbose_name=_("Cancelada ?"), choices=YES_NO_CHOICES, default=False
    )

    """# Ao ser recebida, irá gerar uma nova matéria ou um documento acessorio
    # de uma já existente
    materia_gerada = models.ForeignKey(
        MateriaLegislativa, blank=True, null=True,
        related_name=_('materia_gerada'))
    documento_gerado = models.ForeignKey(
        DocumentoAcessorio, blank=True, null=True)"""

    user = models.ForeignKey(
        get_settings_auth_user_model(),
        verbose_name=_("Usuário"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
    )
    ip = models.CharField(verbose_name=_("IP"), max_length=30, blank=True, default="")
    ultima_edicao = models.DateTimeField(
        verbose_name=_("Data e Hora da Edição"), blank=True, null=True
    )

    @property
    def perfis(self):
        return self.tipo.perfis.all()

    @property
    def title_type(self):
        return "%s nº _____ %s" % (
            self.tipo,
            formats.date_format(
                self.data_envio if self.data_envio else timezone.now(),
                r"\d\e d \d\e F \d\e Y",
            ),
        )

    class Meta:
        ordering = ["-data_recebimento"]
        verbose_name = _("Proposição")
        verbose_name_plural = _("Proposições")
        unique_together = (("content_type", "object_id"),)
        permissions = (
            (
                "detail_proposicao_enviada",
                _("Pode acessar detalhes de uma proposição enviada."),
            ),
            (
                "detail_proposicao_devolvida",
                _("Pode acessar detalhes de uma proposição devolvida."),
            ),
            (
                "detail_proposicao_incorporada",
                _("Pode acessar detalhes de uma proposição incorporada."),
            ),
        )

    def __str__(self):
        if self.ano and self.numero_proposicao:
            return "%s %s/%s" % (
                Proposicao._meta.verbose_name,
                self.numero_proposicao,
                self.ano,
            )
        else:
            if len(self.descricao) < 30:
                descricao = self.descricao[:28] + " ..."
            else:
                descricao = self.descricao

            return "%s %s/%s" % (Proposicao._meta.verbose_name, self.id, descricao)

    @property
    def epigrafe(self):
        return _("%(tipo)s nº %(numero)s de %(data)s") % {
            "tipo": self.tipo,
            "numero": self.numero_proposicao,
            "data": defaultfilters.date(
                self.data_envio if self.data_envio else timezone.now(),
                r"d \d\e F \d\e Y",
            ),
        }

    def delete(self, using=None, keep_parents=False):
        if self.texto_original:
            self.texto_original.delete()

        return models.Model.delete(self, using=using, keep_parents=keep_parents)

    def save(
        self, force_insert=False, force_update=False, using=None, update_fields=None
    ):

        hash_code = self.hash_code

        if not self.pk and self.texto_original:
            texto_original = self.texto_original
            self.texto_original = None
            models.Model.save(
                self,
                force_insert=force_insert,
                force_update=force_update,
                using=using,
                update_fields=update_fields,
            )
            self.texto_original = texto_original

        models.Model.save(
            self,
            force_insert=force_insert,
            force_update=force_update,
            using=using,
            update_fields=update_fields,
        )

        if self.texto_original:
            hash = ""
            try:
                hash = self.gerar_hash()
            except Exception as e:
                logger.error(
                    f"Erro ao gerar hash do arquivo: {self.texto_original.path}. {e}"
                )
                self.hash_code = ""

            if hash_code != hash:
                self.hash_code = hash
                models.Model.save(
                    self,
                    force_insert=False,
                    force_update=True,
                    using=using,
                    update_fields=["hash_code"],
                )

    def gerar_hash(self):
        hash = gerar_hash_arquivo(self.texto_original.path, str(self.pk))
        return hash or ""


class StatusTramitacao(models.Model):
    INDICADOR_CHOICES = Choices(("F", "fim", _("Fim")), ("R", "retorno", _("Retorno")))

    sigla = models.CharField(max_length=10, verbose_name=_("Sigla"))
    descricao = models.CharField(max_length=60, verbose_name=_("Descrição"))
    indicador = models.CharField(
        blank=True,
        max_length=1,
        verbose_name=_("Indicador da Tramitação"),
        choices=INDICADOR_CHOICES,
    )

    css_class = models.CharField(
        max_length=40,
        blank=True,
        default="",
        verbose_name=_("Classe CSS"),
        help_text=_(
            "Classe CSS para estilização do status na listagem. "
            'Exemplo: "badge badge-success"'
        ),
    )

    class Meta:
        verbose_name = _("Status de Tramitação")
        verbose_name_plural = _("Status de Tramitação")
        ordering = ["descricao"]

    def __str__(self):
        return _("%(descricao)s") % {"descricao": self.descricao}


class UnidadeTramitacaoManager(models.Manager):
    """
    Esta classe permite ordenar alfabeticamente a unidade de tramitacao
    através da concatenação de 3 fields
    """

    def get_queryset(self):
        return (
            super(UnidadeTramitacaoManager, self)
            .get_queryset()
            .annotate(
                nome_composto=Concat(
                    "orgao__nome", "comissao__sigla", "parlamentar__nome_parlamentar"
                )
            )
            .order_by("nome_composto")
        )


class UnidadeTramitacao(models.Model):
    comissao = models.ForeignKey(
        Comissao,
        blank=True,
        null=True,
        on_delete=models.PROTECT,
        verbose_name=_("Comissão"),
    )
    orgao = models.ForeignKey(
        Orgao, blank=True, null=True, on_delete=models.PROTECT, verbose_name=_("Órgão")
    )
    parlamentar = models.ForeignKey(
        Parlamentar,
        blank=True,
        null=True,
        on_delete=models.PROTECT,
        verbose_name=_("Parlamentar"),
    )

    objects = UnidadeTramitacaoManager()

    ativo = models.BooleanField(
        verbose_name=_("Ativo ?"), choices=YES_NO_CHOICES, default=True
    )

    class Meta:
        verbose_name = _("Unidade de Tramitação")
        verbose_name_plural = _("Unidades de Tramitação")
        ordering = ["id"]

    def __str__(self):
        if self.orgao and self.comissao and self.parlamentar:
            return _("%(comissao)s - %(orgao)s - %(parlamentar)s") % {
                "comissao": self.comissao,
                "orgao": self.orgao,
                "parlamentar": self.parlamentar,
            }
        elif self.orgao and self.comissao and not self.parlamentar:
            return _("%(comissao)s - %(orgao)s") % {
                "comissao": self.comissao,
                "orgao": self.orgao,
            }
        elif self.orgao and not self.comissao and self.parlamentar:
            return _("%(orgao)s - %(parlamentar)s") % {
                "orgao": self.orgao,
                "parlamentar": self.parlamentar,
            }
        elif not self.orgao and self.comissao and self.parlamentar:
            return _("%(comissao)s - %(parlamentar)s") % {
                "comissao": self.comissao,
                "parlamentar": self.parlamentar,
            }
        elif not self.orgao and self.comissao and not self.parlamentar:
            return _("%(comissao)s") % {"comissao": self.comissao}
        elif self.orgao and not self.comissao and not self.parlamentar:
            return _("%(orgao)s") % {"orgao": self.orgao}
        else:
            return _("%(parlamentar)s") % {"parlamentar": self.parlamentar}


class Tramitacao(models.Model):
    TURNO_CHOICES = Choices(
        ("P", "primeiro", _("Primeiro")),
        ("S", "segundo", _("Segundo")),
        ("U", "unico", _("Único")),
    )

    status = models.ForeignKey(
        StatusTramitacao, on_delete=models.PROTECT, null=True, verbose_name=_("Status")
    )
    materia = models.ForeignKey(MateriaLegislativa, on_delete=models.CASCADE)
    timestamp = models.DateTimeField(default=timezone.now)
    data_tramitacao = models.DateField(verbose_name=_("Data Tramitação"))
    unidade_tramitacao_local = models.ForeignKey(
        UnidadeTramitacao,
        related_name="tramitacoes_origem",
        on_delete=models.PROTECT,
        verbose_name=_("Unidade Local"),
    )
    data_encaminhamento = models.DateField(
        blank=True, null=True, verbose_name=_("Data Encaminhamento")
    )
    unidade_tramitacao_destino = models.ForeignKey(
        UnidadeTramitacao,
        null=True,
        related_name="tramitacoes_destino",
        on_delete=models.PROTECT,
        verbose_name=_("Unidade Destino"),
    )
    urgente = models.BooleanField(
        verbose_name=_("Urgente ?"), choices=YES_NO_CHOICES, default=False
    )
    turno = models.CharField(
        max_length=1, blank=True, verbose_name=_("Turno"), choices=TURNO_CHOICES
    )
    texto = models.TextField(verbose_name=_("Texto da Ação"))
    data_fim_prazo = models.DateField(
        blank=True, null=True, verbose_name=_("Data Fim Prazo")
    )
    user = models.ForeignKey(
        get_settings_auth_user_model(),
        verbose_name=_("Usuário"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
    )
    ip = models.CharField(verbose_name=_("IP"), max_length=30, blank=True, default="")

    class Meta:
        verbose_name = _("Tramitação")
        verbose_name_plural = _("Tramitações")
        ordering = (
            "-data_tramitacao",
            "-id",
        )

    def __str__(self):
        return _("%(materia)s | %(status)s | %(data)s") % {
            "materia": self.materia,
            "status": self.status,
            "data": self.data_tramitacao.strftime("%d/%m/%Y"),
        }


class MateriaEmTramitacao(models.Model):
    materia = models.ForeignKey(MateriaLegislativa, on_delete=models.DO_NOTHING)
    tramitacao = models.ForeignKey(
        Tramitacao, on_delete=models.DO_NOTHING, related_name="materiaemtramitacao_set"
    )

    unidade_tramitacao_atual = models.ForeignKey(
        UnidadeTramitacao,
        null=True,
        related_name="materiasemtramitacao_set",
        on_delete=models.PROTECT,
        verbose_name=_("Unidade Atual"),
    )

    em_tramitacao = models.BooleanField(
        verbose_name=_("Em Tramitação ?"), choices=YES_NO_CHOICES, default=False
    )

    status = models.ForeignKey(
        StatusTramitacao,
        null=True,
        related_name="materiasemtramitacao_set",
        on_delete=models.PROTECT,
        verbose_name=_("Status Atual"),
    )

    class Meta:
        managed = False
        db_table = "materia_materiaemtramitacao"
        ordering = ("-id",)

    def __str__(self):
        return "{}/{}".format(self.materia, self.tramitacao)


class AnaliseSimilaridade(models.Model):
    materia_1 = models.ForeignKey(
        MateriaLegislativa,
        related_name="materia_1_set",
        on_delete=models.CASCADE,
        verbose_name=_("Matéria 1"),
    )
    materia_2 = models.ForeignKey(
        MateriaLegislativa,
        related_name="materia_2_set",
        on_delete=models.CASCADE,
        verbose_name=_("Matéria 2"),
    )

    analise = models.TextField(
        blank=True, default="", verbose_name=_("Análise de Similaridade")
    )
    data_analise = models.DateTimeField(
        blank=True, null=True, verbose_name=_("Data da Análise")
    )
    ia_name = models.CharField(
        max_length=50, blank=True, default="", verbose_name=_("Nome do Algoritmo de IA")
    )

    qtd_assuntos_comuns = models.SmallIntegerField(
        verbose_name=_("Qtd de Assuntos Comuns"), default=-0
    )

    similaridade = models.SmallIntegerField(verbose_name=_("Similaridade"), default=-1)

    class Meta:
        verbose_name = _("Análise de Similaridade")
        verbose_name_plural = _("Análises de Similaridade")
        ordering = ["-data_analise", "-qtd_assuntos_comuns"]
        indexes = [
            models.Index(fields=["-data_analise", "-qtd_assuntos_comuns"]),
            models.Index(fields=["materia_1", "-similaridade"]),
            models.Index(fields=["materia_2", "-similaridade"]),
            models.Index(fields=["similaridade"]),
        ]

    def __str__(self):
        return _(
            "Matéria 1: %(materia_1)s"
            " - Matéria 2: %(materia_2)s"
            " - Similaridade: %(similaridade)s"
        ) % {
            "materia_1": self.materia_1,
            "materia_2": self.materia_2,
            "similaridade": self.similaridade,
        }

    def ws_sync(self):
        # GENIA-SIM-011: nenhuma tela consome a análise pelo canal de
        # sincronização, e as tasks gravam milhares de pares de uma vez
        return False
