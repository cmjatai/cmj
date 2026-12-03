"""Tela da página do cms no v8 (docs/specs/cms/pagina-institucional.md)."""

from django.http import Http404, HttpResponseRedirect
from django.utils.cache import patch_cache_control

from cmj.cms.models import Pagina
from cmj.cms.services.s_audios import MontadorDoAudio
from cmj.cms.services.s_noticia import MontadorDaNoticia
from cmj.cms.services.s_pagina_tela import LocalizadorDePagina
from cmj.cms.services.s_videos import MontadorDoVideo
from cmj.v8.views import PaginaV8View, dados_layout, responder_pagina


class PaginaDoCmsView(PaginaV8View):
    """Abre a página de um caminho: o da própria página ou o da seção de que ela é capa.

    É chamada pelo despachante com o alvo já resolvido. Busca a página pelo serviço:
    quem não lê recebe a resposta de endereço inexistente do v8, sem redirecionamento.
    A notícia tem template próprio (docs/specs/cms/noticia.md); as demais páginas, o da
    página institucional. As duas mostram os parlamentares e as matérias ligados. A
    página de vídeo tem template e montador próprios (docs/specs/cms/videos.md). A de
    áudio usa a tela da notícia, com o montador dela (docs/specs/cms/audios.md).
    """

    template = "v8/cms/pagina.html"
    templates = {
        Pagina.Tipo.NOTICIA: "v8/cms/noticia.html",
        Pagina.Tipo.VIDEO: "v8/cms/video.html",
        Pagina.Tipo.AUDIO: "v8/cms/noticia.html",
    }
    montadores = {
        Pagina.Tipo.VIDEO: MontadorDoVideo,
        Pagina.Tipo.AUDIO: MontadorDoAudio,
    }
    localizador = None
    montador = None

    def get(self, request, alvo):
        caminho = alvo.registro
        localizador = self.localizador or LocalizadorDePagina()
        pagina = localizador.pagina_de(caminho, request.user)
        if pagina is None:
            raise Http404
        exibicao = localizador.endereco_de_exibicao(pagina)
        if exibicao and exibicao.lower() != caminho.endereco.lower():
            resposta = HttpResponseRedirect(f"/{exibicao}")
            patch_cache_control(resposta, private=True)
            return resposta
        montador = (
            self.montador or self.montadores.get(pagina.tipo, MontadorDaNoticia)()
        )
        pronta = montador.montar(pagina, request.user)
        return responder_pagina(
            request,
            self.templates.get(pagina.tipo, self.template),
            dados_layout(pronta.pagina.titulo, niveis=(), objeto=pagina),
            {"pagina": pronta.pagina, "noticia": pronta},
        )
