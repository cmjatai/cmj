from django.conf import settings


class ParalelismoDaConversao:
    """Quantos núcleos cada OCR usa quando o usuário converte o draft inteiro
    (docs/specs/draft/draft.md, ARQ-DFT-073). Recebe o padrão e os grupos com mais."""

    def __init__(self, padrao, por_grupo):
        self.padrao = padrao
        self.por_grupo = por_grupo

    @classmethod
    def from_settings(cls):
        return cls(
            settings.DRAFT_CONVERSAO_JOBS, settings.DRAFT_CONVERSAO_JOBS_POR_GRUPO
        )

    def do_usuario(self, user):
        grupos = user.groups.filter(name__in=self.por_grupo)
        return max(
            (self.por_grupo[nome] for nome in grupos.values_list("name", flat=True)),
            default=self.padrao,
        )
