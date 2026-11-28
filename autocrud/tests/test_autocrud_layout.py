"""Layout version 3 do CRUD gerado (docs/specs/crud/layout.md)."""

import ast
import re
from pathlib import Path
from textwrap import dedent

import django_filters
import pytest
from django import forms
from django.apps import apps
from django.core.exceptions import ImproperlyConfigured
from django.template import TemplateDoesNotExist
from django.template import loader as template_loader
from django_filters.views import FilterView

from autobase.services import ServicoDoModel
from autocrud.autocrud import CrudListView, customize_crud
from autocrud.layouts import (
    Cell,
    Diagram,
    LayoutFile,
    LayoutParser,
    LayoutPath,
    LayoutSource,
    Row,
)
from cmj.core.models import AreaTrabalho, Bairro, Distrito, RegiaoMunicipal, Trecho
from sapl.materia.models import Tramitacao

pytestmark = pytest.mark.django_db

BAIRRO_ARQ = "core/bairro_layout.yaml"


class PorModel:
    """Separa um texto de layout com uma ou mais chaves de model nos arquivos de cada
    model, como o projeto exige: um arquivo por model (CRUD-LAY-001). O que vem antes da
    primeira chave, como o ``{% load i18n %}``, entra em todos."""

    @staticmethod
    def nome(chave):
        model = next(m for m in apps.get_models() if m.__name__ == chave)
        return f"{model._meta.app_label}/{model._meta.model_name}_layout.yaml"

    @classmethod
    def arquivos(cls, texto):
        cabecalho, blocos, atual = [], {}, None
        for linha in texto.splitlines(keepends=True):
            achado = re.match(r"^([A-Z]\w*):", linha)
            if achado:
                atual = achado.group(1)
                blocos[atual] = []
            if atual is None:
                cabecalho.append(linha)
            else:
                blocos[atual].append(linha)
        return {
            cls.nome(chave): "".join(cabecalho + linhas)
            for chave, linhas in blocos.items()
        }


class Yaml:
    """Conteúdo de arquivo de layout, escrito no teste com a indentação do código."""

    @staticmethod
    def de(texto):
        return dedent(texto).lstrip("\n")


BAIRRO = Yaml.de("""
    {% load i18n %}
    Bairro:
      version: 3
      ListView:
        busca:
          12:
            {% trans 'Pesquisar' %}:
              12:
              - nome__icontains:8 codigo
              - inexistente
        tabela:
        - nome
        - codigo outros_nomes
        - regiao__nome|maiusculas
      DetailView:
        12 1:
          {% trans 'Dados' %}:
            6 1:
            - nome
            6 2:
            - codigo
        12 2:
          {% trans 'Outros' %}:
            12:
            - outros_nomes
            - trechos_set
            - nome|destaque
      UpdateView:
        12:
          Alterar:
            12:
            - nome
    """)


def nomes(no):
    return list(no.names())


class ExibicoesDoBairro:
    """Funções de exibição que o layout ``BAIRRO`` cita (CRUD-TEL-022)."""

    def exibir_destaque(self, obj, nome):
        return getattr(obj, nome)

    def exibir_maiusculas(self, obj, nome):
        return str(obj).upper()


class ServicoQueEsconde(ServicoDoModel):
    """Esconde da listagem os bairros cujo nome começa por "Oculto"."""

    def visiveis(self, usuario, queryset):
        return queryset.exclude(nome__startswith="Oculto")


class ServicoQueRestringe(ServicoDoModel):
    """Restringe as escolhas de bairro a um registro e anota o usuário que recebeu."""

    def __init__(self, bairro_permitido):
        self.bairro_permitido = bairro_permitido
        self.usuarios_de_opcoes = []

    def opcoes(self, usuario, campo, queryset):
        self.usuarios_de_opcoes.append((usuario, campo))
        if campo == "bairro":
            return queryset.filter(pk=self.bairro_permitido.pk)
        return queryset


# Arquivo e leitura


@pytest.mark.spec("CRUD-LAY-001")
def test_cada_model_tem_o_seu_arquivo(registro, templates):
    templates.usar({BAIRRO_ARQ: BAIRRO})
    registro.build_class([Bairro, Distrito])

    bairro = registro.get_crud_for_model(Bairro).layout
    assert bairro.origin == BAIRRO_ARQ
    assert nomes(bairro.detail) == [
        "nome",
        "codigo",
        "outros_nomes",
        "trechos_set",
        "nome",
    ]
    # sem o arquivo do model, o layout padrão
    assert registro.get_crud_for_model(Distrito).layout.origin == ""


@pytest.mark.spec("CRUD-LAY-001", "CRUD-LAY-004")
def test_arquivo_proprio_com_outra_chave_interrompe(registro, templates):
    templates.usar({BAIRRO_ARQ: "Distrito:\n  version: 3\n"})
    with pytest.raises(ImproperlyConfigured, match="só a chave Bairro; achou Distrito"):
        registro.build_class([Bairro])


@pytest.mark.spec("CRUD-LAY-001")
def test_nomes_dos_arquivos_vem_das_settings(registro, templates, settings):
    templates.usar({"telas/core-distrito.yaml": BAIRRO.replace("Bairro", "Distrito")})
    settings.AUTOCRUD = {"LAYOUT_TEMPLATE": "telas/{app_label}-{model_name}.yaml"}
    registro.build_class([Distrito])

    assert registro.get_crud_for_model(Distrito).layout.origin == (
        "telas/core-distrito.yaml"
    )

    del settings.AUTOCRUD
    padrao = LayoutSource.from_settings()
    assert padrao.layout_file.template_name == LayoutSource.DEFAULT_TEMPLATE

    # o arquivo é de um model só: o nome precisa de {model_name}
    with pytest.raises(ImproperlyConfigured, match="precisa de {model_name}"):
        LayoutFile("{app_label}/layouts.yaml")


@pytest.mark.spec("CRUD-LAY-002")
def test_arquivo_e_template_renderizado_e_lido_como_yaml(registro, templates):
    templates.usar(PorModel.arquivos(Yaml.de("""
                {% load i18n %}
                Distrito:
                  version: 3
                  DetailView:
                    12:
                      {% trans 'Dados do Distrito' %}:
                        12:
                        - nome
                {% if False %}
                        - escondido
                {% endif %}
                """)))
    registro.build_class([Distrito])

    detail = registro.get_crud_for_model(Distrito).layout.detail
    assert detail.children[0].children[0].legend == "Dados do Distrito"
    assert nomes(detail) == ["nome"]


@pytest.mark.spec("CRUD-LAY-002")
def test_primeiro_arquivo_achado_vale_inteiro(registro, templates, settings):
    primeiro = Yaml.de("""
        Bairro:
          version: 3
          DetailView:
            12:
              Primeiro:
                12:
                - nome
        """)
    segundo = BAIRRO
    # duas pastas de templates, na ordem
    settings.TEMPLATES = [
        {
            "BACKEND": "django.template.backends.django.DjangoTemplates",
            "OPTIONS": {
                "loaders": [
                    ("django.template.loaders.locmem.Loader", {BAIRRO_ARQ: primeiro}),
                    ("django.template.loaders.locmem.Loader", {BAIRRO_ARQ: segundo}),
                ]
            },
        }
    ]
    registro.build_class([Bairro])

    # o arquivo da primeira pasta vale inteiro: nada vem do da segunda
    layout = registro.get_crud_for_model(Bairro).layout
    assert nomes(layout.detail) == ["nome"]
    assert nomes(layout.listing.search) == []


@pytest.mark.spec("CRUD-LAY-003")
def test_layout_lido_uma_vez_por_arquivo_e_nao_por_requisicao(
    registro, urlconf, templates, client, superusuario, monkeypatch
):
    templates.usar(PorModel.arquivos(BAIRRO))
    lidos = []
    original = template_loader.get_template

    def get_template(nome, *args, **kwargs):
        if nome.endswith("_layout.yaml"):
            lidos.append(nome)
        return original(nome, *args, **kwargs)

    monkeypatch.setattr(template_loader, "get_template", get_template)
    registro.build_class([Bairro, Distrito, RegiaoMunicipal])
    customize_crud(Bairro)(ExibicoesDoBairro)

    assert sorted(lidos) == [
        "core/bairro_layout.yaml",
        "core/distrito_layout.yaml",
        "core/regiaomunicipal_layout.yaml",
    ]

    urlconf.montar()
    client.force_login(superusuario)
    bairro = Bairro.objects.create(nome="Centro", codigo=1)
    for rota in ("", "novo/", f"{bairro.pk}/", f"{bairro.pk}/editar/"):
        assert client.get(f"/sistema/bairro/{rota}").status_code == 200
    assert len(lidos) == 3


@pytest.mark.spec("CRUD-LAY-004")
@pytest.mark.parametrize(
    "conteudo, problema",
    [
        ("Bairro: [", "YAML inválido"),
        ("{% if %}", "template inválido"),
        ("- Bairro\n- Distrito\n", "deve ser um mapa"),
        ("Bairros:\n  version: 3\n", "só a chave Bairro; achou Bairros"),
        ("Bairro:\n  DetailView: {}\n", "Bairro: falta `version: 3` (achou None)"),
        ("Bairro:\n  version: 2\n", "falta `version: 3` (achou 2)"),
        ("Bairro:\n  version: 3\n  Detalhe: {}\n", "chave desconhecida Detalhe"),
        (
            "Bairro:\n  version: 3\n  ListView:\n    pesquisa: {}\n",
            "Bairro > ListView: chave desconhecida pesquisa",
        ),
        (
            "Bairro:\n  version: 3\n  DetailView:\n    13:\n      X: {}\n",
            "Bairro > DetailView > 13: a chave 13 deve começar pela largura",
        ),
        (
            "Bairro:\n  version: 3\n  DetailView:\n    12:\n      X:\n        col-md-6:\n"
            "        - nome\n",
            "a chave 'col-md-6' deve começar pela largura",
        ),
        (
            "Bairro:\n  version: 3\n  DetailView:\n    12:\n      X:\n        12:\n"
            "        - nome:col\n",
            "a largura da célula 'nome:col' deve ser um número de 1 a 12",
        ),
        (
            "Bairro:\n  version: 3\n  DetailView:\n    12:\n      X:\n        12: nome\n",
            "esperava uma lista, achou str",
        ),
    ],
)
def test_arquivo_fora_do_formato_interrompe_a_montagem(
    registro, templates, conteudo, problema
):
    templates.usar({BAIRRO_ARQ: conteudo})

    with pytest.raises(ImproperlyConfigured) as erro:
        registro.build_class([Bairro])

    mensagem = str(erro.value)
    assert mensagem.startswith(f"autocrud: layout {BAIRRO_ARQ}")
    assert problema in mensagem


# Chave do model e diagrama


@pytest.mark.spec("CRUD-LAY-005", "CRUD-LAY-006", "CRUD-LAY-007")
def test_chave_unica_com_as_views_e_criacao_usa_o_detalhe(registro, templates):
    templates.usar(PorModel.arquivos(BAIRRO))
    registro.build_class([Bairro])

    layout = registro.get_crud_for_model(Bairro).layout
    assert layout.create is layout.detail
    assert nomes(layout.update) == ["nome"]
    assert nomes(layout.listing.search) == ["nome__icontains", "codigo", "inexistente"]
    assert [nomes(coluna) for coluna in layout.listing.table.children] == [
        ["nome"],
        ["codigo", "outros_nomes"],
        ["regiao__nome"],
    ]


@pytest.mark.spec("CRUD-LAY-008", "CRUD-LAY-019")
def test_largura_na_chave_e_sufixo_para_larguras_iguais(registro, templates):
    templates.usar(PorModel.arquivos(Yaml.de("""
                Bairro:
                  version: 3
                  DetailView:
                    12 1:
                      Dados:
                        4 1:
                        - nome
                        4 2:
                        - codigo
                        4 3:
                        - outros_nomes
                    6 a:
                      Mais:
                        12:
                        - nome
                    6 b:
                      Outros:
                        12:
                        - codigo
                """)))
    registro.build_class([Bairro])

    grupos = registro.get_crud_for_model(Bairro).layout.detail.children
    assert [(grupo.width, grupo.key) for grupo in grupos] == [
        (12, "12 1"),
        (6, "6 a"),
        (6, "6 b"),
    ]
    colunas = grupos[0].children[0].children
    assert [(coluna.width, coluna.key) for coluna in colunas] == [
        (4, "4 1"),
        (4, "4 2"),
        (4, "4 3"),
    ]
    assert [fieldset.legend for grupo in grupos for fieldset in grupo.children] == [
        "Dados",
        "Mais",
        "Outros",
    ]


@pytest.mark.spec("CRUD-LAY-019")
def test_chave_identica_repetida_interrompe(registro, templates):
    templates.usar(PorModel.arquivos(Yaml.de("""
                Bairro:
                  version: 3
                  DetailView:
                    12:
                      Dados:
                        6:
                        - nome
                        6:
                        - codigo
                """)))
    with pytest.raises(ImproperlyConfigured, match="chave repetida 6"):
        registro.build_class([Bairro])


@pytest.mark.spec("CRUD-LAY-009")
def test_celula_com_largura_distribuida_e_funcao_de_exibicao():
    parser = LayoutParser()
    caminho = LayoutPath("teste")

    def larguras(linha):
        return parser.row(linha, caminho).spans()

    assert larguras("a b c") == (4, 4, 4)
    assert larguras("a:6 b c") == (6, 3, 3)
    assert larguras("a:4 b") == (4, 8)
    assert larguras("a b") == (6, 6)
    assert larguras("a:8 b:4 c") == (8, 4, 1)

    celula = parser.cell("materia|fk_urlize_for_detail:4", caminho)
    assert celula == Cell(name="materia", width=4, display="fk_urlize_for_detail")
    # a linha restrita distribui de novo o que falta para 12
    linha = Row(children=(Cell(name="a"), Cell(name="b")))
    assert linha.restricted_to({"a"}).spans() == (12,)


@pytest.mark.spec("CRUD-LAY-010")
def test_telas_recebem_o_layout_como_estrutura_neutra(
    registro, urlconf, templates, client, superusuario
):
    templates.usar(PorModel.arquivos(BAIRRO))
    registro.build_class([Bairro])
    customize_crud(Bairro)(ExibicoesDoBairro)
    urlconf.montar()
    client.force_login(superusuario)
    crud = registro.get_crud_for_model(Bairro)
    bairro = Bairro.objects.create(nome="Centro", codigo=1)

    detalhe = client.get(f"/sistema/bairro/{bairro.pk}/")
    assert detalhe.context["layout"] is crud.layout.detail
    assert isinstance(detalhe.context["layout"], Diagram)

    lista = client.get("/sistema/bairro/")
    assert lista.context["table"] is crud.layout.listing.table
    assert isinstance(lista.context["filter"].layout, Diagram)

    assert isinstance(
        client.get("/sistema/bairro/novo/").context["form"].layout, Diagram
    )


# Forms


@pytest.mark.spec("CRUD-LAY-011")
def test_cada_form_tem_os_campos_editaveis_do_seu_diagrama(registro, templates):
    templates.usar(PorModel.arquivos(BAIRRO))
    registro.build_class([Bairro])
    crud = registro.get_crud_for_model(Bairro)

    # o detalhe, usado na criação, cita relação reversa e função de exibição
    assert list(crud.get_form_class("create").base_fields) == [
        "nome",
        "codigo",
        "outros_nomes",
    ]
    assert list(crud.get_form_class("update").base_fields) == ["nome"]


@pytest.mark.spec("CRUD-LAY-012")
def test_form_leva_o_diagrama_restrito_e_os_campos_nao_citados_no_fim(
    registro, templates
):
    class BairroForm(forms.ModelForm):
        class Meta:
            model = Bairro
            fields = ["nome", "codigo", "outros_nomes"]
            widgets = {"codigo": forms.HiddenInput}

    templates.usar(PorModel.arquivos(Yaml.de("""
                Bairro:
                  version: 3
                  DetailView:
                    12 1:
                      Dados:
                        8:
                        - nome:6 trechos_set
                        4:
                        - trechos_set
                    12 2:
                      Vazio:
                        12:
                        - trechos_set
                """)))
    registro.build_class([Bairro])

    @customize_crud(Bairro)
    class _Bairro:
        form_class = BairroForm

    layout = _Bairro.get_form_class("create")().layout
    # só o que o form tem; coluna, fieldset e grupo vazios saem; o oculto não entra
    assert nomes(layout) == ["nome", "outros_nomes"]
    dados, fim = layout.children
    assert [coluna.key for coluna in dados.children[0].children] == ["8"]
    assert fim.children[0].legend == ""
    assert nomes(fim) == ["outros_nomes"]


@pytest.mark.spec("CRUD-LAY-013")
def test_form_proprio_recebe_o_diagrama_ou_fica_com_o_seu(registro, templates):
    class ComCampoExtra(forms.ModelForm):
        apelido = forms.CharField()

        class Meta:
            fields = ["nome"]

    class ComLayoutNaClasse(forms.ModelForm):
        layout = Diagram.of_fields(["nome"], "Meu")

        class Meta:
            fields = ["nome", "codigo"]

    class ComLayoutNoInit(forms.ModelForm):
        class Meta:
            fields = ["nome"]

        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.layout = Diagram.of_fields(["nome"], "Do init")

    templates.usar(PorModel.arquivos(Yaml.de("""
                Bairro:
                  version: 3
                  DetailView:
                    12:
                      Dados:
                        12:
                        - apelido nome
                """)))
    registro.build_class([Bairro])

    @customize_crud(Bairro)
    class _Bairro:
        form_class = ComCampoExtra

    assert nomes(_Bairro.get_form_class("create")().layout) == ["apelido", "nome"]

    # o form que define o próprio layout fica com ele, como o layout_key = None do legado
    crud = registro.get_crud_for_model(Bairro)
    na_classe = crud.builder.build_forms(crud, ComLayoutNaClasse)["create"]()
    assert na_classe.layout is ComLayoutNaClasse.layout
    no_init = crud.builder.build_forms(crud, ComLayoutNoInit)["update"]()
    assert no_init.layout.children[0].children[0].legend == "Do init"


# Listagem


@pytest.mark.spec("CRUD-LAY-014")
def test_listagem_e_filterview_sobre_os_registros_visiveis(
    registro, urlconf, templates, client, superusuario, monkeypatch
):
    monkeypatch.setattr(Bairro, "service", ServicoQueEsconde(), raising=False)
    templates.usar(PorModel.arquivos(BAIRRO))
    registro.build_class([Bairro])
    customize_crud(Bairro)(ExibicoesDoBairro)
    urlconf.montar()
    client.force_login(superusuario)
    centro = Bairro.objects.create(nome="Centro", codigo=1)
    Bairro.objects.create(nome="Oculto Centro", codigo=2)
    Bairro.objects.create(nome="Vila", codigo=3)

    assert issubclass(CrudListView, FilterView)
    filtrada = client.get("/sistema/bairro/", {"nome__icontains": "centro"})
    assert list(filtrada.context["object_list"]) == [centro]

    invalida = client.get("/sistema/bairro/", {"codigo": "abc"})
    assert list(invalida.context["object_list"]) == []
    assert invalida.context["filter"].errors


@pytest.mark.spec("CRUD-LAY-015")
def test_filtros_da_busca_no_formato_do_django_filter(registro, templates):
    templates.usar(PorModel.arquivos(Yaml.de("""
                Trecho:
                  version: 3
                  ListView:
                    busca:
                      12:
                        Pesquisar:
                          12:
                          - bairro bairro__nome__icontains lado
                          - numero_inicial__gte numero_inicial__lte
                          - inexistente bairro__icontains q
                """)))

    class TrechoFilterSet(django_filters.FilterSet):
        q = django_filters.CharFilter(field_name="search", lookup_expr="icontains")

    registro.build_class([Trecho])
    gerado = registro.get_crud_for_model(Trecho).filterset_class
    assert list(gerado.base_filters) == [
        "bairro",
        "bairro__nome__icontains",
        "lado",
        "numero_inicial__gte",
        "numero_inicial__lte",
    ]

    @customize_crud(Trecho)
    class _Trecho:
        filterset_class = TrechoFilterSet

    # o filtro declarado entra; o nome que não é campo e lookup continua fora
    assert "q" in _Trecho.filterset_class.base_filters
    assert "inexistente" not in _Trecho.filterset_class.base_filters
    assert "bairro__icontains" not in _Trecho.filterset_class.base_filters


@pytest.mark.spec("CRUD-LAY-016")
def test_filterset_leva_o_diagrama_da_busca_ou_fica_com_o_seu(registro, templates):
    templates.usar(PorModel.arquivos(BAIRRO))
    registro.build_class([Bairro])
    filterset_class = registro.get_crud_for_model(Bairro).filterset_class

    assert nomes(filterset_class(None).layout) == ["nome__icontains", "codigo"]

    class ComLayout(django_filters.FilterSet):
        layout = Diagram.of_fields(["nome"], "Minha busca")

        class Meta:
            fields = ["nome"]

    @customize_crud(Bairro)
    class _Bairro:
        filterset_class = ComLayout

    assert _Bairro.filterset_class(None).layout is ComLayout.layout


@pytest.mark.spec("CRUD-LAY-017")
def test_tabela_lista_as_colunas_e_junta_nomes_na_mesma_celula(registro, templates):
    templates.usar(PorModel.arquivos(BAIRRO))
    registro.build_class([Bairro])

    colunas = registro.get_crud_for_model(Bairro).layout.listing.table.children
    assert [len(coluna.children) for coluna in colunas] == [1, 2, 1]
    assert colunas[2].children[0] == Cell(name="regiao__nome", display="maiusculas")


# Sem layout


@pytest.mark.spec("CRUD-LAY-018")
def test_model_sem_layout_usa_o_layout_padrao(registro, templates):
    templates.usar(PorModel.arquivos(Yaml.de("""
                Distrito:
                  version: 3
                  ListView:
                    tabela:
                    - nome
                """)))
    registro.build_class([Bairro, Distrito])

    bairro = registro.get_crud_for_model(Bairro).layout
    assert nomes(bairro.detail) == ["nome", "codigo", "outros_nomes"]
    assert bairro.detail.children[0].children[0].legend == "Bairro"
    assert bairro.create is bairro.detail and bairro.update is bairro.detail
    assert nomes(bairro.listing.search) == []
    assert nomes(bairro.listing.table) == ["__str__"]

    # num layout escrito, a parte ausente usa a do padrão
    distrito = registro.get_crud_for_model(Distrito).layout
    assert nomes(distrito.listing.table) == ["nome"]
    assert nomes(distrito.listing.search) == []
    assert nomes(distrito.detail) == ["nome"]


# Requisitos de segurança


@pytest.mark.spec("CRUD-LAY-020")
def test_gravacao_so_aplica_os_campos_do_form(
    registro, urlconf, templates, client, superusuario
):
    templates.usar(PorModel.arquivos(Yaml.de("""
                RegiaoMunicipal:
                  version: 3
                  DetailView:
                    12:
                      Região:
                        12:
                        - nome tipo
                  UpdateView:
                    12:
                      Região:
                        12:
                        - nome
                """)))
    registro.build_class([RegiaoMunicipal])
    urlconf.montar()
    client.force_login(superusuario)

    client.post("/sistema/regiaomunicipal/novo/", {"nome": "Centro", "tipo": "AU"})
    regiao = RegiaoMunicipal.objects.get(nome="Centro")

    alterada = client.post(
        f"/sistema/regiaomunicipal/{regiao.pk}/editar/",
        {"nome": "Centro Novo", "tipo": "OUTRO", "id": regiao.pk + 100},
    )
    assert alterada.status_code == 302
    regiao.refresh_from_db()
    assert regiao.nome == "Centro Novo"
    # tipo não está no form da alteração, e o id nunca está
    assert regiao.tipo == "AU"
    assert RegiaoMunicipal.objects.count() == 1


@pytest.mark.spec("CRUD-LAY-021")
def test_sem_layout_nenhuma_tela_oferece_relacao_com_usuario(registro, templates):
    registro.build_class([AreaTrabalho])
    crud = registro.get_crud_for_model(AreaTrabalho)

    relacoes_com_usuario = {"owner", "modifier", "operadores"}
    assert not relacoes_com_usuario & set(crud.layout.detail.names())
    for acao in ("create", "update"):
        assert not relacoes_com_usuario & set(crud.get_form_class(acao).base_fields)
    assert dict(crud.filterset_class.base_filters) == {}
    assert nomes(crud.layout.listing.table) == ["__str__"]

    # com layout, a relação entra só se o layout a citar
    templates.usar(PorModel.arquivos(Yaml.de("""
                AreaTrabalho:
                  version: 3
                  DetailView:
                    12:
                      Área:
                        12:
                        - nome operadores
                """)))
    registro.build_class([AreaTrabalho])
    form_class = registro.get_crud_for_model(AreaTrabalho).get_form_class("create")
    assert list(form_class.base_fields) == ["nome", "operadores"]


@pytest.mark.spec("CRUD-LAY-022")
def test_escolhas_de_relacao_nos_forms_e_na_busca_passam_pelo_opcoes(
    registro, urlconf, templates, client, superusuario, monkeypatch
):
    permitido = Bairro.objects.create(nome="Permitido", codigo=1)
    Bairro.objects.create(nome="Restrito", codigo=2)
    servico = ServicoQueRestringe(bairro_permitido=permitido)
    monkeypatch.setattr(Trecho, "service", servico, raising=False)
    templates.usar(PorModel.arquivos(Yaml.de("""
                Trecho:
                  version: 3
                  ListView:
                    busca:
                      12:
                        Pesquisar:
                          12:
                          - bairro lado
                  DetailView:
                    12:
                      Trecho:
                        12:
                        - bairro lado
                """)))
    registro.build_class([Trecho])
    urlconf.montar()
    client.force_login(superusuario)

    lista = client.get("/sistema/trecho/")
    assert list(lista.context["filter"].form.fields["bairro"].queryset) == [permitido]

    novo = client.get("/sistema/trecho/novo/")
    assert list(novo.context["form"].fields["bairro"].queryset) == [permitido]

    assert (superusuario, "bairro") in servico.usuarios_de_opcoes
    assert all(usuario == superusuario for usuario, _ in servico.usuarios_de_opcoes)


@pytest.mark.spec("CRUD-LAY-024")
def test_campos_do_servidor_so_entram_na_busca(registro, templates):
    templates.usar(PorModel.arquivos(Yaml.de("""
                Trecho:
                  version: 3
                  ListView:
                    busca:
                      12:
                        Pesquisar:
                          12:
                          - search__icontains lado
                    tabela:
                    - search
                    - lado
                  DetailView:
                    12:
                      Trecho:
                        12:
                        - search lado
                """)))
    registro.build_class([Trecho, Tramitacao])

    trecho = registro.get_crud_for_model(Trecho)
    assert nomes(trecho.layout.detail) == ["lado"]
    assert list(trecho.get_form_class("create").base_fields) == ["lado"]
    assert nomes(trecho.layout.listing.table) == ["lado"]
    # a busca textual pelo campo que o servidor preenche continua valendo
    assert list(trecho.filterset_class.base_filters) == ["search__icontains", "lado"]

    # sem layout escrito, o ip de quem registrou não entra em tela nenhuma
    tramitacao = registro.get_crud_for_model(Tramitacao)
    assert "ip" in [campo.name for campo in Tramitacao._meta.concrete_fields]
    for diagrama in (tramitacao.layout.detail, tramitacao.layout.listing.table):
        assert "ip" not in nomes(diagrama)
    for acao in ("create", "update"):
        assert "ip" not in tramitacao.get_form_class(acao).base_fields


@pytest.mark.spec("CRUD-LAY-023")
def test_yaml_lido_com_o_carregador_seguro(registro, templates, tmp_path):
    marca = tmp_path / "executou"
    templates.usar(PorModel.arquivos(Yaml.de(f"""
                Bairro: !!python/object/apply:os.mkdir
                - {marca}
                """)))
    with pytest.raises(ImproperlyConfigured, match="YAML inválido"):
        registro.build_class([Bairro])
    assert not marca.exists()


@pytest.mark.spec("CRUD-LAY-023")
def test_arquivo_do_layout_vem_do_model_e_das_settings():
    class Arquivos:
        def __init__(self):
            self.pedidos = []

        def get_template(self, nome):
            self.pedidos.append(nome)
            raise TemplateDoesNotExist(nome)

    arquivos = Arquivos()
    LayoutSource.from_settings(loader=arquivos).layout_for(Bairro)
    assert arquivos.pedidos == ["yamls/core/bairro_layout.yaml"]


def test_autocrud_nao_importa_sapl_nem_cmj():
    """O pacote é genérico, como o autoapi e o autobase."""
    for arquivo in Path(__file__).parents[1].glob("*.py"):
        if arquivo.name.startswith("test_") or arquivo.name == "conftest.py":
            continue
        for no in ast.walk(ast.parse(arquivo.read_text())):
            modulos = []
            if isinstance(no, ast.Import):
                modulos = [alias.name for alias in no.names]
            elif isinstance(no, ast.ImportFrom) and no.module:
                modulos = [no.module]
            for modulo in modulos:
                assert not re.match(r"(sapl|cmj)(\.|$)", modulo), (arquivo.name, modulo)
