"""Registro de trilha: parâmetros, catálogo de rotas e serviço do model
(docs/specs/cms/trilhas.md, CMS-TRI-001 a 004, 030 e 031).

- ``ParametrosDeTrilha``: a forma ``chave=valor`` dos parâmetros de um registro.
- ``CatalogoDeRotas`` (Repository): as rotas e os namespaces do portal.
- ``ServicoDaTrilhaDeRota``: o contrato do serviço do registro.

Este módulo é importado pelo model: não importa models nem o v8.
"""

from django.core.exceptions import ValidationError
from django.urls import get_resolver

from cmj.cms.services.s_base import ServicoDoCms

ROTA, NAMESPACE = "rota", "namespace"


class ParametrosDeTrilha:
    """Os parâmetros de um registro são pares ``chave=valor`` ligados por ``&``. São só
    comparados com os da requisição, por igualdade: nada neles é interpretado."""

    def ler(self, texto):
        """Os pares do texto; ``ValueError`` quando algum não tem a forma."""
        pares = {}
        for parte in filter(None, (texto or "").strip().split("&")):
            chave, sinal, valor = parte.partition("=")
            chave, valor = chave.strip(), valor.strip()
            if not sinal or not chave or not valor:
                raise ValueError(parte)
            pares[chave] = valor
        return pares

    def escrever(self, pares):
        return "&".join(f"{chave}={valor}" for chave, valor in sorted(pares.items()))

    def normalizar(self, texto):
        return self.escrever(self.ler(texto))


class CatalogoDeRotas:
    """As rotas nomeadas e os namespaces do portal, lidos do conjunto de rotas da
    troca de portal, que contém todas. Lido uma vez por processo."""

    URLCONF = "cmj.v8.urls_raiz"
    # o que não é tela: a administração do Django e a API
    FORA_DAS_PAGINAS = ("admin:", "sapl.api:", "djdt:")
    _lido = None

    def __init__(self, urlconf=None):
        self.urlconf = urlconf or self.URLCONF

    def _ler(self):
        if type(self)._lido is None or type(self)._lido[0] != self.urlconf:
            rotas, namespaces = set(), set()
            self._andar(get_resolver(self.urlconf), "", rotas, namespaces)
            type(self)._lido = (self.urlconf, frozenset(rotas), frozenset(namespaces))
        return type(self)._lido

    def _andar(self, resolver, prefixo, rotas, namespaces):
        for nome in resolver.reverse_dict:
            if isinstance(nome, str):
                rotas.add(prefixo + nome)
        for namespace, (_padrao, abaixo) in resolver.namespace_dict.items():
            namespaces.add(prefixo + namespace)
            self._andar(abaixo, f"{prefixo}{namespace}:", rotas, namespaces)

    def rotas(self):
        return self._ler()[1]

    def namespaces(self):
        return self._ler()[2]

    def existe(self, alcance, nome):
        return nome in (self.rotas() if alcance == ROTA else self.namespaces())

    def rotas_de_pagina(self):
        return sorted(
            rota for rota in self.rotas() if not rota.startswith(self.FORA_DAS_PAGINAS)
        )

    def namespaces_de_pagina(self):
        return sorted(
            namespace
            for namespace in self.namespaces()
            if not f"{namespace}:".startswith(self.FORA_DAS_PAGINAS)
        )


class ServicoDaTrilhaDeRota(ServicoDoCms):
    """O registro de trilha é próprio do cms: é gravado pela tela administrativa mesmo
    com o cms em somente leitura (CMS-TRI-004). Quem pode é quem tem a permissão do
    model, que só o grupo de estrutura recebe; aqui fica a validação."""

    proprio_do_cms = True

    def __init__(self, estado=None, catalogo=None, parametros=None):
        super().__init__(estado)
        self.catalogo = catalogo or CatalogoDeRotas()
        self.parametros = parametros or ParametrosDeTrilha()

    def validar_no_model(self, usuario, obj, relacoes, criando):
        erros = {}
        if obj.alcance not in (ROTA, NAMESPACE):
            erros["alcance"] = "Escolha rota ou namespace."
        elif not self.catalogo.existe(obj.alcance, obj.nome):
            erros["nome"] = "Não há rota nem namespace com esse nome no portal."
        try:
            obj.parametros = self.parametros.normalizar(obj.parametros)
        except ValueError:
            erros["parametros"] = "Use pares chave=valor, ligados por &."
        if obj.alcance == NAMESPACE and obj.parametros:
            erros["parametros"] = "O registro de namespace não tem parâmetros."
        if erros:
            raise ValidationError(erros)
        obj.rotulo = (obj.rotulo or "").strip()
