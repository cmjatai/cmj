"""Apelidos e redirecionamentos (docs/specs/cms/apelidos-erros.md, CMS-APE-001 a 005 e
050 a 052).

- ``Redirecionamento`` (Value Object): o destino, se é permanente e se a resposta é
  privada.
- ``PrefixoDoPortalAnterior`` (Specification): o endereço que começa pelo segmento
  ``portal/`` e o resto dele, que só serve para procurar um caminho.
- ``LeituraPublica`` (Specification): se o anônimo lê a página ou a seção, o que decide o
  cache do redirecionamento.
- ``DestinoDoCaminho`` (Strategy): a peça única que decide se uma tela redireciona, para
  onde, com que código e com que cache.

Nenhum valor da requisição vira destino: o destino é sempre um caminho do cms ou o
destino guardado de um caminho de redirecionamento, conferido de novo aqui.
"""

from dataclasses import dataclass

from django.contrib.auth.models import AnonymousUser

from cmj.cms.models import Pagina, Secao
from cmj.cms.services.s_navegacao import AlvosDeAtalho


@dataclass(frozen=True)
class Redirecionamento:
    destino: str
    permanente: bool = True
    privado: bool = True

    @property
    def status(self):
        return 301 if self.permanente else 302


class PrefixoDoPortalAnterior:
    """Só o primeiro segmento sai: a palavra no meio do endereço fica (CMS-APE-003)."""

    SEGMENTO = "portal"

    def resto(self, endereco):
        """O endereço sem o primeiro segmento ``portal``; vazio quando não começa por
        ele."""
        primeiro, _barra, resto = endereco.strip("/").partition("/")
        if primeiro.lower() != self.SEGMENTO or not resto:
            return ""
        return resto


class LeituraPublica:
    """Diz se o anônimo lê o alvo: o redirecionamento para alvo público pode ir a cache
    compartilhado; os demais são privados (CMS-APE-052). Uma consulta, só quando há
    redirecionamento."""

    def __init__(self, anonimo=None):
        self.anonimo = anonimo or AnonymousUser()

    def da_pagina(self, pagina):
        return Pagina.service.visiveis(
            self.anonimo, Pagina.objects.filter(pk=pagina.pk)
        ).exists()

    def da_secao(self, secao):
        return Secao.service.visiveis(
            self.anonimo, Secao.objects.filter(pk=secao.pk)
        ).exists()


class DestinoDoCaminho:
    """Decide o redirecionamento das telas do cms (CMS-APE-001, 002 e 004). O pedido que
    não é o endereço canônico do alvo leva a ele com 301: o apelido, o endereço com
    outras maiúsculas e o do prefixo ``portal``. O caminho de redirecionamento leva ao
    destino guardado, com 301 só quando tem a marca de permanente."""

    def __init__(self, leitura=None, alvos=None):
        self.leitura = leitura or LeituraPublica()
        self.alvos = alvos or AlvosDeAtalho.from_settings()

    def da_pagina(self, pedido, canonico, pagina):
        if self._e_o_canonico(pedido, canonico):
            return None
        return Redirecionamento(
            f"/{canonico}", privado=not self.leitura.da_pagina(pagina)
        )

    def da_secao(self, pedido, canonico, secao, sufixo=""):
        if self._e_o_canonico(pedido, canonico):
            return None
        return Redirecionamento(
            f"/{canonico}{sufixo}", privado=not self.leitura.da_secao(secao)
        )

    def do_destino(self, pedido, destino):
        """Um destino já conferido pelo serviço, como o da notícia sob a página do
        parlamentar: sempre privado, porque a leitura dele depende do usuário."""
        if self._e_o_canonico(pedido, destino.strip("/")):
            return None
        return Redirecionamento(destino, privado=True)

    def da_secao_com_destino(self, secao):
        """A seção que tem destino leva a ele, como hoje: temporário e privado
        (docs/specs/cms/listagem.md, CMS-LIS-007)."""
        alvo = self.alvos.classificar(secao.destino)
        if not alvo.valido:
            return None
        return Redirecionamento(
            alvo.caminho or alvo.externo, permanente=False, privado=True
        )

    def do_caminho_de_redirecionamento(self, caminho):
        """O destino guardado, conferido de novo: caminho relativo do portal ou endereço
        ``http`` ou ``https`` (CMS-APE-050). O caminho de redirecionamento só nasce de
        classe pública (``navegacao.md``, CMS-NAV-013)."""
        alvo = self.alvos.classificar(caminho.destino)
        if not alvo.valido:
            return None
        return Redirecionamento(
            alvo.caminho or alvo.externo,
            permanente=bool(caminho.permanente),
            privado=False,
        )

    def _e_o_canonico(self, pedido, canonico):
        return not canonico or pedido.strip("/").lower() == canonico.lower()
