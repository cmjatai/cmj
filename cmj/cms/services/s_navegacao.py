"""Navegação do cms: alvo de atalho, navegação pronta e serviços
(docs/specs/cms/navegacao.md; docs/specs/cms/servicos.md, CMS-SRV-038).

- ``AlvoDeAtalho`` (Value Object) e ``AlvosDeAtalho``: de um destino escrito, o caminho
  do portal ou o endereço externo, ou nada.
- ``ItemPronto`` e ``NavegacaoPronta`` (Value Objects): a árvore que uma tela recebe.
- ``PodaDeNavegacao`` (Strategy): tira o que ficou sem sentido depois do filtro.
- ``MontadorDeNavegacao`` (Builder): as navegações de um usuário, com consultas fixas.
- ``ServicoDaNavegacao``, ``ServicoDoItemDeNavegacao`` e ``ServicoDoAtalho``: o contrato
  do serviço de cada model.

Os models chegam pelo registro de apps: os serviços são ligados a eles em
``Model.service``.
"""

from dataclasses import dataclass, replace
from urllib.parse import urlsplit

from django.apps import apps
from django.conf import settings

from cmj.cms.services.s_acesso import RepositorioDeAcesso
from cmj.cms.services.s_base import ServicoDoCms

ATALHO, GRUPO, CABECALHO, SEPARADOR = "atalho", "grupo", "cabecalho", "separador"


@dataclass(frozen=True)
class AlvoDeAtalho:
    caminho: str = ""
    externo: str = ""

    @property
    def valido(self):
        return bool(self.caminho or self.externo)


class AlvosDeAtalho:
    """Decide de um destino escrito se ele é caminho do portal ou endereço externo. O
    caminho do portal é relativo: começa por uma barra só, sem esquema nem host. O
    endereço completo do próprio portal vira caminho. Nada além de ``http`` e ``https``
    é aceito como externo."""

    HOST_DE_PRODUCAO = "www.jatai.go.leg.br"
    ESQUEMAS = ("http", "https")
    TAMANHO_MAXIMO = 1024

    def __init__(self, hosts_do_portal=()):
        self.hosts_do_portal = {self.HOST_DE_PRODUCAO, *hosts_do_portal}

    @classmethod
    def from_settings(cls):
        host = urlsplit(getattr(settings, "BASE_URL", "") or "").netloc
        return cls((host,) if host else ())

    def classificar(self, destino):
        destino = (destino or "").strip()
        if not destino or len(destino) > self.TAMANHO_MAXIMO:
            return AlvoDeAtalho()
        if any(ord(letra) < 32 for letra in destino) or "\\" in destino:
            return AlvoDeAtalho()
        if destino.startswith("/"):
            return self._caminho(destino)
        partes = urlsplit(destino)
        if partes.scheme.lower() not in self.ESQUEMAS or not partes.netloc:
            return AlvoDeAtalho()
        if partes.netloc.lower() in self.hosts_do_portal:
            resto = partes.path or "/"
            if partes.query:
                resto += f"?{partes.query}"
            if partes.fragment:
                resto += f"#{partes.fragment}"
            return self._caminho(resto)
        return AlvoDeAtalho(externo=destino)

    def _caminho(self, caminho):
        if caminho.startswith("//"):
            return AlvoDeAtalho()
        return AlvoDeAtalho(caminho=caminho)


@dataclass(frozen=True)
class ItemPronto:
    id: int
    tipo: str
    rotulo: str = ""
    url: str = ""
    externo: bool = False
    subtitulo: str = ""
    descricao: str = ""
    icone: str = ""
    codigo_de_transparencia: str = ""
    coluna: int = None
    ativo: bool = True
    atalho_id: int = None
    # a seção que o atalho aponta, quando aponta uma
    secao_id: int = None
    filhos: tuple = ()

    def todos(self):
        """O item e os que estão abaixo dele."""
        yield self
        for filho in self.filhos:
            yield from filho.todos()


@dataclass(frozen=True)
class NavegacaoPronta:
    """``raiz`` é o atalho de raiz da navegação, quando ela tem um e o usuário o lê."""

    chave: str
    titulo: str = ""
    itens: tuple = ()
    raiz: ItemPronto = None

    def todos(self):
        for item in self.itens:
            yield from item.todos()


class PodaDeNavegacao:
    """Depois do filtro por usuário, tira o grupo que ficou vazio, o cabeçalho que não
    encabeça item nenhum e o separador repetido ou na ponta."""

    def podar(self, itens):
        podados = []
        for item in itens:
            if item.tipo in (ATALHO, GRUPO):
                item = replace(item, filhos=self.podar(item.filhos))
            if item.tipo == GRUPO and not item.filhos:
                continue
            podados.append(item)
        return self._sem_sobras(podados)

    def _sem_sobras(self, itens):
        limpos = []
        for posicao, item in enumerate(itens):
            seguinte = itens[posicao + 1] if posicao + 1 < len(itens) else None
            if item.tipo == CABECALHO and (
                seguinte is None or seguinte.tipo in (CABECALHO, SEPARADOR)
            ):
                continue
            if item.tipo == SEPARADOR and (not limpos or limpos[-1].tipo == SEPARADOR):
                continue
            limpos.append(item)
        while limpos and limpos[-1].tipo == SEPARADOR:
            limpos.pop()
        return tuple(limpos)


class PodaNula:
    """Null Object: entrega a árvore como o filtro a deixou."""

    def podar(self, itens):
        return tuple(itens)


class MontadorDeNavegacao:
    """Monta as navegações de um usuário: os itens ativos, com os de cima ativos, e
    cujo atalho, quando aponta seção ou página, o usuário lê. O número de consultas é
    fixo, qualquer que seja o número de itens."""

    def __init__(self, acesso=None, poda=None):
        self.acesso = acesso or RepositorioDeAcesso()
        self.poda = poda or PodaDeNavegacao()

    def _model(self, nome):
        return apps.get_model("cms", nome)

    def montar(self, chave, usuario):
        """A navegação da chave para o usuário; vazia quando ela não existe."""
        return self.prontas(usuario).get(chave, NavegacaoPronta(chave))

    def inteira(self, chave, usuario):
        """Com os inativos e sem poda: só para quem lê a estrutura. Para os demais, a
        mesma de ``montar``."""
        if not self.acesso.le_estrutura(usuario, self._model("ItemDeNavegacao")):
            return self.montar(chave, usuario)
        return self._montar(usuario, com_inativos=True, poda=PodaNula()).get(
            chave, NavegacaoPronta(chave)
        )

    def prontas(self, usuario):
        return self._montar(usuario, com_inativos=False, poda=self.poda)

    def _montar(self, usuario, com_inativos, poda):
        navegacoes = list(
            self._model("Navegacao")._base_manager.select_related("raiz").order_by("id")
        )
        itens = list(
            self._model("ItemDeNavegacao")
            ._base_manager.select_related("atalho")
            .order_by("ordem", "id")
        )
        atalhos = [item.atalho for item in itens if item.atalho] + [
            navegacao.raiz for navegacao in navegacoes if navegacao.raiz
        ]
        secoes = {atalho.secao_id for atalho in atalhos if atalho.secao_id}
        paginas = {atalho.pagina_id for atalho in atalhos if atalho.pagina_id}
        Secao, Pagina, Caminho = (
            self._model(nome) for nome in ("Secao", "Pagina", "Caminho")
        )
        secoes_lidas = set(
            Secao.service.visiveis(
                usuario, Secao._base_manager.filter(pk__in=secoes)
            ).values_list("pk", flat=True)
        )
        paginas_lidas = set(
            Pagina.service.visiveis(
                usuario, Pagina._base_manager.filter(pk__in=paginas)
            ).values_list("pk", flat=True)
        )
        enderecos = {}
        for secao_id, pagina_id, endereco in (
            Caminho._base_manager.filter(canonico=True)
            .filter(secao_id__in=secoes_lidas)
            .values_list("secao_id", "pagina_id", "endereco")
        ):
            enderecos[("secao", secao_id)] = endereco
        for pagina_id, endereco in Caminho._base_manager.filter(
            canonico=True, pagina_id__in=paginas_lidas
        ).values_list("pagina_id", "endereco"):
            enderecos[("pagina", pagina_id)] = endereco

        filhos = {}
        for item in itens:
            filhos.setdefault((item.navegacao_id, item.pai_id), []).append(item)

        def prontos(navegacao_id, pai_id):
            resultado = []
            for item in filhos.get((navegacao_id, pai_id), ()):
                if not item.ativo and not com_inativos:
                    continue
                pronto = self._item(item, secoes_lidas, paginas_lidas, enderecos)
                if pronto is None:
                    continue
                resultado.append(
                    replace(pronto, filhos=tuple(prontos(navegacao_id, item.pk)))
                )
            return resultado

        return {
            navegacao.chave: NavegacaoPronta(
                chave=navegacao.chave,
                titulo=navegacao.titulo,
                itens=poda.podar(prontos(navegacao.pk, None)),
                raiz=self._do_atalho(
                    navegacao.raiz, secoes_lidas, paginas_lidas, enderecos
                ),
            )
            for navegacao in navegacoes
        }

    def _item(self, item, secoes_lidas, paginas_lidas, enderecos):
        if item.tipo != ATALHO:
            return ItemPronto(
                id=item.pk,
                tipo=item.tipo,
                rotulo=item.rotulo,
                coluna=item.coluna,
                ativo=item.ativo,
            )
        pronto = self._do_atalho(item.atalho, secoes_lidas, paginas_lidas, enderecos)
        if pronto is None:
            return None
        return replace(pronto, id=item.pk, coluna=item.coluna, ativo=item.ativo)

    def _do_atalho(self, atalho, secoes_lidas, paginas_lidas, enderecos):
        """O atalho como item pronto, ou ``None`` quando não há atalho ou o usuário
        não lê o alvo dele."""
        if atalho is None:
            return None
        externo = False
        if atalho.secao_id:
            if atalho.secao_id not in secoes_lidas:
                return None
            endereco = enderecos.get(("secao", atalho.secao_id))
            url = f"/{endereco}" if endereco else ""
        elif atalho.pagina_id:
            if atalho.pagina_id not in paginas_lidas:
                return None
            endereco = enderecos.get(("pagina", atalho.pagina_id))
            url = f"/{endereco}" if endereco else ""
        elif atalho.caminho:
            url = atalho.caminho
        else:
            url, externo = atalho.externo, True
        return ItemPronto(
            id=0,
            tipo=ATALHO,
            rotulo=atalho.rotulo,
            url=url,
            externo=externo,
            subtitulo=atalho.subtitulo,
            descricao=atalho.descricao,
            icone=atalho.icone,
            codigo_de_transparencia=atalho.codigo_de_transparencia,
            atalho_id=atalho.pk,
            secao_id=atalho.secao_id,
        )


class ServicoDeNavegacao(ServicoDoCms):
    """Base dos três serviços: leem pela mesma peça que monta a navegação."""

    def __init__(self, estado=None, montador=None):
        super().__init__(estado)
        self.montador = montador or MontadorDeNavegacao(poda=PodaNula())

    def le_tudo(self, usuario):
        return self.montador.acesso.le_estrutura(usuario, self.model)

    def entregues(self, usuario):
        """Os itens que a navegação entrega ao usuário, de todas as navegações."""
        return [
            item
            for navegacao in self.montador.prontas(usuario).values()
            for item in navegacao.todos()
        ]


class ServicoDaNavegacao(ServicoDeNavegacao):
    """A navegação em si não esconde nada: o que restringe são os itens."""

    def visiveis(self, usuario, queryset):
        return queryset


class ServicoDoItemDeNavegacao(ServicoDeNavegacao):
    def visiveis(self, usuario, queryset):
        if self.le_tudo(usuario):
            return queryset
        return queryset.filter(pk__in=[item.id for item in self.entregues(usuario)])


class ServicoDoAtalho(ServicoDeNavegacao):
    def visiveis(self, usuario, queryset):
        if self.le_tudo(usuario):
            return queryset
        prontas = self.montador.prontas(usuario).values()
        return queryset.filter(
            pk__in={
                item.atalho_id for item in self.entregues(usuario) if item.atalho_id
            }
            | {navegacao.raiz.atalho_id for navegacao in prontas if navegacao.raiz}
        )
