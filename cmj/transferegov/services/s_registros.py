"""Serviço dos registros do transferegov, pelo contrato do serviço do model
(docs/specs/transferegov/coleta.md, TGV-COL-006; docs/specs/servico/contrato.md).

Este módulo não importa model: os models o importam para declarar o serviço.
"""

from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _

from cmj.core.services.s_model import CmjServicoDoModel


class ServicoDeRegistroDoTransferegov(CmjServicoDoModel):
    """Recusa a qualquer usuário criar, alterar e excluir. Lê quem tem a permissão de
    leitura do model (``list_`` e ``detail_``): o superusuário, que tem todas, e quem a
    recebe, como o grupo "Testadores do V8" na transferência (docs/specs/transferegov/
    telas.md, TGV-TEL-002, D1). Quem grava é a coleta, e o município monitorado, o serviço
    da abrangência, sem passar pelo contrato."""

    LEITURA = ("list", "detail")
    RECUSA = _("Os registros do Transferegov só são gravados pela coleta.")

    def permissao(self, acao):
        """A permissão de uma ação de leitura do model, como ``transferegov.list_transferencia``."""
        meta = self.model._meta
        return f"{meta.app_label}.{acao}_{meta.model_name}"

    def visiveis(self, usuario, queryset):
        return queryset if self.pode(usuario, "list") else queryset.none()

    def pode(self, usuario, acao, obj=None):
        return (
            acao in self.LEITURA
            and self.ativo(usuario)
            and usuario.has_perm(self.permissao(acao))
        )

    def validar(self, usuario, obj, relacoes, criando):
        raise ValidationError(self.RECUSA)

    def salvar(self, usuario, obj, relacoes, criando):
        raise ValidationError(self.RECUSA)

    def excluir(self, usuario, obj):
        raise ValidationError(self.RECUSA)

    @classmethod
    def ativo(cls, usuario):
        return bool(usuario is not None and getattr(usuario, "is_active", False))
