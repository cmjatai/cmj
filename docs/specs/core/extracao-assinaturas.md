# Core: quando um save dispara a extração das assinaturas dos arquivos

Status: implementado (CORE-EXT-001 a 003) e observado (004 e 005)
Última verificação: 2026-12-11 (branch `core-login-signals`, sobre o commit `f5add2a06`)
Código principal: `cmj/core/services/s_extracao_assinaturas.py`, `cmj/core/signals.py`,
`cmj/core/signals_functions.py`, `cmj/core/tasks.py`
Testes: `cmj/core/tests/test_extracao_assinaturas.py`
Quando ler: Antes de mexer nos signals de extração de assinaturas ou num save com `update_fields` em
model com arquivo.

Os signals globais de `pre_save` e `post_save` marcam no `metadata` de um registro com arquivos que
as assinaturas devem ser extraídas e enfileiram a task que as extrai. Esta spec diz quais saves
fazem isso. A extração em si (leitura do PDF, assinaturas e homologação) não está aqui.

## Escopo

Os dois receivers de `cmj/core/signals.py` (`signal_pre_signed_files_extraction` e
`signal_post_signed_files_extraction`), as funções legadas que eles chamam em
`cmj/core/signals_functions.py`, a regra em `GravacaoComArquivos`
(`cmj/core/services/s_extracao_assinaturas.py`) e a entrada da task `signed_files_extraction`.
Vale para todo model com `FIELDFILE_NAME` e `metadata`, entre eles o `User`, pelo avatar.

## Regras

- CORE-EXT-001 [implementado] Só o model que declara `FIELDFILE_NAME` e tem `metadata` tem extração.
  No save completo, o `pre_save` limpa as assinaturas já extraídas de cada campo de arquivo e marca
  os que têm arquivo com `running_extraction`, e o `post_save` enfileira `signed_files_extraction`
  (fila `cq_core`, 3 s depois) com app, model e id. Com `DEBUG` fora do container, a extração roda
  na hora, sem fila. Evidência: `cmj/core/signals.py:33-39`,
  `cmj/core/services/s_extracao_assinaturas.py::GravacaoComArquivos.pede_extracao`,
  `cmj/core/signals_functions.py::signed_files_extraction_post_signal_function`,
  `cmj/core/signals_functions.py::signed_files_extraction_pre_signal_function`,
  `cmj/core/tasks.py::signed_files_extraction`.
- CORE-EXT-002 [implementado] O save com `update_fields` só marca e enfileira quando grava um dos
  campos de arquivo ou o `metadata`. Nos demais (`last_login`, `checkcheck`, `em_tramitacao`,
  `finalidade` e outros), o `metadata` em memória não muda e nada vai para a fila. Antes de
  2026-12-11 esses saves também marcavam e enfileiravam, mas a marca, só em memória, não chegava ao
  banco, e a task não achava o que extrair (CORE-EXT-004): o resultado no banco é o mesmo. Evidência:
  `cmj/core/services/s_extracao_assinaturas.py::GravacaoComArquivos.pede_extracao`,
  `cmj/core/signals_functions.py::signed_files_extraction_post_signal_function`,
  `cmj/core/signals_functions.py::signed_files_extraction_pre_signal_function`.
- CORE-EXT-003 [implementado] O login não marca nem enfileira a extração: o Django grava o
  `last_login` com `save(update_fields=["last_login"])`, que cai em CORE-EXT-002. O broker do
  Celery fica fora do caminho do login; em 2026-11-30, com o pool do broker fechado, esse envio
  transformou o login em 500. Evidência:
  `cmj/core/signals_functions.py::signed_files_extraction_post_signal_function`.
- CORE-EXT-004 [observado] A task só extrai os campos cuja marca `running_extraction` está no
  `metadata` gravado no banco, e grava o `metadata` de volta com os signals de `pre_save` e
  `post_save` desligados e `update_fields=["metadata"]`. Por leitura do código. Evidência:
  `cmj/core/tasks.py::task_signed_files_extraction_function`.
- CORE-EXT-005 [observado] A proposição já enviada (`data_envio` preenchida) não é remarcada no
  `pre_save`, mas a task ainda é enfileirada no `post_save`. Por leitura do código. Evidência:
  `cmj/core/signals_functions.py::signed_files_extraction_pre_signal_function`.

## Requisitos de segurança

Nenhum ponto de entrada novo: a regra só decide se a task já existente é enfileirada. A task recebe
app, model e id do próprio signal, nunca da requisição.

## Riscos de segurança

Nenhum risco encontrado nos itens 1 a 7 (2026-12-11).

## Dúvidas

- D1. Como tirar a extração do login: (a) filtrar por `update_fields` em todos os models, sem mudar
  o resultado dos saves parciais; (b) tirar só o `User` da extração, deixando os outros saves
  parciais enfileirando tasks inúteis; (c) tolerar falha do broker no envio, mantendo o trabalho
  inútil e perdendo em silêncio extrações necessárias. Recomendação: (a). Decisão (2026-12-11):
  (a), em CORE-EXT-002 e 003.
- D2. O login grava um registro de auditoria (`AuditLog`, operação `U`) com o usuário, pelo
  `signal_post_auditlog`, que percorre a pilha para achar a requisição: (a) manter, por ser o único
  histórico de acessos (o `last_login` guarda só o último), com custo pequeno e sem o broker; (b)
  não auditar o save só de `last_login`; (c) trocar por um registro de acesso próprio, como
  funcionalidade nova. Recomendação: (a). Decisão (2026-12-11): (a), sem mudança de código
  (`cmj/core/signals.py::signal_post_auditlog`,
  `cmj/core/signals_functions.py::auditlog_signal_function`,
  `cmj/core/signals_functions.py::auditlog_signal_function`).

## Fora do escopo

- A extração das assinaturas do PDF e a homologação, em `task_signed_files_extraction_function`.
- A auditoria, a sanitização, a rede social e a sincronização por WebSocket, que também escutam
  todos os saves.
- O `DisableSignals` da task, que desliga os signals do processo inteiro enquanto grava.
