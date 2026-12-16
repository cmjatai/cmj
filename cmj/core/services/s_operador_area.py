from cmj.core.services.s_model import CmjServicoDoModel


class OperadorAreaTrabalhoService(CmjServicoDoModel):
    """Serviço de ``core.OperadorAreaTrabalho``: um usuário opera uma única área de
    trabalho (PADM-ACS-037)."""

    def validar(self, usuario, obj, relacoes, criando):
        """Aplica a restrição do model, que o banco também garante. A API gerada precisa
        disto: o DRF não tira validador da restrição de um campo só de relação, e a
        gravação repetida chegaria ao banco."""
        obj.validate_constraints()
