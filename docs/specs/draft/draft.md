# Draft: a oficina de PDFs

Status: observado e implementado (cada regra traz o seu marcador)
Última verificação: 2026-12-13 (sobre o commit `96f13facb`)
Código principal: `cmj/draft/models.py`, `cmj/draft/apps.py`, `cmj/draft/migrations/0001_initial.py`,
`cmj/arq/migrations/0004_draft_em_app_proprio.py`, `sapl/api/urls.py`, `cmj/api/views_draft.py`,
`cmj/draft/tasks.py`, `cmj/draft/services/s_draft.py`, `cmj/draft/services/s_envio_draft.py`,
`cmj/draft/services/s_limpeza_draft.py`, `cmj/draft/services/s_edicao_draft.py`,
`cmj/draft/services/s_paginas_draft.py`, `cmj/draft/services/s_conversao_pdfa.py`,
`cmj/draft/services/s_conversao_documento.py`, `cmj/draft/services/s_paralelismo.py`,
`cmj/settings/draft.py`, `cmj/utils/processo_isolado.py`,
`cmj/draft/management/commands/draft_clear.py`, `cmj/api/serializers.py`,
`_frontend/v6/src/modules/draft`, `_frontend/v6/src/routers/index.js`
Testes: `cmj/draft/tests/test_app_proprio.py`, `cmj/draft/tests/test_arquitetura.py`,
`cmj/draft/tests/test_limpeza_draft.py`, `cmj/draft/tests/test_draft_miniatura.py`,
`cmj/draft/tests/test_conversao_documento.py`, `cmj/draft/tests/test_conversao_pdfa.py`,
`cmj/draft/tests/test_paginas_draft.py`, `cmj/draft/tests/test_draft_service.py`,
`cmj/arq/tests/test_arqdoc_forms.py`, `cmj/draft/tests/test_draft_envio.py`,
`cmj/utils/tests/test_processo_isolado.py`
Quando ler: Antes de mexer em `Draft`, `DraftMidia` ou conversão de documento, ou de mudar o nome
das tabelas e da task.

O Draft é a área pessoal em que o usuário reúne arquivos, converte em PDF, une, separa, gira páginas
e gera PDF/A com OCR. Um draft tem mídias em sequência, e cada mídia é um arquivo. Os PDFs prontos
são baixados ou viram documentos do arquivo (`ArqDoc`).

Quem alcança cada draft está em API-ACS-037 (`docs/specs/api/acesso.md`), que tem teste: só o dono,
inclusive nas actions. Aqui está o que cada operação faz.

O prefixo `ARQ-DFT` e os nomes que ainda trazem `arq` (tabelas, task, fila) vêm de quando o Draft
fazia parte do app `cmj.arq`, até 2026-12-13.

As regras `[observado]` vieram da leitura do código. **(executado)** marca o que também foi
conferido em memória, com as versões do ambiente (PyMuPDF 1.28.2, Pillow 13.0.0, ocrmypdf 17.13.0),
ou no banco de desenvolvimento, cópia da produção, em 2026-12-13 e só com leitura.

## Escopo

Os models `Draft` e `DraftMidia`, do app `cmj.draft`, a API `/api/draft/draft/` e
`/api/draft/draftmidia/` com as actions, a task de conversão (fila `cq_arq`), o command `draft_clear`
e a tela `/v6/draft`, do v6.

Números da base (executado): 188 drafts de 26 usuários, 48 deles sem mídia, e 635 mídias: 389
convertidas, 245 não convertidas e 1 agendada. Todas têm arquivo `.pdf`.

## Regras

### Acesso e entrada na tela

- ARQ-DFT-001 [observado] Dois grupos têm listar, detalhar, criar, alterar e excluir em `Draft` e
  `DraftMidia`: "Usuário do Draft" (66 usuários ativos, executado) e "Operador do Modulo Arq" (3),
  que tem ainda `view_`. Nenhum dos dois models é público. Evidência:
  `cmj/globalrules/map_rules.py::rules_draft_group_operador`,
  `cmj/globalrules/map_rules_arq.py::rules_arq_group_operador`.
- ARQ-DFT-002 [observado] A permissão de cada operação vem só do método HTTP e do model da rota: GET
  pede `list_` e `detail_`, POST `add_`, PATCH `change_` e DELETE `delete_`. As operações compostas
  não conferem o que criam ou apagam: enviar cria mídias só com `add_draft`, unir apaga mídias só
  com `change_draft`, e decompor cria e apaga só com `change_draftmidia`. Nos dois grupos as
  permissões vêm juntas. Evidência: `sapl/api/permissions.py::SaplModelPermissions`,
  `cmj/api/views_draft.py::_Draft.uploadfiles`, `cmj/api/views_draft.py::_Draft.unirmidias`,
  `cmj/api/views_draft.py::_DraftMidia.decompor`.
- ARQ-DFT-003 [observado] A rota `/v6/draft` entrega a página a qualquer visitante, sem login nem
  permissão. O endereço anterior, `/v6/arq/draft`, leva a ela, e a troca é feita pelo roteador do v6.
  Quem barra os dados é a API. Sem acesso, a tela mostra o botão "+", o seletor vazio e a ajuda, sem
  aviso. Evidência: `_frontend/v6/src/routers/index.js:76-90`,
  `cmj/core/urls.py::vue_urlpatterns`, `cmj/core/views.py::app_vue_view_v6`,
  `_frontend/v6/src/modules/draft/DraftManage.vue:101-107`,
  `_frontend/v6/src/modules/draft/DraftManage.vue:126-138`.
- ARQ-DFT-004 [observado] Os links para a tela estão só no v2018: o do menu direito, para quem tem
  `draft.list_draft`, e o do menu ARQ, que exige também `arq.view_arqclasse` e só existe no servidor
  que tem o arq (INFRA-PRF-022). O operador do arquivo vê os dois; o usuário do draft, só o primeiro. Evidência:
  `_templates/v2018/base_menu_right.html:7-9`,
  `_templates/v2018/navbar/navbar_restrict_arq.yaml:2-5`,
  `_templates/v2018/navbar/navbar_restrict_arq.yaml:20-22`.
- ARQ-DFT-005 [implementado] `Draft` e `DraftMidia` não estão no admin do Django: nem a equipe vê
  ali os drafts dos usuários. Evidência: `cmj/draft/apps.py::AppConfig`.

### App próprio

- ARQ-DFT-140 [implementado] `Draft` e `DraftMidia` são do app `cmj.draft`, de rótulo `draft`,
  instalado antes do `cmj.arq`. As permissões são `draft.<ação>_draft` e `draft.<ação>_draftmidia`:
  ter permissão no arq não abre o Draft. As rotas são `/api/draft/draft/` e `/api/draft/draftmidia/`.
  Evidência: `cmj/draft/apps.py::AppConfig`, `cmj/settings/apps.py::CMJ_APPS`,
  `cmj/globalrules/map_rules.py::rules_draft_group_operador`, `cmj/api/views_draft.py:37`.
- ARQ-DFT-141 [implementado] As tabelas conservam os nomes de quando os models eram do arq,
  `arq_draft` e `arq_draftmidia`, e a pasta dos arquivos também não muda. A passagem de um app ao
  outro não altera tabela. Numa base nova, as tabelas vêm das migrations do arq ou, sem ele, da
  primeira do `cmj.draft`, que só cria as que faltarem. Evidência:
  `cmj/draft/models.py::Draft.Meta`, `cmj/draft/models.py::DraftMidia.Meta`,
  `cmj/draft/migrations/0001_initial.py::cria_tabelas_que_faltam`,
  `cmj/arq/migrations/0004_draft_em_app_proprio.py::Migration`,
  `cmj/draft/models.py::draftmidia_path`.
- ARQ-DFT-142 [implementado] A passagem renomeia os tipos de conteúdo (`django_content_type`) em vez
  de criar outros: as permissões dadas a grupos e a usuários e os registros de auditoria continuam
  valendo. Se o tipo de destino já existe, porque a outra versão do código gravou ou migrou enquanto
  as duas rodavam, os registros que apontam para ele passam para o que fica. As permissões desse tipo
  repetido são apagadas: as dos grupos do projeto o `post_migrate` refaz, e a que tiver sido dada
  direto a um usuário nesse intervalo precisa ser dada de novo. Vale também ao desfazer. Evidência:
  `cmj/draft/migrations/0001_initial.py:23-55`.
- ARQ-DFT-143 [retirada] Substituída por ARQ-DFT-148.
- ARQ-DFT-148 [implementado] A API do Draft só responde em `/api/draft/`. Os endereços de quando ele era
  do arq, `/api/arq/draft/` e `/api/arq/draftmidia/`, existiram por um ciclo de deploy e respondem 404; de
  fora da rede interna, o nginx os nega como a tudo em `/api/arq/` (INFRA-ARQ-002). Nenhuma tela os pede,
  e o endereço do arquivo que a API informa é o de `/api/draft/`. Evidência: `sapl/api/urls.py:18-21`,
  `cmj/api/views_draft.py:37`, `_templates/v2018/arq/arqdoc_form.html:13-14`,
  `_templates/v2018/arq/arqdoc_bulkform.html:33-34`.
- ARQ-DFT-149 [implementado] A segunda migration do `cmj.draft` tira os tipos de conteúdo `arq.draft` e
  `arq.draftmidia`, que só existem se a versão anterior gravou ou migrou depois da passagem. O que aponta
  para eles, como a auditoria, vai para os do app `draft`, que ficam, com as permissões em uso. Evidência:
  `cmj/draft/migrations/0002_limpeza_da_troca_de_app.py:8-31`.
- ARQ-DFT-144 [implementado] A auditoria grava as alterações com o app `draft`. Os registros
  anteriores à passagem ficam com `arq`, por decisão do responsável em 2026-12-13: são cerca de 120
  mil linhas (executado), e a tela de auditoria filtra pelo model, que não mudou. Evidência:
  `cmj/core/signals_functions.py::auditlog_signal_function`, `cmj/core/forms.py::AuditLogFilterSet`,
  `cmj/draft/migrations/0001_initial.py::muda_o_app_dos_tipos`.
- ARQ-DFT-145 [observado] (executado) O `migrate` de cada versão do código deixa as permissões dos
  grupos com o app dela, e a outra versão responde 403 no Draft a quem não é superusuário. Assim:
  - Feita a passagem, a versão anterior perde o acesso até rodar o `migrate` dela, o que o `start.sh`
    faz a cada subida. Ele recria os tipos de conteúdo e as permissões do arq, que ficam sobrando, e a
    versão nova passa então a precisar do seu. Permissão dada direto a um usuário não acompanha.
  - Para desfazer a passagem, `migrate arq 0003` com a versão nova e, em seguida, `migrate` com a
    anterior.
    As duas migrations do `cmj.draft` são desfeitas junto, e a coluna `metadata` volta vazia.
  - Nenhum dos caminhos perde draft, arquivo ou auditoria. Evidência:
    `cmj/globalrules/apps.py::signal_post_migrate_update_groups_cmj.Rules._config_group`,
    `cmj/draft/migrations/0001_initial.py:50-55`, `docker/start.sh:40`.
- ARQ-DFT-146 [implementado] O arq depende do Draft, nunca o contrário: nenhum módulo do `cmj.draft`,
  nem o viewset dele, importa o `cmj.arq`, inclusive dentro de função. O arq usa o model da mídia, a
  consulta das mídias do usuário e o caminho dos arquivos, que uma migration antiga dele cita. O
  módulo dos serializers, que o viewset importa, também não alcança o arq (INFRA-PRF-007). Evidência:
  `cmj/arq/forms.py:19-20`,
  `cmj/arq/models.py:11`, `cmj/api/views_draft.py:17-35`, `cmj/api/serializers.py:21-22`.
- ARQ-DFT-147 [implementado] A task de conversão conserva o nome de quando era do arq,
  `cmj.arq.tasks.task_ocrmypdf`, e a fila `cq_arq`, e é registrada uma vez só. No deploy, a versão
  que sai e a que entra trocam mensagens por esse nome, e o worker descarta a que traz um nome que
  ele não conhece. Evidência: `cmj/draft/tasks.py:20-25`.

### Mídia, arquivo e estado

- ARQ-DFT-010 [observado] O arquivo da mídia fica em `cmj/private/draftmidia/<dono>/<draft>/<id da
  mídia com 9 dígitos>.pdf`, e o nome enviado, em `metadata.uploadedfile.name` (ARQ-DFT-039). As
  mídias anteriores a 2026-12-13 podem ter outro nome em disco, como `<id>.jpg.pdf` ou
  `<id>-p001.pdf`. Evidência: `cmj/draft/models.py::draftmidia_path`,
  `cmj/draft/services/s_envio_draft.py::EnvioAoDraft._gravar`.
- ARQ-DFT-011 [observado] O envio e as edições gravam sempre `.pdf`. Evidência:
  `cmj/draft/models.py::draftmidia_path`,
  `cmj/draft/services/s_envio_draft.py::EnvioAoDraft._gravar`,
  `cmj/draft/services/s_paginas_draft.py::PaginasDoDraft._pagina`.
- ARQ-DFT-012 [observado] As mídias são ordenadas por draft e `sequencia`, sem desempate nem
  unicidade. A ordem decide a das páginas na união. Não há sequência repetida na base (executado).
  Evidência: `cmj/draft/models.py::DraftMidia`, `cmj/draft/models.py::DraftMidia.Meta`.
- ARQ-DFT-013 [observado] O estado da conversão fica em `metadata.ocrmypdf.pdfa`: 0 (não
  convertida), 10 (agendada), 20 (em processamento) e 99 (convertida). Evidência:
  `cmj/draft/models.py::DraftMidia`.
- ARQ-DFT-014 [observado] Criar uma mídia com arquivo grava duas vezes: sem o arquivo, para obter o
  id, e com ele. O envio e a decomposição fazem isso numa transação: se a gravação do arquivo falha,
  o registro é desfeito. Só uma criação fora de transação deixaria o registro sem arquivo. Evidência:
  `cmj/draft/models.py::DraftMidia.save`,
  `cmj/draft/services/s_envio_draft.py::EnvioAoDraft._gravar`,
  `cmj/draft/services/s_paginas_draft.py::PaginasDoDraft._pagina`,
  `cmj/api/views_draft.py::_DraftMidia.decompor`.
- ARQ-DFT-015 [implementado] Excluir uma mídia tira o registro, sem renumerar as demais, e só depois
  de confirmada no banco apaga o arquivo e as imagens de página dele. A exclusão espera a edição que
  estiver em andamento no draft. Evidência: `cmj/draft/models.py::DraftMidia.delete`,
  `cmj/draft/models.py::DraftMidia._apagar_arquivo`,
  `cmj/api/views_draft.py::_DraftMidia.perform_destroy`.

### Draft: criação, título e exclusão

- ARQ-DFT-020 [implementado] Criar um draft grava a descrição enviada e o usuário da requisição como
  dono, que o cliente não escolhe nem troca depois. Evidência:
  `cmj/core/services/s_model.py::CmjServicoDoModel.preencher_auditoria`.
- ARQ-DFT-021 [implementado] A criação aceita objeto JSON ou formulário. Outro corpo, como uma
  lista, responde 400. Evidência: `cmj/api/views_draft.py::_Draft`.
- ARQ-DFT-022 [observado] A descrição passa pela limpeza global, que remove a marcação e guarda
  texto puro. Marcação enviada como entidade HTML é decodificada e gravada como tag, e o escape fica
  por conta da tela. A descrição pode ficar vazia (3 na base, executado). Evidência:
  `cmj/draft/models.py::Draft`, `sapl/base/signals.py::signal_sanitize_textfields_pre_save_signal`,
  `sapl/sanitize.py:12-26`, `sapl/sanitize.py::sanitize_html`.
- ARQ-DFT-023 [implementado] Draft sem descrição é aceito e aparece como "Draft <id>" onde o
  registro é mostrado em texto. Evidência: `cmj/draft/models.py::Draft.__str__`.
- ARQ-DFT-024 [implementado] O `Draft` não tem mais o campo `metadata`, que não tinha uso. A coluna ficou
  no banco por um deploy, porque a versão anterior ainda a consultava, e sai na segunda migration do
  `cmj.draft`. Desfazer essa migration a recria vazia. Evidência:
  `cmj/arq/migrations/0003_draft_sem_metadata.py:1-24`, `cmj/draft/models.py::Draft`,
  `cmj/draft/migrations/0002_limpeza_da_troca_de_app.py::Migration`.
- ARQ-DFT-025 [implementado] Excluir um draft tira o registro, com as mídias em cascata, tenha ou
  não mídias, e só depois de confirmado no banco apaga a pasta inteira dele. Evidência:
  `cmj/draft/models.py::Draft.delete`.
- ARQ-DFT-026 [retirada] Removida: a resposta que dizia não ser possível excluir draft com mídia
  nunca acontecia e saiu do código.
- ARQ-DFT-027 [observado] Falha ao apagar um arquivo da pasta só vai para o log: o registro sai, e o
  arquivo fica sem dono no disco. Evidência: `cmj/draft/models.py::remove_files_and_folders`.
- ARQ-DFT-028 [observado] A exclusão por consulta (`QuerySet.delete()`) apaga só os registros e
  deixa os arquivos, porque não chama o `delete()` dos models. Nenhum ponto do código faz isso com
  estes models. Evidência: `cmj/draft/models.py::Draft.delete`,
  `cmj/draft/models.py::DraftMidia.delete`.
- ARQ-DFT-029 [observado] Usuário que tem draft não pode ser excluído do banco: a relação do dono é
  protegida. Evidência: `cmj/draft/models.py::Draft`.

### Envio de arquivos

- ARQ-DFT-030 [implementado] `POST draft/<id>/uploadfiles/` recebe a lista `arquivos` e cria uma
  mídia por arquivo. Cada um é convertido e conferido numa pasta temporária e só entra no draft como
  PDF pronto: não sobra mídia pela metade nem o arquivo original. A resposta é o draft, com `falhas`
  (ARQ-DFT-041). Sem arquivo nenhum, responde 200. Evidência:
  `cmj/api/views_draft.py::_Draft.uploadfiles`, `cmj/draft/services/s_envio_draft.py::EnvioAoDraft`.
- ARQ-DFT-031 [retirada] Removida: o envio não pede nem usa mais `lastmodified`.
- ARQ-DFT-032 [implementado] Os arquivos entram no fim do draft, na ordem de texto do nome, e não na
  da seleção: `10.pdf` vem antes de `2.pdf`, e maiúsculas antes de minúsculas. O draft fica travado
  enquanto a mídia é gravada, e por isso envios simultâneos não repetem a sequência. Evidência:
  `cmj/draft/services/s_envio_draft.py::EnvioAoDraft.enviar`,
  `cmj/draft/services/s_envio_draft.py::EnvioAoDraft._gravar`.
- ARQ-DFT-033 [implementado] O tipo vem do `Content-Type` informado pelo cliente: PDF, JPG, PNG,
  ODT, DOC, DOCX, ODS, XLS, XLSX e TIFF. Os demais são recusados. Depois, o conteúdo é conferido:
  PDF tem de ser PDF, e imagem, uma imagem JPEG, PNG ou TIFF. Evidência:
  `cmj/utils/utils_files.py::TIPOS_MIDIAS_PERMITIDOS`,
  `cmj/draft/services/s_envio_draft.py::ConversorDeImagem`,
  `cmj/draft/services/s_envio_draft.py::ConversorDePdf`.
- ARQ-DFT-034 [implementado] JPG e PNG viram um PDF de uma página no tamanho físico da imagem, pela
  resolução dela. Evidência: `cmj/draft/services/s_envio_draft.py::ConversorDeImagem`.
- ARQ-DFT-035 [implementado] TIFF vira um PDF com uma página por quadro, no tamanho físico da imagem
  e na orientação marcada nela, com extensão `.tif`, `.tiff` ou outra. Conferido com as compressões
  usuais de digitalização (executado); TIFF com Zstandard ou LZMA é recusado. Evidência:
  `cmj/draft/services/s_envio_draft.py::ConversorDeImagem`.
- ARQ-DFT-036 [implementado] Documento de texto e planilha são convertidos pelo LibreOffice dentro
  da requisição, com limite de 120 s por arquivo, para PDF com imagens a 150 DPI, estrutura marcada
  e sumário. O filtro é sempre o do editor de texto, também para planilha. Campos de data e hora do
  documento saem no fuso da aplicação. A mídia fica no estado 0, embora o pedido ao LibreOffice seja
  de PDF/A-2. Evidência: `cmj/draft/services/s_envio_draft.py::EnvioAoDraft.from_settings`,
  `cmj/draft/services/s_conversao_documento.py::ConversorDeDocumento`.
- ARQ-DFT-037 [implementado] Se a conversão de um documento demora demais, falha ou não está
  disponível, o arquivo não entra no draft, e a resposta diz o motivo. O LibreOffice e os processos
  que ele criou são encerrados no fim da conversão, no estouro do tempo e quando o servidor
  interrompe a requisição. O detalhe técnico vai para o log. Evidência:
  `cmj/draft/services/s_envio_draft.py::EnvioAoDraft.enviar`,
  `cmj/draft/services/s_conversao_documento.py::ConversorDeDocumento._executar`,
  `cmj/utils/processo_isolado.py::ProcessoComPrazo`.
- ARQ-DFT-038 [implementado] O PDF convertido só é aceito se abre e tem ao menos uma página. Cada
  conversão usa uma pasta temporária e um perfil do LibreOffice próprios, apagados ao fim, e por
  isso conversões simultâneas não interferem. A extensão do nome enviado não precisa bater com o
  tipo. Evidência: `cmj/draft/services/s_envio_draft.py::EnvioAoDraft._enviar`,
  `cmj/draft/services/s_conversao_documento.py::ConversorDeDocumento.converter`,
  `cmj/draft/services/s_conversao_documento.py::ConversorDeDocumento._conferir`.
- ARQ-DFT-039 [implementado] O nome enviado é preservado. O de arquivo convertido (imagem, documento
  ou planilha) ganha `.pdf` no fim: `ata.docx` aparece como `ata.docx.pdf`. Evidência:
  `cmj/draft/services/s_envio_draft.py::EnvioAoDraft._nome`.
- ARQ-DFT-040 [implementado] PDF que não abre, que não tem páginas, em que alguma página não abre ou
  que pede senha para abrir é recusado no envio. O que tem senha só de permissões é aceito. As
  mídias enviadas antes desta regra continuam no draft: há 6 com 0 páginas na base (executado).
  Evidência: `cmj/draft/services/s_envio_draft.py::ConversorDePdf`.
- ARQ-DFT-041 [implementado] A falha de um arquivo não impede os outros. A resposta traz em `falhas`
  uma mensagem por arquivo que ficou de fora, com o nome e o motivo. Se nenhum entrou, é 400 com
  essas mensagens. Evidência: `cmj/api/views_draft.py::_Draft.uploadfiles`,
  `cmj/draft/services/s_envio_draft.py::ResultadoDoEnvio`,
  `cmj/draft/services/s_envio_draft.py::EnvioAoDraft.enviar`.
- ARQ-DFT-042 [implementado] Cada arquivo enviado tem até 500 MB, cada PDF, até 3.000 páginas,
  inclusive o que resulta da união, e cada draft, até 2.000 arquivos, inclusive os que resultam da
  decomposição. Acima disso, 400 com o motivo. Os tetos ficam acima do maior uso medido na base: 212
  MB, 1.275 páginas e 1.276 mídias (executado). Valem ainda os limites gerais: 4 GB por requisição
  no nginx, 1.000 arquivos no Django e 300 s no gunicorn. Evidência:
  `cmj/draft/services/s_edicao_draft.py::LimiteDoDraft`, `docker/nginx/cmj_docker.conf:12`,
  `cmj/settings/medias.py:46-53`, `docker/start_gunicorn.sh:8`.
- ARQ-DFT-043 [implementado] O PDF traz só o que está dentro do documento: vínculo para arquivo ou
  endereço externo não é carregado. O LibreOffice roda num processo isolado pelo kernel (Landlock),
  que só lê as bibliotecas do sistema, só grava na pasta temporária da conversão e não recebe as
  variáveis de ambiente da aplicação. Quando a aplicação roda como root, ele roda com um usuário sem
  privilégio. O perfil também recusa vínculos, macros e conteúdo ativo e não tem saída para a rede.
  Nas versões do recurso a partir da 4, o kernel também impede conexão TCP; nas anteriores, a rede
  depende do perfil (conferido nas duas situações, com 35 variações de vínculo). O resultado só é
  aceito se é um arquivo comum, e é conferido numa cópia que o processo não alcança. Sem o
  isolamento no kernel ou no container, a conversão é recusada, com o motivo no log. Evidência:
  `cmj/utils/processo_isolado.py:1-226`,
  `cmj/draft/services/s_conversao_documento.py::PerfilDoLibreOffice`,
  `cmj/draft/services/s_conversao_documento.py::ConversorDeDocumento`.

### Unir, decompor, girar e excluir página

- ARQ-DFT-050 [implementado] Unir junta todas as mídias do draft, na ordem da sequência, na
  primeira, que mantém o id, vai à sequência 1 e volta ao estado 0. O nome passa a ser o título do
  draft, sem os caracteres que não cabem em nome de arquivo. As demais são excluídas com os
  arquivos. Evidência: `cmj/api/views_draft.py::_Draft.unirmidias`,
  `cmj/draft/services/s_paginas_draft.py::PaginasDoDraft.unir`,
  `cmj/draft/services/s_paginas_draft.py::PaginasDoDraft._nome_do_unido`.
- ARQ-DFT-051 [observado] Unir um draft com nenhuma ou uma mídia não altera nada e responde 200.
  Evidência: `cmj/api/views_draft.py::_Draft.unirmidias`.
- ARQ-DFT-052 [implementado] Unir, decompor, girar, excluir página e padronizar são recusados, com
  409, o nome do arquivo e o motivo, se alguma mídia não tem arquivo em disco, não é PDF, não abre,
  pede senha para abrir ou tem um erro que impede a operação. Nada é alterado. Unir e decompor
  tentam antes com o PDF regravado, o que resolve referência quebrada. Evidência:
  `cmj/draft/services/s_paginas_draft.py::PdfDaMidia`, `cmj/api/views_draft.py::EdicaoDeDraftMixin`.
- ARQ-DFT-053 [implementado] Decompor troca a mídia por uma nova para cada página, com 1 página,
  estado 0 e o nome `<nome>-pNNN.pdf`, e exclui a original. As páginas ocupam o lugar da original, e
  as mídias seguintes avançam só o necessário. Cada mídia nova tem arquivo próprio, com o id dela.
  Camada oculta continua oculta. PDF de uma página fica como está. A resposta traz a última criada.
  Evidência: `cmj/api/views_draft.py::_DraftMidia.decompor`,
  `cmj/draft/services/s_paginas_draft.py::PaginasDoDraft.decompor`,
  `cmj/draft/services/s_paginas_draft.py::PaginasDoDraft._pagina`,
  `cmj/draft/services/s_paginas_draft.py::PdfDaMidia.uma_pagina`.
- ARQ-DFT-054 [retirada] Substituída por ARQ-DFT-052.
- ARQ-DFT-055 [implementado] Girar soma `angulo` (padrão 90) à rotação da página `page` (padrão 1),
  apaga as imagens de página e volta a mídia ao estado 0. Evidência:
  `cmj/api/views_draft.py::_DraftMidia.rotate`,
  `cmj/draft/services/s_paginas_draft.py::GirarPagina`,
  `cmj/draft/services/s_paginas_draft.py::PaginasDoDraft`,
  `cmj/draft/services/s_edicao_draft.py::TrocaDeArquivo.aplicar`.
- ARQ-DFT-056 [implementado] Girar e excluir página respondem 400, com a mensagem e sem alterar o
  arquivo, quando `page` não é uma página do PDF, quando `angulo` não é múltiplo de 90 e quando um
  dos dois não é número. Evidência: `cmj/api/views_draft.py::_DraftMidia._inteiro`,
  `cmj/draft/services/s_paginas_draft.py::GirarPagina`,
  `cmj/draft/services/s_paginas_draft.py::PaginaPedida`.
- ARQ-DFT-057 [implementado] `delete_page` tira do PDF só a página pedida, por PATCH, e atualiza a
  contagem. `page` é obrigatório. A única página de um arquivo não é excluída: a resposta é 400, e o
  caminho é apagar a mídia. Evidência: `cmj/api/views_draft.py::_DraftMidia.delete_page`,
  `cmj/draft/services/s_paginas_draft.py::ExcluirPagina`,
  `cmj/draft/services/s_paginas_draft.py::PaginasDoDraft`.
- ARQ-DFT-058 [implementado] Girar, excluir página e padronizar em A4 mantêm o sumário, o título e
  os demais metadados do PDF. Unir junta os sumários e põe o título do draft. Decompor não leva
  sumário. Um sumário malformado é descartado sem impedir a operação. Evidência:
  `cmj/draft/services/s_paginas_draft.py::Sumario`,
  `cmj/draft/services/s_paginas_draft.py::GirarPagina`,
  `cmj/draft/services/s_paginas_draft.py::ExcluirPagina`,
  `cmj/draft/services/s_paginas_draft.py::PaginasDoDraft`.
- ARQ-DFT-059 [implementado] As edições de um draft entram em fila: cada uma trava o draft e relê as
  mídias, e uma falha no meio desfaz o que ela gravou no banco. O PDF novo é gravado ao lado, com
  nome próprio de cada operação, e só no último passo toma o lugar do anterior, de uma vez. Arquivo
  de mídia excluída só é apagado depois da confirmação no banco. Evidência:
  `cmj/draft/services/s_edicao_draft.py::EdicaoDoDraft`,
  `cmj/draft/services/s_edicao_draft.py::TrocaDeArquivo`,
  `cmj/draft/services/s_paginas_draft.py::PaginasDoDraft._substituir`,
  `cmj/draft/models.py::DraftMidia.delete`.
- ARQ-DFT-060 [implementado] Converter, decompor, girar ou excluir página de mídia inexistente ou de
  outro usuário responde 404. Se a mídia some entre a busca e a trava, 409. Evidência:
  `cmj/api/views_draft.py::_DraftMidia._editar`, `cmj/api/views_draft.py::_DraftMidia.decompor`,
  `cmj/api/views_draft.py::_DraftMidia.pdf2pdfa`,
  `cmj/draft/services/s_edicao_draft.py::EdicaoDoDraft.abrir`.
- ARQ-DFT-061 [implementado] Unir, decompor, girar, excluir página, padronizar e pedir conversão são
  recusados, com 409 e o nome do arquivo, quando alguma das mídias envolvidas está em conversão (10
  ou 20). Excluir a mídia ou o draft continua permitido. Evidência:
  `cmj/draft/services/s_edicao_draft.py::EdicaoDoDraft.conferir`,
  `cmj/api/views_draft.py::EdicaoDeDraftMixin`,
  `cmj/draft/services/s_conversao_pdfa.py::PedidosDeConversao`.
- ARQ-DFT-062 [implementado] As mesmas operações respondem 409 pedindo confirmação quando um dos
  PDFs tem assinatura digital, que seria perdida. A resposta traz `message` e `confirmar`; repetir o
  pedido com `confirma=1` prossegue. A assinatura é reconhecida pelo intervalo assinado que ainda
  corresponde ao arquivo. Evidência: `cmj/draft/services/s_edicao_draft.py::AssinaturaDigital`,
  `cmj/draft/services/s_edicao_draft.py::EdicaoDoDraft.conferir`,
  `cmj/api/views_draft.py::EdicaoDeDraftMixin`,
  `cmj/draft/services/s_conversao_pdfa.py::PedidosDeConversao`.
- ARQ-DFT-063 [implementado] Decompor roda inteiro na requisição e grava cada página duas vezes no
  banco. Um PDF de 1.275 páginas levou 89 s no ambiente de desenvolvimento, e a união das páginas,
  13 s (executado); o limite da requisição é de 300 s. Se é interrompido, o draft fica como estava,
  e os arquivos das páginas já gravadas sobram na pasta até ele ser excluído. Evidência:
  `cmj/draft/services/s_paginas_draft.py::PaginasDoDraft.decompor`, `docker/start_gunicorn.sh:8`,
  `cmj/draft/services/s_paginas_draft.py::PaginasDoDraft._pagina`,
  `cmj/draft/models.py::DraftMidia.save`.
- ARQ-DFT-064 [implementado] `padronizar_a4` põe cada página da mídia numa folha A4, em pé ou
  deitada como ela aparece, com o recorte e a rotação que tiver. A página maior é reduzida até caber
  inteira, sem corte nem distorção; a menor fica centralizada, sem ampliar. A página que já é A4,
  com folga de 3 pontos, fica como está, e, se todas são, nada muda, nem o estado da conversão.
  Evidência: `cmj/api/views_draft.py::_DraftMidia.padronizar_a4`,
  `cmj/draft/services/s_paginas_draft.py::Encaixe`,
  `cmj/draft/services/s_paginas_draft.py::PadronizarEmA4`.
- ARQ-DFT-065 [implementado] Padronizar muda só o encaixe: o conteúdo da página vira um objeto
  desenhado na folha nova, no mesmo PDF. As imagens ficam com todos os pixels, e o arquivo pode
  continuar grande em megabytes. Texto e desenho continuam vetoriais; camadas ocultas continuam
  ocultas; links, sumário e destinos são levados para a nova posição. O destino com nome leva à
  página certa, mas não ao ponto exato. Anotações e campos de formulário passam a ser conteúdo, e as
  marcas de acessibilidade são descartadas. As conversões rápida e básica mantêm os pixels das
  imagens; a forçada e a compacta redesenham a página a 300 DPI. Evidência:
  `cmj/draft/services/s_paginas_draft.py::PadronizarEmA4`,
  `cmj/draft/services/s_conversao_pdfa.py::PaginaEmImagem`.
- ARQ-DFT-066 [implementado] A resposta do envio traz em `grandes` os ids das mídias com página de
  área maior que uma vez e meia a do A4. Carta e ofício ficam abaixo disso. Evidência:
  `cmj/api/views_draft.py::_Draft.uploadfiles`,
  `cmj/draft/services/s_envio_draft.py::EnvioAoDraft.enviar`,
  `cmj/draft/services/s_paginas_draft.py::PadronizarEmA4.tem_pagina_grande`.
- ARQ-DFT-067 [implementado] Unir pede confirmação, com 409, quando um dos PDFs tem camada oculta,
  porque ela ficaria visível no PDF unido. Evidência:
  `cmj/draft/services/s_paginas_draft.py::PaginasDoDraft.unir`,
  `cmj/draft/services/s_paginas_draft.py::PdfDaMidia.tem_camada_oculta`,
  `cmj/draft/services/s_edicao_draft.py::CamadaOculta`.

### Conversão para PDF/A

- ARQ-DFT-070 [implementado] Converter o draft agenda (10) as mídias no estado 0 e dispara uma task,
  no modo básico, com todas elas. As dos outros estados ficam de fora. Sem nenhuma no estado 0, nada
  vai para a fila. Evidência: `cmj/api/views_draft.py::_Draft.pdf2pdfa`,
  `cmj/draft/services/s_conversao_pdfa.py::PedidosDeConversao`.
- ARQ-DFT-071 [implementado] Converter uma mídia a agenda no modo pedido (rápida, básica, forçada ou
  compacta), mesmo que já esteja convertida. Evidência:
  `cmj/api/views_draft.py::_DraftMidia.pdf2pdfa`,
  `cmj/draft/services/s_conversao_pdfa.py::PedidosDeConversao.agendar`.
- ARQ-DFT-072 [observado] A task vai para a fila `cq_arq` e roda a partir de 5 s depois do pedido,
  quando há processo livre. Na produção, o nó atende duas por vez em todo o portal, e as mídias de
  uma task vão uma após a outra. Com `DEBUG` fora do container, roda na própria requisição.
  Evidência: `cmj/api/views_draft.py::EdicaoDeDraftMixin.pedidos_de_conversao`,
  `cmj/draft/tasks.py:14-25`, `docker/start_celery.sh:76`.
- ARQ-DFT-073 [observado] Os processos do OCR por mídia (`-j`) dependem da entrada. Pelo draft, vêm
  da configuração do Draft: 4, ou 8 para quem é do grupo "Operador do Modulo Arq"; com mais de um
  grupo configurado, vale o maior número. Pela mídia, 4 para todos (16 com `DEBUG`). Evidência:
  `cmj/settings/draft.py:1-6`, `cmj/draft/services/s_paralelismo.py::ParalelismoDaConversao`,
  `cmj/api/views_draft.py::_Draft.pdf2pdfa`, `cmj/api/views_draft.py::_DraftMidia.pdf2pdfa`.
- ARQ-DFT-074 [implementado] A task só converte a mídia que encontra no estado 10. A apagada, a
  cancelada e a que está em outro estado são puladas. Ao começar, grava 20 e a hora. Evidência:
  `cmj/draft/services/s_conversao_pdfa.py::ConversaoParaPdfA.converter`,
  `cmj/draft/services/s_conversao_pdfa.py::ConversaoParaPdfA._iniciar`,
  `cmj/draft/services/s_edicao_draft.py::SituacaoDaConversao.iniciar`.
- ARQ-DFT-075 [implementado] Os modos são: **rápida**, só o ocrmypdf, sem reconhecer texto;
  **básica**, que antes refaz o PDF e reconhece texto só nas páginas que não o têm; **forçada**, que
  redesenha cada página como imagem, no mesmo tamanho, e reconhece todas; **compacta**, que faz o
  OCR sobre as imagens em cinza e depois as troca por versões em preto e branco. Todos geram PDF/A-2
  em português. O desenho é a 300 DPI, ou menos na página que passaria de 60 milhões de
  pixels, cerca de 1,7 vez a área do A2. As páginas em imagem são gravadas em disco de poucas em
  poucas, e a memória não cresce com o documento. Evidência:
  `cmj/draft/services/s_conversao_pdfa.py::Ocrmypdf`,
  `cmj/draft/services/s_conversao_pdfa.py::PaginaEmImagem`,
  `cmj/draft/services/s_conversao_pdfa.py::PdfDeImagens`,
  `cmj/draft/services/s_conversao_pdfa.py::ConversaoCompacta`.
- ARQ-DFT-076 [implementado] Todos os modos invalidam assinatura digital, com confirmação
  (ARQ-DFT-062), e descartam anexos e campos de formulário, cujo valor fica só como texto da página.
  Forçada e compacta descartam também o sumário e os links. A básica mantém o sumário, o título, o
  autor, o assunto e as palavras-chave. PDF com camada oculta não é refeito pela básica, para ela
  não aparecer. Evidência: `cmj/draft/services/s_conversao_pdfa.py::Ocrmypdf`,
  `cmj/draft/services/s_conversao_pdfa.py::ConversaoBasica`,
  `cmj/draft/services/s_conversao_pdfa.py::ConversaoForcada`.
- ARQ-DFT-077 [implementado] A conversão trabalha numa cópia. Só com o ocrmypdf terminando sem erro
  e o resultado com as mesmas páginas a mídia vai a 99. Nos outros casos o arquivo fica intacto, a
  mídia volta a 0 e o motivo, em texto para o usuário, fica em `metadata.ocrmypdf.motivo`. O detalhe
  técnico vai para o log. Evidência: `cmj/draft/services/s_conversao_pdfa.py::Ocrmypdf`,
  `cmj/draft/services/s_conversao_pdfa.py::ConversaoParaPdfA`.
- ARQ-DFT-078 [implementado] No modo compacto, a falha de qualquer das duas passagens do ocrmypdf
  conta como falha da conversão. Evidência:
  `cmj/draft/services/s_conversao_pdfa.py::ConversaoCompacta.gerar`,
  `cmj/draft/services/s_conversao_pdfa.py::Ocrmypdf.rodar`.
- ARQ-DFT-079 [retirada] Removida: as imagens da conversão compacta ficam na pasta temporária,
  apagada ao fim.
- ARQ-DFT-080 [implementado] Ao concluir, `metadata.ocrmypdf` guarda o estado 99 e o modo usado. Nas
  mídias convertidas antes de 2026-12-13 não há modo, e sobram `hash_code`, `lastmodified` e `size`,
  sem uso. Evidência: `cmj/draft/services/s_edicao_draft.py::SituacaoDaConversao.concluir`,
  `cmj/draft/services/s_edicao_draft.py::SituacaoDaConversao._gravar`.
- ARQ-DFT-081 [implementado] Cancelar devolve a 0 as mídias agendadas e as que estão em
  processamento. A conversão em curso vai até o fim no servidor, e o resultado dela é descartado. Se
  a mídia é agendada de novo em outro modo, vale o último pedido. Evidência:
  `cmj/draft/services/s_conversao_pdfa.py::PedidosDeConversao.cancelar`,
  `cmj/draft/services/s_conversao_pdfa.py::ConversaoParaPdfA._entregar`,
  `cmj/draft/services/s_conversao_pdfa.py::ConversaoParaPdfA._mesmo_pedido`,
  `cmj/draft/services/s_edicao_draft.py::SituacaoDaConversao.agendar`.
- ARQ-DFT-082 [implementado] A conversão que não vai mais terminar, por queda do servidor, deploy ou
  perda da fila, volta a 0 com o motivo: em processamento, 10 minutos depois do limite de tempo
  dela; na fila, depois de 24 horas. A verificação é feita no começo de cada task e no
  `draft_clear`. Pedido sem hora legível começa a contar na primeira verificação. Erro numa mídia
  não impede a verificação das outras. Falha numa mídia não para as outras do lote, e, se a fila não
  responde, nada fica agendado. Evidência:
  `cmj/draft/services/s_edicao_draft.py::SituacaoDaConversao`,
  `cmj/draft/services/s_conversao_pdfa.py::ConversoesParadas`,
  `cmj/draft/services/s_conversao_pdfa.py::ConversaoParaPdfA.converter`,
  `cmj/draft/services/s_conversao_pdfa.py::PedidosDeConversao`,
  `cmj/draft/tasks.py::task_ocrmypdf_function`,
  `cmj/draft/management/commands/draft_clear.py::Command.handle`.
- ARQ-DFT-083 [implementado] Cada conversão tem limite de 10 minutos mais 10 segundos por página,
  somadas as passagens do ocrmypdf. Depois dele, o ocrmypdf e os processos que criou são encerrados.
  Na base, de 11.213 conversões concluídas, metade levou até 13 s, 99,9% até 205 s, e a maior
  legítima, de 1.275 páginas, cerca de 1 hora (executado na auditoria, em 2026-12-13). O ocrmypdf
  ainda deixa sem texto a página que passa de 180 s de OCR, só com aviso no log. Evidência:
  `cmj/draft/services/s_edicao_draft.py::SituacaoDaConversao.tempo_limite`,
  `cmj/draft/services/s_conversao_pdfa.py::Ocrmypdf`,
  `cmj/utils/processo_isolado.py::ProcessoComPrazo`.
- ARQ-DFT-084 [implementado] O resultado só entra no draft se a mídia ainda está no mesmo pedido e
  com o mesmo arquivo. Mídia apagada durante a conversão não volta. Se o arquivo foi regravado nesse
  tempo, como na anonimização, o resultado é descartado e a mídia volta a 0 com o motivo. A task
  grava só o `metadata`. Evidência:
  `cmj/draft/services/s_conversao_pdfa.py::ConversaoParaPdfA._entregar`,
  `cmj/draft/services/s_conversao_pdfa.py::ConversaoParaPdfA._mesmo_pedido`,
  `cmj/draft/services/s_edicao_draft.py::SituacaoDaConversao._gravar`.
- ARQ-DFT-085 [implementado] Só PDF é convertido: com outro conteúdo, a mídia volta a 0 com o
  motivo, e o arquivo fica como está. Evidência:
  `cmj/draft/services/s_conversao_pdfa.py::ConversaoParaPdfA._gerar`,
  `cmj/draft/services/s_conversao_pdfa.py::ConversaoParaPdfA._paginas`.
- ARQ-DFT-086 [retirada] Substituída por ARQ-DFT-061 e ARQ-DFT-084.
- ARQ-DFT-087 [implementado] A troca do arquivo é de uma vez só: o resultado é copiado ao lado, com
  nome próprio, e renomeado por cima. Em nenhum momento a mídia fica sem arquivo. Evidência:
  `cmj/draft/services/s_conversao_pdfa.py::ConversaoParaPdfA._entregar`,
  `cmj/draft/services/s_edicao_draft.py::TrocaDeArquivo`.

### Zip

- ARQ-DFT-090 [implementado] O zip traz o arquivo atual de todas as mídias, em qualquer estado, na
  ordem da sequência e sem compressão. Chama-se `<título em slug>.zip`, ou `<id>.zip` sem título.
  Draft sem mídia gera zip vazio. É montado num arquivo temporário e enviado aos poucos, sem ocupar
  a memória, e o download fica no log de acesso a arquivos. Evidência:
  `cmj/api/views_draft.py::_Draft.zipfile`, `cmj/draft/services/s_paginas_draft.py::ZipDoDraft`.
- ARQ-DFT-091 [implementado] Nomes repetidos no zip, sem diferenciar maiúsculas, ganham um número:
  `ata.pdf`, `ata (2).pdf`. A mídia sem arquivo em disco fica de fora e é relacionada em "arquivos
  que faltaram.txt", dentro do zip. Evidência: `cmj/draft/services/s_paginas_draft.py::ZipDoDraft`.

### Rotas geradas da API

- ARQ-DFT-095 [retirada] Substituída por API-ACS-037: a mídia só é criada pelo envio e só muda pelas
  actions.
- ARQ-DFT-096 [retirada] Removida: não há mais como gravar mídia sem `metadata`.
- ARQ-DFT-097 [retirada] Removida: a mídia não troca de arquivo nem de draft pela API.

### Tela do v6

- ARQ-DFT-100 [acordado] O botão "+" cria o draft "New Draft <data e hora>" e recarrega o seletor,
  sem selecionar o novo. O seletor segue a ordem de criação. Evidência:
  `_frontend/v6/src/modules/draft/DraftManage.vue:126-138`,
  `_frontend/v6/src/components/selects/ModelSelect.vue:62-75`,
  `_frontend/v6/src/stores/SyncStore.js:113`.
- ARQ-DFT-101 [acordado] O título é gravado quando o campo muda, sem mensagem de sucesso; a falha é
  avisada. Evidência: `_frontend/v6/src/modules/draft/DraftManage.vue:160-174`.
- ARQ-DFT-102 [acordado] Soltar ou escolher arquivos inicia o envio na hora. Enquanto ele anda, a
  zona de envio avisa e não aceita outro, mesmo que outro draft seja escolhido. No fim, a tela
  mostra um aviso para cada arquivo que ficou de fora, com o nome e o motivo, e recarrega a lista se
  o draft do envio ainda é o escolhido. Se a resposta não chega, avisa que parte dos arquivos pode
  ter entrado e recarrega a lista. Conferido no navegador, com a API simulada. O v6 não tem testes
  automatizados. Evidência: `_frontend/v6/src/components/utils/DropZone.vue:80-151`,
  `_frontend/v6/src/modules/draft/DraftManage.vue:140-142`,
  `_frontend/v6/src/modules/draft/DraftManage.vue:144-147`.
- ARQ-DFT-103 [observado] As mídias aparecem em grade paginada, 4 por 3 no início e até 12 por 100,
  mas a API entrega no máximo 100 por página. A escolha não é guardada. Evidência:
  `_frontend/v6/src/modules/draft/DraftManageList.vue:17-36`,
  `_frontend/v6/src/modules/draft/DraftManageList.vue:133-134`,
  `_frontend/v6/src/modules/draft/DraftManageList.vue:205-210`,
  `sapl/api/pagination.py::StandardPagination`.
- ARQ-DFT-104 [acordado] O cartão mostra a imagem da página escolhida, o nome, o tamanho e um
  círculo: verde (99), amarelo, "Conversão Agendada" (10) ou "Convertendo" (20), ou vermelho (0).
  Quando a última conversão falhou, mostra o motivo. Conferido no navegador, com a API simulada; o
  v6 não tem testes automatizados. Evidência:
  `_frontend/v6/src/modules/draft/DraftMidia.vue:110-167`,
  `_frontend/v6/src/modules/draft/DraftMidia.vue:193-205`.
- ARQ-DFT-105 [acordado] A mídia convertida mostra "PDF/A-2b com OCR", ou "sem OCR" quando foi pela
  rápida. A convertida antes de o modo ser guardado mostra só "PDF/A-2b". Evidência:
  `_frontend/v6/src/modules/draft/DraftMidia.vue:209-213`.
- ARQ-DFT-106 [acordado] Enquanto há mídia em 10 ou 20 na página mostrada, a lista é consultada a
  cada 5 s, com um pedido só. Falha passageira espaça as consultas até 1 minuto; sem sessão ou sem
  acesso, elas param e a tela avisa. A resposta de um pedido anterior é ignorada, e trocar de draft
  não mistura as listas. Não há aviso por WebSocket. Conferido no navegador, com a API simulada.
  Evidência: `_frontend/v6/src/modules/draft/DraftManageList.vue:166-187`,
  `_frontend/v6/src/modules/draft/DraftManageList.vue:189-202`,
  `_frontend/v6/src/modules/draft/DraftManageList.vue:205-210`,
  `cmj/painelset/signals_sync_refresh.py:14-22`.
- ARQ-DFT-107 [acordado] Com a mídia em 10 ou 20, ou com uma ação dela em andamento, o menu some e
  os botões de girar ficam desligados; no segundo caso, o cartão mostra "Aguarde...". Os botões de
  excluir, parar, converter e unir da barra ficam desligados durante uma ação do draft; o de baixar o
  zip e o de atualizar a lista, não. Depois da ação concluída a lista é relida; a que falha ou não é
  confirmada não a relê. Conferido no navegador, com a API simulada. Evidência:
  `_frontend/v6/src/modules/draft/DraftMidia.vue:26-34`,
  `_frontend/v6/src/modules/draft/DraftManageList.vue:216-228`,
  `_frontend/v6/src/modules/draft/DraftManageList.vue:230-240`,
  `_frontend/v6/src/modules/draft/DraftMidia.vue:128-154`,
  `_frontend/v6/src/modules/draft/DraftManageList.vue:44-92`.
- ARQ-DFT-108 [acordado] Excluir o draft, apagar a mídia e excluir página pedem confirmação. As
  outras edições, só quando há assinatura digital ou camada oculta (ARQ-DFT-062 e 067). Nenhuma
  dessas operações pode ser desfeita. Evidência:
  `_frontend/v6/src/modules/draft/acoesDoDraft.js:27-47`,
  `_frontend/v6/src/modules/draft/acoesDoDraft.js:49-58`,
  `_frontend/v6/src/modules/draft/DraftManageList.vue:254-263`,
  `_frontend/v6/src/modules/draft/DraftMidia.vue:235-237`.
- ARQ-DFT-109 [acordado] Quando uma ação falha, a tela mostra a mensagem do servidor (`message`,
  `detail` ou a lista), ou um texto padrão quando não há mensagem, como no erro 500 e na falha de
  rede. Evidência: `_frontend/v6/src/modules/draft/acoesDoDraft.js:11-16`,
  `_frontend/v6/src/modules/draft/acoesDoDraft.js:21-23`.
- ARQ-DFT-110 [implementado] O endereço da miniatura leva a versão do arquivo (`versao`), que a API
  informa em `arquivo_versao`: a data de modificação do arquivo, ou 0 sem arquivo em disco. Girar,
  unir e converter regravam o arquivo, e a tela pede a imagem nova; enquanto ele não muda, o
  endereço é o mesmo. O servidor não lê o parâmetro. Não se usa hora corrente no endereço, nem o
  parâmetro `u`, que o portal recusa (API-ACS-050). A imagem desenhada de um arquivo que mudou nesse
  meio-tempo não é guardada. Evidência:
  `cmj/api/serializers.py::DraftMidiaSerializer.get_arquivo_versao`,
  `_frontend/v6/src/modules/draft/DraftMidia.vue:116-116`,
  `cmj/draft/services/s_edicao_draft.py::TrocaDeArquivo.aplicar`,
  `sapl/api/mixins.py::ResponseFileMixin.response_pagepdftoimage`.
- ARQ-DFT-111 [acordado] A ajuda da tela descreve os formatos aceitos, as três cores do círculo, o
  prazo de 30 dias e cada opção do menu da mídia, com a diferença entre os quatro modos de
  conversão. Evidência: `_frontend/v6/src/modules/draft/DraftHelp.vue:11-40`.
- ARQ-DFT-112 [acordado] O nome da mídia, o tamanho e o estado são mostrados no cartão como texto. O
  v6 não tem testes automatizados. Evidência:
  `_frontend/v6/src/modules/draft/DraftMidia.vue:15-18`,
  `_frontend/v6/src/modules/draft/DraftMidia.vue:150-167`.
- ARQ-DFT-113 [acordado] Depois de um envio com página grande (ARQ-DFT-066), a tela pergunta uma vez
  se é para padronizar em A4; com a confirmação, padroniza os arquivos enviados que têm página
  grande. A mesma operação está no menu de cada mídia. Conferido no navegador, com a API simulada.
  Evidência: `_frontend/v6/src/modules/draft/DraftManage.vue:144-147`,
  `_frontend/v6/src/modules/draft/DraftManage.vue:150-158`,
  `_frontend/v6/src/modules/draft/DraftMidia.vue:77-81`.
- ARQ-DFT-114 [acordado] O menu da mídia com mais de uma página oferece "Excluir a página N", da
  página mostrada no cartão, com confirmação. Evidência:
  `_frontend/v6/src/modules/draft/DraftMidia.vue:82-90`,
  `_frontend/v6/src/modules/draft/DraftMidia.vue:243-247`.
- ARQ-DFT-115 [acordado] O menu da mídia, os botões do cartão e os da barra podem ser usados pelo
  teclado e têm nome para leitor de tela. Conferido no navegador, com a API simulada. Evidência:
  `_frontend/v6/src/modules/draft/DraftMidia.vue:31-37`,
  `_frontend/v6/src/modules/draft/DraftManageList.vue:48-87`,
  `_frontend/v6/src/modules/draft/DraftMidia.vue:128-147`.

### Limpeza, cópias e registros

- ARQ-DFT-120 [implementado] O command `draft_clear` apaga os drafts de qualquer usuário criados há
  mais de 30 dias. Receber arquivo, editar ou converter não renova o prazo. A ajuda da tela o
  informa. Evidência: `cmj/draft/services/s_limpeza_draft.py::PrazoDeGuarda`,
  `cmj/draft/services/s_limpeza_draft.py::LimpezaDeDrafts.vencidos`,
  `_frontend/v6/src/modules/draft/DraftHelp.vue:38-40`.
- ARQ-DFT-121 [observado] O agendamento do `draft_clear` fica no servidor, fora do repositório, e
  está desligado até a revisão do arq terminar (informado pelo responsável em 2026-12-13). Na base,
  a limpeza apagaria 178 dos 188 drafts; o mais antigo é de 2024-05-07 (executado com `--dry-run`).
  Evidência: `cmj/draft/management/commands/draft_clear.py::Command`.
- ARQ-DFT-122 [observado] Os arquivos do draft ficam fora do `s3_backup`. Evidência:
  `cmj/core/management/commands/s3_backup.py::Command.s3_sync`.
- ARQ-DFT-123 [observado] Cada gravação e exclusão de draft e de mídia vai para a auditoria com a
  descrição, o nome do arquivo e o caminho, e continua lá depois da exclusão. A exceção é o
  deslocamento das sequências ao decompor, feito direto no banco. Cada arquivo enviado gera 2
  entradas. Evidência: `cmj/core/signals_functions.py::auditlog_signal_function`,
  `cmj/draft/models.py::DraftMidia.save`,
  `cmj/draft/services/s_paginas_draft.py::PaginasDoDraft.decompor`.
- ARQ-DFT-124 [observado] As mídias não vão para a busca, a extração de assinaturas nem a rede
  social. Evidência: `cmj/haystack.py:20-49`,
  `cmj/core/services/s_extracao_assinaturas.py::GravacaoComArquivos`,
  `cmj/core/signals_functions.py::redesocial_post_function`.
- ARQ-DFT-125 [observado] O texto de uma mídia pedido com `?text=` fica 7 dias no cache da
  aplicação, e excluir a mídia ou o draft não o remove. O pedido continua passando pela regra do
  dono. A tela do Draft não usa o parâmetro. Evidência: `sapl/api/mixins.py::ResponseFileMixin`.
- ARQ-DFT-126 [implementado] A limpeza mantém o draft que tem mídia agendada (10) ou em
  processamento (20), qualquer que seja a idade. Uma mídia parada nesses estados (ARQ-DFT-082)
  segura o draft até ser liberada: há 1 na base (executado). Evidência:
  `cmj/draft/services/s_limpeza_draft.py::LimpezaDeDrafts`.
- ARQ-DFT-127 [implementado] A limpeza apaga o draft como a tela: a pasta inteira, com as sobras de
  conversão, o registro e as mídias. Os outros drafts do mesmo usuário não são afetados. Evidência:
  `cmj/draft/services/s_limpeza_draft.py::LimpezaDeDrafts.executar`,
  `cmj/draft/models.py::Draft.delete`.
- ARQ-DFT-128 [implementado] Os drafts são apagados um a um, e cada um é conferido de novo logo
  antes: o que teve conversão pedida durante a limpeza é mantido. A falha num deles vai para o log,
  não impede os demais, e o command termina com erro, citando os ids. Os que falharam são tentados
  na limpeza seguinte. Evidência: `cmj/draft/services/s_limpeza_draft.py::LimpezaDeDrafts.executar`,
  `cmj/draft/management/commands/draft_clear.py::Command.handle`.
- ARQ-DFT-129 [implementado] `--dry-run` lista os drafts que seriam apagados, com a data de criação,
  sem apagar. `--dias` muda o prazo, que é de pelo menos 1 dia; o aviso da tela segue sempre os 30
  dias. Sem opções, valem os 30 dias. Evidência:
  `cmj/draft/management/commands/draft_clear.py::Command`,
  `cmj/draft/services/s_limpeza_draft.py::PrazoDeGuarda.__init__`.
- ARQ-DFT-130 [implementado] Nos 10 dias finais do prazo, a tela avisa, no draft selecionado, "Este
  draft será excluído automaticamente em N dias." Com o prazo vencido, avisa que ele sai na próxima
  limpeza. Antes disso não há aviso. A conta é do servidor: a API informa `dias_para_exclusao`, nulo
  fora do período de aviso e 0 depois do prazo. Evidência:
  `cmj/draft/services/s_limpeza_draft.py::PrazoDeGuarda.dias_para_exclusao`,
  `cmj/api/serializers.py::DraftSerializer`, `_frontend/v6/src/modules/draft/DraftManage.vue:59-65`,
  `_frontend/v6/src/modules/draft/DraftManage.vue:94-99`.

## Mapa de entradas

Tudo o que grava `Draft` ou `DraftMidia`.

| Entrada | Evidência | O que grava | Quem chama |
| --- | --- | --- | --- |
| `POST draft/` | `cmj/api/views_draft.py::_Draft` | Draft | botão "+" |
| `PATCH draft/<id>/` (e PUT) | `autoapi/autoapi.py::ServicoSerializerMixin.update` | descrição | campo do título; PUT, nenhuma tela |
| `DELETE draft/<id>/` | `cmj/draft/models.py::Draft.delete` | apaga pasta, draft e mídias | lixeira da barra |
| `POST draft/<id>/uploadfiles/` | `cmj/api/views_draft.py::_Draft.uploadfiles` | mídias, já em PDF | zona de envio |
| `PATCH draft/<id>/unirmidias/` | `cmj/api/views_draft.py::_Draft.unirmidias` | primeira mídia; apaga as demais | botão de unir |
| `PATCH draft/<id>/pdf2pdfa/` | `cmj/api/views_draft.py::_Draft.pdf2pdfa` | estado 10 e task | botão de converter |
| `PATCH draft/<id>/cancela_pdf2pdfa/` | `cmj/api/views_draft.py::_Draft.cancela_pdf2pdfa` | estado 0 | botão de parar |
| `DELETE draftmidia/<id>/` | `cmj/api/views_draft.py::_DraftMidia.perform_destroy`, `cmj/draft/models.py::DraftMidia.delete` | apaga mídia e arquivo | "Apagar" |
| `PATCH draftmidia/<id>/decompor/` | `cmj/api/views_draft.py::_DraftMidia.decompor` | uma mídia por página; apaga a original | "Decompor" |
| `PATCH draftmidia/<id>/pdf2pdfa_<modo>/` | `cmj/api/views_draft.py::_DraftMidia.pdf2pdfa` | estado 10 e task | menu da mídia; sem sufixo, nenhuma tela |
| `PATCH draftmidia/<id>/rotate/` | `cmj/api/views_draft.py::_DraftMidia.rotate` | arquivo e estado 0 | botões de girar |
| `PATCH draftmidia/<id>/delete_page/` | `cmj/api/views_draft.py::_DraftMidia.delete_page` | arquivo, contagem e estado 0 | "Excluir a página" |
| `PATCH draftmidia/<id>/padronizar_a4/` | `cmj/api/views_draft.py::_DraftMidia.padronizar_a4` | arquivo e estado 0 | "Padronizar em A4" e pergunta depois do envio |
| `GET draftmidia/<id>/arquivo/?page=` | `sapl/api/mixins.py::ResponseFileMixin.response_pagepdftoimage` | imagem da página na pasta (API-ARQ-014) | cartão e cadastro de ArqDoc |
| `GET draftmidia/<id>/arquivo.<n>.<ext>` | `sapl/api/mixins.py::ResponseFileMixin._response_file` | miniatura na pasta, se a mídia é imagem (API-ARQ-016) | nenhuma tela |
| `GET draftmidia/<id>/arquivo/?anon=` | `sapl/api/mixins.py::ResponseFileMixin._response_file` | regrava o PDF e mantém o estado (API-ARQ-017) | superusuário, por endereço |
| Task `task_ocrmypdf` | `cmj/draft/services/s_conversao_pdfa.py::ConversaoParaPdfA` | arquivo e estados 20, 99 ou 0 | actions de conversão |
| Command `draft_clear` | `cmj/draft/management/commands/draft_clear.py::Command.handle` | estado 0 nas conversões paradas (ARQ-DFT-082); apaga drafts vencidos | agendamento do servidor, hoje desligado |
| Cadastro de ArqDoc | `cmj/arq/forms.py::ArqDocForm.save` | copia o arquivo e apaga a mídia | `/arqadmin/classe/<id>/doc/create` |
| Cadastro de ArqDoc em lote | `cmj/arq/forms.py::ArqDocBulkCreateForm.save` | idem, e apaga o draft que ficar vazio | `/arqadmin/classe/<id>/doc/bulk_create` |

## Varredura de segurança

Conferido em 2026-12-13:

- Dados pela API: o draft e a mídia saem só para o dono, com o id dele, o nome do arquivo e a URL da
  action no lugar do caminho em disco. O `expand` só alcança draft do próprio usuário.
- Execução: o LibreOffice e o ocrmypdf rodam sem shell, com caminho montado pelo servidor, e o
  LibreOffice, isolado (ARQ-DFT-043).
- Saídas indiretas: ARQ-DFT-123 a 125 e ARQ-DFT-106.
- Anônimo: a API responde 401 (API-ACS-037), e nenhuma operação com custo fica aberta a ele.

## Dúvidas

Nenhuma em aberto. As decisões do responsável, de 2026-12-13, estão nas regras. A auditoria continua
guardando a descrição e o nome dos arquivos (ARQ-DFT-123), para rever quando a limpeza estiver no ar.

## Fora do escopo

- Acesso e visibilidade dos registros: API-ACS-037. Entrega do arquivo, imagem de página, miniatura
  e anonimização: `docs/specs/api/arquivos.md`. `get_all`: `docs/specs/api/paginacao-custo.md`. Nós
  e filas do Celery: `docs/specs/infra/celery.md`.
- O command `ocrmypdf`, que não trata drafts: `docs/commands/ocrmypdf_command.md`.
- Cadastro de ArqDoc a partir do draft, inclusive em que estado a mídia é aceita: será uma spec do
  arq, a escrever.
- A migração da tela para o v8, que será reavaliada a partir do que mudar aqui.
