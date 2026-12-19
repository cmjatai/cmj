# V8: shell

Status: implementado
Última verificação: 2026-12-12 (branch `v8-capa-recorte`, sobre o commit `901eb9425`); V8-SHELL-067 no
mesmo dia (branch `cms-capa-solucoes`, sobre o commit `7c070a2d2`)
Código principal: `cmj/v8/services/s_menu.py`, `cmj/v8/services/s_menu_item.py`,
`cmj/v8/services/s_menu_administracao.py`, `cmj/v8/services/s_casa.py`, `cmj/v8/templatetags/v8_tags.py`,
`_templates/v8/v8/layouts/_shell.html`, `_templates/v8/v8/layouts/app_sidebar.html`,
`_templates/v8/v8/shell/`, `_frontend/v8/src/core/shell.js`, `_frontend/v8/src/core/rolagem.js`,
`_frontend/v8/src/core/ao_topo.js`,
`_frontend/v8/src/css/temas/oficial/shell.css`, `sapl/base/services/s_casa_legislativa.py`
Testes: `cmj/v8/tests/test_shell.py`, `sapl/base/tests/test_casa_legislativa_cache.py`,
`_frontend/v8/tests/core/shell.spec.js`, `_frontend/v8/tests/core/ao-topo.spec.js`,
`_frontend/v8/tests/core/rolagem.spec.js`, `_frontend/v8/tests/core/menu_estreito.spec.js`, `_frontend/v8/tests/core/router.spec.js`, `_frontend/v8/tests/core/fonte.spec.js`,
`_frontend/v8/tests/css/temas.spec.js`, `cmj/v8/tests/test_arquitetura.py`
Quando ler: Antes de mexer no shell do v8: barras, topbar, sidebar, trilha, menu por permissão,
cache ou modo claro e escuro.

O shell é a moldura dos layouts `landing`, `app_topbar` e `app_sidebar` (`templates.md`): a barra de serviço, a faixa da
marca, o cabeçalho,
o menu principal, breadcrumbs e, no `app_sidebar`, a barra lateral com o menu do contexto da
página. Quem o renderiza é o Django. O JavaScript só
acrescenta o recolher da sidebar, a rolagem fina das áreas que rolam, a troca de modo (claro ou escuro), o menu em drawer na tela
estreita, o fechar dos grupos do menu do cabeçalho e do menu do usuário e a marca compacta da topbar,
quando a faixa sai da tela.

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

- V8-SHELL-001 [implementado] Os menus são árvores, uma por contexto. O do usuário, o da
  demonstração e o da Administração são declarados no serviço, no registro `MENUS` de
  `s_menu.py`. O principal vem da porta de menu (`PortaDeMenu`): quem responde é a fonte
  registrada e, sem nenhuma, a fonte padrão, que é a árvore declarada (V8-SHELL-004;
  `docs/specs/cms/menu-do-site.md`). Cada item tem `id`, único na árvore, rótulo, destino, ícone,
  permissão exigida (nenhuma, uma, ou lista em que basta uma) e filhos, e pode ser título ou
  linha dentro de um grupo, ou link para fora do portal. O destino é uma URL ou um nome de rota
  do Django, resolvido ao montar o menu, para as telas do portal. A porta entrega também o
  painel de Acesso à Informação da faixa da marca, vazio sem fonte
  (`docs/specs/cms/acesso-informacao.md`, CMS-AIN-030).
  Evidência: `cmj/v8/services/s_menu_item.py::ItemMenu`, `cmj/v8/services/s_menu.py::PortaDeMenu`,
  `cmj/v8/services/s_menu.py::MENUS`.
- V8-SHELL-002 [implementado] `menu_para(usuario, ativo, contexto)` devolve só os itens do contexto
  que o usuário pode ver. Item sem permissão exigida aparece para todos, inclusive anônimo. Grupo
  sem filho visível some, e também o item cuja rota não existe no conjunto de rotas da requisição:
  o menu não leva a página que não responde. Evidência:
  `cmj/v8/services/s_menu.py::MenuVisivel._filtrar`, `cmj/v8/services/s_menu.py::menu_para`.
- V8-SHELL-003 [implementado] A view informa o item ativo pelo `id`. Esse item sai com
  `aria-current="page"`, e os grupos acima dele saem abertos, também no menu do usuário
  (V8-SHELL-024). Evidência: `cmj/v8/services/s_menu.py::MenuVisivel._filtrar`,
  `_templates/v8/v8/shell/menu_itens.html:14`, `_templates/v8/v8/shell/menu_usuario_itens.html:10`.
- V8-SHELL-004 [implementado] Sem fonte registrada na porta de menu, o menu principal só tem
  "Início", para todos. Com o `cms`, ele tem "Início" e, depois, o menu geral do site
  (`docs/specs/cms/menu-do-site.md`, CMS-MEN-010). "Início" leva à raiz do portal, `/`, e não a
  `/v8/`, pelo nome da rota da página inicial (V8-SHELL-001, D5). O grupo "Demonstração", com os
  itens de `demo.md`, e o grupo "Design system", com os de `ds.md`, ficam no menu do usuário
  (V8-SHELL-024, D3). A sidebar da demonstração tem só os itens do grupo "Demonstração" (D1).
  Evidência: `cmj/v8/services/s_menu.py::MENU`, `cmj/v8/services/s_menu.py::FonteDeMenuPadrao`,
  `cmj/v8/services/s_menu.py::MENU_DEMONSTRACAO`, `cmj/v8/services/s_menu.py::MENUS`.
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
  `cmj/v8/templatetags/v8_tags.py::v8_menu_lateral`,
  `cmj/v8/services/s_menu.py::MenuVisivel.tem_itens`, `cmj/v8/views.py:43-77`,
  `_templates/v8/v8/shell/menu.html:2-3`.
- V8-SHELL-007 [implementado] A primeira linha da sidebar é um botão com o título do contexto, em
  negrito, e uma seta (D1). Detalhes:
  - o título é o mesmo texto que a trilha da página do contexto mostra ("Administração",
    "Demonstração"); contexto sem título registrado usa "Menu";
  - em tela larga, o botão recolhe e expande a sidebar (V8-SHELL-031): expandida, a seta aponta
    para a esquerda; recolhida, o título some e sobra a seta, para a direita;
  - em tela estreita, a sidebar fica só com essa linha, uma barra no topo da página, que abre o
    menu da seção como drawer, com o título dela (V8-SHELL-032);
  - o cabeçalho fica com um botão de menu só, o do menu principal.

  Evidência: `_templates/v8/v8/layouts/app_sidebar.html:19-23`, `cmj/v8/services/s_menu.py:117-121`,
  `cmj/v8/services/s_menu.py::MenuVisivel.titulo`, `_frontend/v8/src/css/temas/oficial/shell.css:1094-1131`, `_frontend/v8/src/css/temas/oficial/shell.css:1137-1176`.
- V8-SHELL-006 [implementado] A árvore da Administração é o contexto da página Administração e das
  telas do CRUD gerado, e reproduz as tabelas auxiliares do v2018. Detalhes:
  - é a junção de `cmj_sistema.html` e `menu_tabelas_auxiliares.yaml`, na ordem da página
    `/sistema/`, com os mesmos grupos, rótulos e destinos;
  - os grupos levam o título de lá (`h2` ou `title`) sem a palavra "Módulo";
  - cada grupo exige `core.menu_tabelas_auxiliares`, a permissão da página `/sistema/`;
  - a tela migrada para o v8 leva à nova, como o Trecho, em `/admin/core/trecho`; o yaml do v2018
    não muda;
  - o grupo LexML fica de fora, porque as rotas dele não existem: o app não está instalado;
  - depois das tabelas auxiliares vêm os grupos próprios do v8, cada um com a permissão dele:
    o do CMS, com as trilhas de rota e a conferência delas, que exige
    `cms.list_trilhaderota` (`docs/specs/cms/trilhas.md`, CMS-TRI-040), e o do zoneamento, com os
    arquivos da Prefeitura, a conferência das zonas e os cadastros, que exige `zoneamento.list_arquivodezoneamento`
    (`docs/specs/zoneamento/atualizacao.md`, ZON-ATU-060);
  - cada grupo tem um ícone próprio do sprite, para aparecer na sidebar recolhida (D2);
  - nas telas do CRUD gerado, o item ativo é `<app_label>-<model_name>`.

  Evidência: `cmj/v8/services/s_menu_administracao.py:1-18`, `cmj/v8/views.py:268`,
  `cmj/v8/autocrud.py::V8CrudMixin`, `cmj/v8/services/s_autocrud.py::TelasDoCrud.menu_ativo`.

### Cache do menu

- V8-SHELL-010 [implementado] O HTML do menu fica em `{% cache %}` com chave formada pela versão do
  menu, por um hash do conjunto de permissões do usuário, pela parte que a fonte do menu
  principal informa (`docs/specs/cms/menu-do-site.md`, CMS-MEN-020), pelo contexto e pelo `id` do
  item ativo. Usuários com as mesmas permissões, e a mesma parte da fonte, compartilham a entrada.
  Evidência: `_templates/v8/v8/shell/menu.html:6`.
- V8-SHELL-011 [implementado] Mudança nas permissões de um usuário aparece no menu na requisição
  seguinte, sem invalidação, porque o hash muda. Evidência:
  `cmj/v8/services/s_global.py::hash_permissoes`.
- V8-SHELL-012 [implementado] O trecho em cache não contém nome, avatar, token CSRF, mensagem nem
  outro dado próprio de um usuário. Evidência: `_templates/v8/v8/shell/menu.html:6`,
  `_templates/v8/v8/layouts/_shell.html:15`.

### Topbar e breadcrumbs

- V8-SHELL-020 [implementado] A topbar tem, nesta ordem: em tela estreita, o botão "Menu"; a marca
  compacta (V8-SHELL-061); o menu principal; e, no fim, o link "Pesquisar", que leva a
  `/pesquisar/` e funciona sem JavaScript. O modo, a troca de portal e a área do usuário ficam na
  barra de serviço (V8-SHELL-064), e não nela. Os três layouts com shell têm o botão do menu
  principal, que só aparece em tela estreita; o botão da sidebar fica na própria sidebar
  (V8-SHELL-007). Evidência: `_templates/v8/v8/layouts/_shell.html:36`, `_templates/v8/v8/layouts/_shell.html:56`, `_templates/v8/v8/layouts/app_sidebar.html:7`.
- V8-SHELL-021 [implementado] As breadcrumbs são pares de rótulo e URL, montados pela porta de
  trilha na resposta da página: a view informa só os níveis que ela conhece, entre onde a tela
  se pendura e a tela, e não escreve a trilha pronta (`docs/specs/cms/trilhas.md`, CMS-TRI-010 e
  060). Sem fonte registrada, a trilha é "Início", os níveis da tela e a tela. A lista começa por
  "Início", na raiz do portal, `/`, como o item do menu e o brasão da faixa (D5). O último item
  não é link e tem `aria-current="page"`. A página que não declara níveis não mostra
  breadcrumbs, e o layout `landing` também não.
  Evidência: `_templates/v8/v8/layouts/_shell.html:65`,
  `cmj/v8/services/s_global.py::TRILHA_INICIO`, `cmj/v8/views.py::dados_layout`,
  `cmj/v8/services/s_trilha.py::FonteDeTrilhaPadrao`.
- V8-SHELL-022 [implementado] Dentro de uma zona SPA, a rota atual acrescenta seus níveis às
  breadcrumbs do servidor, a partir de `meta.breadcrumb`. Evidência:
  `_frontend/v8/src/core/ZoneOutlet.vue:31`.
- V8-SHELL-023 [implementado] Os três layouts com shell usam `header`, `nav` com rótulo, `main` e um
  link "Ir para o conteúdo" como primeiro elemento focável. Evidência:
  `_templates/v8/v8/layouts/_shell.html:6`.
- V8-SHELL-024 [implementado] O avatar e o primeiro nome do usuário, a primeira palavra do nome de
  exibição, abrem o menu do usuário, um `<details>` que abre e fecha também sem JavaScript. O
  avatar é o do v8, decorativo, com as iniciais na falta da imagem (`avatar.md`). Em tela
  estreita o gatilho mostra só o avatar, e o primeiro nome fica só para o leitor de tela. As opções, menos "Sair", são a árvore do usuário,
  `MENU_USUARIO` no registro `MENUS`, filtrada como as outras (V8-SHELL-002) e montada em toda
  página, fora do cache do menu, como o resto da barra de serviço (D3). Dentro do menu:
  - a primeira linha é o nome inteiro;
  - "Administração", com o ícone de engrenagem, leva a `/admin` e só aparece com a troca de
    portal, porque a rota só existe nas rotas da raiz, e para quem tem a permissão que a página
    exige, `core.menu_administracao` (V8-PORTAL-013);
  - abaixo dela, o grupo "Demonstração", só para superusuário, e o grupo "Design system", para
    quem entrou;
  - cada grupo é um submenu, outro `<details>`, que abre no próprio painel, também sem
    JavaScript, com uma seta que gira ao abrir; os filhos ficam alinhados ao rótulo do grupo;
  - o item da página atual sai marcado, e o grupo dele chega aberto (V8-SHELL-003);
  - com os submenus abertos, o painel rola sem passar da altura da tela;
  - "Sair" é sempre a última opção.

  Evidência: `_templates/v8/v8/layouts/_shell.html:18-34`,
  `_templates/v8/v8/shell/menu_usuario_itens.html:5`, `cmj/v8/services/s_menu.py::MENU_USUARIO`,
  `cmj/v8/templatetags/v8_tags.py::v8_primeiro_nome`,
  `_frontend/v8/src/css/temas/oficial/shell.css:752`,
  `_frontend/v8/src/css/temas/oficial/shell.css:841`.
- V8-SHELL-025 [implementado] O menu do usuário fecha como os grupos do menu do cabeçalho
  (V8-SHELL-035), em qualquer largura: ao clicar fora dele, ao abrir um grupo do menu ou o painel
  de Acesso à Informação e com ESC, que devolve o foco ao gatilho. Abrir um submenu dele, ou
  clicar dentro de um, não o fecha.
  Evidência: `_frontend/v8/src/core/shell.js:22-27`,
  `_frontend/v8/src/core/shell.js:152`.

### Sidebar

- V8-SHELL-030 [implementado] O estado da sidebar fica no cookie `v8_sidebar`, com valor `expandida`
  ou `recolhida`. Nas páginas do layout `app_sidebar` com barra lateral (V8-SHELL-005), o Django
  lê o cookie e renderiza `<html data-sidebar="...">`, de modo que a página já chega no estado
  certo. Sem cookie, vale `expandida`. Os outros layouts, e o `app_sidebar` sem barra lateral, não
  emitem o atributo. Evidência:
  `_templates/v8/v8/layouts/app_sidebar.html:4`, `_frontend/v8/src/css/temas/oficial/shell.css:1076`.
- V8-SHELL-031 [implementado] O botão da sidebar, a primeira linha dela (V8-SHELL-007), alterna o
  estado, grava o cookie e atualiza o atributo sem recarregar a página. Evidência: `_frontend/v8/src/core/shell.js:83`.
- V8-SHELL-032 [implementado] Em tela estreita a sidebar não ocupa a lateral: fica só a primeira
  linha, uma barra no topo da página. O mesmo botão abre o menu da seção (`#v8-menu-lateral`) como
  drawer, com o título do contexto, pelo componente de `overlays.md`, e não altera o cookie. Evidência: `_frontend/v8/src/core/boot.js:23-34`, `_frontend/v8/src/core/shell.js:144`.
- V8-SHELL-033 [implementado] Com o JavaScript desligado, o menu continua visível e seus links
  funcionam, em qualquer largura, na sidebar e no cabeçalho. Quem garante é o CSS, com
  `@media (scripting: none)`. O menu do usuário e os submenus dele são `<details>`, que abrem sem
  script. Evidência: `_frontend/v8/src/css/temas/oficial/shell.css:1404`.

- V8-SHELL-036 [implementado] Com a sidebar recolhida, que só mostra os ícones (D2):
  - em tela larga, abrir um grupo dela, por clique, Enter ou Espaço, expande a sidebar, grava o
    cookie e abre o grupo, em vez de abrir filhos que, sem ícone, não apareceriam;
  - cada item e a primeira linha da sidebar levam o nome como dica ao passar o mouse; expandida, a
    dica sai, porque o nome está à vista;
  - recolher a sidebar fecha o grupo que estiver aberto nela, e a página que chega recolhida, em
    tela larga, começa com os grupos fechados, embora o servidor abra o do item ativo; expandir de
    novo não reabre nada. Em tela estreita os grupos não mudam, porque o menu da seção abre no
    drawer.

  Evidência: `_frontend/v8/src/core/shell.js:91-103`, `_frontend/v8/src/core/shell.js:105-133`,
  `_frontend/v8/src/core/shell.js:194`, `_frontend/v8/src/core/shell.js:238-242`.
- V8-SHELL-037 [implementado] Toda área que rola dentro da página tem a mesma barra de rolagem, em
  todo navegador: uma linha fina, sobre o conteúdo e sem ocupar largura, como a barra sobreposta do
  Firefox (D11). Vale na vertical e na horizontal, e sem marcar nada: a sidebar, os painéis do
  topo, drawers, modals, listas, tabelas largas, campos de texto e o que vier depois. Detalhes:
  - com o JavaScript no ar (`<html data-v8-rolagem-fina>`), o CSS esconde as barras nativas de dentro
    da página; sem JavaScript, elas ficam (V8-SHELL-033);
  - a linha aparece quando o mouse se move sobre a área ou quando ela rola, por roda, toque, teclado
    ou foco, e some depois de 1 s parada; sob o mouse ela fica à vista e engrossa;
  - o tamanho da linha é proporcional à parte visível do conteúdo, com um mínimo, e a posição segue
    a rolagem; sem o que rolar, não há linha;
  - a linha fica na parte da área que está à vista: numa tabela mais alta que a tela, no pé da tela.
    Ela acompanha a área que se move e some com a que se fecha;
  - arrastar a linha com o botão principal rola o conteúdo na mesma proporção, sem selecionar texto,
    e ela não some durante o arraste; a roda sobre a linha rola a área;
  - mexer na linha conta como mexer na área: não fecha o painel, o drawer nem o menu em que ela está;
  - são duas linhas na página toda, uma por sentido, no fim do `<body>`, acima de todas as camadas
    (`--z-rolagem`, `overlays.md`, V8-OVL-001). Nada é posto dentro da área, que pode ter espaço
    interno e ser montada pelo Vue;
  - a linha fica fora da leitura de tela (`aria-hidden`);
  - a cor vem do texto do tema em vigor (`--cor-rolagem` e, sob o mouse, `--cor-rolagem-forte`) e, no
    alto contraste do sistema, da cor de texto dele;
  - a barra da página inteira continua a do navegador, sempre à vista e na largura dela, com a mesma
    cor: é a que diz que há mais página. A `AreaRolagem` (`componentes.md`) desenha as próprias
    barras, na mesma cor.

  Evidência: `_frontend/v8/src/core/rolagem.js:66`, `_frontend/v8/src/core/rolagem.js:192`,
  `_frontend/v8/src/core/rolagem.js:228`, `_frontend/v8/src/core/rolagem.js:334-334`,
  `_frontend/v8/src/core/rolagem.js:334`, `_frontend/v8/src/core/boot.js:55`,
  `_frontend/v8/src/css/temas/oficial/shell.css:928`, `_frontend/v8/src/css/temas/oficial/shell.css:13`.

### Menu no cabeçalho

- V8-SHELL-034 [implementado] Em `app_topbar`, `landing` e `app_sidebar` o menu principal fica no
  cabeçalho, na horizontal, com os filhos de cada grupo num painel suspenso (V8-SHELL-005). Em tela
  estreita ele sai do cabeçalho, e o botão `data-v8-acao="menu"`, que só aparece nessa largura, o
  abre como drawer, sem gravar cookie.
  Evidência: `_frontend/v8/src/core/shell.js:209`, `_frontend/v8/src/css/temas/oficial/shell.css:1116`.
- V8-SHELL-035 [implementado] No menu do cabeçalho, em tela larga, o grupo do item ativo começa
  fechado, embora o servidor o entregue aberto, para a sidebar. Um grupo aberto fecha ao clicar fora
  dele, ao abrir outro grupo ou o painel de Acesso à Informação da faixa, que fecha do mesmo jeito
  (`docs/specs/cms/acesso-informacao.md`, CMS-AIN-041), ou com ESC, que devolve o foco ao rótulo do
  grupo. Os grupos da sidebar não são afetados. Evidência: `_frontend/v8/src/core/shell.js:152`,
  `_frontend/v8/src/core/shell.js:162`, `_frontend/v8/src/css/temas/oficial/shell.css:1385`.

### Faixa da marca e marca compacta

- V8-SHELL-060 [implementado] Nos três layouts com shell, uma faixa acima do cabeçalho mostra o
  brasão da casa, "Câmara Municipal de <município>" e, embaixo, "Poder Legislativo", num link para a
  raiz do portal, `/` (D4, D5). Detalhes:
  - é a região `faixa` dos layouts (`templates.md`, V8-TPL-020), fora do `<header>`, logo depois
    da barra de serviço (V8-SHELL-064);
  - rola com a página, e a topbar, que vem depois dela, fica presa no topo;
  - em tela estreita é a mesma faixa, mais baixa, com o brasão menor; com a letra aumentada, o
    painel da direita desce para a linha de baixo, em vez de sair da tela;
  - à direita, tem o painel de Acesso à Informação, com o selo do PNTP
    (`docs/specs/cms/acesso-informacao.md`, CMS-AIN-032);
  - a faixa e a topbar ficam sobre a mesma cor, a da superfície do tema (`--cor-topo`), sem
    textura: branca no claro, e o brasão aparece nas cores dele (D8);
  - o topo alinha com a largura do conteúdo nos layouts centralizados e com a borda da página no
    `app_sidebar`, que é fluido;
  - o `minimal` não a tem.

  Evidência: `_templates/v8/v8/layouts/_shell.html:46`, `_frontend/v8/src/css/temas/oficial/shell.css:448`, `_frontend/v8/src/css/temas/oficial/shell.css:85`, `_frontend/v8/src/css/temas/oficial/tokens.css:91`.
- V8-SHELL-061 [implementado] A marca da topbar é compacta: o brasão pequeno e "Câmara de
  <município>", no lugar do antigo "PortalCMJ" (D4), num link para a raiz do portal, `/`, como a
  faixa (D5). Detalhes:
  - enquanto a faixa está à vista, a marca compacta fica fechada, fora do foco e da leitura de
    tela;
  - quando a faixa sai da tela, o `shell.js`, avisado por um `IntersectionObserver` (sem ouvir cada
    rolagem), marca `<html data-v8-topo="compacto">`, e ela se abre da esquerda para a direita, com
    os tokens de movimento, que se zeram com `prefers-reduced-motion`; a faixa voltando à vista a
    fecha de novo (`data-v8-topo="faixa"`);
  - sem faixa na página, ou sem o observador, ela fica aberta desde o início; sem JavaScript,
    também;
  - só em tela bem estreita, abaixo de 40rem, mostra apenas o brasão. Com o menu na linha, de 64rem
    para cima, o nome aparece sempre (decisão do responsável, 2026-12-11): quem cede espaço é o
    menu, com os itens mais juntos e a pesquisa só com o ícone, e, abaixo de 74rem, também com a
    letra mais estreita, para tudo caber numa linha.

  Evidência: `_templates/v8/v8/layouts/_shell.html:54`, `_frontend/v8/src/core/shell.js:175`,
  `_frontend/v8/src/core/shell.js:234`, `_frontend/v8/src/css/temas/oficial/shell.css:687`,
  `_frontend/v8/src/css/temas/oficial/shell.css:713`.
- V8-SHELL-062 [implementado] O brasão e o nome vêm do cadastro da `CasaLegislativa`, lido pelo
  `casa_cache()` (D4). Detalhes:
  - o brasão é uma miniatura do `logotipo` com 128 px de largura e a altura proporcional, gerada
    na primeira vez e reaproveitada depois, como a do avatar; sem logotipo, ou se a miniatura
    falhar, não há brasão;
  - os nomes saem do município do cadastro: "Câmara Municipal de <município>" e "Câmara de
    <município>"; a identidade entrega também o prefixo e o município separados, para a marca do
    rodapé, que destaca a cidade (`templates.md`, V8-TPL-025);
  - sem casa cadastrada, ou sem município, vale "PortalCMJ", sem subtítulo nem brasão;
  - a faixa, a marca compacta e o rodapé (`templates.md`, V8-TPL-025) usam a mesma leitura,
    guardada na requisição: uma miniatura por página, que o navegador reduz a 3.5rem na faixa e
    mostra com 128 px de largura no rodapé (D6).

  Evidência: `cmj/v8/services/s_casa.py::IdentidadeDaCasa`,
  `cmj/v8/services/s_casa.py::MiniaturaDoBrasao`, `cmj/v8/services/s_casa.py::FonteDaIdentidade`,
  `cmj/v8/templatetags/v8_tags.py::v8_identidade`, `_templates/v8/v8/layouts/_shell.html:98`.

- V8-SHELL-063 [implementado] O cadastro da casa, lido pelo `casa_cache()` em toda página (a
  faixa, a marca compacta, a marca e a localização do rodapé e o context processor do SAPL), fica
  um dia em cache. Alterar ou excluir o cadastro apaga essa entrada, e a próxima leitura busca a
  casa no banco: a mudança aparece na página seguinte. A chave e a invalidação ficam na classe
  `CacheDaCasaLegislativa`, ligada ao `post_save` e ao `post_delete` da `CasaLegislativa` (D7).
  O update em lote não dispara signal e não limpa o cache. Evidência:
  `sapl/base/services/s_casa_legislativa.py::CacheDaCasaLegislativa`,
  `sapl/base/signals.py::signal_materia_materialegislativa_disable_cache`,
  `sapl/base/models.py::CasaLegislativa.casa_cache`.
- V8-SHELL-064 [implementado] A barra de serviço é a primeira região dos três layouts com shell,
  depois do link de pular: uma linha fina, na cor profunda do tema, que sai da tela com a rolagem
  (D8). Detalhes:
  - à esquerda, como a pessoa vê o portal: a barra de acessibilidade, com o botão de modo
    (`barra-acessibilidade.md`);
  - à direita, quem ela é: o botão "Voltar ao portal antigo", com a troca de portal ligada
    (`portal.md`, V8-PORTAL-008), e a área do usuário. Autenticado vê o avatar e o primeiro nome,
    que abrem o menu do usuário (V8-SHELL-024); anônimo vê "Entrar", com retorno para a página
    atual;
  - não fica em cache;
  - em tela estreita é a mesma linha: os botões ficam só com o ícone, e o nome, para o leitor de
    tela;
  - o rodapé usa a mesma cor profunda (`templates.md`, V8-TPL-025).

  Evidência: `_templates/v8/v8/layouts/_shell.html:10`, `_templates/v8/v8/layouts/_shell.html:12`, `_templates/v8/v8/layouts/_shell.html:36`, `_frontend/v8/src/css/temas/oficial/shell.css:96`.
- V8-SHELL-065 [implementado] Embaixo da topbar corre a linha do brise: 1px na cor dos brises da
  fachada (`--cor-brise`) e, encostado embaixo, 1px na cor da sombra deles (`--cor-brise-sombra`),
  sem desenho nem textura (D9). A altura dos dois é `--altura-brise`. Fica presa no topo com a
  topbar; a sidebar e as laterais começam depois dela. A classe `v8-brise` a desenha fora do topo. O
  item da página atual e o grupo que a contém têm, apoiada nela, uma barra na cor de acento
  (V8-TEMA-019). Evidência: `_frontend/v8/src/css/temas/oficial/shell.css:384`, `_frontend/v8/src/css/temas/oficial/shell.css:353`, `_frontend/v8/src/css/temas/oficial/shell.css:1293`.
- V8-SHELL-066 [implementado] Com o topo compacto (V8-SHELL-061), a topbar presa vira um vidro
  fosco: o conteúdo passa por baixo dela desfocado (D10). Detalhes:
  - o fundo é `--cor-topo-vidro`, a cor do topo com 82% de opacidade, e o desfoque é `--desfoque`,
    com as cores um pouco mais vivas; a linha do brise continua sólida, e os painéis que se abrem
    do menu, opacos;
  - com a faixa da marca à vista, o topo é opaco;
  - todo texto do topo se lê com ao menos 4,5:1 sobre qualquer fundo, até uma foto preta no modo
    claro ou branca no escuro. Por isso o nome da página atual e o da pesquisa, coloridos enquanto
    a faixa está à vista, ficam na cor do texto sobre o vidro; a barra e os ícones, que pedem 3:1,
    continuam coloridos;
  - sem `backdrop-filter` no navegador, o topo continua opaco, porque transparente sem desfoque
    misturaria os textos. Também fica opaco para quem pediu ao sistema menos transparência
    (`prefers-reduced-transparency`), mais contraste (`prefers-contrast`) ou cores forçadas, e no
    tema `contraste`;
  - a classe `v8-vidro` aplica o mesmo efeito fora do topo.

  Evidência: `_frontend/v8/src/css/temas/oficial/shell.css:364-379`, `_frontend/v8/src/css/temas/oficial/shell.css:1278`,
  `_frontend/v8/src/css/temas/oficial/tokens.css:92`, `_frontend/v8/src/css/temas/oficial/tokens.css:148`.

### Voltar ao topo

- V8-SHELL-067 [implementado] Nos três layouts com shell, um botão redondo flutua no canto de baixo,
  à direita, e leva de volta ao topo da página (D12). Detalhes:
  - só aparece depois de rolados 10% do que a página tem para rolar, e some de novo acima disso. A
    conta é refeita quando a página cresce ou a tela muda de tamanho; página que não rola não o
    mostra;
  - o clique sobe a página devagar ou, para quem pediu menos movimento ao sistema, de uma vez. O foco
    volta ao começo da página: o próximo Tab cai no link de pular;
  - enquanto não aparece, fica fora do Tab e do leitor de tela. Sem JavaScript, não aparece;
  - fica embaixo da topbar, dos painéis que se abrem dela, dos drawers e dos modals, e recua com o
    drawer que empurra a página e com o que se encaixa à direita;
  - no fim da página, para em cima do rodapé, sem cobrir nada dele. Em tela com menos de 48rem de
    largura ou 40rem de altura, onde o rodapé é quase da altura da tela, fica fixo no canto, e o
    rodapé termina com o espaço dele;
  - não ocupa espaço na página e não sai na impressão.

  Evidência: `_frontend/v8/src/core/ao_topo.js:8`, `_frontend/v8/src/core/ao_topo.js:54`,
  `_frontend/v8/src/core/ao_topo.js:66`, `_templates/v8/v8/layouts/_shell.html:86`,
  `_frontend/v8/src/css/temas/oficial/shell.css:1457`, `_frontend/v8/src/css/temas/oficial/shell.css:1513`.

### Modo claro e escuro

- V8-SHELL-040 [implementado] O modo fica no cookie `v8_modo`, com valor `claro` ou `escuro`. O
  Django renderiza `<html data-modo="...">` a partir dele. Sem cookie, o atributo não é emitido e o
  CSS segue `prefers-color-scheme`, sem JavaScript. Evidência: `_frontend/v8/src/core/shell.js:43`,
  `_frontend/v8/src/css/temas/oficial/tokens.css:267`.
- V8-SHELL-041 [implementado] O botão de modo alterna entre claro e escuro a partir do modo em
  vigor, grava o cookie, atualiza o atributo e o `<meta name="theme-color">`, sem recarregar. O
  botão informa o estado por `aria-pressed`. Evidência: `_frontend/v8/src/core/shell.js:66`.
- V8-SHELL-042 [retirada] Toda cor vinha de token com valor nos dois modos, e cor literal só existia
  em `src/css/tokens.css`. Substituída por V8-TEMA-012 e V8-TEMA-013.

## Requisitos de segurança

- V8-SHELL-050 [implementado] O menu não protege nada: a URL de um item escondido responde 403 ou
  redireciona ao login conforme a view dela. Item da varredura: 1. Evidência:
  `cmj/v8/views.py::PaginaNaoEncontrada`.
- V8-SHELL-051 [implementado] Com cache real, dois usuários de permissões diferentes recebem menus
  diferentes, e nenhum recebe item que não pode ver. Item da varredura: 5. Evidência:
  `cmj/v8/services/s_global.py::hash_permissoes`.
- V8-SHELL-052 [implementado] Valor de `v8_sidebar` ou `v8_modo` fora da lista válida é ignorado e
  nunca chega ao HTML. Item da varredura: 6. Evidência: `_frontend/v8/src/core/shell.js:65`.
- V8-SHELL-053 [implementado] O link "Entrar" leva como retorno só o caminho e a query da página
  atual, codificados, sem host. "Sair" usa a rota de logout existente. Item da varredura: 6.
  Evidência: `_templates/v8/v8/layouts/_shell.html:36`.

## Riscos de segurança

Nenhum risco encontrado nos itens 1 a 7, em 2026-11-21, e de novo em 2026-11-28, no menu do
usuário: ele fica fora do cache (V8-SHELL-012) e o link "Administração" não protege nada, porque a
página confere o acesso (V8-PORTAL-013). O shell não alcança código legado além dos links de login
e logout e, na faixa da marca, da leitura do cadastro da `CasaLegislativa` (V8-SHELL-062), também
revisada em 2026-11-28: o cadastro é público, o brasão sai pela URL da mídia, escapada no
template, e a miniatura, mesmo pedida por anônimo, é gerada uma vez e reaproveitada (item 7); não há
rota nova.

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
- D3. Demonstração e design system no menu do usuário. Pedido do responsável (2026-11-28): os
  dois grupos saem do menu principal e entram no menu do usuário, abaixo de "Administração", que
  ganha o ícone de engrenagem; o menu do usuário passa a ter submenus para os grupos e os itens
  deles; a demonstração continua só para superusuário, e o design system, por estar no menu do
  usuário, basta ter entrado. Na implementação, a escolha foi declarar o menu do usuário como
  árvore do serviço (`MENU_USUARIO`), com "Administração" resolvida pela rota, como os itens do
  portal, e os submenus como `<details>` que abrem no próprio painel, que funcionam sem JavaScript
  e na tela estreita. As páginas do design system continuam públicas (D1 de `ds.md`): só a entrada
  no menu exige ter entrado.
- D4. Cabeçalho no estilo do portal da Câmara de Pradópolis. Pedido do responsável (2026-11-28),
  a partir do portal de Pradópolis: no topo da página, o brasão e o nome da casa numa faixa acima do
  menu; ao rolar, essa parte some e o menu, preso no topo, fica com uma marca compacta. Decisões, as
  três na opção recomendada: vale nos três layouts com shell (as outras opções eram só `landing` e
  `app_topbar`, ou só `landing`); o nome curto é "Câmara de Jataí" (as outras eram "CM Jataí" e
  "PortalCMJ"); em tela estreita, o mesmo comportamento, com a faixa mais baixa (a outra era não
  ter faixa no celular). Complemento do responsável: o brasão vem do
  `CasaLegislativa.casa_cache`. Na implementação, os nomes também saem do cadastro, pelo
  município, porque o nome cadastrado traz o "- GO"; e o brasão é uma miniatura de 128 px, porque o
  logotipo cadastrado tem 714 KB. Segundo complemento do responsável, no mesmo dia: a imagem
  `assets/imgs/bg.png` vai de fundo na parte azul do cabeçalho.
- D5. Para onde levam o "Início" e a marca. Pedidos do responsável (2026-11-28): o item "Início" do
  menu principal e o brasão da faixa levam à raiz do portal, `/`, e não a `/v8/`; e a faixa fica 5%
  mais escura que a topbar (V8-SHELL-060). A marca compacta da topbar acompanha a faixa, porque toma
  o lugar dela ao rolar: o mesmo brasão não leva a dois lugares. A mudança do item do menu subiu
  a `VERSAO_MENU`, para o HTML em cache não servir o endereço antigo. Complemento do responsável,
  no mesmo dia: a trilha também começa por "Início" em `/`; todas as views e o CRUD gerado usam a
  mesma constante, `s_global.TRILHA_INICIO` (V8-SHELL-021).
- D6. O brasão no rodapé. Pedido do responsável (2026-11-28): a marca do rodapé é o mesmo brasão
  da faixa, numa miniatura com pelo menos 128 px de largura; a faixa usa a mesma, para não
  gerar duas, e o navegador a reduz a 3.5rem na faixa e a mostra com 128 px no rodapé. A miniatura,
  que cabia num quadrado de 128 px (mais estreita que isso num brasão mais alto que largo), passou
  a ter 128 px de largura e a altura proporcional. O nome do arquivo gerado muda com o tamanho, e a
  primeira página depois da mudança gera a miniatura nova.
- D7. Cache do cadastro da casa. Pedido do responsável (2026-11-28): o `casa_cache()` guardava a
  casa por um dia, sem limpar a entrada quando o cadastro mudava, e o rodapé passou a mostrar
  endereço e telefone; a mudança do cadastro levava até um dia para aparecer. Agora alterar ou
  excluir o cadastro limpa a entrada (V8-SHELL-063). No legado, só a chave literal do
  `casa_cache()` passou à constante da classe nova.

- D8. O topo repensado. Pedido do responsável (2026-12-11): rever o topo pela beleza e pela
  usabilidade, com o lugar dos controles do usuário, da volta ao portal antigo, da acessibilidade e
  do Acesso à Informação. Opções para a cor: (a) topo claro, com só a primeira linha, fina, na cor
  profunda; (b) marca e menu sobre o azul, com a mesma arrumação. Recomendação: (a): o brasão
  aparece nas cores dele, e a página fica mais leve. Decisão (2026-12-11): (a). Com isso saem do
  topo a textura do `bg.png`, que no branco vira sujeira e continua no rodapé (revê o segundo
  complemento da D4), e a faixa 5% mais escura que a topbar (revê a D5). Os controles ficam por
  vizinhança: como a pessoa vê o portal, quem ela é, a casa e o que ela procura.
- D9. A linha embaixo do topo. A primeira versão desenhava a fachada em miniatura, com as lâminas
  laranja entre as aletas brancas. Decisão do responsável (2026-12-11), ao ver a tela: a cor fica, o
  efeito sai; no lugar, uma linha sólida, de 1px na
  `--cor-brise` e 1px na `--cor-brise-sombra`, depois de ver na tela só a primeira, com 1px e 2px. A foto da capa continua com as
  aletas e com os brises que se abrem (`docs/specs/cms/capa-destaques.md`, CMS-CAP-039).
- D10. O topo preso em vidro fosco. Pedido do responsável (2026-12-11): ao rolar, quando só o menu
  fica preso, ele esfumaça o que passa por baixo. A opacidade saiu da medição do contraste na tela:
  com 78%, texto colorido sobre foto chegava a 3,9:1; com 82%, ele ainda ficava perto de 4,2:1 no
  pior caso, e por isso os nomes trocam de cor (V8-SHELL-066).
- D11. Onde a rolagem fina vale. Ela nasceu na sidebar e passou ao corpo dos drawers, um elemento
  marcado de cada vez. Pedido do responsável (2026-12-11): levá-la ao painel de Acesso à Informação e
  fazer dela o padrão de qualquer lugar com rolagem. Opções: (a) marcar também as outras áreas;
  (b) uma linha só para a página, levada à área da vez, sem marcação. Escolhida a (b): a tela nova
  já nasce com ela, e a área não precisa de cuidado com espaço interno. A barra da página inteira
  fica de fora, porque escondê-la tiraria de quem chega o sinal de que há mais conteúdo.
- D12. O botão de voltar ao topo (V8-SHELL-067). Pedido do responsável (2026-12-12): fixo, flutuante,
  embaixo à direita, só depois de rolados 10% da página. Três escolhas na implementação, medidas na
  tela: os 10% são do que a página tem para rolar, e não da altura dela; no fim da página, o canto
  direito do rodapé tem o Radar e o funcionamento, que o botão cobriria, e por isso ele para em cima
  do rodapé; e no celular, com o rodapé de 619 px numa tela de 844, parar em cima dele esconderia o
  botão justo no fim, e por isso ali ele continua fixo. O layout `minimal`, o da sala de situação em
  tela cheia, não tem o botão.

## Fora do escopo

- O conteúdo do menu principal, o do site para anônimo: por enquanto é o menu do v8 (D1).
- O menu principal em painéis, com a transição entre grupos: `menu-paineis.md`, desejado.
- Preferências guardadas no perfil do usuário, no banco.
- Busca e notificações na topbar.
