from django import forms
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.utils.translation import gettext_lazy as _
from image_cropping.admin import ImageCroppingMixin
from rest_framework.authtoken.admin import TokenAdmin
from rest_framework.authtoken.models import TokenProxy
from social_django.admin import UserSocialAuthOption
from social_django.models import UserSocialAuth

from cmj.core.forms_auth import UserChangeForm, UserCreationForm
from cmj.core.models import IAQuota
from cmj.core.services.s_alcance_conta import AlcanceDaConta
from cmj.core.services.s_exclusao_usuario import RegistrosProtegidos
from cmj.core.services.s_token_api import TokenDaApi
from cmj.utils import register_all_models_in_admin


# Register your models here.
class UserAdmin(BaseUserAdmin, ImageCroppingMixin, admin.ModelAdmin):
    fieldsets = (
        (None, {"fields": ("email", "password")}),
        (
            _("Personal info"),
            {"fields": ("first_name", "last_name", "avatar", "cropping")},
        ),
        (
            _("Permissions"),
            {
                "fields": (
                    "is_active",
                    "is_staff",
                    "is_superuser",
                    "groups",
                    "user_permissions",
                )
            },
        ),
        (_("Important dates"), {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": ("email", "password1", "password2"),
            },
        ),
    )
    form = UserChangeForm
    add_form = UserCreationForm
    list_display = ("email", "first_name", "last_name", "is_staff")
    search_fields = ("email", "first_name", "last_name")
    ordering = ("email",)
    filter_horizontal = (
        "groups",
        "user_permissions",
    )

    alcance = AlcanceDaConta()

    def has_change_permission(self, request, obj=None):
        return super().has_change_permission(request, obj) and (
            obj is None or self.alcance.alcanca(request.user, obj)
        )

    def has_delete_permission(self, request, obj=None):
        return super().has_delete_permission(request, obj) and (
            obj is None or self.alcance.alcanca(request.user, obj)
        )

    def get_readonly_fields(self, request, obj=None):
        return (
            *super().get_readonly_fields(request, obj),
            *self.alcance.campos_somente_leitura(request.user),
        )

    def lookup_allowed(self, lookup, value, request):
        """A lista de contas não filtra pelo token (API-AUTH-015)."""
        return not lookup.startswith("auth_token") and super().lookup_allowed(
            lookup, value, request
        )

    def get_deleted_objects(self, objs, request):
        """Os registros do arq e do Draft que impedem a exclusão entram só como contagem
        (INFRA-ARQ-021), e o token da conta, sem a chave (API-AUTH-015)."""
        apagados, *demais, protegidos = super().get_deleted_objects(objs, request)
        return (
            TokenDaApi.sem_chaves(apagados),
            *demais,
            RegistrosProtegidos.resumir(protegidos, app_labels=("arq", "draft")),
        )


class SoDeSuperusuario:
    """Mixin: a tela é só de superusuário, mesmo que outra conta receba a permissão do model."""

    def has_module_permission(self, request):
        return request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_add_permission(self, request):
        return request.user.is_superuser

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser


class TokenSoDeSuperusuarioAdmin(SoDeSuperusuario, TokenAdmin):
    """A lista mostra a chave de todas as contas (API-AUTH-015)."""


class LoginSocialSoDeSuperusuarioAdmin(SoDeSuperusuario, UserSocialAuthOption):
    """O vínculo diz em que conta a identidade social entra (CORE-CTA-005)."""


class IAQuotaAdmin(admin.ModelAdmin):
    """customiza o field servicos_autorizados que é um ArrayField"""

    class IAQuotaForm(forms.ModelForm):
        servicos_autorizados = forms.TypedMultipleChoiceField(
            label=_("Serviços Autorizados"),
            coerce=str,
            choices=IAQuota.ServicosAutorizados.choices,
            widget=forms.CheckboxSelectMultiple,
            required=False,
        )

        descricao = forms.CharField(
            label=_("Descrição"),
            widget=forms.Textarea(attrs={"rows": 25}),
            required=False,
        )

        class Meta:
            model = IAQuota
            fields = "__all__"

    form = IAQuotaForm

    list_display = (
        "quota_diaria",
        "modelo",
        "ativo",
        "batch_size",
        "get_threads",
        "str_remaining_quota",
        "servicos_autorizados",
    )


admin.site.register(get_user_model(), UserAdmin)

admin.site.register(IAQuota, IAQuotaAdmin)

# o autodiscover já registrou os dos pacotes, que vêm antes em INSTALLED_APPS
admin.site.unregister([TokenProxy, UserSocialAuth])
admin.site.register(TokenProxy, TokenSoDeSuperusuarioAdmin)
admin.site.register(UserSocialAuth, LoginSocialSoDeSuperusuarioAdmin)
register_all_models_in_admin(__name__)
