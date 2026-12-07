from cmj.core.services.s_model import CmjServicoDoModel
from cmj.loa.services.s_emendaloa import EmendaLoaService


class EmendaLoaRegistroContabilService(CmjServicoDoModel):
    """Serviço do registro contábil da emenda (docs/specs/loa/fases-emenda.md).

    Adere ao contrato do serviço do model (Template Method sobre ``CmjServicoDoModel``,
    docs/specs/servico/contrato.md): o ``validar`` roda nas gravações pela API e o
    ``excluir``, na exclusão pela API.
    """

    def __init__(self, servico_da_emenda=None):
        self.servico_da_emenda = servico_da_emenda or EmendaLoaService()

    def validar(self, usuario, obj, relacoes, criando):
        self.validar_emendas_fora_da_tramitacao(usuario, obj, criando)

    def excluir(self, usuario, obj):
        self.validar_emendas_fora_da_tramitacao(usuario, obj, criando=False)
        super().excluir(usuario, obj)

    def validar_emendas_fora_da_tramitacao(self, usuario, obj, criando):
        """O editor contábil não altera registro de emenda em tramitação: confere a
        emenda de destino e, na alteração e na exclusão, a gravada (LOA-FASE-073)."""
        from cmj.loa.models import EmendaLoa

        ids = {obj.emendaloa_id}
        if not criando and obj.pk:
            ids.add(
                type(obj)
                ._base_manager.filter(pk=obj.pk)
                .values_list("emendaloa_id", flat=True)
                .first()
            )
        for emenda in EmendaLoa._base_manager.filter(pk__in=ids - {None}):
            self.servico_da_emenda.validar_fora_da_tramitacao(usuario, emenda)
