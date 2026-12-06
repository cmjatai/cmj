"""Projeções: o que o migrador gravaria no cms (docs/specs/cms/migrador.md,
CMS-MIG-021 e 025).

Value Objects imutáveis. A impressão digital de uma projeção inclui a versão do
transformador: mudar o código que gera a projeção muda a digital e faz regravar.
"""

import hashlib
from dataclasses import astuple, dataclass

# 3: a navegação ganhou atalho de raiz; o código anterior apagaria esses atalhos
# 4: notícias, ligações com parlamentares e matérias e apelidos do portal anterior
# 5: bloco de incorporação, das partes de vídeo e de áudio
# 6: bloco de arquivo
# 7: bloco de galeria, itens, álbum e mídia de álbum
# 11: página de vídeo, registro do vídeo do canal e seção da página de classe de
#     redirecionamento
# 12: página de áudio e a seção da rádio como pública
# 13: o álbum do acervo como unidade de cópia, com o caminho dele
# 14: subtítulo do atalho em HTML, sem corte, e os documentos marcados como PNTP como
#     itens das navegações (docs/specs/cms/transparencia.md, CMS-TRA-040 e D6)
VERSAO_DO_TRANSFORMADOR = 14


class SeloDaVersao:
    """Junta a versão do transformador à impressão digital de origem. Assim, mudar a
    versão faz de todo agregado um candidato, mesmo sem mudança no sigad (CMS-MIG-021),
    e ainda dá para saber se a origem mudou ou se foi só o transformador."""

    def __init__(self, versao=None):
        self.versao = VERSAO_DO_TRANSFORMADOR if versao is None else versao

    def selar(self, digital):
        return f"v{self.versao}:{digital}"

    def mesma_origem(self, selada_a, selada_b):
        return (selada_a or "").partition(":")[2] == (selada_b or "").partition(":")[2]


class Projecao:
    def digital(self):
        texto = repr((VERSAO_DO_TRANSFORMADOR, type(self).__name__, astuple(self)))
        return hashlib.md5(texto.encode(), usedforsecurity=False).hexdigest()


@dataclass(frozen=True)
class ProjecaoDeSecao(Projecao):
    origem_id: int
    pai_origem_id: int
    titulo: str
    rotulo: str
    subtitulo: str
    descricao: str
    ordem: int
    visibilidade: int
    visibilidade_efetiva: int
    apresentacao: str
    tipo_padrao: str
    tema: str
    destino: str
    parlamentar_id: int
    endereco: str
    owner_id: int
    created: object


@dataclass(frozen=True)
class ProjecaoDeVersao(Projecao):
    origem_id: int
    arquivo: str
    tipo_conteudo: str
    owner_id: int
    created: object


@dataclass(frozen=True)
class ProjecaoDeAlbum(Projecao):
    """Álbum do acervo, com a seção ainda pelo id da classe de origem."""

    origem_id: int
    titulo: str
    descricao: str
    data: object
    secao_origem_id: int
    owner_id: int
    created: object


@dataclass(frozen=True)
class ProjecaoDeMidia(Projecao):
    origem_id: int
    parte_id: int
    titulo: str
    descricao: str
    credito: str
    endereco: str
    owner_id: int
    created: object
    versoes: tuple = ()
    apelido: str = ""
    album: ProjecaoDeAlbum = None
    ordem: int = 0


@dataclass(frozen=True)
class ProjecaoDeAcervo(Projecao):
    """O álbum inteiro, como unidade de cópia: o álbum, o endereço dele e as mídias,
    na ordem (docs/specs/cms/acervo.md, CMS-ACV-005)."""

    album: ProjecaoDeAlbum
    endereco: str
    midias: tuple = ()


@dataclass(frozen=True)
class ProjecaoDeItemDeGaleria(Projecao):
    """Citação de uma mídia por um bloco de galeria. ``endereco`` é o da citação."""

    origem_id: int
    ordem: int
    titulo: str
    descricao: str
    autor: str
    endereco: str
    midia: ProjecaoDeMidia


@dataclass(frozen=True)
class ProjecaoDeBloco(Projecao):
    origem_papel: str
    origem_id: int
    ordem: int
    tipo: str
    largura: str
    titulo: str = ""
    descricao: str = ""
    autor: str = ""
    texto: str = ""
    alinhamento: str = ""
    midia: ProjecaoDeMidia = None
    endereco: str = ""
    video_id: int = None
    itens: tuple = ()


@dataclass(frozen=True)
class ProjecaoDePagina(Projecao):
    origem_id: int
    secao_origem_id: int
    tipo: str
    titulo: str
    descricao: str
    autor: str
    visibilidade: int
    inicio: object
    fim: object
    listar: bool
    envio: str
    owner_id: int
    created: object
    endereco: str
    blocos: tuple = ()
    parlamentares: tuple = ()
    materias: tuple = ()
    secoes_relacionadas: tuple = ()
    apelido: str = ""
    video_id: int = None


@dataclass(frozen=True)
class ProjecaoDeRegra(Projecao):
    """Regra de acesso de leitor, com o alvo ainda pelo id de origem."""

    origem_papel: str
    origem_id: int
    usuario_id: int
    classe_id: int
    documento_id: int
    owner_id: int
    created: object


@dataclass(frozen=True)
class ProjecaoDeNavegacao(Projecao):
    """``raiz_origem_id`` é a classe cujo atalho é a raiz da navegação, quando há."""

    chave: str
    titulo: str
    origem_id: int
    raiz_origem_id: int = None


@dataclass(frozen=True)
class ProjecaoDeAtalho(Projecao):
    """Atalho de uma classe ou de um documento, com a seção ou a página ainda pelo id
    de origem."""

    origem_id: int
    rotulo: str
    subtitulo: str
    descricao: str
    icone: str
    codigo_de_transparencia: str
    secao_origem_id: int
    caminho: str
    externo: str
    owner_id: int
    created: object
    origem_papel: str = "sigad.classe.atalho"
    pagina_origem_id: int = None

    @property
    def origem(self):
        return (self.origem_papel, self.origem_id)


@dataclass(frozen=True)
class ProjecaoDeItem(Projecao):
    """Item de navegação. ``pai`` é a origem, papel e id, do item de cima, e o atalho é
    achado por ``atalho_papel`` e ``atalho_origem_id``."""

    chave: str
    origem_papel: str
    origem_id: int
    pai: tuple
    ordem: int
    tipo: str
    atalho_origem_id: int
    rotulo: str
    ativo: bool
    coluna: int
    owner_id: int
    created: object
    atalho_papel: str = "sigad.classe.atalho"

    @property
    def origem(self):
        return (self.origem_papel, self.origem_id)

    @property
    def atalho(self):
        if self.atalho_origem_id is None:
            return None
        return (self.atalho_papel, self.atalho_origem_id)


@dataclass(frozen=True)
class ProjecaoDeRedirecionamento(Projecao):
    origem_id: int
    endereco: str
    destino: str


@dataclass(frozen=True)
class PlanoDeNavegacao:
    """O que a cópia das navegações gravaria: os itens vêm com o pai antes do filho."""

    navegacoes: tuple = ()
    atalhos: tuple = ()
    itens: tuple = ()
    redirecionamentos: tuple = ()


@dataclass(frozen=True)
class ProjecaoDeDestaque(Projecao):
    """Destaque de uma caixa de publicação, achado pela chave dela."""

    chave: str
    titulo: str
    origem_id: int


@dataclass(frozen=True)
class ProjecaoDeItemDeDestaque(Projecao):
    """Documento de uma caixa, com a página ainda pelo id de origem. ``posicao`` é a
    ordem na caixa; a ordem gravada é renumerada de um em um pelas páginas achadas."""

    origem_id: int
    chave: str
    documento_id: int
    posicao: int


@dataclass(frozen=True)
class PlanoDeDestaques:
    """O que a cópia dos destaques gravaria: os itens de cada destaque, na ordem."""

    destaques: tuple = ()
    itens: tuple = ()

    def itens_de(self, chave):
        return tuple(item for item in self.itens if item.chave == chave)
