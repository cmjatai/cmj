"""Funções de exibição do legado nos contêineres do CRUD gerado (docs/specs/crud/telas-v8.md).

No layout, a célula ``campo|funcao`` mostra o valor pelo método ``exibir_<funcao>(obj, nome)``
do contêiner (CRUD-TEL-022). Os layouts do legado citam ``fk_urlize_for_detail`` e
``m2m_urlize_for_detail``, métodos da view em ``sapl/crispy_layout_mixin.py`` que montam o
HTML sem escapar o texto do registro, e ``markdown``, que devolve o HTML gerado do texto do
registro. Aqui as três valem para o contêiner do v8 (CRUD-TEL-042): as duas primeiras com
toda a marcação por ``format_html``, e a ``markdown`` com a marcação passada pela política
``rich`` do ``sapl/sanitize.py``.

- ``LinkDoRegistro`` (Strategy): o endereço da tela de detalhe de um registro.
- ``TextoEmMarkdown`` (Strategy): a marcação de um texto em markdown, já sanitizada.
- ``ExibicaoDoLegadoMixin`` (Adapter): dá ao contêiner as funções de exibição com os nomes
  que os layouts do legado usam, no contrato do CRUD gerado.

Nada aqui é específico de model.
"""

import re

import markdown
from django.db import models
from django.urls import NoReverseMatch, reverse
from django.utils.html import format_html, format_html_join
from django.utils.safestring import mark_safe

from autocrud.autocrud import ACTION_DETAIL, AutoCrudConstructor
from autocrud.values import ValuePresenter
from sapl.sanitize import sanitize_html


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


class TextoEmMarkdown:
    """Strategy: a marcação de um texto em markdown, pronta para a tela (CRUD-TEL-042).

    É a única marcação do CRUD gerado que não nasce do ``format_html``: o HTML vem do texto
    do registro. Por isso nada sai daqui sem passar pela política ``rich`` do
    ``sapl/sanitize.py``, a lista de tags, atributos e esquemas de endereço permitidos:
    ``<script>``, ``<style>``, manipulador de evento e ``javascript:`` não passam.

    Como no legado, o texto pode trazer o markdown entre ``[[[[`` e ``]]]]``: só esse trecho
    é convertido, e o que fica fora é HTML do próprio registro, que passa pela mesma
    política. Sem as marcas, o texto inteiro é markdown.

    ``conversor`` é a função que converte markdown em HTML; ``sanitizador``, a que aplica a
    política; e ``extensoes``, as extensões do markdown, as mesmas do legado.
    """

    EXTENSOES = (
        "markdown.extensions.fenced_code",
        "markdown.extensions.codehilite",
    )
    TRECHO = re.compile(r"(.*)\[\[\[\[(.*)\]\]\]\](.*)", re.DOTALL)

    def __init__(
        self, conversor=markdown.markdown, sanitizador=sanitize_html, extensoes=None
    ):
        self.conversor = conversor
        self.sanitizador = sanitizador
        self.extensoes = self.EXTENSOES if extensoes is None else tuple(extensoes)

    def marcacao(self, texto):
        """A marcação sanitizada do texto, ou vazio quando não sobra nada a mostrar."""
        if not texto:
            return ""
        antes, trecho, depois = self.partes(str(texto))
        convertido = self.conversor(trecho, extensions=list(self.extensoes))
        limpo = self.sanitizador(f"{antes}{convertido}{depois}", rich=True)
        if not limpo or not limpo.strip():
            return ""
        return mark_safe(limpo)

    def partes(self, texto):
        """O HTML de antes das marcas, o markdown e o HTML de depois."""
        achado = self.TRECHO.match(texto)
        if achado is None:
            return "", texto, ""
        return achado.groups()


class ExibicaoDoLegadoMixin:
    """Adapter: as funções de exibição dos layouts do legado, para o contêiner do CRUD
    (``class _Model(ExibicaoDoLegadoMixin)`` no ``customize_crud``).

    O rótulo da célula vem do layout, e não da função, como no legado. O texto do registro
    passa sempre pelo escape do ``format_html`` ou sai sem marcação, para o template escapar;
    só a ``markdown`` mostra marcação vinda do registro, e sanitizada (CRUD-TEL-042). Sem
    valor, a função devolve texto vazio, e a célula conta como vazia.
    Relação múltipla e método do registro não são valor a mostrar por si: a célula fica
    vazia, como no ``ValuePresenter``, em vez de mostrar o nome interno deles.
    """

    link_do_registro = LinkDoRegistro()
    texto_em_markdown = TextoEmMarkdown()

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

    def exibir_markdown(self, obj, nome):
        """O texto do campo, escrito em markdown, como marcação sanitizada."""
        valor = ValuePresenter.attribute(obj, nome)
        if not valor or not self.mostravel(valor):
            return ""
        return self.texto_em_markdown.marcacao(valor)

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
