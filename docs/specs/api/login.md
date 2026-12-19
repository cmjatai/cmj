# API: login por usuário e senha, e token das contas

Status: implementado
Última verificação: 2026-12-14 (branch `core-login-admin-token`, sobre o commit `601e379cb`)
Código principal: `cmj/api/views.py`, `sapl/api/views.py`, `sapl/api/urls.py`, `cmj/urls.py`,
`cmj/core/services/s_limite_de_login.py`, `cmj/core/services/s_token_api.py`,
`cmj/core/admin_site.py`, `cmj/core/admin.py`, `cmj/core/views_auth.py`, `cmj/core/forms_auth.py`,
`cmj/core/views.py`, `cmj/core/views_acesso_negado.py`, `cmj/ouvidoria/views.py`,
`docker/nginx/cmj_docker.conf`, `docker/docker-compose.yaml`
Testes: `cmj/api/tests/test_login.py`, `cmj/core/tests/test_limite_de_login.py`,
`cmj/core/tests/test_token_api.py`
Quando ler: Antes de criar outra entrada por senha ou de mexer em login pela API, CSRF, limite de
tentativas ou token de conta.

Toda entrada por senha, nas telas e na API, tem limite de tentativas por IP. A sessão por cookie só
é aberta ou encerrada pela API com o token CSRF. O token da API de uma conta, que vale pela senha
dela, só é visto e renovado por quem administra contas.

## Escopo

- O limite de tentativas nas duas rotas de login da API, `/api/auth/session` (`AppSessionAuthView`)
  e `/api/auth/token` (`AppTokenAuthView`), na tela `/login/`, na da ouvidoria e no login do
  admin do Django.
- A conferência do token CSRF nas duas rotas da API.
- O limite de envios nas telas em que a pessoa troca a própria senha.
- Quem vê e renova o token da API de uma conta: a rota `/api/recriar-token/<id>`, a tela de edição
  de usuário (`/sistema/usuario`) e o admin do Django.

O restante do comportamento dessas rotas e da autenticação da API não tem spec.

## Regras

### Limite de tentativas

- API-AUTH-001 [implementado] `POST /api/auth/session` e `POST /api/auth/token` contam as tentativas
  por IP. Passado o limite de `RATE_LIMITER_RATE`, o mesmo das telas de login, a resposta é 429 com
  `Retry-After`, e a credencial enviada não é avaliada. Evidência:
  `cmj/core/services/s_limite_de_login.py::LIMITE_DA_API`, `cmj/api/views.py::limite_de_login`,
  `cmj/core/views_acesso_negado.py::custom_permission_denied_view`.
- API-AUTH-002 [implementado] As duas rotas compartilham uma única contagem, a do grupo
  `cmj.api.login`. Evidência: `cmj/core/services/s_limite_de_login.py::LIMITE_DA_API`.
- API-AUTH-003 [implementado] Só `POST` entra na contagem. Consultar a sessão (`GET`, `OPTIONS`) e
  encerrá-la (`DELETE`) não contam. Evidência:
  `cmj/core/services/s_limite_de_login.py::LIMITE_DA_API`.
- API-AUTH-011 [implementado] A tela `/login/`, a página inicial da ouvidoria
  (`/fale-conosco/ouvidoria_disabled`) e o login do admin do Django (`/django-admin/login/`) contam
  as tentativas por IP numa contagem só, a do grupo `cmj.core.login`, com o mesmo limite e a mesma
  resposta de API-AUTH-001. Abrir a tela não conta. O admin do Django é o `AdminDoPortal`, em
  `/django-admin/`, e a taxa é lida a cada requisição. Evidência:
  `cmj/core/services/s_limite_de_login.py:22-36`, `cmj/core/views_auth.py::CmjLoginView`,
  `cmj/ouvidoria/views.py::OuvidoriaPaginaInicialView`,
  `cmj/core/admin_site.py::AdminDoPortal.login`, `cmj/core/admin_config.py::AdminDoPortalConfig`,
  `cmj/settings/apps.py::INSTALLED_APPS`.
- API-AUTH-016 [implementado] Nenhuma rota recebe usuário e senha no cabeçalho `Authorization`: fora
  das entradas de API-AUTH-001 e 011, só valem a sessão e o token. As buscas de endereço
  (`/api/enderecos.json` e `/api/trecho.json/<id>`) aceitam só a sessão. Evidência:
  `cmj/core/views.py::TrechoJsonSearchView`, `cmj/core/views.py::TrechoJsonView`,
  `cmj/settings/drf.py::REST_FRAMEWORK`.
- API-AUTH-004 [implementado] Dentro do limite, credencial válida abre a sessão ou devolve o token,
  e credencial inválida responde 400 com `non_field_errors`. Evidência:
  `cmj/api/views.py::AppTokenAuthView`, `cmj/api/views.py::AppSessionAuthView`.
- API-AUTH-009 [implementado] O IP da contagem é o do cliente. A aplicação lê o cabeçalho
  `X-Real-IP`, que o nginx do container define nos três blocos de proxy (telas, API e WebSocket).
  O nginx do container aceita o endereço informado pelo proxy da frente só quando a conexão vem de
  endereço local ou privado; em conexão vinda de outro endereço, o `X-Real-IP` recebido é ignorado
  e vale o endereço de quem conectou. Os containers de produção publicam a porta só no loopback do
  host. Evidência: `cmj/settings/project.py::RATELIMIT_IP_META_KEY`,
  `docker/nginx/cmj_docker.conf:17-26`, `docker/nginx/cmj_docker.conf:173`,
  `docker/nginx/cmj_docker.conf:190`, `docker/nginx/cmj_docker.conf:220`,
  `docker/docker-compose.yaml:93`, `docker/docker-compose.yaml:133`.
- API-AUTH-010 [observado] (executado) Sem `X-Real-IP`, a aplicação usa o `X-Forwarded-For` e, sem
  ele, o endereço da conexão. Um `X-Forwarded-For` com mais de um endereço não é aceito como IP, e
  as rotas de login respondem 500. Com o nginx do container na frente o caso não ocorre, porque o
  `X-Real-IP` está sempre presente. Evidência: `cmj/settings/project.py::RATELIMIT_IP_META_KEY`,
  `sapl/utils.py::get_client_ip`.
- API-AUTH-005 [observado] A contagem fica no cache `default`. Com `DummyCache`, que é o cache em
  `DEBUG`, nada é guardado e o limite não atua, na API e nas telas. Evidência:
  `cmj/settings/project.py:217-231`, `cmj/settings/project.py:277-278`. Por leitura do código.

### Token CSRF

- API-AUTH-006 [implementado] `POST` e `DELETE` em `/api/auth/session` exigem o token CSRF, no
  cabeçalho `X-CSRFToken` ou no campo `csrfmiddlewaretoken`, também de quem ainda não está
  autenticado. Sem o token a resposta é 403, e a sessão não é aberta nem encerrada. Evidência:
  `cmj/api/views.py::AppSessionAuthView`.
- API-AUTH-007 [implementado] `GET /api/version` e `GET /api/auth/session` entregam o cookie
  `csrftoken`, de modo que o cliente tem o token antes de entrar. O v6 e o v2018 consultam
  `/api/version` ao abrir a página. Evidência: `cmj/api/views.py::AppVersionView.get`,
  `cmj/api/views.py::AppSessionAuthView.get`.
- API-AUTH-008 [implementado] `POST /api/auth/token` não exige token CSRF: a resposta é um token de
  API, e nenhum cookie de sessão é criado. Evidência: `cmj/api/views.py::AppTokenAuthView`.

### Troca da própria senha

- API-AUTH-017 [implementado] As telas em que quem já entrou troca a própria senha e informa a
  atual, `/user/edit/` e `/django-admin/password_change/`, têm o limite de `RATE_LIMITER_RATE`
  envios, numa contagem só, por usuário e à parte da do login. Passado o limite, a resposta é 429 e
  a senha informada não é avaliada. Em `/user/edit/`, todo envio conta, com ou sem troca de senha.
  Evidência: `cmj/core/services/s_limite_de_login.py::LIMITE_DA_SENHA_ATUAL`,
  `cmj/core/views_auth.py::CmjUserChangeView`,
  `cmj/core/admin_site.py::AdminDoPortal.password_change`.

### Token da API das contas

- API-AUTH-012 [implementado] `POST /api/recriar-token/<id>` troca o token da conta e devolve o
  novo. Exige `core.change_user`, a permissão da tela de edição de usuário, que chama a rota. Sem a
  permissão a resposta é 403, sem autenticação é 401, e o token fica como estava. Conta que não
  existe responde 404. O log diz quem renovou o token de quem, sem a chave. Evidência:
  `sapl/api/views.py::AdministraContas`, `sapl/api/views.py::RecriaTokenView`,
  `cmj/core/services/s_token_api.py::TokenDaApi.tem_acesso`,
  `cmj/core/services/s_token_api.py::TokenDaApi.renovar`.
- API-AUTH-013 [implementado] O token de um superusuário só é renovado por superusuário, pela regra
  das contas (CORE-CTA-001). Evidência: `cmj/core/services/s_token_api.py::TokenDaApi.alcanca`.
- API-AUTH-014 [implementado] A tela de edição de usuário mostra o token atual pela mesma regra de
  API-AUTH-012 e 013. A conta sem token abre com o campo vazio. Evidência:
  `cmj/core/forms_auth.py::CmjUserAdminForm.__init__`,
  `cmj/core/services/s_token_api.py::TokenDaApi.chave`.
- API-AUTH-015 [implementado] No admin do Django, a lista de tokens só abre para superusuário, mesmo
  que outra conta receba a permissão do model. A lista de contas não aceita filtro pelo token
  (resposta 400), e a página de excluir usuário diz que o token sai junto sem mostrar a chave.
  Evidência: `cmj/core/admin.py::SoDeSuperusuario`, `cmj/core/admin.py::TokenSoDeSuperusuarioAdmin`,
  `cmj/core/admin.py::UserAdmin.lookup_allowed`, `cmj/core/admin.py::UserAdmin.get_deleted_objects`,
  `cmj/core/services/s_token_api.py::TokenDaApi.sem_chaves`.

## Riscos de segurança

Nenhum risco encontrado nos itens 1 a 7, no recorte desta spec, em 2026-12-14.

## Dúvidas

Nenhuma.

## Fora do escopo

- As telas de usuário, além do campo do token: [contas.md](../core/contas.md).
- Limite por conta, além do limite por IP.
