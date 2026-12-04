"""Command da coleta (docs/specs/transferegov/coleta.md, TGV-COL-016, 017, 024, 028, 070 e
071)."""

from io import StringIO

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from cmj.transferegov.coleta.cliente import ClienteTransferegov
from cmj.transferegov.models import Captura, ExecucaoDaColeta, MunicipioMonitorado
from cmj.transferegov.tests.conftest import JATAI, RIO_VERDE
from cmj.transferegov.tests.test_trava import OutraSessao

pytestmark = pytest.mark.django_db


@pytest.fixture
def comando(settings, monkeypatch, fabrica_de_cliente, municipios, cenario):
    """O command com a configuração padrão e a ``ApiFalsa`` no lugar da rede."""
    settings.TRANSFEREGOV_URL_BASE = "https://api-publica.transferegov.gestao.gov.br"
    settings.TRANSFEREGOV_ABRANGENCIA_INICIAL = "5211909:UFJ"
    settings.TRANSFEREGOV_TETO_MUNICIPIOS = "3"
    settings.TRANSFEREGOV_TETO_REGISTROS_POR_CONSULTA = "2000"
    settings.TRANSFEREGOV_TETO_CHAMADAS = "300"
    monkeypatch.setattr(ClienteTransferegov, "from_configuracao", fabrica_de_cliente)
    cenario.municipio_completo(JATAI, "Jataí", "GO", sigla="UFJ")
    return Comando()


class Comando:
    def __call__(self, *argumentos):
        saida = StringIO()
        call_command("transferegov_coletar", *argumentos, stdout=saida)
        return saida.getvalue()


@pytest.mark.spec("TGV-COL-070", "TGV-ROT-020")
def test_sem_opcao_faz_a_execucao_da_task(comando):
    saida = comando()

    assert "Execução concluida" in saida
    assert "discricionarias Jataí-GO (5211909): coletada" in saida
    execucao = ExecucaoDaColeta.objects.get()
    assert execucao.pedida_por == ExecucaoDaColeta.PedidaPor.COMMAND
    assert Captura.objects.filter(municipio_id=JATAI).count() == 7


@pytest.mark.spec("TGV-COL-070")
def test_modulo_e_forcar(comando, api):
    comando("--modulo", "ted")
    assert set(Captura.objects.values_list("modulo", flat=True)) == {"ted"}

    api.chamadas.clear()
    comando("--modulo", "ted", "--forcar")
    assert api.chamadas_a("ted/planos-acao", sondas=False)


@pytest.mark.spec("TGV-COL-070", "TGV-COL-071")
def test_municipio_fora_da_abrangencia_e_recusado(comando):
    comando("--modulo", "ted")

    with pytest.raises(CommandError, match="não está na abrangência"):
        comando("--municipio", str(RIO_VERDE))


@pytest.mark.spec("TGV-COL-070")
def test_simular_desfaz_tudo(comando):
    saida = comando("--simular")

    assert "simulada: nada foi gravado" in saida
    assert not Captura.objects.exists()
    assert not ExecucaoDaColeta.objects.exists()
    assert not MunicipioMonitorado.objects.exists()


@pytest.mark.spec("TGV-COL-028", "TGV-COL-070")
def test_planejar_so_sonda_e_nao_grava(comando, api):
    saida = comando("--planejar")

    assert (
        "Jataí-GO (5211909) discricionarias/propostas (cod_munic_ibge=5211909): "
        in saida
    )
    assert "1 registros, 1 páginas" in saida
    assert (
        "especiais/planos-acao-especiais: planejada depois de beneficiarios-especiais"
        in saida
    )
    assert api.chamadas and all(chamada.sonda for chamada in api.chamadas)
    assert not Captura.objects.exists()
    assert not ExecucaoDaColeta.objects.exists()
    assert not MunicipioMonitorado.objects.exists()


@pytest.mark.spec("TGV-COL-028")
def test_planejar_respeita_o_orcamento(comando, settings, api):
    settings.TRANSFEREGOV_TETO_CHAMADAS = "3"

    saida = comando("--planejar")

    assert len(api.chamadas) == 3
    assert "sondagem interrompida pelo orçamento" in saida


@pytest.mark.spec("TGV-COL-070")
def test_relatorio_mostra_execucoes_e_capturas(comando):
    comando()

    saida = comando("--relatorio")

    execucao = ExecucaoDaColeta.objects.get()
    assert f"#{execucao.pk} " in saida
    assert "discricionarias 5211909: coletada" in saida
    assert (
        "discricionarias/propostas 5211909: 1 presentes, 0 ausentes, 1 versões" in saida
    )


@pytest.mark.spec("TGV-COL-016", "TGV-COL-017", "TGV-COL-070")
def test_abrangencia_monitorar_e_deixar_de_monitorar(comando):
    assert (
        "Abrangência vazia: a primeira execução grava a inicial (Jataí-GO"
        in comando("--abrangencia")
    )

    comando("--monitorar", str(RIO_VERDE), "--unidades-ted", "ifgoiano, x")
    registro = MunicipioMonitorado.objects.get(municipio_id=RIO_VERDE)
    assert registro.unidades_ted == ["IFGOIANO", "X"]
    assert "Rio Verde-GO (5218805): ativo; unidades do TED: IFGOIANO, X" in comando(
        "--abrangencia"
    )

    comando("--deixar-de-monitorar", str(RIO_VERDE))
    registro.refresh_from_db()
    assert registro.ativo is False


@pytest.mark.spec("TGV-COL-071")
def test_abrangencia_que_recusa_termina_com_erro(comando):
    with pytest.raises(CommandError, match="não está no cadastro"):
        comando("--monitorar", "1234567")
    with pytest.raises(CommandError, match="só vale com --monitorar"):
        comando("--unidades-ted", "UFJ")


@pytest.mark.spec("TGV-COL-071")
def test_execucao_nao_concluida_termina_com_erro(comando, settings, cenario):
    settings.TRANSFEREGOV_TETO_REGISTROS_POR_CONSULTA = "1"
    cenario.propostas(JATAI)

    with pytest.raises(CommandError, match="concluida_com_falhas"):
        comando("--modulo", "discricionarias")


@pytest.mark.spec("TGV-COL-071")
def test_sem_a_trava_termina_com_erro(comando):
    with OutraSessao(), pytest.raises(CommandError, match="Nada feito"):
        comando()


@pytest.mark.spec("TGV-COL-024", "TGV-COL-070")
def test_conferir_openapi(comando, api):
    saida = comando("--conferir-openapi")

    assert "O OpenAPI publicado tem tudo o que o catálogo usa; 0 mudanças" in saida
    assert {c.caminho.split("/")[1] for c in api.chamadas} == {"openapi.json"}
