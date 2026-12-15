"""Rotas dos testes da exportação (CORE-MFO): as do portal, mais listas de
matérias com o ``MultiFormatOutputMixin``. Usadas com
``pytest.mark.urls("cmj.core.tests.urls_exportacao")``."""

from django.core.exceptions import PermissionDenied
from django.urls import re_path
from django.views.generic import ListView

from cmj.mixins import MultiFormatOutputMixin
from cmj.urls import urlpatterns as urlpatterns_do_portal
from sapl.materia.models import MateriaLegislativa

CAMPOS = ["id", "ano", "autoria__autor__nome", "texto_original"]


class ListaDeMaterias(MultiFormatOutputMixin, ListView):
    model = MateriaLegislativa
    ordering = ("id",)
    paginate_by = 2

    formats_export = "csv", "xlsx", "json", "pdf"
    fields_report = {formato: CAMPOS for formato in formats_export}

    def hook_header_texto_original(self):
        return "Link"

    def hook_texto_original(self, obj):
        return f"/materia/{obj['id']}"


class ListaComGetProprio(ListaDeMaterias):
    """O ``get`` da view marca a resposta: a exportação verificada passa por
    ele."""

    def get(self, request, *args, **kwargs):
        resposta = super().get(request, *args, **kwargs)
        resposta["X-Get-Da-View"] = "sim"
        return resposta


class ListaComEscolha(ListaDeMaterias):
    """Página de escolha do formato e ``?pdf`` como apelido."""

    exportacao_com_escolha = True
    exportacao_apelidos = {"pdf": "pdf"}


class ListaComRotulosEPersonalizacao(ListaComEscolha):
    """Rótulo só em parte dos formatos (o resto cai no formato em maiúsculas)
    e título próprio da página de escolha (CORE-MFO-034 e 035); o PDF faz de
    conta que troca a página, em vez de baixar (CORE-MFO-036)."""

    exportacao_rotulos = {"csv": "Planilha simples", "pdf": "Documento"}
    exportacao_formatos_de_pagina = ("pdf",)

    def get_exportacao_titulo(self):
        return "Baixar as matérias"


class ListaQueLeAPagina(ListaDeMaterias):
    """A tela lê a página antes da exportação, como fazem as do CRUD, e o PDF
    percorre os objetos, sem ``values()``."""

    queryset_values_for_formats = {"pdf": False, "json": False}
    fields_report = {"pdf": ["id", "ano"], "json": ["id", "ano"]}

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["lidos"] = list(context["object_list"])
        return context


class NegaAcesso:
    def dispatch(self, request, *args, **kwargs):
        raise PermissionDenied


class ListaNegada(MultiFormatOutputMixin, NegaAcesso, ListView):
    """Uma permissão checada no ``dispatch`` depois do mixin."""

    model = MateriaLegislativa
    formats_export = ("csv",)
    fields_report = {"csv": ["id"]}


urlpatterns = [
    re_path(
        r"^teste-exportacao/materias$",
        ListaDeMaterias.as_view(),
        name="teste_exportacao",
    ),
    re_path(
        r"^teste-exportacao/get-proprio$",
        ListaComGetProprio.as_view(),
        name="teste_exportacao_get_proprio",
    ),
    re_path(
        r"^teste-exportacao/escolha$",
        ListaComEscolha.as_view(),
        name="teste_exportacao_escolha",
    ),
    re_path(
        r"^teste-exportacao/rotulos$",
        ListaComRotulosEPersonalizacao.as_view(),
        name="teste_exportacao_rotulos",
    ),
    re_path(
        r"^teste-exportacao/pagina-lida$",
        ListaQueLeAPagina.as_view(),
        name="teste_exportacao_pagina_lida",
    ),
    re_path(
        r"^teste-exportacao/negada$",
        ListaNegada.as_view(),
        name="teste_exportacao_negada",
    ),
] + urlpatterns_do_portal
