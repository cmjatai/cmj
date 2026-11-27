"""Contrato do serviço do model (docs/specs/servico/contrato.md).

- ``ServicoDoModel`` (Template Method): a base do contrato. Cada método já tem o
  comportamento padrão, e o serviço de um model sobrescreve só o que tem regra.
- ``ResolvedorDeServico`` (Null Object): entrega aos geradores o serviço de um model, ou o
  serviço nulo quando o model não adere ao contrato.

O pacote é genérico: não importa nada de ``sapl`` nem de ``cmj``.
"""

from contextlib import nullcontext

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.db import transaction

from autobase.resolvers import ConfiguredClassResolver


class ServicoDoModel:
    """Base do contrato (SRV-CTR-001 a 012).

    O serviço é o atributo de classe ``service`` do model e não guarda estado: cada método
    recebe o usuário primeiro e o objeto como argumento, nunca a requisição, o form ou o
    serializer. Ao ser declarado na classe do model, o serviço passa a conhecê-lo em
    ``self.model``. Uma instância serve a um model só.

    A recusa é ``django.core.exceptions.ValidationError``, com ``{campo: mensagem}``
    quando o erro é de um campo.
    """

    model = None

    def __set_name__(self, owner, name):
        self.model = owner

    def sobrescreve(self, metodo):
        """O serviço tem implementação própria de ``metodo``, e não a padrão da base.
        Os geradores usam isto para não pagar pelo que o padrão não faz."""
        return getattr(type(self), metodo) is not getattr(ServicoDoModel, metodo)

    def visiveis(self, usuario, queryset):
        """Registros que o usuário alcança."""
        return queryset

    def pode(self, usuario, acao, obj=None):
        """Se o usuário pode fazer a ação (``list``, ``detail``, ``create``, ``update``,
        ``delete``) com o registro, ou com o model quando não há registro. Só restringe: a
        permissão do model continua sendo exigida antes."""
        return True

    def opcoes(self, usuario, campo, queryset):
        """Escolhas do campo de relação ``campo``."""
        return queryset

    def iniciais(self, usuario):
        """Valores iniciais de um registro novo."""
        return {}

    def validar(self, usuario, obj, relacoes, criando):
        """Recusa a gravação levantando ``ValidationError``. ``obj`` tem os dados já
        aplicados e ainda não foi salvo; ``relacoes`` é ``{campo_m2m: [objetos]}``."""

    def salvar(self, usuario, obj, relacoes, criando):
        """Valida de novo, para cobrir quem grava fora de form e serializer, e grava o
        objeto. Com relações muitos-para-muitos a gravar, objeto e relações vão numa
        transação; sem elas, a gravação é só a do model, sem transação, como no
        autocommit do legado: os sinais do ``save`` rodam depois de o registro estar
        gravado e nenhum bloqueio fica preso até o fim."""
        self.validar(usuario, obj, relacoes, criando)
        with transaction.atomic() if relacoes else nullcontext():
            obj.save()
            for campo, objetos in relacoes.items():
                getattr(obj, campo).set(objetos)
        return obj

    def excluir(self, usuario, obj):
        obj.delete()


class ResolvedorDeServico:
    """Entrega o serviço de um model (SRV-CTR-003): o atributo ``service``, se ele adere
    ao contrato, ou o serviço nulo, ligado ao model.

    O serviço nulo é da classe apontada em ``settings.AUTOBASE["GLOBAL_SERVICE"]`` (a
    camada do projeto) ou, sem essa configuração, da própria base. Os geradores têm assim
    um caminho só, sem ``if`` para o model sem serviço.
    """

    def __init__(self, classe_nula=ServicoDoModel):
        if not issubclass(classe_nula, ServicoDoModel):
            raise ImproperlyConfigured(
                f"autobase: o serviço global {classe_nula.__module__}."
                f"{classe_nula.__name__} não herda de ServicoDoModel."
            )
        self.classe_nula = classe_nula
        self.nulos = {}

    @classmethod
    def from_settings(cls):
        config = getattr(settings, "AUTOBASE", None) or {}
        caminho = config.get("GLOBAL_SERVICE")
        if not caminho:
            return cls()
        return cls(ConfiguredClassResolver.import_class(caminho))

    def servico(self, model):
        servico = getattr(model, "service", None)
        if isinstance(servico, ServicoDoModel):
            return servico
        if model not in self.nulos:
            nulo = self.classe_nula()
            nulo.__set_name__(model, "service")
            self.nulos[model] = nulo
        return self.nulos[model]
