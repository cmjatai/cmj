"""Máscara de dado pessoal no texto livre da fonte
(docs/specs/transferegov/justificativas.md, TGV-JUS-003, D3).

Aplicada na captura, antes do hash, nos campos de texto que o catálogo marca: o CPF, o
e-mail e o telefone escritos no texto não são guardados, nem nas versões. Nomes de pessoas
não têm padrão seguro e passam.
"""

import re


class MascaraDeDadosPessoais:
    """Strategy: troca, num texto, cada CPF, e-mail e telefone por um marcador. O CNPJ, as
    datas, os valores e os números de emenda ficam, porque não casam com os padrões."""

    PADROES = (
        (re.compile(r"(?<![\d.])\d{3}\.\d{3}\.\d{3}-\d{2}(?!\d)"), "[CPF omitido]"),
        (re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), "[e-mail omitido]"),
        (
            re.compile(
                r"(?:\+55\s?)?(?:\(\d{2}\)\s?|(?<![\d.,/])\d{2}\s)9?\d{4}[-\s]?\d{4}"
                # nem dígito nem barra depois, nem ponto ou vírgula seguidos de dígito
                r"(?![\d/]|[.,]\d)"
            ),
            "[telefone omitido]",
        ),
    )

    def mascarar(self, texto):
        if not isinstance(texto, str):
            return texto
        for padrao, marcador in self.PADROES:
            texto = padrao.sub(marcador, texto)
        return texto
