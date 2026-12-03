"""Telas de seção no v8: a base comum e a listagem (docs/specs/cms/listagem.md)."""

from django.http import Http404, HttpResponseRedirect
from django.utils.cache import patch_cache_control

from cmj.cms.models import Pagina
from cmj.cms.services.s_listagem import (
    ListaDaSecao,
    LocalizadorDeSecao,
    MontadorDaListagem,
    NumeroDaPagina,
    PaginaInexistente,
)
from cmj.v8.views import PaginaV8View, dados_layout, responder_pagina


class SecaoDoCmsView(PaginaV8View):
    """Template Method das telas que abrem no endereço de uma seção.

    É chamada pelo despachante com o alvo já resolvido. Da requisição lê só o parâmetro
    ``page``. Quem não lê a seção, ou pede página que não existe, recebe a resposta de
    endereço inexistente do v8. A seção que tem destino de redirecionamento leva a ele.
    A subclasse diz o template e monta o contexto.
    """

    template = None
    # a tela sem lista paginada não lê o parâmetro
    paginada = True
    PARAMETRO = "page"
    localizador = None
    montador = None

    def get(self, request, alvo):
        caminho = alvo.registro
        localizador = self.localizador or LocalizadorDeSecao()
        secao = localizador.secao_de(caminho, request.user)
        if secao is None:
            raise Http404
        if secao.destino:
            # o endereço da seção leva a outro lugar, como hoje (CMS-LIS-007); o destino
            # vem do registro, nunca da requisição
            return self.redirecionar(secao.destino)
        try:
            numero = (
                NumeroDaPagina.de(request.GET.get(self.PARAMETRO))
                if self.paginada
                else NumeroDaPagina()
            )
        except PaginaInexistente as erro:
            raise Http404 from erro
        canonico = localizador.endereco_de(secao) or caminho.endereco
        if canonico.lower() != caminho.endereco.lower():
            sufixo = f"?{self.PARAMETRO}={numero.valor}" if numero.valor > 1 else ""
            return self.redirecionar(f"/{canonico}{sufixo}")
        try:
            contexto = self.contexto(secao, request.user, numero, f"/{canonico}")
        except PaginaInexistente as erro:
            raise Http404 from erro
        titulo = secao.titulo
        if numero.valor > 1:
            titulo = f"{titulo} - página {numero.valor}"
        return responder_pagina(
            request,
            self.template,
            dados_layout(titulo, niveis=(), objeto=secao),
            contexto,
        )

    def redirecionar(self, destino):
        resposta = HttpResponseRedirect(destino)
        patch_cache_control(resposta, private=True)
        return resposta

    def contexto(self, secao, usuario, numero, endereco):
        raise NotImplementedError


class ListagemDoCmsView(SecaoDoCmsView):
    """Abre a lista das notícias de uma seção sem página de capa."""

    template = "v8/cms/listagem.html"

    def contexto(self, secao, usuario, numero, endereco):
        montador = self.montador or MontadorDaListagem()
        return {"listagem": montador.montar(secao, usuario, numero, endereco=endereco)}


class AudiosDoCmsView(ListagemDoCmsView):
    """Abre a lista das páginas de áudio de uma seção: a mesma tela da listagem, com os
    áudios no lugar das notícias (docs/specs/cms/audios.md, CMS-AUD-020 a 022)."""

    AVISO = "Não há áudios nesta seção."

    def contexto(self, secao, usuario, numero, endereco):
        montador = self.montador or MontadorDaListagem(
            lista=ListaDaSecao(Pagina.Tipo.AUDIO), aviso=self.AVISO
        )
        return {"listagem": montador.montar(secao, usuario, numero, endereco=endereco)}
