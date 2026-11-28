"""Customização das views do CRUD gerado como views do Django (docs/specs/crud/gerador.md)."""

import django_filters
import pytest
from django import forms
from django.core.exceptions import ImproperlyConfigured

from autocrud.autocrud import (
    CrudType,
    LayoutFilterSetMixin,
    LayoutFormMixin,
    ServicoFilterSetMixin,
    ServicoFormMixin,
    customize_crud,
)
from cmj.core.models import RegiaoMunicipal

pytestmark = pytest.mark.django_db

LISTA = "/sistema/regiaomunicipal/"
NOVO = "/sistema/regiaomunicipal/novo/"
DETALHE = "/sistema/regiaomunicipal/{pk}/"
EDITAR = "/sistema/regiaomunicipal/{pk}/editar/"
APAGAR = "/sistema/regiaomunicipal/{pk}/apagar/"


class SoNomeForm(forms.ModelForm):
    class Meta:
        fields = ["nome"]


class SoTipoForm(forms.ModelForm):
    class Meta:
        fields = ["tipo"]


class PorNomeFilterSet(django_filters.FilterSet):
    nome = django_filters.CharFilter(lookup_expr="icontains")


@pytest.fixture
def operador(registro, urlconf, client, superusuario):
    """CRUD da região montado e o superusuário logado; o teste customiza e monta as
    rotas depois."""
    registro.build_class([RegiaoMunicipal])
    client.force_login(superusuario)
    return client


@pytest.mark.spec("CRUD-GER-008")
def test_form_class_da_view_vale_so_para_a_acao_dela(operador, registro, urlconf):
    @customize_crud(RegiaoMunicipal)
    class _Regiao:
        class CreateView:
            form_class = SoNomeForm

    urlconf.montar()
    regiao = RegiaoMunicipal.objects.create(nome="Centro", tipo="AU")

    criacao = _Regiao.get_form_class("create")
    assert issubclass(criacao, SoNomeForm)
    # passa pela montagem do CRUD: mixins do contrato e do layout, e o model
    assert issubclass(criacao, ServicoFormMixin)
    assert issubclass(criacao, LayoutFormMixin)
    assert criacao._meta.model is RegiaoMunicipal
    assert operador.get(NOVO).content.decode() == "nome;"
    # a alteração fica com o form padrão
    assert operador.get(EDITAR.format(pk=regiao.pk)).content.decode() == "nome;tipo;"


@pytest.mark.spec("CRUD-GER-008")
def test_fields_da_view_dao_o_form_padrao_com_esses_campos(operador, urlconf):
    @customize_crud(RegiaoMunicipal)
    class _Regiao:
        form_class = SoNomeForm

        class UpdateView:
            fields = ["tipo"]

    urlconf.montar()
    regiao = RegiaoMunicipal.objects.create(nome="Centro", tipo="AU")

    alteracao = _Regiao.get_form_class("update")
    # como no Django, fields é o form padrão com os campos, não o form do contêiner
    assert not issubclass(alteracao, SoNomeForm)
    assert list(alteracao.base_fields) == ["tipo"]
    assert operador.get(EDITAR.format(pk=regiao.pk)).content.decode() == "tipo;"
    assert operador.get(NOVO).content.decode() == "nome;"


@pytest.mark.spec("CRUD-GER-005")
@pytest.mark.spec("CRUD-GER-008")
def test_form_da_view_vence_o_do_conteiner_entre_customizacoes(operador, registro):
    @customize_crud(RegiaoMunicipal)
    class _Primeiro:
        class CreateView:
            form_class = SoNomeForm

    @customize_crud(RegiaoMunicipal)
    class _Segundo:
        form_class = SoTipoForm

    @customize_crud(RegiaoMunicipal)
    class _Terceiro:
        class ListView:
            paginate_by = 3

    crud = registro.get_crud_for_model(RegiaoMunicipal)
    assert issubclass(crud.get_form_class("create"), SoNomeForm)
    assert issubclass(crud.get_form_class("update"), SoTipoForm)
    assert crud.ListView.paginate_by == 3


@pytest.mark.spec("CRUD-GER-009")
def test_filterset_class_da_listview_vale_na_busca(operador, urlconf):
    @customize_crud(RegiaoMunicipal)
    class _Regiao:
        class ListView:
            filterset_class = PorNomeFilterSet

    urlconf.montar()
    RegiaoMunicipal.objects.create(nome="Centro", tipo="AU")
    RegiaoMunicipal.objects.create(nome="Vila", tipo="AU")

    assert issubclass(_Regiao.filterset_class, PorNomeFilterSet)
    assert issubclass(_Regiao.filterset_class, ServicoFilterSetMixin)
    assert issubclass(_Regiao.filterset_class, LayoutFilterSetMixin)
    assert operador.get(LISTA, {"nome": "cent"}).content.decode() == "Centro;"


@pytest.mark.spec("CRUD-GER-009")
def test_filterset_fields_da_listview_e_filterset_class_none(operador, registro):
    @customize_crud(RegiaoMunicipal)
    class _Campos:
        class ListView:
            filterset_fields = ["tipo"]

    assert list(_Campos.filterset_class.base_filters) == ["tipo"]

    @customize_crud(RegiaoMunicipal)
    class _Padrao:
        filterset_class = None

        class ListView:
            filterset_fields = None

    # None é o filterset padrão, do layout, como no Django; o model não tem layout
    assert (
        dict(registro.get_crud_for_model(RegiaoMunicipal).filterset_class.base_filters)
        == {}
    )


@pytest.mark.spec("CRUD-GER-009")
def test_filterset_fields_filtra_a_listagem(operador, urlconf):
    @customize_crud(RegiaoMunicipal)
    class _Regiao:
        class ListView:
            filterset_fields = ["tipo"]

    urlconf.montar()
    RegiaoMunicipal.objects.create(nome="Centro", tipo="AU")
    RegiaoMunicipal.objects.create(nome="Vila", tipo="AR")

    assert operador.get(LISTA, {"tipo": "AR"}).content.decode() == "Vila;"


@pytest.mark.spec("CRUD-GER-012")
def test_par_declarado_junto_interrompe_a_montagem(operador):
    with pytest.raises(ImproperlyConfigured, match="declara form_class e fields"):

        @customize_crud(RegiaoMunicipal)
        class _Form:
            class CreateView:
                form_class = SoNomeForm
                fields = ["tipo"]

    with pytest.raises(
        ImproperlyConfigured, match="declara filterset_class e filterset_fields"
    ):

        @customize_crud(RegiaoMunicipal)
        class _Busca:
            class ListView:
                filterset_class = PorNomeFilterSet
                filterset_fields = ["tipo"]


@pytest.mark.spec("CRUD-GER-010")
def test_template_name_da_view_vence(operador, urlconf, templates):
    templates.usar({"regiao/minha_lista.html": "minha lista"})

    @customize_crud(RegiaoMunicipal)
    class _Regiao:
        class ListView:
            template_name = "regiao/minha_lista.html"

    urlconf.montar()

    assert operador.get(LISTA).content.decode() == "minha lista"
    # a view que não declara continua com os nomes do CRUD gerado
    assert operador.get(NOVO).content.decode() == "nome;tipo;"


@pytest.mark.spec("CRUD-GER-011")
def test_success_url_da_view_vence(operador, urlconf):
    @customize_crud(RegiaoMunicipal)
    class _Regiao:
        class CreateView:
            success_url = "/feito/{id}/"

        class DeleteView:
            success_url = "/apagado/"

    urlconf.montar()

    criada = operador.post(NOVO, {"nome": "Centro", "tipo": "AU"})
    regiao = RegiaoMunicipal.objects.get(nome="Centro")
    assert criada.url == f"/feito/{regiao.pk}/"
    # a alteração, sem declaração, continua levando ao detalhe
    alterada = operador.post(EDITAR.format(pk=regiao.pk), {"nome": "C", "tipo": "AU"})
    assert alterada.url == DETALHE.format(pk=regiao.pk)
    assert operador.post(APAGAR.format(pk=regiao.pk)).url == "/apagado/"


@pytest.mark.spec("CRUD-GER-007")
def test_metodos_da_view_declarada_seguem_a_cadeia_com_super(operador, urlconf):
    @customize_crud(RegiaoMunicipal)
    class _Regiao:
        class ListView:
            def get_queryset(self):
                return super().get_queryset().filter(tipo="AR")

            def get_context_data(self, **kwargs):
                context = super().get_context_data(**kwargs)
                context["marca"] = "declarada"
                return context

    urlconf.montar()
    RegiaoMunicipal.objects.create(nome="Centro", tipo="AU")
    RegiaoMunicipal.objects.create(nome="Vila", tipo="AR")

    lista = operador.get(LISTA)
    assert lista.content.decode() == "Vila;"
    assert lista.context["marca"] == "declarada"
    # o que a base do CRUD põe no contexto continua lá
    assert lista.context["crud"] is _Regiao


@pytest.mark.spec("CRUD-GER-003")
def test_heranca_da_view_generica_e_do_tipo_do_crud(operador, registro, urlconf):
    montado = registro.get_crud_for_model(RegiaoMunicipal)

    @customize_crud(RegiaoMunicipal)
    class _Regiao(CrudType):
        help_topic = "ajuda_regiao"

        class CreateView(CrudType.CreateView):
            def get_initial(self):
                return {**super().get_initial(), "nome": "Inicial"}

    urlconf.montar()

    assert issubclass(_Regiao.CreateView, montado.CreateView)
    assert _Regiao.CreateView.crud is _Regiao
    formulario = operador.get(NOVO)
    assert formulario.context["form"]["nome"].value() == "Inicial"
    assert formulario.context["help_topic"] == "ajuda_regiao"
    # o que a classe herda do tipo do CRUD não conta como declaração
    assert issubclass(_Regiao.ListView, montado.ListView)
    assert _Regiao.ListView.paginate_by == 20
    assert _Regiao.get_form_class("update") is montado.get_form_class("update")


@pytest.mark.spec("CRUD-GER-020")
def test_customizacao_nao_abre_a_permissao(registro, urlconf, client, usuario_comum):
    registro.build_class([RegiaoMunicipal])

    @customize_crud(RegiaoMunicipal)
    class _Regiao:
        class ListView:
            filterset_class = None

        class CreateView(CrudType.CreateView):
            form_class = SoNomeForm

        class DetailView:
            pass

        class UpdateView:
            fields = ["nome"]

        class DeleteView:
            success_url = "/apagado/"

    regiao = RegiaoMunicipal.objects.create(nome="Centro", tipo="AU")
    urlconf.montar()
    rotas = [
        rota.format(pk=regiao.pk) for rota in (LISTA, NOVO, DETALHE, EDITAR, APAGAR)
    ]

    for rota in rotas:
        resposta = client.get(rota)
        assert resposta.status_code == 302, rota
        assert resposta.url.startswith("/login/"), rota

    client.force_login(usuario_comum)
    for rota in rotas:
        assert client.get(rota).status_code == 403, rota
    assert client.post(NOVO, {"nome": "Outra"}).status_code == 403
    assert client.post(APAGAR.format(pk=regiao.pk)).status_code == 403
    assert list(RegiaoMunicipal.objects.values_list("nome", flat=True)) == ["Centro"]
