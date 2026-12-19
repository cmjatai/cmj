import pytest
from django.urls import reverse
from django.utils.translation import gettext_lazy as _
from model_mommy import mommy

from sapl.parlamentares.models import (
    CargoMesa,
    Filiacao,
    Legislatura,
    Parlamentar,
    SessaoLegislativa,
)
from sapl.sessao.models import (
    ExpedienteMateria,
    ExpedienteSessao,
    IntegranteMesa,
    JustificativaAusencia,
    OcorrenciaSessao,
    Orador,
    SessaoPlenaria,
    SessaoPlenariaPresenca,
    TipoExpediente,
    TipoSessaoPlenaria,
)
from sapl.sessao.views.resumos import ResumoMixin


@pytest.mark.django_db(transaction=False)
def test_incluir_sessao_plenaria_submit(admin_client):
    legislatura = mommy.make(Legislatura)
    sessao = mommy.make(SessaoLegislativa)
    tipo = mommy.make(TipoSessaoPlenaria, id=1)

    response = admin_client.post(
        reverse("sapl.sessao:sessaoplenaria_create"),
        {
            "legislatura": str(legislatura.pk),
            "numero": "1",
            "tipo": str(tipo.pk),
            "sessao_legislativa": str(sessao.pk),
            "data_inicio": str(sessao.data_inicio),
            "hora_inicio": "10:10",
        },
        follow=True,
    )

    assert response.status_code == 200

    sessao_plenaria = SessaoPlenaria.objects.first()
    assert sessao_plenaria.tipo == tipo


@pytest.mark.django_db(transaction=False)
def test_incluir_sessao_errors(admin_client):

    response = admin_client.post(
        reverse("sapl.sessao:sessaoplenaria_create"), {"salvar": "salvar"}, follow=True
    )

    assert response.context_data["form"].errors["legislatura"] == [
        _("Este campo é obrigatório.")
    ]
    assert response.context_data["form"].errors["sessao_legislativa"] == [
        _("Este campo é obrigatório.")
    ]
    assert response.context_data["form"].errors["tipo"] == [
        _("Este campo é obrigatório.")
    ]
    assert response.context_data["form"].errors["numero"] == [
        _("Este campo é obrigatório.")
    ]
    assert response.context_data["form"].errors["data_inicio"] == [
        _("Este campo é obrigatório.")
    ]
    assert response.context_data["form"].errors["hora_inicio"] == [
        _("Este campo é obrigatório.")
    ]


@pytest.fixture
def sessao_com_mesa():
    sessao_plenaria = mommy.make(SessaoPlenaria)
    parlamentar = mommy.make(Parlamentar)
    cargo_mesa = mommy.make(CargoMesa)
    IntegranteMesa.objects.create(
        sessao_plenaria=sessao_plenaria, parlamentar=parlamentar, cargo=cargo_mesa
    )
    return sessao_plenaria, parlamentar, cargo_mesa


@pytest.mark.django_db(transaction=False)
class TestResumoView:
    def test_get_identificacao_basica(self, sessao_com_mesa):
        sessao_plenaria = sessao_com_mesa[0]
        id_basica = ResumoMixin.get_identificacao_basica(sessao_plenaria)
        info_basica = id_basica["basica"]
        assert id_basica["sessaoplenaria"] == sessao_plenaria

        data_inicio = sessao_plenaria.data_inicio
        abertura = data_inicio.strftime("%d/%m/%Y") if data_inicio else ""
        assert info_basica[0] == "Abertura: " + abertura + " - " + (
            sessao_plenaria.hora_inicio
        )

        data_fim = sessao_plenaria.data_fim
        encerramento = data_fim.strftime("%d/%m/%Y") + " -" if data_fim else ""
        assert info_basica[1] == (
            "Encerramento: " + encerramento + " " + sessao_plenaria.hora_fim
        )
        assert info_basica[2] == "Tipo de Sessão: " + str(sessao_plenaria.tipo)

    def test_get_conteudo_multimidia(self):
        sem_midia = mommy.make(SessaoPlenaria, url_audio="", url_video="")
        assert ResumoMixin.get_conteudo_multimidia(sem_midia) == {
            "multimidia_audio": "Audio: Indisponível",
            "multimidia_video": "Video: Indisponível",
        }

        com_midia = mommy.make(
            SessaoPlenaria,
            url_audio="https://a.example/audio",
            url_video="https://a.example/video",
        )
        assert ResumoMixin.get_conteudo_multimidia(com_midia) == {
            "multimidia_audio": "Audio: https://a.example/audio",
            "multimidia_video": "Video: https://a.example/video",
        }

    def test_get_mesa_diretora(self, sessao_com_mesa):
        sessao_plenaria, parlamentar, cargo_mesa = sessao_com_mesa
        mesa = ResumoMixin.get_mesa_diretora(sessao_plenaria)
        assert mesa == {
            "mesa": [
                {
                    "cargo": str(cargo_mesa),
                    "parlamentar": parlamentar,
                    "assina_ata": IntegranteMesa.objects.get(
                        sessao_plenaria=sessao_plenaria
                    ).assina_ata,
                }
            ]
        }

    def test_get_presenca_sessao(self, sessao_com_mesa):
        sessao_plenaria = sessao_com_mesa[0]
        justificativa = mommy.make(
            JustificativaAusencia, sessao_plenaria=sessao_plenaria
        )
        presenca = mommy.make(SessaoPlenariaPresenca, sessao_plenaria=sessao_plenaria)

        resposta_presenca = ResumoMixin.get_presenca_sessao(sessao_plenaria)
        assert resposta_presenca["presenca_sessao"] == [presenca.parlamentar]
        assert resposta_presenca["justificativa_ausencia"][0] == justificativa

    def test_get_expedientes(self, sessao_com_mesa):
        sessao_plenaria = sessao_com_mesa[0]
        tipo_expediente = mommy.make(TipoExpediente)
        expediente = mommy.make(
            ExpedienteSessao, sessao_plenaria=sessao_plenaria, tipo=tipo_expediente
        )

        resposta_expediente = ResumoMixin.get_expedientes(sessao_plenaria)

        assert resposta_expediente["expedientes"] == [
            {"conteudo": expediente.conteudo, "tipo": tipo_expediente}
        ]

    def test_get_oradores_explicacoes_pessoais(self, sessao_com_mesa):
        sessao_plenaria = sessao_com_mesa[0]
        parlamentar = mommy.make(Parlamentar)
        partido_sigla = mommy.make(Filiacao, parlamentar=parlamentar)
        orador = mommy.make(
            Orador, sessao_plenaria=sessao_plenaria, parlamentar=parlamentar
        )

        resultado_get_oradores = ResumoMixin.get_oradores_explicacoes_pessoais(
            sessao_plenaria
        )

        assert resultado_get_oradores["oradores_explicacoes"] == [
            {
                "numero_ordem": orador.numero_ordem,
                "parlamentar": parlamentar,
                "sgl_partido": partido_sigla.partido.sigla,
            }
        ]

    def test_get_ocorrencias_da_sessao(self, sessao_com_mesa):
        sessao_plenaria = sessao_com_mesa[0]
        no_inicio = mommy.make(
            OcorrenciaSessao,
            sessao_plenaria=sessao_plenaria,
            local=OcorrenciaSessao.LocalChoices.INICIO,
            expediente=None,
            ordemdia=None,
        )
        no_fim = mommy.make(
            OcorrenciaSessao,
            sessao_plenaria=sessao_plenaria,
            local=OcorrenciaSessao.LocalChoices.FIM,
            expediente=None,
            ordemdia=None,
        )

        resultado = ResumoMixin.get_ocorrencias_da_sessao(sessao_plenaria)

        assert list(resultado["ocorrencias_da_sessao_20"]) == [no_inicio]
        assert list(resultado["ocorrencias_da_sessao_99"]) == [no_fim]
        assert not resultado["ocorrencias_da_sessao_10"].exists()
        assert not resultado["ocorrencias_da_sessao_30"].exists()
