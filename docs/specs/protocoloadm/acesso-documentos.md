# Protocolo administrativo: acesso aos documentos administrativos

Status: implementado, exceto as regras marcadas como observado
Última verificação: 2026-12-10 (branch `protocoloadm-pesquisa-documentos`, sobre o commit `b67cf84b1`); PADM-ACS-036 e 037 em 2026-12-16
(branch `core-operador-area-unica`)
Código principal: `sapl/protocoloadm/services/s_documentoadministrativo.py`,
`sapl/protocoloadm/views.py` (`DocumentoAdministrativoCrud`: `conferir_alcance`,
`QuerySetContainerPrivPubMixin` e `DetailView`; `CriarDocumentoProtocolo`; telas de acessórios,
anexação, tramitação e vínculo), `sapl/protocoloadm/models.py`, `sapl/protocoloadm/forms.py`
(`DocumentoAdministrativoForm`),
`sapl/protocoloadm/migrations/0002_alter_documentoadministrativo_workspace.py`,
`sapl/crud/base.py`, `sapl/api/views_protocoloadm.py`, `cmj/search/forms.py`,
`cmj/search/views.py`, `cmj/search/search_indexes.py`,
`_templates/v2018/protocoloadm/documentoadministrativo_detail.html`,
`_templates/v2018/protocoloadm/documentoadministrativo_detail_link_share.html`,
`_templates/v2018/protocoloadm/documentoadministrativo_item_detail_link_share.html`,
`cmj/core/services/s_operador_area.py`,
`cmj/core/migrations/0014_operadorareatrabalho_remove_vinculo_repetido.py`,
`cmj/core/migrations/0015_operadorareatrabalho_usuario_unico.py`
Testes: `sapl/protocoloadm/tests/test_acesso_documentos.py`, `cmj/core/tests/test_operador_area.py`
Quando ler: Antes de mexer em qualquer tela, rota da API ou índice que entregue documento
administrativo.

As regras `[implementado]` foram acordadas com o responsável em 2026-12-09 e têm os testes citados
em cada uma. As `[observado]` descrevem o que o código faz hoje e nenhuma foi confirmada como regra
de negócio. As evidências de todas
foram conferidas por leitura do código em 2026-12-10, sobre o commit citado acima. As marcadas com
"(executado)" também foram conferidas em 2026-12-09, antes da implementação, no banco de
desenvolvimento, cópia recente da produção, com a sessão do PostgreSQL em somente leitura: as views
foram chamadas pela rota resolvida, com `RequestFactory`, por seis perfis: anônimo, usuário sem
área de trabalho, usuário com área e sem as permissões, operador de uma área privada, operador da
área pública e operador de outra área privada. Essa marca ficou só nas contagens dos dados, que a
implementação não mudou.

Não foi executado:

- As telas refeitas, no banco de desenvolvimento: nesta verificação, as regras `[implementado]`
  foram conferidas pelos testes.
- O ZIP dos processos divididos em mais de uma parte: cada parte passa de 1 GB. Os testes geram
  ZIPs pequenos (PADM-ACS-043 e 044).
- A Pesquisa Textual no Solr: o índice de desenvolvimento tem 3 dos 10.773 documentos. Os testes
  conferem as áreas que o formulário de busca recebe (PADM-ACS-041).

**Área pública** é a área de trabalho de tipo "Público" (99); as demais são **áreas privadas**.
**Processo**, **documento do processo** e **publicação isolada** têm o sentido da spec da
pesquisa (`docs/specs/protocoloadm/pesquisa-documentos.md`).

## Escopo

Quem alcança um documento administrativo, e por qual caminho: a listagem e o detalhe (`/doc` e
`/doc/<pk>`), as telas de documentos do processo, tramitação, acessórios e vínculo com matéria, o
link de compartilhamento anônimo com o campo `visibilidade`, o ZIP do processo, a área de trabalho
na gravação, a API dos documentos e a Pesquisa Textual. As demais regras da API (API-ACS-031 e
043, API-ARQ-018 e 024, API-SER-036) ficam em `docs/specs/api/` e entram só como referência.

## Regras

### Regra das áreas de trabalho

- PADM-ACS-001 [retirada] Substituída por PADM-ACS-038.
- PADM-ACS-002 [retirada] Substituída por PADM-ACS-038.
- PADM-ACS-003 [retirada] Substituída por PADM-ACS-038.
- PADM-ACS-004 [retirada] Substituída por PADM-ACS-038.
- PADM-ACS-005 [observado] Fora do alcance (PADM-ACS-038), o detalhe responde 404, para anônimo e
  para autenticado. Evidência:
  `sapl/protocoloadm/views.py::DocumentoAdministrativoCrud.QuerySetContainerPrivPubMixin.get_queryset`,
  `sapl/protocoloadm/views.py::DocumentoAdministrativoCrud.DetailView.get_queryset`.
- PADM-ACS-006 [observado] O campo `visibilidade` não participa da regra de acesso
  (PADM-ACS-038): na área pública, o documento marcado como "Privado" é listado e aberto por
  qualquer pessoa, e na área privada, o marcado como "Público" continua restrito aos operadores, a
  não ser pelo link de compartilhamento. A função da capa do portal que listava só os documentos
  públicos marcados como "Público" está desligada. Evidência:
  `sapl/protocoloadm/services/s_documentoadministrativo.py::AcessoAosDocumentos`,
  `sapl/protocoloadm/models.py::DocumentoAdministrativo`,
  `cmj/sigad/views.py::PaginaInicialView.get_context_data`,
  `cmj/sigad/views.py::PaginaInicialView.get_docs_adms_pagina_inicial`; na área pública há 2.595
  registros "Privado" e 3.834 "Público" (executado).
- PADM-ACS-007 [observado] O parecer da Procuradoria vinculado a uma matéria tem o arquivo
  entregue a qualquer pessoa pela API (API-ARQ-024), mas a tela de detalhe dele responde 404 a
  quem não opera a área. Evidência:
  `sapl/protocoloadm/views.py::DocumentoAdministrativoCrud.QuerySetContainerPrivPubMixin.get_queryset`,
  `sapl/api/views_protocoloadm.py::_DocumentoAdministrativoViewSet.get_queryset`.

- PADM-ACS-036 [observado] O cadastro de usuário troca a área do usuário: ao gravar com uma área
  diferente da atual, apaga o vínculo anterior e cria o novo. Evidência:
  `cmj/core/forms_auth.py::CmjUserAdminForm.save`.
- PADM-ACS-037 [implementado] Um usuário opera uma única área de trabalho. Onde o código fala em
  "primeira área" ou em "áreas do usuário" (PADM-ACS-009 e 017, PADM-PSQ-003), trata-se da mesma
  área. O banco garante a regra com uma restrição única por usuário, e o cadastro de operadores da
  área (inclusão e edição) e a API recusam o segundo vínculo com "Este usuário já é operador de uma
  Área de Trabalho.". Antes de criar a restrição, a migration remove os vínculos repetidos das
  contas inativas, mantendo o mais recente de cada uma, e registra no log o que removeu; se uma
  conta ativa estiver em mais de uma área, ela para sem remover nada. Evidência:
  `cmj/core/models.py::OperadorAreaTrabalho`,
  `cmj/core/services/s_operador_area.py::OperadorAreaTrabalhoService`,
  `cmj/core/migrations/0014_operadorareatrabalho_remove_vinculo_repetido.py:9-49`,
  `cmj/core/migrations/0015_operadorareatrabalho_usuario_unico.py::Migration`. Testes:
  `cmj/core/tests/test_operador_area.py`.

### Telas ligadas ao documento

- PADM-ACS-008 [retirada] Substituída por PADM-ACS-040.
- PADM-ACS-009 [retirada] Substituída por PADM-ACS-040.
- PADM-ACS-010 [retirada] Substituída por PADM-ACS-040.
- PADM-ACS-011 [retirada] Substituída por PADM-ACS-040.
- PADM-ACS-012 [retirada] Substituída por PADM-ACS-040.
- PADM-ACS-013 [observado] O acompanhamento de documento por e-mail só aceita documento de área
  pública: fora dela responde 404. Evidência:
  `sapl/protocoloadm/views.py::AcompanhamentoDocumentoView.get`,
  `sapl/protocoloadm/views.py::AcompanhamentoDocumentoView.post`.

### Gravação e área de trabalho

- PADM-ACS-014 [observado] Criar, alterar e excluir documento exigem a permissão do model.
  Com um id na URL, o registro tem de ser de uma área em que o usuário opera, senão 404; na
  criação, o usuário tem de operar alguma área, senão volta à capa com uma mensagem. Evidência:
  `sapl/crud/base.py::PermissionRequiredContainerCrudMixin.dispatch`,
  `sapl/protocoloadm/views.py::DocumentoAdministrativoCrud`.
- PADM-ACS-015 [observado] Na criação, a área do documento é sempre a primeira área do usuário,
  qualquer que seja o valor enviado pelo formulário. Evidência:
  `sapl/crud/base.py::CrudCreateView.form_valid`,
  `sapl/protocoloadm/views.py::DocumentoAdministrativoCrud.BaseMixin.get_initial`.
- PADM-ACS-016 [retirada] Substituída por PADM-ACS-047.
- PADM-ACS-017 [observado] O formulário oferece só os tipos da primeira área do usuário, para o
  documento e para o processo que o contém. Evidência:
  `sapl/protocoloadm/forms.py::DocumentoAdministrativoForm.__init__`,
  `sapl/protocoloadm/views.py::DocumentoAdministrativoCrud.BaseMixin.get_initial`.
- PADM-ACS-018 [observado] Um documento e o processo que o contém são sempre da mesma área nos
  dados atuais, e um documento tem tipo de outra área. Evidência:
  `sapl/protocoloadm/forms.py::DocumentoAdministrativoForm.save`; nenhum vínculo entre áreas
  diferentes e um documento, de 2020, com tipo de outra área (executado).

### Visibilidade e link de compartilhamento

- PADM-ACS-019 [observado] `visibilidade` tem três valores, "Privado" (0, o padrão), "Restrito"
  (49) e "Público" (99), e é escolhida pelo operador no formulário do documento. Evidência:
  `sapl/protocoloadm/models.py::DocumentoAdministrativo`,
  `sapl/protocoloadm/forms.py::DocumentoAdministrativoForm`.
- PADM-ACS-020 [retirada] Substituída por PADM-ACS-046.
- PADM-ACS-021 [retirada] Substituída por PADM-ACS-046.
- PADM-ACS-022 [observado] Gravar o documento com outra visibilidade que não "Público" apaga o
  código: o link deixa de valer. Evidência:
  `sapl/protocoloadm/models.py::DocumentoAdministrativo.save`.
- PADM-ACS-023 [observado] `/doc/<código>/<pk>` abre o documento para qualquer pessoa, de
  qualquer área, quando o código é o do documento; outro código responde 404. A página usa um
  template próprio. Evidência:
  `sapl/protocoloadm/views.py::DocumentoAdministrativoCrud.DetailView.get_url_regex`,
  `sapl/protocoloadm/views.py::DocumentoAdministrativoCrud.DetailView.get_object`,
  `sapl/protocoloadm/views.py::DocumentoAdministrativoCrud.DetailView.get`.
- PADM-ACS-024 [observado] Na página do link, os documentos do processo aparecem em sequência,
  cada um com a posição, as datas de inclusão e de última alteração e o primeiro nome de quem as
  fez. O que está marcado como "Privado" tem o título trocado por uma tarja e não mostra o
  restante; o ícone do arquivo dele aparece sem link, como "Acesso Restrito". O link do arquivo só
  é montado para o "Público", com o código do processo. Evidência:
  `_templates/v2018/protocoloadm/documentoadministrativo_detail_link_share.html:45-60`,
  `_templates/v2018/protocoloadm/documentoadministrativo_item_detail_link_share.html:9-80`.
- PADM-ACS-025 [observado] Com o código do processo, a API entrega o arquivo de um documento de
  dentro dele que esteja "Público" e recusa o que não está (API-ARQ-018). A tela de detalhe de um
  documento de dentro não abre com o código do processo. Evidência:
  `sapl/api/views_protocoloadm.py::_DocumentoAdministrativoViewSet.get_queryset`,
  `sapl/protocoloadm/views.py::DocumentoAdministrativoCrud.DetailView.get_object`.
- PADM-ACS-026 [observado] O operador da área vê, no detalhe do documento, o endereço do link para
  copiar. Evidência:
  `_templates/v2018/protocoloadm/documentoadministrativo_item_filter.html:139-151`,
  `_templates/v2018/protocoloadm/documentoadministrativo_detail.html:32-36`.
- PADM-ACS-027 [observado] Nos dados atuais há 4 documentos com link, todos de áreas privadas e
  todos "Público": três são processos, com 94, 9 e 7 documentos dentro. Evidência:
  `sapl/protocoloadm/models.py::DocumentoAdministrativo`; consulta ao banco (executado).

### ZIP do processo

- PADM-ACS-028 [observado] `?download=<parte>` no detalhe devolve um ZIP com os arquivos
  listados nos metadados do documento: o do próprio documento, os dos documentos de dentro dele,
  recursivamente, os dos acessórios e o da matéria vinculada. A lista é refeita a cada gravação do
  documento e dividida em partes quando passa de 1 GB. Pelo link de compartilhamento, entra só o
  que a PADM-ACS-043 permite. Evidência:
  `sapl/protocoloadm/views.py::DocumentoAdministrativoCrud.DetailView.get`,
  `sapl/protocoloadm/views.py::DocumentoAdministrativoCrud.DetailView.resposta_do_zip`,
  `sapl/protocoloadm/signals.py::signal_pre_save_docadm_segmenta_download`.
- PADM-ACS-029 [retirada] Substituída por PADM-ACS-043.
- PADM-ACS-030 [retirada] Substituída por PADM-ACS-044.

### Pesquisa Textual

- PADM-ACS-031 [observado] O índice do Solr guarda todos os documentos administrativos, de todas
  as áreas, com o texto extraído do arquivo, e marca cada um com o id da área no campo `at`.
  Evidência: `cmj/search/search_indexes.py::DocumentoAdministrativoIndex`.
- PADM-ACS-032 [retirada] Substituída por PADM-ACS-041.
- PADM-ACS-033 [retirada] Substituída por PADM-ACS-048.
- PADM-ACS-034 [observado] O índice é atualizado por tarefa em fila a cada gravação do documento:
  uma troca de área só vale na busca depois de a tarefa rodar. Evidência:
  `cmj/haystack.py::CelerySignalProcessor.enqueue_save`.

### Regra única de acesso (acordada em 2026-12-09)

- PADM-ACS-038 [implementado] Quem alcança um documento administrativo: qualquer pessoa alcança
  os documentos das áreas públicas ativas; o operador, que é o usuário ligado a uma área de
  trabalho e com `protocoloadm.list_documentoadministrativo`, alcança também os documentos da sua
  área. Usuário com área e sem a permissão alcança só os das áreas públicas ativas. O campo
  `visibilidade` não entra na regra. Decisões D4 e D10. Evidência:
  `sapl/protocoloadm/services/s_documentoadministrativo.py::AcessoAosDocumentos`,
  `cmj/core/models.py::AreaTrabalhoManager`. Testes:
  `test_visiveis_traz_as_areas_publicas_ativas_e_a_do_operador`,
  `test_area_publica_inativa_nao_entra_nas_areas_alcancadas`,
  `test_operador_e_so_quem_tem_area_e_permissao`, `test_visibilidade_nao_muda_o_alcance`.
- PADM-ACS-039 [implementado] A regra fica num lugar só, o serviço do model
  (`DocumentoAdministrativo.service`, com `acesso` e `visiveis`), e a listagem, o detalhe, as
  telas ligadas ao documento, a API e a Pesquisa Textual o consultam. Decisão D11. Evidência:
  `sapl/protocoloadm/services/s_documentoadministrativo.py::DocumentoAdministrativoService`,
  `sapl/protocoloadm/views.py::DocumentoAdministrativoCrud.QuerySetContainerPrivPubMixin.get_queryset`,
  `cmj/search/views.py::CmjSearchView.build_form`. Teste:
  `test_detalhe_do_documento_responde_conforme_o_alcance`.
- PADM-ACS-040 [implementado] As telas de leitura ligadas ao documento (listas e detalhes de
  documentos do processo, tramitação, acessórios e vínculos com matéria) respondem a quem alcança
  o documento e respondem 404 a quem não alcança, sem exigir a permissão do model de cada tela.
  Criar, alterar e excluir continuam exigindo a permissão do model e a área do operador. Decisão
  D9. Evidência: `sapl/protocoloadm/views.py::DocumentoAdministrativoCrud.conferir_alcance`,
  `sapl/protocoloadm/views.py::DocumentoAdministrativoCrud.QuerySetContainerPrivPubMixin.get_queryset`,
  `sapl/protocoloadm/views.py::DocumentoAcessorioAdministrativoCrud.DetailView.get_context_data`.
  Testes: `test_lista_ligada_segue_o_alcance_do_documento`,
  `test_detalhe_ligado_segue_o_alcance_do_documento`,
  `test_lista_ligada_de_documento_publico_traz_os_registros_ao_operador`,
  `test_criacao_na_tela_ligada_exige_a_permissao_do_model` e outros do arquivo.
- PADM-ACS-041 [implementado] A Pesquisa Textual filtra pelas mesmas áreas da PADM-ACS-038: as
  públicas ativas para todos e, para o operador, também a dele. Evidência:
  `cmj/search/views.py::CmjSearchView.build_form`, `cmj/search/forms.py::CmjSearchForm.search`.
  Teste: `test_pesquisa_textual_filtra_pelas_areas_da_regra_unica`.
- PADM-ACS-042 [implementado] Na API, as rotas de documento administrativo, documento acessório,
  tramitação e anexação seguem a PADM-ACS-038; a entrega do arquivo pelo código do link e a do
  parecer vinculado a matéria (API-ARQ-018 e 024) não mudam. Evidência:
  `sapl/api/views_protocoloadm.py::_DocumentoAdministrativoViewSet.get_queryset`,
  `sapl/api/views_protocoloadm.py::RegistrosDoDocumentoAlcancadoMixin`,
  `autoapi/autoapi.py::ServicoViewSetMixin.get_queryset`. Testes:
  `test_api_de_documento_administrativo_segue_a_regra_unica`,
  `test_api_das_rotas_ligadas_segue_o_alcance_do_documento`.

### ZIP, link e gravação (acordadas em 2026-12-09)

- PADM-ACS-043 [implementado] O ZIP pedido pelo link de compartilhamento traz o arquivo do
  documento compartilhado e, dos documentos de dentro dele, só os marcados como "Público", com os
  seus acessórios; o que está dentro de um documento não público também fica de fora. Pelo acesso
  do operador da área, o ZIP traz tudo. Evidência:
  `sapl/protocoloadm/services/s_documentoadministrativo.py::ArquivosDoProcesso`,
  `sapl/protocoloadm/views.py::DocumentoAdministrativoCrud.DetailView.resposta_do_zip`. Testes:
  `test_zip_pelo_link_traz_so_documentos_publicos`,
  `test_documento_publico_dentro_de_documento_nao_publico_fica_fora_do_link`,
  `test_zip_do_operador_traz_todos_os_arquivos`,
  `test_zip_baixado_pelo_link_traz_os_arquivos_publicos` e outros do arquivo.
- PADM-ACS-044 [implementado] O ZIP é enviado em fluxo, a partir de um arquivo temporário, sem ser
  carregado inteiro em memória. Evidência:
  `sapl/protocoloadm/views.py::DocumentoAdministrativoCrud.DetailView.resposta_do_zip`. Testes:
  `test_zip_baixado_pelo_link_traz_os_arquivos_publicos`,
  `test_zip_baixado_pelo_operador_traz_todos_os_arquivos`, `test_zip_e_enviado_em_fluxo`,
  `test_parte_inexistente_do_zip_volta_ao_detalhe`.
- PADM-ACS-045 [implementado] Quem não é operador e pede o ZIP sem o código do link passa pela
  página de verificação reCAPTCHA antes de receber o arquivo; em desenvolvimento a verificação é
  dispensada, como na exportação (CORE-MFO-025). Evidência:
  `sapl/protocoloadm/views.py::DocumentoAdministrativoCrud.DetailView`. Testes:
  `test_zip_sem_o_codigo_do_link_passa_pela_verificacao`,
  `test_operador_recebe_o_zip_sem_verificacao`,
  `test_quem_chega_pelo_link_recebe_o_zip_sem_verificacao`,
  `test_em_desenvolvimento_o_zip_sai_sem_verificacao` e outros do arquivo.
- PADM-ACS-046 [implementado] O link de compartilhamento é gerado por POST, com a proteção de
  CSRF, só para documento que não está dentro de um processo; o GET com `share_create` não gera
  nada. A permissão continua individual. Decisão D6. Evidência:
  `sapl/protocoloadm/views.py::DocumentoAdministrativoCrud.DetailView.post`,
  `sapl/protocoloadm/services/s_documentoadministrativo.py::DocumentoAdministrativoService.pode_gerar_link`,
  `_templates/v2018/protocoloadm/documentoadministrativo_detail.html:22-27`. Testes:
  `test_get_com_share_create_nao_altera_o_documento`,
  `test_post_com_share_create_gera_o_link_e_marca_publico`,
  `test_link_nao_e_gerado_para_documento_dentro_de_processo`, `test_post_do_link_exige_o_token_csrf`
  e outros do arquivo.
- PADM-ACS-049 [implementado] O código do link de compartilhamento é um valor aleatório de 32
  caracteres hexadecimais, e a conferência do código informado é feita em tempo constante, na
  tela e na API. Evidência: `sapl/protocoloadm/services/s_documentoadministrativo.py::CodigoDoLink`,
  `sapl/protocoloadm/views.py::DocumentoAdministrativoCrud.DetailView.get_object`,
  `sapl/api/views_protocoloadm.py::_DocumentoAdministrativoViewSet.get_queryset`. Testes:
  `test_codigo_do_link_e_aleatorio_e_tem_32_caracteres_hexadecimais`,
  `test_conferencia_do_codigo_do_link`.
- PADM-ACS-047 [implementado] A alteração de um documento mantém a área de trabalho dele: o valor
  enviado pelo cliente não vale, e o campo não faz parte do formulário. Evidência:
  `sapl/protocoloadm/forms.py::DocumentoAdministrativoForm.Meta`,
  `sapl/protocoloadm/views.py::CriarDocumentoProtocolo.form_valid`. Testes:
  `test_formulario_do_documento_nao_tem_o_campo_de_area`,
  `test_alteracao_mantem_a_area_do_documento`, `test_criacao_pela_tela_grava_a_area_do_operador`,
  `test_criacao_a_partir_do_protocolo_grava_a_area_do_operador`.
- PADM-ACS-048 [implementado] Todo documento administrativo tem área de trabalho: o campo é
  obrigatório no model. Decisão D7. Evidência:
  `sapl/protocoloadm/models.py::DocumentoAdministrativo`,
  `sapl/protocoloadm/migrations/0002_alter_documentoadministrativo_workspace.py::Migration`. Testes:
  `test_campo_de_area_do_documento_e_obrigatorio_no_model`, `test_banco_exige_area_no_documento`,
  `test_validacao_do_model_exige_a_area`, `test_criacao_pela_tela_grava_a_area_do_operador` e outros
  do arquivo.

### API

- PADM-ACS-035 [retirada] Substituída por PADM-ACS-042.

## Riscos de segurança

Nenhum risco aberto nos itens 1 a 7 de `docs/specs/README.md`, em 2026-12-10.

- Item 1 (acesso): quem alcança cada documento é decidido num lugar só, que vale para a listagem,
  o detalhe e as telas ligadas (PADM-ACS-038 a 040); o link de compartilhamento só é gerado para
  documento fora de processo, por POST (PADM-ACS-046), e a alteração mantém a área do documento
  (PADM-ACS-047).
- Item 2 (dados pela API): as rotas do documento e dos registros ligados a ele seguem a mesma regra
  (PADM-ACS-042), e os campos retirados da API estão em API-SER-036.
- Item 3 (arquivos e volumes): o ZIP pelo link traz só os documentos marcados como "Público", é
  montado num arquivo temporário e enviado em fluxo, e quem não é operador passa pela verificação
  antes de recebê-lo (PADM-ACS-043 a 045).
- Item 4 (execução no servidor): o recorte do acesso é feito pelo ORM, e os nomes dentro do ZIP vêm
  dos registros, não da requisição (PADM-ACS-039 e 043).
- Item 5 (saídas indiretas): a Pesquisa Textual filtra pelas mesmas áreas (PADM-ACS-041), e todo
  documento tem área de trabalho, gravada no índice com ele (PADM-ACS-048).
- Item 6 (configuração alcançada): o link é gerado com a proteção de CSRF (PADM-ACS-046), e o
  código dele é aleatório e conferido em tempo constante (PADM-ACS-049).
- Item 7 (custo sem limite): o ZIP é enviado em fluxo, e quem não é operador nem chega pelo link
  passa pela verificação antes (PADM-ACS-044 e 045).

## Dúvidas

- D4. Alcance do operador de área privada (PADM-ACS-003, 010 e 032). Decidida em 2026-12-09: o
  operador alcança a área dele e as públicas (PADM-ACS-038); a listagem abre na área dele, com
  alternância para a pública.
- D5. Usuário com mais de uma área (PADM-ACS-009 e 017). Decidida em 2026-12-09: um usuário opera
  uma área só (PADM-ACS-037), e não há tratamento para mais de uma. A regra passou a valer no
  cadastro de operadores e no banco em 2026-12-16.
- D6. Geração do link de compartilhamento (PADM-ACS-020 e 021). Decidida em 2026-12-09:
  PADM-ACS-046.
- D7. Documento sem área de trabalho (PADM-ACS-033). Decidida em 2026-12-09: PADM-ACS-048.
- D8. Detalhe do parecer da Procuradoria vinculado a matéria (PADM-ACS-007). Decidida em
  2026-12-09: fica como está, fora desta tarefa.
- D9. Permissões das telas ligadas ao documento (PADM-ACS-012). Decidida em 2026-12-09:
  PADM-ACS-040.
- D10. Área pública desativada (PADM-ACS-004). Decidida em 2026-12-09: só área pública ativa conta
  como pública (PADM-ACS-038).
- D11. Regra de acesso escrita em vários lugares (PADM-ACS-001, 008, 011, 032 e 035). Decidida em
  2026-12-09: PADM-ACS-039.

## Decisões tomadas na ausência do responsável

Em 2026-12-09, o responsável aprovou as recomendações das dúvidas e pediu a execução do plano com
decisões conservadoras. As decisões abaixo foram tomadas na implementação e aguardam a conferência
dele.

- A verificação do ZIP não vale para quem chega pelo link de compartilhamento (PADM-ACS-045).
- A API passou a seguir a regra única, e o operador alcança por ela também os documentos das áreas
  públicas (PADM-ACS-042).
- Gerar o link de compartilhamento exige operar a área do documento (PADM-ACS-046).
- O código do link passou a ser aleatório, conferido em tempo constante (PADM-ACS-049).
- Quem pede o ZIP de documento que não alcança recebe 404 antes da verificação (PADM-ACS-045).
- A criação a partir do protocolo grava a área do operador (PADM-ACS-047).

## Fora do escopo

- A pesquisa em `/doc`, os filtros e o cartão: `docs/specs/protocoloadm/pesquisa-documentos.md`.
- As demais regras da API, registradas em `docs/specs/api/`.
- Protocolo, tramitação em lote, anexação em lote e documentos acessórios, a não ser no acesso às
  telas de leitura.
- No backlog do projeto: dar função de controle ao campo `visibilidade` na área pública, decisão
  futura do responsável que depende de tornar "Público" os registros atuais dela.
- No backlog do projeto: a tela de acompanhamento de documento por e-mail (PADM-ACS-013).
- No backlog do projeto: a configuração do endereço do Solr.
