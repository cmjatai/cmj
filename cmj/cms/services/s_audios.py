"""A página de áudio (docs/specs/cms/audios.md).

- ``VizinhosDoAudio`` (Query Object): a anterior e a próxima entre as páginas de áudio
  da mesma seção.
- ``MontadorDoAudio`` (Builder): a página pronta, com todo player no formato de áudio,
  as ligações e as vizinhas.

A lista de áudios é a listagem de seção, com o tipo áudio (``s_listagem``). Nada aqui
recebe a requisição nem chama serviço de fora.
"""

from dataclasses import replace

from cmj.cms.models import Bloco, Pagina
from cmj.cms.services.s_incorporacao import FormatoDeIncorporacao
from cmj.cms.services.s_noticia import LigacoesDaPagina, NoticiaPronta
from cmj.cms.services.s_pagina_tela import MontadorDaPagina
from cmj.cms.services.s_videos import VizinhosDoVideo


class VizinhosDoAudio(VizinhosDoVideo):
    """A anterior e a próxima, pela data de publicação, entre as páginas de áudio da
    mesma seção que o usuário lê e que têm a marca de aparecer nas listagens
    (CMS-AUD-011)."""

    TIPO = Pagina.Tipo.AUDIO


class MontadorDoAudio:
    """A página de áudio usa a tela da notícia: os parlamentares e as matérias ligados,
    a anterior e a próxima, sem relacionadas. Todo bloco de incorporação dela sai no
    formato de áudio, qualquer que seja o host do endereço (CMS-AUD-010 a 012)."""

    FORMATO = FormatoDeIncorporacao.AUDIO

    def __init__(self, da_pagina=None, ligacoes=None, vizinhos=None):
        self.da_pagina = da_pagina or MontadorDaPagina()
        self.ligacoes = ligacoes or LigacoesDaPagina()
        self.vizinhos = vizinhos or VizinhosDoAudio()

    def montar(self, pagina, usuario):
        anterior, proxima = self.vizinhos.de(pagina, usuario)
        pronta = self.da_pagina.montar(pagina, usuario, com_trilha=False)
        return NoticiaPronta(
            pagina=replace(
                pronta, blocos=tuple(self.no_formato(bloco) for bloco in pronta.blocos)
            ),
            parlamentares=self.ligacoes.parlamentares(pagina, usuario),
            materias=self.ligacoes.materias(pagina),
            anterior=anterior,
            proxima=proxima,
        )

    def no_formato(self, bloco):
        if bloco.tipo != Bloco.Tipo.INCORPORACAO:
            return bloco
        return replace(bloco, formato=self.FORMATO)
