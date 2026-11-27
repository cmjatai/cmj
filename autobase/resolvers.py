import importlib
import inspect

from django.core.exceptions import ImproperlyConfigured


class ConfiguredClassResolver:
    """Strategy: acha, pelo nome ``<Model><sufixo>``, a classe própria de um model nos
    módulos configurados; sem ela, vale a base global.

    As garantias são as do ``autoapi``: um módulo ou uma base configurada que não
    importa, ou um módulo que ainda está sendo importado (importação circular),
    interrompe a montagem (API-GER-040); e uma classe achada pelo nome não serve a um
    model diferente do que ela declara em ``Meta.model`` (API-GER-041).

    ``origem`` identifica, nas mensagens de erro, quem configurou o módulo.
    """

    def __init__(self, suffix, modules=None, default=None, origem="autobase"):
        self.suffix = suffix
        self.origem = origem
        self.default = (
            self.import_class(default, origem) if isinstance(default, str) else default
        )
        self.classes = self.collect_classes(modules)

    def resolve(self, model):
        found = self.classes.get(f"{model._meta.object_name}{self.suffix}")
        if found is None:
            return self.default
        self.check_declared_model(found, model, self.origem)
        return found

    def collect_classes(self, modules):
        if not modules:
            return {}
        if isinstance(modules, str):
            modules = modules.split(",")
        classes = {}
        for name in modules:
            module = self.import_module(name, self.origem)
            classes.update(
                (member_name, member)
                for member_name, member in inspect.getmembers(module, inspect.isclass)
                if member_name.endswith(self.suffix)
            )
        return classes

    @staticmethod
    def import_module(name, origem="autobase"):
        name = name.strip()
        try:
            module = importlib.import_module(name)
        except Exception as e:
            raise ImproperlyConfigured(
                f"{origem}: o módulo configurado '{name}' não pôde ser importado: {e}"
            ) from e
        if getattr(getattr(module, "__spec__", None), "_initializing", False):
            raise ImproperlyConfigured(
                f"{origem}: o módulo configurado '{name}' ainda está sendo "
                "importado. Ele não pode importar, direta ou indiretamente, um módulo "
                "que chama build_class."
            )
        return module

    @classmethod
    def import_class(cls, dotted_path, origem="autobase"):
        module_name, _sep, class_name = dotted_path.strip().rpartition(".")
        module = cls.import_module(module_name, origem)
        try:
            return getattr(module, class_name)
        except AttributeError as e:
            raise ImproperlyConfigured(
                f"{origem}: a classe configurada '{dotted_path}' não existe."
            ) from e

    @staticmethod
    def check_declared_model(found_class, model, origem="autobase"):
        declared = getattr(getattr(found_class, "Meta", None), "model", None)
        if declared is not None and declared is not model:
            raise ImproperlyConfigured(
                f"{origem}: {found_class.__module__}.{found_class.__name__} declara o "
                f"model {declared._meta.label} e foi usada para {model._meta.label}."
            )
