"""Estado da virada de escrita do cms (docs/specs/cms/fundacao.md, CMS-FUN-020 e 021)."""

from dataclasses import dataclass

from django.conf import settings


@dataclass(frozen=True)
class EstadoDaVirada:
    """Value Object: diz se o cms aceita gravação pelas telas e pela API.

    Até a virada de escrita o sigad é a fonte e o cms fica em somente leitura. É a única
    peça que lê a configuração; os serviços a recebem no construtor.
    """

    somente_leitura: bool = True

    @classmethod
    def from_settings(cls):
        return cls(somente_leitura=bool(getattr(settings, "CMS_SOMENTE_LEITURA", True)))

    @property
    def aceita_gravacao(self):
        return not self.somente_leitura
