# Protocolo administrativo: grupos de tipos de documento

Status: implementado
Última verificação: 2026-12-10 (branch `protocoloadm-pesquisa-documentos`, sobre o commit `b67cf84b1`)
Código principal: `sapl/protocoloadm/models.py` (`GrupoTipoDocumentoAdministrativo` e
`TipoDocumentoAdministrativo`), `sapl/protocoloadm/views.py`
(`GrupoTipoDocumentoAdministrativoCrud`, `TipoDocumentoAdministrativoCrud` e
`AreaDoOperadorNoFormMixin`), `sapl/protocoloadm/services/s_pesquisa.py` (`OpcoesDaPesquisa`),
`sapl/protocoloadm/migrations/0003_grupo_de_tipos.py`,
`sapl/protocoloadm/migrations/0004_carga_dos_grupos_de_tipos.py`, `sapl/api/views_protocoloadm.py`,
`sapl/rules/map_rules.py`, `_templates/v2018/protocoloadm/layouts.yaml`,
`_templates/v2018/menu_tabelas_auxiliares.yaml`, `cmj/v8/services/s_menu_administracao.py`
Testes: `sapl/protocoloadm/tests/test_grupos_tipos.py`
Quando ler: Antes de mexer no cadastro de tipos de documento administrativo ou nos selects agrupados
da pesquisa.

Os 174 tipos de documento administrativo não tinham agrupamento: o select de tipo da pesquisa era
uma lista só, e os menus do portal apontam para ids de tipo fixos. Esta spec cria o cadastro de
grupos de tipos, usado pela pesquisa de documentos administrativos
(`docs/specs/protocoloadm/pesquisa-documentos.md`) para agrupar os selects de tipo e os atalhos.
A proposta inicial dos grupos saiu da análise dos dados de 2026-12-09 e foi conferida pelo
responsável. As regras foram acordadas em 2026-12-09 e têm os testes citados em cada uma; as
evidências foram conferidas por leitura do código em 2026-12-10.

## Escopo

- **Model:** o grupo de tipos e a ligação do tipo com o grupo, em `sapl/protocoloadm/models.py`.
- **Telas:** o cadastro do grupo, nas tabelas auxiliares, e o campo de grupo no cadastro do tipo.
- **Carga inicial:** migration de dados com os grupos aprovados.
- **Legado tocado:** o cadastro de tipos (`TipoDocumentoAdministrativoCrud`) e o rótulo do campo
  `prioridade`.

## Regras

- PADM-GRP-001 [implementado] Um grupo de tipos pertence a uma área de trabalho e tem nome,
  descrição opcional e ordem. Duas áreas podem ter grupos de mesmo nome; na mesma área o nome não
  se repete. Evidência: `sapl/protocoloadm/models.py::GrupoTipoDocumentoAdministrativo`,
  `sapl/protocoloadm/models.py::GrupoTipoDocumentoAdministrativo.Meta`,
  `sapl/protocoloadm/models.py::GrupoTipoDocumentoAdministrativo.clean`. Testes:
  `test_grupo_tem_area_nome_descricao_opcional_e_ordem`,
  `test_nome_do_grupo_nao_se_repete_na_mesma_area`, `test_banco_recusa_nome_repetido_na_mesma_area`,
  `test_mesmo_nome_pode_existir_em_outra_area` e outros do arquivo.
- PADM-GRP-002 [implementado] Um tipo de documento tem no máximo um grupo, da mesma área de
  trabalho do tipo. Tipo sem grupo é aceito. Evidência:
  `sapl/protocoloadm/models.py::TipoDocumentoAdministrativo`,
  `sapl/protocoloadm/models.py::TipoDocumentoAdministrativo.clean`. Testes:
  `test_tipo_recusa_grupo_de_outra_area`, `test_tipo_aceita_grupo_da_mesma_area`,
  `test_tipo_sem_grupo_e_aceito`, `test_tipo_tem_no_maximo_um_grupo` e outros do arquivo.
- PADM-GRP-003 [implementado] Os grupos de uma área aparecem pela ordem e, na mesma ordem, pelo
  nome; os tipos de um grupo, pela descrição. Evidência:
  `sapl/protocoloadm/models.py::GrupoTipoDocumentoAdministrativo.Meta`,
  `sapl/protocoloadm/services/s_pesquisa.py::OpcoesDaPesquisa`. Testes:
  `test_grupos_da_area_aparecem_pela_ordem_e_pelo_nome`,
  `test_grupos_e_tipos_agrupados_seguem_a_ordem_do_grupo_e_a_descricao`.
- PADM-GRP-004 [implementado] Excluir um grupo não exclui os tipos: eles ficam sem grupo.
  Evidência: `sapl/protocoloadm/models.py::TipoDocumentoAdministrativo`. Testes:
  `test_excluir_o_grupo_deixa_os_tipos_sem_grupo`, `test_operador_exclui_grupo_da_area_dele`.
- PADM-GRP-005 [implementado] O campo `prioridade` do tipo passa a se chamar "Tipo de processo": é
  o que marca os tipos que funcionam como processo. O valor gravado não muda. Evidência:
  `sapl/protocoloadm/models.py::TipoDocumentoAdministrativo`. Testes:
  `test_prioridade_se_chama_tipo_de_processo`, `test_valor_gravado_da_prioridade_nao_muda`.
- PADM-GRP-006 [implementado] Nas telas que agrupam tipos, o tipo sem grupo aparece no grupo
  "Outros", depois dos demais. Evidência:
  `sapl/protocoloadm/services/s_pesquisa.py::OpcoesDaPesquisa`,
  `sapl/protocoloadm/services/s_pesquisa.py::OpcoesDaPesquisa.agrupados`. Testes:
  `test_tipo_sem_grupo_aparece_em_outros_depois_dos_demais`,
  `test_sem_nenhum_grupo_todos_os_tipos_ficam_em_outros`.
- PADM-GRP-007 [implementado] A carga inicial cria, em cada área, os grupos aprovados e liga a
  eles os tipos que ainda não têm grupo. Rodar de novo não duplica grupo nem troca o grupo de um
  tipo já ligado, e o tipo que não existe na base é ignorado. Evidência:
  `sapl/protocoloadm/migrations/0004_carga_dos_grupos_de_tipos.py::carregar_grupos`. Testes:
  `test_carga_inicial_cria_o_grupo_na_area_de_cada_tipo`,
  `test_carga_inicial_rodada_de_novo_nao_duplica_nem_troca_o_grupo`,
  `test_carga_inicial_nao_troca_o_grupo_ja_ligado`, `test_carga_inicial_ignora_tipo_que_nao_existe`
  e outros do arquivo.

## Requisitos de segurança

- PADM-GRP-008 [implementado] O cadastro de grupos segue o do tipo de documento: exige a permissão
  do model, e o operador só lista, cria, altera e exclui grupos da área de trabalho em que opera.
  Item da varredura: 1. Evidência: `sapl/protocoloadm/views.py::AreaDoOperadorNoFormMixin`,
  `sapl/protocoloadm/views.py::GrupoTipoDocumentoAdministrativoCrud`,
  `sapl/rules/map_rules.py::rules_group_administrativo`. Testes:
  `test_anonimo_nao_entra_no_cadastro_de_grupos`, `test_usuario_sem_a_permissao_do_model_nao_entra`,
  `test_operador_lista_so_os_grupos_da_area_dele`, `test_grupo_de_outra_area_responde_404` e outros
  do arquivo.
- PADM-GRP-009 [implementado] No cadastro do tipo, o campo de grupo só oferece os grupos da área de
  trabalho do tipo. Item da varredura: 1. Evidência:
  `sapl/protocoloadm/views.py::AreaDoOperadorNoFormMixin.get_form`,
  `sapl/protocoloadm/views.py::TipoDocumentoAdministrativoCrud`. Testes:
  `test_formulario_de_criacao_do_tipo_so_oferece_os_grupos_da_area`,
  `test_formulario_de_edicao_do_tipo_so_oferece_os_grupos_da_area`,
  `test_tipo_nao_e_criado_com_grupo_de_outra_area`,
  `test_tipo_nao_e_alterado_para_grupo_de_outra_area` e outros do arquivo.
- PADM-GRP-010 [implementado] Na API, o grupo de tipos é só de leitura e segue a regra das áreas
  do tipo de documento. Itens da varredura: 1 e 2. Evidência:
  `sapl/api/views_protocoloadm.py:31-45`. Testes:
  `test_leitura_dos_grupos_na_api_segue_as_areas_do_tipo`,
  `test_detalhe_do_grupo_na_api_segue_o_detalhe_do_tipo`,
  `test_anonimo_le_na_api_so_os_grupos_das_areas_publicas`, `test_api_dos_grupos_nao_grava`.

Itens 3 a 7 da varredura: o cadastro não tem arquivo, execução no servidor, saída indireta,
configuração nem operação cara.

## Riscos de segurança

Nenhum risco encontrado no legado alcançado, nos itens 1 a 7, em 2026-12-09.

## Dúvidas

- D1. Alcance do grupo. Decidida em 2026-12-09: por área de trabalho, como o tipo e o status.
- D2. Carga inicial. Decidida em 2026-12-09: migration de dados, idempotente (PADM-GRP-007).
- D3. Tipo sem grupo. Decidida em 2026-12-09: grupo "Outros" (PADM-GRP-006).
- D4. Ordem. Decidida em 2026-12-09: campo de ordem no grupo (PADM-GRP-003).

## Decisões tomadas na ausência do responsável

Em 2026-12-09, o responsável aprovou as recomendações das dúvidas e pediu a execução do plano com
decisões conservadoras. As decisões abaixo foram tomadas na implementação e aguardam a conferência
dele.

- A lista do cadastro de tipos passou a mostrar o grupo.
- O nome do grupo é conferido sem distinguir maiúsculas (PADM-GRP-001).
- A API do grupo é só de leitura (PADM-GRP-010).

## Fora do escopo

- Trocar os ids fixos dos menus do portal por grupos.
- Grupos compartilhados entre áreas de trabalho.
