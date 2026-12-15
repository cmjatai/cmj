"""Model citado por texto nos templates (CORE-PSQ-002)."""

from django.apps import apps


class ReferenciaDeModel:
    """Acha no registro de apps o model citado como `label.Model` ou
    `<app>.models.Model`."""

    SUFIXO = ".models"

    def __init__(self, registro):
        self.registro = registro

    @classmethod
    def from_settings(cls):
        return cls(apps)

    def model(self, referencia):
        if hasattr(referencia, "__bases__"):
            return None
        origem, _, nome = str(referencia).rpartition(".")
        if origem.endswith(self.SUFIXO):
            origem = self._label(origem[: -len(self.SUFIXO)])
        try:
            return self.registro.get_model(origem, nome)
        except LookupError:
            return None

    def _label(self, nome_do_app):
        for config in self.registro.get_app_configs():
            if config.name == nome_do_app:
                return config.label
        return ""
