"""As sessões da quinzena na capa (docs/specs/cms/capa-sessoes.md).

- ``QuinzenasDoDia`` (Value Object): de uma data, a quinzena atual, a seguinte e a janela
  de leitura.
- ``SessoesDaQuinzena`` (Query Object): os registros do cadastro de sessões que o bloco
  mostra, numa consulta só, com o relógio e o teto recebidos.
- ``SituacaoDaSessao`` (Value Object): o texto da situação, pela pauta e pelos marcadores.
- ``TextoDoPeriodo`` (Value Object): o texto da legislatura ou da sessão legislativa, com a
  marca "(Atual)" pelo dia de hoje da escolha.
- ``SessaoDaCapa`` e ``SessoesProntas`` (Value Objects): o que o parcial recebe.
- ``BlocoDeSessoes`` (Strategy): o bloco "Sessões em Destaque", com o contrato
  ``BlocoDaCapa`` (``s_capa.py``) sem herdar dele, como o de Acesso Rápido.

O cadastro de sessões é lido a cada pedido, sem cópia e sem o cache do portal atual. Nada
aqui recebe a requisição, lê arquivo ou chama serviço de fora.
"""

import calendar
import re
from dataclasses import dataclass
from datetime import date, timedelta

from django.urls import reverse
from django.utils import timezone

from sapl.sessao.models import SessaoPlenaria, TipoSessaoPlenaria


@dataclass(frozen=True)
class QuinzenasDoDia:
    """A quinzena atual vai do dia 1 ao 15 ou do dia 16 ao fim do mês; só quando hoje
    está entre 1 e 15 de dezembro ela vai até o dia 31. A seguinte nunca é estendida. A
    janela vai do início da atual ao fim da seguinte, com no máximo 31 dias
    (CMS-CSE-001 e 007)."""

    hoje: date
    inicio_atual: date
    fim_atual: date
    inicio_seguinte: date
    fim_seguinte: date

    DIVISA = 15
    DEZEMBRO = 12

    @classmethod
    def de(cls, hoje):
        ultimo = hoje.replace(day=calendar.monthrange(hoje.year, hoje.month)[1])
        if hoje.day <= cls.DIVISA:
            return cls(
                hoje=hoje,
                inicio_atual=hoje.replace(day=1),
                fim_atual=(
                    ultimo
                    if hoje.month == cls.DEZEMBRO
                    else hoje.replace(day=cls.DIVISA)
                ),
                inicio_seguinte=hoje.replace(day=cls.DIVISA + 1),
                fim_seguinte=ultimo,
            )
        seguinte = ultimo + timedelta(days=1)
        return cls(
            hoje=hoje,
            inicio_atual=hoje.replace(day=cls.DIVISA + 1),
            fim_atual=ultimo,
            inicio_seguinte=seguinte,
            fim_seguinte=seguinte.replace(day=cls.DIVISA),
        )

    @property
    def janela(self):
        return (self.inicio_atual, self.fim_seguinte)

    def na_atual(self, dia):
        return self.inicio_atual <= dia <= self.fim_atual


class SessoesDaQuinzena:
    """Os registros de qualquer tipo do cadastro de sessões que o bloco mostra.

    Uma consulta só, sobre a janela das duas quinzenas, já na ordem do banco: data de
    abertura, hora como texto e id, do mais novo ao mais antigo. A consulta traz junto o
    tipo, a comissão, a legislatura e a sessão legislativa, só com os campos que o bloco
    usa (CMS-CSE-005, 007, 041 e 045). A escolha é feita pela posição na lista, sem
    comparar horas: a última sessão da quinzena atual é o primeiro registro do tipo geral
    "Sessão" dela na lista, e os registros que sobram são os que vêm antes dele e antes
    do início da quinzena seguinte (CMS-CSE-002 a 004)."""

    TETO = 12
    RELACOES = ("tipo", "comissao", "legislatura", "sessao_legislativa")
    CAMPOS = (
        "id",
        "numero",
        "data_inicio",
        "hora_inicio",
        "pauta_publicada",
        "iniciada",
        "finalizada",
        "tipo__nome",
        "tipo__tipogeral",
        "tipo__tipo_numeracao",
        "comissao__nome",
        "legislatura__numero",
        "legislatura__data_inicio",
        "legislatura__data_fim",
        "sessao_legislativa__numero",
        "sessao_legislativa__data_inicio",
        "sessao_legislativa__data_fim",
    )
    ORDEM = ("-data_inicio", "-hora_inicio", "-id")

    def __init__(self, relogio=timezone.now, teto=TETO):
        self.relogio = relogio
        self.teto = teto

    def escolher(self):
        """O dia de hoje usado e os registros escolhidos, do mais novo ao mais antigo."""
        hoje = timezone.localdate(self.relogio())
        quinzenas = QuinzenasDoDia.de(hoje)
        registros = self.lidos(quinzenas)
        return hoje, self.da_janela(quinzenas, registros)[: self.teto]

    def lidos(self, quinzenas):
        return list(
            SessaoPlenaria.objects.filter(data_inicio__range=quinzenas.janela)
            .select_related(*self.RELACOES)
            .only(*self.CAMPOS)
            .order_by(*self.ORDEM)
        )

    def da_janela(self, quinzenas, registros):
        ultima = next(
            (
                posicao
                for posicao, registro in enumerate(registros)
                if registro.tipo.tipogeral == TipoSessaoPlenaria.TIPOGERAL_SESSAO
                and quinzenas.na_atual(registro.data_inicio)
            ),
            None,
        )
        if ultima is None:
            fim_ajustado = quinzenas.fim_atual
        else:
            fim_ajustado = registros[ultima].data_inicio
        if quinzenas.hoje <= fim_ajustado:
            return [
                registro
                for registro in registros
                if quinzenas.inicio_atual <= registro.data_inicio <= fim_ajustado
            ]
        # passou do fim ajustado: só acontece com sessão na quinzena atual
        sobras = [
            registro.data_inicio
            for registro in registros[:ultima]
            if registro.data_inicio < quinzenas.inicio_seguinte
        ]
        inicio = min(sobras, default=quinzenas.inicio_seguinte)
        return [
            registro
            for registro in registros
            if inicio <= registro.data_inicio <= quinzenas.fim_seguinte
        ]


@dataclass(frozen=True)
class SituacaoDaSessao:
    """Pauta em elaboração; ou pauta publicada e, pelos marcadores, o tipo geral em
    andamento, realizado ou cancelado. O marcador sem valor conta como não marcado
    (CMS-CSE-012)."""

    pauta_publicada: object
    iniciada: object
    finalizada: object
    tipo_geral: str

    EM_ELABORACAO = "Pauta em elaboração"
    PUBLICADA = "Pauta publicada"

    @property
    def textos(self):
        if not self.pauta_publicada:
            return (self.EM_ELABORACAO,)
        iniciada, finalizada = bool(self.iniciada), bool(self.finalizada)
        if iniciada and not finalizada:
            andamento = "em andamento"
        elif iniciada:
            andamento = "realizada"
        elif finalizada:
            andamento = "cancelada"
        else:
            return (self.PUBLICADA,)
        return (self.PUBLICADA, f"{self.tipo_geral} {andamento}")


@dataclass(frozen=True)
class TextoDoPeriodo:
    """O texto do cadastro, como "21ª (2025 - 2028) (Atual)", com a marca pelo dia de hoje
    da escolha, e não pelo relógio do processo (CMS-CSE-011, D7)."""

    numero: int
    inicio: date
    fim: date
    sinal: str
    hoje: date

    LEGISLATURA = "ª"
    SESSAO_LEGISLATIVA = "º"

    @classmethod
    def da_legislatura(cls, legislatura, hoje):
        return cls(
            legislatura.numero,
            legislatura.data_inicio,
            legislatura.data_fim,
            cls.LEGISLATURA,
            hoje,
        )

    @classmethod
    def da_sessao_legislativa(cls, sessao_legislativa, hoje):
        return cls(
            sessao_legislativa.numero,
            sessao_legislativa.data_inicio,
            sessao_legislativa.data_fim,
            cls.SESSAO_LEGISLATIVA,
            hoje,
        )

    def __str__(self):
        texto = f"{self.numero}{self.sinal} ({self.inicio.year} - {self.fim.year})"
        if self.inicio <= self.hoje <= self.fim:
            return f"{texto} (Atual)"
        return texto


@dataclass(frozen=True)
class SessaoDaCapa:
    """``momento`` é o valor do atributo ``datetime``: a data e, só quando a hora
    cadastrada está no formato hh:mm válido, a hora. ``hora`` é a hora como foi
    cadastrada, para o texto (CMS-CSE-011)."""

    nome: str
    url: str
    data: date
    hora: str
    momento: str
    tipo: str
    legislatura: str
    sessao_legislativa: str
    situacao: tuple = ()

    HORA_VALIDA = re.compile(r"(?:[01]\d|2[0-3]):[0-5]\d")

    @classmethod
    def momento_de(cls, data, hora):
        if cls.HORA_VALIDA.fullmatch(hora or ""):
            return f"{data.isoformat()}T{hora}"
        return data.isoformat()


@dataclass(frozen=True)
class SessoesProntas:
    """Falso sem registro: o bloco não aparece, nem como espaço vazio (CMS-CSE-006)."""

    titulo: str
    sessoes: tuple = ()

    def __bool__(self):
        return bool(self.sessoes)


class BlocoDeSessoes:
    """O bloco "Sessões em Destaque", entre os destaques principais e o Acesso Rápido
    (CMS-CSE-010). A lista não depende de quem pede (CMS-CSE-008). Todo registro leva ao
    resumo da sessão, pelo nome da rota do sistema legislativo, também o de pauta em
    elaboração (CMS-CSE-011 e 042; D5)."""

    NOME = "sessoes"
    ORDEM = 15
    TITULO = "Sessões em Destaque"
    ROTA_DO_RESUMO = "sapl.sessao:resumo"

    def __init__(self, sessoes=None):
        self.sessoes = sessoes or SessoesDaQuinzena()

    def dados(self, usuario):
        hoje, registros = self.sessoes.escolher()
        return self.prontas(hoje, registros)

    def prontas(self, hoje, registros):
        return SessoesProntas(
            titulo=self.TITULO,
            sessoes=tuple(self.sessao(registro, hoje) for registro in registros),
        )

    def nome(self, registro):
        """O nome curto que o cadastro monta; o que ele não consegue montar, como o de
        uma reunião sem comissão, sai com o número e o nome do tipo (CMS-CSE-014)."""
        try:
            return registro.epigrafe
        except Exception:
            # o erro do cadastro não derruba o bloco: a reserva tem o que identifica
            return f"{registro.numero}ª {registro.tipo.nome}"

    def sessao(self, registro, hoje):
        tipo = registro.tipo
        return SessaoDaCapa(
            nome=self.nome(registro),
            url=reverse(self.ROTA_DO_RESUMO, kwargs={"pk": registro.pk}),
            data=registro.data_inicio,
            hora=registro.hora_inicio,
            momento=SessaoDaCapa.momento_de(registro.data_inicio, registro.hora_inicio),
            tipo=tipo.nome,
            legislatura=str(TextoDoPeriodo.da_legislatura(registro.legislatura, hoje)),
            sessao_legislativa=str(
                TextoDoPeriodo.da_sessao_legislativa(registro.sessao_legislativa, hoje)
            ),
            situacao=SituacaoDaSessao(
                registro.pauta_publicada,
                registro.iniciada,
                registro.finalizada,
                tipo.get_tipogeral_display(),
            ).textos,
        )
