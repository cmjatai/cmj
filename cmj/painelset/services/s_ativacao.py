"""Regra de ativação das visões de painel (docs/specs/painelset/ativacao.md).

A chave ``activates`` de ``VisaoDePainel.config`` diz quando a visão entra no ar. As
condições possíveis são as do catálogo, e o mesmo leitor serve à gravação e à avaliação.

- ``FuncaoDeCondicao`` (Strategy): ``exists`` e ``count``.
- ``CondicaoPermitida`` (Value Object) e ``CatalogoDeCondicoes`` (Registry): o que uma
  visão pode perguntar ao banco.
- ``Condicao``, ``Alternativa`` e ``RegraDeAtivacao`` (Specification composta): a regra lida.
- ``ContextoDaVisao`` (Value Object) e ``RepositorioDeCondicoes`` (Repository): os registros
  de uma condição, restritos ao evento, ao painel, à visão e à sessão.
- ``AvisoDeRecusa``: o aviso no log, espaçado.
- ``InterpretadorDeAtivacao`` (Interpreter): lê a configuração e avalia a regra.
- ``ServicoDaVisaoDePainel``: o contrato do serviço do model.

Este módulo não importa model: ``cmj/painelset/models.py`` o importa para declarar o serviço.
"""

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass

from django.apps import apps
from django.core.cache import cache
from django.core.exceptions import ValidationError

from cmj.core.services.s_model import CmjServicoDoModel

logger = logging.getLogger(__name__)


class FuncaoDeCondicao(ABC):
    """O que se pergunta sobre os registros de uma condição."""

    nome = ""
    formato = ""

    @abstractmethod
    def aceita(self, esperado):
        """Se ``esperado`` é um argumento válido da função."""

    @abstractmethod
    def atende(self, registros, esperado):
        """Se os registros respondem o que a condição espera."""


class ExistemRegistros(FuncaoDeCondicao):
    nome = "exists"
    formato = "true ou false"

    def aceita(self, esperado):
        return isinstance(esperado, bool)

    def atende(self, registros, esperado):
        return registros.exists() == esperado


class QuantidadeDeRegistros(FuncaoDeCondicao):
    nome = "count"
    formato = "um número inteiro, a partir de zero"

    def aceita(self, esperado):
        # bool é subclasse de int
        return type(esperado) is int and esperado >= 0

    def atende(self, registros, esperado):
        return registros.count() == esperado


@dataclass(frozen=True)
class CondicaoPermitida:
    """Um campo que as visões podem consultar, com os valores que ele aceita."""

    app_label: str
    model_name: str
    campo: str
    valores: tuple

    @property
    def chave(self):
        return f"{self.app_label}__{self.model_name}__{self.campo}"

    def aceita(self, valor):
        return any(type(valor) is type(v) and valor == v for v in self.valores)


class CatalogoDeCondicoes:
    """As condições e as funções que uma visão pode usar (PSET-ATV-010). Condição nova entra
    aqui, e não só na configuração da visão."""

    LIGADO_OU_DESLIGADO = (True, False)
    # os estados de ``CronometroState``
    ESTADOS_DO_CRONOMETRO = ("stopped", "running", "paused", "finished")

    CONDICOES = (
        CondicaoPermitida(
            "painelset", "evento", "cronometro__state", ESTADOS_DO_CRONOMETRO
        ),
        CondicaoPermitida(
            "painelset", "individuo", "com_a_palavra", LIGADO_OU_DESLIGADO
        ),
        CondicaoPermitida(
            "sessao", "expedientemateria", "discussao_aberta", LIGADO_OU_DESLIGADO
        ),
        CondicaoPermitida(
            "sessao", "expedientemateria", "votacao_aberta", LIGADO_OU_DESLIGADO
        ),
        CondicaoPermitida(
            "sessao", "ordemdia", "discussao_aberta", LIGADO_OU_DESLIGADO
        ),
        CondicaoPermitida("sessao", "ordemdia", "votacao_aberta", LIGADO_OU_DESLIGADO),
        CondicaoPermitida("sessao", "sessaoplenaria", "iniciada", LIGADO_OU_DESLIGADO),
    )
    FUNCOES = (ExistemRegistros(), QuantidadeDeRegistros())

    def __init__(self, condicoes=CONDICOES, funcoes=FUNCOES):
        self.condicoes = {condicao.chave: condicao for condicao in condicoes}
        self.funcoes = {funcao.nome: funcao for funcao in funcoes}

    def condicao(self, chave):
        return self.condicoes.get(chave)

    def funcao(self, nome):
        return self.funcoes.get(nome)


@dataclass(frozen=True)
class ContextoDaVisao:
    """Onde a visão está: as condições só enxergam os registros daqui."""

    evento_id: int | None
    painel_id: int
    visao_id: int
    sessao_id: int | None


class RepositorioDeCondicoes:
    """Única peça que consulta o banco."""

    def registros(self, permitida, valor, contexto):
        model = apps.get_model(permitida.app_label, permitida.model_name)
        return model.objects.filter(
            **{permitida.campo: valor}, **self.do_contexto(model, contexto)
        )

    def do_contexto(self, model, contexto):
        """Toda relação do model com evento, painel, visão ou sessão fica presa ao
        contexto. Painel sem sessão não restringe pela sessão (PSET-ATV-004)."""
        alvos = {
            apps.get_model("painelset", "Evento"): contexto.evento_id,
            apps.get_model("painelset", "Painel"): contexto.painel_id,
            apps.get_model("painelset", "VisaoDePainel"): contexto.visao_id,
        }
        if contexto.sessao_id:
            alvos[apps.get_model("sessao", "SessaoPlenaria")] = contexto.sessao_id
        return {
            relacao.name: alvos[relacao.related_model]
            for relacao in model._meta.get_fields()
            if relacao.is_relation and relacao.related_model in alvos
        }


@dataclass(frozen=True)
class Condicao:
    permitida: CondicaoPermitida
    valor: object
    # pares (função, resposta esperada)
    perguntas: tuple

    def atendida(self, contexto, repositorio):
        registros = repositorio.registros(self.permitida, self.valor, contexto)
        return all(
            funcao.atende(registros, esperado) for funcao, esperado in self.perguntas
        )


@dataclass(frozen=True)
class Alternativa:
    """Condições exigidas em conjunto. Com uma recusa, ou sem condição nenhuma, a
    alternativa nunca é atendida e nada é consultado."""

    condicoes: tuple = ()
    recusas: tuple = ()

    def atendida(self, contexto, repositorio):
        if self.recusas or not self.condicoes:
            return False
        return all(
            condicao.atendida(contexto, repositorio) for condicao in self.condicoes
        )


@dataclass(frozen=True)
class RegraDeAtivacao:
    """Basta uma alternativa atendida."""

    alternativas: tuple = ()

    @property
    def vazia(self):
        return not self.alternativas

    @property
    def recusas(self):
        return [r for alternativa in self.alternativas for r in alternativa.recusas]


class AvisoDeRecusa:
    """A avaliação roda a cada segundo: o aviso de uma visão sai no log no máximo uma vez
    por intervalo."""

    INTERVALO = 600

    def avisar(self, visao_id, recusas):
        if cache.add(f"painelset_ativacao_recusa_{visao_id}", "1", self.INTERVALO):
            logger.warning(
                "Visão de painel %s: condição de ativação não avaliada. %s",
                visao_id,
                recusas[0],
            )


class InterpretadorDeAtivacao:
    TAMANHO_DO_NOME = 100

    def __init__(self, catalogo=None, repositorio=None, aviso=None):
        self.catalogo = catalogo or CatalogoDeCondicoes()
        self.repositorio = repositorio or RepositorioDeCondicoes()
        self.aviso = aviso or AvisoDeRecusa()

    def ler(self, config):
        """A regra da configuração da visão. Nunca levanta erro: o que não é aceito vira
        recusa da alternativa."""
        if not config:
            return RegraDeAtivacao()
        if not isinstance(config, dict):
            return self._recusada("A configuração da visão deve ser um objeto.")
        activates = config.get("activates")
        if not activates:
            return RegraDeAtivacao()
        if not isinstance(activates, list):
            return self._recusada('"activates" deve ser uma lista.')
        return RegraDeAtivacao(tuple(self._alternativa(item) for item in activates))

    def atendida(self, regra, contexto):
        if regra.recusas:
            self.aviso.avisar(contexto.visao_id, regra.recusas)
        return any(
            self._avaliar(alternativa, contexto) for alternativa in regra.alternativas
        )

    def _avaliar(self, alternativa, contexto):
        """O erro numa alternativa não impede a avaliação das outras nem das demais
        visões."""
        try:
            return alternativa.atendida(contexto, self.repositorio)
        except Exception as e:
            logger.error(
                "Erro ao avaliar condição de ativação da visão de painel %s: %s",
                contexto.visao_id,
                e,
            )
            return False

    def _recusada(self, motivo):
        return RegraDeAtivacao((Alternativa(recusas=(motivo,)),))

    def _alternativa(self, item):
        if not isinstance(item, dict) or set(item) != {"activate"}:
            return Alternativa(
                recusas=('Cada item de "activates" deve ter só a chave "activate".',)
            )
        mapa = item["activate"]
        if not mapa:
            return Alternativa()
        if not isinstance(mapa, dict):
            return Alternativa(
                recusas=('"activate" deve ser um objeto com as condições.',)
            )
        condicoes, recusas = [], []
        for chave, dados in mapa.items():
            motivo = self._motivo_da_recusa(chave, dados)
            if motivo:
                recusas.append(motivo)
            else:
                condicoes.append(self._condicao(chave, dados))
        return Alternativa(tuple(condicoes), tuple(recusas))

    def _condicao(self, chave, dados):
        return Condicao(
            permitida=self.catalogo.condicao(chave),
            valor=dados["value"],
            perguntas=tuple(
                (self.catalogo.funcao(nome), esperado)
                for nome, esperado in dados["func_exec"].items()
            ),
        )

    def _motivo_da_recusa(self, chave, dados):
        permitida = self.catalogo.condicao(chave)
        nome = self._nome(chave)
        if permitida is None:
            return f"Condição não permitida: {nome}."
        if not isinstance(dados, dict) or set(dados) != {"value", "func_exec"}:
            return f'{nome}: informe só "value" e "func_exec".'
        if not permitida.aceita(dados["value"]):
            aceitos = ", ".join(self._em_yaml(v) for v in permitida.valores)
            return f'{nome}: "value" deve ser um destes: {aceitos}.'
        funcoes = dados["func_exec"]
        if not isinstance(funcoes, dict) or not funcoes:
            return f'{nome}: "func_exec" deve dizer a função a usar.'
        for nome_da_funcao, esperado in funcoes.items():
            funcao = self.catalogo.funcao(nome_da_funcao)
            if funcao is None:
                return f"{nome}: função não permitida: {self._nome(nome_da_funcao)}."
            if not funcao.aceita(esperado):
                return f'{nome}: "{funcao.nome}" deve ser {funcao.formato}.'
        return ""

    def _nome(self, texto):
        """O que a pessoa digitou, numa linha só e de tamanho limitado."""
        return repr(str(texto)[: self.TAMANHO_DO_NOME])

    def _em_yaml(self, valor):
        return str(valor).lower() if isinstance(valor, bool) else valor


class ServicoDaVisaoDePainel(CmjServicoDoModel):
    """A visão só é gravada com condições do catálogo (PSET-ATV-020)."""

    def __init__(self, interpretador=None):
        self.interpretador = interpretador or InterpretadorDeAtivacao()

    def validar(self, usuario, obj, relacoes, criando):
        recusas = self.interpretador.ler(obj.config).recusas
        if recusas:
            raise ValidationError({"config": recusas})
