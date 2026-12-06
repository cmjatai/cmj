"""Despacho do endereço de conteúdo (docs/specs/cms/despachante.md).

Decide, a cada requisição de conteúdo com a troca de portal ligada, se quem atende é o
cms ou o portal atual. O portal atual é o padrão.
"""

import re
from dataclasses import dataclass, replace

from django.urls import URLPattern, re_path
from prometheus_client import Counter


@dataclass(frozen=True)
class Alvo:
    """Value Object: o registro do cms a que um endereço leva, e o tipo dele. No
    pedido de miniatura, leva também a largura pedida, já convertida."""

    TIPO_MIDIA = "midia"
    # o pedido do pacote de fotos: o registro é o alvo da página ou do álbum, ou nada
    # (docs/specs/cms/pacote-galeria.md, CMS-PAC-020)
    TIPO_PACOTE = "pacote"

    tipo: str
    registro: object = None
    largura: int = None


class PedidoDeMiniatura:
    """Specification: o endereço com ponto que pode ser um pedido de miniatura tem um
    ponto só, seguido só de algarismos (docs/specs/cms/midia.md, CMS-MID-002 e 055)."""

    PADRAO = re.compile(r"(?P<base>[^.]+)\.(?P<largura>[0-9]{1,5})", re.ASCII)

    def de(self, endereco):
        """O endereço sem o sufixo e a largura, já inteira; ``None`` quando não é."""
        achado = self.PADRAO.fullmatch(endereco)
        if achado is None:
            return None
        return achado.group("base"), int(achado.group("largura"))


class PedidoDePacote:
    """Specification: o pedido do pacote de fotos tem um ponto só, seguido de ``zip``
    (docs/specs/cms/pacote-galeria.md, CMS-PAC-020)."""

    PADRAO = re.compile(r"(?P<base>[^.]+)\.zip", re.ASCII)

    def de(self, endereco):
        """O endereço sem o sufixo; ``None`` quando não é pedido de pacote."""
        achado = self.PADRAO.fullmatch(endereco)
        return achado.group("base") if achado is not None else None


@dataclass(frozen=True)
class Decisao:
    """Value Object: quem atende a requisição e por qual motivo (CMS-DSP-020)."""

    CMS = "cms"
    LEGADO = "legado"

    METODO = "metodo"
    PONTO = "ponto"
    ENDERECO_CURTO = "endereco_curto"
    NADA_LIGADO = "nada_ligado"
    NAO_ENCONTRADO = "nao_encontrado"
    TIPO_NAO_LIGADO = "tipo_nao_ligado"
    ATENDIDO = "atendido"
    FALHA = "falha"

    DESTINOS = frozenset({CMS, LEGADO})
    MOTIVOS = frozenset(
        {
            METODO,
            PONTO,
            ENDERECO_CURTO,
            NADA_LIGADO,
            NAO_ENCONTRADO,
            TIPO_NAO_LIGADO,
            ATENDIDO,
            FALHA,
        }
    )

    destino: str
    motivo: str
    tela: object = None
    alvo: Alvo = None

    @classmethod
    def pelo_legado(cls, motivo):
        return cls(cls.LEGADO, motivo)

    @classmethod
    def pelo_cms(cls, tela, alvo):
        return cls(cls.CMS, cls.ATENDIDO, tela, alvo)

    @property
    def e_do_cms(self):
        return self.destino == self.CMS


class TiposLigados:
    """Registry: os tipos de registro que o cms atende e a tela de cada um.

    Nasce vazio. Cada parte do roteiro registra o tipo dela depois da aprovação visual
    (docs/specs/cms/roteiro.md, CMS-ROT-004). A tela é chamada com a requisição e o alvo.
    """

    def __init__(self):
        self.telas = {}

    def registrar(self, tipo, tela):
        self.telas[tipo] = tela
        return self

    def tela_de(self, tipo):
        return self.telas.get(tipo)

    def __bool__(self):
        return bool(self.telas)


class ResolvedorDeEndereco:
    """Porta: acha no cms o registro de um endereço. Esta é a implementação nula, que
    não acha nada e não consulta o banco; a que lê os caminhos entra com eles."""

    def resolver(self, caminho, usuario):
        return None


class Despacho:
    """Service: aplica as condições na ordem e devolve a decisão (CMS-DSP-010).

    Recebe o método, o caminho e o usuário, nunca a requisição. Não confere acesso: a
    leitura é do serviço do registro, na tela do cms.
    """

    METODOS_DE_LEITURA = frozenset({"GET", "HEAD"})
    PREFIXO_DE_ENDERECO_CURTO = "j"

    def __init__(self, tipos, resolvedor, miniaturas=None, pacotes=None):
        self.tipos = tipos
        self.resolvedor = resolvedor
        self.miniaturas = miniaturas or PedidoDeMiniatura()
        self.pacotes = pacotes or PedidoDePacote()

    @classmethod
    def from_settings(cls):
        return cls(TIPOS_LIGADOS, ResolvedorDeEndereco())

    def decidir(self, metodo, caminho, usuario):
        endereco = caminho.lstrip("/")
        if metodo.upper() not in self.METODOS_DE_LEITURA:
            return Decisao.pelo_legado(Decisao.METODO)
        largura = None
        if "." in endereco:
            # as exceções à regra do ponto são o pedido do pacote de fotos e o de
            # miniatura de uma mídia do cms, cada um só com o tipo dele ligado
            pacote = self.pacotes.de(endereco)
            tela_do_pacote = self.tipos.tela_de(Alvo.TIPO_PACOTE)
            if pacote is not None and tela_do_pacote is not None:
                if pacote.startswith(self.PREFIXO_DE_ENDERECO_CURTO):
                    return Decisao.pelo_legado(Decisao.ENDERECO_CURTO)
                # o que não leva a página ou álbum responde como inexistente na tela
                return Decisao.pelo_cms(
                    tela_do_pacote,
                    Alvo(
                        Alvo.TIPO_PACOTE,
                        self.resolvedor.resolver(pacote, usuario),
                    ),
                )
            miniatura = self.miniaturas.de(endereco)
            if miniatura is None or self.tipos.tela_de(Alvo.TIPO_MIDIA) is None:
                return Decisao.pelo_legado(Decisao.PONTO)
            endereco, largura = miniatura
        if endereco.startswith(self.PREFIXO_DE_ENDERECO_CURTO):
            return Decisao.pelo_legado(Decisao.ENDERECO_CURTO)
        if not self.tipos:
            return Decisao.pelo_legado(Decisao.NADA_LIGADO)
        alvo = self.resolvedor.resolver(endereco, usuario)
        if largura is not None:
            if alvo is None or alvo.tipo != Alvo.TIPO_MIDIA:
                return Decisao.pelo_legado(Decisao.PONTO)
            alvo = replace(alvo, largura=largura)
        if alvo is None:
            return Decisao.pelo_legado(Decisao.NAO_ENCONTRADO)
        tela = self.tipos.tela_de(alvo.tipo)
        if tela is None:
            return Decisao.pelo_legado(Decisao.TIPO_NAO_LIGADO)
        return Decisao.pelo_cms(tela, alvo)


class MedidorDeDespacho:
    """Gateway sobre o contador do portal (CMS-DSP-020 e 021).

    Os dois rótulos saem de listas fechadas: o contador tem número fixo de séries e
    nunca leva o caminho, o usuário nem outro valor da requisição.
    """

    CONTADOR = Counter(
        "cmj_cms_despacho_total",
        "Requisições de conteúdo, por quem atendeu e pelo motivo da decisão.",
        ["destino", "motivo"],
    )

    def __init__(self, contador=None):
        self.contador = contador or self.CONTADOR

    def contar(self, destino, motivo):
        if destino not in Decisao.DESTINOS or motivo not in Decisao.MOTIVOS:
            raise ValueError(f"rótulo fora da lista: {destino!r}, {motivo!r}")
        self.contador.labels(destino=destino, motivo=motivo).inc()


class RotasComDespachante:
    """Builder: devolve uma lista de rotas com o despachante no lugar das views de
    conteúdo (CMS-DSP-002 e 005).

    Cada rota trocada mantém o padrão, lido da rota original, e o nome. As demais passam
    sem mudança. Quem chama informa as rotas e as views: o cms não importa o portal atual.
    """

    def __init__(self, rotas, views_de_conteudo, despachante):
        self.originais = list(rotas)
        self.views_de_conteudo = tuple(views_de_conteudo)
        self.despachante = despachante

    def e_de_conteudo(self, rota):
        return (
            isinstance(rota, URLPattern)
            and getattr(rota.callback, "view_class", None) in self.views_de_conteudo
        )

    def rotas(self):
        return [
            (
                re_path(
                    str(rota.pattern),
                    self.despachante.as_view(legado=rota.callback),
                    name=rota.name,
                )
                if self.e_de_conteudo(rota)
                else rota
            )
            for rota in self.originais
        ]


# Registro do app: começa vazio; cada parte registra aqui o tipo dela.
TIPOS_LIGADOS = TiposLigados()
