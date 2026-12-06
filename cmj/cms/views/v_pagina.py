"""Tela da página do cms no v8 (docs/specs/cms/pagina-institucional.md)."""

from django.http import Http404

from cmj.cms.models import Pagina
from cmj.cms.services.s_apelidos import DestinoDoCaminho
from cmj.cms.services.s_audios import MontadorDoAudio
from cmj.cms.services.s_endereco_curto import EnderecoCurtoDoPortal
from cmj.cms.services.s_metadados import MontadorDeMetadados
from cmj.cms.services.s_noticia import MontadorDaNoticia
from cmj.cms.services.s_pacote import MontadorDoBotao
from cmj.cms.services.s_pagina_tela import LocalizadorDePagina
from cmj.cms.services.s_videos import MontadorDoVideo
from cmj.cms.views.v_pacote import DisponibilidadeDoPacote
from cmj.cms.views.v_redirecionamento import (
    CabecalhoDeRobots,
    RespostaDeRedirecionamento,
)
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
    destino = None
    metadados = None
    encurtador = None
    disponibilidade = None

    def botao_do_pacote(self, pagina, exibicao, pronta):
        """O botão do pacote de fotos, só com o tipo dele ligado
        (docs/specs/cms/pacote-galeria.md, CMS-PAC-050)."""
        disponibilidade = self.disponibilidade or DisponibilidadeDoPacote()
        if not disponibilidade.ligado():
            return None
        return MontadorDoBotao().da_pagina(pagina, exibicao, pronta.pagina.blocos)

    def get(self, request, alvo):
        caminho = alvo.registro
        localizador = self.localizador or LocalizadorDePagina()
        pagina = localizador.pagina_de(caminho, request.user)
        if pagina is None:
            raise Http404
        # o pedido que não é o endereço de exibição leva a ele com 301: o apelido, outras
        # maiúsculas e o prefixo portal (docs/specs/cms/apelidos-erros.md, CMS-APE-001)
        exibicao = localizador.endereco_de_exibicao(pagina) or caminho.endereco
        redirecionamento = (self.destino or DestinoDoCaminho()).da_pagina(
            request.path, exibicao, pagina
        )
        if redirecionamento is not None:
            return RespostaDeRedirecionamento().de(redirecionamento)
        montador = (
            self.montador or self.montadores.get(pagina.tipo, MontadorDaNoticia)()
        )
        pronta = montador.montar(pagina, request.user)
        # metadados e endereço curto (docs/specs/cms/apelidos-erros.md, CMS-APE-020 e 030)
        metadados = (self.metadados or MontadorDeMetadados()).da_pagina(
            pagina, pronta.pagina, exibicao
        )
        resposta = responder_pagina(
            request,
            self.templates.get(pagina.tipo, self.template),
            dados_layout(pronta.pagina.titulo, niveis=(), objeto=pagina),
            {
                "pagina": pronta.pagina,
                "noticia": pronta,
                "metadados": metadados,
                "endereco_curto": (self.encurtador or EnderecoCurtoDoPortal()).de(
                    exibicao
                ),
                "botao_do_pacote": self.botao_do_pacote(pagina, exibicao, pronta),
            },
        )
        return CabecalhoDeRobots().aplicar(resposta, metadados)
