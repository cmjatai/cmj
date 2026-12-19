# V8: troca de portal

Status: implementado
Última verificação: 2026-12-12 (branch `zoneamento-arquivo`, sobre o commit `e2bce9e3d`)
Código principal: `cmj/v8/services/s_portal.py`, `cmj/v8/middleware.py`, `cmj/v8/urls_raiz.py`,
`cmj/v8/views.py`, `_templates/v8/v8/partials/portal/`, `_templates/v8/v8/paginas/admin.html`,
`_frontend/v8/src/core/cookies.js`, `cmj/globalrules/map_rules.py`
Testes: `cmj/v8/tests/test_portal.py`, `cmj/zoneamento/tests/test_telas_arquivos.py`,
`_frontend/v8/tests/core/cookies.spec.js`
Quando ler: Antes de mexer na troca de portal, no cookie `v8_portal` ou em quem o emite.

O v8 vai substituir o v2018 com as mesmas URLs do portal. Esta capacidade monta só a troca: quem tem
a permissão de ligar o v8 (o superusuário e os grupos de V8-PORTAL-014 e 015) o liga no próprio navegador
por um cookie assinado e, com ele, o Django resolve as rotas com outro conjunto, em que as páginas já migradas para o v8 vêm antes do portal inteiro. Com
o cookie, `/` abre a página inicial do v8, `/admin` a página de administração (V8-PORTAL-013), e as
telas do CRUD gerado respondem nos prefixos escritos em `cmj/v8/urls_raiz.py`.

## Escopo

- Serviço: `cmj/v8/services/s_portal.py`. Middleware: `cmj/v8/middleware.py`, que só lê o cookie e
  escolhe o conjunto de rotas. Conjunto de rotas da raiz: `cmj/v8/urls_raiz.py`.
- Pontos de entrada: `POST /v8/portal/ativar/`, `POST /v8/portal/desativar/` e o próprio middleware,
  que vale para toda requisição.
- Botões: `_templates/v8/v8/partials/portal/ativar_v2018.html`, incluído pela página inicial do
  v2018, e o formulário de voltar, escrito no block `portal` de `_shell.html` (as parciais
  do shell são só as de V8-TPL-041).
- Legado tocado: `cmj/settings/middleware.py` (uma linha) e `_templates/v2018/path/pagina_inicial.html`
  (um `include`). As duas mudanças estão no Escopo de `arquitetura.md`.

## Regras

### Escolha das rotas

- V8-PORTAL-001 [implementado] Sem cookie `v8_portal` válido, a requisição usa o `ROOT_URLCONF`
  (`cmj.urls`) e nada muda. O `PortalV8Middleware` vem logo depois do `AuthenticationMiddleware`.
  Evidência: `cmj/v8/middleware.py::PortalV8Middleware.__call__`,
  `cmj/settings/middleware.py::MIDDLEWARE`.
- V8-PORTAL-002 [implementado] Com cookie válido, a requisição usa `cmj.v8.urls_raiz`: `/` responde
  com a capa do `cms`, com o tipo dela ligado, ou com a página inicial do v8, que é a reserva da
  capa (`docs/specs/cms/capa-destaques.md`, CMS-CAP-030), as duas no layout `landing`; e
  qualquer outro caminho resolve para o mesmo nome de rota, com os mesmos argumentos, que teria
  sem o cookie, porque o resto são as rotas do
  `cmj.urls`. Fora do endereço de conteúdo, a view também é a mesma. As ressalvas são três: as
  telas do CRUD gerado, montadas antes nos prefixos escolhidos ali, no namespace `autocrud`
  (`docs/specs/crud/telas-v8.md`, CRUD-TEL-001 e 007); a página de administração, em `/admin`
  (V8-PORTAL-013); e as duas rotas de conteúdo do CMS, que mantêm o padrão e o nome e passam pelo
  despachante do `cms`, que as entrega à view do portal (`docs/specs/cms/despachante.md`,
  CMS-DSP-002). O `reverse()` dos nomes do portal devolve os mesmos caminhos nos dois modos.
  Evidência: `cmj/v8/middleware.py::PortalV8Middleware.__call__`, `cmj/v8/urls_raiz.py:59`,
  `cmj/v8/urls_raiz.py::urlpatterns`.

### Cookie

- V8-PORTAL-003 [implementado] O cookie `v8_portal` tem `Path=/`, `HttpOnly`, `SameSite=Lax`,
  `Secure` fora do DEBUG e validade de 12 horas. O valor é o pk de quem o emitiu, assinado com data
  (`TimestampSigner`, `salt` próprio). A validade é conferida na leitura: cookie adulterado, sem
  assinatura, de outro `salt` ou vencido conta como ausente. O cookie continua valendo depois do
  logout (D1). Evidência: `cmj/v8/services/s_portal.py::cookie_ativar`,
  `cmj/v8/services/s_portal.py::ativo`.

### Ligar e desligar

- V8-PORTAL-004 [implementado] `POST /v8/portal/ativar/` grava o cookie e só atende quem tem a
  permissão `core.ativar_portal_v8` ("Ativar o novo portal (v8) no navegador", do model de
  usuário): o superusuário, que tem todas, e quem a recebe, como os grupos de V8-PORTAL-014 e 015 (D2).
  Conta inativa não emite. Anônimo vai para o login e quem não tem a permissão recebe o 403 do v8,
  os dois sem cookie. Depois volta para o destino de V8-PORTAL-006. Evidência:
  `cmj/v8/views.py:584-591`, `cmj/v8/services/s_portal.py::PERMISSAO_ATIVAR`,
  `cmj/v8/services/s_portal.py::pode_ativar`, `cmj/globalrules/__init__.py::PERMS_FOR_USERS`.
- V8-PORTAL-005 [implementado] `POST /v8/portal/desativar/` apaga o cookie para qualquer pessoa,
  inclusive anônima, e volta para o destino de V8-PORTAL-006. Evidência:
  `cmj/v8/views.py::DsVitrineView.get`, `cmj/v8/services/s_portal.py::cookie_desativar`.
- V8-PORTAL-006 [implementado] O destino é o campo `next` só quando ele é caminho do mesmo host:
  começa por `/`, não por `//`, não tem `\` e passa em `url_has_allowed_host_and_scheme`. Senão, o
  destino é `/`. Evidência: `cmj/v8/services/s_portal.py::destino`.
- V8-PORTAL-014 [implementado] O grupo "Testadores do V8" recebe a permissão de V8-PORTAL-004 e a
  leitura das telas das transferências federais (`docs/specs/transferegov/telas.md`, TGV-TEL-002)
  e do zoneamento (`docs/specs/zoneamento/dados.md`, ZON-DAD-080), e nasce vazio; o `post_migrate` o cria pelo `cmj/globalrules/map_rules.py`. As pessoas entram e saem dele
  nas telas de usuário e de operador de área de trabalho, que só o grupo de administradores alcança. Quem sai deixa de emitir o cookie, mas o que já emitiu continua valendo até
  vencer, como o de qualquer emissor (V8-PORTAL-003, D3). Item da varredura: 1. Evidência:
  `cmj/globalrules/map_rules.py:395-408`, `cmj/globalrules/__init__.py:64-65`.
- V8-PORTAL-015 [implementado] O grupo "Zoneamento - Gestão", que opera telas que só existem no v8
  (`docs/specs/zoneamento/atualizacao.md`, ZON-ATU-080), também recebe a permissão de V8-PORTAL-004, para
  não depender de outro grupo, e nasce vazio. Item da varredura: 1. Evidência:
  `cmj/globalrules/map_rules.py::rules_zoneamento_gestao`.

### Botões

- V8-PORTAL-007 [implementado] O botão "Conferir o novo portal" aparece na página inicial do v2018
  só para quem pode ligar o v8 (V8-PORTAL-004). O `include` fica fora dos fragmentos `{% cache %}` da página, de modo que
  nenhum cache guarda o botão para outro usuário. Evidência:
  `_templates/v2018/path/pagina_inicial.html:10`,
  `cmj/v8/templatetags/v8_tags.py::v8_portal_pode_ativar`.
- V8-PORTAL-008 [implementado] O botão "Voltar ao portal antigo" aparece na barra de serviço, à
  direita, antes da área do usuário (`shell.md`, V8-SHELL-064), nas páginas do v8 com shell quando a requisição tem o cookie válido, inclusive para anônimo, e volta para o mesmo
  caminho. Sem o cookie, não aparece. Evidência: `_templates/v8/v8/layouts/_shell.html:13`,
  `cmj/v8/templatetags/v8_tags.py::v8_portal_ativo`.

### Rotas da raiz

- V8-PORTAL-009 [implementado] `cmj.v8.urls_raiz` tem os próprios `handler404` e `handler403`, porque
  o Django lê o handler do conjunto de rotas da requisição: com o cookie, todo 404 e todo 403 de
  uma navegação é a página de erro do v8 (`docs/specs/cms/apelidos-erros.md`, CMS-APE-010 e 011).
  O 429 do rate limit continua o de `cmj.urls`, com o mesmo texto e o mesmo `Retry-After`.
  Evidência: `cmj/v8/urls_raiz.py:19`.
- V8-PORTAL-013 [implementado] Com o cookie, `/admin`, sem barra final, responde a página
  "Administração" do v8, aberta pelo menu do usuário (V8-SHELL-024): layout `app_sidebar`, com a
  sidebar da Administração (V8-SHELL-006), trilha com Início e Administração, e por enquanto sem
  conteúdo. Só aceita `GET` e `HEAD`. Sem o cookie,
  `/admin` não é página do v8 e cai no catch-all do `cmj.sigad`. Item da varredura: 1. Detalhes:
  - a página exige a permissão `core.menu_administracao` ("Mostrar Menu de Administração", do
    model de usuário), que o grupo de administradores recebe pelo `cmj/globalrules/map_rules.py`;
  - anônimo vai ao login, com retorno para `/admin`, e quem não tem a permissão recebe a página
    403 do v8.

  Evidência: `cmj/v8/urls_raiz.py:60-61`, `cmj/v8/views.py:253-270`,
  `_templates/v8/v8/paginas/admin.html:1`, `cmj/globalrules/map_rules.py::rules_group_admin`.

## Requisitos de segurança

- V8-PORTAL-010 [implementado] O cookie só escolhe o conjunto de rotas: não dá permissão. As views do
  v8 continuam conferindo o acesso pelo `AcessoV8Mixin`, a resposta do v8 continua com
  `Cache-Control: private`, e o serviço não recebe a requisição. Por isso, quem liga o v8 pelo grupo
  de V8-PORTAL-014 vê só o que as próprias permissões, ou a falta de login, já alcançam. Itens da
  varredura: 1 e 5.
  Evidência: `cmj/v8/middleware.py::PortalV8Middleware.__call__`, `cmj/v8/views.py::DsVitrineView`.
- V8-PORTAL-011 [implementado] Ligar e desligar aceitam só `POST` com CSRF. Um cookie forjado não
  vale, porque a assinatura depende da `SECRET_KEY`. Item da varredura: 6. Evidência:
  `cmj/v8/views.py::DsVitrineView`, `cmj/v8/views.py::DsVitrineView.get`,
  `cmj/v8/services/s_portal.py::_assinador`.
- V8-PORTAL-012 [implementado] As preferências do shell do v8 (tema, modo e sidebar) valem também
  nas páginas do v8 que respondem nos caminhos do portal, como as telas do CRUD gerado: os cookies
  delas têm `Path=/` (V8-ARQ-004). Antes, com `Path=/v8/`, o modo escolhido numa dessas páginas
  não chegava à seguinte. Item da varredura: 6; os cookies continuam só com valores da lista
  (V8-ARQ-067). Evidência: `_frontend/v8/src/core/cookies.js:27-37`,
  `cmj/v8/services/s_global.py::cookie_tema`.

## Riscos de segurança

Nenhum risco encontrado nos itens 1 a 7, em 2026-11-25, na revisão do código escrito. Nem em
2026-12-03, na revisão do grupo de testadores (V8-PORTAL-014): a permissão só emite o cookie; o
grupo é dado pelas telas de usuário e de operador de área de trabalho, que só o grupo de
administradores alcança (`cmj/globalrules/map_rules.py::rules_group_admin`); e o model de usuário
não tem rota na API.

## Dúvidas

- D1. O cookie vale depois do logout? Opções: continuar valendo até expirar, para conferir o v8 como
  anônimo, ou exigir superusuário logado a cada requisição. Recomendação: continuar valendo, com
  validade de 12 horas. Decisão: continua valendo (usuário, 2026-11-25).
- D2. Como liberar a troca de portal a um grupo de testadores? Opções: uma permissão própria no model
  de usuário, dada ao grupo pelo `map_rules` (como `core.menu_administracao`), ou conferir o nome do
  grupo no serviço. Recomendação: a permissão, que segue o padrão do projeto e não depende do nome
  do grupo. Decisão: a permissão `core.ativar_portal_v8` (usuário, 2026-12-03).
- D3. Quem sai do grupo perde o v8 na hora? Opções: o cookie já emitido vale até vencer, como hoje,
  ou o middleware confere a cada requisição se o emissor ainda tem a permissão, com uma consulta ao
  banco. Recomendação: vale até vencer, com as 12 horas de V8-PORTAL-003. Decisão: vale até vencer
  (usuário, 2026-12-03).

## Fora do escopo

- Migrar qualquer página além da inicial, e o `crud8`.
- Links do menu e da marca do v8, que continuam apontando para `/v8/...`.
- `Vary: Cookie` nas respostas do legado. Um cache na frente do Django pode entregar o `/` do v2018 a
  quem tem o cookie, o que só atrasa a troca.
- Service worker da raiz: continua o do v2018. O v8 registra só o de escopo `/v8/`.
