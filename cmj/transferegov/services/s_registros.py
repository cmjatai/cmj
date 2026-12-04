"""Serviço dos registros do transferegov, pelo contrato do serviço do model
(docs/specs/transferegov/coleta.md, TGV-COL-006; docs/specs/servico/contrato.md).

Este módulo não importa model: os models o importam para declarar o serviço.
"""

from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _

from cmj.core.services.s_model import CmjServicoDoModel


class ServicoDeRegistroDoTransferegov(CmjServicoDoModel):
    """Recusa a qualquer usuário criar, alterar e excluir; nesta parte, só o
    superusuário lê. Quem grava é a coleta, e o município monitorado, o serviço da
    abrangência, sem passar pelo contrato."""

    LEITURA = ("list", "detail")
    RECUSA = _("Os registros do Transferegov só são gravados pela coleta.")

    def visiveis(self, usuario, queryset):
        return queryset if self.superusuario(usuario) else queryset.none()

    def pode(self, usuario, acao, obj=None):
        return acao in self.LEITURA and self.superusuario(usuario)

    def validar(self, usuario, obj, relacoes, criando):
        raise ValidationError(self.RECUSA)

    def salvar(self, usuario, obj, relacoes, criando):
        raise ValidationError(self.RECUSA)

    def excluir(self, usuario, obj):
        raise ValidationError(self.RECUSA)

    @classmethod
    def superusuario(cls, usuario):
        return bool(
            usuario is not None
            and getattr(usuario, "is_active", False)
            and getattr(usuario, "is_superuser", False)
        )
