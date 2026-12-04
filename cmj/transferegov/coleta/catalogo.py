"""Catálogo das fontes do Transferegov (docs/specs/transferegov/coleta.md, TGV-COL-020,
022, 030 e 033).

Cada fonte é declarada uma vez: módulo, caminho, chave, campos descartados, fonte-pai e a
estratégia de alcance, que diz os filtros permitidos. Um lote novo de fontes só acrescenta
entradas aqui (docs/specs/transferegov/roteiro.md, TGV-ROT-012). O primeiro lote de detalhe
é o instrumento (docs/specs/transferegov/instrumento.md, TGV-INS-001); o segundo, as metas e
as etapas (docs/specs/transferegov/metas.md, TGV-MET-001); o terceiro, as emendas e os
apoiadores (docs/specs/transferegov/emendas.md, TGV-EME-001); o quarto, as justificativas e
os pareceres (docs/specs/transferegov/justificativas.md, TGV-JUS-001); o quinto, os programas,
como fontes de referência (docs/specs/transferegov/programas.md, TGV-PRO-001); o sexto, a
execução financeira (docs/specs/transferegov/execucao-financeira.md, TGV-FIN-001). O lote por vírgula é declarado
fonte a fonte, só onde a sondagem confirmou que o filtro aceita lista (TGV-EME-002). A parte
6 acrescenta os programas abertos, por UF e pela lista do fundo a fundo
(docs/specs/transferegov/programas-abertos.md, TGV-PAB-003).
"""

from dataclasses import dataclass

from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from cmj.transferegov.coleta.alcance import (
    AlcanceFixo,
    AlcancePorBeneficiario,
    AlcancePorCodigoIbge,
    AlcancePorNomeConferidoPeloIbge,
    AlcancePorPai,
    AlcancePorPaiEmLote,
    AlcancePorUf,
    AlcancePorUnidades,
)


class Modulo(models.TextChoices):
    """Os cinco módulos da API, na ordem em que a execução os lê."""

    DISCRICIONARIAS = "discricionarias", _("Discricionárias e legais")
    PARCERIAS = "parcerias", _("Parcerias")
    FUNDO_A_FUNDO = "fundoafundo", _("Fundo a fundo")
    ESPECIAIS = "especiais", _("Especiais")
    TED = "ted", _("TED")


@dataclass(frozen=True)
class Fonte:
    """Value Object: um endpoint de um módulo e como ele é coletado."""

    modulo: str
    caminho: str
    chave: str
    alcance: object
    descartados: tuple = ()
    pai: str = None
    # campos de texto livre com a máscara de dado pessoal (TGV-JUS-003)
    mascarados: tuple = ()
    # fonte de referência: serve a muitos registros principais e não se liga a um
    # (docs/specs/transferegov/programas.md, TGV-PRO-002)
    referencia: bool = False
    # nome da fonte quando o caminho da API já serve a outra fonte do catálogo, com outro
    # recorte (docs/specs/transferegov/programas-abertos.md, TGV-PAB-003)
    nome: str = None
    # a mesma consulta, feita por um município, serve aos outros na mesma execução
    # (TGV-PAB-003)
    compartilhada: bool = False

    PARAMETROS_DE_PAGINA = frozenset({"pagina", "tamanho_da_pagina"})
    SEPARADOR_DA_CHAVE = "|"

    @property
    def identificador(self):
        return f"{self.modulo}/{self.nome or self.caminho}"

    @property
    def endereco(self):
        """O caminho da API, que o cliente chama."""
        return f"{self.modulo}/{self.caminho}"

    @property
    def campos_da_chave(self):
        """Os campos da chave: um, ou vários, juntados pelo separador (TGV-PAB-003)."""
        return self.chave if isinstance(self.chave, tuple) else (self.chave,)

    @property
    def filtros(self):
        return self.alcance.filtros()

    @property
    def em_lote(self):
        return self.alcance.em_lote

    def nao_permitidos(self, parametros):
        """Os parâmetros que o catálogo não permite para a fonte (TGV-COL-022)."""
        return sorted(set(parametros) - self.filtros - self.PARAMETROS_DE_PAGINA)

    def __str__(self):
        return self.identificador


class CatalogoDeFontes:
    """Registry: as fontes coletadas, com a fonte-pai antes da que depende dela."""

    # campos de contato do proponente, descartados na captura (TGV-COL-033)
    CONTATO_DO_PROPONENTE = (
        "email_proponente",
        "telefone_proponente",
        "fax_proponente",
    )

    # contagens de dias que a fonte refaz a cada carga e nomes de pessoas do instrumento
    # (docs/specs/transferegov/instrumento.md, TGV-INS-005)
    DESCARTADOS_DO_INSTRUMENTO = (
        "dia_expirar",
        "dia_pc_atrasado",
        "nm_resp_ex_proponente",
        "nm_resp_concedente",
        "responsavel_analise_tecnica",
    )

    # endereço e CEP da obra, nas metas e etapas das discricionárias, e dados bancários do
    # executor das especiais (docs/specs/transferegov/metas.md, TGV-MET-002, D4)
    LOCAL_DA_META = ("endereco_meta", "cep_meta")
    LOCAL_DA_ETAPA = ("endereco_etapa", "cep_etapa")
    BANCO_DO_EXECUTOR = (
        "codigo_banco_executor",
        "nome_banco_executor",
        "numero_agencia_executor",
        "numero_dv_agencia_executor",
        "nome_agencia_executor",
        "numero_conta_executor",
        "numero_dv_conta_executor",
        "codigo_situacao_dado_bancario_executor",
        "descricao_situacao_dado_bancario_executor",
    )

    # o id mascarado do apoiador (docs/specs/transferegov/emendas.md, TGV-EME-004)
    APOIADOR_MASCARADO = ("id_apoiador_mascarado",)

    # textos livres com a máscara de dado pessoal e o atestado de capacidade técnica,
    # descartado (docs/specs/transferegov/justificativas.md, TGV-JUS-002 e 003)
    CAPACIDADE_TECNICA = ("capacidade_tecnica",)
    TEXTOS_DA_JUSTIFICATIVA = (
        "justificativa",
        "caracterizacao_interesses_reci",
        "publico_alvo",
        "problema_a_ser_resolvido",
        "resultados_esperados",
        "relacao_proposta_objetivos_pro",
    )
    TEXTOS_DA_PROPOSTA_DE_PARCERIA = (
        "ds_problema_proposta",
        "ds_publico_alvo_proposta",
        "ds_resultado_esperado_proposta",
        "ds_relacao_proposta_objetivo_diretrizes",
    )
    TEXTOS_DO_PLANO_DO_FUNDO = ("diagnostico_plano_acao", "objetivos_plano_acao")
    TEXTOS_DO_PLANO_DO_TED = ("tx_justificativa_plano_acao",)
    # textos livres do relatório de gestão do fundo a fundo (TGV-FIN-002)
    TEXTOS_DO_RELATORIO_DE_GESTAO = (
        "resultados_alcancados_metas_relatorio_gestao",
        "descritivo_relatorio_gestao",
        "contrapartida_relatorio_gestao",
    )

    # programas abertos (docs/specs/transferegov/programas-abertos.md, TGV-PAB-003, 004
    # e 061): o recorte das discricionárias, a lista de propostas descartada, os textos
    # livres mascarados e o parlamentar e a emenda do beneficiário, que a tela não mostra
    FILTROS_DOS_PROGRAMAS_ABERTOS = {
        "sit_programa": "DISPONIBILIZADO",
        "natureza_juridica_programa": "Administração Pública Municipal",
    }
    # o filtro de natureza reduz o volume, mas devolve linhas de outras naturezas: a
    # natureza é conferida linha a linha (TGV-PAB-002)
    NATUREZA_DOS_PROGRAMAS_ABERTOS = {
        "natureza_juridica_programa": "Administração Pública Municipal",
    }
    ANOS_DOS_PROGRAMAS_ABERTOS = (-1, 0, 1)
    PROPOSTAS_DO_PROGRAMA = ("programas_propostas",)
    TEXTOS_DO_PROGRAMA_ABERTO = ("descricao", "observacao", "criterios_de_selecao")
    TEXTOS_DO_PROGRAMA_DO_FUNDO = ("objetivo_programa", "descricao_programa")
    EMENDA_DO_BENEFICIARIO = (
        "nome_parlamentar_beneficiario_programa",
        "numero_emenda_beneficiario_programa",
    )

    def __init__(self, fontes):
        self.fontes = tuple(fontes)
        vistas = set()
        for fonte in self.fontes:
            if fonte.identificador in vistas:
                raise ValueError(f"fonte repetida no catálogo: {fonte.identificador}")
            if fonte.pai and f"{fonte.modulo}/{fonte.pai}" not in vistas:
                raise ValueError(
                    f"a fonte-pai de {fonte.identificador} precisa vir antes dela"
                )
            vistas.add(fonte.identificador)

    @classmethod
    def padrao(cls):
        """As fontes principais dos cinco módulos (TGV-COL-030) e as de detalhe, cada
        uma depois da fonte-pai (TGV-INS-001)."""
        ibge_discricionarias = AlcancePorCodigoIbge("cod_munic_ibge", "cod_munic_ibge")
        return cls(
            (
                Fonte(
                    Modulo.DISCRICIONARIAS,
                    "propostas",
                    "id_proposta",
                    ibge_discricionarias,
                    descartados=cls.CONTATO_DO_PROPONENTE,
                ),
                Fonte(
                    Modulo.DISCRICIONARIAS,
                    "propostas-canceladas",
                    "id_proposta",
                    ibge_discricionarias,
                    descartados=cls.CONTATO_DO_PROPONENTE,
                ),
                Fonte(
                    Modulo.DISCRICIONARIAS,
                    "instrumento",
                    "id_instrumento",
                    AlcancePorPaiEmLote("id_proposta", "id_proposta", "id_proposta"),
                    descartados=cls.DESCARTADOS_DO_INSTRUMENTO,
                    pai="propostas",
                ),
                Fonte(
                    Modulo.DISCRICIONARIAS,
                    "meta-crono-fisico",
                    "id_meta",
                    AlcancePorPaiEmLote("id_proposta", "id_proposta", "id_proposta"),
                    descartados=cls.LOCAL_DA_META,
                    pai="propostas",
                ),
                Fonte(
                    Modulo.DISCRICIONARIAS,
                    "etapa-crono-fisico",
                    "id_etapa",
                    AlcancePorPaiEmLote("id_meta", "id_meta", "id_meta"),
                    descartados=cls.LOCAL_DA_ETAPA,
                    pai="meta-crono-fisico",
                ),
                Fonte(
                    Modulo.DISCRICIONARIAS,
                    "emenda",
                    "id_emenda",
                    AlcancePorPaiEmLote("id_proposta", "id_proposta", "id_proposta"),
                    pai="propostas",
                ),
                Fonte(
                    Modulo.DISCRICIONARIAS,
                    "justificativas-proposta",
                    "id_proposta",
                    AlcancePorPaiEmLote("id_proposta", "id_proposta", "id_proposta"),
                    descartados=cls.CAPACIDADE_TECNICA,
                    pai="propostas",
                    mascarados=cls.TEXTOS_DA_JUSTIFICATIVA,
                ),
                Fonte(
                    Modulo.DISCRICIONARIAS,
                    "todos-programas",
                    ("id_programa", "uf_programa"),
                    AlcancePorUf(
                        "uf_programa",
                        "uf_programa",
                        cls.FILTROS_DOS_PROGRAMAS_ABERTOS,
                        "ano_programa",
                        cls.ANOS_DOS_PROGRAMAS_ABERTOS,
                        timezone.localdate,
                        conferidos=cls.NATUREZA_DOS_PROGRAMAS_ABERTOS,
                    ),
                    descartados=cls.PROPOSTAS_DO_PROGRAMA,
                    mascarados=cls.TEXTOS_DO_PROGRAMA_ABERTO,
                    referencia=True,
                    compartilhada=True,
                ),
                Fonte(
                    Modulo.PARCERIAS,
                    "proposta",
                    "id_proposta",
                    AlcancePorCodigoIbge("cd_ibge_recebedor", "cd_ibge_recebedor"),
                    mascarados=cls.TEXTOS_DA_PROPOSTA_DE_PARCERIA,
                ),
                Fonte(
                    Modulo.PARCERIAS,
                    "programa",
                    "id_programa",
                    AlcancePorPaiEmLote("id_programa", "id_programa", "id_programa"),
                    pai="proposta",
                    mascarados=("ds_objetivo",),
                    referencia=True,
                ),
                Fonte(
                    Modulo.PARCERIAS,
                    "parceria",
                    "id_parceria",
                    AlcancePorPaiEmLote("id_proposta", "id_proposta", "id_proposta"),
                    pai="proposta",
                ),
                Fonte(
                    Modulo.PARCERIAS,
                    "empenho-parceria",
                    "id_empenho_parceria",
                    AlcancePorPaiEmLote("id_parceria", "id_parceria", "id_parceria"),
                    pai="parceria",
                ),
                Fonte(
                    Modulo.PARCERIAS,
                    "documento-habil",
                    "id_documento_habil",
                    AlcancePorPaiEmLote("id_parceria", "id_parceria", "id_parceria"),
                    pai="parceria",
                ),
                Fonte(
                    Modulo.PARCERIAS,
                    "meta-proposta",
                    "id_meta_proposta",
                    AlcancePorPaiEmLote("id_proposta", "id_proposta", "id_proposta"),
                    pai="proposta",
                ),
                Fonte(
                    Modulo.PARCERIAS,
                    "distribuicao-recurso-proposta",
                    "id_distribuicao_recurso_proposta",
                    AlcancePorPaiEmLote("id_proposta", "id_proposta", "id_proposta"),
                    pai="proposta",
                ),
                Fonte(
                    Modulo.PARCERIAS,
                    "indicacao-beneficiario-emenda-parlamentar",
                    "id_indicacao_beneficiario_emenda_parlamentar",
                    # ligada à distribuição pelo id do beneficiário da emenda, que não é a
                    # chave dela (TGV-EME-003)
                    AlcancePorPaiEmLote(
                        "id_beneficiario_emenda_parlamentar",
                        "id_beneficiario_emenda_parlamentar",
                        "id_beneficiario_emenda_parlamentar",
                    ),
                    descartados=cls.APOIADOR_MASCARADO,
                    pai="distribuicao-recurso-proposta",
                ),
                Fonte(
                    Modulo.PARCERIAS,
                    "analise-proposta",
                    "id_analise_proposta",
                    AlcancePorPaiEmLote("id_proposta", "id_proposta", "id_proposta"),
                    pai="proposta",
                    mascarados=("ds_parecer",),
                ),
                Fonte(
                    Modulo.FUNDO_A_FUNDO,
                    "planos-acao",
                    "id_plano_acao",
                    AlcancePorNomeConferidoPeloIbge(
                        "nome_municipio_ente_recebedor_plano_acao",
                        "codigo_ibge_municipio_ente_recebedor_plano_acao",
                    ),
                    mascarados=cls.TEXTOS_DO_PLANO_DO_FUNDO,
                ),
                Fonte(
                    Modulo.FUNDO_A_FUNDO,
                    "programas",
                    "id_programa",
                    AlcancePorPaiEmLote("id_programa", "id_programa", "id_programa"),
                    pai="planos-acao",
                    mascarados=("objetivo_programa",),
                    referencia=True,
                ),
                Fonte(
                    Modulo.FUNDO_A_FUNDO,
                    "termos-adesao",
                    "id_termo_adesao",
                    AlcancePorPaiEmLote(
                        "id_plano_acao", "id_plano_acao", "id_plano_acao"
                    ),
                    pai="planos-acao",
                ),
                Fonte(
                    Modulo.FUNDO_A_FUNDO,
                    "planos-acao-metas",
                    "id_meta_plano_acao",
                    AlcancePorPaiEmLote(
                        "id_plano_acao", "id_plano_acao", "id_plano_acao"
                    ),
                    pai="planos-acao",
                ),
                Fonte(
                    Modulo.FUNDO_A_FUNDO,
                    "planos-acao-metas-acoes",
                    "id_acao_meta_plano_acao",
                    AlcancePorPaiEmLote(
                        "id_meta_plano_acao", "id_meta_plano_acao", "id_meta_plano_acao"
                    ),
                    pai="planos-acao-metas",
                ),
                Fonte(
                    Modulo.FUNDO_A_FUNDO,
                    "planos-acao-analises",
                    "id_analise_plano_acao",
                    AlcancePorPaiEmLote(
                        "id_plano_acao", "id_plano_acao", "id_plano_acao"
                    ),
                    pai="planos-acao",
                    mascarados=("parecer_analise_plano_acao",),
                ),
                Fonte(
                    Modulo.FUNDO_A_FUNDO,
                    "empenhos",
                    "id_empenho",
                    AlcancePorPaiEmLote(
                        "id_plano_acao", "id_plano_acao", "id_plano_acao"
                    ),
                    pai="planos-acao",
                ),
                Fonte(
                    Modulo.FUNDO_A_FUNDO,
                    "relatorios-gestao",
                    "id_relatorio_gestao",
                    AlcancePorPaiEmLote(
                        "id_plano_acao", "id_plano_acao", "id_plano_acao"
                    ),
                    pai="planos-acao",
                    mascarados=cls.TEXTOS_DO_RELATORIO_DE_GESTAO,
                ),
                Fonte(
                    Modulo.FUNDO_A_FUNDO,
                    "programas",
                    "id_programa",
                    AlcanceFixo({"situacao_programa": "DISPONIBILIZADO"}),
                    mascarados=cls.TEXTOS_DO_PROGRAMA_DO_FUNDO,
                    referencia=True,
                    nome="programas-abertos",
                    compartilhada=True,
                ),
                Fonte(
                    Modulo.FUNDO_A_FUNDO,
                    "programas-beneficiarios",
                    "id_beneficiario_programa",
                    AlcancePorCodigoIbge(
                        "codigo_ibge_municipio_ente_beneficiario_programa",
                        "codigo_ibge_municipio_ente_beneficiario_programa",
                    ),
                    descartados=cls.EMENDA_DO_BENEFICIARIO,
                    referencia=True,
                ),
                Fonte(
                    Modulo.ESPECIAIS,
                    "beneficiarios-especiais",
                    "id_beneficiario",
                    AlcancePorBeneficiario(
                        "uf_beneficiario",
                        "nome_beneficiario",
                        "uf_beneficiario",
                        "nome_beneficiario",
                    ),
                ),
                Fonte(
                    Modulo.ESPECIAIS,
                    "planos-acao-especiais",
                    "id_plano_acao",
                    AlcancePorPai(
                        "id_beneficiario", "id_beneficiario", "id_beneficiario"
                    ),
                    descartados=("email_camara",),
                    pai="beneficiarios-especiais",
                ),
                Fonte(
                    Modulo.ESPECIAIS,
                    "programas-especiais",
                    "id_programa",
                    # o filtro é inteiro no OpenAPI: uma consulta por programa
                    AlcancePorPai("id_programa", "id_programa", "id_programa"),
                    pai="planos-acao-especiais",
                    referencia=True,
                ),
                Fonte(
                    Modulo.ESPECIAIS,
                    "planos-trabalho-especiais",
                    "id_plano_trabalho",
                    # o filtro é inteiro no OpenAPI: uma consulta por plano de ação
                    AlcancePorPai("id_plano_acao", "id_plano_acao", "id_plano_acao"),
                    pai="planos-acao-especiais",
                ),
                Fonte(
                    Modulo.ESPECIAIS,
                    "executores-especiais",
                    "id_executor",
                    AlcancePorPai("id_plano_acao", "id_plano_acao", "id_plano_acao"),
                    descartados=cls.BANCO_DO_EXECUTOR,
                    pai="planos-acao-especiais",
                ),
                Fonte(
                    Modulo.ESPECIAIS,
                    "meta-especiais",
                    "id_meta",
                    AlcancePorPai("id_executor", "id_executor", "id_executor"),
                    pai="executores-especiais",
                ),
                Fonte(
                    Modulo.ESPECIAIS,
                    "planos-trabalho-analises-especiais",
                    "id_plano_trabalho_analise_pt",
                    # o filtro é inteiro no OpenAPI: uma consulta por plano de trabalho
                    AlcancePorPai(
                        "id_plano_trabalho", "id_plano_trabalho", "id_plano_trabalho"
                    ),
                    pai="planos-trabalho-especiais",
                    mascarados=("texto_parecer_analise_pt",),
                ),
                Fonte(
                    Modulo.ESPECIAIS,
                    "empenhos-especiais",
                    "id_empenho",
                    # os filtros são inteiros no OpenAPI: uma consulta por plano de ação
                    AlcancePorPai("id_plano_acao", "id_plano_acao", "id_plano_acao"),
                    pai="planos-acao-especiais",
                ),
                Fonte(
                    Modulo.ESPECIAIS,
                    "relatorios-gestao-novos-especiais",
                    "id_relatorio_gestao_novo",
                    AlcancePorPai("id_plano_acao", "id_plano_acao", "id_plano_acao"),
                    pai="planos-acao-especiais",
                ),
                Fonte(
                    Modulo.TED,
                    "planos-acao",
                    "id_plano_acao",
                    AlcancePorUnidades(
                        "sigla_unidade_descentralizada", "sigla_unidade_descentralizada"
                    ),
                    mascarados=cls.TEXTOS_DO_PLANO_DO_TED,
                ),
                Fonte(
                    Modulo.TED,
                    "programas",
                    "id_programa",
                    AlcancePorPaiEmLote("id_programa", "id_programa", "id_programa"),
                    pai="planos-acao",
                    mascarados=("tx_objetivo_programa",),
                    referencia=True,
                ),
                Fonte(
                    Modulo.TED,
                    "termos-execucao",
                    "id_termo",
                    AlcancePorPaiEmLote(
                        "id_plano_acao", "id_plano_acao", "id_plano_acao"
                    ),
                    pai="planos-acao",
                ),
                Fonte(
                    Modulo.TED,
                    "planos-acao-metas",
                    "id_meta",
                    AlcancePorPaiEmLote(
                        "id_plano_acao", "id_plano_acao", "id_plano_acao"
                    ),
                    pai="planos-acao",
                ),
                Fonte(
                    Modulo.TED,
                    "planos-acao-metas-etapas",
                    "id_etapa",
                    AlcancePorPaiEmLote("id_meta", "id_meta", "id_meta"),
                    pai="planos-acao-metas",
                ),
                Fonte(
                    Modulo.TED,
                    "planos-acao-analises",
                    "id_analise",
                    AlcancePorPaiEmLote(
                        "id_plano_acao", "id_plano_acao", "id_plano_acao"
                    ),
                    pai="planos-acao",
                    mascarados=("tx_justificativa_analise",),
                ),
                Fonte(
                    Modulo.TED,
                    "planos-acao-pareceres",
                    "id_parecer",
                    AlcancePorPaiEmLote(
                        "id_plano_acao", "id_plano_acao", "id_plano_acao"
                    ),
                    pai="planos-acao",
                    mascarados=("tx_parecer",),
                ),
            )
        )

    def __iter__(self):
        return iter(self.fontes)

    def modulos(self):
        """Os módulos que têm fonte, na ordem de ``Modulo``."""
        com_fonte = {fonte.modulo for fonte in self.fontes}
        return tuple(modulo for modulo in Modulo.values if modulo in com_fonte)

    def do_modulo(self, modulo):
        return tuple(fonte for fonte in self.fontes if fonte.modulo == modulo)

    def com_pai(self, modulo):
        """As fontes do módulo que dependem de outra e se ligam a ela, com a fonte-pai de
        cada uma; as de referência ficam de fora (TGV-PRO-002)."""
        return tuple(
            (fonte, self.fonte(f"{modulo}/{fonte.pai}"))
            for fonte in self.do_modulo(modulo)
            if fonte.pai and not fonte.referencia
        )

    def fonte(self, identificador):
        for fonte in self.fontes:
            if fonte.identificador == identificador:
                return fonte
        raise KeyError(identificador)
