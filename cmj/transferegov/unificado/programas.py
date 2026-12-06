"""O programa federal de uma transferência (docs/specs/transferegov/programas.md,
TGV-PRO-020 a 023).

O mapeamento de cada fonte está na tabela "Campos do programa" da spec. O programa vem de
uma fonte de referência, lida pelo contexto da normalização pelo ``id_programa`` do registro
principal; nas discricionárias, das metas da proposta.
"""

from dataclasses import dataclass

from cmj.transferegov.unificado.conversao import ConversorDaFonte
from cmj.transferegov.unificado.cronograma import OrdemDoNumero
from cmj.transferegov.unificado.textos import TextoLivre


@dataclass(frozen=True)
class ProgramaLido:
    """Value Object: o nome, o código e o objetivo do programa; vazio o que não há."""

    nome: str = ""
    codigo: str = ""
    objetivo: str = ""


@dataclass(frozen=True)
class MetaComPrograma:
    """Value Object: uma meta das discricionárias, para a ordem da TGV-MET-023."""

    chave: str
    numero: str
    registro: dict


class Programa:
    """Template Method: lê o programa no contexto pelo id do registro principal e tira o
    nome, o código e o objetivo dos campos da fonte de referência."""

    fonte = None
    CAMPO_NA_PRINCIPAL = "id_programa"
    NOME = ""
    CODIGO = ""
    OBJETIVO = ""

    def registro(self, conteudo, detalhes, contexto):
        return contexto.programa(
            self.fonte, (conteudo or {}).get(self.CAMPO_NA_PRINCIPAL)
        )

    def ler(self, conteudo, detalhes, contexto):
        registro = self.registro(conteudo, detalhes, contexto)
        if not registro:
            return ProgramaLido()
        c = ConversorDaFonte(registro)
        return ProgramaLido(
            nome=c.texto(self.NOME, 500) if self.NOME else "",
            codigo=c.texto(self.CODIGO, 60) if self.CODIGO else "",
            objetivo=(
                TextoLivre.de(registro.get(self.OBJETIVO)) if self.OBJETIVO else ""
            ),
        )


class ProgramaNulo(Programa):
    """Null Object: a fonte principal sem programa."""

    def ler(self, conteudo, detalhes, contexto):
        return ProgramaLido()


class ProgramaDasDiscricionarias(Programa):
    """O programa da primeira meta que o traga, na ordem das metas (TGV-PRO-021)."""

    FONTE_DAS_METAS = "discricionarias/meta-crono-fisico"
    NOME = "nome_programa"
    CODIGO = "cod_programa"

    def registro(self, conteudo, detalhes, contexto):
        metas = OrdemDoNumero.ordenar(
            MetaComPrograma(str(chave), str(registro.get("nr_meta") or ""), registro)
            for fonte, chave, registro in detalhes
            if fonte == self.FONTE_DAS_METAS and registro
        )
        for meta in metas:
            if meta.registro.get(self.NOME) or meta.registro.get(self.CODIGO):
                return meta.registro
        return None


class ProgramaDasParcerias(Programa):
    fonte = "parcerias/programa"
    NOME = "nm_programa"
    CODIGO = "cd_programa"
    OBJETIVO = "ds_objetivo"


class ProgramaDoFundoAFundo(Programa):
    fonte = "fundoafundo/programas"
    NOME = "nome_programa"
    CODIGO = "codigo_programa"
    OBJETIVO = "objetivo_programa"


class ProgramaDasEspeciais(Programa):
    """O programa das especiais não tem nome: fica a programação orçamentária do plano."""

    fonte = "especiais/programas-especiais"
    CODIGO = "codigo_programa"


class ProgramaDoTed(Programa):
    fonte = "ted/programas"
    NOME = "tx_nome_programa"
    CODIGO = "tx_codigo_programa"
    OBJETIVO = "tx_objetivo_programa"
