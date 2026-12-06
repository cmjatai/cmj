"""Conferência da tela de Transparência (docs/specs/cms/transparencia.md, CMS-TRA-050
a 052).

- ``EnderecoNoCms`` (Strategy): para onde leva, no cms, o endereço antigo de um item.
- ``ArvoreDoPortalAtual`` (Adapter): a árvore que o portal atual monta para uma classe,
  lida sem o cache da página, como a lista dos itens finais na ordem da tela do v8.
- ``CartoesDaTela`` (Strategy): os itens finais que a tela do v8 mostra.
- ``ConferidorDaTransparencia``: compara as duas listas e confere, para o anônimo, a
  seção restrita e a seção com destino.

Não grava nada.
"""

from bs4 import BeautifulSoup

from cmj.cms.models import Caminho, Secao
from cmj.cms.services.s_navegacao import AlvosDeAtalho
from cmj.core.templatetags.menus import app_pntp_content
from cmj.sigad.models import Classe


class EnderecoNoCms:
    """O endereço antigo de uma classe conta pelo destino do caminho de
    redirecionamento dele; o de uma seção ou de uma página, pelo endereço canônico
    dela."""

    def da_classe(self, slug):
        caminho = Caminho.objects.filter(endereco__iexact=slug).first()
        if caminho is None:
            return f"/{slug}"
        if caminho.destino:
            return caminho.destino
        alvo = {"secao_id": caminho.secao_id} if caminho.secao_id else None
        if alvo is None and caminho.pagina_id:
            alvo = {"pagina_id": caminho.pagina_id}
        if alvo is None:
            return f"/{slug}"
        canonico = (
            Caminho.objects.filter(canonico=True, **alvo)
            .values_list("endereco", flat=True)
            .first()
        )
        return f"/{canonico or slug}"

    def do_documento(self, documento_id):
        endereco = (
            Caminho.objects.filter(
                canonico=True,
                pagina__origem_papel="sigad.documento",
                pagina__origem_id=documento_id,
            )
            .values_list("endereco", flat=True)
            .first()
        )
        return f"/{endereco}" if endereco else ""


class ArvoreDoPortalAtual:
    """Os itens finais da árvore PNTP de uma classe, pedida pela classe, como a página
    atual a pede, e agrupados como a tela do v8 agrupa: os logo abaixo da raiz
    primeiro, depois os de cada categoria, na ordem da árvore. Os documentos de uma
    classe ficam abaixo dela, depois das classes (CMS-TRA-012 e 040)."""

    def __init__(self, montador=None, enderecos=None):
        self.montador = montador or app_pntp_content
        self.enderecos = enderecos or EnderecoNoCms()

    def finais(self, classe):
        dados = self.montador(classe, "")
        if not dados:
            return []
        itens, raiz = dados["items"], dados["root"]
        filhos = self._filhos(raiz, itens)
        finais = [self._par(filho) for filho in filhos if self._final(filho, itens)]
        for categoria in self._categorias(filhos, itens, (raiz["id"],)):
            finais.extend(
                self._par(filho)
                for filho in self._filhos(categoria, itens)
                if self._final(filho, itens)
            )
        return finais

    def _filhos(self, item, itens):
        if "childs" not in item:
            return []
        return [itens[filho] for filho in item["childs"] if filho in itens] + [
            {"documento": documento} for documento in item["documentos"]
        ]

    def _final(self, filho, itens):
        return "documento" in filho or not self._filhos(filho, itens)

    def _categorias(self, filhos, itens, linha):
        for filho in filhos:
            if self._final(filho, itens) or filho["id"] in linha:
                continue
            yield filho
            yield from self._categorias(
                self._filhos(filho, itens), itens, (*linha, filho["id"])
            )

    def _par(self, filho):
        if "documento" in filho:
            documento = filho["documento"]
            return (
                " ".join(str(documento["titulo"]).split()),
                self.enderecos.do_documento(documento["id"]),
            )
        return (
            " ".join(str(filho["titulo"]).split()),
            self.enderecos.da_classe(filho["slug"].strip("/")),
        )


class CartoesDaTela:
    """Rótulo e endereço de cada cartão da tela do v8, na ordem."""

    SELETOR = "[data-cms=cartao-da-transparencia] > [data-cms=rotulo]"

    def extrair(self, html):
        sopa = BeautifulSoup(html, "html.parser")
        pares = []
        for rotulo in sopa.select(self.SELETOR):
            link = rotulo.find("a")
            pares.append(
                (" ".join(rotulo.get_text(" ").split()), link["href"] if link else "")
            )
        return pares


class ConferidorDaTransparencia:
    CAMADA = "transparencia"
    RAIZ_DO_ACESSO_RAPIDO = "acesso-rapido"

    def __init__(self, coletor, arvore=None, cartoes=None, alvos=None):
        self.coletor = coletor
        self.arvore = arvore or ArvoreDoPortalAtual()
        self.cartoes = cartoes or CartoesDaTela()
        self.alvos = alvos or AlvosDeAtalho.from_settings()

    def secoes(self):
        """As seções de Transparência sem página de capa, com o endereço canônico."""
        return (
            Caminho.objects.filter(
                canonico=True,
                secao__apresentacao=Secao.Apresentacao.TRANSPARENCIA,
                secao__capa__isnull=True,
            )
            .select_related("secao")
            .order_by("endereco")
        )

    def comparar(self, resultado):
        from cmj.cms.conferencia.conferencia import DiferencaEsperada

        # as categorias do Acesso Rápido mostram a árvore da navegação dele, e a página
        # dele, vazia hoje, também (CMS-TRA-017, D1)
        do_acesso_rapido = DiferencaEsperada(
            self.CAMADA,
            "itens",
            "CMS-TRA-017",
            "o Acesso Rápido mostra a árvore da navegação dele",
        )
        publicas = set(
            Secao.service.visiveis(None, Secao.objects.all()).values_list(
                "pk", flat=True
            )
        )
        for caminho in self.secoes():
            secao, endereco = caminho.secao, caminho.endereco
            if endereco.lower().split("/")[0] == self.RAIZ_DO_ACESSO_RAPIDO:
                resultado.aceitas.aceitar(endereco, do_acesso_rapido)
            if secao.pk not in publicas:
                self._restrita(endereco, resultado)
            elif secao.destino:
                self._com_destino(endereco, resultado)
            else:
                self._arvore(secao, endereco, resultado)

    def _restrita(self, endereco, resultado):
        v8 = self.coletor.pedir(endereco, v8=True)
        resultado.contar("transparencia_restritas")
        if v8.status_code != 404:
            resultado.diferir(self.CAMADA, endereco, "acesso", str(v8.status_code))

    def _com_destino(self, endereco, resultado):
        """O endereço completo do próprio portal e o caminho dele são o mesmo destino
        (`migrador.md`, CMS-MIG-055)."""
        atual, v8 = (self.coletor.pedir(endereco, v8=modo) for modo in (False, True))
        resultado.contar("transparencia_com_destino")
        destinos = (atual.headers.get("Location"), v8.headers.get("Location"))
        if v8.status_code not in (301, 302) or self.alvos.classificar(
            destinos[0]
        ) != self.alvos.classificar(destinos[1]):
            resultado.diferir(
                self.CAMADA,
                endereco,
                "destino",
                f"{atual.status_code} {destinos[0]} e {v8.status_code} {destinos[1]}",
            )

    def _arvore(self, secao, endereco, resultado):
        classe = Classe.objects.filter(pk=secao.origem_id).first()
        v8 = self.coletor.pedir(endereco, v8=True)
        resultado.contar("transparencia_secoes_comparadas")
        if v8.status_code != 200 or classe is None:
            resultado.diferir(
                self.CAMADA,
                endereco,
                "codigo",
                f"{v8.status_code}{'' if classe else ', sem a classe de origem'}",
            )
            return
        do_atual = self.arvore.finais(classe)
        do_v8 = self.cartoes.extrair(v8.text)
        resultado.contar("transparencia_itens_no_portal_atual", len(do_atual))
        resultado.contar("transparencia_itens_no_v8", len(do_v8))
        if do_atual != do_v8:
            resultado.diferir(
                self.CAMADA,
                endereco,
                "itens",
                self._detalhe(do_atual, do_v8),
            )

    def _detalhe(self, do_atual, do_v8):
        if len(do_atual) != len(do_v8):
            return f"{len(do_atual)} no portal atual, {len(do_v8)} no v8"
        for posicao, (atual, v8) in enumerate(zip(do_atual, do_v8), start=1):
            if atual != v8:
                return f"item {posicao}: {atual} e {v8}"
        return ""
