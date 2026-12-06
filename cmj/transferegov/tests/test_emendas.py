"""Lote de emendas e apoiadores (docs/specs/transferegov/emendas.md, TGV-EME-001 a 004,
020 a 027, 040, 041 e 060 a 063)."""

from decimal import Decimal

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from cmj.transferegov.coleta.alcance import TextoNormalizado
from cmj.transferegov.coleta.catalogo import CatalogoDeFontes, Fonte
from cmj.transferegov.coleta.contrato import ContratoOpenApi
from cmj.transferegov.models import (
    Captura,
    EmendaDaTransferencia,
    MudancaDaTransferencia,
    Transferencia,
)
from cmj.transferegov.services.s_coleta import PedidoDaColeta
from cmj.transferegov.services.s_registros import ServicoDeRegistroDoTransferegov
from cmj.transferegov.tests.conftest import JATAI
from cmj.transferegov.tests.dubles import Respostas
from cmj.transferegov.tests.test_telas import (  # noqa: F401  (fixtures)
    JSON_LISTA,
    hoje,
    navegador,
    superusuario,
)
from cmj.transferegov.unificado.emendas import (
    EmendaNormalizada,
    EmendasDasEspeciais,
    MapaDoTipoDeEmenda,
)
from cmj.transferegov.unificado.normalizadores import RegistroDeNormalizadores

pytestmark = pytest.mark.django_db

PROPOSTAS = "discricionarias/propostas"
EMENDA = "discricionarias/emenda"
DISTRIBUICAO = "parcerias/distribuicao-recurso-proposta"
INDICACAO = "parcerias/indicacao-beneficiario-emenda-parlamentar"
Tipo = EmendaDaTransferencia.Tipo


class Coleta:
    """Executa a coleta inteira, sem pular pela data da fonte."""

    def __init__(self, montador):
        self.montador = montador

    def __call__(self):
        return self.montador.montar().executar(PedidoDaColeta(forcar=True))

    @classmethod
    def captura(cls, fonte, chave):
        return Captura.objects.get(fonte=fonte, chave=str(chave))

    @classmethod
    def transferencia(cls, fonte, chave):
        return Transferencia.objects.get(fonte=fonte, chave=str(chave))


@pytest.fixture
def coletar(montador):
    return Coleta(montador)


class Emendas:
    """Builder: propostas das discricionárias de Jataí com as emendas dadas."""

    def __init__(self, cenario):
        self.cenario = cenario

    def proposta(self, *emendas):
        (proposta,) = self.cenario.propostas(JATAI, sit_proposta_grupo="Aprovadas")
        registros = [
            self.cenario.detalhes(EMENDA, [proposta], **emenda)[0] for emenda in emendas
        ]
        return proposta, registros

    @classmethod
    def emenda(cls, parlamentar, valor, numero, **extra):
        return {
            "nome_parlamentar": parlamentar,
            "valor_repasse_emenda": valor,
            "nr_emenda": numero,
            "ano_emenda": 2024,
            "tipo_parlamentar": "INDIVIDUAL",
            "ind_impositivo": "SIM",
            **extra,
        }


@pytest.fixture
def emendas(cenario):
    return Emendas(cenario)


# Coleta


@pytest.mark.spec("TGV-EME-001")
def test_catalogo_tem_as_fontes_de_emenda():
    catalogo = CatalogoDeFontes.padrao()
    esperadas = {
        EMENDA: ("propostas", "id_emenda", "id_proposta", "id_proposta"),
        DISTRIBUICAO: (
            "proposta",
            "id_distribuicao_recurso_proposta",
            "id_proposta",
            "id_proposta",
        ),
        INDICACAO: (
            "distribuicao-recurso-proposta",
            "id_indicacao_beneficiario_emenda_parlamentar",
            "id_beneficiario_emenda_parlamentar",
            "id_beneficiario_emenda_parlamentar",
        ),
    }
    for identificador, (pai, chave, filtro, campo_no_pai) in esperadas.items():
        fonte = catalogo.fonte(identificador)
        assert (fonte.pai, fonte.chave, fonte.filtros, fonte.em_lote) == (
            pai,
            chave,
            {filtro},
            True,
        )
        assert fonte.alcance.campo_no_pai == campo_no_pai
        caminhos = [f.caminho for f in catalogo.do_modulo(fonte.modulo)]
        assert caminhos.index(pai) < caminhos.index(fonte.caminho)


@pytest.mark.spec("TGV-EME-002")
def test_lote_so_nas_fontes_em_que_a_sondagem_confirmou():
    catalogo = CatalogoDeFontes.padrao()
    em_lote = {fonte.identificador for fonte in catalogo if fonte.em_lote}
    assert em_lote == {
        "discricionarias/instrumento",
        "discricionarias/meta-crono-fisico",
        "discricionarias/etapa-crono-fisico",
        EMENDA,
        "parcerias/parceria",
        "parcerias/meta-proposta",
        DISTRIBUICAO,
        INDICACAO,
        "fundoafundo/termos-adesao",
        "fundoafundo/planos-acao-metas",
        "fundoafundo/planos-acao-metas-acoes",
        "ted/termos-execucao",
        "ted/planos-acao-metas",
        "ted/planos-acao-metas-etapas",
        # lote de justificativas (docs/specs/transferegov/justificativas.md)
        "discricionarias/justificativas-proposta",
        "parcerias/analise-proposta",
        "fundoafundo/planos-acao-analises",
        "ted/planos-acao-analises",
        "ted/planos-acao-pareceres",
        # lote de programas (docs/specs/transferegov/programas.md)
        "parcerias/programa",
        "fundoafundo/programas",
        "ted/programas",
        # lote de execução financeira (docs/specs/transferegov/execucao-financeira.md)
        "parcerias/empenho-parceria",
        "parcerias/documento-habil",
        "fundoafundo/empenhos",
        "fundoafundo/relatorios-gestao",
    }
    # o CNPJ dos apoiadores das discricionárias é texto, mas não aceita lista: o tipo
    # do filtro é condição, não garantia
    contrato = ContratoOpenApi.versionado(["discricionarias"])
    apoiadores = Fonte(
        "discricionarias",
        "apoiadores-emendas-programas",
        "id_apoiadores_emendas_programas",
        catalogo.fonte(EMENDA).alcance,
    )
    assert contrato.aceita_lista(apoiadores, "cnpj_proponente_apoiadores_emendas")
    assert apoiadores.identificador not in {f.identificador for f in catalogo}


@pytest.mark.spec("TGV-EME-003")
def test_indicacao_ligada_a_distribuicao_pelo_beneficiario(coletar, cenario):
    (parceria,) = cenario.parcerias(JATAI)
    primeira, segunda = cenario.detalhes(
        DISTRIBUICAO,
        [parceria, parceria],
        id_beneficiario_emenda_parlamentar=777,
    )
    (indicacao,) = cenario.detalhes(INDICACAO, [primeira], nm_apoiador="WILDER MORAIS")

    coletar()

    distribuicoes = sorted(
        Captura.objects.filter(fonte=DISTRIBUICAO).values_list("pk", flat=True)
    )
    assert len(distribuicoes) == 2
    captura = Coleta.captura(
        INDICACAO, indicacao["id_indicacao_beneficiario_emenda_parlamentar"]
    )
    # o pai é achado pelo id do beneficiário; com dois, vale o de menor id
    assert captura.pai_id == distribuicoes[0]


@pytest.mark.spec("TGV-EME-004")
def test_id_mascarado_do_apoiador_descartado(coletar, cenario):
    (parceria,) = cenario.parcerias(JATAI)
    (distribuicao,) = cenario.detalhes(DISTRIBUICAO, [parceria])
    (indicacao,) = cenario.detalhes(
        INDICACAO, [distribuicao], id_apoiador_mascarado=4336
    )

    coletar()

    conteudo = Coleta.captura(
        INDICACAO, indicacao["id_indicacao_beneficiario_emenda_parlamentar"]
    ).conteudo
    assert "id_apoiador_mascarado" not in conteudo
    assert conteudo["tp_apoiador"] in ("Parlamentar", "Comissão")


# Registro unificado


@pytest.mark.spec("TGV-EME-020")
def test_emenda_derivada_com_os_campos_da_fonte(coletar, emendas):
    proposta, _ = emendas.proposta(
        Emendas.emenda("FABIO SOUSA", "178587.04", "31030013", ind_impositivo="NÃO")
    )
    coletar()

    transferencia = Coleta.transferencia(PROPOSTAS, proposta["id_proposta"])
    (emenda,) = transferencia.emendas.all()
    assert (
        emenda.numero,
        emenda.ano,
        emenda.parlamentar,
        emenda.chave_do_parlamentar,
        emenda.tipo,
        emenda.tipo_na_fonte,
        emenda.impositiva,
        emenda.valor,
    ) == (
        "31030013",
        2024,
        "FABIO SOUSA",
        "FABIO SOUSA",
        Tipo.INDIVIDUAL,
        "INDIVIDUAL",
        False,
        Decimal("178587.04"),
    )
    primeira = emenda.pk
    Transferencia.objects.filter(pk=transferencia.pk).update(hash_da_captura="")
    coletar()
    assert transferencia.emendas.get().pk != primeira


@pytest.mark.spec("TGV-EME-020")
def test_emenda_das_parcerias_com_ano_e_apoiadores(coletar, cenario):
    (parceria,) = cenario.parcerias(JATAI)
    (distribuicao,) = cenario.detalhes(
        DISTRIBUICAO,
        [parceria],
        nr_emenda_proposta="2025.4399.0004",
        nm_parlamentar_proposta="JEFERSON RODRIGUES",
        in_tipo_emenda_parlamentar_proposta="Individual",
        valor_emenda=300000.0,
    )
    cenario.detalhes(INDICACAO, [distribuicao], nm_apoiador="JEFERSON RODRIGUES")
    cenario.detalhes(INDICACAO, [distribuicao], nm_apoiador="Comissão de Saúde")

    coletar()

    transferencia = Coleta.transferencia("parcerias/proposta", parceria["id_proposta"])
    (emenda,) = transferencia.emendas.all()
    assert (emenda.ano, emenda.tipo, emenda.valor) == (
        2025,
        Tipo.INDIVIDUAL,
        Decimal("300000.00"),
    )
    assert emenda.apoiadores == "JEFERSON RODRIGUES; Comissão de Saúde"
    assert transferencia.parlamentar == "JEFERSON RODRIGUES"
    assert transferencia.emenda == "2025.4399.0004"


@pytest.mark.spec("TGV-EME-021")
def test_emenda_das_especiais_sai_do_plano():
    plano = Respostas.modelo(
        "especiais/planos-acao-especiais",
        nome_parlamentar_emenda_plano_acao="José Mario Schreiner",
        numero_emenda_parlamentar_plano_acao=202138940010,
        ano_emenda_parlamentar_plano_acao=2021,
        valor_custeio_plano_acao=100,
        valor_investimento_plano_acao=50,
    )
    (emenda,) = EmendasDasEspeciais().emendas(plano, [])
    assert (emenda.numero, emenda.ano, emenda.parlamentar, emenda.valor) == (
        "202138940010",
        2021,
        "José Mario Schreiner",
        Decimal("150.00"),
    )
    sem = Respostas.modelo(
        "especiais/planos-acao-especiais",
        nome_parlamentar_emenda_plano_acao=None,
        numero_emenda_parlamentar_plano_acao=None,
    )
    assert EmendasDasEspeciais().emendas(sem, []) == ()


@pytest.mark.spec("TGV-EME-022")
@pytest.mark.parametrize(
    "texto,tipo",
    [
        ("INDIVIDUAL", Tipo.INDIVIDUAL),
        ("Individual", Tipo.INDIVIDUAL),
        ("BANCADA", Tipo.BANCADA),
        ("COMISSAO", Tipo.COMISSAO),
        ("Comissão", Tipo.COMISSAO),
        ("RELATOR GERAL", Tipo.RELATOR),
        ("Tipo novo da fonte", Tipo.OUTRO),
        ("", ""),
        (None, ""),
    ],
)
def test_tipo_da_emenda_normalizado(texto, tipo):
    assert MapaDoTipoDeEmenda.padrao().normalizar(texto) == tipo


@pytest.mark.spec("TGV-EME-023")
def test_chave_do_parlamentar_sem_acento_e_em_maiusculas():
    chaves = {
        EmendaNormalizada(chave="1", parlamentar=nome).chave_do_parlamentar
        for nome in ("Flávia Morais", "FLAVIA MORAIS", "  flávia   morais ")
    }
    assert chaves == {"FLAVIA MORAIS"}


@pytest.mark.spec("TGV-EME-024")
def test_maior_emenda_antes_e_na_transferencia(coletar, emendas):
    proposta, _ = emendas.proposta(
        Emendas.emenda("LEANDRO VILELA", "100.00", "2"),
        Emendas.emenda("FABIO SOUSA", "900.00", "1"),
        Emendas.emenda("SEM VALOR", None, "0"),
    )
    coletar()

    transferencia = Coleta.transferencia(PROPOSTAS, proposta["id_proposta"])
    assert list(transferencia.emendas.values_list("parlamentar", "ordem")) == [
        ("FABIO SOUSA", 1),
        ("LEANDRO VILELA", 2),
        ("SEM VALOR", 3),
    ]
    assert (transferencia.parlamentar, transferencia.emenda) == ("FABIO SOUSA", "1")


@pytest.mark.spec("TGV-EME-025")
def test_busca_com_todas_as_emendas(coletar, emendas):
    proposta, _ = emendas.proposta(
        Emendas.emenda("FABIO SOUSA", "900.00", "31030013"),
        Emendas.emenda("Flávia Morais", "100.00", "28330006"),
    )
    coletar()

    busca = Coleta.transferencia(PROPOSTAS, proposta["id_proposta"]).search
    assert "Flavia Morais" in busca and "28330006" in busca


@pytest.mark.spec("TGV-EME-026")
def test_emendas_no_historico_da_transferencia(coletar, emendas):
    proposta, (registro,) = emendas.proposta(
        Emendas.emenda("FABIO SOUSA", "900.00", "31030013")
    )
    coletar()
    transferencia = Coleta.transferencia(PROPOSTAS, proposta["id_proposta"])
    # a primeira versão da emenda completa o registro, sem mudança
    assert not MudancaDaTransferencia.objects.filter(transferencia=transferencia)

    registro["nome_parlamentar"] = "LEANDRO VILELA"
    coletar()

    (mudanca,) = MudancaDaTransferencia.objects.filter(transferencia=transferencia)
    assert (mudanca.campo, mudanca.antes, mudanca.depois) == (
        "parlamentar",
        "FABIO SOUSA",
        "LEANDRO VILELA",
    )
    assert mudanca.versao.captura.fonte == EMENDA
    historico = RegistroDeNormalizadores.padrao().fontes_do_historico()
    assert {EMENDA, DISTRIBUICAO} <= set(historico)
    assert INDICACAO not in historico


@pytest.mark.spec("TGV-EME-027")
def test_normalizador_na_versao_5():
    # a versão 5 foi a das emendas; o lote de justificativas a levou à 6
    assert RegistroDeNormalizadores.VERSAO >= 5


# Telas


@pytest.mark.spec("TGV-EME-040", "TGV-EME-063")
def test_filtro_e_faceta_de_parlamentar_pelas_emendas(
    coletar, emendas, navegador, hoje
):
    duas, _ = emendas.proposta(
        Emendas.emenda("FABIO SOUSA", "900.00", "1"),
        Emendas.emenda("Flávia Morais", "100.00", "2"),
    )
    repetida, _ = emendas.proposta(
        Emendas.emenda("FLAVIA MORAIS", "50.00", "3"),
        Emendas.emenda("Flávia Morais", "40.00", "4"),
    )
    emendas.proposta(Emendas.emenda("FABIO SOUSA", "10.00", "5"))
    coletar()

    dados = navegador.json(JSON_LISTA)
    faceta = {
        o["valor"]: (o["quantidade"], o["rotulo"])
        for o in dados["facetas"]["parlamentar"]
    }
    assert faceta["FLAVIA MORAIS"][0] == 2
    assert faceta["FLAVIA MORAIS"][1] in ("Flávia Morais", "FLAVIA MORAIS")
    assert faceta["FABIO SOUSA"] == (2, "FABIO SOUSA")

    for valor in ("Flávia Morais", "FLAVIA MORAIS", "flavia morais"):
        filtrado = navegador.json(f"{JSON_LISTA}?parlamentar={valor}")
        numeros = sorted(linha["id"] for linha in filtrado["linhas"])
        esperados = sorted(
            Coleta.transferencia(PROPOSTAS, p["id_proposta"]).pk
            for p in (duas, repetida)
        )
        assert numeros == esperados
        assert filtrado["filtros"]["parlamentar"] == "FLAVIA MORAIS"


@pytest.mark.spec("TGV-EME-041")
def test_dossie_com_a_tabela_de_emendas(coletar, emendas, navegador, hoje):
    proposta, _ = emendas.proposta(
        Emendas.emenda("FABIO SOUSA", "900.00", "31030013", tipo_parlamentar="COMISSAO")
    )
    coletar()
    pk = Coleta.transferencia(PROPOSTAS, proposta["id_proposta"]).pk

    dados = navegador.json(f"/v8/transferegov/transferencias/{pk}/")

    assert dados["emendas"] == [
        {
            "numero": "31030013",
            "ano": 2024,
            "parlamentar": "FABIO SOUSA",
            "tipo": "Comissão",
            "impositiva": True,
            "valor": dados["emendas"][0]["valor"],
            "apoiadores": "",
        }
    ]
    html = navegador.do_superusuario(f"/transferencias-federais/{pk}").content.decode()
    assert 'data-tgv="emendas"' in html and html.count('data-tgv="emenda"') == 1


# Segurança


@pytest.mark.spec("TGV-EME-060")
def test_emenda_segue_o_servico_dos_registros(django_user_model):
    super_ = django_user_model.objects.create_superuser("su-eme@exemplo.invalid", "x")
    comum = django_user_model.objects.create_user("comum-eme@exemplo.invalid", "x")
    servico = EmendaDaTransferencia.service
    assert isinstance(servico, ServicoDeRegistroDoTransferegov)
    for acao in ("create", "update", "delete"):
        assert not servico.pode(super_, acao)
    assert servico.pode(super_, "list") and not servico.pode(comum, "list")


@pytest.mark.spec("TGV-EME-061")
def test_apoiador_so_parlamentar_ou_comissao_e_sem_fonte_de_pessoa_fisica():
    catalogo = CatalogoDeFontes.padrao()
    contrato = ContratoOpenApi.versionado(["parcerias"])
    (parametro,) = [
        p
        for p in contrato.operacao(catalogo.fonte(INDICACAO)).get("parameters")
        if p["name"] == "tp_apoiador"
    ]
    enums = {
        valor
        for opcao in parametro["schema"]["anyOf"]
        for valor in opcao.get("enum", ())
    }
    assert enums == {"Comissão", "Parlamentar"}
    identificadores = {fonte.identificador for fonte in catalogo}
    assert "discricionarias/apoiadores-emendas-programas" not in identificadores
    assert "id_apoiador_mascarado" in catalogo.fonte(INDICACAO).descartados
    campos = {campo.name for campo in EmendaDaTransferencia._meta.get_fields()}
    assert not {c for c in campos if "cpf" in c or "pf" in c}


@pytest.mark.spec("TGV-EME-062")
def test_parlamentar_escapado_no_dossie(coletar, emendas, navegador, hoje):
    proposta, _ = emendas.proposta(Emendas.emenda("<b>FABIO</b>", "900.00", "31030013"))
    coletar()
    pk = Coleta.transferencia(PROPOSTAS, proposta["id_proposta"]).pk

    html = navegador.do_superusuario(f"/transferencias-federais/{pk}").content.decode()

    assert "<b>FABIO</b>" not in html
    assert "&lt;b&gt;FABIO&lt;/b&gt;" in html


@pytest.mark.spec("TGV-EME-063")
def test_faceta_de_parlamentar_em_consultas_fixas(coletar, emendas, navegador, hoje):
    emendas.proposta(Emendas.emenda("FABIO SOUSA", "900.00", "1"))
    coletar()
    with CaptureQueriesContext(connection) as poucas:
        navegador.json(JSON_LISTA)
    for numero in range(2, 8):
        emendas.proposta(
            Emendas.emenda(f"PARLAMENTAR {numero}", "10.00", str(numero)),
            Emendas.emenda("FABIO SOUSA", "5.00", f"{numero}0"),
        )
    coletar()
    with CaptureQueriesContext(connection) as muitas:
        navegador.json(JSON_LISTA)
    assert len(muitas) == len(poucas)
    assert TextoNormalizado.de("Fábio") == "FABIO"
