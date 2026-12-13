"""As soluções da Câmara e as de terceiros na capa (docs/specs/cms/capa-solucoes.md).

- ``Logo``, ``Nota``, ``AcaoDaSolucao`` e ``Solucao`` (Value Objects): uma solução, com o
  endereço, a marca, o texto, a nota e, quando há, o link para instalar o aplicativo.
- ``CatalogoDaCamara`` e ``CatalogoDeTerceiros`` (Repository): as soluções, fixas no
  código, na ordem da capa.
- ``SolucoesProntas`` (Value Object): o que o parcial recebe; falso sem solução.
- ``BlocoDeSolucoes`` (Template Method) e os dois blocos, ``BlocoDeSolucoesDaCamara`` e
  ``BlocoDeSolucoesDeTerceiros`` (Strategy), com o contrato ``BlocoDaCapa``
  (``s_capa.py``) sem herdar dele, como o de Acesso Rápido.

Nada aqui recebe a requisição, lê arquivo de fora ou configuração: os endereços e os
textos estão escritos neste módulo. Do usuário só interessa se ele abre a tela a que a
solução leva, pela mesma conferência das views do v8.
"""

from dataclasses import dataclass, replace

from cmj.v8.services import s_global
from cmj.v8.services.s_fontawesome import IconesFontAwesome


class Destino:
    """Mixin de quem tem ``url``: o endereço que não é do portal abre em outra aba."""

    @property
    def externo(self):
        return not self.url.startswith("/")


@dataclass(frozen=True)
class Logo:
    """``arquivo`` é relativo às imagens fixas do v8. ``texto`` é o que o logotipo diz,
    quando ele traz parte do nome. ``no_papel``: feito para fundo branco, vai numa
    plaquinha branca."""

    arquivo: str
    largura: int
    altura: int
    texto: str = ""
    no_papel: bool = False


@dataclass(frozen=True)
class Nota:
    rotulo: str
    texto: str


@dataclass(frozen=True)
class AcaoDaSolucao(Destino):
    """O segundo link da placa: o que fazer com a solução, como instalar o aplicativo.
    ``icones`` são nomes do Font Awesome no catálogo e ícones prontos no bloco."""

    rotulo: str
    detalhe: str
    url: str
    icones: tuple = ()


@dataclass(frozen=True)
class Solucao(Destino):
    """``marca`` é o nome, ou o resto dele, escrito junto do logotipo. ``exige`` é o que a
    tela de destino exige do usuário, como nas views do v8; ``None`` é pública."""

    marca: str
    url: str
    logo: Logo
    descricao: tuple
    nota: Nota
    acao: AcaoDaSolucao | None = None
    exige: str | None = None


class CatalogoDaCamara:
    """As soluções feitas pela Câmara (CMS-CSO-003), na ordem da capa."""

    SOLUCOES = (
        Solucao(
            marca="AssinaLegis",
            url="https://github.com/cmjatai/AssinaLegis",
            logo=Logo("solucoes/assinalegis.png", 199, 160, no_papel=True),
            descricao=(
                "Aplicativo de computador que assina documentos PDF com certificado "
                "digital ICP-Brasil, em arquivo ou em token.",
                "Busca no portal as proposições à espera de assinatura e as devolve "
                "assinadas. Assina também, sem depender do portal, os arquivos que "
                "estão no computador.",
            ),
            nota=Nota(
                "Software livre:",
                "o código é aberto, sob a licença GPL 3.0, para qualquer câmara usar e "
                "melhorar.",
            ),
            acao=AcaoDaSolucao(
                rotulo="Baixe o instalador",
                detalhe="Disponível para Windows e Linux.",
                url="https://github.com/cmjatai/AssinaLegis/releases/latest",
                icones=("fa-brands fa-windows", "fa-brands fa-linux"),
            ),
        ),
        Solucao(
            marca="Transferências Federais",
            # a tela do transferegov, que responde com a troca de portal ligada
            url="/transferencias-federais",
            logo=Logo(
                "solucoes/transferegov.png",
                477,
                159,
                texto="Transferegov",
                no_papel=True,
            ),
            descricao=(
                "Acompanhamento do dinheiro que a União transfere para Jataí, por "
                "convênios, parcerias, emendas e outros instrumentos: quem recebe, "
                "quanto foi pago, os prazos e a situação de cada transferência.",
                "Tem busca com filtros, linha do tempo, painéis e os programas federais "
                "abertos a novas propostas.",
            ),
            nota=Nota(
                "Fonte:",
                "dados abertos do Transferegov, do Governo Federal. A consulta oficial "
                "é a do próprio Transferegov.",
            ),
            exige="transferegov.list_transferencia",
        ),
        Solucao(
            marca="Zoneamento de Jataí",
            # a tela do zoneamento, que responde com a troca de portal ligada
            url="/zoneamento",
            logo=Logo("solucoes/zoneamento.svg", 96, 80),
            descricao=(
                "O mapa das zonas urbanas da Lei 3.068, de 2010, com as mudanças que "
                "vieram depois. Escolha uma zona, ou clique no mapa, para ver até onde "
                "ela vai.",
                "Cada zona traz o texto que vale hoje, a lei que deu a redação e o link "
                "para ela no portal.",
            ),
            nota=Nota(
                "Mapa informativo:",
                "vale o texto da lei. O desenho parte do arquivo da Prefeitura e ainda "
                "está em conferência.",
            ),
            exige="zoneamento.list_zona",
        ),
    )

    def todas(self):
        return self.SOLUCOES


class CatalogoDeTerceiros:
    """As soluções de terceiros (CMS-CSO-001), na ordem da capa. Fixas no código: mudar
    uma é mudar este módulo (D1)."""

    SOLUCOES = (
        Solucao(
            marca="Portal do Cidadão",
            url=(
                "https://portalcidadao.tcmgo.tc.br/new-portal-cidadao/"
                "?municipio=Jata%C3%AD"
            ),
            logo=Logo("solucoes/portal-do-cidadao.png", 79, 40),
            descricao=(
                "O Portal do Cidadão é uma plataforma desenvolvida pelo Tribunal de "
                "Contas dos Municípios de Goiás (TCM-GO) que visa facilitar o acesso à "
                "informação pública, promovendo a transparência e o controle social.",
            ),
            nota=Nota(
                "Importante:",
                "Não é de responsabilidade da Câmara Municipal de Jataí o "
                "funcionamento do Portal do Cidadão.",
            ),
        ),
        Solucao(
            marca="Câmara",
            url="https://sapl.app",
            logo=Logo("solucoes/spl.png", 157, 82, texto="SPL"),
            descricao=(
                "O aplicativo SPL Câmara é uma solução que impulsiona o controle social "
                "ao ser mais uma ferramenta de comunicação entre a Câmara Municipal de "
                "Jataí e a população.",
                "No entanto é um aplicativo desenvolvido por terceiros, que utiliza a "
                "API de Dados Abertos da Câmara Municipal de Jataí.",
            ),
            nota=Nota(
                "Importante:",
                "Não é de responsabilidade da Câmara Municipal de Jataí a interpretação "
                "dada ao conteúdo extraído via API de Dados Abertos, bem como do "
                "funcionamento do aplicativo.",
            ),
            acao=AcaoDaSolucao(
                rotulo="Baixe o app",
                detalhe="Disponível para Android e iOS.",
                url="https://movasp.com/redirectapp/splcamara",
                icones=("fa-brands fa-app-store-ios", "fa-brands fa-google-play"),
            ),
        ),
    )

    def todas(self):
        return self.SOLUCOES


@dataclass(frozen=True)
class SolucoesProntas:
    """Falso sem solução: o bloco não aparece, nem como espaço vazio (CMS-CSO-002)."""

    titulo: str
    subtitulo: str = ""
    solucoes: tuple = ()

    def __bool__(self):
        return bool(self.solucoes)


class BlocoDeSolucoes:
    """Template Method: cada solução com a placa da marca, o texto e a nota. Só aparece a
    que o usuário consegue abrir (CMS-CSO-040)."""

    NOME = ""
    ORDEM = 0
    TITULO = ""
    SUBTITULO = ""
    CATALOGO = None

    def __init__(self, catalogo=None, icones=None):
        self.catalogo = catalogo or self.CATALOGO()
        self.icones = icones or IconesFontAwesome()

    def dados(self, usuario):
        return SolucoesProntas(
            titulo=self.TITULO,
            subtitulo=self.SUBTITULO,
            solucoes=tuple(
                self.pronta(solucao)
                for solucao in self.catalogo.todas()
                if s_global.atende(usuario, solucao.exige)
            ),
        )

    def pronta(self, solucao):
        """A solução com os ícones da ação já desenhados; o nome que o pacote não tem
        fica de fora, sem erro (CMS-CSO-014)."""
        if solucao.acao is None:
            return solucao
        icones = (self.icones.icone(nome) for nome in solucao.acao.icones)
        return replace(
            solucao,
            acao=replace(solucao.acao, icones=tuple(i for i in icones if i)),
        )


class BlocoDeSolucoesDaCamara(BlocoDeSolucoes):
    """As que a equipe da Câmara fez e que vão além do portal (CMS-CSO-011)."""

    NOME = "solucoes-da-camara"
    ORDEM = 65
    TITULO = "Soluções da Câmara"
    SUBTITULO = "Feitas pela nossa equipe, vão além do PortalCMJ e conversam com ele."
    CATALOGO = CatalogoDaCamara


class BlocoDeSolucoesDeTerceiros(BlocoDeSolucoes):
    """Os serviços de fora que ajudam na transparência, cada um com o aviso de que a
    Câmara não responde por ele; o último bloco da capa (CMS-CSO-010)."""

    NOME = "solucoes-de-terceiros"
    ORDEM = 70
    TITULO = "Soluções de Terceiros"
    SUBTITULO = "Colaboram com a transparência da Câmara de Jataí."
    CATALOGO = CatalogoDeTerceiros
