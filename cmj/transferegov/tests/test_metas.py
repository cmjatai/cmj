"""Lote de metas e etapas (docs/specs/transferegov/metas.md, TGV-MET-001 a 004, 020 a
025, 040 a 043 e 060 a 063)."""

from datetime import date
from decimal import Decimal

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from cmj.transferegov.coleta.catalogo import CatalogoDeFontes
from cmj.transferegov.models import (
    Captura,
    EtapaDaTransferencia,
    MetaDaTransferencia,
    MudancaDaTransferencia,
    Transferencia,
)
from cmj.transferegov.services.s_coleta import PedidoDaColeta
from cmj.transferegov.services.s_registros import ServicoDeRegistroDoTransferegov
from cmj.transferegov.tests.conftest import JATAI
from cmj.transferegov.tests.dubles import Respostas
from cmj.transferegov.tests.test_telas import (  # noqa: F401  (fixtures)
    hoje,
    navegador,
    superusuario,
)
from cmj.transferegov.unificado.cronograma import (
    CronogramaDasDiscricionarias,
    CronogramaDasEspeciais,
    CronogramaDasParcerias,
    CronogramaDoFundoAFundo,
    CronogramaDoTed,
    EtapaNormalizada,
    OrdemDoNumero,
)
from cmj.transferegov.unificado.normalizadores import RegistroDeNormalizadores

pytestmark = pytest.mark.django_db

PROPOSTAS = "discricionarias/propostas"
METAS = "discricionarias/meta-crono-fisico"
ETAPAS = "discricionarias/etapa-crono-fisico"

FONTES = {
    METAS: ("propostas", "id_meta", "id_proposta", True),
    ETAPAS: ("meta-crono-fisico", "id_etapa", "id_meta", True),
    "parcerias/meta-proposta": ("proposta", "id_meta_proposta", "id_proposta", True),
    "fundoafundo/planos-acao-metas": (
        "planos-acao",
        "id_meta_plano_acao",
        "id_plano_acao",
        True,
    ),
    "fundoafundo/planos-acao-metas-acoes": (
        "planos-acao-metas",
        "id_acao_meta_plano_acao",
        "id_meta_plano_acao",
        True,
    ),
    "especiais/executores-especiais": (
        "planos-acao-especiais",
        "id_executor",
        "id_plano_acao",
        False,
    ),
    "especiais/meta-especiais": (
        "executores-especiais",
        "id_meta",
        "id_executor",
        False,
    ),
    "ted/planos-acao-metas": ("planos-acao", "id_meta", "id_plano_acao", True),
    "ted/planos-acao-metas-etapas": (
        "planos-acao-metas",
        "id_etapa",
        "id_meta",
        True,
    ),
}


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


class PlanoDeTrabalho:
    """Builder: uma proposta das discricionárias de Jataí com metas e etapas."""

    def __init__(self, cenario):
        self.cenario = cenario

    def criar(self, metas=1, etapas=1, **meta):
        (proposta,) = self.cenario.propostas(JATAI, sit_proposta_grupo="Aprovadas")
        registros = [
            self.cenario.detalhes(
                METAS,
                [proposta],
                **{
                    "nr_meta": numero,
                    "desc_meta": f"Meta número {numero}",
                    "data_inicio_meta": "2024-01-01",
                    "data_fim_meta": "2024-12-31",
                    **meta,
                },
            )[0]
            for numero in range(1, metas + 1)
        ]
        filhas = [
            self.cenario.detalhes(
                ETAPAS,
                [registro],
                nr_etapa=numero,
                desc_etapa=f"Etapa número {numero}",
                data_inicio_etapa="2024-02-01",
                data_fim_etapa="2024-06-30",
            )[0]
            for registro in registros
            for numero in range(1, etapas + 1)
        ]
        return proposta, registros, filhas


@pytest.fixture
def plano(cenario):
    return PlanoDeTrabalho(cenario)


# Coleta


@pytest.mark.spec("TGV-MET-001")
def test_catalogo_tem_as_metas_e_etapas_em_cadeia():
    catalogo = CatalogoDeFontes.padrao()
    for identificador, (pai, chave, filtro, em_lote) in FONTES.items():
        fonte = catalogo.fonte(identificador)
        assert (fonte.pai, fonte.chave, fonte.filtros, fonte.em_lote) == (
            pai,
            chave,
            {filtro},
            em_lote,
        ), identificador
        assert (
            fonte.alcance.campo_no_pai == catalogo.fonte(f"{fonte.modulo}/{pai}").chave
        )
        caminhos = [f.caminho for f in catalogo.do_modulo(fonte.modulo)]
        assert caminhos.index(pai) < caminhos.index(fonte.caminho)


@pytest.mark.spec("TGV-MET-002", "TGV-MET-061")
def test_endereco_cep_e_dados_bancarios_descartados(coletar, plano, cenario):
    _, (meta,), (etapa,) = plano.criar()
    _, planos = cenario.especiais("Jataí", "GO")
    (executor,) = cenario.detalhes("especiais/executores-especiais", planos)

    coletar()

    conteudo_da_meta = Coleta.captura(METAS, meta["id_meta"]).conteudo
    conteudo_da_etapa = Coleta.captura(ETAPAS, etapa["id_etapa"]).conteudo
    assert not {"endereco_meta", "cep_meta"} & set(conteudo_da_meta)
    assert not {"endereco_etapa", "cep_etapa"} & set(conteudo_da_etapa)
    assert conteudo_da_meta["desc_meta"] == "Meta número 1"
    conteudo_do_executor = Coleta.captura(
        "especiais/executores-especiais", executor["id_executor"]
    ).conteudo
    assert not set(CatalogoDeFontes.BANCO_DO_EXECUTOR) & set(conteudo_do_executor)
    assert conteudo_do_executor["nome_executor"]


@pytest.mark.spec("TGV-MET-003")
def test_etapa_ligada_a_meta_e_meta_a_principal(coletar, plano):
    proposta, (meta,), (etapa,) = plano.criar()

    coletar()

    principal = Coleta.captura(PROPOSTAS, proposta["id_proposta"])
    captura_da_meta = Coleta.captura(METAS, meta["id_meta"])
    assert captura_da_meta.pai_id == principal.pk
    assert Coleta.captura(ETAPAS, etapa["id_etapa"]).pai_id == captura_da_meta.pk


@pytest.mark.spec("TGV-MET-004")
def test_mudanca_na_etapa_sobe_ate_a_transferencia(coletar, plano):
    proposta, (meta,), (etapa,) = plano.criar()
    coletar()
    principal = Coleta.captura(PROPOSTAS, proposta["id_proposta"])
    captura_da_meta = Coleta.captura(METAS, meta["id_meta"])
    antes = (principal.hash_dos_detalhes, captura_da_meta.hash_dos_detalhes)

    etapa["desc_etapa"] = "Etapa com descrição nova"
    coletar()

    principal.refresh_from_db()
    captura_da_meta.refresh_from_db()
    depois = (principal.hash_dos_detalhes, captura_da_meta.hash_dos_detalhes)
    assert depois[0] != antes[0] and depois[1] != antes[1]
    (gravada,) = EtapaDaTransferencia.objects.filter(
        meta__transferencia=Coleta.transferencia(PROPOSTAS, proposta["id_proposta"])
    )
    assert gravada.descricao == "Etapa com descrição nova"


# Registro unificado


@pytest.mark.spec("TGV-MET-020")
def test_metas_e_etapas_sao_derivadas_e_refeitas(coletar, plano):
    proposta, _, _ = plano.criar(metas=2, etapas=2)
    coletar()
    transferencia = Coleta.transferencia(PROPOSTAS, proposta["id_proposta"])
    primeiras = set(transferencia.metas.values_list("pk", flat=True))
    assert len(primeiras) == 2
    assert EtapaDaTransferencia.objects.filter(meta__in=primeiras).count() == 4

    Transferencia.objects.filter(pk=transferencia.pk).update(hash_da_captura="")
    coletar()

    novas = set(transferencia.metas.values_list("pk", flat=True))
    assert len(novas) == 2 and not novas & primeiras
    assert not EtapaDaTransferencia.objects.filter(meta__in=primeiras).exists()


@pytest.mark.spec("TGV-MET-021")
def test_campos_da_meta_e_da_etapa_de_cada_modulo():
    meta = Respostas.modelo(
        METAS, id_meta=1, nr_meta=2, desc_meta="Praça", vl_meta=513157.89
    )
    etapa = Respostas.modelo(ETAPAS, id_etapa=9, id_meta=1, nr_etapa=1, vl_etapa=10)
    (normalizada,) = CronogramaDasDiscricionarias().metas(
        [(METAS, "1", meta), (ETAPAS, "9", etapa)]
    )
    assert (normalizada.numero, normalizada.descricao, normalizada.valor) == (
        "2",
        "Praça",
        Decimal("513157.89"),
    )
    assert [(e.numero, e.valor) for e in normalizada.etapas] == [
        ("1", Decimal("10.00"))
    ]

    fundo = CronogramaDoFundoAFundo().metas(
        [
            (
                "fundoafundo/planos-acao-metas",
                "5",
                {
                    "numero_meta_plano_acao": "M1",
                    "nome_meta_plano_acao": "Cultura",
                    "valor_meta_plano_acao": 100,
                },
            ),
            (
                "fundoafundo/planos-acao-metas-acoes",
                "7",
                {
                    "id_meta_plano_acao": 5,
                    "numero_acao_meta_plano_acao": "A1.1",
                    "nome_acao_meta_plano_acao": "Subsídio",
                    "valor_acao_meta_plano_acao": 40,
                },
            ),
        ]
    )
    assert [(m.numero, m.inicio, [e.numero for e in m.etapas]) for m in fundo] == [
        ("M1", None, ["A1.1"])
    ]

    especial = Respostas.modelo(
        "especiais/meta-especiais",
        desc_meta="",
        nome_meta="Meta 1",
        vl_investimento_emenda_especial_meta=696500.0,
        vl_custeio_recursos_proprios_meta=2303500.0,
    )
    (meta_especial,) = CronogramaDasEspeciais().metas(
        [
            ("especiais/executores-especiais", "1", {}),
            ("especiais/meta-especiais", "2", especial),
        ]
    )
    assert meta_especial.descricao == "Meta 1"
    assert meta_especial.valor == Decimal("3000000.00")
    assert meta_especial.etapas == ()

    ted = CronogramaDoTed().metas(
        [
            (
                "ted/planos-acao-metas",
                "3",
                {
                    "nr_numero_meta": 1,
                    "tx_nome_meta": "Hospital",
                    "vl_valor_unitario_meta": 100,
                    "nr_quantidade_meta": None,
                },
            ),
            (
                "ted/planos-acao-metas-etapas",
                "4",
                {
                    "id_meta": 3,
                    "nr_numero_etapa": 1,
                    "tx_nome_etapa": "Bolsa",
                    "vl_valor_unitario_etapa": 9200,
                    "nr_quantidade_etapa": 6,
                    "dt_inicio_vigencia_etapa": "2022-07-01",
                    "dt_fim_vigencia_etapa": "2022-12-31",
                },
            ),
        ]
    )
    assert ted[0].valor == Decimal("100.00")
    assert ted[0].etapas[0].valor == Decimal("55200.00")
    assert (ted[0].etapas[0].inicio, ted[0].etapas[0].fim) == (
        date(2022, 7, 1),
        date(2022, 12, 31),
    )


@pytest.mark.spec("TGV-MET-022")
def test_periodo_so_com_as_duas_datas_e_meses_relativos_sem_periodo():
    (meta,) = CronogramaDasParcerias().metas(
        [
            (
                "parcerias/meta-proposta",
                "5663",
                {
                    "cd_meta": 1,
                    "nm_meta": "Captação de Recursos",
                    "etapas_proposta": [
                        {
                            "id_etapa_proposta": 1,
                            "cd_etapa": "01.01",
                            "nm_etapa": "Com datas",
                            "dt_inicio": "2025-07-22",
                            "dt_fim": "2026-07-22",
                        },
                        {
                            "id_etapa_proposta": 2,
                            "cd_etapa": "01.02",
                            "nm_etapa": "Meses relativos",
                            "dt_inicio": None,
                            "dt_fim": None,
                            "nr_inicio": 2,
                            "nr_fim": 12,
                        },
                        {
                            "id_etapa_proposta": 3,
                            "cd_etapa": "01.03",
                            "nm_etapa": "Só o início",
                            "dt_inicio": "2025-07-22",
                            "dt_fim": None,
                        },
                    ],
                },
            )
        ]
    )
    assert [(e.descricao, e.inicio, e.fim) for e in meta.etapas] == [
        ("Com datas", date(2025, 7, 22), date(2026, 7, 22)),
        ("Meses relativos", None, None),
        ("Só o início", None, None),
    ]
    assert (meta.inicio, meta.fim) == (None, None)


@pytest.mark.spec("TGV-MET-023")
def test_ordem_pelo_numero_da_fonte():
    etapas = [
        EtapaNormalizada(chave="30", numero="10"),
        EtapaNormalizada(chave="20", numero="2"),
        EtapaNormalizada(chave="11", numero="A1.1"),
        EtapaNormalizada(chave="9", numero="2"),
        EtapaNormalizada(chave="12", numero=""),
    ]
    assert [(e.numero, e.chave) for e in OrdemDoNumero.ordenar(etapas)] == [
        ("2", "9"),
        ("2", "20"),
        ("10", "30"),
        ("", "12"),
        ("A1.1", "11"),
    ]


@pytest.mark.spec("TGV-MET-024")
def test_metas_fora_do_historico(coletar, plano):
    proposta, (meta,), _ = plano.criar()
    coletar()
    meta["desc_meta"] = "Meta com descrição nova"
    meta["data_fim_meta"] = "2025-06-30"
    coletar()

    transferencia = Coleta.transferencia(PROPOSTAS, proposta["id_proposta"])
    assert not MudancaDaTransferencia.objects.filter(transferencia=transferencia)
    assert transferencia.metas.get().descricao == "Meta com descrição nova"
    historico = RegistroDeNormalizadores.padrao().fontes_do_historico()
    assert not {METAS, ETAPAS, "parcerias/meta-proposta"} & set(historico)
    assert "discricionarias/instrumento" in historico


@pytest.mark.spec("TGV-MET-025")
def test_normalizador_na_versao_4():
    # a versão 4 foi a das metas; o lote de emendas a levou à 5
    assert RegistroDeNormalizadores.VERSAO >= 4


# Telas


class Dossie:
    """Lê o dossiê de uma transferência pelo JSON do v8."""

    def __init__(self, navegador):
        self.navegador = navegador

    def json(self, transferencia):
        return self.navegador.json(
            f"/v8/transferegov/transferencias/{transferencia.pk}/"
        )

    def pagina(self, transferencia):
        return self.navegador.do_superusuario(
            f"/transferencias-federais/{transferencia.pk}"
        )


@pytest.fixture
def dossie(navegador):
    return Dossie(navegador)


@pytest.mark.spec("TGV-MET-040")
def test_dossie_com_a_tabela_de_metas_e_etapas(coletar, plano, dossie, hoje):
    proposta, _, _ = plano.criar(metas=2, etapas=1)
    (sem_meta,) = plano.cenario.propostas(JATAI, sit_proposta_grupo="Aprovadas")
    coletar()
    transferencia = Coleta.transferencia(PROPOSTAS, proposta["id_proposta"])

    dados = dossie.json(transferencia)

    assert [m["numero"] for m in dados["metas"]] == ["1", "2"]
    assert dados["metas"][0]["etapas"] == [
        {
            "numero": "1",
            "descricao": "Etapa número 1",
            "inicio": "2024-02-01",
            "fim": "2024-06-30",
            "valor": dados["metas"][0]["etapas"][0]["valor"],
        }
    ]
    html = dossie.pagina(transferencia).content.decode()
    assert 'data-tgv="metas"' in html
    assert html.count('data-tgv="meta"') == 2 and html.count('data-tgv="etapa"') == 2
    outro = Coleta.transferencia(PROPOSTAS, sem_meta["id_proposta"])
    assert dossie.json(outro)["metas"] == []
    assert 'data-tgv="metas"' not in dossie.pagina(outro).content.decode()


@pytest.mark.spec("TGV-MET-041", "TGV-MET-042")
def test_cronograma_no_gantt_do_dossie(coletar, plano, cenario, dossie, hoje):
    proposta, (meta,), (etapa,) = plano.criar()
    # uma etapa sem período fica fora do Gantt
    cenario.detalhes(
        ETAPAS, [meta], nr_etapa=2, data_inicio_etapa=None, data_fim_etapa=None
    )
    coletar()
    transferencia = Coleta.transferencia(PROPOSTAS, proposta["id_proposta"])

    dados = dossie.json(transferencia)

    linhas = dados["cronograma"]
    assert [(l["rotulo"], l["nivel"]) for l in linhas] == [
        ("Meta 1", 1),
        ("Etapa 1", 2),
    ]
    assert linhas[0]["inicio"] == "2024-01-01" and linhas[0]["fim"] == "2024-12-31"
    assert linhas[1]["subrotulo"] == "Etapa número 1"
    assert linhas[1]["marcos"] == [] and linhas[1]["fim_estimado"] is False
    assert len(dados["metas"][0]["etapas"]) == 2


# Segurança


@pytest.mark.spec("TGV-MET-060")
def test_metas_seguem_o_servico_dos_registros(django_user_model):
    super_ = django_user_model.objects.create_superuser("su-met@exemplo.invalid", "x")
    comum = django_user_model.objects.create_user("comum-met@exemplo.invalid", "x")
    for model in (MetaDaTransferencia, EtapaDaTransferencia):
        assert isinstance(model.service, ServicoDeRegistroDoTransferegov)
        for acao in ("create", "update", "delete"):
            assert not model.service.pode(super_, acao)
        assert model.service.pode(super_, "list")
        assert not model.service.pode(comum, "list")


@pytest.mark.spec("TGV-MET-061")
def test_meta_e_etapa_sem_endereco_nem_pessoa_e_respostas_ficticias():
    for model in (MetaDaTransferencia, EtapaDaTransferencia):
        campos = {campo.name for campo in model._meta.get_fields()}
        assert not {c for c in campos if "endereco" in c or "cep" in c or "nome" in c}
    for identificador, campos in (
        (METAS, ("endereco_meta",)),
        (ETAPAS, ("endereco_etapa",)),
    ):
        for registro in Respostas.carregar(identificador)["data"]:
            for campo in campos:
                assert registro[campo] in (None, "", "Rua Fictícia, 1")
    for registro in Respostas.carregar("especiais/executores-especiais")["data"]:
        assert registro["numero_conta_executor"] in (None, "", "000000")


@pytest.mark.spec("TGV-MET-062")
def test_descricao_da_meta_e_escapada_no_dossie(coletar, plano, dossie, hoje):
    proposta, _, _ = plano.criar(desc_meta="<script>alert(1)</script>")
    coletar()

    html = dossie.pagina(Coleta.transferencia(PROPOSTAS, proposta["id_proposta"]))
    texto = html.content.decode()

    assert "<script>alert(1)</script>" not in texto
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in texto


@pytest.mark.spec("TGV-MET-063")
def test_dossie_le_metas_em_consultas_fixas(coletar, plano, dossie, hoje):
    pequena, _, _ = plano.criar(metas=1, etapas=1)
    grande, _, _ = plano.criar(metas=4, etapas=3)
    coletar()
    contagens = []
    for proposta in (pequena, grande):
        transferencia = Coleta.transferencia(PROPOSTAS, proposta["id_proposta"])
        with CaptureQueriesContext(connection) as consultas:
            dossie.json(transferencia)
        contagens.append(len(consultas))
    assert contagens[0] == contagens[1]
