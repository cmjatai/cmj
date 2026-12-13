"""Serviço do desenho da zona (docs/specs/zoneamento/dados.md, ZON-DAD-007 e 026).

Este módulo não importa model: os models o importam para declarar o serviço.
"""

from django.db import transaction
from django.utils import timezone

from cmj.zoneamento.services.s_registros import ServicoDeRegistroDoZoneamento


class ServicoDoDesenho(ServicoDeRegistroDoZoneamento):
    """Publica um desenho e diz se o texto da lei mudou depois dele."""

    def publicado(self, zona):
        return zona.desenhos.filter(situacao=self.model.Situacao.PUBLICADO).first()

    def publicar(self, desenho):
        """Grava o desenho como publicado e o anterior como substituído, na mesma
        transação."""
        situacao = self.model.Situacao
        with transaction.atomic():
            # trava a zona: duas publicações ao mesmo tempo saem uma depois da outra
            type(desenho.zona).objects.select_for_update().get(pk=desenho.zona_id)
            desenho.zona.desenhos.filter(situacao=situacao.PUBLICADO).exclude(
                pk=desenho.pk
            ).update(situacao=situacao.SUBSTITUIDO)
            desenho.situacao = situacao.PUBLICADO
            desenho.publicado_em = timezone.now()
            desenho.save()
        return desenho

    def retirar(self, desenho):
        """Tira o desenho do mapa sem pôr outro no lugar (ZON-ATU-048)."""
        desenho.situacao = self.model.Situacao.SUBSTITUIDO
        desenho.save(update_fields=["situacao", "modificado_em"])
        return desenho

    @classmethod
    def desatualizado(cls, desenho, texto):
        """O texto vigente já não é o do desenho (ZON-DAD-026)."""
        return desenho.impressao_digital != texto.impressao_digital
