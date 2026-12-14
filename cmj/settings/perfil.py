"""Perfil de implantação: o que cada servidor do PortalCMJ põe no ar
(docs/specs/infra/perfis.md).

As settings, o ``cmj/celery.py`` e o ``cmj/asgi.py`` escrevem cada lista inteira e pedem ao
``PERFIL`` a parte que vale neste servidor. Ele é escolhido uma vez, na importação das
settings: nenhuma view, signal ou task o consulta.

Este módulo não importa Django nem model: é lido antes dos dois.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import ClassVar

from .zenv import config


class PerfilInvalido(ValueError):
    """O ambiente pede um perfil que não existe, não traz uma variável que o perfil exige, ou
    o perfil cita um item que o código não tem mais. O portal não sobe."""


class Recorte:
    """Strategy: que parte de uma lista das settings vale num perfil."""

    def __init__(self, *itens):
        self.itens = itens

    def fica(self, item):
        raise NotImplementedError

    def aplicar(self, valores):
        """Template Method: devolve a parte que fica, no mesmo tipo e na mesma ordem. De um
        dicionário, recorta as chaves."""
        self.conferir(valores)
        if isinstance(valores, dict):
            return {chave: valores[chave] for chave in valores if self.fica(chave)}
        return type(valores)(valor for valor in valores if self.fica(valor))

    def conferir(self, valores):
        """Um item que mudou de nome escaparia do recorte (INFRA-PRF-004)."""
        ausentes = [item for item in self.itens if item not in valores]
        if ausentes:
            raise PerfilInvalido(
                f"O perfil de implantação cita o que o código não tem: {ausentes}."
            )


class Menos(Recorte):
    """Tudo menos os itens citados. Sem itens, a lista inteira."""

    def fica(self, item):
        return item not in self.itens


class Somente(Recorte):
    """Só os itens citados. Sem itens, nada."""

    def fica(self, item):
        return item in self.itens


class Catalogo:
    """Registry: itens com ``nome``, na ordem em que foram registrados."""

    def __init__(self, *itens):
        self._itens = {item.nome: item for item in itens}

    def __iter__(self):
        return iter(self._itens.values())

    def __contains__(self, nome):
        return nome in self._itens

    def __getitem__(self, nome):
        return self._itens[nome]

    @property
    def nomes(self):
        return tuple(self._itens)


@dataclass(frozen=True)
class ModuloOpcional:
    """Value Object: um app que pode faltar num perfil e o que ele acrescenta ao portal. Os
    módulos comuns não importam o app: percorrem ``settings.MODULOS_ATIVOS`` e importam o que
    está aqui."""

    nome: str
    app: str
    urls: str
    # módulo com os viewsets (``build_class`` e ``@customize``)
    views_da_api: str
    serializers: str
    # módulo com o ``rules_patterns`` dos grupos do app
    regras: str
    conexao_do_solr: str
    # ``app_label.Model``, indexados na conexão acima
    models_no_solr: tuple
    # classe com ``model`` e ``contar(mt)``, do comando ``bi``
    bi: str
    # classe com ``colunas()``, da página de números
    numeros: str
    # nome da rota em que o trabalho no módulo começa e a permissão de quem a abre
    tela_inicial: str
    permissao_da_tela: str


MODULOS = Catalogo(
    ModuloOpcional(
        nome="arq",
        app="cmj.arq",
        urls="cmj.arq.urls",
        views_da_api="cmj.api.views_arq",
        serializers="cmj.api.serializers_arq",
        regras="cmj.globalrules.map_rules_arq",
        conexao_do_solr="cmjarq",
        models_no_solr=("arq.ArqDoc",),
        bi="cmj.arq.services.s_bi.BiDoArq",
        numeros="cmj.arq.services.s_numeros.NumerosDoArq",
        tela_inicial="cmj.arq:arqclasse_list",
        permissao_da_tela="arq.view_arqclasse",
    ),
)


@dataclass(frozen=True)
class VariavelExigida:
    """Value Object: variável sem a qual o perfil não sobe, porque o padrão escrito nas
    settings é o do portal, e o formato que ela precisa ter."""

    nome: str
    formato: str
    como: str
    # quantos caracteres diferentes o valor precisa ter
    distintos: int = 0

    def aceita(self, valor):
        return (
            re.fullmatch(self.formato, valor) is not None
            and len(set(valor)) >= self.distintos
        )

    def __str__(self):
        return f"{self.nome} ({self.como})"


@dataclass(frozen=True)
class SaidasExternas:
    """Value Object: se o servidor alcança serviços de fora dele e, quando não alcança, o que
    as settings entregam no lugar. Sem a chave, quem usa o serviço não o procura."""

    ligadas: bool = True
    leitor: Callable = config

    EMAIL_SEM_ENVIO: ClassVar[str] = "django.core.mail.backends.dummy.EmailBackend"

    def chave(self, nome, default=""):
        """Credencial ou endereço de um serviço de fora. Com as saídas desligadas, é vazia
        mesmo que o ambiente a traga."""
        return self.leitor(nome, cast=str, default=default) if self.ligadas else ""

    def intervalo(self, nome, default):
        """Intervalo de uma coleta periódica num serviço de fora, que não precisa de chave.
        Com as saídas desligadas, é zero, que é como se desliga a coleta."""
        return self.leitor(nome, cast=str, default=default) if self.ligadas else "0"

    def email(self, backend):
        return backend if self.ligadas else self.EMAIL_SEM_ENVIO


@dataclass(frozen=True)
class PerfilDeImplantacao:
    """Value Object: um recorte por lista das settings. O que o perfil não diz fica como no
    portal inteiro."""

    nome: str
    modulos: Recorte = Menos()
    urlconf: str = "cmj.urls"
    middlewares: Recorte = Menos()
    backends_de_login: Recorte = Menos()
    # nomes de pastas de _templates/, lidas antes das do v2018
    pastas_de_templates: tuple = ()
    processadores_de_contexto: Recorte = Menos()
    agenda_do_beat: Recorte = Menos()
    # as que o portal agenda sozinho ao subir, fora do beat
    tarefas_da_subida: Recorte = Menos()
    rotas_de_websocket: Recorte = Menos()
    hosts_aceitos: Recorte = Menos()
    origens_confiaveis: Recorte = Menos()
    variaveis_exigidas: tuple = ()
    saidas_externas: SaidasExternas = SaidasExternas()
    # se o servidor cria e habilita contas pelo command ``conta_habilitar``
    contas_por_comando: bool = False
    # para onde leva o sair; ``None`` é a página de sessão encerrada, o padrão do Django
    depois_de_sair: str | None = None
    catalogo: Catalogo = MODULOS

    @property
    def modulos_ativos(self):
        ativos = self.modulos.aplicar(self.catalogo.nomes)
        return tuple(self.catalogo[nome] for nome in ativos)

    @property
    def modulos_ausentes(self):
        ativos = self.modulos_ativos
        return tuple(modulo for modulo in self.catalogo if modulo not in ativos)

    @property
    def apps(self):
        return Menos(*(modulo.app for modulo in self.modulos_ausentes))

    @property
    def conexoes_do_solr(self):
        return Menos(*(modulo.conexao_do_solr for modulo in self.modulos_ausentes))

    def banco_de_teste(self, nome):
        """As tabelas do banco de teste são as dos apps instalados: cada perfil tem o seu,
        para não encontrar o que o outro deixou nem disputar com ele. O sublinhado duplo
        separa o perfil do nome do checkout."""
        if self.nome == EscolhaDoPerfil.PADRAO:
            return nome
        return f"{nome}__{self.nome}"


PERFIS = Catalogo(
    PerfilDeImplantacao(nome="completo"),
    PerfilDeImplantacao(nome="publico", modulos=Menos("arq")),
    PerfilDeImplantacao(
        nome="isolado",
        urlconf="cmj.urls_isolado",
        middlewares=Menos(
            "cmj.v8.middleware.PortalV8Middleware",
            "social_django.middleware.SocialAuthExceptionMiddleware",
        ),
        backends_de_login=Somente("django.contrib.auth.backends.ModelBackend"),
        pastas_de_templates=("isolado",),
        processadores_de_contexto=Menos(
            "social_django.context_processors.backends",
            "social_django.context_processors.login_redirect",
            "sapl.context_processors.mail_service_configured",
        ),
        agenda_do_beat=Somente(),
        tarefas_da_subida=Somente(),
        rotas_de_websocket=Somente("cmj.core.routing"),
        hosts_aceitos=Somente(),
        origens_confiaveis=Menos("https://cmjatai.1doc.com.br"),
        variaveis_exigidas=(
            # é a única origem confiável do CSRF, que a compara letra por letra; sem https, o
            # navegador não devolveria o cookie da sessão
            VariavelExigida(
                nome="BASE_URL",
                formato=r"https://[^\s/?#@,]+",
                como="https:// e host, sem barra no fim",
            ),
            VariavelExigida(
                nome="ALLOWED_HOSTS",
                formato=r"[^\s/*,]+(\s*,\s*[^\s/*,]+)*",
                como="hosts separados por vírgula, sem protocolo e sem *",
            ),
            # o que o ``check --deploy`` do Django confere na chave
            VariavelExigida(
                nome="SECRET_KEY",
                formato=r"(?!django-insecure-)\S{50,}",
                como="gerada neste servidor, com 50 caracteres ou mais e sem espaço",
                distintos=5,
            ),
        ),
        saidas_externas=SaidasExternas(ligadas=False),
        contas_por_comando=True,
        depois_de_sair="/",
    ),
)


class EscolhaDoPerfil:
    """Factory: o perfil que a variável de ambiente pede."""

    VARIAVEL = "PERFIL_DE_IMPLANTACAO"
    PADRAO = "completo"

    def __init__(self, leitor, perfis):
        self.leitor = leitor
        self.perfis = perfis

    @classmethod
    def from_ambiente(cls):
        return cls(leitor=config, perfis=PERFIS)

    def perfil(self):
        nome = self.leitor(self.VARIAVEL, default=self.PADRAO, cast=str)
        if nome not in self.perfis:
            raise PerfilInvalido(
                f"{self.VARIAVEL}={nome!r} não é um perfil de implantação. Valores aceitos: "
                f"{', '.join(self.perfis.nomes)}. Sem a variável, vale {self.PADRAO}."
            )
        perfil = self.perfis[nome]
        self.conferir_ambiente(perfil)
        return perfil

    def conferir_ambiente(self, perfil):
        recusadas = [
            str(variavel)
            for variavel in perfil.variaveis_exigidas
            if not variavel.aceita(self.leitor(variavel.nome, default="", cast=str))
        ]
        if recusadas:
            raise PerfilInvalido(
                f"O perfil de implantação {perfil.nome!r} exige no ambiente: "
                f"{'; '.join(recusadas)}."
            )


PERFIL = EscolhaDoPerfil.from_ambiente().perfil()
