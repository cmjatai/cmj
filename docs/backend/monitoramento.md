# Monitoramento e produção simulada

## Arquitetura

| Arquivo | Papel |
| --- | --- |
| `docker/docker-compose-monitoring.yaml` | Prometheus, Grafana e exporters; incluído (`include:`) pelo compose da produção e pelo da produção simulada |
| `docker/prometheus/prometheus.yml` | Alvos da produção e da simulação (nomes de container, iguais nos dois) |
| `docker/prometheus/prometheus-dev.yml` | Alvos do dev: `cmj:9000` e o runserver do host em `9098` |
| `docker/grafana/provisioning/` | Datasource `prometheus` (uid fixo) e provider dos dashboards |
| `docker/grafana/dashboards/` | Dashboards versionados (origem de cada um no `README.md` da pasta) |
| `docker/.env.example` | Modelo do `docker/.env` do servidor, que não é versionado |

O que é coletado:

| Job | Origem |
| --- | --- |
| `django` | `/metrics` do `django_prometheus` em `cmj-blue:80` e `cmj-green:80` (label `color`) |
| `nginx` | `/nginx_status` do nginx de cada container, via `nginx-exporter-blue/green` |
| `node` | node-exporter: CPU, memória, disco e carga do servidor |
| `cadvisor` | consumo de cada container |
| `postgres` | postgres-exporter com `pg_stat_statements` e coletores extras (seção Postgres) |
| `redis` | redis-exporter |
| `celery` | celery-exporter, que lê os eventos de tarefa no broker |
| `solr` | `solr-exporter` da imagem do Solr 9.5, pelo ZooKeeper embutido |

O dev só tem Prometheus e Grafana, sem exporters, publicados em `127.0.0.1:9090` e
`127.0.0.1:3000` (Grafana: admin/admin).

### Métricas da aplicação

- O gunicorn roda com `PROMETHEUS_MULTIPROC_DIR=/var/cmjatai/cmj/run/prometheus`
  (`docker/start_gunicorn.sh`): cada worker grava em arquivo e o `/metrics` soma todos.
  `docker/gunicorn.conf.py` marca o worker como morto ao sair. O diretório é limpo quando o
  gunicorn sobe. Os arquivos dos workers reciclados pelo `--max-requests` se acumulam até lá; o
  painel "Duração da coleta do /metrics" mostra o efeito.
- Nesse modo não saem `python_info` nem `process_*`: o consumo do processo vem do cAdvisor.
- Daphne, Celery e `manage.py` não usam o diretório.
- Os workers do Celery enviam eventos de tarefa (`CELERY_WORKER_SEND_TASK_EVENTS` e
  `CELERY_TASK_SEND_SENT_EVENT`).
- O alerta "Erros 5xx" e o painel "Respostas 4xx e 5xx/s" leem `cmj_http_respostas_total`,
  contada no primeiro middleware da lista, e não as contagens por status do `django_prometheus`,
  que não veem o 500 gerado no meio da cadeia (`docs/specs/infra/erros-500.md`).
- A página 500 mostra um código do erro, os 8 primeiros caracteres do `X-Request-ID`, e toda linha
  de log da requisição traz o id completo entre colchetes. Para achar o erro que um usuário
  informou, procure o código nos logs da cor ativa (o volume `cmj_logs`, com os arquivos já
  rotacionados); o `-A` traz o traceback, que vem nas linhas seguintes:

  ```bash
  sudo docker exec <cor ativa> sh -c 'grep -a -A 40 <código> /var/cmjatai/cmj/logs/cmj_logger.log*'
  ```

### Acesso aos endpoints de operação

`/metrics`, `/health/`, `/ready/`, `/version/` e `/nginx_status` só respondem a loopback e redes
privadas, em duas camadas:

1. O nginx do container (`docker/nginx/cmj_docker.conf`), com `allow`/`deny` sobre o
   `$remote_addr` já resolvido pelo `real_ip`.
2. `EndpointRestrictionMiddleware` (`cmj/middleware/endpoint_restriction.py`), que decide pelo
   `X-Real-IP`. Não use o `X-Forwarded-For` para isso: o proxy da frente o repassa com
   `$proxy_add_x_forwarded_for`, e o primeiro elemento é o que o cliente enviou.

## Produção

Só o Grafana pode sair do loopback, no IP da rede interna do servidor, definido no `docker/.env`.
O Prometheus fica em `127.0.0.1:9090` (acesso por túnel SSH: `ssh -L 9090:127.0.0.1:9090
<servidor>`), e os exporters não publicam porta.

O compose da produção não sobe sem o `docker/.env`: faltam `GRAFANA_ADMIN_PASSWORD` e
`PG_EXPORTER_DSN`.

### Primeira subida no servidor

1. `docker compose version` precisa ser 2.20 ou mais recente (`include:`).
2. Criar `docker/.env` a partir de `docker/.env.example`, com o IP interno em
   `MONITORING_BIND_IP`. Conferir antes que esse IP não é alcançável pela internet.
3. Criar o usuário do postgres-exporter no Postgres da produção:

   ```sql
   CREATE ROLE monitor LOGIN PASSWORD '...';
   GRANT pg_monitor TO monitor;
   CREATE EXTENSION IF NOT EXISTS pg_stat_statements;  -- no banco cmj
   ```

4. Subir só o monitoramento, sem tocar na aplicação nem em Postgres, Redis e Solr:

   ```bash
   sudo docker compose -f docker/docker-compose.yaml up -d --no-deps prometheus grafana \
     node-exporter cadvisor postgres-exporter redis-exporter celery-exporter \
     nginx-exporter-blue nginx-exporter-green solr-exporter
   ```

   Os containers `prometheus` e `grafana` antigos são recriados com o nome do compose
   (`portalcmj-prometheus-1`...). Os volumes `portalcmj_prometheus_data` e `portalcmj_grafana_data`
   são os mesmos.
5. O volume do Grafana já existe, então a senha do `docker/.env` não é aplicada. Trocar com:
   `sudo docker compose -f docker/docker-compose.yaml exec grafana grafana cli admin reset-admin-password '<senha>'`.
6. Fazer o deploy da aplicação com `sudo docker/deploy.sh` (seção "Deploy"), que sobe a cor
   parada, troca o upstream do proxy do host e para a outra. Não suba `cmj-blue` e `cmj-green`
   juntos com `up -d`: cada um roda o Celery beat, e as tarefas periódicas sairiam em dobro.
7. Conferir em `http://127.0.0.1:9090/targets` (pelo túnel) que os alvos estão `UP`. O job
   `django` da cor parada fica sempre fora do ar; o painel "Cores da aplicação no ar" mostra 1
   fora de um deploy.

### Deploy

`docker/deploy.sh`, da raiz do projeto, depois do `git pull`:

```bash
sudo docker/deploy.sh                  # troca de cor (rotina)
sudo docker/deploy.sh --monitoramento  # também recria Prometheus, Grafana e exporters
```

1. Descobre a cor ativa pela porta no arquivo de upstream do proxy do host (8001 é a blue, 8002 a
   green) e faz o build da outra.
2. Para na cor ativa os nós pesados do Celery (`geral`, `longas`, `base`, `ia` e `ocr`), com a
   parada limpa: cada nó termina as tarefas em curso, e o que está na fila espera no Redis pela cor
   nova. O `tempo_real` e o beat seguem até a cor parar (INFRA-CEL-006). Depois confere a memória
   disponível (`MemAvailable`) e, se ela for menor que o mínimo, religa os nós e aborta (seção
   "Memória das cores").
3. Sobe a cor nova com `--no-deps` (Postgres, Redis e Solr não são recriados) e espera o
   `/ready/` por até 300 s. O `/ready/` confere banco, cache e broker do Celery, este pelo pool
   do próprio worker (INFRA-OPS-010). Sem resposta 200, para a cor nova, religa os nós do Celery da
   antiga e aborta: a produção segue na antiga. Se a nova já tinha rodado o `migrate`, as permissões
   dos grupos ficaram com as regras dela: refaça as da antiga, com ela no ar, por
   `sudo docker exec -w /var/cmjatai/cmj cmj-<cor antiga> python3 manage.py migrate`. O script mostra
   o comando ao abortar. Ao religar os nós, ele espera 30 s e confere cada nó: se algum não voltou,
   diz quais e pede `docker restart` da cor (INFRA-CEL-008).
4. Apaga do Redis só as chaves do cache do Django (`:1:*`); a fila do Celery e o canal do
   WebSocket ficam.
5. Troca a porta no upstream, recarrega o nginx do host, espera 30 s de drenagem e para a cor
   antiga, que fica com `restart: unless-stopped`. Se o `nginx -t` ou o reload falha, o arquivo do
   upstream volta ao que era, a cor nova para, os nós do Celery da antiga são religados e o deploy
   aborta: a produção segue na antiga (INFRA-CEL-017).

Variáveis no `docker/.env` do servidor:

| Variável | Uso |
| --- | --- |
| `DEPLOY_UPSTREAM_CONF` | Caminho do arquivo de upstream no nginx do host. Obrigatória. |
| `DEPLOY_MEMORIA_MINIMA_GIB` | Memória disponível exigida antes de subir a cor nova, já com os nós pesados da antiga parados. Padrão 10. |
| `ARQ_REDE_INTERNA` | Faixas de rede que alcançam o arq e a auditoria; sem ela, as rotas respondem 403 a todos. Mudança vale no próximo `deploy.sh`, que recria o container; `docker restart` não a aplica (`docs/specs/infra/arq-rede-interna.md`). |

### Arq e auditoria só na rede interna

O nginx do container só entrega as telas e a API do arq e as telas de auditoria às
faixas de `ARQ_REDE_INTERNA` (`docs/specs/infra/arq-rede-interna.md`). No primeiro deploy com essa
regra, e sempre que a faixa mudar:

1. **Antes** do deploy, definir a variável no `docker/.env` do servidor, com o endereço com que as
   estações chegam ao proxy da frente. Se elas saem por um IP público, é ele, e não o IP interno de
   cada uma. Sem a variável, ou com a faixa errada, o arq e a auditoria fecham também para elas, e
   os 403 contam para o bloqueio de IP no proxy da frente: se todas saem por um IP só, o bloqueio
   tiraria o portal inteiro da instituição. Conferir se esse IP está nas exceções do bloqueio.

   ```bash
   ARQ_REDE_INTERNA=<ip ou faixa CIDR>,<outra, se houver>
   ```

2. Depois do `git pull`, conferir que o compose a lê, sem mostrar o resto do arquivo:
   `sudo docker compose -f docker/docker-compose.yaml --env-file docker/.env config | grep ARQ_REDE_INTERNA`.
   Tem de sair uma linha por cor, **com as faixas**. `ARQ_REDE_INTERNA: ""` quer dizer que a
   variável não foi lida: não seguir.
3. `sudo docker/deploy.sh`.
4. Logo em seguida, ver no log da cor nova quantas faixas valeram e se alguma foi recusada:
   `sudo docker logs cmj-<cor> 2>&1 | grep ARQ_REDE_INTERNA`.
5. De uma estação da rede interna, `curl -s -o /dev/null -w '%{http_code}\n' https://<portal>/arqadmin/classe`
   responde 302 (vai ao login), e a API, em `/api/arq/arqdoc/`, 401. De fora, os dois respondem 403;
   uma ou duas tentativas bastam.

Se a estação recebeu 403, ela chega com outro endereço. Parar de tentar, ver no `nginx-access.log` do
container com que IP a requisição entrou, corrigir a variável e repetir o deploy: um `docker restart`
não aplica a mudança. Se a estação nem conecta, o IP foi bloqueado no proxy da frente, e é lá que se
desbloqueia.

Voltar à cor anterior não corrige faixa errada: cada cor guarda a regra e a faixa com que foi criada, e
a anterior ao primeiro deploy não tem a restrição. Com ela no ar, o arq e a auditoria respondem de
fora, com login.

### Memória das cores

No deploy, a cor nova sobe com a antiga ainda no ar, e as duas precisam caber na RAM ao mesmo
tempo. Em 25/11 e 30/11/2026 não couberam: o servidor esgotou a RAM e a swap e parou de responder,
SSH incluído, até ser religado. Cada cor tinha 12 nós do Celery e 16 workers do gunicorn, cada um
com o Django carregado em separado, e a memória da cor crescia com os dias (de ~11 GiB logo após
subir a 21 GiB).

O que limita a memória de cada cor:

| Onde | O quê |
| --- | --- |
| `docker/start_celery.sh` | 6 nós do Celery (`tempo_real`, `geral`, `longas`, `base`, `ia`, `ocr`), 15 processos filhos ao todo, e `--max-memory-per-child` de 512 MiB (INFRA-CEL-007). Cada nó se chama `<nó>@<nó>.cmjredis`: o celery-exporter guarda só a parte depois do `@` no rótulo `hostname` |
| `docker/start_gunicorn.sh` | 12 workers (outro número por `GUNICORN_WORKERS`), `--preload` e `--max-requests 500` |
| `docker/gunicorn.conf.py` | `when_ready` monta as rotas no mestre e fecha as conexões do Django e do Celery abertas na carga, antes do fork dos workers; `pre_fork` congela os objetos do mestre (`gc.freeze()`) antes de cada fork, para que os workers continuem compartilhando a memória da carga (`docs/specs/infra/gunicorn.md`) |
| `docker/docker-compose.yaml` | `mem_limit` e `memswap_limit` de 13g por cor: se passar, o kernel mata processos da cor, sem usar swap nem travar o servidor |
| `docker/docker-compose.yaml` | `restart: unless-stopped`: ao religar o servidor, volta só a cor que estava no ar |

A política de restart e os limites valem quando o container é recriado, o que o deploy faz com a
cor nova. Para aplicar a política à cor ativa sem recriá-la:
`sudo docker update --restart unless-stopped cmj-blue cmj-green`.

Uma cor recém-iniciada ocupa ~8,5 GiB (medido na produção em 2026-12-08, com 6 nós do Celery e
todos os filhos recebendo tarefas), e o `migrate` e a carga inicial pedem margem: por isso o
`deploy.sh` exige 10 GiB disponíveis, medidos depois de parar os nós pesados da cor antiga. No Grafana, o
painel "Memória por container" da visão geral mostra o consumo de cada cor, e o Node Exporter
Full mostra a swap, a pressão de memória e o OOM Killer.

### Postgres

Além dos coletores padrão, o `postgres-exporter` liga em `docker/docker-compose-monitoring.yaml`:

| Coletor | Para quê |
| --- | --- |
| `stat_statements` com `include_query` | tempo, chamadas e linhas por consulta, com o texto (até 300 caracteres) |
| `stat_checkpointer` | checkpoints e buffers escritos; no PG 17+ saíram de `pg_stat_bgwriter` |
| `database_wraparound` | idade do `datfrozenxid` e do `datminmxid` |
| `statio_user_indexes` | blocos de cada índice lidos do cache e do disco |
| `stat_activity_autovacuum` | tabelas com autovacuum em andamento |
| `postmaster` | horário do último início do Postgres |

O texto das consultas vem normalizado pelo `pg_stat_statements` (constantes viram `$1`), então não
leva dados do banco para o Prometheus. Isso vale para `SELECT`, `INSERT`, `UPDATE` e `DELETE`, mas
não para todo comando utilitário: um `CREATE ROLE ... PASSWORD '...'` poderia ir com a senha. Por
isso o Postgres roda com `pg_stat_statements.track_utility=off`, que também evita que DDL de
restore e migrations ocupe as vagas das consultas. O exporter envia só as 100 consultas de maior tempo
acumulado. O `extend.query-path` (consultas próprias em `queries.yaml`) não é usado: está
deprecated no exporter.

O Postgres roda com `track_io_timing=on` (no `command` dos três composes), que preenche os tempos de
leitura e escrita de bloco do `pg_stat_statements` e do `pg_stat_database`. Sem ele, esses painéis
ficam em zero.

Na produção, as duas configurações valem sem reiniciar o banco, antes de recriar o
`postgres-exporter` com o `include_query` (como superusuário, no banco `cmj`):

```sql
ALTER SYSTEM SET track_io_timing = on;
ALTER SYSTEM SET pg_stat_statements.track_utility = off;
SELECT pg_reload_conf();
SHOW track_io_timing;
SHOW pg_stat_statements.track_utility;
-- apaga o que já foi registrado, inclusive comandos utilitários (zera o histórico das consultas)
SELECT pg_stat_statements_reset();
```

O `command` do compose vale na próxima recriação do container e tem prioridade sobre o
`postgresql.auto.conf` gravado pelo `ALTER SYSTEM`.

O dashboard `PortalCMJ – Postgres` (`portalcmj-postgres.json`, gerado por
`docker/grafana/geradores/portalcmj_postgres.py`: altere o script e rode-o, sem editar o JSON) reúne saúde, atividade (conexões,
transações longas, locks), as consultas que mais consumiram tempo, as maiores tabelas com vacuum e
seq scans, os índices que mais leem do disco e checkpoints. O `postgres.json` da comunidade fica
como foi baixado; o painel "Buffers" dele está vazio, porque usa nomes de métrica anteriores ao
sufixo `_total` e colunas que o PG 18 não tem mais.

Os dashboards provisionados ficam na pasta PortalCMJ do Grafana e não aceitam edição pela
interface: para mudar, exporte o JSON e substitua o arquivo em `docker/grafana/dashboards/`.

## Alertas

O Grafana avalia a cada minuto as regras de `docker/grafana/provisioning/alerting/regras.yml` e
manda os avisos para o contato `portalcmj`. Alertas que disparam juntos chegam numa mensagem só;
um alerta ativo é lembrado a cada 4 horas, e outra mensagem avisa quando normaliza.

| Regra | Dispara quando | Severidade |
| --- | --- | --- |
| Site fora | nenhuma cor da aplicação responde há 2 min | crítico |
| Erros 5xx | mais de 5% das respostas são 5xx há 5 min (com tráfego acima de 0,1 req/s) | crítico |
| Disco quase cheio | menos de 5% livre num sistema de arquivos há 10 min; no `/storage`, que só recebe o backup noturno das mídias, menos de 2% | crítico |
| Serviço fora | exporter, Redis ou Postgres sem responder há 5 min | alto |
| Conexões do Postgres | acima de 80% de `max_connections` há 5 min | alto |
| Transação ociosa aberta no Postgres | conexão `idle in transaction` há mais de 5 min, por 5 min | alto |
| Wraparound de transações no Postgres | idade do `datfrozenxid` acima de 1 bilhão há 10 min | alto |
| Fila do Celery acumulando | mais de 200 tarefas numa fila há 15 min | alto |
| Worker do Celery fora | um worker sem responder há 5 min | alto |
| Fila do Celery parada | tarefas numa fila e nenhuma iniciada nela em 10 min, por 5 min | alto |
| Lentidão | p95 acima de 3 s há 10 min (com tráfego acima de 0,1 req/s) | médio |
| Memória do servidor | acima de 90% há 10 min | médio |
| Transação longa no Postgres | transação em execução há mais de 30 min, por 5 min (inclui autovacuum) | médio |
| Deadlocks no Postgres | algum deadlock nos últimos 15 min | médio |
| Cache hit baixo no Postgres | menos de 95% dos blocos lidos no cache, em 30 min, por 30 min | médio |

O destino é escolhido por `GRAFANA_CONTATO` no `docker/.env`, que monta um dos arquivos de
`docker/grafana/contatos/`:

- `desligado` (padrão e dev): os alertas aparecem só em Alerting > Alert rules.
- `telegram` (produção): manda para o chat de `TELEGRAM_ALERTAS_CHAT_ID`.
- `webhook-local` (produção simulada): manda para o container `alerta-receptor`, que só mostra no
  log (`sudo docker logs prodsim-alerta-receptor`). Nada sai para a internet.

### Ligar o Telegram na produção

1. No Telegram, falar com o @BotFather, criar um bot (`/newbot`) e guardar o token.
2. Adicionar o bot como administrador do canal, com permissão de publicar mensagens.
3. Descobrir o ID do canal: publicar qualquer mensagem no canal e abrir, no navegador,
   `https://api.telegram.org/bot<token>/getUpdates`. O ID está em `channel_post.chat.id` e começa
   com `-100`.
4. No `docker/.env` do servidor:

   ```bash
   GRAFANA_CONTATO=telegram
   TELEGRAM_ALERTAS_BOT_TOKEN=<token>
   TELEGRAM_ALERTAS_CHAT_ID=<-100...>
   ```

5. Recriar só o Grafana:
   `sudo docker compose -f docker/docker-compose.yaml --env-file docker/.env up -d --no-deps --force-recreate grafana`.
6. Testar: no Grafana, Alerting > Contact points > `portalcmj` > Test. A mensagem de teste deve
   chegar ao canal.

O servidor precisa alcançar `api.telegram.org` pela internet.

Na produção simulada, para ver uma regra disparar de verdade, pare um exporter e acompanhe a regra
em Alerting > Alert rules (Pending, e Firing depois de 5 minutos):

```bash
sudo docker stop portalcmj-prodsim-redis-exporter-1
sudo docker logs prodsim-alerta-receptor 2>&1 | grep -i "Serviço fora"   # depois do Firing
sudo docker start portalcmj-prodsim-redis-exporter-1
```

A regra de disco ignora montagens de rede (`fuse.*`, como o sshfs) e as do snap.

Para mudar um limite, edite `regras.yml` e recrie o Grafana como no passo 5. As regras
provisionadas não aceitam edição pela interface.

## Produção simulada

`docker/docker-compose-dev-mode-prod.yaml`: a imagem da produção (`docker/Dockerfile`), com
`DEBUG=False`, gunicorn, daphne, Celery, nginx do container e a mesma stack de monitoramento. Tudo
em localhost.

- Projeto `portalcmj-prodsim`, isolado do dev: rede `prodsim-net` e Postgres, Redis e Solr
  próprios, com os nomes de serviço da produção (`cmjdb18`, `cmjredis`, `cmjsolr`). Pode subir
  junto com o dev.
- Um nginx (`front`) faz o papel do proxy do host: TLS autoassinado, `X-Real-IP`,
  `$proxy_add_x_forwarded_for`, 444 e o log `front_error_requests.log` com as respostas que não são
  1xx, 2xx nem 3xx, que é o que o fail2ban lê na produção. Só na simulação, o cabeçalho
  `X-Simula-IP-Cliente` troca o IP do cliente, para testar como cliente da internet.
- O `.env` da aplicação é `docker/prodsim/cmj.env`, criado pelo `up.sh` a partir do
  `cmj.env.example`. Não ponha nele chave de serviço externo.
- A mídia é a mesma pasta que o compose de desenvolvimento monta (`PRODSIM_MEDIA_SRC` em
  `compose.env`), para o banco copiado do dev achar os arquivos. Leitura e escrita, como no dev:
  a simulação grava nela só o que é da aplicação, como as miniaturas e os pacotes de fotos do
  `cms`. Nunca varrer, medir nem apagar arquivos dela. Sem a pasta montada, o `up.sh` para; com
  a linha comentada, a simulação usa um volume vazio próprio.

| Serviço | Endereço |
| --- | --- |
| Portal | `https://localhost:8443` (e `http://localhost:8088`, que redireciona) |
| Grafana | `http://127.0.0.1:3001` (admin/admin) |
| Prometheus | `http://127.0.0.1:9091` |

Scripts (com `sudo`, porque usam o docker). Todos recusam alvo fora de localhost:

```bash
sudo docker/prodsim/up.sh             # gera certificado e cmj.env se faltarem, build e up
sudo docker/prodsim/up.sh --green     # com o cmj-green também
sudo docker/prodsim/db-from-dev.sh    # APAGA o banco da simulação e copia o do dev (pede confirmação)
sudo docker/prodsim/smoke.sh          # verificações de ponta a ponta
sudo docker/prodsim/midia.sh          # entrega de mídia e do pacote de fotos do cms pelo nginx
sudo docker/prodsim/down.sh           # para; --volumes apaga os dados da simulação
```

O `db-from-dev.sh` precisa do `cmjpostgres18` do dev rodando. O índice do Solr da simulação começa
vazio; o script mostra o comando de reindexação.

O `smoke.sh` e o `midia.sh` começam esperando o `/ready/` responder 200, por até `ESPERA`
segundos (300).

O `smoke.sh` confere: home, estático, API e WebSocket pelo front; o 444; `/metrics`, `/health`,
`/ready`, `/version` e `/nginx_status` negados para IP público, mesmo com `X-Forwarded-For`
forjado; o arq e a auditoria negados de fora da faixa fictícia do `compose.env` e entregues a quem
está nela, com o Draft e o resto da administração abertos; o contador de requisições que não diminui entre coletas (modo multiprocess); nenhuma
resposta 1xx, 2xx ou 3xx no log do fail2ban; Grafana e Prometheus no ar e todos os alvos `UP`
(os do green só contam com `--green`).

O `midia.sh` confere a entrega do `cms` pelo local interno do nginx do container
(`docs/specs/cms/midia.md` e `docs/specs/cms/pacote-galeria.md`). Pede a imagem construída com a
mídia e o pacote ligados no despachante, o banco copiado do dev e a mídia montada. Com uma amostra
lida do banco da simulação, confere:
- o original de uma imagem pública, sem o local interno na resposta;
- o pedido de parte do arquivo (`Range`) e o pedido condicional;
- `/midiaprotegida/` pedido de fora, que responde 404;
- a imagem fechada ao anônimo, que sai como a substituta;
- a miniatura gerada e registrada pela task, no worker de verdade;
- o pacote de fotos de uma galeria pequena: a espera, o arquivo pronto, íntegro, em parte e
  condicional, e o 404 do pacote de página restrita.

A miniatura e o pacote são gravados na mídia, como a aplicação faria. `ESPERA_MINIATURA` e
`ESPERA_PACOTE` mudam a espera, em segundos.
