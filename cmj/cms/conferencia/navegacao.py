"""Conferência das navegações (docs/specs/cms/navegacao.md, CMS-NAV-060).

Compara, para anônimo, cada navegação do cms com a árvore que o portal atual monta das
classes do sigad. Lê direto no banco, sem HTTP, e não grava nada.

- ``No`` (Value Object): um item de qualquer das duas árvores.
- ``ArvoresDoPortalAtual`` (Repository): o menu e as árvores PNTP, lidos como as tags
  de template do portal atual os leem.
- ``ArvoresDoCms`` (Repository): as mesmas navegações, pelo montador do cms, sem poda.
- ``ConferidorDeNavegacao`` (Strategy): compara as duas, item a item.
"""

from dataclasses import dataclass

from django.contrib.auth.models import AnonymousUser

from cmj.cms.migrador.navegacao import (
    ArvoreDoAcessoAInformacao,
    TransformadorDeNavegacoes,
)
from cmj.cms.models import Caminho
from cmj.cms.services.s_navegacao import MontadorDeNavegacao, PodaNula
from cmj.sigad.models import Classe, RelacionamentoEntreClasses


@dataclass(frozen=True)
class No:
    rotulo: str
    url: str
    filhos: tuple = ()
    # a coluna da categoria no painel de Acesso à Informação
    coluna: int = None


class ArvoresDoPortalAtual:
    MENU = "menu"
    ACESSO = ArvoreDoAcessoAInformacao.CHAVE

    def chaves(self):
        return [
            self.MENU,
            *(chave for chave, *_ in TransformadorDeNavegacoes.PNTP),
            self.ACESSO,
        ]

    def arvore(self, chave):
        """Os nós de primeiro nível da navegação, ou ``None`` se ela não existe."""
        if chave == self.MENU:
            return self._menu(None)
        if chave == self.ACESSO:
            return self._acesso()
        configuracao = {
            c: (filtra,) for c, _t, filtra in TransformadorDeNavegacoes.PNTP
        }
        raiz = Classe.objects.filter(slug=chave).first()
        if raiz is None or not raiz.pntp:
            return None
        filtro = {"pntp_servico": raiz.pntp_servico} if configuracao[chave][0] else {}
        return self._pntp(raiz, filtro, (raiz.id,))

    def _menu(self, pai):
        nos = []
        for classe in Classe.objects.qs_classes_publicas().filter(
            list_in_menu=True, parent=pai
        ):
            titulo = classe.apelido or classe.titulo
            nos.append(
                No(
                    rotulo="" if titulo.startswith("__") else titulo,
                    url=(
                        ""
                        if classe.url_redirect.startswith("__")
                        else f"/{classe.slug}"
                    ),
                    filhos=self._menu(classe),
                )
            )
        return tuple(nos)

    def _acesso(self):
        """O painel de Acesso à Informação como o filtro de template do portal atual o
        lê: a raiz marcada de menor código, as categorias pela coluna, e os níveis de
        baixo pelo código; para o anônimo, só o que é público
        (docs/specs/cms/acesso-informacao.md, CMS-AIN-060)."""
        raiz = (
            Classe.objects.filter(list_in_inf=True, parent__isnull=True)
            .order_by("codigo", "id")
            .first()
        )
        if raiz is None:
            return None
        # pelo número de coluna gravado, como o filtro de hoje, e, no empate, pelo código
        categorias = sorted(
            Classe.objects.qs_classes_publicas().filter(list_in_inf=True, parent=raiz),
            key=lambda c: (c.col_in_inf or 0, c.codigo or 0, c.id),
        )
        return tuple(
            No(
                rotulo=categoria.apelido or categoria.titulo,
                url=f"/{categoria.slug}",
                filhos=self._abaixo_no_acesso(categoria, 2),
                coluna=categoria.col_in_inf or 1,
            )
            for categoria in categorias
        )

    def _abaixo_no_acesso(self, classe, nivel):
        if nivel > ArvoreDoAcessoAInformacao.NIVEIS:
            return ()
        return tuple(
            No(
                rotulo=filha.apelido or filha.titulo,
                url=f"/{filha.slug}",
                filhos=self._abaixo_no_acesso(filha, nivel + 1),
            )
            for filha in Classe.objects.qs_classes_publicas()
            .filter(list_in_inf=True, parent=classe)
            .order_by("codigo", "id")
        )

    def _pntp(self, classe, filtro, linha):
        referenciadas = [
            relacao.referenciada
            for relacao in RelacionamentoEntreClasses.objects.filter(
                referente=classe,
                referenciada__in=Classe.objects.qs_classes_publicas().filter(**filtro),
            )
            .select_related("referenciada")
            .order_by("ordem", "id")
        ]
        filhas = list(classe.childs.qs_pntp().filter(**filtro).order_by("codigo", "id"))
        classes = tuple(
            No(
                rotulo=abaixo.apelido or abaixo.titulo,
                url=f"/{abaixo.slug}",
                filhos=self._pntp(abaixo, filtro, (*linha, abaixo.id)),
            )
            for abaixo in referenciadas + filhas
            if abaixo.id not in linha
        )
        return classes + self._documentos(classe)

    def _documentos(self, classe):
        """Os documentos públicos marcados como PNTP, abaixo das classes, levando à
        página do cms (docs/specs/cms/transparencia.md, CMS-TRA-040)."""
        documentos = list(
            classe.documento_set.public_all_docs()
            .filter(pntp=True)
            .order_by("-public_date", "-created", "id")
            .values_list("id", "titulo")
        )
        if not documentos:
            return ()
        enderecos = dict(
            Caminho.objects.filter(
                canonico=True,
                pagina__origem_papel="sigad.documento",
                pagina__origem_id__in=[pk for pk, _titulo in documentos],
            ).values_list("pagina__origem_id", "endereco")
        )
        return tuple(
            No(rotulo=titulo, url=f"/{enderecos[pk]}" if pk in enderecos else "")
            for pk, titulo in documentos
        )


class ArvoresDoCms:
    def __init__(self, montador=None):
        self.montador = montador or MontadorDeNavegacao(poda=PodaNula())

    def arvore(self, chave):
        prontas = self.montador.prontas(AnonymousUser())
        if chave not in prontas:
            return None
        return self._nos(prontas[chave].itens)

    def _nos(self, itens):
        return tuple(
            No(item.rotulo, item.url, self._nos(item.filhos), item.coluna)
            for item in itens
        )


class ConferidorDeNavegacao:
    CAMADA = "navegacao"
    LIMITE_POR_NAVEGACAO = 20

    def __init__(self, atual=None, cms=None):
        self.atual = atual or ArvoresDoPortalAtual()
        self.cms = cms or ArvoresDoCms()

    def comparar(self, resultado):
        self.redirecionamentos = dict(
            Caminho.objects.exclude(destino="").values_list("endereco", "destino")
        )
        for chave in self.atual.chaves():
            do_atual, do_cms = self.atual.arvore(chave), self.cms.arvore(chave)
            if do_atual is None and do_cms is None:
                continue
            resultado.contar("navegacoes_comparadas")
            if do_atual is None or do_cms is None:
                resultado.diferir(self.CAMADA, chave, "navegacao", "só de um lado")
                continue
            self.diferencas = 0
            self._nivel(chave, do_atual, do_cms, resultado)

    def _nivel(self, onde, do_atual, do_cms, resultado):
        if self.diferencas >= self.LIMITE_POR_NAVEGACAO:
            return
        if len(do_atual) != len(do_cms):
            self.diferencas += 1
            resultado.diferir(
                self.CAMADA, onde, "itens", f"{len(do_atual)} e {len(do_cms)}"
            )
            return
        for posicao, (atual, cms) in enumerate(zip(do_atual, do_cms), start=1):
            aqui = f"{onde}:{posicao}"
            resultado.contar("navegacao_itens_comparados")
            if atual.rotulo.strip() != cms.rotulo.strip():
                self.diferencas += 1
                resultado.diferir(self.CAMADA, aqui, "rotulo")
            if not self._mesmo_endereco(atual.url, cms.url):
                self.diferencas += 1
                resultado.diferir(self.CAMADA, aqui, "endereco")
            if atual.coluna != cms.coluna:
                self.diferencas += 1
                resultado.diferir(
                    self.CAMADA, aqui, "coluna", f"{atual.coluna} e {cms.coluna}"
                )
            self._nivel(aqui, atual.filhos, cms.filhos, resultado)

    def _mesmo_endereco(self, do_atual, do_cms):
        """O item do portal atual aponta o endereço da classe; o do cms, o da seção
        ou, na classe que redireciona, direto o destino."""
        if do_atual == do_cms:
            return True
        return self.redirecionamentos.get(do_atual.lstrip("/")) == do_cms
