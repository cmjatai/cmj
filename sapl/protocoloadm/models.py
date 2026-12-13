from django.conf import settings
from django.contrib.contenttypes.fields import GenericRelation
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.core.serializers.json import DjangoJSONEncoder
from django.db import models
from django.db.models.deletion import PROTECT
from django.db.models.fields.json import JSONField
from django.urls.base import reverse
from django.utils import formats, timezone
from django.utils.translation import gettext_lazy as _
from model_utils import Choices

from cmj.core.models import AreaTrabalho, CertidaoPublicacao
from cmj.diarios.models import DiarioOficial, VinculoDocDiarioOficial
from cmj.mixins import CommonMixin
from sapl.base.models import Autor
from sapl.materia.models import (
    MateriaLegislativa,
    TipoMateriaLegislativa,
    UnidadeTramitacao,
)
from sapl.protocoloadm.services.s_documentoadministrativo import (
    DocumentoAdministrativoService,
)
from sapl.utils import (
    RANGE_ANOS,
    YES_NO_CHOICES,
    OverwriteStorage,
    PortalFileField,
    SaplGenericForeignKey,
    from_date_to_datetime_utc,
    get_settings_auth_user_model,
    texto_upload_path,
)


class GrupoTipoDocumentoAdministrativo(models.Model):
    """Grupo de tipos de documento de uma área de trabalho
    (docs/specs/protocoloadm/grupos-de-tipos.md)."""

    workspace = models.ForeignKey(
        AreaTrabalho,
        verbose_name=_("Área de Trabalho"),
        related_name="grupotipodocumentoadministrativo_set",
        on_delete=PROTECT,
    )
    nome = models.CharField(max_length=100, verbose_name=_("Nome"))
    descricao = models.TextField(blank=True, default="", verbose_name=_("Descrição"))
    ordem = models.PositiveIntegerField(default=0, verbose_name=_("Ordem"))

    class Meta:
        verbose_name = _("Grupo de Tipos de Documento Administrativo")
        verbose_name_plural = _("Grupos de Tipos de Documento Administrativo")
        ordering = ["ordem", "nome"]
        constraints = [
            models.UniqueConstraint(
                fields=["workspace", "nome"],
                name="protocoloadm_grupotipo_nome_por_area",
            )
        ]

    def __str__(self):
        return self.nome

    def clean(self):
        # PADM-GRP-001: na mesma área o nome não se repete
        if not self.workspace_id:
            return
        repetido = (
            type(self)
            .objects.filter(workspace_id=self.workspace_id, nome__iexact=self.nome)
            .exclude(pk=self.pk)
        )
        if repetido.exists():
            raise ValidationError(
                {"nome": _("Já existe um grupo com este nome na área de trabalho.")}
            )


class TipoDocumentoAdministrativo(models.Model):
    sigla = models.CharField(max_length=5, verbose_name=_("Sigla"))
    descricao = models.CharField(max_length=100, verbose_name=_("Descrição"))

    # PADM-GRP-005: marca os tipos que funcionam como processo
    prioridade = models.BooleanField(default=False, verbose_name=_("Tipo de processo"))

    workspace = models.ForeignKey(
        AreaTrabalho,
        verbose_name=_("Área de Trabalho"),
        related_name="tipodocumentoadministrativo_set",
        blank=True,
        null=True,
        on_delete=PROTECT,
    )

    grupo = models.ForeignKey(
        GrupoTipoDocumentoAdministrativo,
        verbose_name=_("Grupo"),
        related_name="tipos",
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
    )

    class Meta:
        verbose_name = _("Tipo de Documento Administrativo")
        verbose_name_plural = _("Tipos de Documento Administrativo")
        ordering = ["descricao"]

    def __str__(self):
        return self.descricao

    def clean(self):
        # PADM-GRP-002: o grupo é da mesma área de trabalho do tipo
        if (
            self.grupo_id
            and self.workspace_id
            and self.grupo.workspace_id != self.workspace_id
        ):
            raise ValidationError(
                {"grupo": _("O grupo tem de ser da área de trabalho do tipo.")}
            )


"""
uuid4 + filenames diversos apesar de tornar url de um arquivo praticamente
impossível de ser localizado não está controlando o acesso.
Exemplo: o SAPL está configurado para ser docs adm restritivo porém
alguem resolve perga o link e mostrar o tal arquivo para um amigo, ou um
vizinho de departamento que não possui acesso... ou mesmo alguem que nem ao
menos está logado... este arquivo estará livre

outro caso, um funcionário bem intencionado, mas com um computador infectado
que consegue pegar todos os links da página que ele está acessando e esse
funcionário possui permissão para ver arquivos de docs administrativos.
Consequentemente os arquivos se tornarão públicos pois podem ser acessados
via url sem controle de acesso.

* foi aberta uma issue no github para rever a questão de arquivos privados:
https://github.com/interlegis/sapl/issues/751

a solução dela deverá dar o correto tratamento a essa questão.


def texto_upload_path(instance, filename):
    return '/'.join([instance._meta.model_name, str(uuid4()), filename])
"""


class Protocolo(models.Model):
    numero = models.PositiveIntegerField(
        blank=False, null=False, verbose_name=_("Número de Protocolo")
    )
    ano = models.PositiveSmallIntegerField(
        blank=False, null=False, choices=RANGE_ANOS, verbose_name=_("Ano do Protocolo")
    )
    data = models.DateField(
        null=True,
        blank=True,
        verbose_name=_("Data do Protocolo"),
        help_text=_("Informado manualmente"),
    )
    hora = models.TimeField(
        null=True,
        blank=True,
        verbose_name=_("Hora do Protocolo"),
        help_text=_("Informado manualmente"),
    )
    timestamp_data_hora_manual = models.DateTimeField(default=timezone.now)
    user_data_hora_manual = models.CharField(
        max_length=256,
        blank=True,
        verbose_name=_("IP"),
        help_text=_(
            "Usuário que está realizando Protocolo e informando "
            "data e hora manualmente."
        ),
    )
    ip_data_hora_manual = models.CharField(
        max_length=256,
        blank=True,
        verbose_name=_("IP"),
        help_text=_(
            "Endereço IP da estação de trabalho "
            "do usuário que está realizando Protocolo e informando "
            "data e hora manualmente."
        ),
    )

    # Não foi utilizado auto_now_add=True em timestamp porque
    # ele usa datetime.now que não é timezone aware.
    timestamp = models.DateTimeField(default=timezone.now, null=True, blank=True)
    tipo_protocolo = models.PositiveIntegerField(
        blank=True, null=True, verbose_name=_("Tipo de Protocolo")
    )
    interessado = models.CharField(
        max_length=200, blank=True, verbose_name=_("Interessado")
    )
    tipo_processo = models.PositiveIntegerField()
    email = models.EmailField(blank=True, verbose_name=_("Email do Interessado"))
    comprovante_automatico_enviado = models.BooleanField(
        default=False, verbose_name=_("Comprovante Automático Enviado")
    )
    autor = models.ForeignKey(Autor, blank=True, null=True, on_delete=models.PROTECT)
    assunto_ementa = models.TextField(blank=True)

    tipo_documento = models.ForeignKey(
        TipoDocumentoAdministrativo,
        blank=True,
        null=True,
        on_delete=models.PROTECT,
        verbose_name=_("Tipo de Documento"),
    )
    tipo_materia = models.ForeignKey(
        TipoMateriaLegislativa,
        blank=True,
        null=True,
        on_delete=models.PROTECT,
        verbose_name=_("Tipo de Matéria"),
    )

    tipo_content_type = models.ForeignKey(
        ContentType,
        default=None,
        blank=True,
        null=True,
        verbose_name=_("Tipo de Material Gerado"),
        related_name="tipo_content_type_set",
        on_delete=PROTECT,
    )
    tipo_object_id = models.PositiveIntegerField(blank=True, null=True, default=None)
    tipo_conteudo_protocolado = SaplGenericForeignKey(
        "tipo_content_type",
        "tipo_object_id",
        verbose_name=_("Tipo do Conteúdo Protocolado"),
    )

    conteudo_content_type = models.ForeignKey(
        ContentType,
        default=None,
        blank=True,
        null=True,
        verbose_name=_("Tipo de Material Gerado"),
        related_name="conteudo_content_type_set",
        on_delete=PROTECT,
    )
    conteudo_object_id = models.PositiveIntegerField(
        blank=True, null=True, default=None
    )
    conteudo_protocolado = SaplGenericForeignKey(
        "conteudo_content_type",
        "conteudo_object_id",
        verbose_name=_("Conteúdo Protocolado"),
    )

    numero_paginas = models.PositiveIntegerField(
        blank=True, null=True, verbose_name=_("Número de Páginas")
    )
    observacao = models.TextField(blank=True, verbose_name=_("Observação"))
    anulado = models.BooleanField(default=False)
    user_anulacao = models.CharField(max_length=1000, blank=True)
    ip_anulacao = models.CharField(max_length=15, blank=True)
    justificativa_anulacao = models.CharField(
        max_length=260, blank=True, verbose_name=_("Motivo")
    )
    timestamp_anulacao = models.DateTimeField(blank=True, null=True)

    class Meta:
        verbose_name = _("Protocolo")
        verbose_name_plural = _("Protocolos")
        ordering = ["id"]
        permissions = (
            ("action_anular_protocolo", _("Permissão para Anular Protocolo")),
            ("action_homologar_protocolo", _("Permissão para Homologar Protocolo")),
        )
        indexes = (
            models.Index(fields=["conteudo_content_type", "conteudo_object_id"]),
        )

    def __str__(self):
        return _("%(numero)s/%(ano)s") % {"numero": self.numero, "ano": self.ano}

    @property
    def epigrafe(self):
        return "{}/{} - {}".format(
            self.numero,
            self.ano,
            (
                formats.date_format(
                    timezone.localtime(self.timestamp), "DATETIME_FORMAT"
                )
                if self.timestamp
                else "{} - {}".format(
                    formats.date_format(self.data, "DATE_FORMAT"),
                    formats.date_format(self.hora, "H:i"),
                )
            ),
        )

    def materia_vinculada(self):
        try:
            materia = MateriaLegislativa.objects.get(
                tipo=self.tipo_materia, ano=self.ano, numero_protocolo=self.numero
            )
        except:
            return None
        return materia

    @staticmethod
    def get_proximo_numero_protocolo(numeracao):
        """
        Retorna o próximo número de protocolo baseado na sequência de numeração.

        Args:
            numeracao: Tipo de numeração ('A' = Anual, 'L' = Legislatura, 'U' = Único)

        Returns:
            dict: Dicionário com 'numero__max' contendo o maior número encontrado
                  ou None se não houver protocolos.

        Raises:
            ValueError: Se a numeração for inválida ou não definida.
        """
        from django.db.models import Max, Q

        from sapl.parlamentares.models import Legislatura

        if not numeracao:
            raise ValueError(
                "É preciso definir a sequência de numeração nas tabelas auxiliares!"
            )

        if numeracao == "A":
            numero = Protocolo.objects.filter(ano=timezone.now().year).aggregate(
                Max("numero")
            )

        elif numeracao == "L":
            legislatura = Legislatura.objects.filter(
                data_inicio__year__lte=timezone.now().year,
                data_fim__year__gte=timezone.now().year,
            ).first()

            if not legislatura:
                raise ValueError(
                    "Não foi encontrada legislatura vigente para o ano atual!"
                )

            data_inicio = legislatura.data_inicio
            data_fim = legislatura.data_fim

            data_inicio_utc = from_date_to_datetime_utc(data_inicio)
            data_fim_utc = from_date_to_datetime_utc(data_fim)

            numero = Protocolo.objects.filter(
                Q(data__isnull=False, data__gte=data_inicio, data__lte=data_fim)
                | Q(
                    timestamp__isnull=False,
                    timestamp__gte=data_inicio_utc,
                    timestamp__lte=data_fim_utc,
                )
                | Q(
                    timestamp_data_hora_manual__isnull=False,
                    timestamp_data_hora_manual__gte=data_inicio_utc,
                    timestamp_data_hora_manual__lte=data_fim_utc,
                )
            ).aggregate(Max("numero"))

        elif numeracao == "U":
            numero = Protocolo.objects.all().aggregate(Max("numero"))

        else:
            raise ValueError(f"Tipo de numeração inválido: {numeracao}")

        return (numero.get("numero__max", 0) or 0) + 1


# class DocumentoAdministrativoManager(models.Manager):

#    use_for_related_fields = True

# def childs(self):
#    qs = self.get_queryset()
#    return qs.order_by('-data_ultima_atualizacao')


class DocumentoAdministrativo(CommonMixin):

    # related_objects = DocumentoAdministrativoManager()
    # objects = models.Manager()
    FIELDFILE_NAME = ("texto_integral",)

    STATUS_DOC_ADM_PUBLICO = 99
    STATUS_DOC_ADM_RESTRITO = 49
    STATUS_DOC_ADM_PRIVADO = 0

    PRIVACIDADE_DOC_ADM_STATUS = (
        # Só o usuário da Area de trabalho pode ver e não deve ser
        # listado através do link share
        (STATUS_DOC_ADM_PRIVADO, _("Privado")),
        (STATUS_DOC_ADM_RESTRITO, _("Restrito")),
        (STATUS_DOC_ADM_PUBLICO, _("Público")),
    )

    class Meta:
        verbose_name = _("Documento Administrativo")
        verbose_name_plural = _("Documentos Administrativos")
        ordering = ("-ano", ("-id"))
        # base_manager_name = 'related_objects'

        permissions = (
            ("link_share_create_documentoadministrativo", _("Gerar Link Público")),
        )

    # regra de acesso e ZIP do processo (docs/specs/protocoloadm/acesso-documentos.md)
    service = DocumentoAdministrativoService()

    metadata = JSONField(
        verbose_name=_("Metadados"),
        blank=True,
        null=True,
        default=None,
        encoder=DjangoJSONEncoder,
    )

    tipo = models.ForeignKey(
        TipoDocumentoAdministrativo,
        on_delete=models.PROTECT,
        verbose_name=_("Tipo Documento"),
    )

    numero = models.PositiveIntegerField(verbose_name=_("Número"))
    ano = models.PositiveSmallIntegerField(verbose_name=_("Ano"), choices=RANGE_ANOS)
    protocolo = models.ForeignKey(
        Protocolo,
        blank=True,
        null=True,
        on_delete=models.PROTECT,
        verbose_name=_("Protocolo"),
    )

    protocolo_gr = GenericRelation(
        "protocoloadm.Protocolo",
        object_id_field="conteudo_object_id",
        content_type_field="conteudo_content_type",
        related_query_name="protocolo_gr",
    )

    materia = models.ForeignKey(
        MateriaLegislativa,
        blank=True,
        null=True,
        on_delete=models.PROTECT,
        related_name="documentoadministrativo_set",
        verbose_name=_("Matéria Vinculada"),
    )

    data = models.DateField(verbose_name=_("Data"))

    temp_migracao_doc_acessorio = models.PositiveIntegerField(
        blank=True,
        null=True,
        verbose_name=_(
            "Field temporário para migração dos docs acessórios da procuradoria"
        ),
    )

    temp_migracao_sislegis = models.PositiveIntegerField(
        blank=True,
        null=True,
        verbose_name=_("Field temporário para migração dos docs adms do sislegis"),
    )

    old_path = models.TextField(
        verbose_name=_("Path antigo para Sislegis - Publicações"),
        blank=True,
        default="",
    )

    old_json = JSONField(
        verbose_name=_("Json from origin import"),
        blank=True,
        null=True,
        default=None,
        encoder=DjangoJSONEncoder,
    )

    epigrafe = models.CharField(
        max_length=1000, blank=True, verbose_name=_("Epigrafe / Título")
    )

    interessado = models.CharField(
        max_length=1000, blank=True, verbose_name=_("Interessado")
    )

    email = models.EmailField(blank=True, verbose_name=_("Email"))

    autor = models.ForeignKey(Autor, blank=True, null=True, on_delete=models.PROTECT)

    dias_prazo = models.PositiveIntegerField(
        blank=True, null=True, verbose_name=_("Dias Prazo")
    )
    data_fim_prazo = models.DateField(
        blank=True, null=True, verbose_name=_("Data Fim Prazo")
    )

    valor_estimado = models.DecimalField(
        max_digits=15,
        decimal_places=2,
        blank=True,
        null=True,
        verbose_name=_("Valor Efetivo/Estimado"),
    )

    data_vencimento = models.DateField(
        blank=True, null=True, verbose_name=_("Data de Vencimento")
    )

    tramitacao = models.BooleanField(
        verbose_name=_("Em Tramitação?"), choices=YES_NO_CHOICES, default=False
    )
    assunto = models.TextField(blank=True, default="", verbose_name=_("Assunto"))
    numero_externo = models.PositiveIntegerField(
        blank=True, null=True, verbose_name=_("Número Externo")
    )
    observacao = models.TextField(
        blank=True, default="", verbose_name=_("Outras Informações")
    )
    texto_integral = PortalFileField(
        blank=True,
        null=True,
        storage=OverwriteStorage(),
        upload_to=texto_upload_path,
        verbose_name=_("Texto Integral"),
        max_length=512,
    )

    anexados = models.ManyToManyField(
        "self",
        blank=True,
        through="Anexado",
        symmetrical=False,
        related_name="anexo_de",
        through_fields=("documento_principal", "documento_anexado"),
    )

    materiasvinculadas = models.ManyToManyField(
        MateriaLegislativa,
        blank=True,
        through="VinculoDocAdminMateria",
        related_name="docadmvinculados",
        through_fields=("documento", "materia"),
    )

    workspace = models.ForeignKey(
        AreaTrabalho,
        verbose_name=_("Área de Trabalho"),
        related_name="documentoadministrativo_set",
        on_delete=PROTECT,
    )

    # Todo Documento é privado, a não ser que a Área de Trabalho seja pub
    visibilidade = models.PositiveIntegerField(
        verbose_name=_("Visibilidade"),
        choices=PRIVACIDADE_DOC_ADM_STATUS,
        default=STATUS_DOC_ADM_PRIVADO,
    )

    link_share = models.CharField(
        _("Link de Compartilhamento"), max_length=128, blank=True, default=""
    )

    data_ultima_atualizacao = models.DateTimeField(
        blank=True, null=True, auto_now=True, verbose_name=_("Data")
    )

    auditlog = GenericRelation(
        "core.AuditLog",
        object_id_field="object_id",
        content_type_field="content_type",
        related_query_name="auditlog",
    )

    _certidao = GenericRelation(
        CertidaoPublicacao, related_query_name="documentoadministrativo_cert"
    )

    _diario = GenericRelation(
        VinculoDocDiarioOficial, related_query_name="documentoadministrativo_diario"
    )

    @property
    def certidao(self):
        return self._certidao.order_by("-id").first()

    @property
    def render_description(self):
        return str(self.assunto)

    @property
    def diariosoficiais(self):
        return self._diario.all()

    @property
    def diariooficial(self):
        try:
            return self._diario.all().first().diario
        except:
            return None

    @property
    def is_signed(self):
        try:
            return (
                self.metadata
                and self.metadata["signs"]
                and self.metadata["signs"]["texto_integral"]
                and self.metadata["signs"]["texto_integral"]["signs"]
            )
        except:
            return False

    @property
    def __descr__(self):
        return self.assunto

    @property
    def identificacao_para_busca(self):
        """Sigla, tipo, protocolo e interessado, para o índice de texto: a epígrafe não
        os traz. O número do registro fica de fora: a numeração que vale para a busca é
        a que está escrita na epígrafe (PADM-PSQ-057 e 077)."""
        partes = [
            self.tipo.sigla,
            str(self.tipo),
            self.interessado,
        ]
        if self.protocolo_id:
            partes.append(
                "protocolo %s/%s" % (self.protocolo.numero, self.protocolo.ano)
            )
        return " ".join(parte for parte in partes if parte)

    def __str__(self):
        if self.epigrafe:
            return "%s" % self.epigrafe

        return _("%(sigla)s - %(tipo)s nº %(numero)s/%(ano)s %(interessado)s") % {
            "sigla": self.tipo.sigla,
            "tipo": self.tipo,
            "numero": self.numero,
            "ano": self.ano,
            "interessado": ("(%s)" % self.interessado) if self.interessado else "",
        }

    def delete(self, using=None, keep_parents=False):
        texto_integral = self.texto_integral

        result = models.Model.delete(self, using=using, keep_parents=keep_parents)

        if texto_integral:
            texto_integral.delete(save=False)

        return result

    def save(
        self, force_insert=False, force_update=False, using=None, update_fields=None
    ):
        if not self.pk and self.texto_integral:
            texto_integral = self.texto_integral
            self.texto_integral = None
            models.Model.save(
                self,
                force_insert=force_insert,
                force_update=force_update,
                using=using,
                update_fields=update_fields,
            )
            self.texto_integral = texto_integral

        if self.visibilidade != self.STATUS_DOC_ADM_PUBLICO:
            self.link_share = ""

        # PADM-PSQ-079: todo documento tem epígrafe, que é onde a pesquisa procura
        update_fields = self.service.acertar_epigrafe(self, update_fields)

        r = models.Model.save(
            self,
            force_insert=force_insert,
            force_update=force_update,
            using=using,
            update_fields=update_fields,
        )

        self.registrar_paginas()

        return r

    @property
    def paginas_registradas(self):
        """Páginas do arquivo já contadas, para as telas: só lê (PADM-PSQ-078)."""
        return self._paginas if self._paginas > 0 else 0

    def registrar_paginas(self):
        """Conta as páginas do arquivo na gravação, uma vez: quando ainda não há
        contagem (PADM-PSQ-078)."""
        if self._paginas != 0 or not self.texto_integral:
            return
        # uma gravação aninhada, disparada por signal, pode já ter contado
        gravadas = (
            type(self)
            .objects.filter(pk=self.pk)
            .values_list("_paginas", flat=True)
            .first()
        )
        if gravadas:
            self._paginas = gravadas
            return
        paginas = self.service.paginas_do_arquivo(self)
        if paginas:
            self._paginas = paginas
            type(self).objects.filter(pk=self.pk).update(_paginas=paginas)

    def link_share_create(self):
        self.link_share = self.service.codigo_do_link().novo()
        self.visibilidade = self.STATUS_DOC_ADM_PUBLICO
        self.save()


class DocumentoAcessorioAdministrativo(CommonMixin):
    FIELDFILE_NAME = ("arquivo",)

    metadata = JSONField(
        verbose_name=_("Metadados"),
        blank=True,
        null=True,
        default=None,
        encoder=DjangoJSONEncoder,
    )

    documento = models.ForeignKey(DocumentoAdministrativo, on_delete=models.PROTECT)
    tipo = models.ForeignKey(
        TipoDocumentoAdministrativo, on_delete=models.PROTECT, verbose_name=_("Tipo")
    )
    nome = models.CharField(max_length=30, verbose_name=_("Nome"))
    arquivo = PortalFileField(
        blank=True,
        null=True,
        upload_to=texto_upload_path,
        storage=OverwriteStorage(),
        verbose_name=_("Arquivo"),
        max_length=512,
    )
    data = models.DateField(blank=True, null=True, verbose_name=_("Data"))
    autor = models.CharField(max_length=50, blank=True, verbose_name=_("Autor"))
    assunto = models.TextField(blank=True, verbose_name=_("Assunto"))
    indexacao = models.TextField(blank=True)

    class Meta:
        verbose_name = _("Documento Acessório")
        verbose_name_plural = _("Documentos Acessórios")
        ordering = ["id"]

    def __str__(self):
        return self.nome

    def delete(self, using=None, keep_parents=False):
        if self.arquivo:
            self.arquivo.delete()

        return models.Model.delete(self, using=using, keep_parents=keep_parents)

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


class StatusTramitacaoAdministrativo(models.Model):
    INDICADOR_CHOICES = Choices(
        ("F", "fim", _("Fim")),
        ("R", "retorno", _("Retorno")),
    )

    workspace = models.ForeignKey(
        AreaTrabalho,
        verbose_name=_("Área de Trabalho"),
        related_name="statustramitacaoadministrativo_set",
        blank=True,
        null=True,
        on_delete=PROTECT,
    )

    sigla = models.CharField(max_length=10, verbose_name=_("Sigla"))
    descricao = models.CharField(max_length=60, verbose_name=_("Descrição"))
    descricao_plural = models.CharField(
        max_length=60, verbose_name=_("Descrição no plural"), default=""
    )
    # TODO make specific migration considering both ind_fim_tramitacao,
    # ind_retorno_tramitacao
    indicador = models.CharField(
        max_length=1,
        verbose_name=_("Indicador da Tramitação"),
        choices=INDICADOR_CHOICES,
    )

    filtro = models.BooleanField(
        verbose_name=_("Filtro ?"), choices=YES_NO_CHOICES, default=True
    )

    class Meta:
        verbose_name = _("Status de Tramitação de Documentos Administrativos")
        verbose_name_plural = _("Status de Tramitação de Documentos Administrativos")
        ordering = ["id"]

    def __str__(self):
        return self.descricao


class TramitacaoAdministrativo(models.Model):
    status = models.ForeignKey(
        StatusTramitacaoAdministrativo,
        on_delete=models.PROTECT,
        verbose_name=_("Status"),
    )
    documento = models.ForeignKey(DocumentoAdministrativo, on_delete=models.PROTECT)
    timestamp = models.DateTimeField(default=timezone.now)
    data_tramitacao = models.DateField(verbose_name=_("Data Tramitação"))
    unidade_tramitacao_local = models.ForeignKey(
        UnidadeTramitacao,
        related_name="adm_tramitacoes_origem",
        on_delete=models.PROTECT,
        verbose_name=_("Unidade Local"),
    )
    data_encaminhamento = models.DateField(
        blank=True, null=True, verbose_name=_("Data Encaminhamento")
    )
    unidade_tramitacao_destino = models.ForeignKey(
        UnidadeTramitacao,
        related_name="adm_tramitacoes_destino",
        on_delete=models.PROTECT,
        verbose_name=_("Unidade Destino"),
    )
    urgente = models.BooleanField(
        verbose_name=_("Urgente ?"), choices=YES_NO_CHOICES, default=False
    )
    texto = models.TextField(verbose_name=_("Texto da Ação"))
    data_fim_prazo = models.DateField(
        blank=True, null=True, verbose_name=_("Data Fim do Prazo")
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
        verbose_name = _("Tramitação de Documento Administrativo")
        verbose_name_plural = _("Tramitações de Documento Administrativo")
        ordering = ("-data_tramitacao", "-id")

    def __str__(self):
        return _("%(documento)s - %(status)s") % {
            "documento": self.documento,
            "status": self.status,
        }


class AnexadoManager(models.Manager):

    def childs_anexados(self):
        return self.all().order_by("-documento_anexado__id")


class Anexado(models.Model):

    objects = AnexadoManager()

    documento_principal = models.ForeignKey(
        DocumentoAdministrativo,
        related_name="documento_principal_set",
        on_delete=models.CASCADE,
        verbose_name=_("Documento Principal"),
    )
    documento_anexado = models.ForeignKey(
        DocumentoAdministrativo,
        related_name="documento_anexado_set",
        on_delete=models.CASCADE,
        verbose_name=_("Documento Anexado"),
    )
    data_anexacao = models.DateField(verbose_name=_("Data Anexação"))
    data_desanexacao = models.DateField(
        blank=True, null=True, verbose_name=_("Data Desanexação")
    )

    class Meta:
        verbose_name = _("Anexado")
        verbose_name_plural = _("Anexados")
        ordering = ("-data_anexacao", "id")

    def __str__(self):
        return _(
            "Anexado: %(documento_anexado_tipo)s %(documento_anexado_numero)s"
            "/%(documento_anexado_ano)s\n"
        ) % {
            "documento_anexado_tipo": self.documento_anexado.tipo,
            "documento_anexado_numero": self.documento_anexado.numero,
            "documento_anexado_ano": self.documento_anexado.ano,
        }


class VinculoDocAdminMateria(models.Model):
    documento = models.ForeignKey(
        DocumentoAdministrativo,
        related_name="vinculodocadminmateria_set",
        on_delete=models.CASCADE,
        verbose_name=_("Documento Administrativo"),
    )
    materia = models.ForeignKey(
        MateriaLegislativa,
        related_name="vinculodocadminmateria_set",
        on_delete=models.CASCADE,
        verbose_name=_("Matéria Legislativa"),
    )
    data_anexacao = models.DateField(verbose_name=_("Data Anexação"))
    data_desanexacao = models.DateField(
        blank=True, null=True, verbose_name=_("Data Desanexação")
    )

    class Meta:
        verbose_name = _("Vinculo entre Documento Administrativo e Matéria Legislativa")
        verbose_name_plural = _(
            "Vinculos entre Documento Administrativo e Matéria Legislativa"
        )
        ordering = ("id",)
        unique_together = (("documento", "materia"),)

    def __str__(self):
        return f"Vinculo: {self.documento} - {self.materia}"


class AcompanhamentoDocumento(models.Model):
    usuario = models.CharField(max_length=50)
    documento = models.ForeignKey(DocumentoAdministrativo, on_delete=models.CASCADE)
    email = models.EmailField(max_length=100, verbose_name=_("E-mail"))
    data_cadastro = models.DateField(auto_now_add=True)
    hash = models.CharField(max_length=8)
    confirmado = models.BooleanField(default=False)

    class Meta:
        verbose_name = _("Acompanhamento de Documento")
        verbose_name_plural = _("Acompanhamentos de Documento")
        ordering = ["id"]

    def __str__(self):
        if self.data_cadastro is None:
            return _("%(documento)s - %(email)s") % {
                "documento": self.documento,
                "email": self.email,
            }
        else:
            return _("%(documento)s - %(email)s - Registrado em: %(data)s") % {
                "documento": self.documento,
                "email": self.email,
                "data": str(self.data_cadastro.strftime("%d/%m/%Y")),
            }


"""


Mais Acessadas
    Projeto de Lei Ordinária do Executivo
    Projeto de Lei Ordinária do Legislativo
    Projeto de Decreto Legislativo
    Projeto de Resolução
    Requerimento
    Moção

Outras Matérias
    Proposta do Executivo de Emenda à Lei Orgânica
    Proposta do Legislativo de Emenda à Lei Orgânica
    Projeto de Lei Complementar do Executivo
    Projeto de Lei Complementar do Legislativo

Matérias Acessórias
    Veto
    Substitutivo a Projeto
    Projeto de Resolução Substitutivo
    Emenda Impositiva
    Emenda Aditiva
    Emenda Modificativa
    Emenda Modificativa/Supressiva
    Emenda Substitutiva a Projetos de Lei
    Emenda Supressiva
    Sub-Emenda
    Recurso Regimental
    Registro de Chapa
    Documentos Diversos para Leitura em Plenário
    Projeto de Lei Jovem Vereador
"""
