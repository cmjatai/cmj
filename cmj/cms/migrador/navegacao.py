"""Das marcações das classes do sigad para as navegações do cms
(docs/specs/cms/navegacao.md, CMS-NAV-010 a 034; docs/specs/cms/transparencia.md,
CMS-TRA-040 e 041).

- ``ArvoreDoMenu``, ``ArvorePntp`` e ``ArvoreDoAcessoAInformacao`` (Strategy): quais
  classes ficam sob cada classe, em cada navegação, como o portal atual as lê.
- ``DocumentosPntp`` e ``SemDocumentos`` (Strategy e Null Object): os documentos que
  ficam sob cada classe, na árvore PNTP.
- ``TransformadorDeNavegacoes`` (Builder): gera o plano, com navegações, atalhos, itens
  e caminhos de redirecionamento.
"""

from collections import defaultdict
from dataclasses import dataclass

from cmj.cms.migrador.projecao import (
    PlanoDeNavegacao,
    ProjecaoDeAtalho,
    ProjecaoDeItem,
    ProjecaoDeNavegacao,
    ProjecaoDeRedirecionamento,
)
from cmj.cms.services.s_navegacao import ATALHO, CABECALHO, GRUPO, SEPARADOR
from cmj.sigad.models import Classe

MARCA_DE_VAZIO = "__"


@dataclass(frozen=True)
class Galho:
    """Uma classe sob outra, numa navegação, e de onde o item vem."""

    classe: object
    origem_papel: str
    origem_id: int


class SemDocumentos:
    """Null Object: a árvore que não tem documentos, como o menu geral."""

    def sob(self, classe):
        return ()


class DocumentosPntp:
    """Os documentos públicos marcados como PNTP de cada classe, na ordem em que a
    página atual os lista: da publicação mais nova para a mais antiga (CMS-TRA-040)."""

    def __init__(self, documentos):
        self.por_classe = defaultdict(list)
        for documento in documentos:
            self.por_classe[documento["classe_id"]].append(documento)

    def sob(self, classe):
        return tuple(self.por_classe.get(classe.id, ())) if classe else ()


class ArvoreDoMenu:
    """O menu geral: as classes marcadas para o menu, a partir das raízes marcadas; a
    filha entra quando também está marcada (CMS-NAV-020)."""

    CHAVE = "menu"
    TITULO = "Menu geral"
    FORA = (
        "fora_da_arvore_do_menu",
        "A classe está marcada para o menu e o pai dela não está.",
    )

    documentos = SemDocumentos()

    def __init__(self, classes):
        self.filhas = defaultdict(list)
        for classe in sorted(classes, key=lambda c: (c.codigo or 0, c.id)):
            if classe.list_in_menu:
                self.filhas[classe.parent_id].append(classe)
        self.marcadas = [classe for classe in classes if classe.list_in_menu]

    @property
    def raiz_id(self):
        return 0

    def existe(self):
        return True

    def sob(self, classe):
        pai_id = classe.id if classe is not None else None
        return [
            Galho(filha, f"sigad.classe:{self.CHAVE}", filha.id)
            for filha in self.filhas[pai_id]
        ]

    def coluna(self, classe, nivel):
        return None


class ArvoreDoAcessoAInformacao:
    """O painel de Acesso à Informação: as classes marcadas para ele, a partir da raiz
    marcada de menor código, só pela relação de pai e filha, até o terceiro nível. Entre
    as categorias, a ordem é a do número de coluna, como está gravado, e, no empate, a
    do código; nos outros níveis, a do código. A categoria sem número, o zero, fica na
    coluna 1 (docs/specs/cms/acesso-informacao.md, CMS-AIN-010 a 014). A navegação não
    tem atalho de raiz nem origem própria: a raiz é a da Transparência."""

    CHAVE = "acesso-a-informacao"
    TITULO = "Acesso à Informação"
    NIVEIS = 3
    COLUNA_PADRAO = 1
    FORA = (
        "fora_da_arvore_do_acesso",
        "A classe está marcada para o Acesso à Informação e o pai dela não está.",
    )

    documentos = SemDocumentos()

    def __init__(self, classes):
        marcadas = sorted(
            (classe for classe in classes if classe.list_in_inf),
            key=lambda c: (c.codigo or 0, c.id),
        )
        raizes = [classe for classe in marcadas if classe.parent_id is None]
        self.origem = raizes[0] if raizes else None
        self.filhas = defaultdict(list)
        for classe in marcadas:
            self.filhas[classe.parent_id].append(classe)
        self.niveis = {}
        if self.origem is not None:
            self.filhas[self.origem.id].sort(
                key=lambda c: (c.col_in_inf or 0, c.codigo or 0, c.id)
            )
            self._medir(self.origem, 0)
        self.marcadas = [classe for classe in marcadas if classe is not self.origem]

    def _medir(self, classe, nivel):
        self.niveis[classe.id] = nivel
        if nivel < self.NIVEIS:
            for filha in self.filhas[classe.id]:
                if filha.id not in self.niveis:
                    self._medir(filha, nivel + 1)

    def _coluna(self, classe):
        return classe.col_in_inf or self.COLUNA_PADRAO

    @property
    def raiz_id(self):
        return None

    def existe(self):
        return self.origem is not None

    def sob(self, classe):
        classe = classe or self.origem
        if self.niveis.get(classe.id, self.NIVEIS) >= self.NIVEIS:
            # a classe mais funda que o terceiro nível não vira item (CMS-AIN-014)
            return []
        return [
            Galho(filha, f"sigad.classe:{self.CHAVE}", filha.id)
            for filha in self.filhas[classe.id]
        ]

    def coluna(self, classe, nivel):
        return self._coluna(classe) if nivel == 1 else None


class ArvorePntp:
    """A árvore PNTP de uma classe raiz, como a página atual a monta: sob cada classe,
    primeiro as ligadas a ela por relação, na ordem da relação, depois as filhas
    marcadas como PNTP, na ordem do código (CMS-NAV-030). ``filtra_ramo`` diz se só
    entram as classes do mesmo ramo, de serviço ou não, da raiz: o Acesso Rápido é lido
    pelo endereço, sem esse filtro."""

    def __init__(
        self,
        chave,
        titulo,
        classes,
        relacoes,
        filtra_ramo=True,
        documentos=None,
    ):
        self.CHAVE, self.TITULO = chave, titulo
        self.documentos = documentos or SemDocumentos()
        self.por_id = {classe.id: classe for classe in classes}
        self.raiz = next((c for c in classes if c.slug == chave), None)
        self.ramo = self.raiz.pntp_servico if self.raiz and filtra_ramo else None
        self.filhas = defaultdict(list)
        for classe in sorted(classes, key=lambda c: (c.codigo or 0, c.id)):
            if classe.pntp and self._do_ramo(classe):
                self.filhas[classe.parent_id].append(classe)
        self.relacoes = defaultdict(list)
        for relacao in sorted(relacoes, key=lambda r: (r["ordem"], r["id"])):
            self.relacoes[relacao["referente_id"]].append(relacao)

    def _do_ramo(self, classe):
        return self.ramo is None or classe.pntp_servico == self.ramo

    @property
    def raiz_id(self):
        return self.raiz.id if self.raiz else None

    def existe(self):
        """Só a classe marcada como PNTP é raiz de uma árvore, como na página atual."""
        return self.raiz is not None and bool(self.raiz.pntp)

    def sob(self, classe):
        classe = classe or self.raiz
        galhos = []
        for relacao in self.relacoes[classe.id]:
            referenciada = self.por_id.get(relacao["referenciada_id"])
            if referenciada is not None and self._do_ramo(referenciada):
                galhos.append(
                    Galho(referenciada, f"sigad.relacao:{self.CHAVE}", relacao["id"])
                )
        galhos.extend(
            Galho(filha, f"sigad.classe:{self.CHAVE}", filha.id)
            for filha in self.filhas[classe.id]
        )
        return galhos

    def coluna(self, classe, nivel):
        """A coluna do painel de Acesso à Informação fica só na navegação dele
        (docs/specs/cms/acesso-informacao.md, CMS-AIN-003)."""
        return None


class TransformadorDeNavegacoes:
    PAPEL = "sigad.classe.navegacao"
    PAPEL_DE_ATALHO = "sigad.classe.atalho"
    PAPEL_DE_ATALHO_DE_DOCUMENTO = "sigad.documento.atalho"
    PAPEL_DE_NAVEGACAO = "sigad.navegacao"
    PAPEIS_DE_ITEM = ("sigad.classe:", "sigad.relacao:", "sigad.documento:")
    # chave, título, só o ramo da raiz
    PNTP = (
        ("transparencia", "Transparência", True),
        ("acesso-rapido", "Acesso Rápido", False),
        ("servicos", "Serviços", True),
        ("institucional", "Institucional", True),
    )

    def __init__(self, politica, alvos, enderecos, relator):
        self.politica = politica
        self.alvos = alvos
        self.enderecos = enderecos
        self.relator = relator

    def arvores(self, classes, relacoes, documentos=()):
        pntp = DocumentosPntp(documentos)
        return [
            ArvoreDoMenu(classes),
            *(
                ArvorePntp(chave, titulo, classes, relacoes, filtra, pntp)
                for chave, titulo, filtra in self.PNTP
            ),
            ArvoreDoAcessoAInformacao(classes),
        ]

    def projetar(self, classes, relacoes, secao_de, documentos=()):
        self.secao_de = secao_de
        self.atalhos, self.sem_atalho = {}, set()
        self.atalhos_de_documento = {}
        navegacoes, itens = [], []
        for arvore in self.arvores(classes, relacoes, documentos):
            if not arvore.existe():
                continue
            navegacoes.append(
                ProjecaoDeNavegacao(
                    arvore.CHAVE, arvore.TITULO, arvore.raiz_id, self._raiz(arvore)
                )
            )
            vistos = set()
            self._galhos(arvore, None, None, (), 1, vistos, itens)
            if hasattr(arvore, "marcadas"):
                self._fora_da_arvore(arvore, vistos)
        return PlanoDeNavegacao(
            navegacoes=tuple(navegacoes),
            atalhos=(
                *self.atalhos.values(),
                *self.atalhos_de_documento.values(),
            ),
            itens=tuple(itens),
            redirecionamentos=tuple(self._redirecionamentos(classes)),
        )

    def _raiz(self, arvore):
        """A classe raiz de uma árvore PNTP dá o atalho de raiz da navegação: é o nível
        dela na trilha (CMS-NAV-035). O menu geral não tem raiz."""
        raiz = getattr(arvore, "raiz", None)
        if raiz is None or self._atalho(raiz) is None:
            return None
        return raiz.id

    # --- itens ---------------------------------------------------------------------

    def _galhos(self, arvore, classe, pai, linha, nivel, vistos, itens):
        ordem = 0
        for galho in arvore.sob(classe):
            filha = galho.classe
            origem = (galho.origem_papel, galho.origem_id)
            if filha.id in linha:
                # a classe não se repete na própria linha de ascendentes
                continue
            if origem in vistos:
                self.relator.divergir(
                    "item_repetido",
                    self.PAPEL,
                    filha.id,
                    "A classe aparece mais de uma vez pela mesma origem.",
                )
                continue
            abaixo = arvore.sob(filha) or arvore.documentos.sob(filha)
            tipo = self._tipo(filha, bool(abaixo))
            if tipo == ATALHO and self._atalho(filha) is None:
                continue
            ordem += 1
            vistos.add(origem)
            itens.append(
                ProjecaoDeItem(
                    chave=arvore.CHAVE,
                    origem_papel=galho.origem_papel,
                    origem_id=galho.origem_id,
                    pai=pai,
                    ordem=ordem,
                    tipo=tipo,
                    atalho_origem_id=filha.id if tipo == ATALHO else None,
                    rotulo=self._rotulo(filha) if tipo in (GRUPO, CABECALHO) else "",
                    ativo=filha.visibilidade == Classe.STATUS_PUBLIC,
                    coluna=arvore.coluna(filha, nivel),
                    owner_id=filha.owner_id,
                    created=filha.created,
                )
            )
            if tipo != SEPARADOR:
                self._galhos(
                    arvore, filha, origem, (*linha, filha.id), nivel + 1, vistos, itens
                )
        self._documentos(
            arvore, classe or getattr(arvore, "raiz", None), pai, ordem, vistos, itens
        )

    def _documentos(self, arvore, classe, pai, ordem, vistos, itens):
        """Os documentos da classe, logo abaixo do item dela e depois das classes. Na
        navegação em que a classe aparece mais de uma vez, eles ficam só sob a primeira
        (CMS-TRA-040)."""
        papel = f"sigad.documento:{arvore.CHAVE}"
        for documento in arvore.documentos.sob(classe):
            origem = (papel, documento["id"])
            if origem in vistos:
                continue
            vistos.add(origem)
            ordem += 1
            self._atalho_do_documento(documento)
            itens.append(
                ProjecaoDeItem(
                    chave=arvore.CHAVE,
                    origem_papel=papel,
                    origem_id=documento["id"],
                    pai=pai,
                    ordem=ordem,
                    tipo=ATALHO,
                    atalho_origem_id=documento["id"],
                    rotulo="",
                    ativo=True,
                    coluna=None,
                    owner_id=documento["owner_id"],
                    created=documento["created"],
                    atalho_papel=self.PAPEL_DE_ATALHO_DE_DOCUMENTO,
                )
            )

    def _atalho_do_documento(self, documento):
        """O atalho de um documento aponta a página dele: a leitura é conferida a cada
        pedido, e nenhum endereço é copiado (CMS-TRA-067)."""
        if documento["id"] not in self.atalhos_de_documento:
            self.atalhos_de_documento[documento["id"]] = ProjecaoDeAtalho(
                origem_id=documento["id"],
                rotulo=self.politica.texto(documento["titulo"])[:250],
                subtitulo="",
                descricao=self.politica.html(documento["descricao"]),
                icone=self.politica.texto(documento["icon_doc"])[:50],
                codigo_de_transparencia="",
                secao_origem_id=None,
                caminho="",
                externo="",
                owner_id=documento["owner_id"],
                created=documento["created"],
                origem_papel=self.PAPEL_DE_ATALHO_DE_DOCUMENTO,
                pagina_origem_id=documento["id"],
            )

    def _tipo(self, classe, tem_filhas):
        if (classe.titulo or "").startswith(MARCA_DE_VAZIO):
            return SEPARADOR
        if (classe.url_redirect or "").startswith(MARCA_DE_VAZIO):
            return GRUPO if tem_filhas else CABECALHO
        return ATALHO

    def _rotulo(self, classe):
        return self.politica.texto(classe.apelido or classe.titulo)[:250]

    def _fora_da_arvore(self, arvore, vistos):
        """A classe marcada que a árvore não alcança sai como divergência: no menu e no
        painel de Acesso à Informação (CMS-NAV-023, CMS-AIN-014)."""
        alcancadas = {origem_id for _papel, origem_id in vistos}
        tipo, frase = arvore.FORA
        for classe in arvore.marcadas:
            if classe.id not in alcancadas and self._alcancavel(classe):
                self.relator.divergir(tipo, self.PAPEL, classe.id, frase)

    def _alcancavel(self, classe):
        """A que ficou de fora por não ter atalho já saiu noutra divergência."""
        return classe.id not in self.sem_atalho

    # --- atalhos -------------------------------------------------------------------

    def _atalho(self, classe):
        if classe.id in self.atalhos:
            return self.atalhos[classe.id]
        if classe.id in self.sem_atalho:
            return None
        secao_origem_id, alvo = None, None
        if classe.perfil == Classe.CLASSE_REDIRECT_VIEWS:
            return self._recusar(
                classe, "item_de_rota", "A classe leva a uma rota: vira trilha."
            )
        if self.secao_de.get(classe.id) == classe.id:
            secao_origem_id = classe.id
            destino = classe.url_redirect or ""
            if destino and not destino.startswith(MARCA_DE_VAZIO):
                self.relator.divergir(
                    "secao_com_redirecionamento",
                    self.PAPEL,
                    classe.id,
                    "A seção tem destino de redirecionamento.",
                )
        else:
            alvo = self.alvos.classificar(classe.url_redirect)
            if not alvo.valido:
                return self._recusar(
                    classe,
                    "destino_invalido",
                    "O destino não é caminho do portal nem endereço http.",
                )
        self.atalhos[classe.id] = ProjecaoDeAtalho(
            origem_id=classe.id,
            rotulo=self._rotulo(classe),
            # HTML saneado e sem corte (docs/specs/cms/transparencia.md, D6)
            subtitulo=self.politica.html(classe.subtitle),
            descricao=self.politica.html(classe.descricao),
            icone=self.politica.texto(classe.icon_classe)[:50],
            codigo_de_transparencia=self.politica.texto(classe.atricon)[:60],
            secao_origem_id=secao_origem_id,
            caminho=alvo.caminho if alvo else "",
            externo=alvo.externo if alvo else "",
            owner_id=classe.owner_id,
            created=classe.created,
        )
        return self.atalhos[classe.id]

    def _recusar(self, classe, tipo, frase):
        self.sem_atalho.add(classe.id)
        self.relator.divergir(tipo, self.PAPEL, classe.id, frase)
        return None

    # --- redirecionamentos ---------------------------------------------------------

    def _redirecionamentos(self, classes):
        """A classe pública de redirecionamento por endereço deixa, no endereço dela,
        um caminho de redirecionamento para o destino (CMS-NAV-013)."""
        for classe in classes:
            if (
                classe.perfil != Classe.CLASSE_REDIRECT
                or classe.visibilidade != Classe.STATUS_PUBLIC
            ):
                continue
            alvo = self.alvos.classificar(classe.url_redirect)
            if not alvo.valido:
                if classe.id not in self.sem_atalho:
                    self._recusar(
                        classe,
                        "destino_invalido",
                        "O destino não é caminho do portal nem endereço http.",
                    )
                continue
            motivo = self.enderecos.motivo_da_recusa(classe.slug or "")
            if motivo:
                self.relator.divergir(
                    "endereco_recusado", self.PAPEL, classe.id, motivo
                )
                continue
            yield ProjecaoDeRedirecionamento(
                origem_id=classe.id,
                endereco=classe.slug,
                destino=alvo.caminho or alvo.externo,
            )
