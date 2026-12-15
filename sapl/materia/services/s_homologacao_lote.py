"""Homologação de matérias em lote, com a permissão de um usuário (CORE-ASS-011)."""

from django.core.exceptions import PermissionDenied

from sapl.materia.models import MateriaLegislativa


class SelecaoDeMaterias:
    """Value Object: o filtro do lote (tipo e ano, e opcionalmente o número)."""

    def __init__(self, tipo_id, ano, numero=None):
        self.tipo_id = tipo_id
        self.ano = ano
        self.numero = numero

    def queryset(self):
        qs = MateriaLegislativa.objects.filter(tipo_id=self.tipo_id, ano=self.ano)
        if self.numero is not None:
            qs = qs.filter(numero=self.numero)
        return qs.order_by("numero", "id")


class ResultadoDaMateria:
    """Value Object: o que aconteceu com uma matéria do lote."""

    def __init__(self, materia, falhas=(), erro=""):
        self.materia = materia
        self.falhas = list(falhas)
        self.erro = erro

    @property
    def ok(self):
        return not self.falhas and not self.erro


class HomologadorEmLote:
    """Aplica ``MateriaLegislativa.homologar`` a cada matéria da seleção.

    O usuário decide o modo, como na tela: o superusuário refaz tudo a partir do
    original; os demais só completam o que falta. Sem a permissão de incluir
    matéria, nada roda. A falha de uma matéria não interrompe as seguintes.
    """

    PERMISSAO = "materia.add_materialegislativa"

    def __init__(self, usuario, selecao, x=193, y=50):
        self.usuario = usuario
        self.selecao = selecao
        self.x = x
        self.y = y

    @property
    def refazer(self):
        return bool(self.usuario.is_superuser)

    def materias(self):
        if not self.usuario.has_perm(self.PERMISSAO):
            raise PermissionDenied(
                f"{self.usuario} não tem a permissão {self.PERMISSAO}."
            )
        return self.selecao.queryset()

    def executar(self, aplicar=True):
        """Devolve os resultados; sem ``aplicar`` só lista as matérias."""
        resultados = []
        for materia in self.materias():
            if not aplicar:
                resultados.append(ResultadoDaMateria(materia))
                continue
            try:
                falhas = (
                    materia.homologar(refazer=True, x=self.x, y=self.y)
                    if self.refazer
                    else materia.homologar()
                )
                resultados.append(ResultadoDaMateria(materia, falhas))
            except Exception as e:
                resultados.append(ResultadoDaMateria(materia, erro=repr(e)))
        return resultados
