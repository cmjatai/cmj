"""Espera do selo de votação (docs/specs/sessao/selo-votacao.md).

O selo é gravado no PDF da matéria e não sai depois. Por isso ele espera o operador:
cada registro de votação agenda o selo para 10 minutos depois, e um registro mais novo
da mesma matéria na sessão assume o selo, com o prazo contado de novo. A decisão é
tomada com o que está no banco quando a task roda, sem estado guardado fora dele. A
gravação do selo de uma matéria roda uma de cada vez, sob uma trava do banco.
"""

import math
from dataclasses import dataclass, field, replace
from datetime import timedelta

from django.db import connection
from django.utils import timezone


@dataclass(frozen=True)
class PlanoDoSelo:
    """Value Object: o que a task faz com cada registro de votação recebido.

    ``reagendados`` traz pares ``(registro_id, segundos)``; ``materias``, pares
    ``(registro_id, materia_id)`` dos prontos; ``aguardando_trava``, os prontos cuja
    matéria estava com o selo em gravação por outra task.
    """

    prontos: tuple = ()
    reagendados: tuple = ()
    descartados: tuple = ()
    materias: tuple = field(default=(), compare=False)
    aguardando_trava: tuple = ()

    def prontos_por_materia(self):
        materia_de = dict(self.materias)
        grupos = {}
        for registro_id in self.prontos:
            grupos.setdefault(materia_de.get(registro_id), []).append(registro_id)
        return grupos.items()


class EsperaDoSelo:
    """Specification: quando o selo de um registro de votação pode ser aplicado.

    - registro apagado não recebe selo (SESSAO-SELO-003);
    - registro do expediente não recebe selo (SESSAO-SELO-009);
    - registro substituído por outro mais novo da mesma matéria, na ordem do dia da
      mesma sessão e ainda dentro da espera, fica com o selo do mais novo
      (SESSAO-SELO-002);
    - registro que ainda não completou a espera é reagendado para o fim dela, uma vez
      só: a task reagendada aplica o selo (SESSAO-SELO-004 e SESSAO-SELO-021).
    """

    ESPERA = timedelta(minutes=10)

    def __init__(self, registros, espera, relogio):
        self.registros = registros
        self.espera = espera
        self.relogio = relogio

    @classmethod
    def from_settings(cls):
        from sapl.sessao.models import RegistroVotacao

        return cls(RegistroVotacao.objects, cls.ESPERA, timezone.now)

    def planejar(self, ids, reagendada=False):
        agora = self.relogio()
        encontrados = {
            registro.id: registro
            for registro in self.registros.filter(id__in=ids).select_related("ordem")
        }
        prontos, reagendados, descartados = [], [], []
        for registro_id in ids:
            registro = encontrados.get(registro_id)
            if (
                registro is None
                or registro.ordem_id is None
                or self._substituido(registro, agora)
            ):
                descartados.append(registro_id)
                continue
            restante = self._segundos_restantes(registro, agora)
            if restante > 0 and not reagendada:
                reagendados.append((registro_id, restante))
                continue
            prontos.append(registro_id)
        materias = tuple((i, encontrados[i].materia_id) for i in prontos)
        return PlanoDoSelo(
            tuple(prontos), tuple(reagendados), tuple(descartados), materias
        )

    def _segundos_restantes(self, registro, agora):
        if registro.data_hora is None:
            return 0
        fim = registro.data_hora + self.espera
        return max(0, math.ceil((fim - agora).total_seconds()))

    def _substituido(self, registro, agora):
        return self.registros.filter(
            materia_id=registro.materia_id,
            id__gt=registro.id,
            data_hora__gt=agora - self.espera,
            ordem__sessao_plenaria_id=registro.ordem.sessao_plenaria_id,
        ).exists()


class TravaDoSelo:
    """Guarda de recurso sobre a trava consultiva do PostgreSQL, de sessão, por matéria.

    O plugin grava o selo no próprio arquivo do PDF: duas gravações da mesma matéria ao
    mesmo tempo se atropelariam (SESSAO-SELO-010). A trava não espera: quem não a obtém
    tenta de novo mais tarde. O banco a solta se o processo morrer. Só inteiros do
    sistema entram na consulta.
    """

    CLASSE = 7018

    def __init__(self, materia_id, conexao=None):
        self._materia_id = int(materia_id)
        self._conexao = conexao or connection
        self.obtida = False

    def __enter__(self):
        with self._conexao.cursor() as cursor:
            cursor.execute(
                "SELECT pg_try_advisory_lock(%s, %s)", [self.CLASSE, self._materia_id]
            )
            self.obtida = bool(cursor.fetchone()[0])
        return self.obtida

    def __exit__(self, *erro):
        if self.obtida:
            with self._conexao.cursor() as cursor:
                cursor.execute(
                    "SELECT pg_advisory_unlock(%s, %s)",
                    [self.CLASSE, self._materia_id],
                )
            self.obtida = False
        return False


class AgendaDoSelo:
    """Adapter da task do Celery que aplica o selo de votação."""

    def __init__(self, tarefa, espera):
        self.tarefa = tarefa
        self.espera = espera

    @classmethod
    def from_settings(cls):
        from sapl.sessao import tasks

        return cls(tasks.task_add_selo_votacao, EsperaDoSelo.ESPERA)

    def agendar(self, registro_id, segundos=None, reagendada=False):
        if segundos is None:
            segundos = int(self.espera.total_seconds())
        kwargs = {"reagendada": True} if reagendada else {}
        self.tarefa.apply_async(([registro_id],), kwargs, countdown=segundos)


class SeloDeVotacao:
    """Facade: o signal aciona o selo e a task o executa pelo mesmo serviço.

    ``aplicador`` recebe a lista de ids prontos de uma matéria e grava o selo no PDF;
    ``travas`` monta a trava de uma matéria (``TravaDoSelo``).
    """

    NOVA_TENTATIVA = 30  # segundos, com a matéria travada por outra task

    def __init__(self, espera, agenda, aplicador, travas):
        self.espera = espera
        self.agenda = agenda
        self.aplicador = aplicador
        self.travas = travas

    @classmethod
    def from_settings(cls):
        from sapl.sessao import tasks

        return cls(
            EsperaDoSelo.from_settings(),
            AgendaDoSelo.from_settings(),
            tasks.task_add_selo_votacao_function,
            TravaDoSelo,
        )

    def acionar(self, registro_id):
        self.agenda.agendar(registro_id)

    def executar(self, ids, reagendada=False):
        plano = self.espera.planejar(ids, reagendada)
        for registro_id, segundos in plano.reagendados:
            self.agenda.agendar(registro_id, segundos, reagendada=True)
        aguardando = []
        for materia_id, ids_da_materia in plano.prontos_por_materia():
            with self.travas(materia_id) as obtida:
                if obtida:
                    self.aplicador(ids_da_materia)
                    continue
            for registro_id in ids_da_materia:
                self.agenda.agendar(registro_id, self.NOVA_TENTATIVA, reagendada=True)
            aguardando.extend(ids_da_materia)
        return replace(plano, aguardando_trava=tuple(aguardando))
