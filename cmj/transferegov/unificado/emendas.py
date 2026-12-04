"""Emendas parlamentares de uma transferência
(docs/specs/transferegov/emendas.md, TGV-EME-020 a 025).

O mapeamento de cada fonte está na tabela "Campos da emenda" da spec. As emendas saem do
conteúdo da captura principal (especiais) ou dos detalhes dela (discricionárias e parcerias),
que chegam numa lista só, com os detalhes dos detalhes, em tuplas ``(fonte, chave,
conteúdo)``.
"""

from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal

from cmj.transferegov.coleta.alcance import TextoNormalizado
from cmj.transferegov.models import EmendaDaTransferencia
from cmj.transferegov.unificado.conversao import ConversorDaFonte

Tipo = EmendaDaTransferencia.Tipo


@dataclass(frozen=True)
class EmendaNormalizada:
    """Value Object: uma emenda, com os campos da emenda da transferência."""

    chave: str
    numero: str = ""
    ano: int = None
    parlamentar: str = ""
    tipo: str = ""
    tipo_na_fonte: str = ""
    impositiva: bool = None
    valor: Decimal = None
    apoiadores: tuple = ()

    @property
    def chave_do_parlamentar(self):
        """O nome sem acento, em maiúsculas e com os espaços simples (TGV-EME-023)."""
        return TextoNormalizado.de(self.parlamentar)


class MapaDoTipoDeEmenda:
    """Registry: leva o texto do tipo na fonte ao tipo normalizado, comparado sem acento
    e sem maiúsculas; o que não está no mapa é "outro", e sem texto fica vazio
    (TGV-EME-022, D5)."""

    PADRAO = {
        "INDIVIDUAL": Tipo.INDIVIDUAL,
        "BANCADA": Tipo.BANCADA,
        "COMISSAO": Tipo.COMISSAO,
        "RELATOR GERAL": Tipo.RELATOR,
        "RELATOR": Tipo.RELATOR,
    }

    def __init__(self, mapa):
        self.mapa = {TextoNormalizado.de(texto): tipo for texto, tipo in mapa.items()}

    @classmethod
    def padrao(cls):
        return cls(cls.PADRAO)

    def normalizar(self, texto):
        if not str(texto or "").strip():
            return ""
        return self.mapa.get(TextoNormalizado.de(texto), Tipo.OUTRO)


class OrdemDasEmendas:
    """Strategy: a maior emenda antes, as sem valor no fim, com desempate pelo número e
    pela chave (TGV-EME-024)."""

    @classmethod
    def de(cls, emenda):
        sem_valor = emenda.valor is None
        valor = -(emenda.valor or Decimal(0))
        return (sem_valor, valor, emenda.numero, len(emenda.chave), emenda.chave)

    @classmethod
    def ordenar(cls, emendas):
        return tuple(emenda for _, emenda in sorted((cls.de(e), e) for e in emendas))


class Emendas:
    """Template Method: as emendas de uma captura principal, em ordem; ``ler`` é de cada
    módulo. ``fontes`` diz as fontes de detalhe que mudam o parlamentar e a emenda da
    transferência (TGV-EME-026)."""

    fontes = ()
    ordem = OrdemDasEmendas

    def __init__(self, mapa_do_tipo=None):
        self.mapa_do_tipo = mapa_do_tipo or MapaDoTipoDeEmenda.padrao()

    def emendas(self, conteudo, detalhes):
        return self.ordem.ordenar(self.ler(conteudo or {}, list(detalhes)))

    def ler(self, conteudo, detalhes):
        raise NotImplementedError

    def tipo(self, texto):
        return {"tipo": self.mapa_do_tipo.normalizar(texto), "tipo_na_fonte": texto}


class EmendasNulas(Emendas):
    """Null Object: a fonte principal sem emendas."""

    def ler(self, conteudo, detalhes):
        return ()


class EmendasDasDiscricionarias(Emendas):
    fonte = "discricionarias/emenda"
    fontes = (fonte,)
    IMPOSITIVA = {"SIM": True, "NAO": False}

    def ler(self, conteudo, detalhes):
        emendas = []
        for fonte, chave, registro in detalhes:
            if fonte != self.fonte:
                continue
            c = ConversorDaFonte(registro)
            emendas.append(
                EmendaNormalizada(
                    chave=str(chave),
                    numero=c.texto("nr_emenda", 60),
                    ano=c.ano("ano_emenda"),
                    parlamentar=c.texto("nome_parlamentar", 200),
                    impositiva=self.IMPOSITIVA.get(
                        TextoNormalizado.de(registro.get("ind_impositivo"))
                    ),
                    valor=c.decimal("valor_repasse_emenda"),
                    **self.tipo(c.texto("tipo_parlamentar", 60)),
                )
            )
        return emendas


class EmendasDasParcerias(Emendas):
    """A distribuição de recursos da proposta, com os apoiadores das indicações do
    beneficiário da emenda. O ano é o do começo do número (``2025.4399.0004``)."""

    fonte = "parcerias/distribuicao-recurso-proposta"
    fonte_das_indicacoes = "parcerias/indicacao-beneficiario-emenda-parlamentar"
    fontes = (fonte,)
    CAMPO_DO_BENEFICIARIO = "id_beneficiario_emenda_parlamentar"

    def apoiadores(self, detalhes):
        por_beneficiario = defaultdict(list)
        for fonte, chave, registro in sorted(detalhes, key=OrdemDasChaves.de):
            if fonte == self.fonte_das_indicacoes:
                nome = ConversorDaFonte(registro).texto("nm_apoiador", 200)
                beneficiario = str(registro.get(self.CAMPO_DO_BENEFICIARIO))
                if nome and nome not in por_beneficiario[beneficiario]:
                    por_beneficiario[beneficiario].append(nome)
        return por_beneficiario

    @classmethod
    def ano_do_numero(cls, numero):
        inicio = numero[:4]
        if inicio.isascii() and inicio.isdigit() and 1900 <= int(inicio) <= 2100:
            return int(inicio)
        return None

    def ler(self, conteudo, detalhes):
        apoiadores = self.apoiadores(detalhes)
        emendas = []
        for fonte, chave, registro in detalhes:
            if fonte != self.fonte:
                continue
            c = ConversorDaFonte(registro)
            numero = c.texto("nr_emenda_proposta", 60)
            emendas.append(
                EmendaNormalizada(
                    chave=str(chave),
                    numero=numero,
                    ano=self.ano_do_numero(numero),
                    parlamentar=c.texto("nm_parlamentar_proposta", 200),
                    valor=c.decimal("valor_emenda"),
                    apoiadores=tuple(
                        apoiadores.get(
                            str(registro.get(self.CAMPO_DO_BENEFICIARIO)), ()
                        )
                    ),
                    **self.tipo(c.texto("in_tipo_emenda_parlamentar_proposta", 60)),
                )
            )
        return emendas


class EmendasDasEspeciais(Emendas):
    """A emenda vem do próprio plano de ação, com o valor do plano (TGV-EME-021)."""

    def ler(self, conteudo, detalhes):
        c = ConversorDaFonte(conteudo)
        parlamentar = c.texto("nome_parlamentar_emenda_plano_acao", 200)
        numero = c.texto("numero_emenda_parlamentar_plano_acao", 60)
        if not parlamentar and not numero:
            return ()
        return (
            EmendaNormalizada(
                chave=numero or "1",
                numero=numero,
                ano=c.ano("ano_emenda_parlamentar_plano_acao"),
                parlamentar=parlamentar,
                valor=c.decimal(
                    "valor_custeio_plano_acao", "valor_investimento_plano_acao"
                ),
            ),
        )


class OrdemDasChaves:
    """Strategy: os detalhes em ordem de fonte e de chave numérica, para que os
    apoiadores saiam sempre na mesma ordem."""

    @classmethod
    def de(cls, detalhe):
        fonte, chave, _ = detalhe
        texto = str(chave)
        return (fonte, len(texto), texto)


class RegistroDeEmendas:
    """Registry: as emendas de cada fonte principal; a que não tem, as nulas."""

    def __init__(self, emendas, nulas=None):
        self.emendas = dict(emendas)
        self.nulas = nulas or EmendasNulas()

    @classmethod
    def padrao(cls):
        return cls(
            {
                "discricionarias/propostas": EmendasDasDiscricionarias(),
                "parcerias/proposta": EmendasDasParcerias(),
                "especiais/planos-acao-especiais": EmendasDasEspeciais(),
            }
        )

    def do(self, fonte):
        return self.emendas.get(fonte, self.nulas)
