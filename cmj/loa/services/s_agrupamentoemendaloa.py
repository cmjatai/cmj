from cmj.core.services.s_model import CmjServicoDoModel
from cmj.loa.services.s_agrupamento import AgrupamentoService


class AgrupamentoEmendaLoaService(CmjServicoDoModel):
    """Serviço do vínculo da emenda com o agrupamento
    (docs/specs/loa/edicao-agrupamento.md).

    Adere ao contrato do serviço do model (Template Method sobre ``CmjServicoDoModel``,
    docs/specs/servico/contrato.md): o ``validar`` roda nas gravações pela API e o
    ``excluir``, na exclusão pela rota gerada. A inclusão e a remoção pela tela têm
    rotas próprias, que consultam o serviço do agrupamento antes de gravar.
    """

    def __init__(self, servico_do_agrupamento=None):
        self.servico_do_agrupamento = servico_do_agrupamento or AgrupamentoService()

    def validar(self, usuario, obj, relacoes, criando):
        self.servico_do_agrupamento.validar_pode_alterar_pelo_vinculo(
            usuario, obj, criando
        )  # LOA-AGR-103

    def excluir(self, usuario, obj):
        self.servico_do_agrupamento.validar_pode_alterar_pelo_vinculo(
            usuario, obj, criando=False
        )  # LOA-AGR-103
        super().excluir(usuario, obj)
