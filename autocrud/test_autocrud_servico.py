"""O CRUD gerado aplica o contrato do serviço do model (docs/specs/servico/contrato.md)."""

import pytest
from django import forms
from django.core.exceptions import ValidationError

from autobase.services import ServicoDoModel
from autocrud.autocrud import ServicoFormMixin, customize_crud
from cmj.core.models import Distrito, RegiaoMunicipal
from cmj.core.services.s_model import CmjServicoDoModel
from sapl.parlamentares.models import Bloco, Partido

pytestmark = pytest.mark.django_db

LISTA = "/sistema/regiaomunicipal/"
NOVO = "/sistema/regiaomunicipal/novo/"
DETALHE = "/sistema/regiaomunicipal/{pk}/"
EDITAR = "/sistema/regiaomunicipal/{pk}/editar/"
APAGAR = "/sistema/regiaomunicipal/{pk}/apagar/"
NOVO_BLOCO = "/sistema/bloco/novo/"


class ServicoDeTeste(ServicoDoModel):
    """Serviço com regras simples, que registra as chamadas que recebe."""

    def __init__(self):
        self.chamadas = []
        self.acoes_negadas = set()
        self.recusa_na_gravacao = False

    def chamadas_de(self, metodo):
        return [chamada for chamada in self.chamadas if chamada[0] == metodo]

    def visiveis(self, usuario, queryset):
        return queryset.exclude(nome__startswith="Oculta")

    def pode(self, usuario, acao, obj=None):
        self.chamadas.append(("pode", usuario, acao, obj))
        if acao in self.acoes_negadas:
            return False
        return not (obj is not None and obj.nome.startswith("Travada"))

    def iniciais(self, usuario):
        return {"tipo": "AR"}

    def validar(self, usuario, obj, relacoes, criando):
        self.chamadas.append(("validar", usuario, obj.pk, obj.nome, criando))
        if obj.nome == "Recusada":
            raise ValidationError({"nome": "Nome recusado pelo serviço."})

    def salvar(self, usuario, obj, relacoes, criando):
        self.chamadas.append(("salvar", usuario, criando))
        if self.recusa_na_gravacao:
            raise ValidationError({"nome": "Recusa na gravação."})
        return super().salvar(usuario, obj, relacoes, criando)

    def excluir(self, usuario, obj):
        self.chamadas.append(("excluir", usuario, obj.pk))
        super().excluir(usuario, obj)


class ServicoDoBloco(ServicoDoModel):
    def opcoes(self, usuario, campo, queryset):
        if campo == "partidos":
            return queryset.filter(sigla="PERMITIDO")
        return queryset


class ServicoNoModel:
    """Põe um serviço no model durante o teste, como se fosse declarado na classe."""

    def __init__(self, monkeypatch):
        self.monkeypatch = monkeypatch

    def ligar(self, model, servico):
        self.monkeypatch.setattr(model, "service", servico, raising=False)
        servico.__set_name__(model, "service")
        return servico


@pytest.fixture
def servico_no_model(monkeypatch):
    return ServicoNoModel(monkeypatch)


@pytest.fixture
def servico(servico_no_model):
    return servico_no_model.ligar(RegiaoMunicipal, ServicoDeTeste())


@pytest.fixture
def operador(registro, urlconf, servico, client, superusuario):
    """Cliente com permissão de model em tudo: o que for recusado, é pelo serviço."""
    registro.build_class([RegiaoMunicipal])
    urlconf.montar()
    client.force_login(superusuario)
    return client


class ValidarPadraoContado:
    """Conta as chamadas ao ``validar`` padrão da base, sem que ele passe a contar como
    ``validar`` próprio de algum serviço."""

    def __init__(self, monkeypatch):
        self.chamadas = 0
        contador = self

        def validar(servico, usuario, obj, relacoes, criando):
            contador.chamadas += 1

        monkeypatch.setattr(ServicoDoModel, "validar", validar)


@pytest.mark.spec("SRV-CTR-017")
def test_form_sem_validar_proprio_deixa_o_validar_so_para_o_salvar(
    registro, urlconf, client, superusuario, monkeypatch
):
    registro.build_class([RegiaoMunicipal])
    urlconf.montar()
    client.force_login(superusuario)
    contado = ValidarPadraoContado(monkeypatch)

    resposta = client.post(NOVO, {"nome": "Centro", "tipo": "AU"})

    assert resposta.status_code == 302
    assert contado.chamadas == 1


@pytest.mark.spec("SRV-CTR-003")
def test_model_sem_servico_usa_a_camada_do_projeto(registro):
    registro.build_class([Distrito])

    servico = registro.get_crud_for_model(Distrito).get_servico()

    assert isinstance(servico, CmjServicoDoModel)
    assert servico.model is Distrito


@pytest.mark.spec("SRV-CTR-006", "SRV-CTR-020")
def test_listagem_mostra_so_os_visiveis(operador):
    RegiaoMunicipal.objects.create(nome="Centro", tipo="AU")
    RegiaoMunicipal.objects.create(nome="Oculta", tipo="AU")

    resposta = operador.get(LISTA)

    assert [regiao.nome for regiao in resposta.context["object_list"]] == ["Centro"]


@pytest.mark.spec("SRV-CTR-021")
def test_registro_fora_dos_visiveis_responde_404(operador):
    oculta = RegiaoMunicipal.objects.create(nome="Oculta", tipo="AU")

    for rota in (DETALHE, EDITAR, APAGAR):
        assert operador.get(rota.format(pk=oculta.pk)).status_code == 404, rota

    editar = operador.post(EDITAR.format(pk=oculta.pk), {"nome": "Outra", "tipo": "AU"})
    apagar = operador.post(APAGAR.format(pk=oculta.pk))
    assert (editar.status_code, apagar.status_code) == (404, 404)
    oculta.refresh_from_db()
    assert oculta.nome == "Oculta"


@pytest.mark.spec("SRV-CTR-007", "SRV-CTR-022")
def test_pode_recusa_o_registro_com_403_sem_gravar(operador, servico):
    travada = RegiaoMunicipal.objects.create(nome="Travada", tipo="AU")
    editar = EDITAR.format(pk=travada.pk)
    apagar = APAGAR.format(pk=travada.pk)

    assert operador.get(editar).status_code == 403
    assert operador.post(editar, {"nome": "Outra", "tipo": "AU"}).status_code == 403
    assert operador.post(apagar).status_code == 403

    travada.refresh_from_db()
    assert travada.nome == "Travada"
    assert ("update", travada) in [(c[2], c[3]) for c in servico.chamadas_de("pode")]
    assert servico.chamadas_de("salvar") == []
    assert servico.chamadas_de("excluir") == []


@pytest.mark.spec("SRV-CTR-007", "SRV-CTR-022")
def test_pode_recusa_a_acao_sem_registro_com_403(operador, servico):
    servico.acoes_negadas = {"create", "list"}

    assert operador.get(NOVO).status_code == 403
    assert operador.post(NOVO, {"nome": "Centro", "tipo": "AU"}).status_code == 403
    assert operador.get(LISTA).status_code == 403
    assert not RegiaoMunicipal.objects.exists()


@pytest.mark.spec("SRV-CTR-007", "SRV-CTR-022")
def test_pode_nao_amplia_a_permissao_da_rota(
    registro, urlconf, servico, client, usuario_comum
):
    # o serviço de teste permite a criação, mas a rota exige a permissão do model
    registro.build_class([RegiaoMunicipal])
    urlconf.montar()
    client.force_login(usuario_comum)

    assert client.get(NOVO).status_code == 403
    assert servico.chamadas_de("pode") == []


@pytest.mark.spec("SRV-CTR-008", "SRV-CTR-023")
def test_escolhas_de_relacao_vem_do_servico(
    registro, urlconf, servico_no_model, client, superusuario
):
    servico_no_model.ligar(Bloco, ServicoDoBloco())
    permitido = Partido.objects.create(sigla="PERMITIDO", nome="Permitido")
    outro = Partido.objects.create(sigla="OUTRO", nome="Outro")
    registro.build_class([Bloco])
    urlconf.montar("parlamentares")
    client.force_login(superusuario)
    dados = {"nome": "Bloco", "data_criacao": "2026-01-01"}

    formulario = client.get(NOVO_BLOCO)
    assert list(formulario.context["form"].fields["partidos"].queryset) == [permitido]

    recusado = client.post(NOVO_BLOCO, {**dados, "partidos": [outro.pk]})
    assert recusado.status_code == 200
    assert "partidos" in recusado.context["form"].errors
    assert not Bloco.objects.exists()

    aceito = client.post(NOVO_BLOCO, {**dados, "partidos": [permitido.pk]})
    assert aceito.status_code == 302
    assert list(Bloco.objects.get().partidos.all()) == [permitido]


@pytest.mark.spec("SRV-CTR-024")
def test_servico_recebe_o_usuario_da_requisicao(operador, servico, superusuario):
    operador.post(NOVO, {"nome": "Centro", "tipo": "AU", "usuario": "outro"})

    assert {chamada[1] for chamada in servico.chamadas} == {superusuario}


@pytest.mark.spec("SRV-CTR-010", "SRV-CTR-017", "SRV-CTR-025")
def test_recusa_do_validar_volta_no_campo_sem_gravar(operador, servico):
    resposta = operador.post(NOVO, {"nome": "Recusada", "tipo": "AU"})

    assert resposta.status_code == 200
    assert resposta.context["form"].errors["nome"] == ["Nome recusado pelo serviço."]
    assert not RegiaoMunicipal.objects.exists()
    assert servico.chamadas_de("salvar") == []


@pytest.mark.spec("SRV-CTR-010", "SRV-CTR-017")
def test_validar_recebe_o_objeto_com_os_dados_ainda_nao_salvo(
    operador, servico, superusuario
):
    operador.post(NOVO, {"nome": "Centro", "tipo": "AU"})
    assert servico.chamadas_de("validar")[0] == (
        "validar",
        superusuario,
        None,
        "Centro",
        True,
    )

    regiao = RegiaoMunicipal.objects.get(nome="Centro")
    operador.post(EDITAR.format(pk=regiao.pk), {"nome": "Centro Novo", "tipo": "AU"})
    assert servico.chamadas_de("validar")[-1][2:] == (regiao.pk, "Centro Novo", False)


@pytest.mark.spec("SRV-CTR-017")
def test_validar_nao_roda_com_campo_invalido(operador, servico):
    resposta = operador.post(NOVO, {"nome": "Centro", "tipo": "XX"})

    assert "tipo" in resposta.context["form"].errors
    assert servico.chamadas_de("validar") == []


@pytest.mark.spec("SRV-CTR-017")
def test_todo_form_do_crud_leva_o_mixin_do_contrato(registro):
    class FormDaView(forms.ModelForm):
        class Meta:
            model = RegiaoMunicipal
            fields = ["nome"]

    class FormDeclarado(forms.ModelForm):
        class Meta:
            fields = ["nome"]

    registro.build_class([RegiaoMunicipal, Distrito, Bloco])

    # declarado na view, declarado no contêiner e o padrão
    @customize_crud(RegiaoMunicipal)
    class _Regiao:
        class CreateView:
            form_class = FormDaView

        class UpdateView:
            fields = ["tipo"]

    @customize_crud(Distrito)
    class _Distrito:
        form_class = FormDeclarado

    for model in (RegiaoMunicipal, Distrito, Bloco):
        crud = registro.get_crud_for_model(model)
        for acao in ("create", "update"):
            assert issubclass(crud.get_form_class(acao), ServicoFormMixin), model


@pytest.mark.spec("SRV-CTR-011")
def test_gravacao_valida_de_novo_e_a_recusa_tardia_volta_no_campo(operador, servico):
    operador.post(NOVO, {"nome": "Centro", "tipo": "AU"})
    # no form e de novo no salvar
    assert len(servico.chamadas_de("validar")) == 2

    servico.recusa_na_gravacao = True
    resposta = operador.post(NOVO, {"nome": "Vila", "tipo": "AU"})

    assert resposta.status_code == 200
    assert resposta.context["form"].errors["nome"] == ["Recusa na gravação."]
    assert not RegiaoMunicipal.objects.filter(nome="Vila").exists()


@pytest.mark.spec("SRV-CTR-009")
def test_criacao_abre_com_os_iniciais_do_servico(operador):
    resposta = operador.get(NOVO)

    assert resposta.context["form"].initial["tipo"] == "AR"


@pytest.mark.spec("SRV-CTR-012")
def test_exclusao_passa_pelo_servico(operador, servico, superusuario):
    regiao = RegiaoMunicipal.objects.create(nome="Centro", tipo="AU")

    resposta = operador.post(APAGAR.format(pk=regiao.pk))

    assert resposta.status_code == 302
    assert servico.chamadas_de("excluir") == [("excluir", superusuario, regiao.pk)]
    assert not RegiaoMunicipal.objects.filter(pk=regiao.pk).exists()
