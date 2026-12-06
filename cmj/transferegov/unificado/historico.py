"""Histórico campo a campo (docs/specs/transferegov/registro-unificado.md, TGV-UNI-040 a
042, D5)."""

from cmj.transferegov.unificado.conversao import CamposNormalizados


class ComparadorDeCampos:
    """Strategy: as trocas de valor entre dois conjuntos de campos da transferência. Só
    os campos da transferência entram, nunca o conteúdo cru da captura (TGV-UNI-061)."""

    def __init__(self, campos=None):
        self.campos = tuple(campos or CamposNormalizados.comparados())

    @classmethod
    def texto(cls, valor):
        if valor is None:
            return ""
        if isinstance(valor, bool):
            return "sim" if valor else "não"
        return str(valor)

    def diferencas(self, antes, depois):
        trocas = []
        for campo in self.campos:
            anterior = self.texto(getattr(antes, campo))
            novo = self.texto(getattr(depois, campo))
            if anterior != novo:
                trocas.append((campo, anterior, novo))
        return trocas
