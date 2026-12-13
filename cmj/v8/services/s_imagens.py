"""Imagens fixas do v8, as de ``_frontend/v8/src/assets/imgs/`` (docs/specs/v8/templates.md,
V8-TPL-035).

``ImagensDoV8`` (Value Object): o endereço de uma imagem do frontend para o HTML do Django.
No build, os arquivos de ``assets/`` ficam sob ``v8/``; em desenvolvimento, o Django os
entrega da pasta de origem, sem esse prefixo.
"""

from dataclasses import dataclass

from django.conf import settings
from django.templatetags.static import static


@dataclass(frozen=True)
class ImagensDoV8:
    prefixo: str

    PREFIXO_DO_BUILD = "v8/"

    @classmethod
    def from_settings(cls):
        return cls(prefixo="" if settings.DEBUG else cls.PREFIXO_DO_BUILD)

    def endereco(self, caminho):
        """``caminho`` é relativo a ``imgs/`` e vem escrito no template, nunca da requisição."""
        return static(f"{self.prefixo}imgs/{caminho}")
