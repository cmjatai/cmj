"""Linha de comando de processo externo para o log (docs/specs/sessao/selo-votacao.md)."""

from django.conf import settings


class LinhaDeComandoParaLog:
    """Value Object: a linha de comando de um processo externo como vai para o log.

    Cada segredo que aparece nela é trocado por ``***``. O processo continua recebendo
    a linha original; só o texto registrado muda (SESSAO-SELO-022).
    """

    MASCARA = "***"

    def __init__(self, comando, segredos):
        self._comando = str(comando)
        self._segredos = tuple(s for s in segredos if s)

    @classmethod
    def do_plugin_de_assinatura(cls, comando):
        """Segredos que o plugin java de assinatura recebe na linha de comando."""
        return cls(comando, [getattr(settings, "CERT_PRIVATE_KEY_ACCESS", "")])

    def texto(self):
        texto = self._comando
        for segredo in self._segredos:
            texto = texto.replace(segredo, self.MASCARA)
        return texto

    def __str__(self):
        return self.texto()
