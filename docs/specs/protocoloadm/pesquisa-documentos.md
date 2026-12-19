# Protocolo administrativo: pesquisa de documentos administrativos

Status: implementado, exceto as regras marcadas como observado
Última verificação: 2026-12-10 (branch `protocoloadm-pesquisa-documentos`, sobre o commit `9f0cab361`)
Código principal: `sapl/protocoloadm/services/s_pesquisa.py`,
`sapl/protocoloadm/services/s_exibicao.py`, `sapl/protocoloadm/forms_pesquisa.py`,
`sapl/protocoloadm/views.py` (`DocumentoAdministrativoCrud.ListView`),
`sapl/protocoloadm/templatetags/docadm_tags.py`, `sapl/protocoloadm/models.py`,
`sapl/protocoloadm/services/s_documentoadministrativo.py` (`EpigrafePadrao`),
`sapl/protocoloadm/migrations/0005_epigrafe_padrao.py`, `cmj/search/search_indexes.py`,
`_templates/v2018/protocoloadm/documentoadministrativo_filter.html`
Testes: `sapl/protocoloadm/tests/test_pesquisa_documentos.py` e, para a PADM-PSQ-073 e a
PADM-PSQ-078, `sapl/protocoloadm/tests/test_acesso_documentos.py`
Quando ler: Antes de mexer na pesquisa de documentos administrativos em `/doc`.

As regras `[implementado]` foram acordadas com o responsável em 2026-12-09, e as PADM-PSQ-057, 068,
077 e 079 foram revistas por ele em 2026-12-10; todas têm os testes citados em cada uma. As
`[observado]` descrevem o que o código faz hoje e nenhuma foi confirmada como regra de negócio. As
evidências de todas foram conferidas por leitura do código em 2026-12-10, sobre o commit citado
acima, com as alterações da pesquisa pela epígrafe ainda fora dele. As
marcadas com "(executado)" também foram conferidas em 2026-12-09, antes da implementação, no banco
de desenvolvimento, cópia recente da produção, com a sessão do PostgreSQL em somente leitura: a
view foi chamada pela rota resolvida, com `RequestFactory`, como anônimo, como usuário sem área de
trabalho, como operador de uma área privada, como operador da área pública e como usuário com área
e sem a permissão de listar. Essa marca ficou só nas rotas e nas contagens dos dados, que a
implementação não mudou.

Não foi executado:

- A tela refeita, no banco de desenvolvimento: nesta verificação, as regras `[implementado]` foram
  conferidas pelos testes, que trocam o índice do Solr por um dublê.
- O JavaScript da tela (calendário dos campos de data): não havia navegador.
- A verificação reCAPTCHA da exportação num navegador: em desenvolvimento ela é dispensada
  (CORE-MFO-025). Os testes a conferem (PADM-PSQ-074).
- O operador de duas áreas: um usuário opera uma área só (PADM-ACS-037); o único que aparece em
  duas está inativo e nenhuma delas tem documentos.

Nesta spec, **processo** é o documento que contém outros (o "documento principal" do model
`Anexado`), **documento do processo** é o que está dentro de um ("documento anexado"), e
**publicação isolada** é o documento que não contém nem está dentro de outro. A **data de
publicação** de um documento do processo é a data em que ele entrou no processo (`data_anexacao`
do vínculo). Na área pública, 6.429 registros se dividem em 1.063 processos, 4.955 documentos de
processo e 411 publicações isoladas (executado).

## Escopo

Tela aberta em `/doc` (rota `sapl.protocoloadm:documentoadministrativo_list`): o formulário de
pesquisa, cada filtro e seus parâmetros, a ordenação, a paginação, o cartão de cada resultado, os
documentos de um processo mostrados no cartão, a exportação e os links fixos dos menus. A
exportação em CSV, XLSX, JSON e PDF vem do `MultiFormatOutputMixin`
(`docs/specs/core/saida-multiformato.md`) e entra só no que esta tela declara. Também entram o
texto que o documento leva ao índice do Solr (PADM-PSQ-077) e a contagem de páginas do arquivo
(PADM-PSQ-078).

A regra de quem alcança quais documentos, o campo `visibilidade` e o link de compartilhamento ficam
em `docs/specs/protocoloadm/acesso-documentos.md`. Aqui o conjunto de partida da pesquisa é tratado
como dado.

## Regras

### Rota e acesso à tela

- PADM-PSQ-001 [observado] A rota é `/doc`, sem barra final; `/doc/` não é desta tela e cai na
  captura de endereços do CMS. Evidência:
  `sapl/protocoloadm/urls.py::urlpatterns_documento_administrativo`, `cmj/urls.py::urlpatterns_all`,
  `sapl/protocoloadm/views.py::DocumentoAdministrativoCrud.ListView.get_url_regex`; rotas resolvidas
  (executado).
- PADM-PSQ-002 [observado] A tela responde a qualquer pessoa, com ou sem login: nenhuma classe da
  herança confere permissão, e a `permission_required` declarada não é usada. A permissão de
  listar entra só na regra de acesso, para dizer quem é operador (PADM-ACS-038). Evidência:
  `sapl/protocoloadm/views.py::DocumentoAdministrativoCrud.ListView`,
  `sapl/protocoloadm/services/s_documentoadministrativo.py::AcessoAosDocumentos.ids_do_operador`.
- PADM-PSQ-003 [retirada] Substituída por PADM-PSQ-054.

### Formulário

- PADM-PSQ-004 [retirada] Substituída por PADM-PSQ-053.
- PADM-PSQ-005 [retirada] Substituída por PADM-PSQ-066.
- PADM-PSQ-006 [retirada] Substituída por PADM-PSQ-066.
- PADM-PSQ-007 [retirada] Substituída por PADM-PSQ-061.
- PADM-PSQ-008 [observado] A situação aceita pelo parâmetro `tas` é um dos status de tramitação
  das áreas da pesquisa (PADM-PSQ-054) que têm `filtro` ligado. Evidência:
  `sapl/protocoloadm/services/s_pesquisa.py::OpcoesDaPesquisa.situacoes`,
  `sapl/protocoloadm/forms_pesquisa.py::PesquisaDocumentoForm.definir_escolhas`.
- PADM-PSQ-009 [retirada] Substituída por PADM-PSQ-065.
- PADM-PSQ-010 [observado] O select de localização atual, que só aparece para o operador
  (PADM-PSQ-066), traz todas as unidades de tramitação, sem recorte por área. Evidência:
  `sapl/protocoloadm/services/s_pesquisa.py::OpcoesDaPesquisa.localizacoes`,
  `sapl/protocoloadm/forms_pesquisa.py::PesquisaDocumentoForm.definir_escolhas`.
- PADM-PSQ-011 [observado] Os períodos usam dois campos de data cada, com os parâmetros `data_0` e
  `data_1`, e `data_vencimento_0` e `data_vencimento_1`. Evidência:
  `sapl/protocoloadm/forms_pesquisa.py::PesquisaDocumentoForm`.

### Filtros

- PADM-PSQ-012 [retirada] Substituída por PADM-PSQ-053.
- PADM-PSQ-013 [retirada] Substituída por PADM-PSQ-062.
- PADM-PSQ-014 [retirada] Substituída por PADM-PSQ-066.
- PADM-PSQ-015 [retirada] Substituída por PADM-PSQ-057.
- PADM-PSQ-016 [retirada] Substituída por PADM-PSQ-056.
- PADM-PSQ-017 [retirada] Substituída por PADM-PSQ-056.
- PADM-PSQ-018 [retirada] Substituída por PADM-PSQ-061 e PADM-PSQ-062.
- PADM-PSQ-019 [retirada] Substituída por PADM-PSQ-063.
- PADM-PSQ-020 [retirada] Substituída por PADM-PSQ-064.
- PADM-PSQ-021 [retirada] Substituída por PADM-PSQ-062 e PADM-PSQ-068.
- PADM-PSQ-022 [retirada] Substituída por PADM-PSQ-070.

### Processos, documentos de processo e publicações isoladas no resultado

- PADM-PSQ-023 [retirada] Substituída por PADM-PSQ-051.
- PADM-PSQ-024 [retirada] Substituída por PADM-PSQ-051.

### Ordenação

- PADM-PSQ-025 [retirada] Substituída por PADM-PSQ-068.
- PADM-PSQ-026 [retirada] Substituída por PADM-PSQ-068.
- PADM-PSQ-027 [retirada] Substituída por PADM-PSQ-068.
- PADM-PSQ-028 [retirada] Substituída por PADM-PSQ-052.

### Paginação e total

- PADM-PSQ-029 [retirada] Substituída por PADM-PSQ-055.
- PADM-PSQ-030 [observado] Os links de página e de exportação repetem todos os parâmetros da URL,
  menos `page`. Evidência:
  `sapl/protocoloadm/views.py::DocumentoAdministrativoCrud.ListView.pagina`,
  `_templates/v2018/paginacao.html:6`, `_templates/v2018/crud/format_options.html:8`.
- PADM-PSQ-031 [retirada] Substituída por PADM-PSQ-055.
- PADM-PSQ-032 [retirada] Substituída por PADM-PSQ-071.

### Título e botões

- PADM-PSQ-033 [retirada] Substituída por PADM-PSQ-067.
- PADM-PSQ-034 [retirada] Substituída por PADM-PSQ-072.
- PADM-PSQ-035 [observado] O operador que pesquisa na área dele (PADM-PSQ-054) recebe, acima do
  conteúdo, a lista das áreas de trabalho dele; com `area=publica`, a lista não aparece.
  Evidência: `sapl/protocoloadm/views.py::DocumentoAdministrativoCrud.ListView.get`,
  `_templates/v2018/base.html:87-95`.

### Cartão do resultado

- PADM-PSQ-036 [retirada] Substituída por PADM-PSQ-069.
- PADM-PSQ-037 [observado] Além do que a PADM-PSQ-069 descreve, o cartão de uma raiz mostra: ícone
  com link para o arquivo; marca de assinatura digital; data do documento; vencimento e valor,
  quando preenchidos; protocolo; diário oficial e certidão de publicação, quando há certidão;
  interessado; localização atual e situação da última tramitação; quantidade de documentos
  acessórios, com link para a lista deles; com número externo, um botão para o portal de
  transparência de fora; e, quando a raiz tem documentos de dentro ou acessórios, um botão para
  baixar o ZIP de cada parte dos arquivos (PADM-ACS-028). Evidência:
  `_templates/v2018/protocoloadm/documentoadministrativo_filter.html:91-105`,
  `_templates/v2018/protocoloadm/documentoadministrativo_filter.html:107-138`,
  `_templates/v2018/protocoloadm/documentoadministrativo_filter.html:14-28`,
  `_templates/v2018/protocoloadm/documentoadministrativo_filter.html:14-28`.
- PADM-PSQ-038 [retirada] Substituída por PADM-PSQ-072.
- PADM-PSQ-039 [retirada] Substituída por PADM-PSQ-063.
- PADM-PSQ-040 [observado] O botão "Acompanhar Tramitação" aparece no cartão de uma raiz que tem
  `tramitacao` ligada e é de área pública, para quem não tem
  `protocoloadm.detail_documentoadministrativo`, e só com o envio de e-mail configurado. Os
  documentos de dentro do processo, no cartão, não têm o botão. Evidência:
  `_templates/v2018/protocoloadm/documentoadministrativo_filter.html:163-165`,
  `sapl/context_processors.py::mail_service_configured`.
- PADM-PSQ-041 [retirada] Substituída por PADM-PSQ-070.
- PADM-PSQ-042 [retirada] Substituída por PADM-PSQ-070.
- PADM-PSQ-043 [retirada] Substituída por PADM-PSQ-070.
- PADM-PSQ-044 [retirada] Substituída por PADM-PSQ-072.
- PADM-PSQ-045 [retirada] Substituída por PADM-PSQ-071.

### Exportação

- PADM-PSQ-046 [observado] Na exportação em CSV, XLSX e JSON, cada raiz traz id, ano, número,
  sigla e descrição do tipo, link, epígrafe e assunto. O link é o endereço do detalhe do documento
  (`/doc/<id>`), na coluna "Link para o Processo/Documento", e o assunto sai com as quebras de
  linha em texto. O PDF traz sigla, número, ano, epígrafe e assunto. Evidência:
  `sapl/protocoloadm/views.py::DocumentoAdministrativoCrud.ListView`.
- PADM-PSQ-047 [retirada] Substituída por PADM-PSQ-074.

### Pesquisa por processo (acordada em 2026-12-09)

As regras abaixo descrevem a pesquisa em `/doc`. A regra de negócio fica em
`sapl/protocoloadm/services/s_pesquisa.py`; a view e o formulário
(`sapl/protocoloadm/forms_pesquisa.py`) só validam a entrada e mostram o resultado. O conjunto de
partida é sempre o da regra de acesso (PADM-ACS-038).

#### Resultado

- PADM-PSQ-051 [implementado] O resultado é uma lista de raízes: processos e publicações isoladas,
  em todas as áreas. Um documento de dentro de um processo nunca é um item solto: quando ele atende
  à pesquisa, o item é o processo de mais alto nível que o contém, com o documento indicado no
  cartão. Substitui PADM-PSQ-023 e 024. Decisão D4. Evidência:
  `sapl/protocoloadm/services/s_pesquisa.py::ArvoreDosProcessos`,
  `sapl/protocoloadm/services/s_pesquisa.py::PesquisaDeDocumentos.executar`. Testes:
  `test_documento_de_dentro_que_atende_leva_ao_processo`,
  `test_documento_de_subprocesso_que_atende_leva_a_raiz_de_mais_alto_nivel`,
  `test_documento_de_dentro_de_processo_nunca_e_item`,
  `test_tela_lista_a_raiz_com_o_documento_de_dentro_no_cartao` e outros do arquivo.
- PADM-PSQ-052 [implementado] O andamento de uma raiz é a data mais recente entre a da última
  atualização dela e as datas de publicação dos documentos de dentro dela, em qualquer nível,
  calculada na consulta. Substitui PADM-PSQ-028. Decisão D5. Evidência:
  `sapl/protocoloadm/services/s_pesquisa.py::ArvoreDosProcessos.carregar`,
  `sapl/protocoloadm/services/s_pesquisa.py::PesquisaDeDocumentos.raizes`. Testes:
  `test_andamento_e_a_data_mais_recente_entre_a_raiz_e_os_documentos_de_dentro`,
  `test_andamento_de_raiz_sem_data_de_atualizacao_vem_dos_documentos_de_dentro`.
- PADM-PSQ-053 [implementado] O formulário de pesquisa está sempre na página, com ou sem
  resultado. Sem nenhum parâmetro, a tela mostra o formulário e as raízes de andamento mais
  recente. Substitui PADM-PSQ-012. Decisão D17. Evidência:
  `sapl/protocoloadm/views.py::DocumentoAdministrativoCrud.ListView.get`,
  `sapl/protocoloadm/services/s_pesquisa.py::FiltrosDaPesquisa.texto`,
  `_templates/v2018/protocoloadm/documentoadministrativo_filter.html:31-32`. Testes:
  `test_tela_sem_parametros_mostra_o_formulario_e_as_raizes`,
  `test_formulario_fica_na_pagina_com_resultado_e_com_resultado_vazio`.
- PADM-PSQ-054 [implementado] O operador pesquisa, por padrão, na área dele; `area=publica` troca
  para as áreas públicas. Quem não é operador pesquisa sempre nas públicas. Evidência:
  `sapl/protocoloadm/services/s_pesquisa.py::PesquisaDeDocumentos.areas`,
  `sapl/protocoloadm/views.py::DocumentoAdministrativoCrud.ListView.get`,
  `sapl/protocoloadm/forms_pesquisa.py::PesquisaDocumentoForm.criterios`. Testes:
  `test_operador_pesquisa_na_area_dele_por_padrao`,
  `test_servico_escolhe_as_areas_pelo_operador_e_pelo_pedido`,
  `test_quem_nao_e_operador_pesquisa_nas_publicas_e_ignora_o_parametro_area`.
- PADM-PSQ-055 [implementado] São 20 raízes por página; página fora do intervalo responde 404. O
  total mostra a quantidade de raízes e, quando a pesquisa olha os documentos, a de documentos
  encontrados. Substitui PADM-PSQ-029 e 031. Decisão D19. Evidência:
  `sapl/protocoloadm/views.py::DocumentoAdministrativoCrud.ListView`,
  `sapl/protocoloadm/views.py::DocumentoAdministrativoCrud.ListView.pagina`,
  `sapl/protocoloadm/services/s_pesquisa.py::PesquisaDeDocumentos.executar`. Testes:
  `test_pagina_traz_vinte_raizes_e_o_total_de_raizes`, `test_pagina_fora_do_intervalo_responde_404`,
  `test_total_mostra_os_documentos_encontrados_quando_a_pesquisa_olha_os_documentos`,
  `test_total_sem_filtro_de_documento_mostra_so_as_raizes`.

#### Texto e numeração

- PADM-PSQ-056 [implementado] A caixa única (`q`) aceita texto e numeração. As palavras são
  procuradas em qualquer ordem, sem distinguir acentos nem maiúsculas, e todas têm de estar no
  documento, entre epígrafe, assunto, interessado, observação e sigla e descrição do tipo. O
  parâmetro antigo `assunto` vale como `q`. Substitui PADM-PSQ-016 e 017. Decisão D7. Evidência:
  `sapl/protocoloadm/services/s_pesquisa.py::FiltrosDaPesquisa`,
  `sapl/protocoloadm/services/s_pesquisa.py::FiltrosDaPesquisa.texto`,
  `sapl/protocoloadm/forms_pesquisa.py::EntradaDaPesquisa.traduzida`. Testes:
  `test_palavras_em_qualquer_ordem_sem_acento_nem_caixa`, `test_todas_as_palavras_sao_exigidas`,
  `test_palavra_e_procurada_na_sigla_e_na_descricao_do_tipo`, `test_parametro_assunto_vale_como_q` e
  outros do arquivo.
- PADM-PSQ-057 [implementado] A numeração na caixa única é lida assim: "N/AAAA" é número e ano,
  e um número sozinho é só o número. Zeros à esquerda não contam. Cada referência é procurada no
  que está escrito no documento: na epígrafe e, quando traz o ano, também no assunto. O campo
  `numero` do registro não é consultado, por decisão do responsável em 2026-12-10: quando a
  epígrafe traz outro número, é o da epígrafe que o usuário conhece (o contrato de epígrafe
  "Contrato nº 017/2026" é achado por "contrato 17", qualquer que seja o número do registro). A
  sigla ou o nome do tipo que acompanha o número é palavra da busca (PADM-PSQ-056). O índice de
  texto recebe só as palavras: um documento que ele acha pelo conteúdo do arquivo também tem de
  trazer a numeração pedida na epígrafe ou no assunto, e uma busca só de numeração não consulta
  o índice. O parâmetro antigo `numero` vale como texto da caixa única. Substitui PADM-PSQ-015 e
  060. Decisão D6. Evidência: `sapl/protocoloadm/services/s_pesquisa.py::ReferenciaNumerica`,
  `sapl/protocoloadm/services/s_pesquisa.py::InterpreteDeReferencia`,
  `sapl/protocoloadm/services/s_pesquisa.py::FiltrosDaPesquisa`,
  `sapl/protocoloadm/services/s_pesquisa.py::OrdenacaoDaPesquisa`,
  `sapl/protocoloadm/forms_pesquisa.py::EntradaDaPesquisa.traduzida`. Testes:
  `test_referencia_casa_pelo_que_esta_escrito_e_nao_pelo_campo_numero`,
  `test_numeracao_da_epigrafe_vale_mais_que_o_numero_do_registro`,
  `test_documento_do_indice_so_entra_com_a_numeracao_pedida`,
  `test_parametro_numero_vale_como_texto_da_caixa_unica` e outros do arquivo.
- PADM-PSQ-058 [implementado] O conteúdo dos arquivos é procurado no Solr, limitado às áreas da
  pesquisa e a 2.000 documentos por relevância, e soma ao que o banco achou. Com o Solr fora do
  ar, a pesquisa segue pelo banco e a tela avisa que o conteúdo dos arquivos não foi consultado.
  Decisões D7 e D21. Evidência: `sapl/protocoloadm/services/s_pesquisa.py::IndiceDeTexto`,
  `sapl/protocoloadm/services/s_pesquisa.py::PesquisaDeDocumentos.executar`,
  `_templates/v2018/protocoloadm/documentoadministrativo_filter.html:34-38`. Testes:
  `test_indice_soma_ids_ao_que_o_banco_achou`, `test_indice_recebe_so_as_areas_da_pesquisa`,
  `test_indice_fora_do_ar_deixa_o_resultado_do_banco`,
  `test_tela_avisa_quando_o_indice_esta_fora_do_ar` e outros do arquivo.
- PADM-PSQ-079 [implementado] Todo documento administrativo tem epígrafe, que é onde a pesquisa
  procura a numeração. O documento gravado sem epígrafe recebe a padrão: a descrição do tipo,
  "nº", o número e o ano do registro, como em "Parecer de Proposições Legislativas nº
  186/2026". A epígrafe que o sistema escreveu acompanha o registro: quando o tipo, o número ou
  o ano são corrigidos, ela é refeita; a epígrafe escrita por alguém nunca é alterada. Os
  registros que estavam sem epígrafe receberam a padrão por migration, sem mudar a data de
  atualização deles. Decisão do responsável em 2026-12-10. Evidência:
  `sapl/protocoloadm/models.py::DocumentoAdministrativo.save`,
  `sapl/protocoloadm/services/s_documentoadministrativo.py::EpigrafePadrao`,
  `sapl/protocoloadm/services/s_documentoadministrativo.py::DocumentoAdministrativoService`,
  `sapl/protocoloadm/migrations/0005_epigrafe_padrao.py:8-51`. Testes:
  `test_documento_gravado_sem_epigrafe_recebe_a_padrao`,
  `test_epigrafe_padrao_acompanha_a_correcao_do_registro`,
  `test_epigrafe_escrita_nao_muda_com_a_correcao_do_registro`,
  `test_documento_gravado_com_epigrafe_mantem_a_dele`,
  `test_migration_preenche_so_as_epigrafes_vazias_sem_mudar_a_atualizacao`,
  `test_migration_desfeita_esvazia_so_as_epigrafes_que_sao_a_padrao` e outros do arquivo.
- PADM-PSQ-077 [implementado] O texto que o documento administrativo leva ao índice traz sempre
  a sigla e a descrição do tipo, o protocolo e o interessado, além da epígrafe, do assunto, da
  observação e do conteúdo do arquivo. O número do registro não vai ao índice: a numeração que
  vale é a escrita na epígrafe (PADM-PSQ-057). Vale para cada documento a partir da próxima
  indexação dele. Evidência: `cmj/search/search_indexes.py::DocumentoAdministrativoIndex`,
  `sapl/protocoloadm/models.py::DocumentoAdministrativo.identificacao_para_busca`,
  `sapl/protocoloadm/models.py::DocumentoAdministrativo.__str__`. Testes:
  `test_texto_do_indice_traz_a_identificacao_do_documento`,
  `test_texto_do_indice_nao_traz_o_numero_do_registro`,
  `test_numeracao_vai_ao_indice_pela_epigrafe`.
- PADM-PSQ-059 [implementado] O trecho do arquivo em que as palavras foram achadas aparece no
  cartão, só para documento que o usuário alcança. Decisão D20. Evidência:
  `sapl/protocoloadm/services/s_pesquisa.py::IndiceDeTexto.trechos`,
  `sapl/protocoloadm/services/s_pesquisa.py::PaginaDaPesquisa.trechos`,
  `sapl/protocoloadm/services/s_exibicao.py::TrechoEncontrado`. Testes:
  `test_indice_de_texto_devolve_o_trecho_destacado_de_cada_documento`,
  `test_trecho_do_arquivo_aparece_no_cartao`,
  `test_trecho_encontrado_escapa_o_html_e_destaca_so_as_marcas` e outros do arquivo.
- PADM-PSQ-060 [retirada] Substituída por PADM-PSQ-057.

#### Filtros

- PADM-PSQ-061 [implementado] "Processo" filtra pelo tipo da raiz e oferece os tipos de processo;
  "Documento" filtra pelo tipo de qualquer documento, da raiz ou de dentro dela. Os dois selects
  agrupam os tipos pelos grupos de tipos (PADM-GRP-006) e só trazem tipos com documento nas áreas
  da pesquisa (PADM-PSQ-054), que o usuário alcança. O parâmetro antigo `tipo` vale como
  "Documento". Substitui PADM-PSQ-007 e 018. Decisões D9, D10 e D18. Evidência:
  `sapl/protocoloadm/services/s_pesquisa.py::FiltrosDaPesquisa.campos`,
  `sapl/protocoloadm/services/s_pesquisa.py::PesquisaDeDocumentos.raizes`,
  `sapl/protocoloadm/services/s_pesquisa.py::OpcoesDaPesquisa`. Testes:
  `test_documento_filtra_pelo_tipo_de_qualquer_documento`, `test_processo_filtra_pelo_tipo_da_raiz`,
  `test_parametro_tipo_vale_como_documento`,
  `test_selects_agrupam_os_tipos_e_processo_traz_so_tipos_de_processo` e outros do arquivo.
- PADM-PSQ-062 [implementado] Ano, período da data, período do vencimento, `dv`, situação,
  interessado, número do protocolo, número externo, localização atual e assinatura são conferidos
  em cada documento; a raiz entra no resultado quando ela ou um documento de dentro atende a todos
  os filtros informados. Filtros diferentes combinam com E. Substitui PADM-PSQ-013. Evidência:
  `sapl/protocoloadm/services/s_pesquisa.py::FiltrosDaPesquisa.campos`,
  `sapl/protocoloadm/services/s_pesquisa.py::PesquisaDeDocumentos.executar`. Testes:
  `test_filtro_e_conferido_no_documento`, `test_filtros_sao_conferidos_no_mesmo_documento`,
  `test_raiz_entra_quando_ela_mesma_atende`, `test_dv_filtra_pelo_vencimento_em_relacao_a_hoje` e
  outros do arquivo.
- PADM-PSQ-063 [implementado] A última tramitação de um documento é a mais recente pela data de
  tramitação, com desempate pelo id. Situação e localização atual filtram só por ela, e é ela que
  o cartão mostra. A situação não é campo do formulário, por decisão do responsável em
  2026-12-10: o parâmetro `tas` continua valendo pela URL, que é como os links dos menus a usam
  (PADM-PSQ-076), e aparece entre as etiquetas dos filtros em uso, com o rótulo "Situação".
  Substitui PADM-PSQ-019 e 039. Decisão D8.
  Evidência: `sapl/protocoloadm/services/s_pesquisa.py::FiltrosDaPesquisa.pela_ultima_tramitacao`,
  `sapl/protocoloadm/services/s_pesquisa.py::PaginaDaPesquisa.ultimas_tramitacoes`,
  `sapl/protocoloadm/forms_pesquisa.py::PesquisaDocumentoForm`. Testes:
  `test_ultima_tramitacao_e_a_mais_recente_pela_data`, `test_ultima_tramitacao_desempata_pelo_id`,
  `test_cartao_mostra_a_ultima_tramitacao`,
  `test_situacao_nao_e_campo_do_formulario_e_vale_pela_url` e outros do arquivo.
- PADM-PSQ-064 [implementado] "Sem assinatura digital" traz todos os documentos que não têm
  assinatura registrada, com ou sem a lista vazia nos metadados. O filtro de assinatura não é
  campo do formulário, por decisão do responsável em 2026-12-10: o parâmetro `signeds` continua
  valendo pela URL e aparece entre as etiquetas dos filtros em uso. Substitui PADM-PSQ-020.
  Decisão D10. Evidência: `sapl/protocoloadm/services/s_pesquisa.py::FiltrosDaPesquisa.campos`.
  Testes: `test_filtro_de_assinatura`, `test_filtro_de_assinatura_pela_tela`,
  `test_assinatura_nao_e_campo_do_formulario`.
- PADM-PSQ-065 [implementado] O select de ano traz os anos dos documentos das áreas da pesquisa
  (PADM-PSQ-054), que o usuário alcança. Substitui PADM-PSQ-009. Decisão D9. Evidência:
  `sapl/protocoloadm/services/s_pesquisa.py::OpcoesDaPesquisa.anos`,
  `sapl/protocoloadm/forms_pesquisa.py::PesquisaDocumentoForm.definir_escolhas`. Teste:
  `test_anos_sao_so_dos_documentos_das_areas_da_pesquisa`.
- PADM-PSQ-066 [implementado] Interessado, número do protocolo, número externo e localização
  atual aparecem no formulário só para o operador; todos os filtros continuam valendo pela
  URL, com os nomes de parâmetro de hoje. Valor inválido num campo é ignorado, e o erro aparece
  no campo. O número do registro não é campo nem filtro: o parâmetro `numero` vale como texto da
  caixa única, sem erro (PADM-PSQ-057). Substitui PADM-PSQ-005, 006 e 014. Decisão D10.
  Evidência: `sapl/protocoloadm/forms_pesquisa.py::PesquisaDocumentoForm`,
  `sapl/protocoloadm/forms_pesquisa.py::PesquisaDocumentoForm.layout`,
  `sapl/protocoloadm/forms_pesquisa.py::PesquisaDocumentoForm.valor`,
  `sapl/protocoloadm/forms_pesquisa.py::EntradaDaPesquisa.traduzida`. Testes:
  `test_campos_do_operador_so_aparecem_para_o_operador`,
  `test_valor_invalido_e_ignorado_e_o_erro_aparece_no_campo`,
  `test_filtros_do_operador_valem_pela_url_para_quem_nao_e_operador`,
  `test_numero_com_texto_na_url_vira_texto_da_caixa_unica_sem_erro`.
- PADM-PSQ-067 [implementado] As contagens por grupo de tipos e por ano das raízes do resultado
  aparecem como atalhos, quando há mais de um grupo ou mais de um ano, e os filtros em uso
  aparecem como etiquetas que os removem. O título calculado pelos filtros deixa de existir.
  Substitui PADM-PSQ-033. Decisões D13 e D22. Evidência:
  `sapl/protocoloadm/forms_pesquisa.py::EtiquetasDosFiltros.lista`,
  `sapl/protocoloadm/forms_pesquisa.py::AtalhosDaPesquisa`,
  `_templates/v2018/protocoloadm/documentoadministrativo_filter.html:40-66`. Testes:
  `test_etiquetas_mostram_os_filtros_em_uso_e_o_endereco_sem_cada_um`,
  `test_atalhos_contam_as_raizes_por_grupo_e_por_ano`,
  `test_atalho_do_grupo_filtra_pelo_grupo_da_raiz`,
  `test_pagina_nao_tem_o_titulo_calculado_pelos_filtros` e outros do arquivo.

#### Ordenação

- PADM-PSQ-068 [implementado] Sem escolha do usuário, a ordem é: relevância, quando há texto na
  caixa única, com quem traz a numeração na epígrafe antes de quem a cita só no assunto, depois
  os achados no conteúdo dos arquivos, pela ordem do índice, e por fim os achados só nas
  palavras; o vencimento dos documentos encontrados, quando há período de vencimento ou `dv`; e o
  andamento mais recente nos demais casos. Quando a busca tem numeração, o documento achado no
  conteúdo dos arquivos fica na posição da numeração que ele traz (PADM-PSQ-057). As opções são
  relevância, andamento mais recente, e data do documento e vencimento, nos dois sentidos, e os
  valores antigos de `o` continuam aceitos. A regra é a mesma em todas as áreas. Substitui
  PADM-PSQ-025 a 027. Decisão D11. Evidência:
  `sapl/protocoloadm/services/s_pesquisa.py::FiltrosDaPesquisa`,
  `sapl/protocoloadm/services/s_pesquisa.py::FiltrosDaPesquisa.numeracao`,
  `sapl/protocoloadm/services/s_pesquisa.py::PesquisaDeDocumentos.executar`,
  `sapl/protocoloadm/services/s_pesquisa.py::OrdenacaoDaPesquisa`. Testes: `test_ordem_escolhida`,
  `test_relevancia_poe_a_numeracao_na_epigrafe_antes_da_citada_so_no_assunto`,
  `test_relevancia_poe_a_numeracao_antes_dos_do_indice_e_dos_so_do_banco`,
  `test_relevancia_poe_os_do_indice_antes_dos_so_do_banco`,
  `test_vencimento_ordena_em_todas_as_areas` e outros do arquivo.

#### Cartão

- PADM-PSQ-069 [implementado] O cartão de uma raiz mostra sempre a identificação padronizada
  (sigla, número/ano e tipo) junto do título, o assunto como texto com as marcações permitidas
  (PADM-PSQ-073), a data do andamento e a quantidade de documentos de dentro. Substitui
  PADM-PSQ-036. Evidência:
  `_templates/v2018/protocoloadm/documentoadministrativo_filter.html:84-117`,
  `_templates/v2018/protocoloadm/documentoadministrativo_filter.html:140-142`,
  `_templates/v2018/protocoloadm/documentoadministrativo_filter.html:14-28`. Teste:
  `test_cartao_mostra_identificacao_andamento_e_total_de_documentos`.
- PADM-PSQ-070 [implementado] Dentro do cartão aparecem os documentos do processo que atendem à
  pesquisa, até 10, ou, quando a pesquisa não olha os documentos, os 5 de publicação mais
  recente; a ordem é da publicação mais recente para a mais antiga, e o que não coube fica a um
  link do processo. `mostrar_anexos` continua aceito e não muda a página. Substitui PADM-PSQ-041 a
  043. Decisão D12. Evidência:
  `sapl/protocoloadm/services/s_pesquisa.py::ArvoreDosProcessos.documentos`,
  `sapl/protocoloadm/services/s_pesquisa.py::PaginaDaPesquisa.escolher`,
  `_templates/v2018/protocoloadm/documentoadministrativo_filter.html:201-205`. Testes:
  `test_sem_filtro_de_documento_o_cartao_mostra_os_cinco_mais_recentes`,
  `test_com_filtro_de_documento_o_cartao_mostra_ate_dez_encontrados`,
  `test_cartao_da_tela_leva_ao_processo_o_que_nao_coube`, `test_mostrar_anexos_nao_muda_a_pagina` e
  outros do arquivo.
- PADM-PSQ-071 [implementado] A listagem não calcula nem grava a quantidade de páginas de arquivo
  nenhum, e a montagem de uma página faz um número fixo de consultas, que não cresce com a
  quantidade de itens nem de documentos por processo. Substitui PADM-PSQ-032 e 045. Decisão D16.
  Evidência: `sapl/protocoloadm/services/s_pesquisa.py::DocumentoNoCartao.de`,
  `sapl/protocoloadm/services/s_pesquisa.py::PaginaDaPesquisa.montar`. Testes:
  `test_pesquisa_e_pagina_fazem_numero_fixo_de_consultas`,
  `test_tela_faz_o_mesmo_numero_de_consultas_com_poucas_e_muitas_raizes`,
  `test_listagem_nao_le_nem_grava_a_quantidade_de_paginas`.
- PADM-PSQ-072 [implementado] A data do andamento vem colorida pela `visibilidade` só nas áreas
  privadas, para o operador; o link do protocolo aparece para quem tem
  `protocoloadm.detail_protocolo`; o botão "Mudar para Pesquisa Textual" sai da tela. Os botões da
  tela são "Fazer nova pesquisa", que abre `/doc` sem parâmetros, o bloco "Exportar" e "Adicionar
  Documento Administrativo", este para quem tem `protocoloadm.add_documentoadministrativo`.
  Substitui PADM-PSQ-034, 038 e 044. Decisões D14 e D23. Evidência:
  `sapl/protocoloadm/views.py::DocumentoAdministrativoCrud.ListView.pagina`,
  `_templates/v2018/protocoloadm/documentoadministrativo_filter.html:84-88`,
  `_templates/v2018/protocoloadm/documentoadministrativo_filter.html:121-127`,
  `_templates/v2018/protocoloadm/documentoadministrativo_filter.html:14-28`. Testes:
  `test_cor_da_visibilidade_aparece_para_o_operador_na_area_privada`,
  `test_cor_da_visibilidade_nao_aparece_fora_da_area_privada`,
  `test_link_do_protocolo_so_para_quem_tem_a_permissao`,
  `test_pagina_nao_tem_o_botao_da_pesquisa_textual` e outros do arquivo.
- PADM-PSQ-078 [implementado] A quantidade de páginas do arquivo de um documento é contada na
  gravação do documento, uma vez, quando ainda não há contagem. A listagem, o detalhe e a página
  do link de compartilhamento só leem o valor gravado: nenhuma delas abre o arquivo nem grava no
  banco. Evidência: `sapl/protocoloadm/models.py::DocumentoAdministrativo.save`,
  `sapl/protocoloadm/models.py::DocumentoAdministrativo`,
  `sapl/protocoloadm/services/s_documentoadministrativo.py::ContagemDePaginas`. Testes, em
  `test_acesso_documentos.py`: `test_contagem_de_paginas_le_o_pdf`,
  `test_gravacao_registra_as_paginas_uma_vez`,
  `test_detalhe_do_documento_nao_grava_a_contagem_de_paginas`.
- PADM-PSQ-073 [implementado] O assunto é exibido com as marcações `br`, `b`, `strong`, `i`, `em` e
  `a` com endereço `http` ou `https`; qualquer outra marcação sai do texto. Vale na listagem, no
  detalhe, na página do link de compartilhamento e na tela de acompanhamento. Os registros não
  são alterados. Evidência: `sapl/protocoloadm/services/s_exibicao.py::MarcacaoPermitida`,
  `sapl/protocoloadm/templatetags/docadm_tags.py::assunto_seguro`,
  `_templates/v2018/protocoloadm/documentoadministrativo_filter.html:141`. Testes:
  `test_marcacao_permitida_fica`, `test_marcacao_nao_permitida_sai`,
  `test_tela_limpa_o_assunto_sem_alterar_o_registro`,
  `test_detalhe_mostra_o_assunto_com_a_marcacao_permitida` (em `test_acesso_documentos.py`) e outros
  de `test_pesquisa_documentos.py`.

#### Exportação e entrada

- PADM-PSQ-074 [implementado] A exportação traz as raízes do resultado, na ordem da tela, em CSV,
  XLSX, JSON e PDF, pelo `MultiFormatOutputMixin`, com a verificação e o teto de linhas dele. O
  parâmetro antigo `relatorio` vale como pedido do PDF, e o relatório próprio deixa de existir.
  Substitui PADM-PSQ-047; as colunas continuam as da PADM-PSQ-046. Decisão D24. Evidência:
  `sapl/protocoloadm/views.py::DocumentoAdministrativoCrud.ListView`,
  `sapl/protocoloadm/views.py::DocumentoAdministrativoCrud.ListView.get`,
  `cmj/mixins.py::MultiFormatOutputMixin`. Testes: `test_csv_traz_as_raizes_na_ordem_da_tela`,
  `test_pdf_e_o_parametro_antigo_relatorio`,
  `test_anonimo_passa_pela_verificacao_antes_de_exportar`,
  `test_teto_de_linhas_do_pdf_conta_as_raizes` e outros do arquivo.
- PADM-PSQ-075 [implementado] Situação, localização, tipo e os demais parâmetros numéricos com
  valor que não é número são tratados como valor inválido do campo (PADM-PSQ-066), sem erro do
  servidor. Evidência: `sapl/protocoloadm/forms_pesquisa.py::CampoDeInteiroEscolhido`,
  `sapl/protocoloadm/forms_pesquisa.py::PesquisaDocumentoForm.valor`. Teste:
  `test_parametro_numerico_com_texto_e_valor_invalido_do_campo`.
- PADM-PSQ-076 [implementado] Os links fixos dos menus continuam como estão e continuam trazendo o
  que traziam, agora na forma de raízes (PADM-PSQ-048 e 050). Decisão D15. Evidência:
  `sapl/protocoloadm/forms_pesquisa.py::EntradaDaPesquisa`,
  `sapl/protocoloadm/services/s_pesquisa.py::OrdenacaoDaPesquisa`. Teste:
  `test_links_dos_menus_continuam_trazendo_resultado`.

### Links que chegam à tela

- PADM-PSQ-048 [observado] O menu lateral e o rodapé do portal apontam para a tela com parâmetros
  fixos, inclusive ids de tipo e de status: `?o` e `?o=` (últimas publicações),
  `?tipo=187&o=&tas=12` e `tas=14` (licitações em andamento e encerradas), `?tipo=197&o=`
  (dispensas), `?data_vencimento_0=<hoje>` e `?data_vencimento_1=<hoje>` (contratos em vigência e
  encerrados), `?tipo=189` (credenciamentos da imprensa), `?tipo=193&o=`, `?tipo=182&o=` e
  `?tipo=185&o=`. Evidência: `_templates/v2018/base_sidebar.html:44-77`,
  `_templates/v2018/yaml/menu_footer.yaml:113-126`.
- PADM-PSQ-049 [observado] O menu do usuário mostra "Documentos" para quem tem
  `protocoloadm.list_documentoadministrativo`, e as telas de criação e de exclusão de documento
  voltam para `/doc` sem parâmetros. Evidência: `_templates/v2018/navbar/navbar_superuser.yaml:20-22`,
  `sapl/protocoloadm/views.py::DocumentoAdministrativoCrud.BaseMixin.search_url`.
- PADM-PSQ-050 [observado] Os links de "contratos" filtram pelo vencimento de qualquer tipo de
  documento, não pelo tipo Contrato. Evidência: `_templates/v2018/base_sidebar.html:62-66`.

## Riscos de segurança

Nenhum risco aberto nos itens 1 a 7 de `docs/specs/README.md`, em 2026-12-10.

- Item 1 (acesso): a pesquisa parte só das áreas que o usuário alcança (PADM-ACS-038 e
  PADM-PSQ-054), e os selects só trazem o que há nelas (PADM-PSQ-061 e 065).
- Item 2 (dados pela API): a tela não chama a API, e a API dos documentos segue a mesma regra de
  acesso (PADM-ACS-042).
- Item 3 (arquivos e volumes): a listagem não abre arquivo nenhum (PADM-PSQ-071 e 078), e o PDF da
  exportação traz só campos do cadastro (PADM-PSQ-074).
- Item 4 (execução no servidor): a consulta recursiva dos processos recebe as áreas como parâmetro
  (PADM-PSQ-051), a numeração entra nas expressões regulares como número inteiro (PADM-PSQ-057),
  os parâmetros numéricos passam pela validação do formulário (PADM-PSQ-075), e o assunto chega à
  página só com a marcação permitida (PADM-PSQ-073).
- Item 5 (saídas indiretas): o índice do Solr é consultado só nas áreas da pesquisa, e o trecho do
  arquivo sai escapado, só para os documentos da página (PADM-PSQ-058 e 059).
- Item 6 (configuração alcançada): a exportação usa a verificação e o teto de linhas do
  `MultiFormatOutputMixin` (PADM-PSQ-074), e a consulta ao Solr tem tempo limite (PADM-PSQ-058).
- Item 7 (custo sem limite): a página faz número fixo de consultas e não lê arquivo
  (PADM-PSQ-071 e 078), o Solr devolve no máximo 2.000 documentos (PADM-PSQ-058), e a exportação
  passa pela verificação e tem teto de linhas (PADM-PSQ-074).

## Dúvidas

- D4. Processos, documentos de processo e publicações isoladas no resultado (PADM-PSQ-023 e 024).
  Decidida em 2026-12-09: PADM-PSQ-051.
- D5. Data que ordena "Últimas Publicações" (PADM-PSQ-028). Decidida em 2026-12-09: PADM-PSQ-052.
- D6. Pesquisa pelo número (PADM-PSQ-015). Decidida em 2026-12-09: PADM-PSQ-057 e 060. Revista
  em 2026-12-10: o campo `numero` do registro deixou de ser consultado, a numeração é procurada
  na epígrafe e no assunto (PADM-PSQ-057 e 079), e a PADM-PSQ-060 foi retirada.
- D7. Pesquisa pelo texto e campos consultados (PADM-PSQ-016). Decidida em 2026-12-09:
  PADM-PSQ-056, 058 e 059.
- D8. Última tramitação e rótulo da situação (PADM-PSQ-019 e 039). Decidida em 2026-12-09:
  PADM-PSQ-063.
- D9. Áreas dos selects do formulário (PADM-PSQ-003, 007 a 009). Decidida em parte em 2026-12-09:
  um usuário opera uma área só (PADM-ACS-037), então os tipos e as situações são os da área da
  pesquisa. Os anos: PADM-PSQ-065.
- D10. Filtros que valem pela URL e filtro de assinatura (PADM-PSQ-006 e 020). Decidida em
  2026-12-09: PADM-PSQ-064 e 066.
- D11. Precedência da ordenação (PADM-PSQ-026 e 027). Decidida em 2026-12-09: PADM-PSQ-068.
- D12. Ordem dos documentos do processo (PADM-PSQ-042). Decidida em 2026-12-09: da publicação mais
  recente para a mais antiga (PADM-PSQ-070).
- D13. Título calculado pelos filtros (PADM-PSQ-033). Decidida em 2026-12-09: etiquetas dos
  filtros em uso (PADM-PSQ-067).
- D14. Link do protocolo no cartão (PADM-PSQ-044). Decidida em 2026-12-09: PADM-PSQ-072.
- D15. Links fixos dos menus (PADM-PSQ-048 e 050). Decidida em 2026-12-09: continuam
  (PADM-PSQ-076).
- D16. Consultas por página (PADM-PSQ-032 e 045). Decidida em 2026-12-09: PADM-PSQ-071.
- D17. Tela sem parâmetros (PADM-PSQ-012). Decidida em 2026-12-09: o formulário fica sempre
  presente e, sem parâmetros, a tela lista os andamentos recentes (PADM-PSQ-053).
- D18. O que é um tipo de processo. Decidida em 2026-12-09: o tipo marcado no cadastro de tipos
  (PADM-GRP-005).
- D19 a D24. Itens por página, trecho encontrado, limite do Solr, contagens, botão da Pesquisa
  Textual e exportação. Decididas em 2026-12-09: PADM-PSQ-055, 059, 058, 067, 072 e 074.

## Decisões tomadas na ausência do responsável

Em 2026-12-09, o responsável aprovou as recomendações das dúvidas e pediu a execução do plano com
decisões conservadoras. As decisões abaixo foram tomadas na implementação e aguardam a conferência
dele.

- Os dados de cadastro são procurados no banco, e o Solr só acrescenta o conteúdo dos arquivos
  (PADM-PSQ-056 e 058).
- Os filtros de campo são conferidos em cada documento, e a raiz entra quando ela ou um documento
  de dentro atende (PADM-PSQ-062).
- Um número sozinho na caixa única é procurado só na epígrafe; com ano, também no assunto
  (PADM-PSQ-057).
- O cartão mostra até 10 documentos encontrados (PADM-PSQ-070).
- Os atalhos só aparecem com mais de um grupo ou de um ano (PADM-PSQ-067).
- A consulta ao Solr vai direto pelo cliente, com limite de 5 segundos, só com as palavras, em
  minúsculas (PADM-PSQ-058).
- O PDF da exportação traz sigla, número, ano, epígrafe e assunto, e a exportação não tem coluna de
  tramitação (PADM-PSQ-074 e 063).
- A contagem de páginas passou para a gravação do documento; o documento antigo sem contagem fica
  sem o número até ser gravado de novo (PADM-PSQ-078).
- O assunto com a marcação permitida vale também no detalhe, na página do link e no acompanhamento
  (PADM-PSQ-073).
- O texto levado ao índice ganhou a identificação do documento e vale a partir da próxima
  indexação (PADM-PSQ-077).
- O formulário novo fica em `sapl/protocoloadm/forms_pesquisa.py`, e o filterset, a ordenação e o
  relatório próprios do legado foram removidos.
- A data de desanexação de um vínculo não é considerada: não há vínculo desfeito na base, e o
  legado também não a considerava.

## Fora do escopo

- Quem alcança quais documentos, o campo `visibilidade`, o link de compartilhamento, a API e a
  Pesquisa Textual: `docs/specs/protocoloadm/acesso-documentos.md`.
- O detalhe do documento (`_templates/v2018/protocoloadm/documentoadministrativo_detail.html`), a
  não ser na exibição do assunto (PADM-PSQ-073) e na contagem de páginas (PADM-PSQ-078).
- Criação, alteração e exclusão de documento, anexação, tramitação e documentos acessórios.
- A Pesquisa Textual do Solr (`cmj/search`), a não ser o índice que a caixa única consulta
  (PADM-PSQ-058 e 077).
- A moldura da página, que faz 289 consultas sem nenhum resultado.
- As outras pesquisas do app: protocolo, anexação em lote e tramitação em lote.
- No backlog do projeto: a contagem de páginas que as telas de outros models ainda calculam na
  exibição (`CommonMixin.paginas`, em `cmj/mixins.py`).
- No backlog do projeto: a configuração do endereço do Solr.
