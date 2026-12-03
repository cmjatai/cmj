"""Orquestrador de trilhas (docs/specs/cms/trilhas.md).

- ``RegistroDeTrilha`` (Value Object): um registro ``TrilhaDeRota`` já lido.
- ``RepositorioDeTrilhas`` (Repository): os registros, guardados em memória por versão.
- ``AncoraPelaTrilha`` (Query Object): o item do menu em que a tela do cms se pendura.
- ``TrilhaDaPaginaDoCms``, ``TrilhaPorRegistro`` (Strategy): os casos que têm regra.
- ``OrquestradorDeTrilhas`` (Facade): escolhe quem resolve; é a fonte da porta do v8.

O serviço do registro, o catálogo de rotas e a forma dos parâmetros ficam em
``s_trilha_registro``, que os models importam. Nada aqui recebe a requisição.
"""

from dataclasses import dataclass
from urllib.parse import parse_qsl, urlsplit

from django.apps import apps
from django.db.models import Count, Max, Q

from cmj.cms.services.s_navegacao import SEPARADOR, MontadorDeNavegacao, PodaNula
from cmj.cms.services.s_trilha_registro import NAMESPACE, ROTA, ParametrosDeTrilha
from cmj.v8.services.s_trilha import FonteDeTrilhaPadrao, TrilhaPronta


@dataclass(frozen=True)
class RegistroDeTrilha:
    id: int
    alcance: str
    nome: str
    parametros: tuple = ()
    ancora_id: int = None
    rotulo: str = ""

    def casa(self, argumentos):
        return all(argumentos.get(chave) == valor for chave, valor in self.parametros)


class RepositorioDeTrilhas:
    """Lê os registros ativos e os guarda em memória enquanto a versão não muda. A
    versão sai dos próprios registros, numa consulta: gravar ou excluir um a avança, em
    qualquer processo, e a mudança vale na requisição seguinte (CMS-TRI-032)."""

    _memoria = (None, ())

    def __init__(self, parametros=None):
        self.parametros = parametros or ParametrosDeTrilha()

    def _model(self):
        return apps.get_model("cms", "TrilhaDeRota")

    def versao(self):
        resumo = self._model()._base_manager.aggregate(
            quantos=Count("id"), ultima=Max("modified")
        )
        return (resumo["quantos"], resumo["ultima"])

    def registros(self):
        versao = self.versao()
        if type(self)._memoria[0] != versao:
            type(self)._memoria = (versao, tuple(self._ler()))
        return type(self)._memoria[1]

    def _ler(self):
        for registro in self._model()._base_manager.filter(ativo=True).order_by("id"):
            try:
                pares = self.parametros.ler(registro.parametros)
            except ValueError:
                continue
            yield RegistroDeTrilha(
                id=registro.pk,
                alcance=registro.alcance,
                nome=registro.nome,
                parametros=tuple(sorted(pares.items())),
                ancora_id=registro.ancora_id,
                rotulo=registro.rotulo,
            )

    def achar(self, rota, argumentos):
        """O primeiro desta ordem: o da rota com os parâmetros que a requisição traz
        (o de mais parâmetros antes); o da rota sem parâmetros; o do namespace mais
        específico (CMS-TRI-011)."""
        if not rota:
            return None
        da_rota = [
            r
            for r in self.registros()
            if r.alcance == ROTA and r.nome == rota and r.casa(argumentos)
        ]
        if da_rota:
            return max(da_rota, key=lambda r: (len(r.parametros), -r.id))
        do_namespace = [
            r
            for r in self.registros()
            if r.alcance == NAMESPACE and rota.startswith(f"{r.nome}:")
        ]
        if do_namespace:
            return max(do_namespace, key=lambda r: (len(r.nome), -r.id))
        return None

    def origem(self, registro):
        """De onde veio a trilha, para a tela de conferência."""
        if registro is None:
            return "nenhum"
        return (
            "registro da rota" if registro.alcance == ROTA else "registro do namespace"
        )


class AncoraPelaTrilha:
    """Query Object: o item do menu geral que aponta o nível da trilha mais próximo da
    tela, ou a própria tela. Uma consulta (docs/specs/cms/menu-do-site.md,
    CMS-MEN-016)."""

    NAVEGACAO = "menu"

    def de(self, niveis, caminho):
        urls = [url for _rotulo, url in niveis if url and url != "/"]
        if caminho and caminho != "/":
            urls.append(caminho)
        if not urls:
            return None
        enderecos = [url.lstrip("/") for url in urls]
        achados = (
            apps.get_model("cms", "ItemDeNavegacao")
            ._base_manager.filter(
                navegacao__chave=self.NAVEGACAO, ativo=True, atalho__isnull=False
            )
            .filter(
                Q(atalho__caminho__in=urls)
                | Q(
                    atalho__secao__caminhos__canonico=True,
                    atalho__secao__caminhos__endereco__in=enderecos,
                )
                | Q(
                    atalho__pagina__caminhos__canonico=True,
                    atalho__pagina__caminhos__endereco__in=enderecos,
                )
            )
            .order_by("id")
            .values_list(
                "pk",
                "atalho__caminho",
                "atalho__secao__caminhos__endereco",
                "atalho__pagina__caminhos__endereco",
            )
        )
        melhor, posicao_do_melhor = None, -1
        for pk, caminho_do_atalho, da_secao, da_pagina in achados:
            for url in (
                caminho_do_atalho,
                f"/{da_secao}" if da_secao else "",
                f"/{da_pagina}" if da_pagina else "",
            ):
                if url in urls and urls.index(url) > posicao_do_melhor:
                    melhor, posicao_do_melhor = pk, urls.index(url)
        return melhor


class TrilhaDaPaginaDoCms:
    """A página e a seção do cms não usam registro: Início, as seções acima e a
    página, ou a própria seção, na tela de listagem (CMS-TRI-017). A âncora é o item
    do menu geral que aponta o nível mais próximo da tela."""

    def __init__(self, secoes=None, ancoras=None):
        self._secoes = secoes
        self.ancoras = ancoras or AncoraPelaTrilha()

    @property
    def secoes(self):
        if self._secoes is None:
            from cmj.cms.services.s_pagina_tela import TrilhaDasSecoes

            self._secoes = TrilhaDasSecoes()
        return self._secoes

    def atende(self, pedido):
        return isinstance(
            pedido.objeto,
            (
                apps.get_model("cms", "Pagina"),
                apps.get_model("cms", "Secao"),
                apps.get_model("cms", "Album"),
            ),
        )

    def trilha(self, pedido):
        if isinstance(pedido.objeto, apps.get_model("cms", "Secao")):
            niveis = self.secoes.niveis_da_secao(pedido.objeto, pedido.usuario)
        elif isinstance(pedido.objeto, apps.get_model("cms", "Album")):
            niveis = self.secoes.niveis_do_album(pedido.objeto, pedido.usuario)
        else:
            niveis = self.secoes.niveis(pedido.objeto, pedido.usuario)
        return TrilhaPronta(
            tuple(niveis), ancora=self.ancoras.de(niveis, pedido.caminho)
        )


class TrilhaPorRegistro:
    """Início, os itens acima da âncora, a âncora, os níveis da tela e a tela. O item
    que o usuário não lê não aparece: nem o endereço, nem o nome (CMS-TRI-012 a 015 e
    070). Os itens vêm da navegação pronta do usuário, com consultas fixas."""

    INICIO = FonteDeTrilhaPadrao.INICIO

    def __init__(self, repositorio=None, montador=None):
        self.repositorio = repositorio or RepositorioDeTrilhas()
        self.montador = montador or MontadorDeNavegacao(poda=PodaNula())

    def registro(self, pedido):
        return self.repositorio.achar(pedido.rota, pedido.argumentos)

    def trilha(self, pedido, registro):
        linha = self._linha(registro.ancora_id, pedido.usuario)
        niveis = [(item.rotulo, item.url or None) for item in linha]
        ancora = linha[-1] if linha and linha[-1].id == registro.ancora_id else None
        da_tela = list(pedido.niveis)
        if ancora is not None and ancora.url:
            # o nível da tela que é o próprio alvo da âncora não se repete
            da_tela = [nivel for nivel in da_tela if nivel[1] != ancora.url]
            if not da_tela and self._e_a_tela(ancora.url, pedido):
                return TrilhaPronta(
                    (self.INICIO, *niveis[:-1], (ancora.rotulo, None)), ancora.id
                )
        return TrilhaPronta(
            (
                self.INICIO,
                *niveis,
                *da_tela,
                (registro.rotulo or pedido.titulo, None),
            ),
            ancora.id if ancora is not None else None,
        )

    def _linha(self, ancora_id, usuario):
        """A raiz da navegação da âncora, quando ela tem uma, e os itens do primeiro
        nível até a âncora, entre os que o usuário recebe. O separador não sai. A
        âncora que o usuário não recebe não sai, e os níveis acima dela que ele recebe
        continuam."""
        if ancora_id is None:
            return []
        prontas = self.montador.prontas(usuario)
        recebidos = {
            item.id: item
            for navegacao in prontas.values()
            for item in navegacao.todos()
        }
        pais, chaves = {}, {}
        for pk, pai_id, chave in apps.get_model(
            "cms", "ItemDeNavegacao"
        )._base_manager.values_list("pk", "pai_id", "navegacao__chave"):
            pais[pk], chaves[pk] = pai_id, chave
        linha, atual = [], ancora_id
        while atual is not None and atual in pais and len(linha) <= len(pais):
            linha.append(atual)
            atual = pais[atual]
        niveis = [
            recebidos[item_id]
            for item_id in reversed(linha)
            if item_id in recebidos and recebidos[item_id].tipo != SEPARADOR
        ]
        navegacao = prontas.get(chaves.get(ancora_id))
        if navegacao is not None and navegacao.raiz is not None:
            niveis.insert(0, navegacao.raiz)
        return niveis

    def _e_a_tela(self, url, pedido):
        partes = urlsplit(url)
        if partes.netloc or partes.path != pedido.caminho:
            return False
        return all(
            pedido.argumentos.get(chave) == valor
            for chave, valor in parse_qsl(partes.query)
        )


class OrquestradorDeTrilhas:
    """A fonte de trilha do v8. Escolhe quem resolve, nesta ordem: a página do cms, a
    tela com registro, a tela sem registro, que recebe o Início, os níveis dela e ela
    mesma, e nunca a trilha de outra tela (CMS-TRI-016)."""

    def __init__(self, da_pagina=None, por_registro=None, padrao=None):
        self.da_pagina = da_pagina or TrilhaDaPaginaDoCms()
        self.por_registro = por_registro or TrilhaPorRegistro()
        self.padrao = padrao or FonteDeTrilhaPadrao()

    @classmethod
    def from_settings(cls):
        return cls()

    def trilha(self, pedido):
        if self.da_pagina.atende(pedido):
            return self.da_pagina.trilha(pedido)
        registro = self.por_registro.registro(pedido)
        if registro is not None:
            return self.por_registro.trilha(pedido, registro)
        return self.padrao.trilha(pedido)

    def origem(self, pedido):
        return self.por_registro.repositorio.origem(self.por_registro.registro(pedido))


class NavegacaoComMemoria:
    """Decorator do montador: monta as navegações de um usuário uma vez só. Serve a
    quem resolve muitas trilhas na mesma resposta."""

    def __init__(self, montador=None):
        self.montador = montador or MontadorDeNavegacao(poda=PodaNula())
        self._prontas = {}

    def prontas(self, usuario):
        chave = getattr(usuario, "pk", None)
        if chave not in self._prontas:
            self._prontas[chave] = self.montador.prontas(usuario)
        return self._prontas[chave]


@dataclass(frozen=True)
class LinhaDeConferencia:
    """``registro_id`` é o registro que decide a trilha da rota ou, quando nenhum
    decide sem parâmetros e a rota tem um só, esse. ``registros`` conta os da rota."""

    rota: str
    origem: str
    trilha: tuple = ()
    registros: int = 0
    registro_id: int = None


@dataclass(frozen=True)
class ConferenciaDasRotas:
    linhas: tuple = ()
    total: int = 0
    sem_registro: int = 0
    orfaos: tuple = ()
    sem_ancora: tuple = ()


class ConferenciaDeTrilhas:
    """O que a tela de conferência mostra: as rotas de página do portal, com a trilha
    que cada uma recebe e de onde ela veio; os registros cujo nome não existe mais nas
    rotas; e os que estão sem âncora (CMS-TRI-041). Só lê."""

    TELA = "(a tela)"

    def __init__(self, catalogo=None, repositorio=None):
        from cmj.cms.services.s_trilha_registro import CatalogoDeRotas

        self.catalogo = catalogo or CatalogoDeRotas()
        self.repositorio = repositorio or RepositorioDeTrilhas()

    def rotas(self, busca="", so_sem_registro=False):
        """Os nomes das rotas de página, filtrados. O registro com parâmetros conta
        como registro da rota."""
        com_registro = {
            r.nome for r in self.repositorio.registros() if r.alcance == ROTA
        }
        namespaces = [
            r.nome for r in self.repositorio.registros() if r.alcance == NAMESPACE
        ]
        busca = (busca or "").strip().lower()
        rotas = []
        for rota in self.catalogo.rotas_de_pagina():
            if busca and busca not in rota.lower():
                continue
            coberta = rota in com_registro or any(
                rota.startswith(f"{namespace}:") for namespace in namespaces
            )
            if so_sem_registro and coberta:
                continue
            rotas.append(rota)
        return rotas

    def linhas(self, rotas, usuario):
        """A trilha de cada rota dada, sem argumentos de requisição."""
        from cmj.v8.services.s_trilha import PedidoDeTrilha

        por_registro = TrilhaPorRegistro(self.repositorio, NavegacaoComMemoria())
        orquestrador = OrquestradorDeTrilhas(por_registro=por_registro)
        registros = self.repositorio.registros()
        linhas = []
        for rota in rotas:
            pedido = PedidoDeTrilha(rota=rota, titulo=self.TELA, usuario=usuario)
            da_rota = [r for r in registros if r.alcance == ROTA and r.nome == rota]
            origem = orquestrador.origem(pedido)
            decide = por_registro.registro(pedido)
            registro_id = decide.id if decide is not None else None
            if origem == "nenhum" and da_rota:
                origem = "registro da rota, só com parâmetros"
                registro_id = da_rota[0].id if len(da_rota) == 1 else None
            linhas.append(
                LinhaDeConferencia(
                    rota=rota,
                    origem=origem,
                    trilha=tuple(
                        rotulo for rotulo, _url in orquestrador.trilha(pedido).niveis
                    ),
                    registros=len(da_rota),
                    registro_id=registro_id,
                )
            )
        return tuple(linhas)

    def pendencias(self):
        """Os registros cujo nome não existe mais e os que estão sem âncora, ativos ou
        não."""
        todos = list(
            apps.get_model("cms", "TrilhaDeRota")._base_manager.order_by("nome", "id")
        )
        orfaos = tuple(r for r in todos if not self.catalogo.existe(r.alcance, r.nome))
        sem_ancora = tuple(r for r in todos if r.ancora_id is None)
        return orfaos, sem_ancora
