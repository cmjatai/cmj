from django.contrib.auth import get_user_model

from cmj import loa
from cmj.agenda import models as agenda_models
from cmj.arq import models as arq_models
from cmj.cerimonial import models as cerimonial_models
from cmj.cms import models as cms_models
from cmj.core import models as core_models
from cmj.diarios import models as diarios_models
from cmj.draft import models as draft_models
from cmj.globalrules import (
    GROUP_ADMIN,
    GROUP_AGENDA_WORKSPACE,
    GROUP_ANONYMOUS,
    GROUP_ARQ_OPERADOR,
    GROUP_CMS_ACERVO,
    GROUP_CMS_ESTRUTURA,
    GROUP_DIARIOS_OPERADOR,
    GROUP_DRAFT_OPERADOR,
    GROUP_IA_OPERADOR,
    GROUP_LOA_OPERADOR,
    GROUP_MATERIA_WORKSPACE_VIEWER,
    GROUP_OUVIDORIA_VISUALIZACAO_RESPOSTAS,
    GROUP_PAINELSET_OPERADOR,
    GROUP_SAAP_WORKSPACE_MANAGERS,
    GROUP_SAAP_WORKSPACE_OPER_CONTATOS,
    GROUP_SAAP_WORKSPACE_OPER_GRUPO_CONTATOS,
    GROUP_SAAP_WORKSPACE_OPER_PROCESSOS,
    GROUP_SAAP_WORKSPACE_OPER_RECEPCAO,
    GROUP_SIGAD_VIEW_STATUS_RESTRITOS,
    GROUP_SOCIAL_USERS,
    GROUP_V8_TESTADORES,
    GROUP_ZONEAMENTO_GESTAO,
    RP_ADD,
    RP_CHANGE,
    RP_DELETE,
    RP_DETAIL,
    RP_LIST,
    ativar_portal_v8,
    menu_administracao,
    menu_agenda,
    menu_contatos,
    menu_dados_auxiliares,
    menu_grupocontatos,
    menu_impresso_enderecamento,
    menu_processos,
    menu_recepcao,
    menu_relatorios,
    menu_tabelas_auxiliares,
)
from cmj.loa import models as loa_models
from cmj.ouvidoria import models as ouvidoria_models
from cmj.painelset import models as painelset_models
from cmj.search import models as search_models
from cmj.sigad import models as sigad_models
from cmj.transferegov import models as transferegov_models
from cmj.zoneamento import models as zoneamento_models
from sapl.parlamentares import models as parlamentares_models
from sapl.rules import SAPL_GROUP_GERAL
from sapl.rules.map_rules import __base__

__base__ = [RP_LIST, RP_DETAIL, RP_ADD, RP_CHANGE, RP_DELETE]
__listdetailchange__ = [RP_LIST, RP_DETAIL, RP_CHANGE]

__perms_publicas__ = {RP_LIST, RP_DETAIL}


rules_group_social_users = {
    "group": GROUP_SOCIAL_USERS,
    "rules": [
        (cerimonial_models.Perfil, __base__, set()),
        (cerimonial_models.EnderecoPerfil, __base__, set()),
        (cerimonial_models.EmailPerfil, __base__, set()),
        (cerimonial_models.TelefonePerfil, __base__, set()),
        (cerimonial_models.LocalTrabalhoPerfil, __base__, set()),
        (cerimonial_models.DependentePerfil, __base__, set()),
    ],
}

rules_group_admin = {
    "group": GROUP_ADMIN,
    "rules": [
        (
            get_user_model(),
            __base__
            + [
                menu_impresso_enderecamento,
                menu_tabelas_auxiliares,
                menu_administracao,
            ],
            set(),
        ),
        (core_models.Municipio, __base__, set()),
        (core_models.AreaTrabalho, __base__, set()),
        (core_models.OperadorAreaTrabalho, __base__, set()),
        (core_models.Cep, __base__, set()),
        (core_models.RegiaoMunicipal, __base__, set()),
        (core_models.Bairro, __base__, set()),
        (core_models.TipoLogradouro, __base__, set()),
        (core_models.Distrito, __base__, set()),
        (core_models.Logradouro, __base__, set()),
        (core_models.Trecho, __base__, set()),
        (core_models.ImpressoEnderecamento, __base__, set()),
        (cerimonial_models.TipoTelefone, __base__, set()),
        (cerimonial_models.TipoEndereco, __base__, set()),
        (cerimonial_models.TipoEmail, __base__, set()),
        (cerimonial_models.Parentesco, __base__, set()),
        (cerimonial_models.EstadoCivil, __base__, set()),
        (cerimonial_models.PronomeTratamento, __base__, set()),
        (cerimonial_models.TipoAutoridade, __base__, set()),
        (cerimonial_models.TipoLocalTrabalho, __base__, set()),
        (cerimonial_models.NivelInstrucao, __base__, set()),
        (cerimonial_models.OperadoraTelefonia, __base__, set()),
        (cerimonial_models.StatusProcesso, __base__, set()),
        (cerimonial_models.ClassificacaoProcesso, __base__, set()),
        (cerimonial_models.TopicoProcesso, __base__, set()),
    ],
}


rules_saap_group_workspace_managers = {
    "group": GROUP_SAAP_WORKSPACE_MANAGERS,
    "rules": [],
}


rules_saap_group_workspace_oper_contatos = {
    "group": GROUP_SAAP_WORKSPACE_OPER_CONTATOS,
    "rules": [
        (
            get_user_model(),
            [menu_contatos, menu_dados_auxiliares, menu_relatorios],
            set(),
        ),
        (core_models.Trecho, [RP_LIST, RP_DETAIL], set()),
        (cerimonial_models.OperadoraTelefonia, [RP_LIST, RP_DETAIL], set()),
        (cerimonial_models.NivelInstrucao, [RP_LIST, RP_DETAIL], set()),
        (cerimonial_models.EstadoCivil, [RP_LIST, RP_DETAIL], set()),
        (parlamentares_models.Partido, [RP_LIST, RP_DETAIL], set()),
        (
            cerimonial_models.Contato,
            __base__
            + [
                "print_impressoenderecamento",
                "print_rel_contato_agrupado_por_processo",
                "print_rel_contato_agrupado_por_grupo",
            ],
            set(),
        ),
        (cerimonial_models.Endereco, __base__, set()),
        (cerimonial_models.Email, __base__, set()),
        (cerimonial_models.Telefone, __base__, set()),
        (cerimonial_models.LocalTrabalho, __base__, set()),
        (cerimonial_models.Dependente, __base__, set()),
        (cerimonial_models.FiliacaoPartidaria, __base__, set()),
    ],
}


rules_saap_group_workspace_oper_grupo_contatos = {
    "group": GROUP_SAAP_WORKSPACE_OPER_GRUPO_CONTATOS,
    "rules": [
        (
            get_user_model(),
            [
                menu_contatos,
                menu_grupocontatos,
            ],
            set(),
        ),
        (cerimonial_models.GrupoDeContatos, __base__, set()),
        (
            cerimonial_models.Contato,
            [
                RP_LIST,
                RP_DETAIL,
            ],
            set(),
        ),
    ],
}

rules_saap_group_workspace_oper_recepcao = {
    "group": GROUP_SAAP_WORKSPACE_OPER_RECEPCAO,
    "rules": [
        (
            get_user_model(),
            [
                menu_recepcao,
            ],
            set(),
        ),
        (
            cerimonial_models.Visita,
            [
                RP_LIST,
                RP_DETAIL,
                RP_ADD,
            ],
            set(),
        ),
        (
            cerimonial_models.Visitante,
            [
                RP_LIST,
                RP_DETAIL,
                RP_ADD,
                RP_CHANGE,
            ],
            set(),
        ),
    ],
}

rules_saap_group_workspace_oper_processos = {
    "group": GROUP_SAAP_WORKSPACE_OPER_PROCESSOS,
    "rules": [
        (
            get_user_model(),
            [menu_processos, menu_dados_auxiliares, menu_relatorios],
            set(),
        ),
        (cerimonial_models.AssuntoProcesso, __base__, set()),
        (cerimonial_models.AnexoProcesso, __base__, set()),
        (cerimonial_models.Processo, __base__, set()),
        (cerimonial_models.ProcessoContato, __base__, set()),
    ],
}

rules_materia_group_workspace = {"group": GROUP_MATERIA_WORKSPACE_VIEWER, "rules": []}


rules_agenda_group_workspace = {
    "group": GROUP_AGENDA_WORKSPACE,
    "rules": [
        (get_user_model(), [menu_dados_auxiliares, menu_agenda], set()),
        (agenda_models.Evento, __base__, set()),
    ],
}


rules_diarios_group_operador = {
    "group": GROUP_DIARIOS_OPERADOR,
    "rules": [
        (diarios_models.DiarioOficial, __base__, __perms_publicas__),
        (diarios_models.VinculoDocDiarioOficial, __base__, __perms_publicas__),
    ],
}

rules_loa_group_operador = {
    "group": GROUP_LOA_OPERADOR,
    "rules": [
        (loa_models.Loa, __base__, set(__perms_publicas__)),
        (loa_models.LoaParlamentar, __base__, __perms_publicas__),
        (
            loa_models.EmendaLoa,
            __base__ + ["emendaloa_full_editor"],
            __perms_publicas__,
        ),
        (loa_models.EmendaLoaParlamentar, __base__, __perms_publicas__),
        (loa_models.OficioAjusteLoa, __base__, __perms_publicas__),
        (loa_models.RegistroAjusteLoa, __base__, __perms_publicas__),
        (loa_models.Entidade, __base__, __perms_publicas__),
        (loa_models.DespesaConsulta, __base__, __perms_publicas__),
        (loa_models.Empenho, __base__, __perms_publicas__),
        (loa_models.EmpenhoEmendaAjuste, __base__, __perms_publicas__),
        (loa_models.Orgao, __base__, __perms_publicas__),
        (loa_models.UnidadeOrcamentaria, __base__, __perms_publicas__),
        (loa_models.Funcao, __base__, __perms_publicas__),
        (loa_models.SubFuncao, __base__, __perms_publicas__),
        (loa_models.Programa, __base__, __perms_publicas__),
        (loa_models.Acao, __base__, __perms_publicas__),
        (loa_models.Natureza, __base__, __perms_publicas__),
        (
            loa_models.EmendaLoaRegistroContabil,
            __base__ + ["emendaloa_full_editor"],
            __perms_publicas__,
        ),
        (
            loa_models.Agrupamento,
            __base__ + ["emendaloa_full_editor"],
            __perms_publicas__,
        ),
        (
            loa_models.AgrupamentoEmendaLoa,
            __base__ + ["emendaloa_full_editor"],
            __perms_publicas__,
        ),
        (
            loa_models.AgrupamentoRegistroContabil,
            __base__ + ["emendaloa_full_editor"],
            __perms_publicas__,
        ),
        (loa_models.PrestacaoContaLoa, __base__, __perms_publicas__),
        (loa_models.ArquivoPrestacaoContaLoa, __base__, __perms_publicas__),
        (loa_models.PrestacaoContaRegistro, __base__, __perms_publicas__),
        (loa_models.ArquivoPrestacaoContaRegistro, __base__, __perms_publicas__),
    ],
}

rules_draft_group_operador = {
    "group": GROUP_DRAFT_OPERADOR,
    "rules": [
        (draft_models.Draft, __base__, set()),
        (draft_models.DraftMidia, __base__, set()),
    ],
}

rules_ia_group_operador = {
    "group": GROUP_IA_OPERADOR,
    "rules": [
        (search_models.ChatSession, __base__ + ["can_use_chat_module"], set()),
        (search_models.ChatMessage, __base__ + ["can_use_chat_module"], set()),
        # (search_models.Embedding, __base__, set()),
    ],
}


rules_arq_group_operador = {
    "group": GROUP_ARQ_OPERADOR,
    "rules": [
        (
            draft_models.Draft,
            __base__
            + [
                "view_draft",
            ],
            set(),
        ),
        (
            draft_models.DraftMidia,
            __base__
            + [
                "view_draftmidia",
            ],
            set(),
        ),
        (
            arq_models.ArqClasse,
            __base__
            + [
                "view_arqclasse",
            ],
            set(),
        ),
        (
            arq_models.ArqDoc,
            __base__
            + [
                "view_arqdoc",
            ],
            set(),
        ),
    ],
}

rules_painelset_group_operador = {
    "group": GROUP_PAINELSET_OPERADOR,
    "rules": [
        (painelset_models.Cronometro, __base__, __perms_publicas__),
        (painelset_models.Individuo, __base__, __perms_publicas__),
        (painelset_models.Evento, __base__, __perms_publicas__),
        (painelset_models.Painel, __base__, __perms_publicas__),
        (painelset_models.Widget, __base__, __perms_publicas__),
        (painelset_models.VisaoDePainel, __base__, __perms_publicas__),
    ],
}


"""
rules_group_geral = {
    'group': SAPL_GROUP_GERAL,
    'rules': [
        (TipoDeDiario, __base__)
    ]
}
"""
# não possui efeito e é usada nos testes que verificam se todos os models estão
# neste arquivo rules.py
rules_group_anonymous = {"group": GROUP_ANONYMOUS, "rules": []}

rules_sigad_view_status_restritos = {
    "group": GROUP_SIGAD_VIEW_STATUS_RESTRITOS,
    "rules": [
        (get_user_model(), ["menu_dados_auxiliares"], set()),
        (sigad_models.Midia, [RP_DETAIL], set()),
        (
            sigad_models.Classe,
            [
                "view_pathclasse",
                "view_subclasse",
            ],
            set(),
        ),
        (sigad_models.Documento, ["view_docume" "nto_show"], set()),
        # cms: a leitura de conteúdo restrito vale nas telas; nenhuma permissão de
        # model vai para grupo, e nenhum model do cms é público na API
        # (docs/specs/cms/api-acesso.md)
        (cms_models.Pagina, ["ler_conteudo_restrito"], set()),
    ],
}

# cms: quem mantém as trilhas de rota e lê os registros de estrutura. O grupo nasce
# vazio, e nenhum model do cms é público na API (docs/specs/cms/trilhas.md, CMS-TRI-042)
rules_cms_estrutura = {
    "group": GROUP_CMS_ESTRUTURA,
    "rules": [
        (get_user_model(), ["menu_administracao"], set()),
        (cms_models.TrilhaDeRota, __base__, set()),
        (cms_models.Navegacao, [RP_LIST, RP_DETAIL], set()),
        (cms_models.ItemDeNavegacao, [RP_LIST, RP_DETAIL], set()),
        (cms_models.Atalho, [RP_LIST, RP_DETAIL], set()),
        # docs/specs/cms/capa-destaques.md, CMS-CAP-041
        (cms_models.Destaque, [RP_LIST, RP_DETAIL], set()),
        (cms_models.ItemDeDestaque, [RP_LIST, RP_DETAIL], set()),
        (cms_models.RegraDeAcesso, [RP_LIST, RP_DETAIL], set()),
        (cms_models.ExecucaoDoMigrador, [RP_LIST, RP_DETAIL], set()),
        (cms_models.Divergencia, [RP_LIST, RP_DETAIL], set()),
    ],
}

# cms: quem consulta o acervo de imagens. O grupo nasce vazio e só tem leitura; a
# leitura de conteúdo restrito fica no grupo dela (docs/specs/cms/acervo.md, CMS-ACV-010)
rules_cms_acervo = {
    "group": GROUP_CMS_ACERVO,
    "rules": [
        (cms_models.Album, [RP_LIST, RP_DETAIL], set()),
        (cms_models.Midia, [RP_LIST, RP_DETAIL], set()),
    ],
}

# v8: quem liga o novo portal no próprio navegador, como o superusuário. O grupo nasce
# vazio (docs/specs/v8/portal.md, V8-PORTAL-014) e também lê as telas das transferências
# federais, menos a página das coletas (docs/specs/transferegov/telas.md, TGV-TEL-002)
rules_v8_testadores = {
    "group": GROUP_V8_TESTADORES,
    "rules": [
        (get_user_model(), [ativar_portal_v8], set()),
        (transferegov_models.Transferencia, [RP_LIST, RP_DETAIL], set()),
        # o zoneamento (docs/specs/zoneamento/dados.md, ZON-DAD-080)
        (zoneamento_models.TipoDeZona, [RP_LIST, RP_DETAIL], set()),
        (zoneamento_models.Zona, [RP_LIST, RP_DETAIL], set()),
        (zoneamento_models.DesenhoDaZona, [RP_LIST, RP_DETAIL], set()),
    ],
}

# zoneamento: quem envia o desenho da Prefeitura, decide as mudanças e publica. O grupo nasce
# vazio e basta sozinho: liga o v8, abre a Administração e lê o mapa
# (docs/specs/zoneamento/atualizacao.md, ZON-ATU-080)
rules_zoneamento_gestao = {
    "group": GROUP_ZONEAMENTO_GESTAO,
    "rules": [
        (get_user_model(), [ativar_portal_v8, menu_administracao], set()),
        (
            zoneamento_models.TipoDeZona,
            [RP_LIST, RP_DETAIL, RP_ADD, RP_CHANGE, RP_DELETE],
            set(),
        ),
        (
            zoneamento_models.Zona,
            [RP_LIST, RP_DETAIL, RP_ADD, RP_CHANGE, RP_DELETE],
            set(),
        ),
        # alterar o desenho é conferi-lo (ZON-ATU-089)
        (zoneamento_models.DesenhoDaZona, [RP_LIST, RP_DETAIL, RP_CHANGE], set()),
        (
            zoneamento_models.ArquivoDeZoneamento,
            [RP_LIST, RP_DETAIL, RP_ADD, RP_CHANGE],
            set(),
        ),
        (
            zoneamento_models.MudancaDoArquivo,
            [RP_LIST, RP_DETAIL, RP_CHANGE],
            set(),
        ),
        (
            zoneamento_models.PublicacaoDoZoneamento,
            [RP_LIST, RP_DETAIL, RP_ADD],
            set(),
        ),
        (zoneamento_models.TrocaDeDesenho, [RP_LIST, RP_DETAIL], set()),
    ],
}

rules_ouvidoria_visualizacao_respostas = {
    "group": GROUP_OUVIDORIA_VISUALIZACAO_RESPOSTAS,
    "rules": [
        (ouvidoria_models.Solicitacao, [RP_LIST, RP_DETAIL], set()),
        (core_models.Notificacao, ["popup_notificacao"], set()),
        (ouvidoria_models.MensagemSolicitacao, [RP_DETAIL], set()),
    ],
}


rules_patterns = [
    rules_group_admin,
    rules_group_social_users,
    rules_group_anonymous,
    rules_saap_group_workspace_managers,
    rules_saap_group_workspace_oper_contatos,
    rules_saap_group_workspace_oper_grupo_contatos,
    rules_saap_group_workspace_oper_recepcao,
    rules_saap_group_workspace_oper_processos,
    rules_agenda_group_workspace,
    rules_materia_group_workspace,
    rules_diarios_group_operador,
    rules_draft_group_operador,
    rules_arq_group_operador,
    rules_loa_group_operador,
    rules_sigad_view_status_restritos,
    rules_cms_estrutura,
    rules_cms_acervo,
    rules_v8_testadores,
    rules_zoneamento_gestao,
    rules_ouvidoria_visualizacao_respostas,
    rules_painelset_group_operador,
    rules_ia_group_operador,
    # rules_group_geral
]


rules_patterns_public = {}


def _get_registration_key(model):
    return "%s:%s" % (model._meta.app_label, model._meta.model_name)


for rules_group in rules_patterns:
    # print(rules_group['group'])
    for rules in rules_group["rules"]:
        # print(rules)
        key = _get_registration_key(rules[0])
        if key not in rules_patterns_public:
            rules_patterns_public[key] = set()

        r = set(
            map(
                lambda x, m=rules[0]: "{}{}{}".format(
                    m._meta.app_label, x, m._meta.model_name
                ),
                rules[2],
            )
        )
        rules_patterns_public[key] = rules_patterns_public[key] | r
