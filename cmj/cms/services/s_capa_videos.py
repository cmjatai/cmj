"""Os vídeos da capa: a transmissão ao vivo e a TV Câmara (docs/specs/cms/capa-videos.md).

- ``CandidatoDaTvCamara`` (Value Object): uma página de vídeo, com o estado e a estreia
  lidos do registro que ela aponta.
- ``PaginasDeVideoDaCapa`` (Template Method): a consulta das páginas de vídeo que os dois
  blocos usam, com teto, e o que cada um lê do registro.
- ``CandidatosDaTvCamara`` e ``TransmissaoAoVivo`` (Query Objects): as candidatas da TV
  Câmara e a transmissão que começou por último.
- ``ProgramasDiarios`` (Specification): a lista fechada dos programas diários.
- ``JanelaDoRegistro`` (Specification): a data que existe e foi há menos de 24 horas.
- ``EscolhaDaTvCamara`` (Strategy): os vídeos da TV Câmara, sem consulta.
- ``SecaoDoCanal`` (Repository): o endereço gravado da seção do espelho do canal.
- ``VideosDaCapaProntos`` (Value Object): o que os dois parciais recebem.
- ``BlocoDaTransmissaoAoVivo`` e ``BlocoDaTvCamara`` (Strategy): os dois blocos, com o
  contrato ``BlocoDaCapa`` (``s_capa.py``) sem herdar dele, como o de Acesso Rápido.

Nada aqui recebe a requisição nem chama serviço de fora: os dados do vídeo são os já
guardados pelo app de vídeos, lidos só por meio de uma página que o usuário lê.
"""

from dataclasses import dataclass
from datetime import timedelta
from datetime import timezone as fuso

from django.db.models import F
from django.utils import timezone

from cmj.cms.models import Caminho, Pagina, Secao
from cmj.cms.services.s_videos import DadosDoVideo, LeitorDoVideo, MontadorDeVideos


@dataclass(frozen=True)
class CandidatoDaTvCamara:
    """Os nomes dos campos são os da página: o montador dos cartões de vídeo da D10 o
    recebe como recebe a página. Do registro só vêm o estado e a estreia
    (CMS-CVI-001 e 041)."""

    pk: int
    secao_id: int
    inicio: object
    titulo: str
    visibilidade: int
    video_id: int = None
    estado: str = DadosDoVideo.GRAVADO
    estreia: object = None


class JanelaDoRegistro:
    """A data existe e foi há menos de 24 horas, ou ainda não chegou, pelo relógio
    recebido: a estreia do agendado e o início da transmissão (CMS-CVI-002 e 012). A
    data sem fuso é lida em UTC, o fuso das datas do serviço de vídeo."""

    DURACAO = timedelta(hours=24)

    def __init__(self, relogio=timezone.now, duracao=DURACAO):
        self.relogio = relogio
        self.duracao = duracao

    def aceita(self, momento):
        if momento is None:
            return False
        if timezone.is_naive(momento):
            momento = timezone.make_aware(momento, fuso.utc)
        return self.relogio() - momento < self.duracao


class PaginasDeVideoDaCapa:
    """As páginas do tipo vídeo que o usuário lê, com endereço, a marca de aparecer nas
    listagens e data de publicação já chegada no momento do pedido, da publicação mais
    nova para a mais antiga, depois pela criação mais nova e pelo número da página, com
    teto, numa consulta (CMS-CVI-001, 010, 040 e 046). Do registro apontado são lidos
    só o estado e o dado de ``DO_REGISTRO`` (CMS-CVI-041)."""

    TETO = 1
    ESTADO = "video__json__snippet__liveBroadcastContent"
    DO_REGISTRO = ""
    CAMPOS = ("pk", "secao_id", "inicio", "titulo", "visibilidade", "video_id")

    def __init__(self, relogio=timezone.now, leitor=None, teto=None):
        self.relogio = relogio
        self.leitor = leitor or LeitorDoVideo()
        self.teto = self.TETO if teto is None else teto

    def filtro(self):
        """O filtro próprio de cada consulta, sobre a página e o registro dela."""
        return {}

    def linhas(self, usuario):
        # inicio__lte deixa de fora a página sem data, mesmo para quem a lê
        paginas = Pagina.service.visiveis(
            usuario,
            Pagina.objects.filter(
                tipo=Pagina.Tipo.VIDEO,
                listar=True,
                caminhos__canonico=True,
                inicio__lte=self.relogio(),
                **self.filtro(),
            ),
        )
        return list(
            paginas.order_by(F("inicio").desc(), "-created", "-id").values_list(
                *self.CAMPOS, self.ESTADO, self.DO_REGISTRO
            )[: self.teto]
        )


class CandidatosDaTvCamara(PaginasDeVideoDaCapa):
    """As até 100 páginas de vídeo mais novas, de qualquer seção, com o estado e a data
    de estreia lidos do registro. A página sem registro conta como vídeo gravado
    (CMS-CVI-001)."""

    TETO = 100
    DO_REGISTRO = "video__json__liveStreamingDetails__scheduledStartTime"

    def de(self, usuario):
        candidatos = []
        for *campos, estado, estreia in self.linhas(usuario):
            dados = self.leitor.ler("", estado=estado, estreia=estreia)
            candidatos.append(
                CandidatoDaTvCamara(*campos, estado=dados.estado, estreia=dados.estreia)
            )
        return candidatos


class TransmissaoAoVivo(PaginasDeVideoDaCapa):
    """Até cinco páginas cujo registro está em transmissão, com o início real lido do
    registro; fica a primeira cujo início, o real ou, sem ele, a publicação da página,
    a janela aceita. A primeira é a que começou por último (CMS-CVI-010 a 012, D5 e
    D7). O teto cobre as duas simultâneas medidas e o registro preso."""

    TETO = 5
    # o valor que o app de vídeos guarda no estado do vídeo em transmissão
    EM_TRANSMISSAO = "live"
    DO_REGISTRO = "video__json__liveStreamingDetails__actualStartTime"

    def __init__(self, relogio=timezone.now, leitor=None, teto=None, janela=None):
        super().__init__(relogio=relogio, leitor=leitor, teto=teto)
        self.janela = janela or JanelaDoRegistro(relogio=relogio)

    def filtro(self):
        return {self.ESTADO: self.EM_TRANSMISSAO}

    def de(self, usuario):
        for *campos, _estado, inicio_real in self.linhas(usuario):
            candidato = CandidatoDaTvCamara(*campos, estado=DadosDoVideo.AO_VIVO)
            if self.janela.aceita(self.leitor.momento(inicio_real) or candidato.inicio):
                return candidato
        return None


class ProgramasDiarios:
    """Os programas diários, numa lista fechada, num lugar só (CMS-CVI-004, D4). O nome
    é procurado no título em minúsculas, como texto, sem expressão montada de dado
    (CMS-CVI-043)."""

    NOMES = ("manhã cmj", "doação de corpos", "nada se perde", "sessão ordinária")

    def __init__(self, nomes=NOMES):
        self.nomes = tuple(nomes)

    def contidos(self, titulo):
        """Os nomes que o título contém, na ordem da lista."""
        minusculo = (titulo or "").lower()
        return tuple(nome for nome in self.nomes if nome in minusculo)


class EscolhaDaTvCamara:
    """Primeiro os agendados com estreia na janela; se faltar, os gravados, com só o mais
    novo de cada programa diário. O que está ao vivo, o agendado fora da janela e o
    registro em transmissão fora dela não entram. Os escolhidos vão na ordem das
    candidatas (CMS-CVI-002 a 005, D3 e D4)."""

    QUANTOS = 4

    def __init__(self, programas=None, janela=None, quantos=QUANTOS):
        self.programas = programas or ProgramasDiarios()
        self.janela = janela or JanelaDoRegistro()
        self.quantos = quantos

    def dos(self, candidatos):
        candidatos = list(candidatos)
        escolhidos = set()
        for candidato in candidatos:
            if len(escolhidos) == self.quantos:
                break
            if candidato.estado == DadosDoVideo.AGENDADO and self.janela.aceita(
                candidato.estreia
            ):
                escolhidos.add(candidato.pk)
        com_video = set()
        for candidato in candidatos:
            if len(escolhidos) == self.quantos:
                break
            if candidato.estado != DadosDoVideo.GRAVADO:
                continue
            nomes = self.programas.contidos(candidato.titulo)
            if nomes:
                livre = next((nome for nome in nomes if nome not in com_video), None)
                if livre is None:
                    continue
                com_video.add(livre)
            escolhidos.add(candidato.pk)
        return [candidato for candidato in candidatos if candidato.pk in escolhidos]


class SecaoDoCanal:
    """O endereço gravado da seção da candidata mais nova que aponta um registro, que é a
    do espelho do canal (``videos.md``, CMS-VID-002), quando o usuário a lê. Nenhum
    endereço fixo (CMS-CVI-022, D9)."""

    def endereco(self, candidatos, usuario):
        secao_id = next(
            (candidato.secao_id for candidato in candidatos if candidato.video_id),
            None,
        )
        if secao_id is None:
            return ""
        endereco = (
            Caminho.objects.filter(
                canonico=True,
                secao__in=Secao.service.visiveis(
                    usuario, Secao.objects.filter(pk=secao_id)
                ),
            )
            .values_list("endereco", flat=True)
            .first()
        )
        return f"/{endereco}" if endereco else ""


@dataclass(frozen=True)
class VideosDaCapaProntos:
    """Falso sem cartão: o bloco não aparece, nem como espaço vazio (CMS-CVI-006 e
    011)."""

    titulo: str
    cartoes: tuple = ()
    mais: str = ""

    def __bool__(self):
        return bool(self.cartoes)


class BlocoDaTransmissaoAoVivo:
    """O bloco "Ao vivo agora na TV Câmara", entre o Acesso Rápido e os destaques,
    quando há transmissão: uma tarja que leva à página do vídeo, sem player na capa (CMS-CVI-020, D1). O estado é lido a cada
    pedido (CMS-CVI-011)."""

    NOME = "transmissao-ao-vivo"
    ORDEM = 9
    TITULO = "TV Câmara"

    def __init__(self, transmissao=None, videos=None):
        self.transmissao = transmissao or TransmissaoAoVivo()
        self.videos = videos or MontadorDeVideos()

    def dados(self, usuario):
        transmissao = self.transmissao.de(usuario)
        if transmissao is None:
            return VideosDaCapaProntos(titulo=self.TITULO)
        return VideosDaCapaProntos(
            titulo=self.TITULO, cartoes=self.videos.cartoes([transmissao])
        )


class BlocoDaTvCamara:
    """O bloco "TV Câmara", depois dos destaques e das sessões: os cartões da lista de vídeos
    e o link para a seção do canal (CMS-CVI-021 e 022)."""

    NOME = "tv-camara"
    ORDEM = 40
    TITULO = "TV Câmara"

    def __init__(self, candidatos=None, escolha=None, secao=None, videos=None):
        self.candidatos = candidatos or CandidatosDaTvCamara()
        self.escolha = escolha or EscolhaDaTvCamara()
        self.secao = secao or SecaoDoCanal()
        self.videos = videos or MontadorDeVideos()

    def escolhidos(self, usuario):
        """As candidatas e as escolhidas, na ordem da capa."""
        candidatos = self.candidatos.de(usuario)
        return candidatos, self.escolha.dos(candidatos)

    def dados(self, usuario):
        candidatos, escolhidos = self.escolhidos(usuario)
        if not escolhidos:
            return VideosDaCapaProntos(titulo=self.TITULO)
        return VideosDaCapaProntos(
            titulo=self.TITULO,
            cartoes=self.videos.cartoes(escolhidos),
            mais=self.secao.endereco(candidatos, usuario),
        )
