import logging
import math
from dataclasses import dataclass, field
from datetime import timedelta

from django.db.models import Exists, OuterRef
from django.utils import timezone

from cmj.draft.models import Draft, DraftMidia

logger = logging.getLogger(__name__)


class PrazoDeGuarda:
    """Quanto tempo um draft fica guardado, a partir da criação dele."""

    DIAS = 30
    DIAS_DE_AVISO = 10

    def __init__(self, dias=DIAS, relogio=timezone.now):
        if dias < 1:
            raise ValueError("O prazo de guarda é de pelo menos 1 dia.")
        self.dias = dias
        self.relogio = relogio

    def limite(self):
        """Os drafts criados antes deste instante estão vencidos."""
        return self.relogio() - timedelta(days=self.dias)

    def dias_para_exclusao(self, draft):
        """Dias que faltam, só no período de aviso; antes dele, None.

        Zero quando o prazo já passou: o draft sai na próxima limpeza.
        """
        faltam = math.ceil((draft.created - self.limite()) / timedelta(days=1))
        return max(faltam, 0) if faltam <= self.DIAS_DE_AVISO else None


@dataclass
class ResultadoDaLimpeza:
    """Os ids dos drafts de uma limpeza."""

    apagados: list = field(default_factory=list)
    com_erro: list = field(default_factory=list)


class LimpezaDeDrafts:
    """Apaga os drafts que passaram do prazo de guarda (docs/specs/draft/draft.md)."""

    ESTADOS_EM_CONVERSAO = (
        DraftMidia.METADATA_PDFA_AGND,
        DraftMidia.METADATA_PDFA_PROC,
    )

    def __init__(self, prazo=None):
        self.prazo = prazo or PrazoDeGuarda()

    def vencidos(self):
        em_conversao = DraftMidia.objects.filter(
            draft=OuterRef("pk"),
            metadata__ocrmypdf__pdfa__in=self.ESTADOS_EM_CONVERSAO,
        )
        return (
            Draft.objects.filter(created__lt=self.prazo.limite())
            .exclude(Exists(em_conversao))
            .order_by("created", "pk")
        )

    def executar(self):
        """Apaga um draft por vez. O que falha fica para a próxima limpeza."""
        resultado = ResultadoDaLimpeza()
        for pk in list(self.vencidos().values_list("pk", flat=True)):
            try:
                # confere de novo: uma conversão pode ter sido pedida nesse meio-tempo
                draft = self.vencidos().filter(pk=pk).first()
                if draft is None:
                    continue
                draft.delete()
            except Exception:
                logger.exception("Limpeza de drafts: falha ao apagar o draft %s", pk)
                resultado.com_erro.append(pk)
            else:
                resultado.apagados.append(pk)
        return resultado
