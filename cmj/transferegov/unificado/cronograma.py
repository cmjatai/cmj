"""Metas e etapas entre os detalhes de uma captura principal
(docs/specs/transferegov/metas.md, TGV-MET-020 a 023).

O mapeamento de cada fonte está na tabela "Campos da meta e da etapa" da spec. Os detalhes
chegam numa lista só, com os detalhes dos detalhes, em tuplas ``(fonte, chave, conteúdo)``.
"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from cmj.transferegov.unificado.conversao import ConversorDaFonte


@dataclass(frozen=True)
class EtapaNormalizada:
    """Value Object: uma etapa, com os campos da etapa da transferência."""

    chave: str
    numero: str = ""
    descricao: str = ""
    inicio: date = None
    fim: date = None
    valor: Decimal = None


@dataclass(frozen=True)
class MetaNormalizada:
    """Value Object: uma meta e as etapas dela, na ordem da TGV-MET-023."""

    chave: str
    numero: str = ""
    descricao: str = ""
    inicio: date = None
    fim: date = None
    valor: Decimal = None
    etapas: tuple = ()


class OrdemDoNumero:
    """Strategy: a ordem pelo número da fonte, comparado como número quando é número e
    como texto quando não é, com desempate pela chave (TGV-MET-023)."""

    @classmethod
    def de(cls, item):
        numero = str(item.numero or "").strip()
        chave = str(item.chave)
        desempate = (len(chave), chave)
        if numero.isascii() and numero.isdigit():
            return (0, int(numero), "", desempate)
        return (1, 0, numero, desempate)

    @classmethod
    def ordenar(cls, itens):
        return tuple(item for _, item in sorted((cls.de(i), i) for i in itens))


class Cronograma:
    """Template Method: separa as metas e as etapas da fonte entre os detalhes, liga cada
    etapa à meta pelo campo da meta na etapa e ordena; ``meta`` e ``etapa`` tiram os
    campos de cada fonte. A etapa e a meta só têm período com as duas datas
    (TGV-MET-022)."""

    fonte_das_metas = None
    fonte_das_etapas = None
    campo_da_meta_na_etapa = None
    ordem = OrdemDoNumero

    def metas(self, detalhes):
        etapas_por_meta = defaultdict(list)
        brutas = []
        for fonte, chave, conteudo in detalhes:
            if fonte == self.fonte_das_metas:
                brutas.append((str(chave), conteudo or {}))
            elif self.fonte_das_etapas and fonte == self.fonte_das_etapas:
                meta = (conteudo or {}).get(self.campo_da_meta_na_etapa)
                etapas_por_meta[str(meta)].append((str(chave), conteudo or {}))
        metas = [
            MetaNormalizada(
                chave=chave,
                etapas=self.etapas(conteudo, etapas_por_meta.get(chave, ())),
                **self.meta(ConversorDaFonte(conteudo)),
            )
            for chave, conteudo in brutas
        ]
        return self.ordem.ordenar(metas)

    def etapas(self, conteudo_da_meta, brutas):
        return self.ordem.ordenar(
            EtapaNormalizada(chave=chave, **self.etapa(ConversorDaFonte(conteudo)))
            for chave, conteudo in brutas
        )

    def meta(self, c):
        raise NotImplementedError

    def etapa(self, c):
        raise NotImplementedError

    @classmethod
    def periodo(cls, c, campo_do_inicio, campo_do_fim):
        inicio = c.data(campo_do_inicio)
        fim = c.data(campo_do_fim)
        return (inicio, fim) if inicio and fim else (None, None)

    @classmethod
    def produto(cls, c, unitario, quantidade):
        """O valor unitário vezes a quantidade, ou só o unitário sem quantidade."""
        valor = c.decimal(unitario)
        vezes = c.decimal(quantidade)
        if valor is None or vezes is None:
            return valor
        return (valor * vezes).quantize(ConversorDaFonte.CENTAVOS)

    @classmethod
    def campos(cls, numero, descricao, periodo, valor):
        inicio, fim = periodo
        return {
            "numero": numero,
            "descricao": descricao,
            "inicio": inicio,
            "fim": fim,
            "valor": valor,
        }


class CronogramaNulo(Cronograma):
    """Null Object: a fonte principal sem metas, como a de canceladas."""

    def metas(self, detalhes):
        return ()


class CronogramaDasDiscricionarias(Cronograma):
    fonte_das_metas = "discricionarias/meta-crono-fisico"
    fonte_das_etapas = "discricionarias/etapa-crono-fisico"
    campo_da_meta_na_etapa = "id_meta"

    def meta(self, c):
        return self.campos(
            c.texto("nr_meta", 60),
            c.texto("desc_meta", 20000),
            self.periodo(c, "data_inicio_meta", "data_fim_meta"),
            c.decimal("vl_meta"),
        )

    def etapa(self, c):
        return self.campos(
            c.texto("nr_etapa", 60),
            c.texto("desc_etapa", 20000),
            self.periodo(c, "data_inicio_etapa", "data_fim_etapa"),
            c.decimal("vl_etapa"),
        )


class CronogramaDasParcerias(Cronograma):
    """As etapas vêm dentro da meta (``etapas_proposta``). A etapa só com meses
    relativos fica sem período (D5)."""

    fonte_das_metas = "parcerias/meta-proposta"

    def etapas(self, conteudo_da_meta, brutas):
        aninhadas = conteudo_da_meta.get("etapas_proposta")
        if not isinstance(aninhadas, list):
            return ()
        return self.ordem.ordenar(
            EtapaNormalizada(
                chave=str(etapa.get("id_etapa_proposta")),
                **self.etapa(ConversorDaFonte(etapa)),
            )
            for etapa in aninhadas
            if isinstance(etapa, dict)
        )

    def meta(self, c):
        return self.campos(
            c.texto("cd_meta", 60), c.texto("nm_meta", 20000), (None, None), None
        )

    def etapa(self, c):
        return self.campos(
            c.texto("cd_etapa", 60),
            c.texto("nm_etapa", 20000),
            self.periodo(c, "dt_inicio", "dt_fim"),
            None,
        )


class CronogramaDoFundoAFundo(Cronograma):
    fonte_das_metas = "fundoafundo/planos-acao-metas"
    fonte_das_etapas = "fundoafundo/planos-acao-metas-acoes"
    campo_da_meta_na_etapa = "id_meta_plano_acao"

    def meta(self, c):
        return self.campos(
            c.texto("numero_meta_plano_acao", 60),
            c.texto("nome_meta_plano_acao", 20000),
            (None, None),
            c.decimal("valor_meta_plano_acao"),
        )

    def etapa(self, c):
        return self.campos(
            c.texto("numero_acao_meta_plano_acao", 60),
            c.texto("nome_acao_meta_plano_acao", 20000),
            (None, None),
            c.decimal("valor_acao_meta_plano_acao"),
        )


class CronogramaDasEspeciais(Cronograma):
    """As metas dos executores do plano de ação, sem etapas. O valor é a soma das
    fontes de recurso da meta."""

    fonte_das_metas = "especiais/meta-especiais"
    VALORES = (
        "vl_custeio_emenda_especial_meta",
        "vl_investimento_emenda_especial_meta",
        "vl_custeio_recursos_proprios_meta",
        "vl_investimento_recursos_proprios_meta",
        "vl_custeio_rendimento_meta",
        "vl_investimento_rendimento_meta",
        "vl_custeio_doacao_meta",
        "vl_investimento_doacao_meta",
    )

    def meta(self, c):
        return self.campos(
            c.texto("sequencial_meta", 60),
            c.texto("desc_meta", 20000) or c.texto("nome_meta", 20000),
            (None, None),
            c.decimal(*self.VALORES),
        )


class CronogramaDoTed(Cronograma):
    fonte_das_metas = "ted/planos-acao-metas"
    fonte_das_etapas = "ted/planos-acao-metas-etapas"
    campo_da_meta_na_etapa = "id_meta"

    def meta(self, c):
        return self.campos(
            c.texto("nr_numero_meta", 60),
            c.texto("tx_nome_meta", 20000),
            self.periodo(c, "dt_inicio_vigencia_meta", "dt_fim_vigencia_meta"),
            self.produto(c, "vl_valor_unitario_meta", "nr_quantidade_meta"),
        )

    def etapa(self, c):
        return self.campos(
            c.texto("nr_numero_etapa", 60),
            c.texto("tx_nome_etapa", 20000),
            self.periodo(c, "dt_inicio_vigencia_etapa", "dt_fim_vigencia_etapa"),
            self.produto(c, "vl_valor_unitario_etapa", "nr_quantidade_etapa"),
        )


class RegistroDeCronogramas:
    """Registry: o cronograma de cada fonte principal; a que não tem, o nulo."""

    def __init__(self, cronogramas, nulo=None):
        self.cronogramas = dict(cronogramas)
        self.nulo = nulo or CronogramaNulo()

    @classmethod
    def padrao(cls):
        return cls(
            {
                "discricionarias/propostas": CronogramaDasDiscricionarias(),
                "parcerias/proposta": CronogramaDasParcerias(),
                "fundoafundo/planos-acao": CronogramaDoFundoAFundo(),
                "especiais/planos-acao-especiais": CronogramaDasEspeciais(),
                "ted/planos-acao": CronogramaDoTed(),
            }
        )

    def do(self, fonte):
        return self.cronogramas.get(fonte, self.nulo)
