from django.core.exceptions import ValidationError

from cmj.core.services.s_model import CmjServicoDoModel
from cmj.loa.services.s_loa import LoaService


class AgrupamentoRegistroContabilService(CmjServicoDoModel):
    """Serviço do registro contábil do agrupamento (docs/specs/loa/edicao-agrupamento.md).

    Adere ao contrato do serviço do model (Template Method sobre ``CmjServicoDoModel``,
    docs/specs/servico/contrato.md): o ``validar`` roda em toda gravação pela API, na tela
    de edição do agrupamento e no ``salvar``.
    """

    def __init__(self, servico_da_loa=None):
        self.servico_da_loa = servico_da_loa or LoaService()

    def validar(self, usuario, obj, relacoes, criando):
        self.validar_percentual_da_deducao_padrao(obj)

    def validar_percentual_da_deducao_padrao(self, obj):
        """As deduções padrão da LOA só aceitam percentual negativo (LOA-AGR-034)."""
        if not obj.agrupamento_id or not obj.despesa_id or obj.percentual is None:
            return
        if obj.percentual < 0:
            return

        deducoes = self.servico_da_loa.despesas_de_deducao_padrao(obj.agrupamento.loa)
        area = deducoes.get(obj.despesa_id)
        if area is None:
            return

        raise ValidationError(
            {
                "percentual": (
                    f"Esta despesa é a dedução padrão de {area} da LOA: o percentual "
                    "deve ser negativo, para lançá-la como dedução no Art. 1º."
                )
            }
        )
