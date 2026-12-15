"""Ajustes do HTML antes de o WeasyPrint gerar o PDF (SESSAO-ATA-001 e 002).

Cada ajuste é uma Strategy com ``aplicar(html) -> str``. A view que gera o PDF
lista os ajustes em ``PdfOutputMixin.ajustes_do_html``.
"""

import re


class EspacosJuntoDasTags:
    """Tira o espaço do fim de um trecho de texto que encontra uma tag.

    O WeasyPrint quebra a linha depois da primeira palavra quando o resto de um
    trecho de texto só passa da largura da linha pelo espaço final, e esse
    trecho é seguido de uma tag (``<b>``, ``<strong>``, ``</b>``, ``<br>``). O
    espaço antes da abertura de uma tag de texto passa para dentro dela; antes
    do fechamento, para fora; antes de ``<br>``, sai. O texto visível não muda.
    """

    TAGS_DE_TEXTO = (
        "a",
        "abbr",
        "b",
        "big",
        "cite",
        "code",
        "em",
        "font",
        "i",
        "mark",
        "q",
        "s",
        "small",
        "span",
        "strong",
        "sub",
        "sup",
        "u",
    )

    # Só o espaço que o HTML junta num só; o &nbsp; fica onde está.
    ESPACO = r"[ \t\r\n\f]+"

    def __init__(self, tags_de_texto=TAGS_DE_TEXTO):
        nomes = "|".join(re.escape(tag) for tag in tags_de_texto)
        fim_do_nome = r"(?=[\s/>])"
        self._antes_do_fechamento = re.compile(
            rf"{self.ESPACO}(</(?:{nomes}){fim_do_nome}[^>]*>)", re.IGNORECASE
        )
        self._antes_da_abertura = re.compile(
            rf"{self.ESPACO}(<(?:{nomes}){fim_do_nome}[^>]*>)", re.IGNORECASE
        )
        self._antes_da_quebra = re.compile(
            rf"{self.ESPACO}(</?br{fim_do_nome}[^>]*>)", re.IGNORECASE
        )

    def aplicar(self, html):
        html = self._antes_do_fechamento.sub(r"\1 ", html)
        html = self._antes_da_abertura.sub(r"\1 ", html)
        return self._antes_da_quebra.sub(r"\1", html)
