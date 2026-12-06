"""Programas abertos a que o município poderia concorrer
(docs/specs/transferegov/programas-abertos.md, TGV-PAB-001 a 008 e 060 a 063)."""

from datetime import timedelta

import pytest
from django.db import connection
from django.http import QueryDict
from django.test.utils import CaptureQueriesContext
from django.urls import get_resolver
from django.utils import timezone

from cmj.transferegov.coleta.alcance import MunicipioDaAbrangencia
from cmj.transferegov.coleta.catalogo import CatalogoDeFontes
from cmj.transferegov.coleta.configuracao import (
    ConfiguracaoDaColeta,
    EntradaDaAbrangencia,
)
from cmj.transferegov.models import Captura, Transferencia
from cmj.transferegov.services.s_abrangencia import ServicoDeAbrangencia
from cmj.transferegov.services.s_coleta import PedidoDaColeta
from cmj.transferegov.services.s_programas_abertos import (
    ClassificadorDaJanela,
    FiltrosDosProgramas,
    RepositorioDeProgramasAbertos,
    ServicoDeProgramasAbertos,
)
from cmj.transferegov.services.s_telas import EnderecosDasTelas, FrescorDaFonte
from cmj.transferegov.tests.conftest import JATAI, RIO_VERDE
from cmj.transferegov.tests.dubles import Respostas
from cmj.transferegov.tests.test_telas import (  # noqa: F401  (fixtures)
    HOJE,
    comum,
    navegador,
    superusuario,
    testador,
)
from cmj.transferegov.unificado.transformador import TransformadorDeCapturas
from cmj.transferegov.views import v_telas

pytestmark = pytest.mark.django_db

PAGINA = "/transferencias-federais/programas-abertos"
DISCRICIONARIAS = "discricionarias/todos-programas"
FUNDO = "fundoafundo/programas-abertos"
BENEFICIARIOS = "fundoafundo/programas-beneficiarios"
JANELAS_DISCRICIONARIAS = (
    "dt_prog_ini_receb_prop",
    "dt_prog_fim_receb_prop",
    "dt_prog_ini_emenda_par",
    "dt_prog_fim_emenda_par",
    "dt_prog_ini_benef_esp",
    "dt_prog_fim_benef_esp",
)
JANELAS_DO_FUNDO = tuple(
    f"data_{ponta}_recebimento_planos_acao_beneficiarios_{tipo}"
    for tipo in ("voluntarios", "emendas", "especificos")
    for ponta in ("inicio", "fim")
)


def dia(deslocamento):
    return (HOJE + timedelta(days=deslocamento)).isoformat()


class CapturasDeProgramas:
    """Builder: capturas das fontes de programa, como a coleta as grava, com as janelas
    vazias salvo as dadas."""

    def __init__(self):
        self.agora = timezone.now()
        self.sequencia = 0

    def gravar(self, fonte, chave, conteudo, municipio=JATAI, ausente=False):
        self.sequencia += 1
        return Captura.objects.create(
            fonte=fonte,
            modulo=fonte.split("/")[0],
            chave=chave,
            municipio_id=municipio,
            conteudo=conteudo,
            hash=f"h{self.sequencia}",
            vista_primeiro_em=self.agora,
            vista_por_ultimo_em=self.agora,
            ausente_desde=self.agora if ausente else None,
        )

    def discricionario(self, id_programa, uf="GO", ausente=False, **campos):
        conteudo = Respostas.modelo(
            DISCRICIONARIAS,
            id_programa=id_programa,
            uf_programa=uf,
            cod_programa=f"COD{id_programa}",
            nome_programa=f"Programa {id_programa}",
            **{campo: None for campo in JANELAS_DISCRICIONARIAS},
        )
        conteudo.pop("programas_propostas", None)
        conteudo.update(campos)
        return self.gravar(
            DISCRICIONARIAS, f"{id_programa}|{uf}", conteudo, ausente=ausente
        )

    def do_fundo(self, id_programa, **campos):
        conteudo = Respostas.modelo(
            "fundoafundo/programas",
            id_programa=id_programa,
            codigo_programa=9000 + id_programa,
            nome_programa=f"Fundo {id_programa}",
            **{campo: None for campo in JANELAS_DO_FUNDO},
        )
        conteudo.update(campos)
        return self.gravar(FUNDO, str(id_programa), conteudo)

    def beneficiario(self, id_programa, municipio=JATAI):
        conteudo = Respostas.modelo(
            BENEFICIARIOS,
            id_beneficiario_programa=1000 + id_programa,
            id_programa=id_programa,
            codigo_ibge_municipio_ente_beneficiario_programa=municipio,
        )
        return self.gravar(
            BENEFICIARIOS, str(1000 + id_programa), conteudo, municipio=municipio
        )


class ProgramasDoTeste:
    """O serviço dos programas abertos com a data fixa e a abrangência de Jataí."""

    @classmethod
    def hoje(cls):
        return HOJE

    @classmethod
    def criar(cls):
        abrangencia = ServicoDeAbrangencia(
            ConfiguracaoDaColeta(
                abrangencia_inicial=EntradaDaAbrangencia.ler("5211909")
            )
        )
        abrangencia.semear_se_vazia()
        return ServicoDeProgramasAbertos(
            RepositorioDeProgramasAbertos(),
            ClassificadorDaJanela(),
            abrangencia,
            EnderecosDasTelas.from_rotas(),
            FrescorDaFonte(),
            hoje=cls.hoje,
        )

    @classmethod
    def listar(cls, usuario=None, **parametros):
        servico = cls.criar()
        consulta = QueryDict(mutable=True)
        consulta.update(parametros)
        return servico.listar(usuario, servico.filtros(consulta))


@pytest.fixture
def capturas(municipios):
    return CapturasDeProgramas()


@pytest.fixture
def tela(monkeypatch, municipios):
    monkeypatch.setattr(
        v_telas.ProgramasAbertosView, "fabrica_de_programas", ProgramasDoTeste.criar
    )


class Leitura:
    @classmethod
    def linhas(cls, dados):
        return [
            (linha["programa"].id_programa, linha["janela"], linha["situacao"])
            for linha in dados["linhas"]
        ]


# --- Coleta ----------------------------------------------------------------------------


class ApiDeProgramas:
    """Builder: registros das fontes de programa na API falsa, no ano corrente."""

    def __init__(self, api):
        self.api = api
        self.ano = str(timezone.localdate().year)

    def discricionario(self, id_programa, uf="GO", **campos):
        registro = Respostas.modelo(
            DISCRICIONARIAS,
            id_programa=id_programa,
            uf_programa=uf,
            ano_programa=self.ano,
            **campos,
        )
        self.api.com(DISCRICIONARIAS, registro)
        return registro

    def do_fundo(self, id_programa, **campos):
        registro = Respostas.modelo(
            "fundoafundo/programas", id_programa=id_programa, **campos
        )
        self.api.com("fundoafundo/programas", registro)
        return registro


@pytest.fixture
def api_de_programas(api):
    return ApiDeProgramas(api)


@pytest.mark.spec("TGV-PAB-003", "TGV-PAB-004")
def test_coleta_dos_programas_por_uf_ano_e_lista_do_fundo(
    montador, api, api_de_programas
):
    api_de_programas.discricionario(
        501, programas_propostas=[{"id_proposta": 1}, {"id_proposta": 2}]
    )
    api_de_programas.discricionario(502, uf="MT")
    api_de_programas.do_fundo(701, situacao_programa="DISPONIBILIZADO")
    api_de_programas.do_fundo(702, situacao_programa="NAO_DISPONIBILIZADO")
    api.com(
        BENEFICIARIOS,
        Respostas.modelo(BENEFICIARIOS, id_programa=701),
    )

    montador.montar().executar(PedidoDaColeta(forcar=True))

    (programa,) = Captura.objects.filter(fonte=DISCRICIONARIAS)
    assert programa.chave == "501|GO"
    assert "programas_propostas" not in programa.conteudo
    assert set(Captura.objects.filter(fonte=FUNDO).values_list("chave", flat=True)) == {
        "701"
    }
    assert Captura.objects.filter(fonte=BENEFICIARIOS, municipio_id=JATAI).exists()
    ano = timezone.localdate().year
    anos = sorted(
        int(chamada.params["ano_programa"])
        for chamada in api.chamadas_a(DISCRICIONARIAS, sondas=True)
    )
    assert anos == [ano - 1, ano, ano + 1]
    for chamada in api.chamadas_a(DISCRICIONARIAS):
        assert chamada.params["uf_programa"] == "GO"
        assert chamada.params["sit_programa"] == "DISPONIBILIZADO"
        assert (
            chamada.params["natureza_juridica_programa"]
            == "Administração Pública Municipal"
        )
    catalogo = CatalogoDeFontes.padrao()
    assert catalogo.fonte(DISCRICIONARIAS).campos_da_chave == (
        "id_programa",
        "uf_programa",
    )
    # a API devolve linhas de outras naturezas mesmo com o filtro: confere-se cada uma
    alcance = catalogo.fonte(DISCRICIONARIAS).alcance
    jatai = MunicipioDaAbrangencia(JATAI, "Jataí", "GO")
    estadual = Respostas.modelo(
        DISCRICIONARIAS,
        natureza_juridica_programa="Administração Pública Estadual ou do Distrito Federal",
    )
    assert not alcance.confere(estadual, jatai)
    assert alcance.confere(Respostas.modelo(DISCRICIONARIAS), jatai)
    assert catalogo.fonte(FUNDO).endereco == "fundoafundo/programas"


@pytest.mark.spec("TGV-PAB-003")
def test_consulta_da_uf_compartilhada_pelos_municipios(montador, api, api_de_programas):
    api_de_programas.discricionario(501)
    configuracao = ConfiguracaoDaColeta(
        abrangencia_inicial=EntradaDaAbrangencia.ler(f"{JATAI}:UFJ;{RIO_VERDE}")
    )

    montador.montar(configuracao=configuracao).executar(PedidoDaColeta(forcar=True))

    # três anos, uma sonda por ano, mesmo com dois municípios de Goiás
    assert len(api.chamadas_a(DISCRICIONARIAS, sondas=True)) == 3
    assert len(api.chamadas_a("fundoafundo/programas", sondas=True)) == 1
    (programa,) = Captura.objects.filter(fonte=DISCRICIONARIAS)
    assert programa.municipio_id == JATAI


@pytest.mark.spec("TGV-PAB-005")
def test_programas_lidos_so_com_carga_nova_da_fonte(montador, api, api_de_programas):
    api_de_programas.discricionario(501)
    servico = montador.montar()

    servico.executar(PedidoDaColeta())
    antes = len(api.chamadas_a(DISCRICIONARIAS))
    servico.executar(PedidoDaColeta())

    # a data de atualização do módulo não mudou: a unidade é pulada
    assert antes > 0
    assert len(api.chamadas_a(DISCRICIONARIAS)) == antes


# --- Serviço ---------------------------------------------------------------------------


@pytest.mark.spec("TGV-PAB-001", "TGV-PAB-002")
def test_abertos_hoje_por_janela_e_enquadramento(capturas):
    capturas.discricionario(
        1, dt_prog_ini_receb_prop=dia(-10), dt_prog_fim_receb_prop=dia(20)
    )
    capturas.discricionario(
        2, dt_prog_ini_emenda_par=dia(-1), dt_prog_fim_emenda_par=dia(0)
    )
    # o específico das discricionárias não entra: a fonte não diz quem é o nomeado
    capturas.discricionario(
        3, dt_prog_ini_benef_esp=dia(-1), dt_prog_fim_benef_esp=dia(10)
    )
    capturas.discricionario(
        4, dt_prog_ini_receb_prop=dia(-30), dt_prog_fim_receb_prop=dia(-1)
    )
    capturas.discricionario(
        5, uf="MT", dt_prog_ini_receb_prop=dia(-1), dt_prog_fim_receb_prop=dia(5)
    )
    capturas.discricionario(
        6,
        ausente=True,
        dt_prog_ini_receb_prop=dia(-1),
        dt_prog_fim_receb_prop=dia(5),
    )
    esp = "data_inicio_recebimento_planos_acao_beneficiarios_especificos"
    esp_fim = "data_fim_recebimento_planos_acao_beneficiarios_especificos"
    capturas.do_fundo(71, **{esp: dia(-1), esp_fim: dia(40)})
    capturas.do_fundo(72, **{esp: dia(-1), esp_fim: dia(40)})
    capturas.beneficiario(71)
    capturas.beneficiario(72, municipio=RIO_VERDE)

    dados = ProgramasDoTeste.listar()

    assert Leitura.linhas(dados) == [
        ("2", "emenda", "aberta"),
        ("1", "voluntaria", "aberta"),
        ("71", "especifico", "aberta"),
    ]
    assert dados["por_janela"] == {"voluntaria": 1, "emenda": 1, "especifico": 1}


@pytest.mark.spec("TGV-PAB-006", "TGV-PAB-008")
def test_prazo_calculado_com_tons_e_janelas_que_abrem_em_breve(capturas):
    for numero, fim in ((1, 5), (2, 20), (3, 60), (4, 0)):
        capturas.discricionario(
            numero, dt_prog_ini_receb_prop=dia(-1), dt_prog_fim_receb_prop=dia(fim)
        )
    capturas.discricionario(
        5, dt_prog_ini_receb_prop=dia(10), dt_prog_fim_receb_prop=dia(90)
    )
    capturas.discricionario(
        6, dt_prog_ini_receb_prop=dia(40), dt_prog_fim_receb_prop=dia(90)
    )

    dados = ProgramasDoTeste.listar()

    prazos = {
        linha["programa"].id_programa: (linha["prazo"]["rotulo"], linha["prazo"]["tom"])
        for linha in dados["linhas"]
    }
    assert prazos == {
        "4": ("encerra hoje", "perigo"),
        "1": ("encerra em 5 dias", "perigo"),
        "2": ("encerra em 20 dias", "aviso"),
        "3": ("encerra em 60 dias", "neutra"),
        "5": (f"abre em {HOJE + timedelta(days=10):%d/%m/%Y}", "info"),
    }
    # as abertas pelo fim, e depois as que abrem em breve
    assert [linha["programa"].id_programa for linha in dados["linhas"]] == [
        "4",
        "1",
        "2",
        "3",
        "5",
    ]


@pytest.mark.spec("TGV-PAB-007")
def test_marca_ja_tem_transferencia_com_busca_pelo_codigo(
    capturas, superusuario, montador, cenario
):
    capturas.discricionario(
        1, dt_prog_ini_receb_prop=dia(-1), dt_prog_fim_receb_prop=dia(5)
    )
    (proposta,) = cenario.propostas(JATAI, sit_proposta_grupo="Aprovadas")
    cenario.detalhes(
        "discricionarias/meta-crono-fisico",
        [proposta],
        nr_meta=1,
        nome_programa="Programa 1",
        cod_programa="COD1",
    )
    montador.montar().executar(PedidoDaColeta(forcar=True))

    (linha,) = ProgramasDoTeste.listar(superusuario)["linhas"]

    assert linha["transferencias"] == 1
    assert linha["explorador"].endswith("?municipio=5211909&busca=COD1")
    # a busca do explorador acha a transferência pelo código do programa
    transferencia = Transferencia.objects.get(codigo_do_programa="COD1")
    assert "COD1" in transferencia.search
    assert "codigo_do_programa" in TransformadorDeCapturas.CAMPOS_DE_BUSCA


# --- Tela e segurança ------------------------------------------------------------------


@pytest.mark.spec("TGV-PAB-006", "TGV-PAB-061")
def test_pagina_dos_programas_sem_javascript_e_texto_escapado(
    capturas, navegador, tela
):
    capturas.discricionario(
        1,
        dt_prog_ini_receb_prop=dia(-1),
        dt_prog_fim_receb_prop=dia(5),
        descricao="<script>alerta()</script> detalhes",
        chamamento_projeto="SIM",
    )

    resposta = navegador.do_superusuario(PAGINA)
    html = resposta.content.decode()

    assert resposta.status_code == 200
    assert 'data-tgv="programas"' in html and "Programa 1" in html
    assert "encerra em 5 dias" in html and "(calculado)" in html
    assert "Proposta voluntária" in html and "chamamento público" in html
    assert "<script>alerta()" not in html and "&lt;script&gt;" in html
    assert 'data-tgv="fonte"' in html
    explorador = navegador.do_superusuario("/transferencias-federais").content.decode()
    assert 'data-tgv="link-programas-abertos"' in explorador
    assert f'href="{PAGINA}"' in explorador


@pytest.mark.spec("TGV-PAB-061")
def test_textos_do_programa_mascarados_na_captura(montador, api_de_programas):
    api_de_programas.discricionario(
        501, observacao="Dúvidas: fulano@exemplo.com ou (64) 3632-0000."
    )

    montador.montar().executar(PedidoDaColeta(forcar=True))

    (programa,) = Captura.objects.filter(fonte=DISCRICIONARIAS)
    assert "fulano@exemplo.com" not in programa.conteudo["observacao"]
    assert "3632-0000" not in programa.conteudo["observacao"]
    catalogo = CatalogoDeFontes.padrao()
    assert set(catalogo.fonte(BENEFICIARIOS).descartados) == {
        "nome_parlamentar_beneficiario_programa",
        "numero_emenda_beneficiario_programa",
    }


@pytest.mark.spec("TGV-PAB-062")
def test_parametros_de_listas_fechadas(capturas):
    municipios = ProgramasDoTeste.criar().municipios()
    estranho = FiltrosDosProgramas.do_get(
        QueryDict("municipio=1&janela=qualquer"), municipios
    )
    escolhido = FiltrosDosProgramas.do_get(
        QueryDict("municipio=5211909&janela=emenda"), municipios
    )

    assert (estranho.municipio.ibge, estranho.janela) == (JATAI, "")
    assert (escolhido.municipio.ibge, escolhido.janela) == (JATAI, "emenda")


@pytest.mark.spec("TGV-PAB-060")
def test_quem_tem_a_leitura_ve_a_pagina(navegador, comum, testador, tela):
    assert navegador.get(PAGINA).status_code == 302
    assert navegador.get(PAGINA, comum).status_code == 403
    # o grupo "Testadores do V8" (telas.md, TGV-TEL-002)
    assert navegador.get(PAGINA, testador).status_code == 200
    sem_cookie = navegador.get(PAGINA, navegador.superusuario, cookie=False)
    assert sem_cookie.status_code == 404 or (
        sem_cookie.resolver_match
        and sem_cookie.resolver_match.view_name != "transferegov_programas_abertos"
    )
    assert v_telas.ProgramasAbertosView.exige == "transferegov.list_transferencia"
    nomes = {
        nome
        for nome in get_resolver("cmj.v8.urls_raiz").reverse_dict
        if isinstance(nome, str)
    }
    assert "transferegov_programas_abertos" in nomes


@pytest.mark.spec("TGV-PAB-063")
def test_pagina_em_consultas_fixas(capturas, superusuario):
    capturas.discricionario(
        1, dt_prog_ini_receb_prop=dia(-1), dt_prog_fim_receb_prop=dia(5)
    )
    servico = ProgramasDoTeste.criar()
    filtros = servico.filtros(QueryDict(""))
    with CaptureQueriesContext(connection) as poucas:
        servico.listar(superusuario, filtros)
    for numero in range(2, 12):
        capturas.discricionario(
            numero, dt_prog_ini_receb_prop=dia(-1), dt_prog_fim_receb_prop=dia(5)
        )
    with CaptureQueriesContext(connection) as muitas:
        servico.listar(superusuario, filtros)

    assert len(muitas) == len(poucas)
