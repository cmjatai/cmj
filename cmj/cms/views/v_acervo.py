"""Telas internas do acervo de imagens no v8 (docs/specs/cms/acervo.md)."""

from django.http import Http404, HttpResponseRedirect
from django.utils.cache import patch_cache_control

from cmj.cms.services.s_acervo import (
    ConsultaAoAcervo,
    LocalizadorDeAlbum,
    MontadorDoAcervo,
    MontadorDoAlbum,
)
from cmj.cms.services.s_listagem import NumeroDaPagina, PaginaInexistente
from cmj.cms.services.s_metadados import MontadorDeMetadados
from cmj.cms.services.s_pacote import MontadorDoBotao
from cmj.cms.views.v_listagem import SecaoDoCmsView
from cmj.cms.views.v_pacote import DisponibilidadeDoPacote
from cmj.cms.views.v_redirecionamento import CabecalhoDeRobots
from cmj.v8.views import PaginaV8View, dados_layout, responder_pagina


class AcervoDoCmsView(SecaoDoCmsView):
    """Abre a lista dos álbuns de uma seção do acervo, só para quem lê a seção e
    consulta o acervo. Os demais recebem a resposta de endereço inexistente do v8. A
    resposta é privada."""

    template = "v8/cms/acervo.html"
    consulta = None

    def get(self, request, alvo):
        if not (self.consulta or ConsultaAoAcervo()).permite(request.user):
            raise Http404
        resposta = super().get(request, alvo)
        patch_cache_control(resposta, private=True)
        return resposta

    def contexto(self, secao, usuario, numero, endereco):
        montador = self.montador or MontadorDoAcervo()
        return {"acervo": montador.montar(secao, usuario, numero, endereco=endereco)}


class AlbumDoAcervoView(PaginaV8View):
    """Abre a grade de um álbum do acervo. É chamada pelo despachante com o alvo já
    resolvido; da requisição lê só o parâmetro ``page``."""

    template = "v8/cms/album.html"
    PARAMETRO = "page"
    localizador = None
    montador = None

    def get(self, request, alvo):
        caminho = alvo.registro
        localizador = self.localizador or LocalizadorDeAlbum()
        album = localizador.album_de(caminho, request.user)
        if album is None:
            raise Http404
        try:
            numero = NumeroDaPagina.de(request.GET.get(self.PARAMETRO))
        except PaginaInexistente as erro:
            raise Http404 from erro
        canonico = localizador.endereco_de(album) or caminho.endereco
        if canonico.lower() != caminho.endereco.lower():
            sufixo = f"?{self.PARAMETRO}={numero.valor}" if numero.valor > 1 else ""
            resposta = HttpResponseRedirect(f"/{canonico}{sufixo}")
        else:
            try:
                pronto = (self.montador or MontadorDoAlbum()).montar(
                    album, request.user, numero, endereco=f"/{canonico}"
                )
            except PaginaInexistente as erro:
                raise Http404 from erro
            titulo = album.titulo
            if numero.valor > 1:
                titulo = f"{titulo} - página {numero.valor}"
            # o acervo é interno: metadados com noindex (CMS-APE-023)
            metadados = MontadorDeMetadados().do_album_do_acervo(album, canonico)
            resposta = responder_pagina(
                request,
                self.template,
                dados_layout(titulo, niveis=(), objeto=album),
                {
                    "album": pronto,
                    "metadados": metadados,
                    "botao_do_pacote": (
                        MontadorDoBotao().do_album(album, canonico)
                        if DisponibilidadeDoPacote().ligado()
                        else None
                    ),
                },
            )
            CabecalhoDeRobots().aplicar(resposta, metadados)
        patch_cache_control(resposta, private=True)
        return resposta
