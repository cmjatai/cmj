# Infra: erros 500 visíveis nas métricas

Status: implementado (INFRA-ERR-001, 002, 005 a 008 e 020 a 022) e observado (003 e 004)
Última verificação: 2026-12-11 (branch `monitoramento-5xx`, sobre o commit `ab504095a`)
Código principal: `_templates/v2018/500.html`, `cmj/core/views_erro_interno.py`, `cmj/urls.py`,
`cmj/v8/urls_raiz.py`, `cmj/middleware/contagem_de_respostas.py`, `cmj/settings/middleware.py`,
`cmj/settings/logs.py`, `cmj/middleware/request_id.py`, `cmj/middleware/disabled.py`,
`docker/grafana/provisioning/alerting/regras.yml`, `docker/grafana/dashboards/portalcmj-visao-geral.json`
Testes: `cmj/core/tests/test_erros_500.py`
Quando ler: Antes de mexer no `500.html`, no `LOGGING`, na ordem dos middlewares ou no alerta de
5xx.

Como uma exceção não tratada vira a resposta 500 que o usuário recebe, com um código que leva às
linhas de log do erro, e como as respostas chegam ao Prometheus, de onde saem o alerta "Erros 5xx"
e o painel "Respostas 4xx e 5xx/s" da visão geral.

## Escopo

A página 500 e o `handler500` do portal (`cmj/urls.py` e `cmj/v8/urls_raiz.py`); o id da
requisição nas linhas de log; a contagem das respostas no primeiro middleware da lista; a posição dos dois middlewares do `django_prometheus`; o
`process_exception` do `DisabledMiddleware`; o alerta e o painel que leem a contagem por status.

## Regras

- INFRA-ERR-001 [implementado] Com `DEBUG` desligado, a exceção não tratada numa view vira a
  resposta 500 do Django, que volta por todos os middlewares (o `RequestIdMiddleware` põe nela o
  `X-Request-ID`) e entra uma vez, com status 500, na contagem do projeto (INFRA-ERR-005) e nas
  duas contagens por status do `django_prometheus` (`django_http_responses_total_by_status` e
  `django_http_responses_total_by_status_view_method`). Evidência:
  `cmj/settings/middleware.py::MIDDLEWARE`, `cmj/urls.py::handler500`,
  `cmj/middleware/contagem_de_respostas.py::ContagemDeRespostasMiddleware.__call__`.
- INFRA-ERR-002 [implementado] O `500.html` é independente: HTML e CSS embutidos, sem `extends`,
  `include`, tag carregada nem consulta ao banco. O `handler500` o renderiza só com o código do
  erro no contexto, sem `request` e sem context processors, como o `server_error` do Django. Se essa
  renderização falha, a exceção nova sobe por todas as camadas de middleware até o gunicorn, que
  responde com o 500 próprio dele. Foi o que aconteceu até 2026-12-11, quando o `500.html` estendia
  o `base.html`, que precisa do `request`: todo erro não tratado da produção saía como o 500 do
  gunicorn, fora das contagens por status, inclusive os do incidente de 2026-11-30. Evidência:
  `_templates/v2018/500.html:1`, `cmj/core/views_erro_interno.py::PaginaDeErroInterno.__call__`.
- INFRA-ERR-003 [observado] O `DisabledMiddleware` registra no log toda exceção de view, menos
  `Http404`, e devolve `None`: não responde, e a resposta fica com o Django. Por leitura do código.
  Evidência: `cmj/middleware/disabled.py::DisabledMiddleware.process_exception`.
- INFRA-ERR-004 [observado] As contagens por status do `django_prometheus` ficam no
  `PrometheusAfterMiddleware`, o último da lista. Um 500 gerado por exceção num middleware acima
  dele (no `process_request` ou no `process_response` da sessão, do CSRF, da autenticação, da
  troca de portal ou de outro) chega ao cliente, mas só entra em
  `django_http_responses_before_middlewares_total`, que não tem status. Por isso o alerta e o
  painel leem a contagem do projeto (INFRA-ERR-006). Verificado localmente, com um middleware que
  levanta exceção logo depois do `SessionMiddleware`. Evidência:
  `cmj/settings/middleware.py::MIDDLEWARE`.
- INFRA-ERR-005 [implementado] O `ContagemDeRespostasMiddleware` é o primeiro da lista e conta
  cada resposta que sai do Django em `cmj_http_respostas_total`, pelo status, inclusive o 500
  gerado num middleware do meio da cadeia. A exceção que atravessa a cadeia inteira, quando nem a
  página 500 sai, conta como 500 e segue para o servidor. O contador fica no `MedidorDeRespostas`,
  que o middleware recebe no construtor. Evidência: `cmj/settings/middleware.py::MIDDLEWARE`,
  `cmj/middleware/contagem_de_respostas.py::ContagemDeRespostasMiddleware.__call__`.
- INFRA-ERR-006 [implementado] O alerta "Erros 5xx" (mais de 5% de respostas 5xx há 5 min, com
  mais de 0,1 req/s) e o painel "Respostas 4xx e 5xx/s" leem `cmj_http_respostas_total`.
  Evidência: `docker/grafana/provisioning/alerting/regras.yml:53-55`,
  `docker/grafana/dashboards/portalcmj-visao-geral.json:244`,
  `docker/grafana/dashboards/portalcmj-visao-geral.json:253`.
- INFRA-ERR-007 [implementado] A página 500 mostra o código do erro: os 8 primeiros caracteres do
  id da requisição, o mesmo do cabeçalho `X-Request-ID`. O `handler500` é uma instância de
  `PaginaDeErroInterno`, a mesma com e sem a troca de portal, e o código sai do `CodigoDoErro`.
  Sem id na requisição (exceção num middleware acima do `RequestIdMiddleware`), a página sai sem o
  código. Evidência: `cmj/urls.py::handler500`, `cmj/v8/urls_raiz.py::handler500`,
  `cmj/core/views_erro_interno.py::CodigoDoErro`, `_templates/v2018/500.html:60-65`.
- INFRA-ERR-008 [implementado] Toda linha de log escrita durante a requisição traz o id completo
  entre colchetes, depois da data: o `RequestIdMiddleware` guarda o id num `ContextVar`, e o
  `RequestIdFilter`, ligado aos três handlers que usam o formato `verbose`, o põe no registro. Fora
  de uma requisição (Celery, comandos), sai `-`. Para rastrear um erro, a busca pelo código da
  página nos logs acha as linhas com o id inteiro, entre elas a do `DisabledMiddleware`, seguida do
  traceback (INFRA-ERR-003), e a do `django.request`. Evidência:
  `cmj/middleware/request_id.py::RequestIdMiddleware.__call__`,
  `cmj/logging/filters.py::RequestIdFilter.filter`, `cmj/settings/logs.py::LOGGING`.

## Requisitos de segurança

- INFRA-ERR-020 [implementado] A página 500 não mostra a mensagem da exceção, o tipo dela nem o
  traceback. Item da varredura: 5. Evidência: `_templates/v2018/500.html:46-52`.
- INFRA-ERR-021 [implementado] O único rótulo de `cmj_http_respostas_total` é o status HTTP: o
  contador não leva caminho, usuário nem outro valor da requisição, e o número de séries não cresce
  com o tráfego. Itens da varredura: 5 e 7. Evidência:
  `cmj/middleware/contagem_de_respostas.py::MedidorDeRespostas`.
- INFRA-ERR-022 [implementado] O id da requisição pode vir do cliente, no cabeçalho
  `X-Request-ID` (o nginx do container não o define), e o código sai escapado na página, pelo
  autoescape do template. Item da varredura: 4. Evidência:
  `cmj/middleware/request_id.py::RequestIdMiddleware.__call__`, `_templates/v2018/500.html:62`.

## Riscos de segurança

Nenhum risco encontrado nos itens 1 a 7 (2026-12-11).

## Dúvidas

- D1. A página 500: (a) `500.html` independente, sem nada que possa falhar; (b) `handler500`
  próprio que renderiza com `request`, com o visual do portal, e cai num HTML mínimo se falhar, mas
  volta a consultar o banco quando ele pode ser a causa do erro, inclusive com a espera do pool;
  (c) manter o `extends` e tornar o `base.html` tolerante à falta de `request`, o que qualquer
  mudança futura nele pode desfazer. Recomendação: (a). Decisão (2026-12-11): (a), em
  INFRA-ERR-002.
- D2. O 500 que o `PrometheusAfterMiddleware` não vê (INFRA-ERR-004): (a) um middleware do
  projeto no topo da lista conta toda resposta final por status, e a exceção que escapa da cadeia
  como 500, numa métrica própria que o alerta e o painel passam a ler; (b) um alerta de
  requisições sem resposta, com as métricas que já existem (antes dos middlewares), sem código, que
  pega a exceção que escapa da cadeia, mas não o 500 gerado no meio dela; (c) nada além de
  INFRA-ERR-002. Recomendação: (a). Decisão (2026-12-11): (a), em INFRA-ERR-005 e 006.
- D3. O código do erro na página: (a) os 8 primeiros caracteres do id da requisição, curtos para o
  usuário informar, com o id inteiro nos logs; (b) o id completo, de 32 caracteres; (c) um código
  curto próprio, gerado só no erro e gravado só na linha de log dele. Recomendação: (a). Decisão
  (2026-12-11): (a), em INFRA-ERR-007 e 008.

## Fora do escopo

- As respostas 502 e 504 do nginx quando um worker do gunicorn morre (tempo limite ou falta de
  memória): não passam pelo Django.
- As páginas 404 e 403, que têm handlers próprios: com a troca de portal, renderizam com `request`
  (`cmj/v8/urls_raiz.py:31-32`); sem ela, o 403 é um texto
  (`cmj/core/views_acesso_negado.py::custom_permission_denied_view`).
- Os demais painéis que leem as métricas do `django_prometheus` (latência, requisições por view),
  que continuam como estão.
