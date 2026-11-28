# V8: shell

Status: implementado
Última verificação: 2026-11-28 (branch `v8_migrate`, sobre o commit `c446f8e0d`)
Código principal: `cmj/v8/services/s_menu.py`, `cmj/v8/services/s_menu_item.py`,
`cmj/v8/services/s_menu_administracao.py`, `cmj/v8/templatetags/v8_tags.py`,
`_templates/v8/v8/layouts/_shell.html`, `_templates/v8/v8/layouts/app_sidebar.html`,
`_templates/v8/v8/shell/`, `_frontend/v8/src/core/shell.js`,
`_frontend/v8/src/css/temas/oficial/shell.css`
Testes: `cmj/v8/tests/test_shell.py`, `_frontend/v8/tests/core/shell.spec.js`,
`_frontend/v8/tests/core/menu_estreito.spec.js`, `_frontend/v8/tests/core/router.spec.js`, `_frontend/v8/tests/core/fonte.spec.js`,
`cmj/v8/tests/test_arquitetura.py`

O shell é a moldura dos layouts `landing`, `app_topbar` e `app_sidebar` (`templates.md`): cabeçalho,
o menu principal, breadcrumbs e, no `app_sidebar`, a barra lateral com o menu do contexto da
página. Quem o renderiza é o Django. O JavaScript só
acrescenta o recolher da sidebar, a troca de modo (claro ou escuro), o menu em drawer na tela estreita e o fechar dos
grupos do menu do cabeçalho e do menu do usuário.

## Escopo

- Serviço: `cmj/v8/services/s_menu.py`, com o item em `s_menu_item.py` e a árvore da
  Administração em `s_menu_administracao.py`.
- Pontos de entrada: as tags `{% v8_menu %}` e `{% v8_menu_lateral %}`, o `boot.js` do drawer
  do menu em tela estreita, os blocks de
  `v8/layouts/_shell.html` e de `v8/layouts/app_sidebar.html`, e a parcial `v8/shell/menu.html`.
- Legado tocado: nenhum. O shell só aponta para as rotas existentes de login e logout, e a árvore
  da Administração, para as telas do portal; o `menu_tabelas_auxiliares.yaml` e o
  `cmj_sistema.html` do v2018 não mudam.

## Regras

### Menu

- V8-SHELL-001 [implementado] Os menus são árvores declaradas no serviço, uma por contexto, no
  registro `MENUS` de `s_menu.py`: o principal, o da demonstração e o da Administração. Cada item
  tem `id`, único na árvore, rótulo, destino, ícone, permissão exigida (nenhuma, uma, ou lista em
  que basta uma) e filhos. O destino é uma URL do v8 ou um nome de rota do Django, resolvido ao
  montar o menu, para as telas do portal. Evidência: `cmj/v8/services/s_menu_item.py:7`,
  `cmj/v8/services/s_menu.py:97`.
- V8-SHELL-002 [implementado] `menu_para(usuario, ativo, contexto)` devolve só os itens do contexto
  que o usuário pode ver. Item sem permissão exigida aparece para todos, inclusive anônimo. Grupo
  sem filho visível some, e também o item cuja rota não existe no conjunto de rotas da requisição:
  o menu não leva a página que não responde. Evidência: `cmj/v8/services/s_menu.py:149-172`,
  `cmj/v8/services/s_menu.py:175`.
- V8-SHELL-003 [implementado] A view informa o item ativo pelo `id`. Esse item sai com
  `aria-current="page"`, e os grupos acima dele saem abertos. Evidência:
  `cmj/v8/services/s_menu.py:167`, `_templates/v8/v8/shell/menu_itens.html:9`.
- V8-SHELL-004 [implementado] O menu principal tem "Início", o grupo "Demonstração", com os itens de
  `demo.md`, só para superusuário, e o grupo "Design system", com os de `ds.md`, para todos. A
  sidebar da demonstração tem só os itens do grupo "Demonstração" (D1). Evidência:
  `cmj/v8/services/s_menu.py:65`, `cmj/v8/services/s_menu.py:25`, `cmj/v8/services/s_menu.py:97`.
- V8-SHELL-005 [implementado] O menu principal está no cabeçalho de todo layout com shell; só o
  `minimal` não o tem. A página informa o contexto do menu (`dados_layout(..., contexto=...)`), e a
  sidebar é sempre a do contexto (D1):
  - no `app_sidebar`, a barra lateral mostra a árvore do contexto da página, no `nav`
    `#v8-menu-lateral` ("Menu da seção"), ao lado do menu principal, que é o `#v8-menu-principal`;
  - sem contexto, com contexto sem árvore ou com árvore sem item que o usuário veja, o
    `app_sidebar` não tem barra lateral nem `data-sidebar`;
  - `app_topbar` e `landing` não têm barra lateral, qualquer que seja o contexto;
  - as páginas da demonstração usam o contexto dela; o design system não tem contexto.

  Evidência: `_templates/v8/v8/layouts/app_sidebar.html:3-27`,
  `cmj/v8/templatetags/v8_tags.py:113-123`, `cmj/v8/services/s_menu.py:126-128`,
  `cmj/v8/views.py:35-52`, `_templates/v8/v8/shell/menu.html:2-3`.
- V8-SHELL-007 [implementado] A primeira linha da sidebar é um botão com o título do contexto, em
  negrito, e uma seta (D1). Detalhes:
  - o título é o mesmo texto que a trilha da página do contexto mostra ("Administração",
    "Demonstração"); contexto sem título registrado usa "Menu";
  - em tela larga, o botão recolhe e expande a sidebar (V8-SHELL-031): expandida, a seta aponta
    para a esquerda; recolhida, o título some e sobra a seta, para a direita;
  - em tela estreita, a sidebar fica só com essa linha, uma barra no topo da página, que abre o
    menu da seção como drawer, com o título dela (V8-SHELL-032);
  - o cabeçalho fica com um botão de menu só, o do menu principal.

  Evidência: `_templates/v8/v8/layouts/app_sidebar.html:19-23`, `cmj/v8/services/s_menu.py:89-93`,
  `cmj/v8/services/s_menu.py:122-124`, `_frontend/v8/src/css/temas/oficial/shell.css:280-317`, `_frontend/v8/src/css/temas/oficial/shell.css:323-362`.
- V8-SHELL-006 [implementado] A árvore da Administração é o contexto da página Administração e das
  telas do CRUD gerado, e reproduz as tabelas auxiliares do v2018. Detalhes:
  - é a junção de `cmj_sistema.html` e `menu_tabelas_auxiliares.yaml`, na ordem da página
    `/sistema/`, com os mesmos grupos, rótulos e destinos;
  - os grupos levam o título de lá (`h2` ou `title`) sem a palavra "Módulo";
  - cada grupo exige `core.menu_tabelas_auxiliares`, a permissão da página `/sistema/`;
  - a tela migrada para o v8 leva à nova, como o Trecho, em `/admin/core/trecho`; o yaml do v2018
    não muda;
  - o grupo LexML fica de fora, porque as rotas dele não existem: o app não está instalado;
  - cada grupo tem um ícone próprio do sprite, para aparecer na sidebar recolhida (D2);
  - nas telas do CRUD gerado, o item ativo é `<app_label>-<model_name>`.

  Evidência: `cmj/v8/services/s_menu_administracao.py:1-18`, `cmj/v8/views.py:205`,
  `cmj/v8/autocrud.py:49-54`, `cmj/v8/services/s_autocrud.py:27-31`.

### Cache do menu

- V8-SHELL-010 [implementado] O HTML do menu fica em `{% cache %}` com chave formada pela versão do
  menu, por um hash do conjunto de permissões do usuário, pelo contexto e pelo `id` do item ativo.
  Usuários com as mesmas permissões compartilham a entrada. Evidência: `_templates/v8/v8/shell/menu.html:6`.
- V8-SHELL-011 [implementado] Mudança nas permissões de um usuário aparece no menu na requisição
  seguinte, sem invalidação, porque o hash muda. Evidência: `cmj/v8/services/s_global.py:218`.
- V8-SHELL-012 [implementado] O trecho em cache não contém nome, avatar, token CSRF, mensagem nem
  outro dado próprio de um usuário. Evidência: `_templates/v8/v8/shell/menu.html:6`,
  `_templates/v8/v8/layouts/_shell.html:22`.

### Topbar e breadcrumbs

- V8-SHELL-020 [implementado] A topbar tem a marca, o botão de modo e a área do usuário, e não fica
  em cache. Os três layouts com shell têm o botão do menu principal, que só aparece em tela
  estreita; o botão da sidebar fica na própria sidebar (V8-SHELL-007). Autenticado vê o avatar e o
  primeiro nome, que abrem o menu do usuário
  (V8-SHELL-024). Anônimo vê "Entrar", com retorno para a página atual. Evidência: `_templates/v8/v8/layouts/_shell.html:9`,
  `_templates/v8/v8/layouts/app_sidebar.html:6-10`.
- V8-SHELL-021 [implementado] As breadcrumbs vêm da lista que a view informa, de pares rótulo e URL.
  O último item não é link e tem `aria-current="page"`. O layout `landing` não mostra breadcrumbs.
  Evidência: `_templates/v8/v8/layouts/_shell.html:58`.
- V8-SHELL-022 [implementado] Dentro de uma zona SPA, a rota atual acrescenta seus níveis às
  breadcrumbs do servidor, a partir de `meta.breadcrumb`. Evidência:
  `_frontend/v8/src/core/ZoneOutlet.vue:31`.
- V8-SHELL-023 [implementado] Os três layouts com shell usam `header`, `nav` com rótulo, `main` e um
  link "Ir para o conteúdo" como primeiro elemento focável. Evidência:
  `_templates/v8/v8/layouts/_shell.html:6`.
- V8-SHELL-024 [implementado] O avatar e o primeiro nome do usuário, a primeira palavra do nome de
  exibição, abrem o menu do usuário, um `<details>` que abre e fecha também sem JavaScript. Em
  tela estreita o gatilho mostra só o avatar. Dentro do menu:
  - a primeira linha é o nome inteiro;
  - "Administração" leva a `/admin` e só aparece com a troca de portal, porque a rota só existe
    nas rotas da raiz, e para quem tem a permissão que a página exige, `core.menu_administracao`
    (V8-PORTAL-013);
  - "Sair" é sempre a última opção.

  Evidência: `_templates/v8/v8/layouts/_shell.html:25-44`,
  `cmj/v8/templatetags/v8_tags.py:127-131`, `_frontend/v8/src/css/temas/oficial/shell.css:90`.
- V8-SHELL-025 [implementado] O menu do usuário fecha como os grupos do menu do cabeçalho
  (V8-SHELL-035), em qualquer largura: ao clicar fora dele, ao abrir um grupo do menu e com ESC,
  que devolve o foco ao gatilho. Evidência: `_frontend/v8/src/core/shell.js:20-23`,
  `_frontend/v8/src/core/shell.js:146`.

### Sidebar

- V8-SHELL-030 [implementado] O estado da sidebar fica no cookie `v8_sidebar`, com valor `expandida`
  ou `recolhida`. Nas páginas do layout `app_sidebar` com barra lateral (V8-SHELL-005), o Django
  lê o cookie e renderiza `<html data-sidebar="...">`, de modo que a página já chega no estado
  certo. Sem cookie, vale `expandida`. Os outros layouts, e o `app_sidebar` sem barra lateral, não
  emitem o atributo. Evidência:
  `_templates/v8/v8/layouts/app_sidebar.html:4`, `_frontend/v8/src/css/temas/oficial/shell.css:262`.
- V8-SHELL-031 [implementado] O botão da sidebar, a primeira linha dela (V8-SHELL-007), alterna o
  estado, grava o cookie e atualiza o atributo sem recarregar a página. Evidência: `_frontend/v8/src/core/shell.js:77`.
- V8-SHELL-032 [implementado] Em tela estreita a sidebar não ocupa a lateral: fica só a primeira
  linha, uma barra no topo da página. O mesmo botão abre o menu da seção (`#v8-menu-lateral`) como
  drawer, com o título do contexto, pelo componente de `overlays.md`, e não altera o cookie. Evidência: `_frontend/v8/src/core/boot.js:20-31`, `_frontend/v8/src/core/shell.js:138`.
- V8-SHELL-033 [implementado] Com o JavaScript desligado, o menu continua visível e seus links
  funcionam, em qualquer largura, na sidebar e no cabeçalho. Quem garante é o CSS, com
  `@media (scripting: none)`. Evidência: `_frontend/v8/src/css/temas/oficial/shell.css:438`.

- V8-SHELL-036 [implementado] Com a sidebar recolhida, que só mostra os ícones (D2):
  - em tela larga, abrir um grupo dela, por clique, Enter ou Espaço, expande a sidebar, grava o
    cookie e abre o grupo, em vez de abrir filhos que, sem ícone, não apareceriam;
  - cada item e a primeira linha da sidebar levam o nome como dica ao passar o mouse; expandida, a
    dica sai, porque o nome está à vista;
  - recolher a sidebar fecha o grupo que estiver aberto nela, e a página que chega recolhida, em
    tela larga, começa com os grupos fechados, embora o servidor abra o do item ativo; expandir de
    novo não reabre nada. Em tela estreita os grupos não mudam, porque o menu da seção abre no
    drawer.

  Evidência: `_frontend/v8/src/core/shell.js:85-97`, `_frontend/v8/src/core/shell.js:99-127`,
  `_frontend/v8/src/core/shell.js:169`, `_frontend/v8/src/core/shell.js:212-216`.

### Menu no cabeçalho

- V8-SHELL-034 [implementado] Em `app_topbar`, `landing` e `app_sidebar` o menu principal fica no
  cabeçalho, na horizontal, com os filhos de cada grupo num painel suspenso (V8-SHELL-005). Em tela
  estreita ele sai do cabeçalho, e o botão `data-v8-acao="menu"`, que só aparece nessa largura, o
  abre como drawer, sem gravar cookie.
  Evidência: `_frontend/v8/src/core/shell.js:184`, `_frontend/v8/src/css/temas/oficial/shell.css:302`.
- V8-SHELL-035 [implementado] No menu do cabeçalho, em tela larga, o grupo do item ativo começa
  fechado, embora o servidor o entregue aberto, para a sidebar. Um grupo aberto fecha ao clicar fora
  dele, ao abrir outro grupo ou com ESC, que devolve o foco ao rótulo do grupo. Os grupos da sidebar
  não são afetados. Evidência: `_frontend/v8/src/core/shell.js:146`,
  `_frontend/v8/src/core/shell.js:156`, `_frontend/v8/src/css/temas/oficial/shell.css:424`.

### Modo claro e escuro

- V8-SHELL-040 [implementado] O modo fica no cookie `v8_modo`, com valor `claro` ou `escuro`. O
  Django renderiza `<html data-modo="...">` a partir dele. Sem cookie, o atributo não é emitido e o
  CSS segue `prefers-color-scheme`, sem JavaScript. Evidência: `_frontend/v8/src/core/shell.js:37`,
  `_frontend/v8/src/css/temas/oficial/tokens.css:93`.
- V8-SHELL-041 [implementado] O botão de modo alterna entre claro e escuro a partir do modo em
  vigor, grava o cookie, atualiza o atributo e o `<meta name="theme-color">`, sem recarregar. O
  botão informa o estado por `aria-pressed`. Evidência: `_frontend/v8/src/core/shell.js:60`.
- V8-SHELL-042 [retirada] Toda cor vinha de token com valor nos dois modos, e cor literal só existia
  em `src/css/tokens.css`. Substituída por V8-TEMA-012 e V8-TEMA-013.

## Requisitos de segurança

- V8-SHELL-050 [implementado] O menu não protege nada: a URL de um item escondido responde 403 ou
  redireciona ao login conforme a view dela. Item da varredura: 1. Evidência: `cmj/v8/views.py:110`.
- V8-SHELL-051 [implementado] Com cache real, dois usuários de permissões diferentes recebem menus
  diferentes, e nenhum recebe item que não pode ver. Item da varredura: 5. Evidência:
  `cmj/v8/services/s_global.py:218`.
- V8-SHELL-052 [implementado] Valor de `v8_sidebar` ou `v8_modo` fora da lista válida é ignorado e
  nunca chega ao HTML. Item da varredura: 6. Evidência: `_frontend/v8/src/core/shell.js:59`.
- V8-SHELL-053 [implementado] O link "Entrar" leva como retorno só o caminho e a query da página
  atual, codificados, sem host. "Sair" usa a rota de logout existente. Item da varredura: 6.
  Evidência: `_templates/v8/v8/layouts/_shell.html:46`.

## Riscos de segurança

Nenhum risco encontrado nos itens 1 a 7, em 2026-11-21, e de novo em 2026-11-28, no menu do
usuário: ele fica fora do cache (V8-SHELL-012) e o link "Administração" não protege nada, porque a
página confere o acesso (V8-PORTAL-013). O shell não alcança código legado além dos links de login
e logout.

## Dúvidas

- D1. A sidebar por contexto. Decisão do responsável (2026-11-28): a sidebar é sempre a do contexto
  da página; contexto sem menu mostra o menu principal no cabeçalho, que será o menu principal do
  site, para anônimo (conteúdo ainda a definir). A página sem contexto vai ao cabeçalho (opção
  recomendada): as páginas da demonstração ganham o contexto dela, para o "Layout app_sidebar"
  continuar demonstrando a sidebar, e o design system fica no cabeçalho. Complemento do responsável,
  no mesmo dia: o menu principal só não aparece no layout `minimal`; nos outros, está sempre no
  cabeçalho, também ao lado da sidebar do contexto. Com isso a sidebar da demonstração deixou de
  repetir o menu principal e ficou só com os itens dela. Segundo complemento do responsável, no
  mesmo dia: dois botões de sanduíche no cabeçalho não é usual, e o do menu principal é o que
  importa em tela estreita. O botão da sidebar vira a primeira linha dela, com o título do
  contexto em negrito e a seta que a recolhe (V8-SHELL-007). Em tela estreita, a escolha foi a
  opção recomendada: essa linha vira uma barra no topo da página, que abre o menu da seção como
  drawer; a outra opção era pôr o menu da seção dentro do drawer do menu principal. Na mesma
  revisão, o botão do menu principal, que aparecia também em tela larga porque o `.v8-btn` do
  `componentes.css` vencia a regra que o escondia, passou a sumir de fato a partir de 64rem.
- D2. Ícones da Administração e grupo na sidebar recolhida. Recolhida, a sidebar só mostra ícones,
  e os itens de dentro dos grupos não têm ícone. Decisão do responsável (2026-11-28): cada grupo
  ganha um ícone do sprite (pino, contatos, pasta, jornal, engrenagem, pessoas, martelo, grupo,
  bandeira, documento com "+", documento, balança, parágrafo, microfone e maleta), desenhados no
  estilo dos que já existiam; e clicar num grupo com a sidebar recolhida a expande e abre o grupo
  (opção recomendada; a outra era um painel suspenso ao lado da sidebar recolhida). Complemento
  do responsável, no mesmo dia: ao recolher a sidebar expandida, o grupo aberto nela fecha.

## Fora do escopo

- O conteúdo do menu principal, o do site para anônimo: por enquanto é o menu do v8 (D1).
- Preferências guardadas no perfil do usuário, no banco.
- Busca e notificações na topbar.
