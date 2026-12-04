"""Catálogo e contrato do OpenAPI (docs/specs/transferegov/coleta.md, TGV-COL-020, 021,
024, 030 e 033)."""

import copy

import pytest

from cmj.transferegov.coleta.alcance import AlcancePorCodigoIbge
from cmj.transferegov.coleta.catalogo import CatalogoDeFontes, Fonte
from cmj.transferegov.coleta.cliente import ClienteTransferegov
from cmj.transferegov.coleta.contrato import ConferenciaDoOpenApi, ContratoOpenApi

pytestmark = pytest.mark.django_db


@pytest.fixture
def catalogo():
    return CatalogoDeFontes.padrao()


@pytest.mark.spec("TGV-COL-030")
def test_catalogo_tem_as_fontes_principais_dos_cinco_modulos(catalogo):
    # as principais e, depois de cada uma, as de detalhe do instrumento
    # (docs/specs/transferegov/instrumento.md, TGV-INS-001) e das metas e etapas
    # (docs/specs/transferegov/metas.md, TGV-MET-001)
    assert [fonte.identificador for fonte in catalogo] == [
        "discricionarias/propostas",
        "discricionarias/propostas-canceladas",
        "discricionarias/instrumento",
        "discricionarias/meta-crono-fisico",
        "discricionarias/etapa-crono-fisico",
        "discricionarias/emenda",
        "discricionarias/justificativas-proposta",
        # os programas abertos (docs/specs/transferegov/programas-abertos.md, TGV-PAB-003)
        "discricionarias/todos-programas",
        "parcerias/proposta",
        "parcerias/programa",
        "parcerias/parceria",
        "parcerias/empenho-parceria",
        "parcerias/documento-habil",
        "parcerias/meta-proposta",
        "parcerias/distribuicao-recurso-proposta",
        "parcerias/indicacao-beneficiario-emenda-parlamentar",
        "parcerias/analise-proposta",
        "fundoafundo/planos-acao",
        "fundoafundo/programas",
        "fundoafundo/termos-adesao",
        "fundoafundo/planos-acao-metas",
        "fundoafundo/planos-acao-metas-acoes",
        "fundoafundo/planos-acao-analises",
        "fundoafundo/empenhos",
        "fundoafundo/relatorios-gestao",
        "fundoafundo/programas-abertos",
        "fundoafundo/programas-beneficiarios",
        "especiais/beneficiarios-especiais",
        "especiais/planos-acao-especiais",
        "especiais/programas-especiais",
        "especiais/planos-trabalho-especiais",
        "especiais/executores-especiais",
        "especiais/meta-especiais",
        "especiais/planos-trabalho-analises-especiais",
        "especiais/empenhos-especiais",
        "especiais/relatorios-gestao-novos-especiais",
        "ted/planos-acao",
        "ted/programas",
        "ted/termos-execucao",
        "ted/planos-acao-metas",
        "ted/planos-acao-metas-etapas",
        "ted/planos-acao-analises",
        "ted/planos-acao-pareceres",
    ]
    assert catalogo.modulos() == (
        "discricionarias",
        "parcerias",
        "fundoafundo",
        "especiais",
        "ted",
    )


@pytest.mark.spec("TGV-COL-020")
def test_fonte_declara_chave_filtros_descartados_pai_e_alcance(catalogo):
    planos = catalogo.fonte("especiais/planos-acao-especiais")
    assert planos.chave == "id_plano_acao"
    assert planos.pai == "beneficiarios-especiais"
    assert planos.filtros == {"id_beneficiario"}
    assert planos.nao_permitidos({"id_beneficiario": 1, "pagina": 1}) == []
    assert planos.nao_permitidos({"cod_munic_ibge": 1}) == ["cod_munic_ibge"]
    assert [f.caminho for f in catalogo.do_modulo("especiais")] == [
        "beneficiarios-especiais",
        "planos-acao-especiais",
        "programas-especiais",
        "planos-trabalho-especiais",
        "executores-especiais",
        "meta-especiais",
        "planos-trabalho-analises-especiais",
        "empenhos-especiais",
        "relatorios-gestao-novos-especiais",
    ]


@pytest.mark.spec("TGV-COL-020")
def test_catalogo_recusa_fonte_antes_do_pai_e_fonte_repetida():
    alcance = AlcancePorCodigoIbge("cod_munic_ibge", "cod_munic_ibge")
    pai = Fonte("discricionarias", "propostas", "id_proposta", alcance)
    filha = Fonte(
        "discricionarias", "instrumento", "id_proposta", alcance, pai="propostas"
    )

    with pytest.raises(ValueError):
        CatalogoDeFontes((filha, pai))
    with pytest.raises(ValueError):
        CatalogoDeFontes((pai, pai))
    assert len(CatalogoDeFontes((pai, filha)).fontes) == 2


@pytest.mark.spec("TGV-COL-033")
def test_campos_de_contato_sao_os_descartados(catalogo):
    contato = ("email_proponente", "telefone_proponente", "fax_proponente")
    assert catalogo.fonte("discricionarias/propostas").descartados == contato
    assert catalogo.fonte("discricionarias/propostas-canceladas").descartados == contato
    assert catalogo.fonte("especiais/planos-acao-especiais").descartados == (
        "email_camara",
    )


@pytest.mark.spec("TGV-COL-021")
def test_catalogo_bate_com_o_openapi_versionado(catalogo):
    contrato = ContratoOpenApi.versionado(catalogo.modulos())

    assert contrato.divergencias(catalogo) == []
    propostas = catalogo.fonte("discricionarias/propostas")
    assert "cod_munic_ibge" in contrato.filtros(propostas)
    assert {"id_proposta", "email_proponente"} <= contrato.campos(propostas)


@pytest.mark.spec("TGV-COL-021")
def test_filtro_ou_campo_que_nao_existe_no_openapi_aparece(catalogo):
    contrato = ContratoOpenApi.versionado(catalogo.modulos())
    errado = CatalogoDeFontes(
        (
            Fonte(
                "discricionarias",
                "propostas",
                "idproposta",
                AlcancePorCodigoIbge("codmunicibge", "cod_munic_ibge"),
                descartados=("email",),
            ),
        )
    )

    assert contrato.divergencias(errado) == [
        "discricionarias/propostas: o filtro codmunicibge não existe",
        "discricionarias/propostas: o campo email não existe",
        "discricionarias/propostas: o campo idproposta não existe",
    ]


@pytest.mark.spec("TGV-COL-024")
def test_conferencia_do_openapi_publicado(catalogo, api, relogio):
    versionado = ContratoOpenApi.versionado(catalogo.modulos())
    publicado = copy.deepcopy(versionado.documentos["discricionarias"])
    parametros = publicado["paths"]["/propostas"]["get"]["parameters"]
    publicado["paths"]["/propostas"]["get"]["parameters"] = [
        p for p in parametros if p["name"] != "cod_munic_ibge"
    ]
    api.openapis["discricionarias"] = publicado
    cliente = ClienteTransferegov("https://api.exemplo.invalid", 50, api, relogio)

    divergencias, mudancas = ConferenciaDoOpenApi(
        catalogo, versionado, cliente
    ).conferir()

    assert divergencias == [
        "discricionarias/propostas: o filtro cod_munic_ibge não existe"
    ]
    assert "discricionarias/propostas: o filtro cod_munic_ibge sumiu" in mudancas
    assert {c.caminho for c in api.chamadas} == {
        f"{modulo}/openapi.json" for modulo in catalogo.modulos()
    }
