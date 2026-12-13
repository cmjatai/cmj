"""O pedido de publicar e o de desfazer (docs/specs/zoneamento/atualizacao.md, ZON-ATU-042 a
045 e 081). Quem muda o mapa é a tarefa (``importacao/publicacao.py``).

Este módulo não importa model: os models o importam para declarar o serviço.
"""

import hashlib

from django.apps import apps
from django.core.exceptions import ValidationError
from django.db import transaction

from cmj.zoneamento.services.s_fila import FilaDoZoneamento
from cmj.zoneamento.services.s_registros import ServicoDeRegistroDoZoneamento


class ServicoDaPublicacao(ServicoDeRegistroDoZoneamento):
    """Confere o pedido, muda a situação do arquivo e enfileira a tarefa."""

    RECUSA = "As publicações só são gravadas pela tela da revisão."

    def __init__(self, fila=None):
        self.fila = fila or FilaDoZoneamento()

    @property
    def publicacoes(self):
        return apps.get_model("zoneamento", "PublicacaoDoZoneamento")

    @property
    def arquivos(self):
        return apps.get_model("zoneamento", "ArquivoDeZoneamento")

    def ultima(self):
        """A única que pode ser desfeita (D8)."""
        return self.publicacoes.objects.filter(desfeita_em=None).order_by("-pk").first()

    def comparados_depois(self, publicacao):
        """Os desenhos lidos depois da publicação e ainda sem nada no mapa: a comparação deles
        contou com ela, e desfazê-la os obriga a ser lidos de novo (ZON-ATU-045)."""
        servico = self.arquivos.service
        lidos = servico.completos_lidos().exclude(anterior=None).defer("desenho")
        return [
            arquivo
            for arquivo in lidos
            if servico.lido_em(arquivo) > publicacao.publicada_em
            and not servico.publicacao_em_vigor(arquivo)
        ]

    @classmethod
    def aceitas(cls, arquivo):
        return arquivo.mudancas.filter(decisao="aceita", publicacao=None)

    def retrato(self, arquivo):
        """Resume as decisões a publicar: se uma mudar depois que a página foi aberta, o
        retrato é outro (ZON-ATU-043)."""
        resumo = hashlib.sha256()
        linhas = self.aceitas(arquivo).order_by("pk")
        for pk, destino, lei in linhas.values_list("pk", "destino", "lei"):
            resumo.update(f"{pk}:{destino}:{lei}\n".encode())
        return resumo.hexdigest()[:32]

    def pedir(self, usuario, arquivo_id, retrato):
        self.publicacoes.service.exigir(usuario, "add")
        with transaction.atomic():
            arquivo = self.arquivos.objects.select_for_update().get(pk=arquivo_id)
            if not arquivo.service.aceita_decisao(arquivo):
                raise ValidationError(
                    "Este arquivo não está mais em revisão. Recarregue a página."
                )
            if not self.aceitas(arquivo).exists():
                raise ValidationError("Aceite ao menos uma mudança antes de publicar.")
            if retrato != self.retrato(arquivo):
                raise ValidationError(
                    "As decisões mudaram depois que esta página foi aberta. Confira de "
                    "novo antes de publicar."
                )
            s = self.arquivos.Situacao
            arquivo.service.mudar(
                arquivo,
                s.PUBLICANDO,
                (s.EM_REVISAO,),
                mensagem="",
                publicacao_pedida_por=usuario,
            )
            self.fila.publicar(arquivo.pk)
        return arquivo

    def pedir_volta(self, usuario, publicacao_id):
        """Desfaz a publicação pedida, e só ela: se já não for a última, nada muda
        (ZON-ATU-045)."""
        self.publicacoes.service.exigir(usuario, "add")
        s = self.arquivos.Situacao
        with transaction.atomic():
            publicacao = self.publicacoes.objects.select_for_update().get(
                pk=publicacao_id
            )
            arquivo = publicacao.arquivo
            if self.ultima() != publicacao:
                raise ValidationError(
                    "Só a última publicação pode ser desfeita, e esta já não é ela."
                )
            if not arquivo.service.mudar(
                arquivo, s.PUBLICANDO, (s.EM_REVISAO, s.PUBLICADO), mensagem=""
            ):
                raise ValidationError(
                    "O mapa está sendo atualizado agora. Espere terminar."
                )
            self.publicacoes.objects.filter(pk=publicacao.pk).update(
                volta_pedida_por=usuario
            )
            self.fila.desfazer(publicacao.pk, arquivo.pk)
        return publicacao
