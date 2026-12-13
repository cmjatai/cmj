import logging
from decimal import Decimal

from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import RegexValidator
from django.db import IntegrityError
from django.utils.translation import gettext_lazy as _
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError as DRFValidationError
from rest_framework.fields import CharField

from cmj.api.loa.views.emendaloa import EmendaLoaViewSet
from cmj.api.serializers import CmjSerializerMixin
from cmj.loa.models import (
    Acao,
    AgrupamentoEmendaLoa,
    Despesa,
    EmendaLoaRegistroContabil,
    Fonte,
    Funcao,
    Natureza,
    Orgao,
    Programa,
    SubFuncao,
    UnidadeOrcamentaria,
)

logger = logging.getLogger(__name__)


class EmendaLoaRegistroContabilSerializer(CmjSerializerMixin):

    class RegexLocalField(CharField):
        def __init__(self, regex, **kwargs):
            super().__init__(**kwargs)
            self.validator = RegexValidator(
                regex, message=self.error_messages["invalid"]
            )
            self.validators.append(self.validator)

    codigo = RegexLocalField(
        r"(?P<funcao>\d{2})\.(?P<subfuncao>\d{3})"
        r"\.(?P<programa>\d{4})\.(?P<acao>\d\.[X0-9]{3})$",
        error_messages={
            "invalid": _(
                'O campo "Código" deve serguir o padrão "99.999.9999.9.XXX". Onde, em "XXX" pode ser utilizado números ou a letra X'
            )
        },
    )

    natureza = RegexLocalField(
        r"^(\d{1,2}\.\d{1,2}\.\d{2}\.\d{2}\.[X0-9]{2})$",
        error_messages={
            "invalid": _(
                'O campo "Natureza" deve serguir o padrão "x9.x9.99.99.XX". Sendo "x" numérico e opcional. Em "XX" pode ser utilizado números ou a letra X.'
            )
        },
    )

    unidade = RegexLocalField(
        r"^(\d{2})$",
        error_messages={
            "invalid": _('O campo "Unidade Orçamentária" deve serguir o padrão "99".')
        },
    )

    orgao = RegexLocalField(
        r"^(\d{2})$",
        error_messages={"invalid": _('O campo "Órgão" deve serguir o padrão "99".')},
    )

    fonte = RegexLocalField(
        r"^(\d{3}\.\d{3})$",
        error_messages={
            "invalid": _('O campo "Fonte" deve serguir o padrão "999.999".')
        },
    )

    valor = CharField(
        required=False,
        error_messages={
            "blank": _(
                'O campo "Valor da Despesa" deve ser prenchido e seguir o formado 999.999.999,99. Valores negativos serão direcionados ao Art. 1º, valores positivos ao Art. 2º.'
            ),
        },
    )

    especificacao = CharField()

    class Meta:
        model = EmendaLoaRegistroContabil
        fields = (
            "__str__",
            "id",
            "emendaloa",
            "despesa",
            "codigo",
            "orgao",
            "unidade",
            "especificacao",
            "natureza",
            "fonte",
            "valor",
        )

    def __init__(self, *args, **kwargs):
        return super().__init__(*args, **kwargs)

    def validate(self, attrs):
        loa_id = attrs["emendaloa"].loa_id

        codigo = (
            self.fields.fields["codigo"]
            .validator.regex.match(attrs["codigo"])
            .groupdict()
        )

        if not Orgao.objects.filter(codigo=attrs["orgao"], loa_id=loa_id).exists():
            raise DRFValidationError("Órgão não encontrado nos anexos da LOA.")

        if not UnidadeOrcamentaria.objects.filter(
            codigo=attrs["unidade"], orgao__codigo=attrs["orgao"], loa_id=loa_id
        ).exists():
            raise DRFValidationError(
                "Unidade Orçamentária no Órgão informado não encontrada "
                "nos anexos da LOA."
            )

        if not Funcao.objects.filter(codigo=codigo["funcao"], loa_id=loa_id).exists():
            raise DRFValidationError(
                "Função não encontrada na base de funções. Só podem ser criados novos Programas, Ações e Naturezas."
            )

        if not SubFuncao.objects.filter(
            codigo=codigo["subfuncao"], loa_id=loa_id
        ).exists():
            raise DRFValidationError(
                "SubFunção não encontrada na base de subfunções. Só podem ser criados novos Programas, Ações e Naturezas."
            )

        if not Fonte.objects.filter(codigo=attrs["fonte"], loa_id=loa_id).exists():
            raise DRFValidationError(
                "Fonte não encontrada na base de fontes. Só podem ser criados novos Programas, Ações e Naturezas."
            )

        return attrs

    def validate_valor(self, obj, *args, **kwargs):

        obj = obj or "0.00"

        try:
            if obj and "." in obj and "," in obj:
                if obj.rindex(",") > obj.rindex("."):
                    obj = obj.replace(".", "").replace(",", ".")
                else:
                    obj = obj.replace(",", "")
            elif obj and "," in obj:
                obj = obj.replace(",", ".")

            obj = Decimal(obj)
        except:
            raise DRFValidationError(
                _(
                    'O campo "Valor da Despesa" deve ser prenchido e '
                    "seguir o formado 999.999.999,99. "
                    "Valores negativos serão direcionados ao Art. 1º, "
                    "valores positivos ao Art. 2º."
                )
            )

        if obj == Decimal("0.00"):
            raise DRFValidationError(
                "Valor da Despesa deve ser preenchido. "
                "Valores negativos serão lançados no Art. 1º, "
                "e valores positivos no Art. 2º."
            )

        return obj

    def create(self, validated_data):
        despesa = validated_data.get("despesa", None)

        v = validated_data
        if not despesa:
            loa_id = v["emendaloa"].loa_id

            codigo = (
                self.fields.fields["codigo"]
                .validator.regex.match(v["codigo"])
                .groupdict()
            )

            unidade = UnidadeOrcamentaria.objects.filter(
                codigo=v["unidade"], orgao__codigo=v["orgao"], loa_id=loa_id
            ).first()

            funcao = Funcao.objects.filter(
                codigo=codigo["funcao"], loa_id=loa_id
            ).first()

            subfuncao = SubFuncao.objects.filter(
                codigo=codigo["subfuncao"], loa_id=loa_id
            ).first()

            fonte = Fonte.objects.filter(codigo=v["fonte"], loa_id=loa_id).first()

            programa, created = Programa.objects.get_or_create(
                codigo=codigo["programa"], loa_id=loa_id
            )

            acao, created = Acao.objects.get_or_create(
                codigo=codigo["acao"], loa_id=loa_id
            )
            if created:
                acao.especificacao = v["especificacao"]
                acao.save()

            natureza, created = Natureza.objects.get_or_create(
                codigo=v["natureza"], loa_id=loa_id
            )

            d = Despesa()
            d.loa = v["emendaloa"].loa
            d.orgao = unidade.orgao
            d.unidade = unidade
            d.funcao = funcao
            d.subfuncao = subfuncao
            d.programa = programa
            d.acao = acao
            d.natureza = natureza
            d.fonte = fonte

            ddict = d.__dict__
            ddict.pop("id")
            ddict.pop("_state")
            ddict.pop("valor_materia")
            ddict.pop("valor_norma")
            ddict.pop("search", None)
            despesa, created = Despesa.objects.get_or_create(**ddict)

        else:

            loa = despesa.loa
            if loa.forcar_detalhamento_de_fonte:
                if despesa.fonte.codigo.endswith(".000"):
                    detalhamento_forcado = despesa.fonte.codigo.split(".")
                    fonte_codigo = (
                        f"{detalhamento_forcado[0]}.{loa.forcar_detalhamento_de_fonte}"
                    )
                    fonte, created = Fonte.objects.get_or_create(
                        codigo=fonte_codigo, loa_id=loa.id
                    )
                    if created:
                        fonte.especificacao = (
                            f"{despesa.fonte.especificacao} / Emendas Impositivas"
                        )
                        fonte.save()

                    despesa_dict = despesa.__dict__.copy()
                    despesa_dict["fonte_id"] = fonte.id
                    despesa_dict.pop("id")
                    despesa_dict.pop("_state")
                    despesa_dict.pop("valor_materia")
                    despesa_dict.pop("valor_norma")
                    despesa_dict.pop("search")
                    despesa, created = Despesa.objects.get_or_create(**despesa_dict)

        validated_data = {
            "despesa": despesa,
            "emendaloa": v["emendaloa"],
            "valor": v["valor"],
        }

        elrc = EmendaLoaRegistroContabil()
        elrc.emendaloa = validated_data["emendaloa"]
        elrc.despesa = validated_data["despesa"]
        elrc.valor = validated_data["valor"]
        elrc.save()

        vkeys_clear = set(v.keys()) - set(validated_data.keys())
        for k in vkeys_clear:
            setattr(elrc, k, v[k])

        return elrc


class EmendaLoaRegistroContabilViewSet:

    class EmendaLoaRegistroContabilPermission(EmendaLoaViewSet.EmendaLoaPermission):
        def has_permission_post(self, request, view):
            # LOA-FASE-068: quem pode alterar registros contábeis o faz em qualquer fase
            pk_emenda = request.data.get("emendaloa", None)
            pk_registro = view.kwargs.get("pk", None)
            if not pk_registro and not pk_emenda:
                return False
            return request.user.has_perm("loa.emendaloa_full_editor")

        has_permission_delete = has_permission_post
        has_permission_patch = has_permission_post

    permission_classes = (EmendaLoaRegistroContabilPermission,)

    @staticmethod
    def recusar_se_agrupada(emendaloa):
        """LOA-AGR-045: os registros da emenda agrupada vêm do agrupamento.

        Alterá-los pela emenda seria desfeito no próximo sync() (LOA-AGR-033), e a
        exclusão ainda tiraria a emenda do agrupamento (EmendaLoaRegistroContabil.delete).
        """
        vinculo = (
            AgrupamentoEmendaLoa.objects.filter(emendaloa=emendaloa)
            .select_related("agrupamento")
            .first()
        )
        if vinculo:
            raise DRFValidationError(
                "Os registros contábeis desta emenda vêm do agrupamento "
                f'"{vinculo.agrupamento.nome}". Altere-os no agrupamento.'
            )

    def recusar_se_agrupada_pelo_request(self, request):
        # antes da validação dos campos, para que o motivo apareça na tela
        try:
            pk_emenda = int(request.data.get("emendaloa"))
        except (TypeError, ValueError):
            return
        self.recusar_se_agrupada(pk_emenda)

    def create(self, request, *args, **kwargs):
        self.recusar_se_agrupada_pelo_request(request)
        return super().create(request, *args, **kwargs)

    def update(self, request, *args, **kwargs):
        self.recusar_se_agrupada(self.get_object().emendaloa_id)
        return super().update(request, *args, **kwargs)

    def perform_destroy(self, instance):
        self.recusar_se_agrupada(instance.emendaloa)
        # LOA-FASE-073: a exclusão passa pelo serviço do model
        try:
            EmendaLoaRegistroContabil.service.excluir(self.request.user, instance)
        except DjangoValidationError as e:
            raise DRFValidationError(e.messages)

    def permission_denied(self, request, message=None, **kwargs):
        if request.user.is_authenticated:
            raise DRFValidationError(
                "Você não tem permissão para realizar esta ação. "
                "Verifique se você tem permissão de editor(a) contábil."
            )
        return super().permission_denied(request, message, **kwargs)

    @action(
        methods=[
            "post",
        ],
        detail=False,
    )
    def create_for_emendaloa_update(self, request, *args, **kwargs):
        self.serializer_class = EmendaLoaRegistroContabilSerializer
        self.recusar_se_agrupada_pelo_request(request)
        try:
            return super().create(request, *args, **kwargs)

        except DRFValidationError as verror:
            if "code='unique'" in str(verror):
                raise DRFValidationError(
                    "Já existe Registro desta Despesa nesta Emenda."
                )
            raise DRFValidationError(verror.detail)

        except DjangoValidationError as verror:
            raise DRFValidationError(
                "Já Existe uma Despesa Orçamentária cadastrada com os dados acima. "
                "Faça uma busca com o código informado."
            )

        except IntegrityError as exc:
            if "unique constraint" in str(exc).lower():
                raise DRFValidationError(
                    "Já existe Registro desta Despesa nesta Emenda."
                )
            raise DRFValidationError(str(exc))

        except Exception as exc:
            raise DRFValidationError("\n".join(exc.messages))
