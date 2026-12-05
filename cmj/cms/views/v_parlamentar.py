"""Página do parlamentar no v8 (docs/specs/cms/parlamentar.md)."""

from django.http import Http404
from django.views import View

from cmj.cms.services.s_apelidos import DestinoDoCaminho
from cmj.cms.services.s_listagem import MontadorDaListagem
from cmj.cms.services.s_parlamentar import (
    DestinoSobParlamentar,
    MioloDoParlamentar,
    NoticiasDoParlamentar,
)
from cmj.cms.services.s_subsite import MontadorDoSubsite
from cmj.cms.views.v_redirecionamento import RespostaDeRedirecionamento
from cmj.cms.views.v_subsite import SubsiteDoCmsView


class ParlamentarDoCmsView(SubsiteDoCmsView):
    """Abre a seção de página de parlamentar: a moldura do subsite, com a ficha no
    miolo e as notícias ligadas ao parlamentar (CMS-PAR-001, 010 e 030)."""

    template = "v8/cms/parlamentar.html"
    # a página do parlamentar não mostra o endereço curto, como hoje
    com_endereco_curto = False
    AVISO = "Não há notícias deste parlamentar."

    def montador_padrao(self):
        return MontadorDoSubsite(
            miolo=MioloDoParlamentar(),
            noticias=MontadorDaListagem(
                lista=NoticiasDoParlamentar(), aviso=self.AVISO
            ),
        )


class NoticiaSobParlamentarView(View):
    """Leva o endereço da notícia sob a página do parlamentar ao endereço canônico
    dela. Quem não lê a seção ou a notícia recebe a resposta de endereço inexistente
    do v8 (CMS-PAR-003)."""

    destino = None

    def get(self, request, alvo):
        destino = (self.destino or DestinoSobParlamentar()).de(
            alvo.registro, request.user
        )
        if destino is None:
            raise Http404
        # 301 e privado, pela peça única dos redirecionamentos
        # (docs/specs/cms/apelidos-erros.md, CMS-APE-002)
        redirecionamento = DestinoDoCaminho().do_destino(request.path, destino)
        if redirecionamento is None:
            raise Http404
        return RespostaDeRedirecionamento().de(redirecionamento)
