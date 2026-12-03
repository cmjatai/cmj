"""Seleção das páginas candidatas de uma execução
(docs/specs/cms/operacao-migrador.md, CMS-OPE-030, 032 e 033)."""

from cmj.cms.services.s_leitura import PUBLICA


class SelecaoDeCandidatas:
    """Strategy: ordena as candidatas e corta no teto.

    A que é pública no destino e deixou de ser pública na origem é urgente: entra
    sempre, fora da conta do teto. Das demais, a que falhou na execução anterior vai
    para o fim da fila, para não ocupar o teto para sempre.
    """

    def escolher(self, candidatas, visibilidades, publicas_no_destino, falharam, teto):
        """Devolve as escolhidas, na ordem, e quantas ficaram pendentes."""
        urgentes = sorted(
            origem_id
            for origem_id in candidatas
            if origem_id in publicas_no_destino
            and visibilidades.get(origem_id) != PUBLICA
        )
        demais = sorted(
            set(candidatas) - set(urgentes),
            key=lambda origem_id: (origem_id in falharam, origem_id),
        )
        if teto is None:
            return urgentes + demais, 0
        return urgentes + demais[:teto], len(demais[teto:])
