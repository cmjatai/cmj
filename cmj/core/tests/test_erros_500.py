"""Página 500 e contagem das respostas (docs/specs/infra/erros-500.md).

As views e o middleware de teste ficam em ``cmj/core/tests/urls_erro_500.py``.
``DEBUG`` fica desligado, como na produção: com ele ligado o Django mostra a página
técnica e não usa o ``500.html``."""

import io
import json
import logging
from pathlib import Path

import pytest
import yaml
from django.conf import settings
from django.template import loader
from django.test import Client, RequestFactory, override_settings
from django.utils.module_loading import import_string
from prometheus_client import REGISTRY, CollectorRegistry, Counter

import cmj.urls
import cmj.v8.urls_raiz
from cmj.core.tests.urls_erro_500 import MENSAGEM_DA_FALHA
from cmj.core.views_erro_interno import CodigoDoErro, PaginaDeErroInterno
from cmj.middleware.contagem_de_respostas import (
    ContagemDeRespostasMiddleware,
    MedidorDeRespostas,
)

pytestmark = [
    pytest.mark.django_db,
    pytest.mark.urls("cmj.core.tests.urls_erro_500"),
]

RAIZ = Path(__file__).resolve().parents[3]
MIDDLEWARE_DA_CONTAGEM = (
    "cmj.middleware.contagem_de_respostas.ContagemDeRespostasMiddleware"
)
CONTAGEM_DO_PROJETO = "cmj_http_respostas_total"
POR_STATUS = "django_http_responses_total_by_status_total"
POR_STATUS_VIEW_METODO = "django_http_responses_total_by_status_view_method_total"


class ContadorDeRespostas:
    """Lê do registro do Prometheus as respostas contadas com um status."""

    METRICAS = (CONTAGEM_DO_PROJETO, POR_STATUS, POR_STATUS_VIEW_METODO)

    def __init__(self, registro=REGISTRY):
        self.registro = registro

    def com_status(self, status):
        rotulo = str(status)
        total = {metrica: 0.0 for metrica in self.METRICAS}
        for familia in self.registro.collect():
            for amostra in familia.samples:
                if amostra.name in total and amostra.labels.get("status") == rotulo:
                    total[amostra.name] += amostra.value
        return total


class RequisicaoMedida:
    """Faz um GET com ``DEBUG`` desligado e devolve a resposta e quanto cada
    métrica contou com o status informado."""

    def __init__(self, contador=None):
        self.contador = contador or ContadorDeRespostas()

    def get(self, caminho, status, middleware=None, cabecalhos=None):
        ajustes = {"DEBUG": False}
        if middleware is not None:
            ajustes["MIDDLEWARE"] = middleware
        antes = self.contador.com_status(status)
        with override_settings(**ajustes):
            resposta = Client(raise_request_exception=False).get(
                caminho, headers=cabecalhos
            )
        depois = self.contador.com_status(status)
        return resposta, {m: depois[m] - antes[m] for m in antes}


class MedidorFalso:
    def __init__(self):
        self.contados = []

    def contar(self, status):
        self.contados.append(status)

    def contar_sem_resposta(self):
        self.contados.append("sem resposta")


class SaidaDeLog:
    """Handler temporário num logger, com o formato e o filtro do ``LOGGING`` do
    projeto: o que ele escreve é o que sai nos arquivos de log."""

    def __init__(self, nome_do_logger):
        self.logger = logging.getLogger(nome_do_logger)
        self.saida = io.StringIO()
        formato = settings.LOGGING["formatters"]["verbose"]
        filtro = settings.LOGGING["filters"]["request_id"]
        self.handler = logging.StreamHandler(self.saida)
        self.handler.setFormatter(
            import_string(formato["class"])(fmt=formato["format"])
        )
        self.handler.addFilter(import_string(filtro["()"])())

    def __enter__(self):
        self.logger.addHandler(self.handler)
        return self

    def __exit__(self, *erro):
        self.logger.removeHandler(self.handler)

    @property
    def texto(self):
        return self.saida.getvalue()


class CadeiaSemResposta:
    """Imita a cadeia de middlewares quando nem a página 500 sai."""

    def __call__(self, request):
        raise RuntimeError(MENSAGEM_DA_FALHA)


@pytest.fixture
def resposta_da_falha():
    return RequisicaoMedida().get("/falha", 500)


@pytest.fixture
def middleware_com_falha_no_meio():
    lista = list(settings.MIDDLEWARE)
    sessao = lista.index("django.contrib.sessions.middleware.SessionMiddleware")
    lista.insert(sessao + 1, "cmj.core.tests.urls_erro_500.MiddlewareQueFalha")
    return lista


# --- Página 500 ------------------------------------------------------------------------


@pytest.mark.spec("INFRA-ERR-001")
def test_excecao_da_view_responde_500_pelos_middlewares(resposta_da_falha):
    resposta, _ = resposta_da_falha

    assert resposta.status_code == 500
    assert "Erro interno" in resposta.content.decode()
    # o cabeçalho vem do RequestIdMiddleware, perto do topo da lista: a resposta
    # voltou por todos os middlewares, não pelo servidor
    assert resposta.has_header("X-Request-ID")


@pytest.mark.spec("INFRA-ERR-001", "INFRA-ERR-005")
def test_resposta_500_entra_nas_contagens_do_prometheus(resposta_da_falha):
    _, contadas = resposta_da_falha

    assert contadas == {
        CONTAGEM_DO_PROJETO: 1.0,
        POR_STATUS: 1.0,
        POR_STATUS_VIEW_METODO: 1.0,
    }


@pytest.mark.spec("INFRA-ERR-002")
def test_pagina_500_renderiza_sem_request_e_sem_banco(django_assert_num_queries):
    requisicao = RequestFactory().get("/")
    requisicao.request_id = "3f9a1c2e5b7d4e0a9c1f2b3d4e5f6a7b"

    with django_assert_num_queries(0):
        html = loader.get_template("500.html").render()
        resposta = PaginaDeErroInterno()(requisicao)

    assert html.lstrip().startswith("<!DOCTYPE html>")
    assert "Erro interno" in html
    assert resposta.status_code == 500
    assert "Erro interno" in resposta.content.decode()


@pytest.mark.spec("INFRA-ERR-020")
def test_pagina_500_nao_mostra_detalhes_do_erro(resposta_da_falha):
    resposta, _ = resposta_da_falha
    html = resposta.content.decode()

    assert MENSAGEM_DA_FALHA not in html
    assert "RuntimeError" not in html
    assert "Traceback" not in html


# --- Contagem no primeiro middleware ---------------------------------------------------


@pytest.mark.spec("INFRA-ERR-005")
def test_contagem_e_o_primeiro_middleware():
    assert settings.MIDDLEWARE[0] == MIDDLEWARE_DA_CONTAGEM


@pytest.mark.spec("INFRA-ERR-005")
def test_resposta_comum_entra_na_contagem_com_o_status_dela():
    resposta, contadas = RequisicaoMedida().get("/ok", 200)

    assert resposta.status_code == 200
    assert contadas[CONTAGEM_DO_PROJETO] == 1.0


@pytest.mark.spec("INFRA-ERR-004", "INFRA-ERR-005")
def test_500_gerado_no_meio_da_cadeia_so_entra_na_contagem_do_primeiro_middleware(
    middleware_com_falha_no_meio,
):
    resposta, contadas = RequisicaoMedida().get(
        "/ok", 500, middleware=middleware_com_falha_no_meio
    )

    assert resposta.status_code == 500
    assert contadas == {
        CONTAGEM_DO_PROJETO: 1.0,
        POR_STATUS: 0.0,
        POR_STATUS_VIEW_METODO: 0.0,
    }


@pytest.mark.spec("INFRA-ERR-005")
def test_excecao_que_atravessa_a_cadeia_conta_como_500_e_segue_para_o_servidor():
    medidor = MedidorFalso()
    middleware = ContagemDeRespostasMiddleware(CadeiaSemResposta(), medidor=medidor)

    with pytest.raises(RuntimeError, match=MENSAGEM_DA_FALHA):
        middleware(RequestFactory().get("/"))

    assert medidor.contados == ["sem resposta"]


@pytest.mark.spec("INFRA-ERR-005")
def test_medidor_conta_o_status_e_a_falta_de_resposta_como_500():
    registro = CollectorRegistry()
    contador = Counter(
        "cmj_http_respostas_de_teste", "teste", ["status"], registry=registro
    )
    medidor = MedidorDeRespostas(contador=contador)

    medidor.contar(404)
    medidor.contar_sem_resposta()

    amostra = "cmj_http_respostas_de_teste_total"
    assert registro.get_sample_value(amostra, {"status": "404"}) == 1.0
    assert registro.get_sample_value(amostra, {"status": "500"}) == 1.0


@pytest.mark.spec("INFRA-ERR-021")
def test_contador_so_tem_o_status_como_rotulo():
    contador = MedidorDeRespostas.CONTADOR

    assert contador._name == "cmj_http_respostas"
    assert contador._labelnames == ("status",)


# --- Alerta e painel -------------------------------------------------------------------


@pytest.mark.spec("INFRA-ERR-006")
def test_alerta_de_5xx_le_a_contagem_do_primeiro_middleware():
    regras = yaml.safe_load(
        (RAIZ / "docker/grafana/provisioning/alerting/regras.yml").read_text(
            encoding="utf-8"
        )
    )
    regra = next(
        r
        for grupo in regras["groups"]
        for r in grupo["rules"]
        if r["uid"] == "portalcmj-erros-5xx"
    )
    expr = regra["data"][0]["model"]["expr"]

    assert f'{CONTAGEM_DO_PROJETO}{{status=~"5.."}}' in expr
    assert "django_http_responses" not in expr


@pytest.mark.spec("INFRA-ERR-006")
def test_painel_de_respostas_4xx_e_5xx_le_a_contagem_do_primeiro_middleware():
    painel = json.loads(
        (RAIZ / "docker/grafana/dashboards/portalcmj-visao-geral.json").read_text(
            encoding="utf-8"
        )
    )
    alvo = next(
        p for p in painel["panels"] if p.get("title") == "Respostas 4xx e 5xx/s"
    )
    expressoes = [t["expr"] for t in alvo["targets"]]

    assert len(expressoes) == 2
    assert all(CONTAGEM_DO_PROJETO in e for e in expressoes)
    assert not any("django_http_responses" in e for e in expressoes)


# --- Código do erro e log --------------------------------------------------------------


@pytest.mark.spec("INFRA-ERR-007")
def test_handler500_e_o_mesmo_com_e_sem_a_troca_de_portal():
    assert isinstance(cmj.urls.handler500, PaginaDeErroInterno)
    assert cmj.v8.urls_raiz.handler500 is cmj.urls.handler500


@pytest.mark.spec("INFRA-ERR-007")
def test_pagina_500_mostra_os_8_primeiros_caracteres_do_id_da_requisicao(
    resposta_da_falha,
):
    resposta, _ = resposta_da_falha
    id_da_requisicao = resposta["X-Request-ID"]
    html = resposta.content.decode()

    assert len(id_da_requisicao) == 32
    assert f"Código do erro: <strong>{id_da_requisicao[:8]}</strong>" in html
    assert id_da_requisicao not in html


@pytest.mark.spec("INFRA-ERR-007")
def test_codigo_do_erro_e_o_comeco_do_id():
    assert str(CodigoDoErro("3f9a1c2e5b7d4e0a9c1f2b3d4e5f6a7b")) == "3f9a1c2e"
    assert str(CodigoDoErro("abc")) == "abc"
    assert str(CodigoDoErro(None)) == ""


@pytest.mark.spec("INFRA-ERR-007")
def test_pagina_500_sem_id_da_requisicao_nao_mostra_codigo():
    resposta = PaginaDeErroInterno()(RequestFactory().get("/"))
    html = resposta.content.decode()

    assert resposta.status_code == 500
    assert "Erro interno" in html
    assert "Código do erro" not in html


@pytest.mark.spec("INFRA-ERR-022")
def test_codigo_vindo_do_cabecalho_do_cliente_sai_escapado():
    resposta, _ = RequisicaoMedida().get(
        "/falha", 500, cabecalhos={"X-Request-ID": "<b>x</b>"}
    )
    html = resposta.content.decode()

    assert "<b>x</b>" not in html
    assert "&lt;b&gt;x&lt;/b&gt;" in html


@pytest.mark.spec("INFRA-ERR-008")
def test_linha_de_log_do_erro_traz_o_id_completo_da_requisicao():
    with SaidaDeLog("cmj.middleware.disabled") as log:
        resposta, _ = RequisicaoMedida().get("/falha", 500)

    assert f"[{resposta['X-Request-ID']}]" in log.texto
    assert "Erro crítico na view: RuntimeError em /falha" in log.texto


@pytest.mark.spec("INFRA-ERR-008")
def test_todo_handler_com_o_formato_do_projeto_tem_o_filtro_do_id():
    handlers = settings.LOGGING["handlers"]
    com_o_formato = [n for n, h in handlers.items() if h.get("formatter") == "verbose"]

    assert "%(request_id)s" in settings.LOGGING["formatters"]["verbose"]["format"]
    assert com_o_formato
    assert all("request_id" in handlers[n].get("filters", []) for n in com_o_formato)
