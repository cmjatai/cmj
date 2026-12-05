"""O pacote das fotos no v8 (docs/specs/cms/pacote-galeria.md, CMS-PAC-020 a 043)."""

from django.contrib.auth.models import AnonymousUser
from django.http import Http404, HttpResponseNotModified, JsonResponse
from django.views import View

from cmj.cms.services.s_acervo import LocalizadorDeAlbum
from cmj.cms.services.s_apelidos import LeituraPublica, Redirecionamento
from cmj.cms.services.s_despacho import Alvo
from cmj.cms.services.s_midia import (
    ArquivoDeMidia,
    ConfiguracaoDeMidia,
    EntregaEmFluxo,
    EntregaPeloServidorWeb,
    NomeSugerido,
    PoliticaDeCache,
)
from cmj.cms.services.s_pacote import (
    ALBUM,
    PAGINA,
    AlvoDoPacote,
    LocalizadorDePacote,
    SituacaoDoPacote,
)
from cmj.cms.services.s_pagina_tela import LocalizadorDePagina
from cmj.cms.views.v_redirecionamento import RespostaDeRedirecionamento
from cmj.v8.views import dados_layout, requisicao_do_cliente, responder_pagina


class DisponibilidadeDoPacote:
    """Diz se o tipo do pacote está ligado no despachante. O botão só aparece com ele,
    para nunca levar a um endereço que o portal atual não atende."""

    def ligado(self):
        from cmj.cms.views.v_ligados import DespachoDoCms

        return DespachoDoCms.from_settings().liga(Alvo.TIPO_PACOTE)


class AlvoDoPedido:
    """Do alvo resolvido de um endereço com ``.zip``, a página com galeria ou o álbum do
    acervo que o usuário lê, e o endereço canônico; ``None`` em todo outro caso
    (CMS-PAC-021 e 070)."""

    PREFIXO_ANTERIOR = "anterior:"

    def __init__(self, paginas=None, albuns=None, pacotes=None):
        self.paginas = paginas or LocalizadorDePagina()
        self.albuns = albuns or LocalizadorDeAlbum()
        self.pacotes = pacotes or LocalizadorDePacote()

    def de(self, interno, usuario):
        if interno is None or interno.registro is None:
            return None
        tipo = interno.tipo.removeprefix(self.PREFIXO_ANTERIOR)
        caminho = interno.registro
        if tipo == "pagina" or tipo.startswith("pagina:"):
            pagina = self.paginas.pagina_de(caminho, usuario)
            if pagina is None or not self.pacotes.tem_galeria(pagina.pk):
                return None
            endereco = self.paginas.endereco_de_exibicao(pagina) or caminho.endereco
            return AlvoDoPacote(PAGINA, pagina, endereco)
        if tipo == "album":
            album = self.albuns.album_de(caminho, usuario)
            if album is None:
                return None
            return AlvoDoPacote(
                ALBUM, album, self.albuns.endereco_de(album) or caminho.endereco
            )
        return None


class PacoteDoCmsView(View):
    """Lê o caminho, o usuário e se o pedido é do cliente do v8. Responde com o arquivo, a
    página de espera ou a de limite; ao cliente do v8, só o estado. O que não é pedido
    válido responde como endereço inexistente."""

    http_method_names = ["get", "head"]
    ESPERA = "v8/cms/pacote_espera.html"
    LIMITE = "v8/cms/pacote_limite.html"
    # a ilha da página de espera pergunta a cada 10 segundos (CMS-PAC-044)
    NOVA_TENTATIVA = "10"
    SEM_CACHE = PoliticaDeCache.SEM_CACHE
    TIPO = "application/zip"
    alvos = None
    localizador = None
    configuracao = None

    def get(self, request, alvo):
        pedido = (self.alvos or AlvoDoPedido()).de(alvo.registro, request.user)
        if pedido is None:
            raise Http404
        canonico = f"/{pedido.endereco}.zip"
        if request.path.lower() != canonico.lower():
            # o apelido leva ao pacote no canônico, como a página (CMS-PAC-022)
            return RespostaDeRedirecionamento().de(
                Redirecionamento(canonico, privado=True)
            )
        situacao = (self.localizador or LocalizadorDePacote()).situacao(pedido)
        if requisicao_do_cliente(request):
            # a ilha da espera pergunta pelo estado: nunca recebe o arquivo (CMS-PAC-045)
            return self.estado_ao_cliente(situacao)
        if situacao.estado == SituacaoDoPacote.PRONTO:
            return self.entregar(request, pedido, situacao)
        modelo = (
            self.LIMITE if situacao.estado == SituacaoDoPacote.LIMITE else self.ESPERA
        )
        resposta = responder_pagina(
            request,
            modelo,
            dados_layout("Baixar as fotos", niveis=None),
            {
                "pacote": situacao,
                "endereco": f"/{pedido.endereco}",
                "espera": {"endereco": canonico, "imagens": situacao.imagens},
            },
            status=202 if modelo == self.ESPERA else 200,
        )
        resposta["Cache-Control"] = self.SEM_CACHE
        if modelo == self.ESPERA:
            resposta["Retry-After"] = self.NOVA_TENTATIVA
        return resposta

    def estado_ao_cliente(self, situacao):
        resposta = JsonResponse(
            {"estado": situacao.estado, "imagens": situacao.imagens}
        )
        resposta["Cache-Control"] = self.SEM_CACHE
        return resposta

    def entregar(self, request, pedido, situacao):
        configuracao = self.configuracao or ConfiguracaoDeMidia.from_settings()
        politica = PoliticaDeCache()
        anonimo = not request.user.is_authenticated
        publico = (
            anonimo
            and pedido.tipo == PAGINA
            and LeituraPublica(AnonymousUser()).da_pagina(pedido.registro)
        )
        validador = f'"pacote-{pedido.tipo}-{pedido.alvo_id}-{situacao.digital[:16]}"'
        if politica.confere(validador, request.headers.get("If-None-Match")):
            return HttpResponseNotModified()
        arquivo = ArquivoDeMidia(
            caminho=situacao.caminho,
            tipo=self.TIPO,
            nome=NomeSugerido().de(pedido.endereco, ".zip"),
            no_navegador=False,
            cache=politica.cabecalho(anonimo=publico),
            validador=validador,
        )
        entrega = (
            EntregaEmFluxo(configuracao.raiz)
            if configuracao.em_fluxo
            else EntregaPeloServidorWeb(configuracao.local_interno)
        )
        resposta = entrega.responder(arquivo)
        if resposta is None:
            raise Http404
        return resposta
