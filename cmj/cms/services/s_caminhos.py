"""Endereços do cms para o despachante (docs/specs/cms/pagina-institucional.md,
CMS-PIN-022, 030 e 031)."""

from django.db.models.functions import Lower

from cmj.cms.models import Caminho, Pagina
from cmj.cms.services.s_despacho import Alvo, ResolvedorDeEndereco


class ResolvedorDeCaminhos(ResolvedorDeEndereco):
    """Acha, numa consulta, o caminho de um endereço e diz o tipo do que ele abre.

    Não confere a leitura: isso é da tela, pelo serviço do registro. O endereço de uma
    seção abre a página de capa dela; a seção sem capa, e a de subsite, têm o tipo da
    apresentação delas.
    """

    TIPO_PAGINA = "pagina"
    TIPO_SECAO = "secao"
    TIPO_MIDIA = Alvo.TIPO_MIDIA
    TIPO_ALBUM = "album"
    TIPO_REDIRECIONAMENTO = "redirecionamento"
    # apresentações cuja seção tem tela própria mesmo com página de capa
    # (docs/specs/cms/subsite.md, CMS-SUB-005)
    COM_TELA_PROPRIA = frozenset({"subsite"})

    def resolver(self, caminho, usuario):
        achado = (
            Caminho.objects.annotate(endereco_minusculo=Lower("endereco"))
            .filter(endereco_minusculo=caminho.lower())
            .select_related("pagina", "secao__capa", "album")
            .first()
        )
        if achado is None:
            return None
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
