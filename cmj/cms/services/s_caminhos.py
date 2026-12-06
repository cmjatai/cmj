"""Endereços do cms para o despachante (docs/specs/cms/pagina-institucional.md,
CMS-PIN-022, 030 e 031).

- ``ResolvedorDeCaminhos`` (Strategy): o caminho de um endereço e o tipo do que ele abre.
- ``NoticiaSobParlamentar`` (Value Object) e ``EnderecosSobParlamentar`` (Query
  Object): o endereço da notícia sob a página do parlamentar
  (docs/specs/cms/parlamentar.md, CMS-PAR-003).
"""

from dataclasses import dataclass

from django.db.models.functions import Length, Lower

from cmj.cms.models import Caminho, Pagina, Secao
from cmj.cms.services.s_apelidos import PrefixoDoPortalAnterior
from cmj.cms.services.s_despacho import Alvo, ResolvedorDeEndereco


@dataclass(frozen=True)
class NoticiaSobParlamentar:
    """A seção do parlamentar e a notícia de um endereço alternativo. Só os números:
    a leitura é conferida pela tela."""

    secao_id: int
    pagina_id: int


class EnderecosSobParlamentar:
    """Acha, em até duas consultas, a notícia cujo endereço vem depois do endereço de
    uma seção de página de parlamentar, como ``parlamentar/<endereço>/<notícia>``. O
    endereço da notícia é qualquer um dos dela: o canônico ou um anterior."""

    def resolver(self, endereco):
        partes = [parte for parte in endereco.lower().split("/") if parte]
        if len(partes) < 2:
            return None
        prefixos = {"/".join(partes[:fim]): fim for fim in range(1, len(partes))}
        da_secao = (
            Caminho.objects.annotate(endereco_minusculo=Lower("endereco"))
            .filter(
                endereco_minusculo__in=prefixos,
                secao__apresentacao=Secao.Apresentacao.PARLAMENTAR,
            )
            .order_by(Length("endereco").desc())
            .values_list("secao_id", "endereco_minusculo")
            .first()
        )
        if da_secao is None:
            return None
        secao_id, prefixo = da_secao
        resto = "/".join(partes[prefixos[prefixo] :])
        pagina_id = (
            Caminho.objects.annotate(endereco_minusculo=Lower("endereco"))
            .filter(endereco_minusculo=resto, pagina__tipo=Pagina.Tipo.NOTICIA)
            .values_list("pagina_id", flat=True)
            .first()
        )
        if pagina_id is None:
            return None
        return NoticiaSobParlamentar(secao_id=secao_id, pagina_id=pagina_id)


class ResolvedorDeCaminhos(ResolvedorDeEndereco):
    """Acha, numa consulta, o caminho de um endereço e diz o tipo do que ele abre.

    Não confere a leitura: isso é da tela, pelo serviço do registro. O endereço de uma
    seção abre a página de capa dela; a seção sem capa, e as de apresentação com tela
    própria, têm o tipo da apresentação delas. O endereço que não é de nenhum caminho
    pode ser o de uma notícia sob a página do parlamentar.
    """

    TIPO_PAGINA = "pagina"
    TIPO_SECAO = "secao"
    TIPO_MIDIA = Alvo.TIPO_MIDIA
    TIPO_ALBUM = "album"
    TIPO_REDIRECIONAMENTO = "redirecionamento"
    TIPO_NOTICIA_SOB_PARLAMENTAR = "parlamentar:noticia"
    # o endereço com o prefixo portal/ do site anterior: o tipo do alvo vem depois
    # (docs/specs/cms/apelidos-erros.md, CMS-APE-003)
    TIPO_ANTERIOR = "anterior"
    # apresentações cuja seção tem tela própria mesmo com página de capa
    # (docs/specs/cms/subsite.md, CMS-SUB-005; parlamentar.md, CMS-PAR-001)
    COM_TELA_PROPRIA = frozenset(
        {Secao.Apresentacao.SUBSITE, Secao.Apresentacao.PARLAMENTAR}
    )

    def __init__(self, sob_parlamentar=None, prefixo=None):
        self.sob_parlamentar = sob_parlamentar or EnderecosSobParlamentar()
        self.prefixo = prefixo or PrefixoDoPortalAnterior()

    def resolver(self, caminho, usuario):
        alvo = self._resolver(caminho)
        if alvo is not None:
            return alvo
        # sem caminho, o endereço com o prefixo portal/ é procurado sem ele; o resto só
        # serve para achar o alvo, e a tela leva ao canônico dele (CMS-APE-003 e 050)
        resto = self.prefixo.resto(caminho)
        interno = self._resolver(resto) if resto else None
        if interno is None:
            return None
        return Alvo(f"{self.TIPO_ANTERIOR}:{interno.tipo}", interno.registro)

    def _resolver(self, caminho):
        achado = (
            Caminho.objects.annotate(endereco_minusculo=Lower("endereco"))
            .filter(endereco_minusculo=caminho.lower())
            .select_related("pagina", "secao__capa", "album")
            .first()
        )
        if achado is None:
            noticia = self.sob_parlamentar.resolver(caminho)
            if noticia is None:
                return None
            return Alvo(self.TIPO_NOTICIA_SOB_PARLAMENTAR, noticia)
        return Alvo(self.tipo_de(achado), achado)

    def tipo_de(self, caminho):
        if caminho.pagina_id:
            return self.tipo_da_pagina(caminho.pagina)
        if caminho.secao_id:
            secao, capa = caminho.secao, caminho.secao.capa
            if capa is None or secao.apresentacao in self.COM_TELA_PROPRIA:
                return self.tipo_da_secao(secao)
            return self.tipo_da_pagina(capa)
        if caminho.midia_id:
            return self.TIPO_MIDIA
        if caminho.album_id:
            return self.TIPO_ALBUM
        return self.TIPO_REDIRECIONAMENTO

    def tipo_da_secao(self, secao):
        """A seção sem capa tem o tipo da apresentação dela: cada parte liga a sua
        (docs/specs/cms/listagem.md, CMS-LIS-005)."""
        return f"{self.TIPO_SECAO}:{secao.apresentacao}"

    def tipo_da_pagina(self, pagina):
        """Só a página do tipo página é desta parte; as demais terão o tipo delas."""
        if pagina.tipo == Pagina.Tipo.PAGINA:
            return self.TIPO_PAGINA
        return f"{self.TIPO_PAGINA}:{pagina.tipo}"
