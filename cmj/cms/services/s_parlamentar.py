"""A página do parlamentar (docs/specs/cms/parlamentar.md).

A tela é a moldura do subsite (``s_subsite``) com outras duas peças: o miolo é a ficha
do parlamentar, lida do cadastro do sistema legislativo, e as notícias são as ligadas a
ele. O cms não guarda cópia de nenhum dado do cadastro.

- ``ParticipacaoPronta``, ``ItemDoMenu``, ``FichaDoParlamentar`` e
  ``MioloDoParlamentarPronto`` (Value Objects): os dados já prontos para o template.
- ``CadastroDoParlamentar`` (Repository): lê do sistema legislativo, em consultas
  fixas, só os campos da lista fechada, as participações em Mesas e em comissões e o
  registro de autor.
- ``MenuDoParlamentar`` (Builder): os links do menu, pelo nome das rotas que existem.
- ``MioloDoParlamentar`` (Strategy): o miolo da moldura, com a interface de
  ``MioloDaCapa``.
- ``NoticiasDoParlamentar`` (Query Object): as notícias ligadas ao parlamentar da
  seção, com a interface de ``ListaDaSecao``.
- ``DestinoSobParlamentar`` (Service): o endereço canônico da notícia pedida sob a
  página do parlamentar, para quem lê as duas.

Nada aqui recebe a requisição.
"""

from dataclasses import dataclass
from urllib.parse import urlencode

from django.contrib.contenttypes.models import ContentType
from django.db.models import Q
from django.urls import NoReverseMatch, reverse

from cmj.cms.models import Caminho, Pagina, Secao
from cmj.cms.services.s_html import PoliticaDeHtml
from cmj.cms.services.s_listagem import ListaDaSecao
from cmj.cms.services.s_subsite import MioloPronto
from cmj.v8.services.s_avatar import FonteDoParlamentar
from sapl.base.models import Autor
from sapl.base.templatetags.common_tags import markdown
from sapl.comissoes.models import Participacao
from sapl.parlamentares.models import ComposicaoMesa, Parlamentar


@dataclass(frozen=True)
class ParticipacaoPronta:
    """Uma participação em Mesa Diretora ou em comissão. A de Mesa não tem sigla,
    nome nem link."""

    cargo: str
    inicio: object = None
    fim: object = None
    sigla: str = ""
    nome: str = ""
    url: str = ""


@dataclass(frozen=True)
class ItemDoMenu:
    rotulo: str
    url: str


@dataclass(frozen=True)
class FichaDoParlamentar:
    """Só os campos da lista fechada (CMS-PAR-041). A equipe e a biografia já vêm
    saneadas pela política de HTML do cms; o e-mail e o telefone, só do ativo."""

    nome_parlamentar: str
    nome_completo: str = ""
    ativo: bool = False
    email: str = ""
    telefone: str = ""
    equipe: str = ""
    biografia: str = ""
    fotografia: str = ""
    capa: str = ""
    mesas: tuple = ()
    comissoes: tuple = ()


@dataclass(frozen=True)
class MioloDoParlamentarPronto(MioloPronto):
    """O miolo da moldura com a ficha e o menu no lugar dos blocos da capa."""

    ficha: FichaDoParlamentar = None
    menu: tuple = ()


class CadastroDoParlamentar:
    """Lê o cadastro do sistema legislativo. Uma consulta para o parlamentar, uma para
    as Mesas, uma para as comissões e uma para o autor, quaisquer que sejam os números
    (CMS-PAR-046). Nenhum campo fora de ``CAMPOS`` sai daqui (CMS-PAR-041)."""

    CAMPOS = (
        "nome_parlamentar",
        "nome_completo",
        "ativo",
        "email",
        "telefone",
        "equipe",
        "biografia",
        "fotografia",
        "capa",
    )
    ROTA_DA_COMPOSICAO = "sapl.comissoes:composicao_detail"

    def __init__(self, politica=None, conversor=None, avatar=None):
        self.politica = politica or PoliticaDeHtml.from_settings()
        # a fotografia é a do avatar do v8 (docs/specs/v8/avatar.md, V8-AVT-011)
        self.avatar = avatar or FonteDoParlamentar()
        # a equipe é gravada em markdown, como o portal atual a exibe
        self.conversor = conversor or markdown

    def ficha(self, parlamentar_id):
        parlamentar = (
            Parlamentar.objects.filter(pk=parlamentar_id).only(*self.CAMPOS).first()
        )
        if parlamentar is None:
            return None
        return FichaDoParlamentar(
            nome_parlamentar=parlamentar.nome_parlamentar,
            nome_completo=parlamentar.nome_completo,
            ativo=bool(parlamentar.ativo),
            email=parlamentar.email if parlamentar.ativo else "",
            telefone=parlamentar.telefone if parlamentar.ativo else "",
            equipe=self._html(
                self.conversor(parlamentar.equipe) if parlamentar.equipe.strip() else ""
            ),
            biografia=self._html(parlamentar.biografia),
            fotografia=self.avatar.imagem(parlamentar),
            capa=parlamentar.capa.url if parlamentar.capa else "",
            mesas=self.mesas(parlamentar_id),
            comissoes=self.comissoes(parlamentar_id),
        )

    def mesas(self, parlamentar_id):
        """Da mais recente para a mais antiga (CMS-PAR-023)."""
        return tuple(
            ParticipacaoPronta(
                cargo=composicao.cargo.descricao,
                inicio=composicao.sessao_legislativa.data_inicio,
                fim=composicao.sessao_legislativa.data_fim,
            )
            for composicao in ComposicaoMesa.objects.filter(
                parlamentar_id=parlamentar_id
            )
            .select_related("cargo", "sessao_legislativa")
            .order_by("-sessao_legislativa__data_inicio", "-id")
        )

    def comissoes(self, parlamentar_id):
        """Do período mais recente para o mais antigo e, no mesmo período, pela sigla,
        cada uma com o link para a composição (CMS-PAR-023)."""
        return tuple(
            ParticipacaoPronta(
                cargo=participacao.cargo.nome,
                inicio=participacao.composicao.periodo.data_inicio,
                fim=participacao.composicao.periodo.data_fim,
                sigla=participacao.composicao.comissao.sigla,
                nome=participacao.composicao.comissao.nome,
                url=self._url_da_composicao(participacao.composicao_id),
            )
            for participacao in Participacao.objects.filter(
                parlamentar_id=parlamentar_id
            )
            .select_related("cargo", "composicao__comissao", "composicao__periodo")
            .order_by(
                "-composicao__periodo__data_inicio", "composicao__comissao__sigla", "id"
            )
        )

    def autor_de(self, parlamentar_id):
        """O registro de autor do parlamentar, que a pesquisa de matérias usa."""
        return (
            Autor.objects.filter(
                content_type=ContentType.objects.get_for_model(Parlamentar),
                object_id=parlamentar_id,
            )
            .order_by("id")
            .values_list("id", flat=True)
            .first()
        )

    def _html(self, valor):
        """O HTML saneado; o que não tem texto nem imagem fica vazio, para não deixar
        título nem espaço (CMS-PAR-022)."""
        limpo = self.politica.html(valor)
        if not self.politica.texto(limpo).strip() and "<img" not in limpo:
            return ""
        return limpo

    def _url_da_composicao(self, composicao_id):
        try:
            return reverse(self.ROTA_DA_COMPOSICAO, kwargs={"pk": composicao_id})
        except NoReverseMatch:
            return ""


class MenuDoParlamentar:
    """Os links do menu, nas telas públicas do sistema legislativo. O endereço vem do
    nome da rota e do número do parlamentar ou do autor, nunca do banco nem da
    requisição; a rota que não existe não entra (CMS-PAR-012 e 044)."""

    ITENS = (
        ("Parlamentar", "sapl.parlamentares:parlamentar_detail"),
        ("Atividade Legislativa", None),
        ("Comissões", "sapl.parlamentares:participacao_parlamentar_list"),
        ("Filiações Partidárias", "sapl.parlamentares:filiacao_list"),
        ("Mandatos", "sapl.parlamentares:mandato_list"),
        ("Afastamentos", "sapl.parlamentares:afastamentoparlamentar_list"),
    )
    ROTA_DA_ATIVIDADE = "cmj.search:materia_haystack_search"
    PARAMETRO_DA_ATIVIDADE = "autoria_is"

    def montar(self, parlamentar_id, autor_id=None):
        itens = []
        for rotulo, rota in self.ITENS:
            url = (
                self._da_rota(rota, {"pk": parlamentar_id})
                if rota
                else self._da_atividade(autor_id)
            )
            if url:
                itens.append(ItemDoMenu(rotulo, url))
        return tuple(itens)

    def _da_atividade(self, autor_id):
        """Só o parlamentar com registro de autor tem a atividade legislativa."""
        if autor_id is None:
            return ""
        url = self._da_rota(self.ROTA_DA_ATIVIDADE, {})
        if not url:
            return ""
        return f"{url}?{urlencode({self.PARAMETRO_DA_ATIVIDADE: int(autor_id)})}"

    def _da_rota(self, rota, argumentos):
        try:
            return reverse(rota, kwargs=argumentos)
        except NoReverseMatch:
            return ""


class MioloDoParlamentar:
    """O miolo da página do parlamentar: a ficha, o menu e a imagem de capa do
    cadastro para a faixa. A seção que não aponta parlamentar fica sem ficha
    (CMS-PAR-002, 010 a 012 e 020)."""

    def __init__(self, cadastro=None, menu=None):
        self.cadastro = cadastro or CadastroDoParlamentar()
        self.menu = menu or MenuDoParlamentar()

    def de(self, secao, usuario, com_faixa):
        if not secao.parlamentar_id:
            return MioloDoParlamentarPronto()
        ficha = self.cadastro.ficha(secao.parlamentar_id)
        if ficha is None:
            return MioloDoParlamentarPronto()
        return MioloDoParlamentarPronto(
            imagem_de_capa=ficha.capa if com_faixa else "",
            ficha=ficha,
            menu=self.menu.montar(
                secao.parlamentar_id, self.cadastro.autor_de(secao.parlamentar_id)
            ),
        )


class NoticiasDoParlamentar(ListaDaSecao):
    """As notícias, de qualquer seção, ligadas ao parlamentar da seção, com a leitura,
    a marca e a ordem da listagem (CMS-PAR-030). Sem parlamentar, nenhuma."""

    def criterio(self, secao):
        if not secao.parlamentar_id:
            return Q(pk__in=())
        return Q(parlamentares=secao.parlamentar_id)


class DestinoSobParlamentar:
    """O endereço canônico da notícia pedida sob a página do parlamentar, só para quem
    lê a seção e a notícia; fora disso, nenhum (CMS-PAR-003, 040 e 042). O destino é
    sempre um caminho gravado no cms."""

    def de(self, noticia, usuario):
        secao = Secao.service.visiveis(
            usuario, Secao.objects.filter(pk=noticia.secao_id)
        )
        pagina = Pagina.service.visiveis(
            usuario,
            Pagina.objects.filter(pk=noticia.pagina_id, tipo=Pagina.Tipo.NOTICIA),
        )
        if not (secao.exists() and pagina.exists()):
            return None
        endereco = (
            Caminho.objects.filter(canonico=True, pagina_id=noticia.pagina_id)
            .values_list("endereco", flat=True)
            .first()
        )
        return f"/{endereco}" if endereco else None
