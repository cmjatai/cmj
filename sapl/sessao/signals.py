import logging

from django.conf import settings
from django.core.cache import cache
from django.core.cache.utils import make_template_fragment_key
from django.db.models.signals import post_delete, post_save
from django.dispatch.dispatcher import receiver

from sapl.sessao import tasks
from sapl.sessao.models import RegistroVotacao, SessaoPlenaria
from sapl.sessao.services.s_selo_votacao import SeloDeVotacao

logger = logging.getLogger(__name__)


@receiver(
    post_save, sender=RegistroVotacao, dispatch_uid="signal_sessao_registrovotacao"
)
def signal_sessao_registrovotacao(sender, instance, **kwargs):
    if not settings.DEBUG or (
        settings.DEBUG and settings.FOLDER_DEBUG_CONTAINER == settings.PROJECT_DIR
    ):
        # SESSAO-SELO-001: o selo espera 10 minutos pelo operador
        SeloDeVotacao.from_settings().acionar(instance.pk)
    else:
        tasks.task_add_selo_votacao_function(
            [
                instance.pk,
            ]
        )


@receiver([post_save, post_delete], sender=SessaoPlenaria)
def signal_sessao_sessaoplenaria(sender, **kwargs):
    keys = [
        make_template_fragment_key("portalcmj_tc_pagina_inicial_parte1"),
        "portalcmj_c_sessoes_quinzena",
    ]
    for key in keys:
        cache.delete(key)
