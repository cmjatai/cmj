"""Quem é o usuário para a leitura do cms (docs/specs/cms/api-acesso.md, CMS-API-003,
010 a 015 e 057; docs/specs/cms/servicos.md, CMS-SRV-031 e 034).

- ``Leitor`` (Value Object): o que um usuário é para a leitura.
- ``MapaDeAcesso`` (Value Object): as seções e as páginas que ele lê por regra de acesso.
- ``RepositorioDeAcesso`` (Repository): única peça que confere a permissão e que lê as
  regras de acesso e a árvore de seções.
- ``ServicoDaRegraDeAcesso``: o contrato do serviço da regra de acesso.

Os models chegam pelo registro de apps, e não por importação: os serviços são ligados
aos models em ``Model.service``.
"""

from collections import defaultdict
from dataclasses import dataclass

from django.apps import apps

from cmj.cms.services.s_base import ServicoDoCms


@dataclass(frozen=True)
class Leitor:
    """Sem conta, ou com conta inativa, é anônimo. O padrão é o seguro: nada é lido a
    mais sem a permissão, sem regra e sem ser superusuário."""

    usuario: object = None
    autenticado: bool = False
    superusuario: bool = False
    de_restritos: bool = False


@dataclass(frozen=True)
class MapaDeAcesso:
    """As seções, com as que estão abaixo, e as páginas que um usuário lê por regra de
    acesso. A regra soma leitores: nunca tira quem já lê."""

    secoes: frozenset = frozenset()
    paginas: frozenset = frozenset()

    @property
    def vazio(self):
        return not self.secoes and not self.paginas


class RepositorioDeAcesso:
    PERMISSAO_DE_LER_RESTRITO = "cms.ler_conteudo_restrito"

    def leitor(self, usuario):
        ativo = bool(
            usuario is not None and usuario.is_authenticated and usuario.is_active
        )
        if not ativo:
            return Leitor()
        superusuario = bool(usuario.is_superuser)
        return Leitor(
            usuario=usuario,
            autenticado=True,
            superusuario=superusuario,
            de_restritos=superusuario
            or usuario.has_perm(self.PERMISSAO_DE_LER_RESTRITO),
        )

    def le_estrutura(self, usuario, model):
        """Os registros de estrutura são lidos pelo superusuário e por quem tem a
        permissão de listar o model, que só o grupo de estrutura recebe
        (docs/specs/cms/trilhas.md, CMS-TRI-042)."""
        leitor = self.leitor(usuario)
        if leitor.superusuario:
            return True
        meta = model._meta
        return leitor.autenticado and usuario.has_perm(
            f"{meta.app_label}.list_{meta.model_name}"
        )

    def mapa(self, leitor):
        """Duas consultas no máximo, qualquer que seja o tamanho da árvore; a segunda
        só quando o usuário tem regra em alguma seção."""
        if not leitor.autenticado:
            return MapaDeAcesso()
        regras = list(
            apps.get_model("cms", "RegraDeAcesso")
            ._base_manager.filter(usuario=leitor.usuario)
            .values_list("secao_id", "pagina_id")
        )
        diretas = {secao for secao, _pagina in regras if secao is not None}
        return MapaDeAcesso(
            secoes=frozenset(self._com_as_de_baixo(diretas)),
            paginas=frozenset(
                pagina for _secao, pagina in regras if pagina is not None
            ),
        )

    def _com_as_de_baixo(self, secoes):
        if not secoes:
            return set()
        filhas = defaultdict(list)
        for pk, pai in apps.get_model("cms", "Secao")._base_manager.values_list(
            "pk", "pai_id"
        ):
            filhas[pai].append(pk)
        alcance, fila = set(), list(secoes)
        while fila:
            atual = fila.pop()
            if atual not in alcance:
                alcance.add(atual)
                fila.extend(filhas[atual])
        return alcance


class ServicoDaRegraDeAcesso(ServicoDoCms):
    """A regra de acesso é da estrutura e nunca é pública (CMS-SRV-106)."""

    def __init__(self, estado=None, acesso=None):
        super().__init__(estado)
        self.acesso = acesso or RepositorioDeAcesso()

    def visiveis(self, usuario, queryset):
        if self.acesso.le_estrutura(usuario, self.model):
            return queryset
        return queryset.none()

    def pode_no_model(self, usuario, acao, obj=None):
        return self.acesso.le_estrutura(usuario, self.model)
