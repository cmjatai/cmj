"""O que o cms atende no despachante (docs/specs/cms/roteiro.md, CMS-ROT-004)."""

from django.conf import settings

from cmj.cms.services.s_caminhos import ResolvedorDeCaminhos
from cmj.cms.services.s_despacho import (
    Alvo,
    Despacho,
    ResolvedorDeEndereco,
    TiposLigados,
)
from cmj.cms.views.v_acervo import AcervoDoCmsView, AlbumDoAcervoView
from cmj.cms.views.v_albuns import AlbunsDoCmsView
from cmj.cms.views.v_capa import CapaDoCmsView, DisponibilidadeDaCapa
from cmj.cms.views.v_listagem import AudiosDoCmsView, ListagemDoCmsView
from cmj.cms.views.v_mapa import MapaDoSiteView
from cmj.cms.views.v_midia import MidiaDoCmsView
from cmj.cms.views.v_pacote import PacoteDoCmsView
from cmj.cms.views.v_pagina import PaginaDoCmsView
from cmj.cms.views.v_parlamentar import NoticiaSobParlamentarView, ParlamentarDoCmsView
from cmj.cms.views.v_redirecionamento import RedirecionamentoDoCmsView
from cmj.cms.views.v_subsite import SubsiteDoCmsView
from cmj.cms.views.v_transparencia import TransparenciaDoCmsView
from cmj.cms.views.v_videos import VideosDoCmsView


class DespachoDoCms:
    """Registry das telas do cms e da lista de tipos ligados, que fica só aqui.

    ``TELAS`` tem a tela de cada tipo que já existe. ``APROVADOS`` tem os tipos que o
    responsável aprovou: é o que o cms atende. ``CMS_TIPOS_EM_CONFERENCIA`` liga outros
    tipos de ``TELAS`` para a conferência, e só vale em modo de desenvolvimento.
    """

    TIPO_NOTICIA = f"{ResolvedorDeCaminhos.TIPO_PAGINA}:noticia"
    TIPO_LISTAGEM = f"{ResolvedorDeCaminhos.TIPO_SECAO}:lista"
    TIPO_SUBSITE = f"{ResolvedorDeCaminhos.TIPO_SECAO}:subsite"
    TIPO_MAPA = f"{ResolvedorDeCaminhos.TIPO_SECAO}:mapa"
    TIPO_ALBUNS = f"{ResolvedorDeCaminhos.TIPO_SECAO}:galerias"
    TIPO_ALBUM = f"{ResolvedorDeCaminhos.TIPO_PAGINA}:galeria"
    TIPO_VIDEOS = f"{ResolvedorDeCaminhos.TIPO_SECAO}:videos"
    TIPO_VIDEO = f"{ResolvedorDeCaminhos.TIPO_PAGINA}:video"
    TIPO_AUDIOS = f"{ResolvedorDeCaminhos.TIPO_SECAO}:audios"
    TIPO_AUDIO = f"{ResolvedorDeCaminhos.TIPO_PAGINA}:audio"
    TIPO_ACERVO = f"{ResolvedorDeCaminhos.TIPO_SECAO}:acervo"
    TIPO_ALBUM_DO_ACERVO = ResolvedorDeCaminhos.TIPO_ALBUM
    TIPO_MIDIA = ResolvedorDeCaminhos.TIPO_MIDIA
    TIPO_PARLAMENTAR = f"{ResolvedorDeCaminhos.TIPO_SECAO}:parlamentar"
    TIPO_NOTICIA_SOB_PARLAMENTAR = ResolvedorDeCaminhos.TIPO_NOTICIA_SOB_PARLAMENTAR
    TIPO_TRANSPARENCIA = f"{ResolvedorDeCaminhos.TIPO_SECAO}:transparencia"
    TIPO_REDIRECIONAMENTO = ResolvedorDeCaminhos.TIPO_REDIRECIONAMENTO
    # o pacote de fotos é entregue pelo local interno do servidor web, como a mídia, e
    # fica só em conferência até essa entrega ser conferida
    # (docs/specs/cms/pacote-galeria.md; midia.md, CMS-MID-005)
    TIPO_PACOTE = Alvo.TIPO_PACOTE
    # a capa não vem do despachante: a rota da raiz pergunta se o tipo está ligado
    # (docs/specs/cms/capa-destaques.md, CMS-CAP-030)
    TIPO_CAPA = DisponibilidadeDaCapa.TIPO
    TIPO_ANTERIOR = ResolvedorDeCaminhos.TIPO_ANTERIOR
    TELAS = {
        ResolvedorDeCaminhos.TIPO_PAGINA: PaginaDoCmsView,
        TIPO_NOTICIA: PaginaDoCmsView,
        TIPO_LISTAGEM: ListagemDoCmsView,
        TIPO_SUBSITE: SubsiteDoCmsView,
        TIPO_MAPA: MapaDoSiteView,
        TIPO_ALBUNS: AlbunsDoCmsView,
        TIPO_ALBUM: PaginaDoCmsView,
        TIPO_VIDEOS: VideosDoCmsView,
        TIPO_VIDEO: PaginaDoCmsView,
        TIPO_AUDIOS: AudiosDoCmsView,
        TIPO_AUDIO: PaginaDoCmsView,
        TIPO_ACERVO: AcervoDoCmsView,
        TIPO_ALBUM_DO_ACERVO: AlbumDoAcervoView,
        TIPO_MIDIA: MidiaDoCmsView,
        TIPO_PARLAMENTAR: ParlamentarDoCmsView,
        TIPO_NOTICIA_SOB_PARLAMENTAR: NoticiaSobParlamentarView,
        TIPO_TRANSPARENCIA: TransparenciaDoCmsView,
        TIPO_REDIRECIONAMENTO: RedirecionamentoDoCmsView,
        TIPO_PACOTE: PacoteDoCmsView,
        TIPO_CAPA: CapaDoCmsView,
    }
    # o prefixo portal/ só vale para os tipos cujas telas levam o pedido ao endereço
    # canônico; a mídia e o álbum do acervo ficam de fora
    # (docs/specs/cms/apelidos-erros.md, CMS-APE-003)
    SEM_PREFIXO_ANTERIOR = frozenset(
        {TIPO_MIDIA, TIPO_ALBUM_DO_ACERVO, TIPO_PACOTE, TIPO_CAPA}
    )
    # página institucional (C3), notícia (D1), listagem de seção (D5), subsite (D6),
    # mapa do site (D8), álbuns (D9), vídeos (D10), áudios (D11), acervo (D12) e página
    # do parlamentar, com o endereço da notícia sob ela (D13), e as seções de
    # Transparência, Serviços, Acesso Rápido e Institucional (D15), o caminho de
    # redirecionamento (D25), e a mídia (D23) e o pacote de fotos (D24), ligados depois
    # da conferência da entrega pelo nginx na produção simulada (midia.md, CMS-MID-005;
    # pacote-galeria.md), e a capa (E1, capa-destaques.md, CMS-CAP-030). Tirar um tipo
    # daqui é a volta atrás dele.
    APROVADOS = (
        ResolvedorDeCaminhos.TIPO_PAGINA,
        TIPO_NOTICIA,
        TIPO_LISTAGEM,
        TIPO_SUBSITE,
        TIPO_MAPA,
        TIPO_ALBUNS,
        TIPO_ALBUM,
        TIPO_VIDEOS,
        TIPO_VIDEO,
        TIPO_AUDIOS,
        TIPO_AUDIO,
        TIPO_ACERVO,
        TIPO_ALBUM_DO_ACERVO,
        TIPO_PARLAMENTAR,
        TIPO_NOTICIA_SOB_PARLAMENTAR,
        TIPO_TRANSPARENCIA,
        TIPO_REDIRECIONAMENTO,
        TIPO_MIDIA,
        TIPO_PACOTE,
        TIPO_CAPA,
    )

    def __init__(self, em_conferencia=()):
        self.em_conferencia = tuple(em_conferencia)

    @classmethod
    def from_settings(cls):
        em_conferencia = getattr(settings, "CMS_TIPOS_EM_CONFERENCIA", ())
        return cls(em_conferencia if settings.DEBUG else ())

    def liga(self, tipo):
        """Diz se o tipo está ligado: aprovado ou em conferência, e com tela."""
        return tipo in self.TELAS and tipo in (*self.APROVADOS, *self.em_conferencia)

    def tipos(self):
        """Os tipos ligados e, para cada um que aceita, o mesmo tipo pedido com o prefixo
        portal/, atendido pela mesma tela, que leva ao canônico (CMS-APE-003)."""
        tipos = TiposLigados()
        for tipo in (*self.APROVADOS, *self.em_conferencia):
            if tipo in self.TELAS:
                tela = self.TELAS[tipo].as_view()
                tipos.registrar(tipo, tela)
                if tipo not in self.SEM_PREFIXO_ANTERIOR:
                    tipos.registrar(f"{self.TIPO_ANTERIOR}:{tipo}", tela)
        return tipos

    def despacho(self):
        tipos = self.tipos()
        resolvedor = ResolvedorDeCaminhos() if tipos else ResolvedorDeEndereco()
        return Despacho(tipos, resolvedor)
