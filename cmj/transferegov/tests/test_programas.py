"""Lote de programas (docs/specs/transferegov/programas.md, TGV-PRO-001 a 003, 020 a 025,
040 e 060 a 062)."""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import get_resolver

from cmj.transferegov.coleta.catalogo import CatalogoDeFontes
from cmj.transferegov.models import (
    Captura,
    MudancaDaTransferencia,
    TextoDaTransferencia,
    Transferencia,
)
from cmj.transferegov.services.s_coleta import PedidoDaColeta
from cmj.transferegov.tests.conftest import JATAI
from cmj.transferegov.tests.dubles import Respostas
from cmj.transferegov.tests.test_telas import (  # noqa: F401  (fixtures)
    hoje,
    navegador,
    superusuario,
)
from cmj.transferegov.unificado.conversao import CamposNormalizados
from cmj.transferegov.unificado.normalizadores import (
    ContextoDaNormalizacao,
    RegistroDeNormalizadores,
)
from cmj.transferegov.unificado.transformador import TransformadorDeCapturas

pytestmark = pytest.mark.django_db

PROGRAMAS = {
    "parcerias/programa": ("proposta", "id_programa", True),
    "fundoafundo/programas": ("planos-acao", "id_programa", True),
    "especiais/programas-especiais": ("planos-acao-especiais", "id_programa", False),
    "ted/programas": ("planos-acao", "id_programa", True),
}


class Coleta:
    """Executa a coleta inteira, sem pular pela data da fonte."""

    def __init__(self, montador):
        self.montador = montador

    def __call__(self):
        return self.montador.montar().executar(PedidoDaColeta(forcar=True))

    @classmethod
    def transferencia(cls, fonte, chave):
        return Transferencia.objects.get(fonte=fonte, chave=str(chave))


@pytest.fixture
def coletar(montador):
    return Coleta(montador)


class Programas:
    """Builder: registros principais de Jataí com o programa deles na API falsa."""

    def __init__(self, cenario):
        self.cenario = cenario
        self.api = cenario.api

    def programa(self, fonte, id_programa, **campos):
        registro = Respostas.modelo(fonte, id_programa=id_programa, **campos)
        self.api.com(fonte, registro)
        return registro

    def parceria(self, id_programa, **campos):
        (parceria,) = self.cenario.parcerias(JATAI)
        parceria["id_programa"] = id_programa
        if campos:
            self.programa("parcerias/programa", id_programa, **campos)
        return parceria


@pytest.fixture
def programas(cenario):
    return Programas(cenario)


# Coleta


@pytest.mark.spec("TGV-PRO-001")
def test_catalogo_tem_os_programas_como_referencia():
    catalogo = CatalogoDeFontes.padrao()
    for identificador, (pai, filtro, em_lote) in PROGRAMAS.items():
        fonte = catalogo.fonte(identificador)
        assert (
            fonte.pai,
            fonte.chave,
            fonte.filtros,
            fonte.em_lote,
            fonte.referencia,
        ) == (
            pai,
            "id_programa",
            {filtro},
            em_lote,
            True,
        ), identificador
        caminhos = [f.caminho for f in catalogo.do_modulo(fonte.modulo)]
        assert caminhos.index(pai) < caminhos.index(fonte.caminho)
    referencias = {f.identificador for f in catalogo if f.referencia}
    # mais as dos programas abertos (docs/specs/transferegov/programas-abertos.md,
    # TGV-PAB-003)
    assert referencias == set(PROGRAMAS) | {
        "discricionarias/todos-programas",
        "fundoafundo/programas-abertos",
        "fundoafundo/programas-beneficiarios",
    }


@pytest.mark.spec("TGV-PRO-002")
def test_programa_compartilhado_sem_ligacao_nem_hash(coletar, programas):
    primeira = programas.parceria(777, nm_programa="Programa Compartilhado")
    segunda = programas.parceria(777)

    coletar()

    captura = Captura.objects.get(fonte="parcerias/programa", chave="777")
    assert captura.pai_id is None
    for parceria in (primeira, segunda):
        principal = Captura.objects.get(
            fonte="parcerias/proposta", chave=str(parceria["id_proposta"])
        )
        assert principal.hash_dos_detalhes == ""
        transferencia = Coleta.transferencia(
            "parcerias/proposta", parceria["id_proposta"]
        )
        assert transferencia.programa == "Programa Compartilhado"


@pytest.mark.spec("TGV-PRO-003", "TGV-PRO-061")
def test_objetivo_do_programa_mascarado(coletar, programas):
    programas.parceria(
        778, nm_programa="Programa", ds_objetivo="Dúvidas: gestor@exemplo.invalid."
    )

    coletar()

    conteudo = Captura.objects.get(fonte="parcerias/programa", chave="778").conteudo
    assert conteudo["ds_objetivo"] == "Dúvidas: [e-mail omitido]."


# Registro unificado


@pytest.mark.spec("TGV-PRO-020")
def test_programa_e_codigo_da_fonte_de_programa(coletar, programas, cenario):
    parceria = programas.parceria(
        779, nm_programa="Atenção Especializada", cd_programa="2026 - 00062"
    )
    (plano_do_fundo,) = cenario.fundo_a_fundo(JATAI, "Jataí")
    plano_do_fundo["id_programa"] = 88
    plano_do_fundo["nome_fundo_repassador_plano_acao"] = "FUNDO NACIONAL DA CULTURA"
    programas.programa(
        "fundoafundo/programas",
        88,
        nome_programa="ALDIR BLANC - MUNICÍPIOS",
        codigo_programa="30882120200002",
    )
    _, (plano_especial,) = cenario.especiais("Jataí", "GO")
    plano_especial["id_programa"] = 5
    plano_especial["descricao_programacao_orcamentaria_plano_acao"] = "1039 - Atenção"
    programas.programa("especiais/programas-especiais", 5, codigo_programa="9032024")
    (plano_do_ted,) = cenario.ted("UFJ")
    plano_do_ted["id_programa"] = 1110
    programas.programa(
        "ted/programas",
        1110,
        tx_nome_programa="HOSPITAL VETERINÁRIO",
        tx_codigo_programa="42220220001",
    )

    coletar()

    def campos(fonte, chave):
        t = Coleta.transferencia(fonte, chave)
        return (t.programa, t.codigo_do_programa)

    assert campos("parcerias/proposta", parceria["id_proposta"]) == (
        "Atenção Especializada",
        "2026 - 00062",
    )
    # o programa substitui o nome do fundo
    assert campos("fundoafundo/planos-acao", plano_do_fundo["id_plano_acao"]) == (
        "ALDIR BLANC - MUNICÍPIOS",
        "30882120200002",
    )
    # sem nome na fonte, fica a programação orçamentária
    assert campos(
        "especiais/planos-acao-especiais", plano_especial["id_plano_acao"]
    ) == ("1039 - Atenção", "9032024")
    assert campos("ted/planos-acao", plano_do_ted["id_plano_acao"]) == (
        "HOSPITAL VETERINÁRIO",
        "42220220001",
    )


@pytest.mark.spec("TGV-PRO-021")
def test_programa_das_discricionarias_pela_primeira_meta(coletar, cenario):
    (proposta,) = cenario.propostas(JATAI, sit_proposta_grupo="Aprovadas")
    cenario.detalhes(
        "discricionarias/meta-crono-fisico",
        [proposta],
        nr_meta=2,
        nome_programa="Programa da segunda meta",
        cod_programa="2",
    )
    cenario.detalhes(
        "discricionarias/meta-crono-fisico",
        [proposta],
        nr_meta=1,
        nome_programa="Programa da primeira meta",
        cod_programa="1",
    )

    coletar()

    transferencia = Coleta.transferencia(
        "discricionarias/propostas", proposta["id_proposta"]
    )
    assert (transferencia.programa, transferencia.codigo_do_programa) == (
        "Programa da primeira meta",
        "1",
    )


@pytest.mark.spec("TGV-PRO-022")
def test_objetivo_do_programa_como_texto_da_justificativa(coletar, programas):
    parceria = programas.parceria(
        780, nm_programa="Programa", ds_objetivo="Ampliar o acesso.\nCom qualidade."
    )
    parceria["ds_problema_proposta"] = "Falta atendimento."

    coletar()

    transferencia = Coleta.transferencia("parcerias/proposta", parceria["id_proposta"])
    textos = list(transferencia.textos.values_list("tipo", "texto"))
    assert textos[-1] == (
        TextoDaTransferencia.Tipo.OBJETIVO_DO_PROGRAMA,
        "Ampliar o acesso.\nCom qualidade.",
    )
    assert textos[0][0] == TextoDaTransferencia.Tipo.DIAGNOSTICO


@pytest.mark.spec("TGV-PRO-023")
def test_contexto_le_os_programas_numa_consulta_por_fonte(municipios):
    for numero in range(5):
        Captura.objects.create(
            fonte="parcerias/programa",
            modulo="parcerias",
            chave=str(numero),
            municipio_id=JATAI,
            conteudo={"id_programa": numero, "nm_programa": f"P{numero}"},
            hash=str(numero),
            vista_primeiro_em="2026-12-04T00:00:00Z",
            vista_por_ultimo_em="2026-12-04T00:00:00Z",
        )
    with CaptureQueriesContext(connection) as consultas:
        contexto = ContextoDaNormalizacao.do_banco()
    assert len(consultas) == 2
    assert contexto.programa("parcerias/programa", 3)["nm_programa"] == "P3"
    assert contexto.programa("parcerias/programa", 99) is None
    assert contexto.programa(None, 3) is None


@pytest.mark.spec("TGV-PRO-024")
def test_transferencia_refeita_quando_o_programa_muda(coletar, programas, api):
    parceria = programas.parceria(781, nm_programa="Nome antigo")
    coletar()
    transformador = TransformadorDeCapturas.padrao()
    assert not transformador.pendentes().exists()

    (registro,) = [
        r for r in api.fontes["parcerias/programa"] if r["id_programa"] == 781
    ]
    registro["nm_programa"] = "Nome novo"
    coletar()

    transferencia = Coleta.transferencia("parcerias/proposta", parceria["id_proposta"])
    assert transferencia.programa == "Nome novo"
    assert not MudancaDaTransferencia.objects.filter(
        transferencia=transferencia, campo="programa"
    ).exists()
    assert not transformador.pendentes().exists()


@pytest.mark.spec("TGV-PRO-025")
def test_normalizador_na_versao_7():
    # a versão 7 foi a dos programas; o lote de execução financeira a levou à 8
    assert RegistroDeNormalizadores.VERSAO >= 7


# Telas


@pytest.mark.spec("TGV-PRO-040")
def test_dossie_com_o_codigo_e_o_objetivo_do_programa(
    coletar, programas, navegador, hoje
):
    parceria = programas.parceria(
        782, nm_programa="Programa", cd_programa="2026 - 1", ds_objetivo="Objetivo."
    )
    coletar()
    pk = Coleta.transferencia("parcerias/proposta", parceria["id_proposta"]).pk

    dados = navegador.json(f"/v8/transferegov/transferencias/{pk}/")

    chaves = [campo["chave"] for campo in dados["campos"]]
    assert chaves[chaves.index("programa") + 1] == "codigo_do_programa"
    codigo = next(c for c in dados["campos"] if c["chave"] == "codigo_do_programa")
    assert (codigo["rotulo"], codigo["valor"]) == ("Código do programa", "2026 - 1")
    assert {
        "tipo": "objetivo_programa",
        "rotulo": "Objetivo do programa",
        "texto": "Objetivo.",
    } in dados["textos"]


# Segurança


@pytest.mark.spec("TGV-PRO-060")
def test_lote_nao_cria_rota():
    padroes = []
    pendentes = list(get_resolver().url_patterns)
    while pendentes:
        padrao = pendentes.pop()
        padroes.append(str(padrao.pattern))
        pendentes.extend(getattr(padrao, "url_patterns", []))
    assert padroes and not [p for p in padroes if "transferegov" in p]


@pytest.mark.spec("TGV-PRO-061")
def test_so_nome_codigo_e_objetivo_vao_para_a_transferencia():
    campos = set(CamposNormalizados.nomes())
    assert {"programa", "codigo_do_programa"} <= campos
    assert not {c for c in campos if "programa" in c} - {
        "programa",
        "codigo_do_programa",
    }
    for identificador in (
        "parcerias/programa",
        "fundoafundo/programas",
        "ted/programas",
    ):
        assert CatalogoDeFontes.padrao().fonte(identificador).mascarados


@pytest.mark.spec("TGV-PRO-062")
def test_consulta_de_programa_so_com_ids_de_digitos(coletar, programas, api):
    programas.parceria("abc", nm_programa="Nunca consultado")
    programas.parceria(783, nm_programa="Consultado")

    coletar()

    (sonda,) = api.chamadas_a("parcerias/programa", sondas=True)
    assert sonda.params["id_programa"] == "783"
