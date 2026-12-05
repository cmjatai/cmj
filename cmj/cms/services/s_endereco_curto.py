"""O endereço curto que já existe para uma tela do cms (docs/specs/cms/apelidos-erros.md,
CMS-APE-030 a 032 e 054).

- ``SemEnderecoCurto`` (Null Object): nenhum endereço curto. Vale na falha e nos testes.
- ``EnderecoCurtoDoPortal`` (Adapter): lê, sem criar, o endereço curto de um caminho
  canônico no encurtador do portal atual.

O cms não cria endereço curto, nem na leitura nem em momento nenhum (``modelo.md``, D11;
``noticia.md``, D4). O encurtador é achado pelo registro de apps: o cms não importa o
sigad fora do migrador e da conferência (``roteiro.md``, CMS-ROT-012).
"""

import logging

from django.apps import apps

logger = logging.getLogger(__name__)


class SemEnderecoCurto:
    def de(self, endereco):
        return ""


class EnderecoCurtoDoPortal:
    """Uma consulta, pelo endereço longo, que o encurtador grava sem a barra inicial,
    como o caminho do cms. Na falha, nenhum endereço e nenhum erro (CMS-APE-031)."""

    APP, MODEL = "sigad", "UrlShortener"

    def __init__(self, reserva=None, registro=None):
        self.reserva = reserva or SemEnderecoCurto()
        self.registro = registro or apps

    def de(self, endereco):
        try:
            encurtador = self.registro.get_model(self.APP, self.MODEL)
            curto = (
                encurtador.objects.filter(
                    url_long=endereco.strip("/"), url_short__isnull=False
                )
                .exclude(url_short="")
                .order_by("id")
                .first()
            )
            return curto.absolute_short if curto is not None else ""
        except Exception as erro:
            logger.error("cms: o encurtador falhou (%s)", type(erro).__name__)
            return self.reserva.de(endereco)
