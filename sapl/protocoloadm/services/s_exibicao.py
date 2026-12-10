"""Texto dos documentos administrativos na tela (docs/specs/protocoloadm/pesquisa-documentos.md).

- ``MarcacaoPermitida`` (Strategy): o que do HTML gravado no assunto chega à página
  (PADM-PSQ-073).
- ``TrechoEncontrado`` (Value Object): o trecho que o índice de texto devolve, com as
  palavras achadas em destaque (PADM-PSQ-059).
"""

import nh3
from django.utils.html import escape
from django.utils.safestring import mark_safe


class MarcacaoPermitida:
    """Mantém só a marcação de texto corrido; o resto sai, com o conteúdo de ``script`` e
    ``style``. Os registros não são alterados: a limpeza é feita na exibição."""

    TAGS = {"br", "b", "strong", "i", "em", "a"}
    ATRIBUTOS = {"a": {"href"}}
    ESQUEMAS = {"http", "https"}

    def limpar(self, texto):
        if not texto:
            return ""
        return mark_safe(
            nh3.clean(
                str(texto),
                tags=self.TAGS,
                attributes=self.ATRIBUTOS,
                url_schemes=self.ESQUEMAS,
                link_rel="noopener noreferrer",
                strip_comments=True,
            )
        )


class TrechoEncontrado:
    """O trecho vem do índice como texto, com as palavras achadas entre marcas; tudo é
    escapado e só as marcas viram destaque."""

    ABRE = "[["
    FECHA = "]]"
    TAMANHO = 320

    def __init__(self, texto):
        self.texto = str(texto or "")

    def encurtado(self):
        """O começo do trecho, cortado numa palavra e sem deixar marca aberta."""
        if len(self.texto) <= self.TAMANHO:
            return self.texto
        corte = self.texto[: self.TAMANHO].rsplit(" ", 1)[0]
        if corte.count(self.ABRE) > corte.count(self.FECHA):
            corte = corte.rsplit(self.ABRE, 1)[0]
        return corte.rstrip()

    def html(self):
        seguro = escape(self.encurtado())
        return mark_safe(
            seguro.replace(self.ABRE, "<mark>").replace(self.FECHA, "</mark>")
        )
