"""Funções de exibição do legado nos contêineres do CRUD gerado (docs/specs/crud/telas-v8.md).

No layout, a célula ``campo|funcao`` mostra o valor pelo método ``exibir_<funcao>(obj, nome)``
do contêiner (CRUD-TEL-022). Os layouts do legado citam ``fk_urlize_for_detail`` e
``m2m_urlize_for_detail``, métodos da view em ``sapl/crispy_layout_mixin.py`` que montam o
HTML sem escapar o texto do registro. Aqui as duas valem para o contêiner do v8, com toda a
marcação por ``format_html`` (CRUD-TEL-042):

- ``LinkDoRegistro`` (Strategy): o endereço da tela de detalhe de um registro.
- ``ExibicaoDoLegadoMixin`` (Adapter): dá ao contêiner as funções de exibição com os nomes
  que os layouts do legado usam, no contrato do CRUD gerado.

A terceira função do legado, ``markdown``, não está aqui: devolve HTML que o ``format_html``
não escapa, e depende de decisão sobre a CRUD-TEL-042.

Nada aqui é específico de model.
"""

from django.db import models
from django.urls import NoReverseMatch, reverse
from django.utils.html import format_html, format_html_join

from autocrud.autocrud import ACTION_DETAIL, AutoCrudConstructor
from autocrud.values import ValuePresenter


class LinkDoRegistro:
    """Strategy: o endereço da tela de detalhe de um registro, ou vazio.

    A ordem: a rota do CRUD gerado do model, se ele tem um com tela de detalhe e ela
    responde no conjunto de rotas em uso (``autocrud:<app_label>``, de
    ``cmj/v8/urls_raiz.py``); a rota do legado, ``<app>:<model>_detail``, a que as funções
    do legado usam; sem rota, vazio.

    Não recebe requisição nem usuário: o link sai sem conferir a permissão de quem vê a
    tela, como no legado, e só a tela de destino confere o acesso. É diferente do link de
    cada linha da tabela do CRUD gerado, que confere a permissão do model (CRUD-TEL-030);
    fazer o mesmo aqui depende de decisão do responsável.

    ``cruds`` é o registro dos CRUDs montados e ``namespace``, o das rotas deles.
    """

    NAMESPACE = "autocrud"

    def __init__(self, cruds=AutoCrudConstructor, namespace=NAMESPACE):
        self.cruds = cruds
        self.namespace = namespace

    def endereco(self, registro):
        if not isinstance(registro, models.Model) or registro.pk is None:
            return ""
        for rota in self.rotas(type(registro)):
            try:
                return reverse(rota, args=(registro.pk,))
            except NoReverseMatch:
                continue
        return ""

    def rotas(self, model):
        """Os nomes de rota a tentar, na ordem."""
        gerada = self.rota_do_crud_gerado(model)
        legado = self.rota_do_legado(model)
        return (gerada, legado) if gerada else (legado,)

    def rota_do_crud_gerado(self, model):
        try:
            crud = self.cruds.get_crud_for_model(model)
        except KeyError:
            return ""
        if not crud.has_view(ACTION_DETAIL):
            return ""
        nome = crud.get_view(ACTION_DETAIL).url_name(ACTION_DETAIL)
        return f"{self.namespace}:{model._meta.app_label}:{nome}"

    def rota_do_legado(self, model):
        meta = model._meta
        return f"{meta.app_config.name}:{meta.model_name}_detail"


class ExibicaoDoLegadoMixin:
    """Adapter: as funções de exibição dos layouts do legado, para o contêiner do CRUD
    (``class _Model(ExibicaoDoLegadoMixin)`` no ``customize_crud``).

    O rótulo da célula vem do layout, e não da função, como no legado. O texto do registro
    passa sempre pelo escape do ``format_html`` ou sai sem marcação, para o template escapar
    (CRUD-TEL-042). Sem valor, a função devolve texto vazio, e a célula conta como vazia.
    Relação múltipla e método do registro não são valor a mostrar por si: a célula fica
    vazia, como no ``ValuePresenter``, em vez de mostrar o nome interno deles.
    """

    link_do_registro = LinkDoRegistro()

    def exibir_fk_urlize_for_detail(self, obj, nome):
        """O registro relacionado como link para o detalhe dele; sem endereço, só o
        texto."""
        valor = ValuePresenter.attribute(obj, nome)
        if not valor or not self.mostravel(valor):
            return ""
        return self.link_ou_texto(valor)

    def exibir_m2m_urlize_for_detail(self, obj, nome):
        """Os registros de uma relação múltipla, um link por item. ``nome`` é a relação,
        ou ``relacao__campo`` para mostrar o ``campo`` de cada item dela; o próprio
        registro não entra na lista."""
        itens = [(self.link_ou_texto(item),) for item in self.relacionados(obj, nome)]
        if not itens:
            return ""
        return format_html("<ul>{}</ul>", format_html_join("", "<li>{}</li>", itens))

    def relacionados(self, obj, nome):
        relacao, *resto = nome.split("__")
        manager = ValuePresenter.attribute(obj, relacao)
        if not isinstance(manager, models.Manager):
            return
        campo = resto[-1] if resto else ""
        itens = manager.all()
        if campo and self.relacao_direta(manager.model, campo):
            itens = itens.select_related(campo)
        for item in itens:
            relacionado = (
                getattr(item, campo) if campo and hasattr(item, campo) else item
            )
            if not self.mostravel(relacionado) or relacionado == obj:
                continue
            yield relacionado

    @staticmethod
    def mostravel(valor):
        """O valor é um registro, ou um dado dele. A relação múltipla (o manager) e o
        método do registro não são: o ``ValuePresenter`` também não os mostra nem os
        chama."""
        return not (
            valor is None or isinstance(valor, models.Manager) or callable(valor)
        )

    @staticmethod
    def relacao_direta(model, campo):
        """O campo é uma relação para um registro só, guardada no próprio model."""
        field = ValuePresenter.model_field(model, campo)
        return bool(
            field is not None
            and field.concrete
            and (field.many_to_one or field.one_to_one)
        )

    def link_ou_texto(self, registro):
        """Marcação só no link, e só pelo ``format_html``; o texto perde a marca de
        seguro que o ``__str__`` do model possa ter dado."""
        texto = ValuePresenter.plain(registro)
        endereco = self.link_do_registro.endereco(registro)
        if not endereco:
            return texto
        return format_html('<a href="{}">{}</a>', endereco, texto)
