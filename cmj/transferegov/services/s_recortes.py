"""Recortes da seleção do explorador e da sala de situação
(docs/specs/transferegov/sala-de-situacao.md, TGV-SAL-004 e 008).

Um recorte é o que um indicador ou um alerta conta: as aprovadas, as ativas, o "valor em
jogo", as com emenda e os prazos do classificador. Ele entra no endereço como um filtro de
lista fechada e restringe a base antes dos outros filtros, das facetas e dos totais. Os de
prazo usam o próprio classificador, numa passada só sobre a seleção, para que o número do
alerta e o da carteira sejam o mesmo.
"""

from dataclasses import dataclass

from django.db.models import Exists, OuterRef, Q

from cmj.transferegov.models import EmendaDaTransferencia
from cmj.transferegov.services.s_paineis import GruposDeSituacao


@dataclass(frozen=True)
class Recorte:
    """Value Object: a chave do recorte no endereço e o rótulo da ficha."""

    chave: str
    rotulo: str
    # o nível do prazo que o define, quando é um recorte de prazo
    nivel: str = ""


class RecortesDaSelecao:
    """Registry e Strategy: os recortes de lista fechada e como cada um restringe a base."""

    APROVADAS = Recorte("aprovadas", "Aprovadas")
    ATIVAS = Recorte("ativas", "Em análise")
    EM_JOGO = Recorte("em_jogo", "Valor em jogo")
    COM_EMENDA = Recorte("com_emenda", "Com emenda")
    VENCIDAS = Recorte("vencidas", "Vigência vencida", "vencida")
    A_VENCER = Recorte("a_vencer", "Vigência a vencer", "a_vencer")
    ANALISE_PARADA = Recorte("analise_parada", "Análise parada", "parada")
    CONTAS_ATRASADAS = Recorte(
        "contas_atrasadas", "Prestação de contas atrasada", "contas_atrasadas"
    )
    TODOS = (
        APROVADAS,
        ATIVAS,
        EM_JOGO,
        COM_EMENDA,
        VENCIDAS,
        A_VENCER,
        ANALISE_PARADA,
        CONTAS_ATRASADAS,
    )
    # os campos que o classificador de prazo lê
    CAMPOS_DO_PRAZO = (
        "pk",
        "situacao",
        "data_envio",
        "vigencia_fim",
        "prazo_prestacao_contas",
    )

    def __init__(self, classificador, grupos=GruposDeSituacao):
        self.classificador = classificador
        self.grupos = grupos

    @classmethod
    def chaves(cls):
        return tuple(recorte.chave for recorte in cls.TODOS)

    @classmethod
    def do(cls, chave):
        return next((recorte for recorte in cls.TODOS if recorte.chave == chave), None)

    def aprovadas(self):
        return Q(situacao__in=self.grupos.situacoes_de(self.grupos.APROVADOS))

    def ativas(self):
        return Q(situacao__in=self.grupos.situacoes_de(("em_analise",)))

    def em_jogo(self, hoje):
        """As ativas e as aprovadas ainda vigentes (TGV-SAL-004, D4)."""
        vigente = Q(vigencia_fim__isnull=True) | Q(vigencia_fim__gte=hoje)
        return self.ativas() | (self.aprovadas() & vigente)

    @classmethod
    def com_emenda(cls):
        return Q(
            Exists(EmendaDaTransferencia.objects.filter(transferencia=OuterRef("pk")))
        )

    def condicao(self, recorte, hoje):
        """O recorte que é uma condição de banco; ``None`` para os de prazo."""
        condicoes = {
            self.APROVADAS.chave: self.aprovadas,
            self.ATIVAS.chave: self.ativas,
            self.COM_EMENDA.chave: self.com_emenda,
        }
        if recorte.chave == self.EM_JOGO.chave:
            return self.em_jogo(hoje)
        fabrica = condicoes.get(recorte.chave)
        return fabrica() if fabrica else None

    def niveis(self, queryset, hoje):
        """O nível do prazo de cada transferência, numa consulta só."""
        return {
            transferencia.pk: self.classificador.classificar(transferencia, hoje).nivel
            for transferencia in queryset.only(*self.CAMPOS_DO_PRAZO[1:])
        }

    def aplicar(self, queryset, chave, hoje):
        recorte = self.do(chave)
        if recorte is None:
            return queryset
        condicao = self.condicao(recorte, hoje)
        if condicao is not None:
            return queryset.filter(condicao)
        niveis = self.niveis(queryset, hoje)
        return queryset.filter(
            pk__in=[pk for pk, nivel in niveis.items() if nivel == recorte.nivel]
        )
