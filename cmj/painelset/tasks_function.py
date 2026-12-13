# logger = logging.getLogger(__name__)
from celery.utils.log import get_task_logger
from django.db.models import F

from cmj.painelset.models import VisaoDePainel
from cmj.painelset.services.s_ativacao import ContextoDaVisao, InterpretadorDeAtivacao

logger = get_task_logger(__name__)


def task_refresh_states_from_visaodepainel_function(*args, **kwargs):
    """avaliar visao de painel com base nas chains do campo config de cada visao de painel"""
    # todos os eventos não finalizados

    # logger.info("Iniciando atualização dos estados das visões de painel")

    interpretador = InterpretadorDeAtivacao()

    visoes_changed = {"deactivated": [], "activated": []}

    eventos = {}

    for v in (
        VisaoDePainel.objects.filter(
            painel__evento__end_real__isnull=True, painel__auto_select_visoes=True
        )
        .annotate(
            evento_id=F("painel__evento_id"),
            sessao_id=F("painel__sessao_id"),
        )
        .order_by("painel__evento_id", "painel__id", "position")
    ):
        painel_id = v.painel_id
        evento_id = v.evento_id

        if evento_id not in eventos:
            eventos[evento_id] = {painel_id: []}
        elif painel_id not in eventos[evento_id]:
            eventos[evento_id][painel_id] = []

        eventos[evento_id][painel_id].append(v)

    for evento_id, paineis in eventos.items():
        # logger.info(f"Avaliando visões de painel para evento {evento_id}")
        for painel_id, visoes in paineis.items():
            # logger.info(f"Avaliando visões de painel para painel {painel_id}")

            visao_ja_ativada = False

            for visao in visoes:
                # logger.info(f"Avaliando visão de painel {visao.id}")
                if visao_ja_ativada:
                    visoes_changed["deactivated"].append(visao)
                    continue

                # print( '------------------------------------------------')
                # print(visao.name)

                regra = interpretador.ler(visao.config)
                if regra.vazia:
                    continue

                contexto = ContextoDaVisao(
                    evento_id=evento_id,
                    painel_id=painel_id,
                    visao_id=visao.id,
                    sessao_id=visao.sessao_id,
                )
                if interpretador.atendida(regra, contexto):
                    visoes_changed["activated"].append(visao)
                    visao_ja_ativada = True
                else:
                    visoes_changed["deactivated"].append(visao)

            # se nenhuma visao foi ativada, ativar a ultima visao
            if not visao_ja_ativada and visao:
                visoes_changed["activated"].append(visao)

    for visao in visoes_changed["deactivated"]:
        if visao in visoes_changed["activated"]:
            continue
        if visao.active:
            visao.active = False
            visao.save()

    for visao in visoes_changed["activated"]:
        if not visao.active:
            visao.active = True
            visao.save()
