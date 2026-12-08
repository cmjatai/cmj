# Infra: nós do Celery

Status: implementado, exceto as regras marcadas como observado
Última verificação: 2026-12-08 (branch `celery-capacidade`, sobre o commit `09d1b822c`)
Código principal: `docker/start.sh`, `docker/start-dev.sh`, `cmj/core/services/s_processo.py`,
`cmj/videos/apps.py`, `docker/grafana/provisioning/alerting/regras.yml`
Testes: `cmj/core/tests/test_celery_nos.py`

Quais nós do Celery sobem em cada container, que filas cada um atende com quantos processos, o que
o processo principal de um worker não pode fazer ao carregar o Django e como se percebe um nó que
parou de consumir.

## Escopo

O `celery multi` dos scripts de subida do container (`docker/start.sh` na produção e na produção
simulada, `docker/start-dev.sh` no desenvolvimento), o código que roda ao carregar o Django no
processo principal de cada worker e a regra de alerta de fila parada. A fila de cada task é
decidida na spec da task (por exemplo GENIA-SIM-010 e CMS-OPE-075).

## Regras

- INFRA-CEL-001 [implementado] O processo principal de um worker do Celery não faz chamada de
  controle por broadcast (`inspect`, `ping`) ao carregar o Django. Essa chamada, feita antes de o
  pool criar os filhos, deixa só um filho registrado para receber tarefas (os outros sobem, mas o
  `WORKER_UP` deles não é tratado), e o filho que substitui um trocado nunca se registra: o nó
  repete "Timed out waiting for UP message" a cada ~4 s e para de consumir. O `ready()` de
  `cmj.videos`, que agenda o `task_pull_youtube` com `inspect()`, retorna antes da chamada quando
  o processo é um worker; o agendamento continua no gunicorn e no daphne. `ProcessoAtual`
  reconhece o worker pela linha de comando (`celery ... worker` ou `python -m celery ... worker`,
  como o `celery multi` o sobe). Evidência: `cmj/videos/apps.py:39`, `cmj/videos/apps.py:43`,
  `cmj/core/services/s_processo.py:23`.
- INFRA-CEL-002 [implementado] Na produção, seis nós: `tempo_real` (`cq_painelset`, 2 processos),
  `geral` (`celery` e `cq_core`, 6), `longas` (`cq_videos` e `cq_cms`, 4), `base` (`cq_base`, 4),
  `ia` (`cq_ia`, 2) e `ocr` (`cq_arq`, 2). No desenvolvimento, um nó por fila, todos com um
  processo (o último `-c` sem nome vale para todos). Toda fila declarada em `queue=` nas tasks tem
  nó nos dois scripts. Evidência: `docker/start.sh:71-76`, `docker/start-dev.sh:55-63`.
- INFRA-CEL-003 [implementado] Cada nó da produção se chama `<nó>@<nó>.cmjredis`. O celery-exporter
  guarda no rótulo `hostname` só a parte depois do `@`: com um nome comum a todos, os nós viravam
  uma série só, e o alerta "Worker do Celery fora" não via um nó parado enquanto outro respondia.
  Evidência: `docker/start.sh:68-69`, `docker/grafana/provisioning/alerting/regras.yml:316`.
- INFRA-CEL-004 [implementado] O alerta "Fila do Celery parada" dispara quando uma fila tem tarefas
  e nenhuma tarefa dela começou em 10 minutos, por 5 minutos seguidos; fila vazia não dispara.
  Avaliada contra os dados de 2026-12-01 a 2026-12-08, a expressão só fica verdadeira no incidente
  de 2026-12-08 (fila `celery` a partir de 13h50). Evidência:
  `docker/grafana/provisioning/alerting/regras.yml:344`.
- INFRA-CEL-005 [observado] O filho que passa de 768 MiB ao fim de uma tarefa é substituído
  (`--max-memory-per-child`), para que a memória da cor não cresça até a próxima subida. Por
  leitura do script. Evidência: `docker/start.sh:77`.

## Decisões

- 2026-12-08: o nó `geral` parou de consumir das 13h42 às 15h12. Cada nó vinha usando um só
  processo filho (INFRA-CEL-001); o único do `geral` ficou numa task de similaridade de ~10 min e,
  ao ser trocado por memória, nenhum substituto subiu. O responsável aprovou: tasks de
  similaridade em nó próprio (GENIA-SIM-010), `cq_base` em nó próprio, `geral` com 6 processos,
  nomes distintos e alerta de fila parada. O agendamento do `task_pull_youtube` pelo beat, que
  tiraria o broadcast também do gunicorn e do daphne, fica para depois.

## Riscos de segurança

Nenhum risco encontrado nos itens 1 a 7 (2026-12-08).
