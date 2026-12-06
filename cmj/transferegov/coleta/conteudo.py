"""O conteúdo de um registro da fonte (docs/specs/transferegov/coleta.md, TGV-COL-033 e
042; docs/specs/transferegov/justificativas.md, TGV-JUS-003)."""

import hashlib
import json
from functools import cached_property

from cmj.transferegov.coleta.cliente import FalhaDaFonte
from cmj.transferegov.coleta.mascara import MascaraDeDadosPessoais


class ConteudoDaFonte:
    """Value Object: o registro sem os campos descartados, com os campos mascarados
    passados pela máscara de dado pessoal, e o hash dele. O hash é o SHA-256 do JSON com
    as chaves em ordem: mudança só em campo descartado, ou só no trecho mascarado, não
    muda o hash."""

    def __init__(self, registro, descartados=(), mascarados=(), mascara=None):
        mascara = mascara or MascaraDeDadosPessoais()
        self.dados = {
            campo: mascara.mascarar(valor) if campo in mascarados else valor
            for campo, valor in registro.items()
            if campo not in descartados
        }

    @cached_property
    def hash(self):
        canonico = json.dumps(
            self.dados,
            sort_keys=True,
            ensure_ascii=False,
            separators=(",", ":"),
            default=str,
        )
        return hashlib.sha256(canonico.encode("utf-8")).hexdigest()

    def chave(self, campo, fonte):
        """O valor da chave; com vários campos, os valores juntados pelo separador da
        fonte (docs/specs/transferegov/programas-abertos.md, TGV-PAB-003)."""
        campos = campo if isinstance(campo, tuple) else (campo,)
        valores = []
        for nome in campos:
            valor = self.dados.get(nome)
            if valor is None or str(valor).strip() == "":
                raise FalhaDaFonte(f"registro sem o campo {nome}", caminho=str(fonte))
            valores.append(str(valor).strip())
        return fonte.SEPARADOR_DA_CHAVE.join(valores)
