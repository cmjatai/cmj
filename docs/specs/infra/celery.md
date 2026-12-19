# Infra: subida do container e nós do Celery

Status: implementado
Última verificação: 2026-12-14 (branch `arq-servidor`, sobre o commit `a5513da57`)
Código principal: `docker/start_celery.sh`, `docker/start.sh`, `docker/start-dev.sh`, `docker/deploy.sh`,
`docker/start_gunicorn.sh`, `docker/wait-for-pg.sh`, `docker/docker-compose.yaml`,
`cmj/core/services/s_processo.py`, `cmj/core/services/s_endereco_solr.py`, `cmj/videos/apps.py`,
`docker/grafana/provisioning/alerting/regras.yml`
Testes: `cmj/core/tests/test_celery_nos.py`, `cmj/core/tests/test_deploy.py`
Quando ler: Antes de mexer nos `docker/start*.sh`, criar fila, mexer nos nós do Celery ou em código
de `ready()`.

Quais nós do Celery sobem em cada container, que filas cada um atende com quantos processos, o que
o processo principal de um worker não pode fazer ao carregar o Django e como se percebe um nó que
parou de consumir. Também as variáveis de ambiente com que a subida do container se ajusta a outro
servidor, como o isolado do arq, sem mudar a da produção.

## Escopo

O `celery multi` dos scripts de subida do container (`docker/start_celery.sh`, chamado pelo
`docker/start.sh`, na produção e na produção simulada; `docker/start-dev.sh` no desenvolvimento), o
que o `docker/deploy.sh` faz com os nós na troca de cor, o código que roda ao carregar o Django no
processo principal de cada worker e a regra de alerta de fila parada. A fila de cada task é
decidida na spec da task (por exemplo GENIA-SIM-010 e CMS-OPE-075).

As variáveis da subida (`ESPERA_DO_BANCO_URL`, `CELERY_NOS`, `CELERY_BEAT`, `GUNICORN_WORKERS` e
`SOLR_URL`) são lidas pelo `docker/start.sh`, pelos scripts que ele chama e pelas settings. O valor
que cada servidor usa fica no compose dele, não aqui. O `start-dev.sh` não as lê. A credencial
do Solr também sai da URL das conexões (INFRA-CEL-016).

## Regras

- INFRA-CEL-001 [implementado] O processo principal de um worker do Celery não faz chamada de
  controle por broadcast (`inspect`, `ping`) ao carregar o Django. Essa chamada, feita antes de o
  pool criar os filhos, deixa só um filho registrado para receber tarefas (os outros sobem, mas o
  `WORKER_UP` deles não é tratado), e o filho que substitui um trocado nunca se registra: o nó
  repete "Timed out waiting for UP message" a cada ~4 s e para de consumir. O `ready()` de
  `cmj.videos`, que agenda o `task_pull_youtube` com `inspect()`, retorna antes da chamada quando
  o processo é um worker; o agendamento continua no gunicorn e no daphne. `ProcessoAtual`
  reconhece o worker pela linha de comando (`celery ... worker` ou `python -m celery ... worker`,
  como o `celery multi` o sobe). Evidência: `cmj/videos/apps.py::AppConfig.ready`,
  `cmj/core/services/s_processo.py::ProcessoAtual.e_worker_do_celery`.
- INFRA-CEL-002 [implementado] Na produção, seis nós: `tempo_real` (`cq_painelset`, 2 processos),
  `geral` (`celery` e `cq_core`, 4), `longas` (`cq_videos` e `cq_cms`, 3), `base` (`cq_base`, 3),
  `ia` (`cq_ia`, 1) e `ocr` (`cq_arq`, 2). No desenvolvimento, um nó por fila, todos com um
  processo (o último `-c` sem nome vale para todos). Toda fila declarada em `queue=` nas tasks tem
  nó nos dois scripts. O `start.sh` sobe os nós pelo `start_celery.sh`. Evidência:
  `docker/start_celery.sh:71-76`, `docker/start.sh:106`, `docker/start-dev.sh:56-64`.
- INFRA-CEL-003 [implementado] Cada nó da produção se chama `<nó>@<nó>.cmjredis`. O celery-exporter
  guarda no rótulo `hostname` só a parte depois do `@`: com um nome comum a todos, os nós viravam
  uma série só, e o alerta "Worker do Celery fora" não via um nó parado enquanto outro respondia.
  Evidência: `docker/start_celery.sh:58-62`, `docker/grafana/provisioning/alerting/regras.yml:316`.
- INFRA-CEL-004 [implementado] O alerta "Fila do Celery parada" dispara quando uma fila tem tarefas
  e nenhuma tarefa dela começou em 10 minutos, por 5 minutos seguidos; fila vazia não dispara.
  A regra olha a lista do Redis: não vê as tarefas que o nó já reservou (até 4 por processo), e
  dispara também quando todos os processos do nó estão em tarefas de mais de 15 minutos.
  Avaliada contra os dados de 2026-12-01 a 2026-12-08, a expressão só fica verdadeira no incidente
  de 2026-12-08 (fila `celery` a partir de 13h50). Evidência:
  `docker/grafana/provisioning/alerting/regras.yml:344`.
- INFRA-CEL-005 [retirada] Substituída por INFRA-CEL-007.
- INFRA-CEL-006 [implementado] No deploy, depois do build e antes de subir a cor nova, os nós
  `geral`, `longas`, `base`, `ia` e `ocr` da cor ativa recebem a parada limpa do Celery: terminam as
  tarefas em curso e saem, e o que está na fila espera no Redis pela cor nova. O deploy espera até
  120 s por eles e segue mesmo que algum ainda termine tarefa longa. O `tempo_real` e o beat da cor
  ativa continuam até ela parar, para o painel da sessão não ficar sem atualização. Com os nós
  parados, a cor antiga ocupa menos da metade da memória enquanto as duas convivem, e nenhuma
  tarefa da versão nova é consumida pela versão antiga nessas filas. A memória disponível é
  conferida depois da parada, com mínimo padrão de 10 GiB (a cor nova ocupa ~8,5 GiB ao subir), e o
  teto de cada cor é 13 GiB. Em qualquer saída antes da troca do tráfego (memória insuficiente,
  cor nova que não responde, erro, interrupção), o deploy religa esses nós na cor ativa com o
  `start_celery.sh <nós>`, que sobe só os citados e apaga só os pidfiles deles; a imagem anterior
  ao script o recebe por cópia. Evidência: `docker/deploy.sh:26`, `docker/deploy.sh:71-88`,
  `docker/deploy.sh:95-111`, `docker/deploy.sh:121-133`, `docker/deploy.sh:144`, `docker/deploy.sh:166`,
  `docker/start_celery.sh:28-35`, `docker/start_celery.sh:58-62`,
  `docker/docker-compose.yaml:73`.
- INFRA-CEL-008 [implementado] Depois de religar os nós na cor ativa, o deploy espera 30 s pela
  carga do Django e confere, nó por nó, que cada um tem processo novo na cor. O `celery multi start`
  devolve 0 mesmo quando um nó morre ao carregar, e a cor ficava só com o `tempo_real` sem aviso.
  Os processos que já estavam na cor antes da religada, ainda terminando tarefa longa desde a
  parada, não contam. Faltando algum nó, o deploy diz quais e como reiniciar a cor; com todos, diz
  que foram religados. Se a própria consulta aos processos falha, ele diz que não conseguiu
  conferir e não manda reiniciar. Evidência: `docker/deploy.sh:20`, `docker/deploy.sh:49-67`,
  `docker/deploy.sh:95-111`, `docker/deploy.sh:127-130`.
- INFRA-CEL-007 [implementado] O filho que passa de 512 MiB ao fim de uma tarefa é substituído
  (`--max-memory-per-child`), em todos os nós: a memória da cor não cresce até a próxima subida, e
  o substituto nasce do processo principal, sem carregar o Django de novo. Evidência:
  `docker/start_celery.sh:77`.

### Variáveis da subida

- INFRA-CEL-009 [implementado] Sem nenhuma das variáveis da subida, o container sobe como a
  produção: espera o banco pela URL de sempre, sobe os seis nós, o beat e 12 workers do gunicorn, e
  usa o Solr em `cmjsolr`. Variável vazia vale como ausente. Evidência: `docker/start.sh:23-24`,
  `docker/start_celery.sh:33-35`, `docker/start_gunicorn.sh:7`, `cmj/settings/project.py::SOLR_URL`.
- INFRA-CEL-010 [implementado] Valor inválido numa variável da subida impede a subida: o `start.sh`
  diz qual variável e que valor ela aceita e sai com erro antes de esperar o banco, do `migrate` e
  de subir qualquer processo. Inválido é nó fora da lista do `start_celery.sh` ou repetido em
  `CELERY_NOS`, `CELERY_BEAT` diferente de `True`, `true`, `False` e `false`, `GUNICORN_WORKERS`
  que não é inteiro positivo e `ESPERA_DO_BANCO_URL` com senha (INFRA-CEL-014). Evidência:
  `docker/start.sh:9-36`, `docker/start_celery.sh:37-50`.
- INFRA-CEL-011 [implementado] `CELERY_NOS` é a lista dos nós que o `start_celery.sh` sobe,
  separados por espaço, como `geral ocr`; cada nó mantém as filas e os processos da INFRA-CEL-002.
  Nós passados como argumento ao `start_celery.sh` valem no lugar dela: o deploy religa os nós
  pesados assim (INFRA-CEL-006). Evidência: `docker/start_celery.sh:28-35`, `docker/start.sh:106`.
- INFRA-CEL-012 [implementado] `CELERY_BEAT=False` não sobe o beat do Celery, e a subida diz que
  ele está desligado. Evidência: `docker/start.sh:108-112`.
- INFRA-CEL-013 [implementado] `GUNICORN_WORKERS` é o número de workers do gunicorn. Evidência:
  `docker/start_gunicorn.sh:7`, `docker/start_gunicorn.sh:37`.
- INFRA-CEL-014 [implementado] `ESPERA_DO_BANCO_URL` é a URL com que o `start.sh` espera o banco
  antes do `migrate`. A de sempre tem papel e senha fixos no script; outro servidor informa a do
  próprio banco, `postgresql://` sem a senha, que vai em `PGPASSWORD` e o psql lê do ambiente: na
  URL, ela ficaria na linha de comando dos processos, que todo usuário do host vê. A URL é
  conferida já decodificada: com senha no usuário ou com `password` em qualquer caixa, ou fora do
  formato `postgres(ql)://`, ela impede a subida, e a mensagem não repete o valor. Sem senha
  alguma, o psql falha em vez de pedir uma (`-w`), e o erro dele aparece no log. Evidência:
  `docker/start.sh:7-23`, `docker/start.sh:38`, `docker/wait-for-pg.sh:5-6`.
- INFRA-CEL-015 [implementado] As settings leem o `SOLR_URL` do ambiente, o mesmo que o `start.sh`
  usa para criar as coleções; sem ele, `http://solr:solr@cmjsolr:8983`. No host, com `DEBUG`,
  continua `localhost`. Evidência: `cmj/settings/project.py::SOLR_URL`,
  `cmj/settings/project.py:136-139`.
- INFRA-CEL-016 [implementado] As conexões com o Solr levam a URL sem usuário e senha, e a
  credencial do `SOLR_URL` vai à parte, em `auth`: o pysolr e o haystack gravam a URL da conexão no
  log quando o Solr falha, e a pesquisa de documentos repete a mensagem. Vale para as duas
  conexões do haystack e para o cliente da pesquisa de documentos. Usuário e senha com caractere
  especial vão codificados na URL (`%40` para `@`); com só o usuário, sem `:`, nenhuma
  credencial é enviada, como antes. Evidência:
  `cmj/core/services/s_endereco_solr.py::EnderecoDoSolr`, `cmj/settings/project.py:142-165`,
  `sapl/protocoloadm/services/s_pesquisa.py::IndiceDeTexto.from_settings`.
- INFRA-CEL-017 [implementado] A troca do tráfego só vale com o `nginx -t` e o `nginx -s reload`
  do host bem-sucedidos. Se um dos dois falha, o deploy devolve o arquivo do upstream ao que era,
  para a cor nova e sai com erro, sem drenar nem parar a cor ativa; os nós pesados são religados
  nela (INFRA-CEL-006), e a mensagem traz o comando que refaz as permissões dos grupos.
  Evidência: `docker/deploy.sh:115-119`, `docker/deploy.sh:207-222`.

## Decisões

- 2026-12-08: o nó `geral` parou de consumir das 13h42 às 15h12. Cada nó vinha usando um só
  processo filho (INFRA-CEL-001); o único do `geral` ficou numa task de similaridade de ~10 min e,
  ao ser trocado por memória, nenhum substituto subiu. O responsável aprovou: tasks de
  similaridade em nó próprio (GENIA-SIM-010), `cq_base` em nó próprio, `geral` com 6 processos,
  nomes distintos e alerta de fila parada. O agendamento do `task_pull_youtube` pelo beat, que
  tiraria o broadcast também do gunicorn e do daphne, fica para depois.
- 2026-12-08, depois do deploy: com todos os filhos recebendo tarefas, cada filho passou a ocupar
  memória própria, e a cor chegou a 9,7 GiB do limite de 10 GiB (com uma cópia de segurança
  agendada fora do repositório, de ~0,7 GiB, rodando junto). Os processos foram reduzidos em
  produção com `pool_shrink` e fixados em `geral` 4, `longas` 3, `base` 3 e `ia` 1; a cor voltou a
  ~8,1 GiB. Cada nó continua com mais capacidade real do que antes do INFRA-CEL-001.
- 2026-12-08: 10 GiB por cor ficou apertado. O responsável escolheu parar os nós pesados do Celery
  da cor antiga no deploy (INFRA-CEL-006), em vez de parar o Solr, de que a cor nova depende para
  subir, e subir o teto da cor para 13 GiB. O `tempo_real` e o beat ficam de fora da parada: na
  troca de 2026-12-08 o painel teve o dobro de execuções num minuto e depois 41 em vez de 60.
- 2026-12-09: com todos os filhos recebendo tarefas, nenhum filho tinha sido trocado em 12h33 de
  cor no ar (o maior, do `base`, tinha 518 MiB de RSS): o limite de 768 MiB não agia, e os 15
  filhos podiam somar 11,25 GiB num teto de 13 GiB. O responsável aprovou baixar o limite para
  512 MiB (INFRA-CEL-007), junto com a memória dos workers do gunicorn
  (`docs/specs/infra/gunicorn.md`).

- 2026-12-14: o servidor isolado do arq usa o mesmo `start.sh` da produção, com outro banco, sem o
  portal e só com os nós de que precisa. O plano aprovado pediu as variáveis da subida com o padrão
  da produção, e a conferência dos nós religados pelo deploy (INFRA-CEL-008), aberta em 2026-12-13
  quando o deploy deixou a cor ativa sem os nós pesados sem aviso. Valor inválido impede a subida,
  como o perfil de implantação desconhecido (`docs/specs/infra/perfis.md`).

## Riscos de segurança

Nenhum risco encontrado nos itens 1 a 7 (2026-12-08).
