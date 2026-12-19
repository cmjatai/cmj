# CMS: operação do migrador

Status: implementado; aprovado pelo responsável em 2026-11-29
Última verificação: 2026-11-29 (commit `3a5dbc868`)
Código principal: `cmj/cms/migrador/`, `cmj/cms/models/m_migrador.py`,
`cmj/cms/services/s_migrador.py`, `cmj/cms/tasks/t_migrador.py`,
`cmj/cms/management/commands/cms_migrar.py`
Testes: `cmj/cms/tests/test_operacao_migrador.py`
Quando ler: Antes de mexer na task periódica do migrador, na fila `cq_cms`, na trava, nos tetos ou
nos registros de execução.

Esta é a mini-spec da parte C4 do `roteiro.md`. A C3 deixou um migrador que copia as seções e as
páginas institucionais quando alguém chama o command. Esta parte faz a cópia rodar sozinha e com
segurança: uma task periódica na fila `cq_cms`, uma trava para que duas execuções não se
atropelem, um teto de páginas por execução, o limite de exclusão, e dois registros no banco, a
execução e a divergência, que dizem o que cada rodada fez e o que ficou sem caber no modelo.

As sete dúvidas foram decididas pelo responsável em 2026-11-29, todas na opção (a), e todas
as regras estão implementadas, com teste. As regras gerais estão em `migrador.md`, CMS-MIG-024, 025,
044 e 110 a 115, e em `modelo.md`, CMS-MOD-095 a 097; aqui viram comportamento. Os tipos de
conteúdo copiados não mudam nesta parte: continuam as seções e as páginas institucionais.

## Escopo

- App que recebe o código: `cmj.cms`. A condução fica no pacote do migrador; os dois registros,
  em `models/m_migrador.py`; a task, em `cmj/cms/tasks.py`.
- Pontos de entrada planejados: o command `cms_migrar` e a task periódica. Não há rota HTTP nem
  tela.
- Legado tocado: `cmj/celery.py` (agendamento), `docker/start_celery.sh` e `docker/start-dev.sh` (fila
  `cq_cms`, autorizada em `migrador.md`, D2) e a lista de filas do `CLAUDE.md`. O sigad é só
  lido.
- Spec que muda: `modelo.md`, CMS-MOD-096, que ganha a raiz examinada (D5).

## Conceitos

| Conceito | O que é |
| --- | --- |
| Execução com recorte | A que o command limitou a um tipo ou a uma página |
| Página pendente | Candidata que ficou para a execução seguinte por causa do teto |
| Exclusão retida | Exclusão por ausência que passou do limite e não foi feita |
| Raiz examinada | A seção ou a página que a execução transformou; as divergências dela são refeitas |

## Regras

### Registros

- CMS-OPE-001 [implementado] A parte cria `ExecucaoDoMigrador` e `Divergencia`, com os campos de
  `modelo.md`, CMS-MOD-095 e 096. Eles não herdam a base dos registros do `cms`: não têm dono
  nem origem (CMS-MOD-097).
  Evidência: `cmj/cms/models/m_migrador.py::ExecucaoDoMigrador`,
  `cmj/cms/models/m_migrador.py::Divergencia`.
- CMS-OPE-002 [implementado] A execução guarda também quem a pediu (task ou command), quantas
  páginas falharam, quantas ficaram pendentes e se houve exclusão retida.
  Evidência: `cmj/cms/models/m_migrador.py::ExecucaoDoMigrador`,
  `cmj/cms/migrador/diario.py::DiarioDeExecucao.registrar`.
- CMS-OPE-003 [implementado] O resultado da execução é um destes: concluída, falhou ou versão
  antiga.
  Evidência: `cmj/cms/models/m_migrador.py::ExecucaoDoMigrador`.
- CMS-OPE-004 [implementado] A divergência guarda a raiz examinada em que foi vista, além da origem
  dela. A unicidade continua por tipo e origem, garantida pelo banco.
  Evidência: `cmj/cms/models/m_migrador.py::Divergencia.Meta`,
  `cmj/cms/migrador/transformacao.py::Relator`.
- CMS-OPE-005 [implementado] Os dois registros só são gravados pelo migrador. O serviço de cada um
  recusa criar, alterar e excluir a qualquer usuário, e a leitura é do superusuário e do grupo
  de estrutura (`servicos.md`, tabela de quem grava; `trilhas.md`, CMS-TRI-042).
  Evidência: `cmj/cms/services/s_migrador.py::ServicoDoRegistroDoMigrador`.

### Execução

- CMS-OPE-010 [implementado] Toda execução que não é simulação e que consegue a trava deixa um
  registro, inclusive a que falha e a que não tinha nada a gravar. A simulação não grava nada,
  nem registro de execução, nem divergência.
  Evidência: `cmj/cms/migrador/migrador.py::MigradorDoSigad`,
  `cmj/cms/migrador/diario.py::DiarioDeExecucao.registrar`.
- CMS-OPE-011 [implementado] A execução que falha por inteiro desfaz o que tinha gravado no conteúdo
  e deixa o registro com o resultado de falha e o nome da classe do erro, sem a mensagem.
  Evidência: `cmj/cms/migrador/migrador.py::MigradorDoSigad.executar`,
  `cmj/cms/migrador/diario.py::DiarioDeExecucao.registrar_falha`.
- CMS-OPE-012 [implementado] A falha de uma página não muda o resultado da execução: ela conta nas
  falhas, vira divergência e as demais páginas seguem (`migrador.md`, CMS-MIG-115).
  Evidência: `cmj/cms/migrador/migrador.py::MigradorDoSigad._paginas`.
- CMS-OPE-013 [implementado] A geração do conteúdo é a da execução anterior, mais um quando a
  execução gravou ou excluiu algo no conteúdo. Gravar só registro de execução ou divergência não
  avança a geração.
  Evidência: `cmj/cms/migrador/diario.py::DiarioDeExecucao.registrar`.
- CMS-OPE-014 [implementado] Uma peça só responde qual é a geração atual, lendo a execução mais
  recente.
  Evidência: `cmj/cms/services/s_migrador.py::GeracaoDoConteudo`.
- CMS-OPE-015 [implementado] A versão do transformador em vigor é a maior entre as execuções
  registradas. A execução de código com versão menor não lê a origem nem grava conteúdo: deixa o
  registro com o resultado de versão antiga e termina.
  Evidência: `cmj/cms/migrador/diario.py::DiarioDeExecucao.versao_em_vigor`,
  `cmj/cms/migrador/migrador.py::MigradorDoSigad.executar`.

### Trava

- CMS-OPE-020 [implementado] A trava é a trava consultiva do PostgreSQL, com chave fixa do `cms`,
  presa à transação da execução: é solta quando a transação termina, mesmo que o processo morra.
  Evidência: `cmj/cms/migrador/trava.py::TravaDeExecucao.pegar`.
- CMS-OPE-021 [implementado] Quem não consegue a trava não espera, não lê a origem, não grava nada e
  termina sem erro. O command avisa na saída que há outra execução em andamento.
  Evidência: `cmj/cms/migrador/migrador.py::MigradorDoSigad`,
  `cmj/cms/management/commands/cms_migrar.py::Command.handle`.
- CMS-OPE-022 [implementado] O command e a task disputam a mesma trava.
  Evidência: `cmj/cms/migrador/migrador.py::MigradorDoSigad`.

### Teto

- CMS-OPE-030 [implementado] A execução da task transforma no máximo o teto configurado de páginas
  candidatas, 200 por padrão. As que sobram ficam pendentes, são contadas no registro e entram
  na execução seguinte.
  Evidência: `cmj/cms/migrador/selecao.py::SelecaoDeCandidatas.escolher`,
  `cmj/cms/migrador/migrador.py::MigradorDoSigad._destaques`.
- CMS-OPE-031 [implementado] As seções, as capas e a exclusão por ausência não dependem do teto: são
  vistas inteiras em toda execução que não é limitada a uma página.
  Evidência: `cmj/cms/migrador/migrador.py::MigradorDoSigad`.
- CMS-OPE-032 [implementado] A candidata que é pública no destino e deixou de ser pública na origem
  é sempre transformada na mesma execução, fora da conta do teto (`migrador.md`, CMS-MIG-122).
  Evidência: `cmj/cms/migrador/selecao.py::SelecaoDeCandidatas.escolher`.
- CMS-OPE-033 [implementado] Dentro do teto, as candidatas entram pela ordem do id de origem, e a
  página que falhou não fica na frente das demais para sempre: as que nunca foram copiadas e as
  que mudaram vêm antes das que falharam na execução anterior.
  Evidência: `cmj/cms/migrador/selecao.py::SelecaoDeCandidatas.escolher`,
  `cmj/cms/migrador/diario.py::DiarioDeExecucao.falharam`.

### Limite de exclusão

- CMS-OPE-040 [implementado] O limite de exclusão de uma execução é o maior entre o percentual
  configurado das páginas de origem sigad que estão no destino, 5% por padrão, e um piso de 10
  páginas.
  Evidência: `cmj/cms/migrador/configuracao.py::LimiteDeExclusao.maximo`.
- CMS-OPE-041 [implementado] Quando as páginas a excluir passam do limite, a execução não exclui
  nenhuma página nem seção, marca a exclusão retida no registro, grava uma divergência desse
  tipo e segue com as demais mudanças.
  Evidência: `cmj/cms/migrador/migrador.py::MigradorDoSigad._excluir_albuns`.
- CMS-OPE-042 [implementado] A mesma regra vale para as seções, com o mesmo percentual e o mesmo
  piso sobre as seções do destino.
  Evidência: `cmj/cms/migrador/migrador.py::MigradorDoSigad`.
- CMS-OPE-043 [implementado] A exclusão acima do limite só acontece pelo command, com a opção
  `--excluir-acima-do-limite`. A task nunca passa do limite.
  Evidência: `cmj/cms/migrador/migrador.py::MigradorDoSigad._album`,
  `cmj/cms/management/commands/cms_migrar.py::Command.add_arguments`.

### Divergências

- CMS-OPE-050 [implementado] Ao fim da execução, as divergências vistas são gravadas: a que já
  existia passa a apontar a execução atual, e a nova é criada. Nenhuma se repete.
  Evidência: `cmj/cms/migrador/diario.py::DiarioDeExecucao.conciliar`.
- CMS-OPE-051 [implementado] A divergência de uma raiz examinada que não foi vista de novo é
  apagada. A de raiz que a execução não examinou fica como está.
  Evidência: `cmj/cms/migrador/diario.py::DiarioDeExecucao._sumiu`,
  `cmj/cms/migrador/transformacao.py::Relator.examinando`.
- CMS-OPE-052 [implementado] A divergência de raiz cuja origem não existe mais é apagada na
  execução sem recorte.
  Evidência: `cmj/cms/migrador/diario.py::DiarioDeExecucao._sumiu`.
- CMS-OPE-053 [implementado] As divergências que não são de uma raiz, a de página pública sob seção
  restrita e a de exclusão retida, são recalculadas por inteiro em toda execução sem recorte, com teto ou sem.
  Evidência: `cmj/cms/migrador/diario.py::DiarioDeExecucao._sumiu`,
  `cmj/cms/migrador/transformacao.py::Relator`.
- CMS-OPE-054 [implementado] As seções são todas examinadas a cada execução, e por isso a
  divergência de seção é emitida mesmo quando a seção não muda. O endereço de seção que não
  pôde ser gravado é tentado de novo a cada execução.
  Evidência: `cmj/cms/migrador/gravacao.py::GravadorDoDestino`,
  `cmj/cms/migrador/transformacao.py::Relator`.

### Command

- CMS-OPE-060 [implementado] Sem opção, o command faz a cópia incremental sem teto: transforma
  todas as candidatas.
  Evidência: `cmj/cms/management/commands/cms_migrar.py::Command.handle`.
- CMS-OPE-061 [implementado] Com `--completa`, toda página é candidata, mesmo com a impressão
  digital de origem igual à guardada. A gravação continua decidida pela impressão digital da
  projeção.
  Evidência: `cmj/cms/migrador/migrador.py::MigradorDoSigad._destaques`.
- CMS-OPE-062 [implementado] `--teto N` aplica o teto ao command. `--tipo secao` ou `--tipo pagina`
  limita a execução a um tipo, e `--pagina <id>` a uma página, pelo id do documento no sigad.
  Evidência: `cmj/cms/management/commands/cms_migrar.py::Command.add_arguments`,
  `cmj/cms/migrador/configuracao.py::PedidoDeExecucao`.
- CMS-OPE-063 [implementado] A execução limitada a um tipo ou a uma página não exclui por ausência e
  não recalcula as divergências que não são de raiz.
  Evidência: `cmj/cms/migrador/configuracao.py::PedidoDeExecucao.com_recorte`,
  `cmj/cms/migrador/migrador.py::MigradorDoSigad`.
- CMS-OPE-064 [implementado] `--simular` relata o que a execução gravaria, com as mesmas opções, e
  não pede a trava.
  Evidência: `cmj/cms/migrador/migrador.py::MigradorDoSigad`.
- CMS-OPE-065 [implementado] `--relatorio` não executa: escreve as últimas execuções e as
  divergências em aberto, por tipo.
  Evidência: `cmj/cms/management/commands/cms_migrar.py::Command.relatorio`,
  `cmj/cms/migrador/diario.py::DiarioDeExecucao.relatorio`.
- CMS-OPE-066 [implementado] O command termina com código 1 quando a execução falha, quando o `cms`
  não está em somente leitura ou quando a versão do código é antiga.
  Evidência: `cmj/cms/management/commands/cms_migrar.py::Command.handle`.

### Task

- CMS-OPE-070 [implementado] A task `task_cms_migrar` roda na fila `cq_cms`, sem argumento, e chama
  a mesma condução do command, incremental e com o teto.
  Evidência: `cmj/cms/tasks/t_migrador.py::task_cms_migrar`,
  `cmj/cms/tasks/t_migrador.py::ExecucaoPelaTask`.
- CMS-OPE-071 [implementado] O agendamento vem da configuração `CMS_MIGRADOR_INTERVALO`, em
  segundos, 60 por padrão. Com zero, a task não é agendada e, se um agendamento antigo a
  chamar, termina sem fazer nada.
  Evidência: `cmj/cms/migrador/configuracao.py::AgendaDoMigrador.entradas`, `cmj/celery.py:39`,
  `cmj/cms/tasks/t_migrador.py::ExecucaoPelaTask.executar`.
- CMS-OPE-072 [implementado] A task agendada expira no intervalo: com o trabalhador parado, as
  chamadas não se acumulam na fila.
  Evidência: `cmj/cms/migrador/configuracao.py::AgendaDoMigrador.entradas`.
- CMS-OPE-073 [implementado] O resultado da task não é guardado no banco de resultados do Celery: a
  execução de um minuto não grava fora das tabelas do `cms`.
  Evidência: `cmj/cms/tasks/t_migrador.py::task_cms_migrar`.
- CMS-OPE-074 [implementado] Com o `cms` fora do estado de somente leitura, a task termina sem
  erro, sem ler a origem e sem registro, com uma linha de aviso no log.
  Evidência: `cmj/cms/tasks/t_migrador.py::ExecucaoPelaTask.executar`.
- CMS-OPE-075 [implementado] Na produção, a fila `cq_cms` é atendida pelo nó `longas` do
  `docker/start_celery.sh`, junto de `cq_videos`, sem nó próprio; no desenvolvimento, por
  um trabalhador com um processo. A execução simultânea do migrador não depende do número de
  processos: quem não consegue a trava não faz nada (CMS-OPE-020 e 021).
  Evidência: `docker/start_celery.sh:72`, `docker/start-dev.sh:63`.

### Retenção

- CMS-OPE-080 [implementado] A execução concluída ou de versão antiga que não gravou, não excluiu, não teve falha nem
  exclusão retida é apagada depois do prazo configurado, 7 dias por padrão. As demais ficam.
  Evidência: `cmj/cms/migrador/diario.py::DiarioDeExecucao.limpar`.
- CMS-OPE-081 [implementado] A limpeza nunca apaga a execução mais recente, a mais recente da
  maior versão do transformador nem a que uma divergência aponta: a geração e a versão em
  vigor não se perdem.
  Evidência: `cmj/cms/migrador/diario.py::DiarioDeExecucao.limpar`.
- CMS-OPE-082 [implementado] A limpeza é feita pela própria execução, depois de gravar o registro
  dela.
  Evidência: `cmj/cms/migrador/migrador.py::MigradorDoSigad.executar`.

## Requisitos de segurança

Modelagem feita em 2026-11-29 sobre o command e a task, pelos sete itens da varredura de
`docs/specs/README.md`.

- CMS-OPE-090 [implementado] A parte não cria rota HTTP. A task não recebe argumento, e as opções do
  command são número, palavra de lista fechada ou marca: nenhuma vira trecho de consulta nem
  caminho de arquivo. Item da varredura: 1.
  Evidência: `cmj/cms/tasks/t_migrador.py::task_cms_migrar`,
  `cmj/cms/management/commands/cms_migrar.py::Command.add_arguments`.
- CMS-OPE-091 [implementado] O teto nunca atrasa o que tira conteúdo do público: exclusão dentro do
  limite, redução de visibilidade de seção e de página valem na mesma execução.
  Item da varredura: 1.
  Evidência: `cmj/cms/migrador/selecao.py::SelecaoDeCandidatas.escolher`,
  `cmj/cms/migrador/migrador.py::MigradorDoSigad`.
- CMS-OPE-092 [implementado] O registro de execução, a divergência, a saída do command e o log levam
  só tipo, id, contagem e nome de classe de erro: nenhum título, endereço, nome de pessoa,
  mensagem de erro ou trecho de conteúdo. Item da varredura: 2.
  Evidência: `cmj/cms/migrador/diario.py::DiarioDeExecucao.registrar_falha`,
  `cmj/cms/migrador/migrador.py::MigradorDoSigad.executar`.
- CMS-OPE-093 [implementado] A chave da trava é uma constante do código: nada vindo de fora entra na
  consulta que a pede. Item da varredura: 4.
  Evidência: `cmj/cms/migrador/trava.py::TravaDeExecucao`.
- CMS-OPE-094 [implementado] A task não provoca envio à rede social, atualização do índice de busca
  nem aviso de sincronização, e os dois registros novos são gravados em lote, sem os sinais
  globais. Item da varredura: 5.
  Evidência: `cmj/cms/migrador/diario.py::DiarioDeExecucao.registrar`,
  `cmj/cms/migrador/diario.py::DiarioDeExecucao.conciliar`.
- CMS-OPE-095 [implementado] Intervalo, teto, percentual e prazo de retenção têm padrão seguro: valor
  ausente, que não é número ou que é negativo vale o padrão; o teto mínimo é 1; o percentual
  fica entre 0 e 100. Item da varredura: 6.
  Evidência: `cmj/cms/migrador/configuracao.py::ConfiguracaoDoMigrador.inteiro`.
- CMS-OPE-096 [implementado] A execução da task tem custo limitado: teto de páginas, uma execução
  por vez (pela trava), chamada que expira e limite de tempo, depois do qual o Celery a encerra
  e a transação se desfaz. Item da varredura: 7.
  Evidência: `cmj/cms/tasks/t_migrador.py::task_cms_migrar`,
  `cmj/cms/migrador/configuracao.py::AgendaDoMigrador.entradas`.
- CMS-OPE-097 [implementado] Um teste conta as gravações por tabela numa execução da task e reprova
  qualquer gravação fora das tabelas do `cms` (`migrador.md`, CMS-MIG-130).
  Item da varredura: 1.
  Evidência: `cmj/cms/tests/test_operacao_migrador.py:1`.

## Desenho

| Peça | Onde | Padrão | Papel |
| --- | --- | --- | --- |
| `ConfiguracaoDoMigrador` | migrador | Value Object, com `from_settings()` | Intervalo, teto, percentual, piso e retenção, já validados; única peça que lê essas settings |
| `PedidoDeExecucao` | migrador | Value Object | Quem pediu, completa ou incremental, teto, recorte, simulação, exclusão acima do limite |
| `TravaDeExecucao` | migrador | Guarda de recurso | Pede a trava consultiva na transação e diz se conseguiu |
| `LimiteDeExclusao` | migrador | Specification | Decide se uma quantidade de exclusões cabe |
| `SelecaoDeCandidatas` | migrador | Strategy | Ordena as candidatas, separa as urgentes e corta no teto |
| `Relator` | migrador | Collecting Parameter | Passa a guardar também a raiz examinada de cada divergência |
| `DiarioDeExecucao` | migrador | Repository | Grava o registro de execução, concilia as divergências e faz a limpeza |
| `GeracaoDoConteudo` | serviços | Query Object | Responde a geração atual |
| `MigradorDoSigad` | migrador | Facade | Recebe o pedido e conduz: trava, versão, cópia, diário |
| `ServicoDoRegistroDoMigrador` | serviços | Contrato do serviço do model | Leitura de estrutura; ninguém grava |

O command e a task só montam o pedido e chamam a fachada.

## Riscos de segurança

Nenhum: a parte só lê o legado (2026-11-29).

## Dúvidas

- D1. Task ligada por padrão (CMS-OPE-071). A produção roda `migrate` ao subir; com a task
  ligada, o conteúdo passa a ser copiado na produção assim que esta parte for publicada e os
  containers reiniciados com a fila nova. Opções: (a) ligada por padrão, de minuto em minuto, e
  `CMS_MIGRADOR_INTERVALO=0` desliga; (b) desligada por padrão, e o responsável liga pela
  variável de ambiente. Recomendação: (a): o `cms` só é visto com o cookie da troca de portal,
  e é assim que a parte cumpre o "roda sozinha" do roteiro. Decisão (2026-11-29): (a).
- D2. Teto por execução da task (CMS-OPE-030). Opções: (a) 200 páginas; (b) 50; (c) 1.000. Hoje
  são 29 páginas; quando as notícias entrarem serão cerca de 15.800, e a carga inicial delas é
  feita pelo command, sem teto. Recomendação: (a), a rever com a medição de tempo da parte das
  notícias. Decisão (2026-11-29): (a).
- D3. Piso do limite de exclusão (CMS-OPE-040 e 042). Com 29 páginas, 5% é uma página: excluir
  duas no sigad já reteria a exclusão. Opções: (a) o limite é o maior entre 5% e 10 páginas, e
  vale também para as seções; (b) só os 5% de `migrador.md`, D9, e só para páginas.
  Recomendação: (a): a leitura vazia da origem continua barrada, e o uso comum não pede o
  command. Decisão (2026-11-29): (a).
- D4. Retenção das execuções (CMS-OPE-080). De minuto em minuto são 1.440 registros por dia,
  quase todos sem nada gravado. Opções: (a) toda execução deixa registro, e a que não fez nada
  é apagada depois de 7 dias; (b) guardar tudo para sempre; (c) a execução que não fez nada não
  deixa registro, o que contraria CMS-MIG-113. Recomendação: (a). Decisão (2026-11-29): (a).
- D5. Raiz examinada na divergência (CMS-OPE-004 e 051). Só a página que mudou é transformada
  de novo, e a divergência de uma imagem ou de uma versão de mídia não diz de qual página veio.
  Sem isso não dá para saber quais divergências refazer. Opções: (a) a divergência guarda também
  a raiz examinada, e CMS-MOD-096 ganha esse campo; (b) toda execução transforma todas as
  páginas só para refazer as divergências, o que desfaz o ganho da impressão digital.
  Recomendação: (a). Decisão (2026-11-29): (a).
- D6. Como ver execuções e divergências antes das telas de operador, que são da F3
  (CMS-OPE-065). Opções: (a) a opção `--relatorio` do command; (b) antecipar para esta parte a
  tela pelo CRUD gerado, que depende do grupo de estrutura, da C5 e da C6. Recomendação: (a).
  Decisão (2026-11-29): (a).
- D7. O que o command faz sem opção (CMS-OPE-060 e 061). Opções: (a) incremental sem teto, e
  `--completa` transforma tudo de novo; (b) completa por padrão, como na C3. Recomendação: (a):
  a completa relê as 15.800 páginas quando as notícias entrarem. Decisão (2026-11-29): (a).

## Fora do escopo

- Tipos novos de conteúdo no migrador: cada um entra na parte dele.
- Tela de operador das execuções e das divergências: parte F3 do `roteiro.md`.
- API dos dois registros e grupo de estrutura: partes C5 e C6.
- Uso da geração na chave dos caches e medição do atraso da cópia: parte F2.
- Métricas da execução no Prometheus.
