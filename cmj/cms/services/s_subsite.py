"""O subsite: uma seção com cara própria (docs/specs/cms/subsite.md).

A tela tem uma moldura, um miolo e uma lista de notícias. A moldura é uma só; o miolo e
a fonte das notícias são peças trocáveis, para que outro tipo de área com cara própria,
como a página de parlamentar, reaproveite a moldura.

- ``TemaDeSubsite`` (Value Object) e ``TemasDeSubsite`` (Registry): a lista fechada de
  temas e o que cada um muda na moldura.
- ``MolduraDoSubsite``, ``MioloPronto`` e ``SubsitePronto`` (Value Objects): os dados já
  prontos para o template.
- ``MioloDaCapa`` (Strategy): o miolo tirado da página de capa da seção.
- ``MontadorDoSubsite`` (Builder): junta a moldura, o miolo e a página de notícias.

Nada aqui recebe a requisição.
"""

from dataclasses import dataclass

from cmj.cms.models import Bloco, Pagina
from cmj.cms.services.s_listagem import (
    ListagemPronta,
    MontadorDaListagem,
    RelacionadasDaSecao,
)
from cmj.cms.services.s_pagina_tela import MontadorDaPagina


@dataclass(frozen=True)
class TemaDeSubsite:
    nome: str
    com_faixa: bool = True


class TemasDeSubsite:
    """A lista fechada de temas. O nome que não está nela vira o padrão: nenhum valor
    do banco chega à tela sem passar por aqui (CMS-SUB-015 e 022).

    ``TEMAS`` são os que a seção grava; ``POR_APRESENTACAO``, os que vêm da
    apresentação da seção, sem nada gravado nela, como o da página de parlamentar
    (docs/specs/cms/parlamentar.md, CMS-PAR-010)."""

    PADRAO = TemaDeSubsite("padrao")
    TEMAS = {
        tema.nome: tema
        for tema in (
            PADRAO,
            # hoje a faixa de capa da Escola do Legislativo fica escondida
            TemaDeSubsite("egel", com_faixa=False),
            TemaDeSubsite("procuradoria-da-mulher"),
        )
    }
    POR_APRESENTACAO = {"parlamentar": TemaDeSubsite("parlamentar")}

    def de(self, nome):
        return self.TEMAS.get(nome, self.PADRAO)

    def da_secao(self, secao):
        return self.POR_APRESENTACAO.get(secao.apresentacao) or self.de(secao.tema)


@dataclass(frozen=True)
class MolduraDoSubsite:
    """O que dá a cara do subsite: o título, o tema e a imagem da faixa de capa."""

    titulo: str
    tema: str
    imagem_de_capa: str = ""


@dataclass(frozen=True)
class MioloPronto:
    """O conteúdo próprio do subsite: os blocos, o texto de apresentação e a imagem
    que ele oferece à faixa de capa."""

    blocos: tuple = ()
    apresentacao: str = ""
    imagem_de_capa: str = ""
    descricao: str = ""


@dataclass(frozen=True)
class SubsitePronto:
    moldura: MolduraDoSubsite
    miolo: MioloPronto
    listagem: ListagemPronta


class MioloDaCapa:
    """O miolo é a página de capa da seção, se o usuário a lê: o texto do próprio
    documento vira a apresentação, e os demais blocos, o conteúdo. Com a faixa de capa,
    a primeira imagem vai para ela e sai do conteúdo (CMS-SUB-011, 012 e 014)."""

    PAPEL_DA_APRESENTACAO = "sigad.documento.texto"

    def __init__(self, da_pagina=None):
        self.da_pagina = da_pagina or MontadorDaPagina()

    def de(self, secao, usuario, com_faixa):
        if not secao.capa_id:
            return MioloPronto()
        capa = (
            Pagina.service.visiveis(usuario, Pagina.objects.filter(pk=secao.capa_id))
            .select_related("secao")
            .first()
        )
        if capa is None:
            return MioloPronto()
        pronta = self.da_pagina.montar(capa, usuario, com_trilha=False)
        apresentacao, imagem_de_capa, blocos = "", "", []
        for bloco in pronta.blocos:
            if (
                bloco.papel == self.PAPEL_DA_APRESENTACAO
                and bloco.tipo == Bloco.Tipo.TEXTO
                and not apresentacao
            ):
                apresentacao = bloco.texto
            elif com_faixa and bloco.tipo == Bloco.Tipo.IMAGEM and not imagem_de_capa:
                imagem_de_capa = bloco.imagem.original
            else:
                blocos.append(bloco)
        return MioloPronto(
            blocos=tuple(blocos),
            apresentacao=apresentacao,
            imagem_de_capa=imagem_de_capa,
            descricao=pronta.resumo,
        )


class MontadorDoSubsite:
    """Monta a tela do subsite. O miolo e a fonte das notícias vêm de fora: os padrões
    são a página de capa e as notícias relacionadas à seção."""

    def __init__(self, miolo=None, noticias=None, temas=None):
        self.miolo = miolo or MioloDaCapa()
        self.noticias = noticias or MontadorDaListagem(lista=RelacionadasDaSecao())
        self.temas = temas or TemasDeSubsite()

    def montar(self, secao, usuario, numero=None, endereco=""):
        tema = self.temas.da_secao(secao)
        miolo = self.miolo.de(secao, usuario, tema.com_faixa)
        return SubsitePronto(
            moldura=MolduraDoSubsite(
                titulo=secao.titulo,
                tema=tema.nome,
                imagem_de_capa=miolo.imagem_de_capa,
            ),
            miolo=miolo,
            listagem=self.noticias.montar(secao, usuario, numero, endereco=endereco),
        )
