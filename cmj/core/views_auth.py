from braces.views import FormMessagesMixin
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.views import (
    LoginView,
    PasswordResetCompleteView,
    PasswordResetConfirmView,
    PasswordResetView,
)
from django.db.models import Q
from django.http.response import HttpResponseRedirect
from django.urls.base import reverse_lazy
from django.utils.decorators import method_decorator
from django.utils.html import format_html, format_html_join
from django.utils.translation import gettext_lazy as _
from django.views.decorators.csrf import csrf_protect
from django.views.generic.edit import UpdateView

from cmj.core.forms_auth import (
    CmjUserAdminForm,
    CmjUserChangeForm,
    LoginForm,
    NovaSenhaForm,
    RecuperarSenhaForm,
)
from cmj.core.services.s_alcance_conta import AlcanceDaConta
from cmj.core.services.s_exclusao_usuario import ExclusaoDeUsuario, ExclusaoImpedida
from cmj.core.services.s_limite_de_login import (
    LIMITE_DA_SENHA_ATUAL,
    LIMITE_DAS_TELAS,
)
from sapl.crud.base import ACTION_UPDATE, FORM_MESSAGES, Crud, ListWithSearchForm


@method_decorator(LIMITE_DA_SENHA_ATUAL, name="dispatch")
class CmjUserChangeView(FormMessagesMixin, UpdateView):
    form_valid_message, form_invalid_message = FORM_MESSAGES[ACTION_UPDATE]
    model = get_user_model()
    form_class = CmjUserChangeForm
    template_name = "crud/form.html"

    def get_context_data(self, **kwargs):

        context = UpdateView.get_context_data(self, **kwargs)
        context["title"] = format_html(
            "{} <small>({})</small>",
            self.object.get_full_name(),
            self.object.email,
        )
        return context

    def get_success_url(self):
        return reverse_lazy("cmj.core:cmj_user_change")

    def cancel_url(self):
        return "/"

    def get_object(self, queryset=None):
        return self.request.user


@method_decorator(LIMITE_DAS_TELAS, name="dispatch")
class CmjLoginView(LoginView):
    template_name = "core/user/login.html"
    authentication_form = LoginForm


class CmjPasswordResetView(PasswordResetView):
    # password_reset
    email_template_name = "core/user/recuperar_senha_email.html"
    success_url = reverse_lazy("cmj.core:recuperar_senha_finalizado")

    html_email_template_name = "core/user/recuperar_senha_email.html"
    template_name = "core/user/recuperar_senha_email_form.html"
    from_email = settings.EMAIL_SEND_USER
    form_class = RecuperarSenhaForm

    @method_decorator(csrf_protect)
    def dispatch(self, *args, **kwargs):
        return PasswordResetView.dispatch(self, *args, **kwargs)


class CmjPasswordResetEncaminhadoView(PasswordResetView):
    # password_reset_done
    template_name = "core/user/recupera_senha_email_enviado.html"


class CmjPasswordResetConfirmView(PasswordResetConfirmView):
    # password_reset_confirme
    form_class = NovaSenhaForm
    template_name = "core/user/nova_senha_form.html"
    success_url = reverse_lazy("cmj.core:password_reset_complete")


class CmjPasswordResetCompleteView(PasswordResetCompleteView):
    # password_reset_complete
    template_name = "core/user/recuperar_senha_completo.html"


class ContaAlcancadaMixin:
    """Editar e excluir: responde 403 na conta que o operador não administra."""

    def get_object(self, queryset=None):
        conta = super().get_object(queryset)
        self.crud.alcance.exigir(self.request.user, conta)
        return conta


class UserCrud(Crud):
    model = get_user_model()
    alcance = AlcanceDaConta()

    class BaseMixin(Crud.BaseMixin):
        list_field_names = ["usuario", "autor_set", "areatrabalho_set", "is_active"]

        def get_context_object_name(self, *args, **kwargs):
            return None

        # sem os botões na conta que o operador não administra
        @property
        def update_url(self):
            return super().update_url if self.alcanca_conta else ""

        @property
        def delete_url(self):
            return super().delete_url if self.alcanca_conta else ""

        @property
        def alcanca_conta(self):
            return self.crud.alcance.alcanca(self.request.user, self.object)

    class CreateView(Crud.CreateView):
        form_class = CmjUserAdminForm

    class UpdateView(ContaAlcancadaMixin, Crud.UpdateView):
        form_class = CmjUserAdminForm
        layout_key = ""

        def get_form_kwargs(self):
            kwargs = Crud.UpdateView.get_form_kwargs(self)
            kwargs["user_session"] = self.request.user
            return kwargs

    class DetailView(Crud.DetailView):
        layout_key = "UserDetail"

    class DeleteView(ContaAlcancadaMixin, Crud.DeleteView):

        def delete(self, request, *args, **kwargs):
            """O método HTTP DELETE segue o mesmo caminho do POST da confirmação."""
            self.object = self.get_object()
            return self.form_valid(None)

        def form_valid(self, form):
            """Usuário com registros protegidos não é excluído, e a tela diz quantos são,
            sem mostrar nenhum (INFRA-ARQ-022)."""
            destino = self.get_success_url()
            try:
                ExclusaoDeUsuario().excluir(self.object, self.request.user)
            except ExclusaoImpedida as impedida:
                messages.error(
                    self.request,
                    format_html(
                        "O usuário não pode ser excluído, pois há registros ligados a "
                        "ele:<ul>{}</ul>",
                        format_html_join(
                            "",
                            "<li>{}</li>",
                            ((linha,) for linha in impedida.registros.linhas),
                        ),
                    ),
                )
                # 303: com 302, o navegador repetiria o DELETE em vez de abrir a tela
                return HttpResponseRedirect(self.request.path, status=303)
            messages.success(self.request, self.get_form_valid_message())
            return HttpResponseRedirect(destino)

    class ListView(Crud.ListView):
        form_search_class = ListWithSearchForm
        ordered_list = None
        paginate_by = 300

        def get_context_data(self, **kwargs):
            context = Crud.ListView.get_context_data(self, **kwargs)
            context["fluid"] = "-fluid"
            return context

        def hook_header_usuario(self, *args, **kwargs):
            return "Usuario"

        def hook_usuario(self, *args, **kwargs):
            return (
                format_html(
                    "{}<br><small>{}</small>",
                    args[0].get_full_name(),
                    args[0].email,
                ),
                args[2],
            )

        def hook_header_autor_set(self, *args, **kwargs):
            return "Operador de Autor"

        def hook_header_areatrabalho_set(self, *args, **kwargs):
            return "Operador de Área de Trabalho"

        def hook_areatrabalho_set(self, *args, **kwargs):
            ats = args[0].areatrabalho_set.all()

            return (
                format_html(
                    "<ul>{}</ul><hr><small><ul>{}</ul></small>",
                    format_html_join("", "<li>{}</li>", ((at,) for at in ats)),
                    format_html_join(
                        "", "<li>{}</li>", ((g,) for g in args[0].groups.all())
                    ),
                ),
                args[2],
            )

        def get_queryset(self):
            qs = self.model.objects.all()
            q_param = self.request.GET.get("q", "")
            if q_param:
                q = Q(first_name__icontains=q_param)
                q |= Q(last_name__icontains=q_param)
                q |= Q(email__icontains=q_param)
                q |= Q(operadorareatrabalho_set__areatrabalho__nome__icontains=q_param)
                q |= Q(operadorautor_set__autor__nome__icontains=q_param)
                qs = qs.filter(q)

            return qs.order_by(
                "-is_superuser", "-is_active", "autor_set__nome", "first_name"
            )

        def dispatch(self, request, *args, **kwargs):
            return Crud.ListView.dispatch(self, request, *args, **kwargs)
