"""Árvore do menu da Administração (docs/specs/v8/shell.md, V8-SHELL-006).

As tabelas auxiliares do v2018 são a junção de duas fontes, na ordem da página
``/sistema/``: os grupos do ``_templates/v2018/cmj_sistema.html`` e os de
``_templates/v2018/menu_tabelas_auxiliares.yaml``, que não muda. Os grupos levam o
título de lá sem a palavra "Módulo". Cada tela migrada para o v8 troca aqui a rota
do legado pela nova, como o Trecho, no CRUD gerado.

O grupo LexML do yaml fica de fora: as rotas dele (``sapl.lexml``) não existem,
porque o app não está instalado.
"""

from cmj.v8.services.s_menu_item import ItemMenu

# A mesma permissão que abre a página /sistema/ do v2018.
TABELAS_AUXILIARES = "core.menu_tabelas_auxiliares"

MENU_ADMINISTRACAO = (
    ItemMenu(
        "tabaux-enderecos",
        "Endereços",
        icone="pino",
        permissao=TABELAS_AUXILIARES,
        filhos=(
            ItemMenu(
                "core-trecho", "Trechos de Logradouro", rota="autocrud:core:trecho_list"
            ),
            ItemMenu("core-cep", "CEP's", rota="cmj.core:cep_list"),
            ItemMenu("core-logradouro", "Logradouros", rota="cmj.core:logradouro_list"),
            ItemMenu(
                "core-tipologradouro",
                "Tipos de Logradouros",
                rota="cmj.core:tipologradouro_list",
            ),
            ItemMenu("core-bairro", "Bairros", rota="cmj.core:bairro_list"),
            ItemMenu("core-distrito", "Distritos", rota="cmj.core:distrito_list"),
            ItemMenu(
                "core-regiaomunicipal",
                "Regiões Municipais",
                rota="cmj.core:regiaomunicipal_list",
            ),
        ),
    ),
    ItemMenu(
        "tabaux-cerimonial-contatos",
        "Cerimonial / Contatos",
        icone="contatos",
        permissao=TABELAS_AUXILIARES,
        filhos=(
            ItemMenu(
                "cerimonial-tipotelefone",
                "Tipos de Telefone",
                rota="cmj.cerimonial:tipotelefone_list",
            ),
            ItemMenu(
                "cerimonial-tipoendereco",
                "Tipos de Endereço",
                rota="cmj.cerimonial:tipoendereco_list",
            ),
            ItemMenu(
                "cerimonial-tipoemail",
                "Tipos de Email",
                rota="cmj.cerimonial:tipoemail_list",
            ),
            ItemMenu(
                "cerimonial-parentesco",
                "Parentescos",
                rota="cmj.cerimonial:parentesco_list",
            ),
            ItemMenu(
                "cerimonial-estadocivil",
                "Estados Civis",
                rota="cmj.cerimonial:estadocivil_list",
            ),
            ItemMenu(
                "cerimonial-tipoautoridade",
                "Tipos de Autoridade",
                rota="cmj.cerimonial:tipoautoridade_list",
            ),
            ItemMenu(
                "cerimonial-tipolocaltrabalho",
                "Tipos de Local de Trabalho",
                rota="cmj.cerimonial:tipolocaltrabalho_list",
            ),
            ItemMenu(
                "cerimonial-nivelinstrucao",
                "Níveis de Instrução",
                rota="cmj.cerimonial:nivelinstrucao_list",
            ),
            ItemMenu(
                "cerimonial-operadoratelefonia",
                "Operadoras de Telefonia",
                rota="cmj.cerimonial:operadoratelefonia_list",
            ),
            ItemMenu(
                "cerimonial-pronometratamento",
                "Pronomes de tratamento",
                rota="cmj.cerimonial:pronometratamento_list",
            ),
        ),
    ),
    ItemMenu(
        "tabaux-cerimonial-processos",
        "Cerimonial / Processos",
        icone="pasta",
        permissao=TABELAS_AUXILIARES,
        filhos=(
            ItemMenu(
                "cerimonial-statusprocesso",
                "Status de Processos",
                rota="cmj.cerimonial:statusprocesso_list",
            ),
            ItemMenu(
                "cerimonial-classificacaoprocesso",
                "Classificações de Processos",
                rota="cmj.cerimonial:classificacaoprocesso_list",
            ),
            ItemMenu(
                "cerimonial-topicoprocesso",
                "Tópicos de Processos",
                rota="cmj.cerimonial:topicoprocesso_list",
            ),
        ),
    ),
    ItemMenu(
        "tabaux-diarios-oficiais",
        "Diários Oficiais",
        icone="jornal",
        permissao=TABELAS_AUXILIARES,
        filhos=(
            ItemMenu(
                "diarios-tipodediario",
                "Tipos de Diário",
                rota="cmj.diarios:tipodediario_list",
            ),
        ),
    ),
    ItemMenu(
        "tabaux-configuracoes-gerais",
        "Configurações Gerais",
        icone="engrenagem",
        permissao=TABELAS_AUXILIARES,
        filhos=(
            ItemMenu(
                "base-casalegislativa",
                "Casa Legislativa",
                rota="sapl.base:casalegislativa_list",
            ),
            ItemMenu(
                "base-appconfig",
                "Configurações da Aplicação",
                rota="sapl.base:appconfig_list",
            ),
            ItemMenu("base-autor", "Autor", rota="sapl.base:autor_list"),
            ItemMenu(
                "base-tipoautor", "Tipo de Autor", rota="sapl.base:tipoautor_list"
            ),
        ),
    ),
    ItemMenu(
        "tabaux-parlamentares",
        "Parlamentares",
        icone="pessoas",
        permissao=TABELAS_AUXILIARES,
        filhos=(
            ItemMenu(
                "parlamentares-parlamentar-cadastrar",
                "Cadastrar Parlamentar",
                rota="sapl.parlamentares:parlamentar_create",
            ),
            ItemMenu(
                "parlamentares-parlamentar-adicionar",
                "Adicionar Parlamentar",
                rota="sapl.parlamentares:parlamentar_create",
            ),
            ItemMenu(
                "parlamentares-legislatura",
                "Legislatura",
                rota="sapl.parlamentares:legislatura_list",
            ),
            ItemMenu(
                "parlamentares-tipoafastamento",
                "Tipo de Afastamento",
                rota="sapl.parlamentares:tipoafastamento_list",
            ),
            ItemMenu(
                "parlamentares-tipodependente",
                "Tipo de Dependente",
                rota="sapl.parlamentares:tipodependente_list",
            ),
            ItemMenu(
                "parlamentares-situacaomilitar",
                "Tipo de Situação Militar",
                rota="sapl.parlamentares:situacaomilitar_list",
            ),
            ItemMenu(
                "parlamentares-nivelinstrucao",
                "Nível de Instrução",
                rota="sapl.parlamentares:nivelinstrucao_list",
            ),
            ItemMenu(
                "parlamentares-partido",
                "Partido",
                rota="sapl.parlamentares:partido_list",
            ),
            ItemMenu(
                "parlamentares-coligacao",
                "Coligação",
                rota="sapl.parlamentares:coligacao_list",
            ),
        ),
    ),
    ItemMenu(
        "tabaux-mesa-diretora",
        "Mesa Diretora",
        icone="martelo",
        permissao=TABELAS_AUXILIARES,
        filhos=(
            ItemMenu(
                "parlamentares-sessaolegislativa",
                "Sessão Legislativa",
                rota="sapl.parlamentares:sessaolegislativa_list",
            ),
            ItemMenu(
                "parlamentares-cargomesa",
                "Cargo da Mesa",
                rota="sapl.parlamentares:cargomesa_list",
            ),
        ),
    ),
    ItemMenu(
        "tabaux-comissoes",
        "Comissões",
        icone="grupo",
        permissao=TABELAS_AUXILIARES,
        filhos=(
            ItemMenu(
                "comissoes-cargocomissao",
                "Cargo de Comissão",
                rota="sapl.comissoes:cargocomissao_list",
            ),
            ItemMenu(
                "comissoes-periodo",
                "Período de Composição",
                rota="sapl.comissoes:periodo_list",
            ),
            ItemMenu(
                "comissoes-tipocomissao",
                "Tipo de Comissão",
                rota="sapl.comissoes:tipocomissao_list",
            ),
        ),
    ),
    ItemMenu(
        "tabaux-bancadas-parlamentares",
        "Bancadas Parlamentares",
        icone="bandeira",
        permissao=TABELAS_AUXILIARES,
        filhos=(
            ItemMenu(
                "parlamentares-bancada",
                "Bancadas Parlamentares",
                rota="sapl.parlamentares:bancada_list",
            ),
            ItemMenu(
                "parlamentares-cargobancada",
                "Cargo de Bancada Parlamentar",
                rota="sapl.parlamentares:cargobancada_list",
            ),
            ItemMenu(
                "parlamentares-frente",
                "Frente Parlamentar",
                rota="sapl.parlamentares:frente_list",
            ),
            ItemMenu(
                "parlamentares-bloco",
                "Bloco Parlamentar",
                rota="sapl.parlamentares:bloco_list",
            ),
            ItemMenu(
                "parlamentares-cargobloco",
                "Cargo de Bloco Parlamentar",
                rota="sapl.parlamentares:cargobloco_list",
            ),
        ),
    ),
    ItemMenu(
        "tabaux-proposicoes",
        "Proposições",
        icone="documento-mais",
        permissao=TABELAS_AUXILIARES,
        filhos=(
            ItemMenu(
                "materia-tipoproposicao",
                "Tipo de Proposição",
                rota="sapl.materia:tipoproposicao_list",
            ),
        ),
    ),
    ItemMenu(
        "tabaux-materia-legislativa",
        "Matéria Legislativa",
        icone="documento",
        permissao=TABELAS_AUXILIARES,
        filhos=(
            ItemMenu(
                "materia-tipomaterialegislativa",
                "Tipo de Matéria Legislativa",
                rota="sapl.materia:tipomaterialegislativa_list",
            ),
            ItemMenu(
                "materia-regimetramitacao",
                "Regime de Tramitação",
                rota="sapl.materia:regimetramitacao_list",
            ),
            ItemMenu(
                "materia-tipodocumento",
                "Tipo de Documento",
                rota="sapl.materia:tipodocumento_list",
            ),
            ItemMenu(
                "materia-tipofimrelatoria",
                "Tipo de fim de Relatoria",
                rota="sapl.materia:tipofimrelatoria_list",
            ),
            ItemMenu(
                "materia-unidadetramitacao",
                "Unidade de Tramitação",
                rota="sapl.materia:unidadetramitacao_list",
            ),
            ItemMenu("materia-origem", "Origem", rota="sapl.materia:origem_list"),
            ItemMenu(
                "materia-statustramitacao",
                "Status da Tramitação",
                rota="sapl.materia:statustramitacao_list",
            ),
            ItemMenu("materia-orgao", "Órgão", rota="sapl.materia:orgao_list"),
            ItemMenu(
                "materia-assuntomateria",
                "Assunto Matéria",
                rota="sapl.materia:assuntomateria_list",
            ),
        ),
    ),
    ItemMenu(
        "tabaux-normas-juridicas",
        "Normas Jurídicas",
        icone="balanca",
        permissao=TABELAS_AUXILIARES,
        filhos=(
            ItemMenu(
                "norma-tiponormajuridica",
                "Tipo de Norma Jurídica",
                rota="sapl.norma:tiponormajuridica_list",
            ),
            ItemMenu(
                "norma-assuntonorma",
                "Assunto de Norma Jurídica",
                rota="sapl.norma:assuntonorma_list",
            ),
            ItemMenu(
                "norma-tipovinculonormajuridica",
                "Tipo de Vínculo",
                rota="sapl.norma:tipovinculonormajuridica_list",
            ),
        ),
    ),
    ItemMenu(
        "tabaux-textos-articulados",
        "Textos Articulados",
        icone="paragrafo",
        permissao=TABELAS_AUXILIARES,
        filhos=(
            ItemMenu(
                "compilacao-tipotextoarticulado",
                "Tipos de Textos Articulados",
                rota="sapl.compilacao:tipotextoarticulado_list",
            ),
            ItemMenu(
                "compilacao-tipopublicacao",
                "Tipos de Publicação",
                rota="sapl.compilacao:tipopublicacao_list",
            ),
            ItemMenu(
                "compilacao-veiculopublicacao",
                "Veículos de Publicação",
                rota="sapl.compilacao:veiculopublicacao_list",
            ),
            ItemMenu(
                "compilacao-tiponota",
                "Tipos de Notas",
                rota="sapl.compilacao:tiponota_list",
            ),
            ItemMenu(
                "compilacao-tipovide",
                "Tipos de Vides",
                rota="sapl.compilacao:tipovide_list",
            ),
        ),
    ),
    ItemMenu(
        "tabaux-sessao-plenaria",
        "Sessão Plenária",
        icone="microfone",
        permissao=TABELAS_AUXILIARES,
        filhos=(
            ItemMenu(
                "sessao-tiposessaoplenaria",
                "Tipo de Sessão Plenária",
                rota="sapl.sessao:tiposessaoplenaria_list",
            ),
            ItemMenu(
                "sessao-tiporesultadovotacao",
                "Tipo de Resultado da Votação",
                rota="sapl.sessao:tiporesultadovotacao_list",
            ),
            ItemMenu(
                "sessao-tipoexpediente",
                "Tipo de Expediente",
                rota="sapl.sessao:tipoexpediente_list",
            ),
            ItemMenu(
                "sessao-tiporetiradapauta",
                "Tipo de Retirada de Pauta",
                rota="sapl.sessao:tiporetiradapauta_list",
            ),
            ItemMenu(
                "sessao-resumo-ordenacao",
                "Ordenação do Resumo",
                rota="sapl.sessao:resumo_ordenacao",
            ),
            ItemMenu(
                "sessao-tipojustificativa",
                "Tipo de Justificativa",
                rota="sapl.sessao:tipojustificativa_list",
            ),
        ),
    ),
    ItemMenu(
        "tabaux-administrativo",
        "Administrativo",
        icone="maleta",
        permissao=TABELAS_AUXILIARES,
        filhos=(
            ItemMenu(
                "protocoloadm-tipodocumentoadministrativo",
                "Tipo de Documento",
                rota="sapl.protocoloadm:tipodocumentoadministrativo_list",
            ),
            ItemMenu(
                "protocoloadm-grupotipodocumentoadministrativo",
                "Grupo de Tipos de Documento",
                rota="sapl.protocoloadm:grupotipodocumentoadministrativo_list",
            ),
            ItemMenu(
                "protocoloadm-statustramitacaoadministrativo",
                "Status de Tramitação",
                rota="sapl.protocoloadm:statustramitacaoadministrativo_list",
            ),
        ),
    ),
    ItemMenu(
        "cms-estrutura",
        "CMS",
        icone="grade",
        # só quem lista os registros de trilha: o grupo de estrutura do cms
        permissao="cms.list_trilhaderota",
        filhos=(
            ItemMenu(
                "cms-trilhaderota",
                "Trilhas de rota",
                rota="autocrud:cms:trilhaderota_list",
            ),
            ItemMenu(
                "cms-trilhas-conferencia",
                "Conferência de trilhas",
                rota="cms_trilhas_conferencia",
            ),
        ),
    ),
    # docs/specs/zoneamento/atualizacao.md, ZON-ATU-060
    ItemMenu(
        "zoneamento",
        "Zoneamento",
        icone="paleta",
        permissao="zoneamento.list_arquivodezoneamento",
        filhos=(
            ItemMenu(
                "zoneamento-arquivos",
                "Arquivos da Prefeitura",
                rota="zoneamento_arquivos",
            ),
            ItemMenu(
                "zoneamento-conferencias",
                "Conferência das zonas",
                rota="zoneamento_conferencias",
            ),
            ItemMenu(
                "zoneamento-zona",
                "Zonas",
                rota="autocrud:zoneamento:zona_list",
            ),
            ItemMenu(
                "zoneamento-tipodezona",
                "Tipos de zona",
                rota="autocrud:zoneamento:tipodezona_list",
            ),
        ),
    ),
)
