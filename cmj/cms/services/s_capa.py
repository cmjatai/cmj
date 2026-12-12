"""Capa do portal no v8 (docs/specs/cms/capa-destaques.md, CMS-CAP-020 a 037; as notícias
dos parlamentares em docs/specs/cms/capa-parlamentares.md, CMS-CPL-001 a 013).

- ``ItensDoDestaque`` (Query Object): as páginas de um destaque que o usuário lê e que
  têm endereço, na ordem, com teto.
- ``CartaoDeDestaque`` e ``DestaquePronto`` (Value Objects): o que o template mostra.
- ``BlocoDaCapa`` (Strategy, com Template Method nos blocos de destaque): o contrato de
  um bloco, com nome, ordem e os dados dele para o usuário.
- ``LegislaturaAtual`` (Repository): a legislatura do cadastro que contém o dia de hoje.
- ``NoticiasDosParlamentares`` (Query Object): a notícia mais nova de cada parlamentar em
  exercício, numa consulta.
- ``BlocoDeNoticiasDosParlamentares`` (Strategy): o bloco das notícias dos parlamentares.
- ``BlocosDaCapa`` (Registry): os blocos registrados, na ordem da capa. Os da
  transmissão ao vivo e da TV Câmara (docs/specs/cms/capa-videos.md) ficam em
  ``s_capa_videos.py``; o das sessões da quinzena (docs/specs/cms/capa-sessoes.md), em
  ``s_capa_sessoes.py``.
- ``BlocoPronto`` e ``CapaPronta`` (Value Objects): a capa para o template.
- ``MontadorDaCapa`` (Builder): junta os blocos; o que falha fica de fora.
"""

import logging
from dataclasses import dataclass
from datetime import datetime, time, timedelta

from django.db.models import Count, Exists, F, OuterRef
from django.utils import timezone

from cmj.cms.models import Caminho, ItemDeDestaque, Pagina, Visibilidade
from cmj.cms.services.s_acesso_rapido import BlocoDeAcessoRapido
from cmj.cms.services.s_capa_sessoes import BlocoDeSessoes
from cmj.cms.services.s_capa_videos import BlocoDaTransmissaoAoVivo, BlocoDaTvCamara
from cmj.cms.services.s_html import PoliticaDeHtml
from cmj.cms.services.s_listagem import CartaoDeNoticia
from cmj.cms.services.s_noticia import LigacoesDaPagina, PrimeiraImagem
from sapl.parlamentares.models import Legislatura, Mandato

logger = logging.getLogger(__name__)


class ItensDoDestaque:
    """O teto vale para a consulta: nunca são lidos mais itens (CMS-CAP-021 e 046). O
    destaque que não existe, ou sem item que o usuário leia, é uma lista vazia. A página
    sem a marca de aparecer nas listagens entra: o destaque é escolha da redação (D6).
    """

    TETO = 12

    def __init__(self, teto=TETO):
        self.teto = teto

    def de(self, chave, usuario):
        canonico = Caminho.objects.filter(
            pagina_id=OuterRef("pagina_id"), canonico=True
        )
        itens = ItemDeDestaque.service.visiveis(
            usuario,
            ItemDeDestaque.objects.filter(destaque__chave=chave).filter(
                Exists(canonico)
            ),
        )
        return [
            item.pagina
            for item in itens.select_related("pagina").order_by("ordem", "id")[
                : self.teto
            ]
        ]


@dataclass(frozen=True)
class CartaoDeDestaque:
    titulo: str
    url: str
    descricao: str = ""
    imagem: str = ""
    credito: str = ""


@dataclass(frozen=True)
class DestaquePronto:
    """Falso quando não há cartão para o usuário: o bloco não aparece."""

    titulo: str
    cartoes: tuple = ()

    def __bool__(self):
        return bool(self.cartoes)


class BlocoDaCapa:
    """O contrato de um bloco da capa. O bloco de Acesso Rápido (``acesso-rapido.md``,
    CMS-ARS-021) o segue sem herdar daqui; os das partes E2 a E5 entram do mesmo
    jeito."""

    NOME = ""
    ORDEM = 0

    def dados(self, usuario):
        raise NotImplementedError


class BlocoDeDestaque(BlocoDaCapa):
    """Template Method: um bloco feito dos itens de um destaque. A descrição sai como
    texto, sem marcação, e o endereço da imagem e do link vem dos caminhos gravados
    (CMS-CAP-031 a 033, 043 e 044)."""

    CHAVE = ""
    TITULO = ""
    LARGURA_DA_IMAGEM = 512
    COM_CREDITO = False

    def __init__(self, itens=None, imagens=None, politica=None):
        self.itens = itens or ItensDoDestaque()
        self.imagens = imagens or PrimeiraImagem()
        self.politica = politica or PoliticaDeHtml.from_settings()

    def dados(self, usuario):
        paginas = self.itens.de(self.CHAVE, usuario)
        return DestaquePronto(titulo=self.TITULO, cartoes=self.cartoes(paginas))

    def cartoes(self, paginas):
        if not paginas:
            return ()
        ids = [pagina.pk for pagina in paginas]
        enderecos = dict(
            Caminho.objects.filter(canonico=True, pagina_id__in=ids).values_list(
                "pagina_id", "endereco"
            )
        )
        imagens = self.imagens.com_credito(ids, self.LARGURA_DA_IMAGEM)
        cartoes = []
        for pagina in paginas:
            if pagina.pk not in enderecos:
                continue
            imagem, credito = imagens.get(pagina.pk, ("", ""))
            cartoes.append(
                CartaoDeDestaque(
                    titulo=pagina.titulo,
                    url=f"/{enderecos[pagina.pk]}",
                    descricao=" ".join(
                        self.politica.texto(pagina.descricao or "").split()
                    ),
                    imagem=imagem,
                    credito=(credito or "") if self.COM_CREDITO and imagem else "",
                )
            )
        return tuple(cartoes)


class BlocoDeDestaquesPrincipais(BlocoDeDestaque):
    """Os destaques da redação: imagem grande, crédito, título e descrição (CMS-CAP-031)."""

    NOME = "destaques-principais"
    ORDEM = 10
    CHAVE = "noticias_destaque"
    TITULO = "Destaques"
    LARGURA_DA_IMAGEM = 1024
    COM_CREDITO = True


class BlocoDeNoticiasInstitucionais(BlocoDeDestaque):
    """O cartão da listagem, sem data nem parlamentares, como hoje (CMS-CAP-032)."""

    NOME = "noticias-institucionais"
    ORDEM = 50
    CHAVE = "noticias_secundarias"
    TITULO = "Notícias Institucionais"


class LegislaturaAtual:
    """A legislatura do cadastro do sistema legislativo cujo período contém o dia de
    hoje, ou nenhuma (CMS-CPL-001). Só o número do registro e o início saem daqui."""

    def __init__(self, relogio=timezone.now):
        self.relogio = relogio

    def de_hoje(self):
        hoje = timezone.localdate(self.relogio())
        return (
            Legislatura.objects.filter(data_inicio__lte=hoje, data_fim__gte=hoje)
            .order_by("-data_inicio", "-id")
            .values("id", "data_inicio")
            .first()
        )


class NoticiasDosParlamentares:
    """De cada parlamentar ativo com mandato na legislatura atual, a notícia mais nova
    que o usuário lê, ligada só a ele, com endereço e a marca de listagem, publicada
    desde 60 dias antes do início da legislatura; da mais nova para a mais antiga, com
    teto (CMS-CPL-002 a 004). Uma consulta, além da legislatura: os parlamentares, a
    contagem das ligações e a escolha da mais nova são subconsultas dela."""

    TETO = 24
    DIAS_ANTES_DA_LEGISLATURA = 60
    CAMPOS = ("titulo", "descricao", "inicio", "visibilidade")

    def __init__(self, legislatura=None, teto=TETO):
        self.legislatura = legislatura or LegislaturaAtual()
        self.teto = teto

    def desde(self, inicio_da_legislatura):
        return timezone.make_aware(
            datetime.combine(inicio_da_legislatura, time.min)
        ) - timedelta(days=self.DIAS_ANTES_DA_LEGISLATURA)

    def de(self, usuario):
        legislatura = self.legislatura.de_hoje()
        if legislatura is None:
            return []
        ligacao = Pagina.parlamentares.through
        noticias = Pagina.service.visiveis(
            usuario,
            Pagina.objects.filter(
                tipo=Pagina.Tipo.NOTICIA,
                listar=True,
                inicio__gte=self.desde(legislatura["data_inicio"]),
                caminhos__canonico=True,
            ),
        )
        de_um_so = (
            ligacao.objects.filter(pagina__in=noticias)
            .values("pagina_id")
            .annotate(ligados=Count("parlamentar_id"))
            .filter(ligados=1)
            .values("pagina_id")
        )
        em_exercicio = Mandato.objects.filter(
            legislatura_id=legislatura["id"], parlamentar__ativo=True
        ).values("parlamentar_id")
        mais_novas = (
            ligacao.objects.filter(
                pagina_id__in=de_um_so, parlamentar_id__in=em_exercicio
            )
            .order_by("parlamentar_id", F("pagina__inicio").desc(), "-pagina_id")
            .distinct("parlamentar_id")
            .values("pagina_id")
        )
        return list(
            Pagina.objects.filter(pk__in=mais_novas)
            .order_by(F("inicio").desc(), "-id")
            .only(*self.CAMPOS)[: self.teto]
        )


class BlocoDeNoticiasDosParlamentares(BlocoDaCapa):
    """O quadro "Notícias Parlamentares": o cartão da listagem com o parlamentar, a data,
    o título, que leva ao endereço canônico, e a descrição sem marcação, sem a imagem
    da notícia (CMS-CPL-010 a 012, 040 a 043)."""

    NOME = "noticias-parlamentares"
    ORDEM = 60
    TITULO = "Notícias Parlamentares"

    def __init__(self, noticias=None, ligacoes=None, politica=None):
        self.noticias = noticias or NoticiasDosParlamentares()
        self.ligacoes = ligacoes or LigacoesDaPagina()
        self.politica = politica or PoliticaDeHtml.from_settings()

    def dados(self, usuario):
        paginas = self.noticias.de(usuario)
        return DestaquePronto(
            titulo=self.TITULO, cartoes=self.cartoes(paginas, usuario)
        )

    def cartoes(self, paginas, usuario):
        if not paginas:
            return ()
        ids = [pagina.pk for pagina in paginas]
        enderecos = dict(
            Caminho.objects.filter(canonico=True, pagina_id__in=ids).values_list(
                "pagina_id", "endereco"
            )
        )
        parlamentares = self.ligacoes.parlamentares_de(ids, usuario)
        return tuple(
            CartaoDeNoticia(
                titulo=pagina.titulo,
                url=f"/{enderecos[pagina.pk]}",
                publicada_em=pagina.inicio,
                descricao=" ".join(self.politica.texto(pagina.descricao or "").split()),
                restrita=pagina.visibilidade != Visibilidade.PUBLICA,
                parlamentares=parlamentares.get(pagina.pk, ()),
            )
            for pagina in paginas
            if pagina.pk in enderecos
        )


class BlocosDaCapa:
    """Os blocos na ordem da capa (CMS-CAP-034 e D11): transmissão ao vivo, Acesso Rápido,
    destaques principais, sessões, vídeos, notícias institucionais e notícias dos
    parlamentares. A abertura, com a foto e a pesquisa, vem antes e é do template."""

    def __init__(self, blocos=()):
        self.blocos = tuple(sorted(blocos, key=lambda bloco: bloco.ORDEM))

    @classmethod
    def padrao(cls):
        return cls(
            (
                BlocoDeDestaquesPrincipais(),
                BlocoDeSessoes(),
                BlocoDeAcessoRapido(),
                BlocoDaTransmissaoAoVivo(),
                BlocoDaTvCamara(),
                BlocoDeNoticiasInstitucionais(),
                BlocoDeNoticiasDosParlamentares(),
            )
        )


@dataclass(frozen=True)
class BlocoPronto:
    nome: str
    parcial: str
    dados: object


@dataclass(frozen=True)
class CapaPronta:
    blocos: tuple = ()


class MontadorDaCapa:
    """Cada bloco é desenhado pelo parcial dele, na pasta da capa. O bloco sem dados
    para o usuário não aparece, nem como espaço vazio (D2); o que falha fica de fora,
    com só o nome da classe do erro no registro, e não derruba a capa."""

    PASTA_DOS_PARCIAIS = "v8/partials/cms/capa/"

    def __init__(self, blocos=None):
        self.blocos = blocos or BlocosDaCapa.padrao()

    def montar(self, usuario):
        prontos = []
        for bloco in self.blocos.blocos:
            try:
                dados = bloco.dados(usuario)
            except Exception as erro:
                logger.error(
                    "cms: o bloco %s da capa falhou (%s)",
                    bloco.NOME,
                    type(erro).__name__,
                )
                continue
            if dados:
                prontos.append(
                    BlocoPronto(
                        nome=bloco.NOME,
                        parcial=f"{self.PASTA_DOS_PARCIAIS}{bloco.NOME}.html",
                        dados=dados,
                    )
                )
        return CapaPronta(blocos=tuple(prontos))
