"""Serviço dos registros do zoneamento, pelo contrato do serviço do model
(docs/specs/zoneamento/dados.md, ZON-DAD-080; docs/specs/zoneamento/atualizacao.md,
ZON-ATU-080 e 081; docs/specs/servico/contrato.md).

Este módulo não importa model: os models o importam para declarar o serviço.
"""

from django.core.exceptions import PermissionDenied, ValidationError
from django.utils.translation import gettext_lazy as _

from cmj.core.services.s_model import CmjServicoDoModel


class ServicoDeRegistroDoZoneamento(CmjServicoDoModel):
    """Recusa a qualquer usuário criar, alterar e excluir pelas telas geradas. Lê quem tem a
    permissão de leitura do model (``list_`` e ``detail_``). Quem grava é a carga, ou as
    ações próprias do serviço de cada model, que conferem a permissão por ``exigir``."""

    LEITURA = ("list", "detail")
    RECUSA = _("Os registros do zoneamento só são gravados pela carga.")

    def permissao(self, acao):
        """A permissão de uma ação, como ``zoneamento.list_zona``."""
        meta = self.model._meta
        return f"{meta.app_label}.{acao}_{meta.model_name}"

    def autorizado(self, usuario, acao):
        return self.ativo(usuario) and usuario.has_perm(self.permissao(acao))

    def exigir(self, usuario, acao):
        """Recusa a ação de quem não tem a permissão do model."""
        if not self.autorizado(usuario, acao):
            raise PermissionDenied

    def visiveis(self, usuario, queryset):
        return queryset if self.pode(usuario, "list") else queryset.none()

    def pode(self, usuario, acao, obj=None):
        return acao in self.LEITURA and self.autorizado(usuario, acao)

    def validar(self, usuario, obj, relacoes, criando):
        raise ValidationError(self.RECUSA)

    def salvar(self, usuario, obj, relacoes, criando):
        raise ValidationError(self.RECUSA)

    def excluir(self, usuario, obj):
        raise ValidationError(self.RECUSA)

    @classmethod
    def ativo(cls, usuario):
        return bool(usuario is not None and getattr(usuario, "is_active", False))
