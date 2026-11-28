"""A API gerada aplica o contrato do serviço do model (docs/specs/servico/contrato.md)."""

import datetime

import pytest
from django.core.exceptions import ImproperlyConfigured, ValidationError
from rest_framework.test import APIClient

from autoapi.autoapi import ApiViewSetConstrutor, ServicoSerializerMixin
from autobase.services import ServicoDoModel
from cmj.core.models import Bi, RegiaoMunicipal
from cmj.painelset.signals_sync_refresh import restringe_por_registro
from sapl.parlamentares.models import Bloco, Partido

pytestmark = pytest.mark.django_db

ROTA = "/api/core/regiaomunicipal/"
DETALHE = "/api/core/regiaomunicipal/{pk}/"


class ServicoDeTeste(ServicoDoModel):
    """Serviço com regras simples, que registra as chamadas que recebe."""

    def __init__(self):
        self.chamadas = []
        self.acoes_negadas = set()

    def chamadas_de(self, metodo):
        return [chamada for chamada in self.chamadas if chamada[0] == metodo]

    def visiveis(self, usuario, queryset):
        return queryset.exclude(nome__startswith="Oculta")

    def pode(self, usuario, acao, obj=None):
        self.chamadas.append(("pode", usuario, acao, obj))
        if acao in self.acoes_negadas:
            return False
        return not (obj is not None and obj.nome.startswith("Travada"))

    def validar(self, usuario, obj, relacoes, criando):
        self.chamadas.append(("validar", usuario, obj.pk, obj.nome, obj.tipo, criando))
        if obj.nome == "Recusada":
            raise ValidationError({"nome": "Nome recusado pelo serviço."})

    def salvar(self, usuario, obj, relacoes, criando):
        self.chamadas.append(("salvar", usuario, criando))
        return super().salvar(usuario, obj, relacoes, criando)


class ServicoDoPartido(ServicoDoModel):
    def visiveis(self, usuario, queryset):
        return queryset.exclude(sigla="OCULTO")


class ServicoNoModel:
    """Põe um serviço no model durante o teste, como se fosse declarado na classe."""

    def __init__(self, monkeypatch):
        self.monkeypatch = monkeypatch

    def ligar(self, model, servico):
        self.monkeypatch.setattr(model, "service", servico, raising=False)
        servico.__set_name__(model, "service")
        return servico


class Respostas:
    @staticmethod
    def itens(resposta):
        dados = resposta.json()
        return dados["results"] if isinstance(dados, dict) else dados


@pytest.fixture
def servico_no_model(monkeypatch):
    return ServicoNoModel(monkeypatch)


@pytest.fixture
def servico(servico_no_model):
    return servico_no_model.ligar(RegiaoMunicipal, ServicoDeTeste())


@pytest.fixture
def superusuario(django_user_model):
    return django_user_model.objects.create_superuser(
        email="super@api-servico.teste", password="senha-de-teste"
    )


@pytest.fixture
def api(superusuario):
    """Cliente com permissão de model em tudo: o que for recusado, é pelo serviço."""
    cliente = APIClient()
    cliente.force_login(superusuario)
    return cliente


@pytest.mark.spec("SRV-CTR-006", "SRV-CTR-028")
def test_lista_da_api_mostra_so_os_visiveis(api, servico):
    RegiaoMunicipal.objects.create(nome="Centro", tipo="AU")
    RegiaoMunicipal.objects.create(nome="Oculta", tipo="AU")

    resposta = api.get(ROTA)

    assert [item["nome"] for item in Respostas.itens(resposta)] == ["Centro"]


@pytest.mark.spec("SRV-CTR-028")
def test_registro_fora_dos_visiveis_responde_404_na_api(api, servico):
    oculta = RegiaoMunicipal.objects.create(nome="Oculta", tipo="AU")
    detalhe = DETALHE.format(pk=oculta.pk)

    assert api.get(detalhe).status_code == 404
    assert api.patch(detalhe, {"nome": "Outra"}, format="json").status_code == 404
    assert api.delete(detalhe).status_code == 404
    oculta.refresh_from_db()
    assert oculta.nome == "Oculta"


@pytest.mark.spec("SRV-CTR-007", "SRV-CTR-027")
def test_pode_recusa_o_registro_na_api_com_403_sem_gravar(api, servico):
    travada = RegiaoMunicipal.objects.create(nome="Travada", tipo="AU")
    detalhe = DETALHE.format(pk=travada.pk)

    assert api.get(detalhe).status_code == 403
    assert api.patch(detalhe, {"nome": "Outra"}, format="json").status_code == 403
    assert api.delete(detalhe).status_code == 403

    travada.refresh_from_db()
    assert travada.nome == "Travada"
    acoes = {(chamada[2], chamada[3]) for chamada in servico.chamadas_de("pode")}
    assert {("detail", travada), ("update", travada), ("delete", travada)} <= acoes
    assert servico.chamadas_de("salvar") == []


@pytest.mark.spec("SRV-CTR-007", "SRV-CTR-027")
def test_pode_recusa_lista_e_criacao_na_api_com_403(api, servico):
    servico.acoes_negadas = {"list", "create"}

    assert api.get(ROTA).status_code == 403
    assert (
        api.post(ROTA, {"nome": "Centro", "tipo": "AU"}, format="json").status_code
        == 403
    )
    assert not RegiaoMunicipal.objects.exists()


@pytest.mark.spec("SRV-CTR-007", "SRV-CTR-027")
def test_pode_na_api_nao_amplia_a_permissao_da_rota(servico, django_user_model):
    comum = django_user_model.objects.create_user(email="comum@api-servico.teste")
    cliente = APIClient()
    cliente.force_login(comum)

    resposta = cliente.post(ROTA, {"nome": "Centro", "tipo": "AU"}, format="json")

    assert resposta.status_code == 403
    assert servico.chamadas_de("pode") == []


@pytest.mark.spec("SRV-CTR-027")
def test_actions_proprias_nao_sao_acoes_do_contrato():
    viewset = ApiViewSetConstrutor.get_viewset_for_model(RegiaoMunicipal)()

    viewset.action = "partial_update"
    assert viewset.acao_do_contrato() == "update"
    viewset.action = "uma_action_propria"
    assert viewset.acao_do_contrato() is None


@pytest.mark.spec("SRV-CTR-013", "SRV-CTR-018", "SRV-CTR-027")
def test_validar_na_api_recusa_com_400_e_o_campo(api, servico):
    resposta = api.post(ROTA, {"nome": "Recusada", "tipo": "AU"}, format="json")

    assert resposta.status_code == 400
    assert resposta.json() == {"nome": ["Nome recusado pelo serviço."]}
    assert not RegiaoMunicipal.objects.exists()
    assert servico.chamadas_de("salvar") == []


@pytest.mark.spec("SRV-CTR-018")
def test_validar_na_api_recebe_a_copia_com_os_dados_aplicados(
    api, servico, superusuario
):
    api.post(ROTA, {"nome": "Centro", "tipo": "AR"}, format="json")
    assert servico.chamadas_de("validar")[0] == (
        "validar",
        superusuario,
        None,
        "Centro",
        "AR",
        True,
    )

    regiao = RegiaoMunicipal.objects.get(nome="Centro")
    servico.chamadas.clear()
    api.patch(DETALHE.format(pk=regiao.pk), {"nome": "Centro Novo"}, format="json")
    # o PATCH traz só o nome; o tipo vem da instância gravada
    assert servico.chamadas_de("validar")[0][2:] == (
        regiao.pk,
        "Centro Novo",
        "AR",
        False,
    )


@pytest.mark.spec("SRV-CTR-011", "SRV-CTR-029", "API-GER-044")
def test_gravacao_pela_api_passa_pelo_salvar(api, servico, superusuario):
    api.post(ROTA, {"nome": "Centro", "tipo": "AU"}, format="json")
    regiao = RegiaoMunicipal.objects.get(nome="Centro")
    api.patch(DETALHE.format(pk=regiao.pk), {"nome": "Centro Novo"}, format="json")

    assert servico.chamadas_de("salvar") == [
        ("salvar", superusuario, True),
        ("salvar", superusuario, False),
    ]
    # no serializer e de novo no salvar, em cada gravação
    assert len(servico.chamadas_de("validar")) == 4
    regiao.refresh_from_db()
    assert regiao.nome == "Centro Novo"


class ValidarPadraoContado:
    """Conta as chamadas ao ``validar`` padrão da base, sem que ele passe a contar como
    ``validar`` próprio de algum serviço."""

    def __init__(self, monkeypatch):
        self.chamadas = 0
        contador = self

        def validar(servico, usuario, obj, relacoes, criando):
            contador.chamadas += 1

        monkeypatch.setattr(ServicoDoModel, "validar", validar)


@pytest.mark.spec("SRV-CTR-011", "SRV-CTR-018")
def test_sem_validar_proprio_a_api_nao_monta_a_copia(api, monkeypatch):
    def nao_deve_montar(self, dados):
        raise AssertionError("a cópia só serve ao validar próprio de um serviço")

    monkeypatch.setattr(ServicoSerializerMixin, "objeto_com_os_dados", nao_deve_montar)
    contado = ValidarPadraoContado(monkeypatch)

    criada = api.post(ROTA, {"nome": "Centro", "tipo": "AU"}, format="json")
    alterada = api.patch(
        DETALHE.format(pk=criada.json()["id"]), {"nome": "Centro Novo"}, format="json"
    )

    assert (criada.status_code, alterada.status_code) == (201, 200)
    # o validar padrão roda só dentro do salvar, uma vez por gravação
    assert contado.chamadas == 2


@pytest.mark.spec("SRV-CTR-030", "API-GER-044")
def test_recusa_do_model_na_gravacao_responde_400(api, monkeypatch):
    def recusa(self, *args, **kwargs):
        raise ValidationError({"nome": "Recusado pelo model."})

    monkeypatch.setattr(RegiaoMunicipal, "save", recusa)

    resposta = api.post(ROTA, {"nome": "Centro", "tipo": "AU"}, format="json")

    assert resposta.status_code == 400
    assert resposta.json() == {"nome": ["Recusado pelo model."]}


@pytest.mark.spec("SRV-CTR-026")
def test_restricts_queryset_reconhece_o_visiveis_do_servico(servico_no_model):
    assert not ApiViewSetConstrutor.restricts_queryset(Partido)
    assert not restringe_por_registro(Partido)

    servico_no_model.ligar(Partido, ServicoDoPartido())

    assert ApiViewSetConstrutor.restricts_queryset(Partido)
    # o WebSocket do painelset manda o aviso sem o conteúdo do registro
    assert restringe_por_registro(Partido)


@pytest.mark.spec("SRV-CTR-026")
def test_expand_nao_entrega_o_registro_fora_dos_visiveis(api, servico_no_model):
    servico_no_model.ligar(Partido, ServicoDoPartido())
    visivel = Partido.objects.create(sigla="VISIVEL", nome="Visível")
    oculto = Partido.objects.create(sigla="OCULTO", nome="Oculto")
    bloco = Bloco.objects.create(nome="Bloco", data_criacao=datetime.date(2026, 1, 1))
    bloco.partidos.set([visivel, oculto])

    resposta = api.get(f"/api/parlamentares/bloco/{bloco.pk}/?expand=partidos")

    partidos = resposta.json()["partidos"]
    assert {"sigla": "VISIVEL"}.items() <= next(
        p for p in partidos if isinstance(p, dict)
    ).items()
    assert oculto.pk in partidos


class ServicoQueRecusaLeitura(ServicoDoModel):
    """Recusa pelo ``pode``, sem esconder pelo ``visiveis``."""

    def __init__(self, recusa_lista=False):
        self.recusa_lista = recusa_lista

    def pode(self, usuario, acao, obj=None):
        if acao == "list":
            return not self.recusa_lista
        return not (acao == "detail" and obj is not None and obj.sigla == "SECRETO")


class Blocos:
    @staticmethod
    def com_partidos(*partidos):
        bloco = Bloco.objects.create(
            nome="Bloco", data_criacao=datetime.date(2026, 1, 1)
        )
        bloco.partidos.set(partidos)
        return bloco


@pytest.mark.spec("SRV-CTR-026")
def test_expand_e_sincronizacao_respeitam_o_pode_de_leitura(api, servico_no_model):
    servico_no_model.ligar(Partido, ServicoQueRecusaLeitura())
    aberto = Partido.objects.create(sigla="ABERTO", nome="Aberto")
    secreto = Partido.objects.create(sigla="SECRETO", nome="Secreto")
    bloco = Blocos.com_partidos(aberto, secreto)

    assert ApiViewSetConstrutor.restricts_queryset(Partido)
    assert restringe_por_registro(Partido)
    assert api.get(f"/api/parlamentares/partido/{secreto.pk}/").status_code == 403

    resposta = api.get(f"/api/parlamentares/bloco/{bloco.pk}/?expand=partidos")
    partidos = resposta.json()["partidos"]
    assert [p["sigla"] for p in partidos if isinstance(p, dict)] == ["ABERTO"]
    assert secreto.pk in partidos


@pytest.mark.spec("SRV-CTR-026")
def test_expand_nao_expande_quando_o_pode_recusa_a_lista(api, servico_no_model):
    servico_no_model.ligar(Partido, ServicoQueRecusaLeitura(recusa_lista=True))
    aberto = Partido.objects.create(sigla="ABERTO", nome="Aberto")
    bloco = Blocos.com_partidos(aberto)

    resposta = api.get(f"/api/parlamentares/bloco/{bloco.pk}/?expand=partidos")

    assert resposta.json()["partidos"] == [aberto.pk]


@pytest.mark.spec("SRV-CTR-031")
def test_model_que_adere_sem_serializer_do_contrato_interrompe(monkeypatch):
    ApiViewSetConstrutor.check_service_contract()

    monkeypatch.setattr(Bi, "service", ServicoDoModel(), raising=False)

    with pytest.raises(ImproperlyConfigured, match="core.Bi adere ao contrato"):
        ApiViewSetConstrutor.check_service_contract()
