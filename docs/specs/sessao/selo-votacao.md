# Sessão: selo de votação

Status: implementado, exceto as regras marcadas como observado
Última verificação: 2026-12-11 (branch `sessao-selo-compressao`, sobre o commit `dab762d82`)
Código principal: `sapl/sessao/services/s_selo_votacao.py`, `sapl/sessao/signals.py`,
`sapl/sessao/tasks.py`, `cmj/core/services/s_linha_de_comando.py`,
`cmj/core/services/s_assinatura_pdf.py`
Testes: `sapl/sessao/tests/test_selo_votacao.py`, `cmj/core/tests/test_linha_de_comando.py`,
`cmj/core/tests/test_assinatura_pdf.py`
Quando ler: Antes de mexer no registro de votação ou no selo de votação.

Quando e como o selo de deliberação do plenário é gravado no PDF da matéria depois de uma votação,
como ele espera o operador corrigir a votação antes de ser aplicado e como duas gravações da
mesma matéria são impedidas de rodar juntas.

## Escopo

O disparo do selo pelo registro de votação (`RegistroVotacao`), a espera, a task
`task_add_selo_votacao` (fila `cq_core`, nó `geral`) e a função que grava o selo, chamada por ela.
Os pontos que registram, cancelam e corrigem votação foram lidos nos dois caminhos do operador:
o v6 (`ItemDeSessaoAdmin.vue` e as ações de `sapl/api/views_sessao.py`), que é o usado no plenário,
e as telas do v2018 (`sapl/sessao/views/__init__.py`). A regra da espera fica no serviço
`sapl/sessao/services/s_selo_votacao.py`; o signal e a task só o chamam. Também entra o registro
no log da linha de comando do plugin java de assinatura, que a gravação do selo usa.

## Regras

- SESSAO-SELO-001 [implementado] Gravar um registro de votação aciona o selo para 10 minutos
  depois: o signal chama o serviço, que agenda a task com essa espera. Vale para os registros do
  v6 (registro e registro unânime) e das telas do v2018. Na máquina de desenvolvimento fora do
  container, o signal aplica o selo na hora, sem fila. Evidência:
  `sapl/sessao/signals.py::signal_sessao_registrovotacao`,
  `sapl/sessao/services/s_selo_votacao.py::SeloDeVotacao.acionar`,
  `sapl/sessao/services/s_selo_votacao.py::AgendaDoSelo.agendar`,
  `sapl/sessao/services/s_selo_votacao.py::EsperaDoSelo`.
- SESSAO-SELO-002 [implementado] Cada acionamento substitui o pendente. Quando a task de um
  registro roda e existe outro registro mais novo da mesma matéria, na ordem do dia da mesma
  sessão, feito há menos de 10 minutos, ela termina sem selo; o selo sai com a task do registro
  mais novo, 10 minutos depois dele, e cobre todas as votações da matéria na sessão que ainda não
  têm selo. Registro de outra sessão não substitui. Evidência:
  `sapl/sessao/services/s_selo_votacao.py::EsperaDoSelo.planejar`,
  `sapl/sessao/services/s_selo_votacao.py::EsperaDoSelo._substituido`.
- SESSAO-SELO-003 [implementado] Registro cancelado antes de a task rodar não recebe selo: o
  cancelamento do v6 e a anulação do v2018 apagam o registro, e a task termina sem chamar o plugin.
  Evidência: `sapl/sessao/services/s_selo_votacao.py::EsperaDoSelo.planejar`,
  `sapl/api/views_sessao.py::ChangeExpMatOrdemDiaMixin.action_cancelar_registrovotacao`,
  `sapl/sessao/views/__init__.py::fechar_votacao_materia`.
- SESSAO-SELO-004 [implementado] A task que chega antes de completar os 10 minutos do registro é
  reagendada para o fim da espera, e a task reagendada aplica o selo. Isso cobre a tarefa enviada
  pela versão anterior, que esperava 5 segundos, e o reenvio manual de uma votação recente. O
  reenvio de uma votação registrada há mais de 10 minutos aplica o selo na hora. Evidência:
  `sapl/sessao/services/s_selo_votacao.py::EsperaDoSelo.planejar`,
  `sapl/sessao/services/s_selo_votacao.py::EsperaDoSelo._segundos_restantes`,
  `sapl/sessao/services/s_selo_votacao.py::SeloDeVotacao.executar`.
- SESSAO-SELO-005 [observado] O operador corrige uma votação apagando o registro e registrando
  outro. No v6, o cancelamento apaga o registro mais recente do item, e o registro unânime apaga o
  anterior antes de criar o novo. Na votação nominal do v2018, o registro novo apaga os anteriores.
  A edição do v2018 só altera a observação, que não entra no selo. Evidência:
  `_frontend/v6/src/modules/sessao/admin/ItemDeSessaoAdmin.vue:316`,
  `sapl/api/views_sessao.py::ChangeExpMatOrdemDiaMixin.action_cancelar_registrovotacao`,
  `sapl/api/views_sessao.py::ChangeExpMatOrdemDiaMixin.action_registrovotacao_unanime`,
  `sapl/sessao/views/__init__.py::VotacaoNominalAbstract.post`,
  `sapl/sessao/views/__init__.py::VotacaoEditView.post`.
- SESSAO-SELO-006 [observado] Recebem selo as votações da ordem do dia com resultado de natureza A
  ou R, em sessão cujo tipo gera selo, que ainda não têm selo. A posição de cada selo segue a ordem
  das votações da matéria, e o conteúdo vem da votação e da matéria lidas quando a task roda.
  Por leitura do código. Evidência: `sapl/sessao/tasks.py::task_add_selo_votacao_function`.
- SESSAO-SELO-007 [implementado] Matéria sem selo de protocolo recebe o selo de votação na posição
  padrão (x 190, y 120). A compressão vem do próprio arquivo, como em todo selo
  (CORE-ASS-002). Evidência: `sapl/sessao/tasks.py::task_add_selo_votacao_function`.
- SESSAO-SELO-008 [observado] O selo é gravado no próprio arquivo do texto original da matéria,
  pelo serviço de assinatura (`docs/specs/core/assinatura-pdf.md`). Só com a assinatura
  confirmada (CORE-ASS-007) a task guarda os parâmetros em
  `metadata['selos']['deliberacao_plenario_<n>']`, grava a matéria e marca a votação com
  `selo_votacao` por `update`, sem disparar o signal de novo. Por leitura do código. Evidência:
  `sapl/sessao/tasks.py::task_add_selo_votacao_function`.
- SESSAO-SELO-009 [implementado] Votação do expediente não recebe selo, por decisão (D4): a task
  descarta o registro do expediente sem chamar o plugin, também quando a matéria tem votação na
  ordem do dia. Evidência: `sapl/sessao/services/s_selo_votacao.py::EsperaDoSelo.planejar`.
- SESSAO-SELO-010 [implementado] O selo de uma matéria é gravado por uma task de cada vez, sob uma
  trava consultiva do PostgreSQL por matéria. A task que encontra a matéria travada não espera:
  tenta de novo em 30 segundos, sem rodar o plugin. O banco solta a trava se o processo morrer,
  e matérias diferentes não se bloqueiam. Evidência:
  `sapl/sessao/services/s_selo_votacao.py::TravaDoSelo`,
  `sapl/sessao/services/s_selo_votacao.py::TravaDoSelo.__enter__`,
  `sapl/sessao/services/s_selo_votacao.py::SeloDeVotacao.executar`.

## Requisitos de segurança

- SESSAO-SELO-020 [implementado] A task decide só pelo que está no banco: recebe ids de registro
  de votação, e id que não existe termina sem selo e sem erro. Ela não recebe dado enviado pelo
  cliente. Item da varredura: 6. Evidência:
  `sapl/sessao/services/s_selo_votacao.py::EsperaDoSelo.planejar`.
- SESSAO-SELO-021 [implementado] Registro substituído ou cancelado não roda o plugin java, e a
  espera reagenda a task no máximo uma vez: a task reagendada não espera de novo. Com a matéria
  travada, a nova tentativa a cada 30 segundos só consulta o banco. Item da varredura: 7.
  Evidência: `sapl/sessao/services/s_selo_votacao.py::EsperaDoSelo.planejar`,
  `sapl/sessao/services/s_selo_votacao.py::SeloDeVotacao`.
- SESSAO-SELO-022 [implementado] O log do plugin de assinatura registra a linha de comando com a
  senha do certificado trocada por `***`, e a linha não vai para a saída padrão; o plugin recebe a
  linha original. Vale para todos os selos, que passam pelo serviço de assinatura (votação,
  protocolo e certidão; CORE-ASS-023). Item da varredura: 5. Evidência:
  `cmj/core/services/s_assinatura_pdf.py::ExecutorDoPlugin.executar`,
  `cmj/core/services/s_linha_de_comando.py::LinhaDeComandoParaLog.texto`.

## Riscos de segurança

Nenhum risco encontrado nos itens 1 a 7 (2026-12-08).

## Dúvidas

- D1. O selo saía 5 segundos depois do registro, e uma votação corrigida depois disso ficava com
  o selo errado no PDF. Na cópia da produção, cerca de 1 em cada 4 registros de votação dos
  últimos 12 meses foi apagado, e 68% dos selos desde 2025 saíram no mesmo minuto do voto.
  Decisão (2026-12-08): espera de 10 minutos, e cada acionamento substitui o pendente
  (SESSAO-SELO-001 a 004).
- D2. A matéria sem selo de protocolo fazia a task parar antes de gravar o selo de votação (10
  votações no histórico). Decisão (2026-12-08): ela recebe o selo na posição padrão
  (SESSAO-SELO-007). As votações que ficaram sem selo não são refeitas sozinhas: o reenvio é
  manual.
- D3. Dois selos da mesma matéria ao mesmo tempo: o nó `geral` roda 4 tarefas em paralelo, e o
  plugin grava o PDF no próprio arquivo, sem trava. Com a espera, isso só acontece quando uma task
  atrasada e a do registro mais novo ficam prontas juntas, ou com um reenvio manual durante a
  aplicação. Decisão (2026-12-08): trava por matéria (SESSAO-SELO-010).
- D4. Votação do expediente não recebe selo, e o registro do expediente de uma matéria que também
  tem votação na ordem do dia fazia a task parar (`rv.ordem` vazio). Evidência:
  `sapl/sessao/tasks.py::task_add_selo_votacao_function`. Decisão (2026-12-08): é intenção; a task
  descarta o registro do expediente (SESSAO-SELO-009).

## Fora do escopo

- Limite de tempo das tasks e o restante da configuração do Celery (`docs/specs/infra/celery.md`).
- O desenho do selo e o plugin java. A chamada ao plugin e a conferência do que ele grava estão
  em `docs/specs/core/assinatura-pdf.md`.
- Refazer os selos que faltam.
