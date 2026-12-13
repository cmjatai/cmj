"""Exclusão de usuário que não expõe os registros ligados a ele
(docs/specs/infra/arq-rede-interna.md).

Uma conta antiga pode ter centenas de milhares de registros, entre eles os documentos do
arq. O ``ProtectedError`` do Django carrega todos na memória e leva o título de cada um no
texto do erro, que vai para o log. Aqui eles são só contados.
"""

import logging
from collections import Counter, defaultdict
from functools import reduce
from operator import or_

from django.apps import apps
from django.contrib.auth import get_user_model
from django.db.models import PROTECT, ProtectedError, Q
from django.utils.text import capfirst

logger = logging.getLogger(__name__)


class RegistrosProtegidos:
    """Value Object: quantos registros de cada tipo impedem a exclusão de um usuário."""

    def __init__(self, por_tipo):
        self.por_tipo = {tipo: total for tipo, total in por_tipo.items() if total}

    def __bool__(self):
        return bool(self.por_tipo)

    @property
    def linhas(self):
        return [
            f"{tipo}: {total} registro(s)"
            for tipo, total in sorted(self.por_tipo.items())
        ]

    @staticmethod
    def tipo_de(model):
        return str(capfirst(model._meta.verbose_name))

    @classmethod
    def do_usuario(cls, usuario):
        """Conta no banco, sem carregar registro nenhum. O que aponta duas vezes para o
        usuário, como ``owner`` e ``modifier``, conta uma vez só."""
        campos = defaultdict(list)
        for relacao in get_user_model()._meta.get_fields(include_hidden=True):
            if getattr(relacao, "on_delete", None) is PROTECT:
                campos[relacao.related_model].append(relacao.field.name)

        por_tipo = Counter()
        for model, nomes in campos.items():
            filtro = reduce(or_, (Q(**{nome: usuario}) for nome in nomes))
            por_tipo[cls.tipo_de(model)] += model._base_manager.filter(filtro).count()
        return cls(por_tipo)

    @classmethod
    def do_erro(cls, erro):
        """Conta o que o Django recusou apagar."""
        return cls(Counter(cls.tipo_de(type(obj)) for obj in erro.protected_objects))

    @classmethod
    def resumir(cls, linhas, app_labels):
        """Das linhas ``Tipo: título`` do admin do Django, troca as dos apps dados pela
        contagem e mantém as demais."""
        reservados = {
            cls.tipo_de(model)
            for model in apps.get_models()
            if model._meta.app_label in app_labels
        }
        outras, por_tipo = [], Counter()
        for linha in linhas:
            tipo = str(linha).partition(": ")[0]
            if tipo in reservados:
                por_tipo[tipo] += 1
            else:
                outras.append(linha)
        return outras + cls(por_tipo).linhas


class ExclusaoImpedida(Exception):
    """O usuário tem registros protegidos. O texto do erro só leva a contagem."""

    def __init__(self, registros):
        self.registros = registros
        super().__init__("; ".join(registros.linhas))


class ExclusaoDeUsuario:
    """Exclui o usuário ou recusa com ``ExclusaoImpedida``, sem deixar passar o
    ``ProtectedError``."""

    def __init__(self, registros=RegistrosProtegidos):
        self.registros = registros

    def excluir(self, usuario, responsavel):
        impedimentos = self.registros.do_usuario(
            usuario
        ) or self._excluir_ou_impedimentos(usuario)
        if impedimentos:
            logger.warning(
                "Exclusão do usuário %s pedida pelo usuário %s impedida por: %s",
                usuario.pk,
                responsavel.pk,
                "; ".join(impedimentos.linhas),
            )
            raise ExclusaoImpedida(impedimentos)

    def _excluir_ou_impedimentos(self, usuario):
        """O que a contagem não vê, como o registro protegido de um que sairia em
        cascata, só aparece na recusa do Django."""
        try:
            usuario.delete()
        except ProtectedError as erro:
            return self.registros.do_erro(erro)
        return None
