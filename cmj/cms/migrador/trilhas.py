"""Carga inicial das trilhas de rota (docs/specs/cms/trilhas.md, CMS-TRI-050 a 052).

No portal atual, a trilha de uma tela de fora do CMS vem da classe cujo destino de
redirecionamento é o endereço ou o nome da rota dela. A carga cria, uma vez, o registro
de trilha de cada uma dessas rotas. Só cria o que falta: nunca altera nem recria.
"""

from collections import Counter
from dataclasses import dataclass, field
from urllib.parse import parse_qsl, urlsplit

from django.urls import Resolver404, resolve

from cmj.cms.migrador.origem import LeitorDaOrigem
from cmj.cms.models import ItemDeNavegacao, TrilhaDeRota
from cmj.cms.services.s_navegacao import AlvosDeAtalho
from cmj.cms.services.s_trilha_registro import ROTA, CatalogoDeRotas, ParametrosDeTrilha
from cmj.sigad.models import Classe


@dataclass(frozen=True)
class ResultadoDaCarga:
    simulado: bool
    contagens: dict = field(default_factory=dict)


class CargaInicialDeTrilhas:
    """Builder: monta os registros a partir das classes do sigad."""

    # a âncora preferida é o item que veio da árvore, e não de uma relação
    ORDEM_DAS_NAVEGACOES = (
        "transparencia",
        "institucional",
        "servicos",
        "acesso-rapido",
        "menu",
    )
    PAPEL_DA_ARVORE = "sigad.classe:"
    MARCA_DE_VAZIO = "__"
    # o endereço que cai no conteúdo do CMS não é tela de fora dele
    NAMESPACE_DO_CONTEUDO = "cmj.sigad:"

    def __init__(self, leitor, alvos, catalogo, parametros=None, resolver=resolve):
        self.leitor = leitor
        self.alvos = alvos
        self.catalogo = catalogo
        self.parametros = parametros or ParametrosDeTrilha()
        self.resolver = resolver

    @classmethod
    def from_settings(cls):
        return cls(LeitorDaOrigem(), AlvosDeAtalho.from_settings(), CatalogoDeRotas())

    def executar(self, simular=False):
        contagens = Counter()
        classes = self.leitor.classes()
        por_id = {classe.id: classe for classe in classes}
        ancoras = self._ancoras()
        existentes = set(
            TrilhaDeRota.objects.filter(alcance=ROTA).values_list("nome", "parametros")
        )
        novas = {}
        for classe in sorted(classes, key=lambda c: self._ordem(c, por_id)):
            destino = (classe.url_redirect or "").strip()
            if not destino or destino.startswith(self.MARCA_DE_VAZIO):
                continue
            alvo = self._rota_de(classe, destino)
            if alvo is None:
                contagens["classes_sem_rota"] += 1
                continue
            if alvo in existentes:
                contagens["ja_existentes"] += 1
            elif alvo in novas:
                # mais de uma classe leva à mesma rota: vale a primeira na ordem em
                # que o portal atual as escolhe
                contagens["repetidas"] += 1
            else:
                ancora_id = self._ancora(classe, por_id, ancoras)
                contagens["sem_ancora" if ancora_id is None else "com_ancora"] += 1
                novas[alvo] = TrilhaDeRota(
                    alcance=ROTA, nome=alvo[0], parametros=alvo[1], ancora_id=ancora_id
                )
        contagens["criadas"] = len(novas)
        if novas and not simular:
            TrilhaDeRota.objects.bulk_create(novas.values())
        return ResultadoDaCarga(simulado=simular, contagens=dict(contagens))

    def _ordem(self, classe, por_id):
        raiz = classe
        while raiz.parent_id in por_id:
            raiz = por_id[raiz.parent_id]
        return (not classe.pntp, raiz.codigo or 0, classe.codigo or 0, classe.id)

    def _rota_de(self, classe, destino):
        """O nome da rota e os parâmetros a que a classe leva, ou ``None``."""
        if classe.perfil == Classe.CLASSE_REDIRECT_VIEWS:
            nome, pares = destino.split(",")[0].strip(), {}
        else:
            caminho = self.alvos.classificar(destino).caminho
            if not caminho:
                return None
            partes = urlsplit(caminho)
            if partes.path == "/":
                # a página inicial não tem trilha
                return None
            try:
                achada = self.resolver(partes.path, urlconf=self.catalogo.urlconf)
            except Resolver404:
                return None
            nome = achada.view_name
            pares = {
                **dict(parse_qsl(partes.query)),
                **{chave: str(valor) for chave, valor in achada.kwargs.items()},
            }
        if nome.startswith(self.NAMESPACE_DO_CONTEUDO):
            return None
        if not self.catalogo.existe(ROTA, nome):
            return None
        try:
            return (nome, self.parametros.normalizar(self.parametros.escrever(pares)))
        except ValueError:
            return None

    def _ancoras(self):
        """Por id de classe, o item de navegação preferido que veio dela."""
        ordem = {chave: n for n, chave in enumerate(self.ORDEM_DAS_NAVEGACOES)}
        candidatos = {}
        itens = ItemDeNavegacao.objects.filter(atalho__isnull=False).values_list(
            "pk", "origem_papel", "atalho__origem_id", "navegacao__chave"
        )
        for pk, papel, classe_id, chave in itens:
            peso = (
                not (papel or "").startswith(self.PAPEL_DA_ARVORE),
                ordem.get(chave, len(ordem)),
                pk,
            )
            if classe_id is not None and (
                classe_id not in candidatos or peso < candidatos[classe_id][0]
            ):
                candidatos[classe_id] = (peso, pk)
        return {classe_id: pk for classe_id, (_peso, pk) in candidatos.items()}

    def _ancora(self, classe, por_id, ancoras):
        """O item da própria classe ou, sem ele, o da classe mais próxima acima."""
        atual = classe
        while atual is not None:
            if atual.id in ancoras:
                return ancoras[atual.id]
            atual = por_id.get(atual.parent_id)
        return None
