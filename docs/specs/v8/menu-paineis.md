# V8: menu principal em painéis

Status: desejado
Última verificação: 2026-11-28 (branch `v8_migrate`, sobre o commit `cf48be079`)
Código principal: a criar; vai alterar `cmj/v8/services/s_menu.py`, `cmj/v8/services/s_menu_item.py`,
`_templates/v8/v8/shell/menu.html` e `_frontend/v8/src/componentes/MenuNavegacao.vue`
Testes: a criar
Quando ler: Antes de implementar o menu principal em painéis, ainda desejado.

O menu principal do cabeçalho, em tela larga, abre cada grupo num painel largo, e a troca entre
grupos com o painel aberto é uma transformação contínua, como no menu do stripe.com/br. A base
continua sendo o HTML do Django, com todos os links, para busca e para quem está sem JavaScript; o
painel é um enriquecimento que entra depois do carregamento.

A implementação espera o menu do site existir (D1). Até lá, esta spec é a referência.

## Escopo

- Onde: o menu principal do cabeçalho (`#v8-menu-principal`) dos layouts com shell, em tela larga.
  Hoje ele é HTML do Django com grupos em `<details>` (`shell.md`, V8-SHELL-034 e 035).
- Serviço: a árvore continua em `s_menu.MENUS` (contexto principal), filtrada pelo `MenuVisivel`
  (V8-SHELL-002); o item ganha o que o painel precisa (D2).
- Pontos de entrada planejados: nenhuma rota nova. O template `v8/shell/menu.html` emite o HTML do
  menu e as props de uma ilha, registrada em `_frontend/v8/src/core/ilhas.js`, que monta o
  `MenuNavegacao` no modo de painéis.
- Componente: o `MenuNavegacao` (`componentes.md`) ganha a viewport comum e as animações por
  direção, como um modo.
- Legado tocado: nenhum.

## Referência: o menu do stripe.com/br

Medido em 2026-11-28, no Chrome, quadro a quadro, numa janela de 1874 × 903 px. Os valores são o
ponto de partida da implementação, não exigência de precisão.

| Momento | O que acontece | Medida |
| --- | --- | --- |
| Abrir | Espera com o ponteiro sobre o gatilho antes de abrir | cerca de 200 ms |
| Abrir | Painel colado ao cabeçalho, da largura do conteúdo; cabeçalho e painel viram um cartão branco com sombra | 1262 px de largura |
| Abrir | A seta do gatilho gira para cima | |
| Abrir | A página atrás fica clara e desfocada | desfoque de cerca de 12 px |
| Trocar | A viewport anima a altura até a do conteúdo novo | 658 → 439 px em cerca de 330 ms |
| Trocar | O conteúdo antigo some, deslizando para o lado oposto | cerca de 80 ms, uns 7 px |
| Trocar | O novo entra do lado de onde o ponteiro veio | de cerca de 250 px até 0 em uns 500 ms |
| Trocar | Opacidade do conteúdo novo | 0 → 1 em cerca de 250 ms |
| Trocar | Curva das transições | `cubic-bezier(0.4, 0, 0.2, 1)` |
| Fechar | Espera depois que o ponteiro sai do menu | cerca de 300 ms |

A estrutura é a do `NavigationMenu` do Radix, a mesma do Reka UI: uma viewport comum envolve o
conteúdo de cada grupo, e cada conteúdo recebe a direção do movimento ao entrar e ao sair.

## Regras

### Base sem JavaScript

- V8-MNP-001 [desejado] O Django renderiza o menu principal inteiro no HTML: cada grupo, cada seção
  e cada link, com `href`, rótulo e descrição, na ordem da árvore, dentro do `{% cache %}` do menu
  (V8-SHELL-010). Buscador e navegador sem JavaScript leem todos os links sem executar script.
  Evidência: a criar.
- V8-MNP-002 [desejado] Sem JavaScript, ou antes de a ilha montar, o menu funciona como hoje:
  grupos em `<details>` que abrem por clique e links comuns (V8-SHELL-033 e 034).
  Evidência: a criar.
- V8-MNP-003 [desejado] A ilha recebe por `json_script` a mesma árvore que o HTML mostra, saída do
  mesmo `menu_para`: os mesmos itens, rótulos, URLs e ordem. O componente não busca o menu no
  servidor. Evidência: a criar.

### Painel em tela larga

- V8-MNP-010 [desejado] Em tela larga, com a ilha montada, cada grupo abre um painel largo, colado
  à topbar e da largura do conteúdo (`--largura-conteudo`), sobre a página. A topbar e o painel
  formam um cartão só, com a sombra do tema, e a seta do gatilho gira ao abrir. Evidência: a criar.
- V8-MNP-011 [desejado] Com mouse, o painel abre depois de uma espera curta sobre o gatilho, para
  não abrir com o ponteiro só de passagem (referência: 200 ms). Clique, toque, Enter, Espaço e seta
  para baixo abrem na hora (D3). Evidência: a criar.
- V8-MNP-012 [desejado] O painel organiza o grupo em colunas com título, e cada link pode ter uma
  linha de descrição. Uma coluna de destaques, com fundo próprio, pode ficar à direita (D2). O link
  da página atual sai com `aria-current="page"`, e o gatilho do grupo dele fica marcado.
  Evidência: a criar.
- V8-MNP-013 [desejado] Os painéis dos grupos ficam numa viewport comum. Com o painel aberto,
  passar a outro gatilho não fecha nem reabre. Detalhes, com a referência medida:
  - a viewport anima a altura até a do conteúdo novo (cerca de 330 ms);
  - o conteúdo antigo sai logo, para o lado oposto ao movimento;
  - o novo entra deslizando do lado de onde o ponteiro veio: da direita quando ele vai para a
    direita, da esquerda quando vai para a esquerda (cerca de 250 px; opacidade em uns 250 ms,
    deslocamento em uns 500 ms).

  Evidência: a criar.
- V8-MNP-014 [desejado] Tirar o ponteiro do menu e do painel fecha depois de uma espera, cancelada
  se ele voltar (referência: 300 ms). ESC fecha e devolve o foco ao gatilho, e clicar fora fecha.
  Evidência: a criar.
- V8-MNP-015 [desejado] Enquanto o painel está aberto, a página atrás fica coberta por uma camada
  do tema, mais clara e desfocada, e clicar nela fecha o painel. A camada não bloqueia a rolagem
  (D4). Evidência: a criar.
- V8-MNP-016 [desejado] Durações e curvas vêm de tokens de movimento do `tokens.css` do oficial
  (V8-TEMA-011). Com `prefers-reduced-motion`, a troca de conteúdo e de altura acontece sem
  animação (D6). Evidência: a criar.

### Outras larguras e entradas

- V8-MNP-020 [desejado] Em tela estreita não há painel: o menu principal abre no drawer, como hoje
  (V8-SHELL-034), com os grupos e as seções em `<details>` (D5). Evidência: a criar.
- V8-MNP-021 [desejado] Em aparelho sem ponteiro que paire, como o toque, o gatilho abre e fecha o
  painel por toque, sem a espera do mouse. Evidência: a criar.

### Componente e acessibilidade

- V8-MNP-030 [desejado] O efeito é um modo do componente base `MenuNavegacao` (`componentes.md`),
  sobre o `NavigationMenu` do Reka UI com `NavigationMenuViewport` e a direção do movimento que ele
  informa. Sem o modo, o componente continua como hoje. O modo aparece na vitrine (V8-DS-007).
  Evidência: a criar.
- V8-MNP-031 [desejado] Os papéis ARIA e o teclado do `NavigationMenu` são preservados: `nav` com
  rótulo, gatilhos com `aria-expanded` e `aria-controls`, setas entre os gatilhos e Tab para dentro
  do painel. Os textos que o Reka UI traz em inglês saem em português (V8-CMP-008).
  Evidência: a criar.
- V8-MNP-032 [desejado] Com a ilha montada, o fechar dos grupos do cabeçalho pelo `shell.js`
  (V8-SHELL-035) deixa de valer para o menu principal: quem abre e fecha é o componente.
  Evidência: a criar.

## Requisitos de segurança

- V8-MNP-050 [desejado] O menu não protege nada (V8-SHELL-050). A ilha só recebe os itens que o
  usuário pode ver, pelo mesmo filtro do HTML, e nenhum item escondido chega às props. Item da
  varredura: 1. Evidência: a criar.
- V8-MNP-051 [desejado] As props da ilha têm só rótulo, URL, descrição, ícone e estado de ativo dos
  itens, sem nenhum dado do usuário. Item da varredura: 2. Evidência: a criar.
- V8-MNP-052 [desejado] As props vão por `json_script` (V8-ARQ-062), e o componente mostra rótulos
  e descrições como texto, sem `v-html`. Item da varredura: 4. Evidência: a criar.
- V8-MNP-053 [desejado] Se as props ficarem dentro do `{% cache %}` do menu, a chave continua com o
  hash das permissões (V8-SHELL-010 e 051): usuários de permissões diferentes nunca recebem as
  props um do outro. Item da varredura: 5. Evidência: a criar.
- V8-MNP-054 [desejado] Abrir, trocar e fechar painéis não faz requisição ao servidor: o conteúdo
  já está na página. Item da varredura: 7. Evidência: a criar.
- V8-MNP-055 [desejado] Link do menu para fora do portal, se houver, abre com `rel="noopener"`, e
  imagem de destaque só vem de arquivo estático ou da mídia pública. Itens da varredura: 3 e 6.
  Evidência: a criar.

## Riscos de segurança

Nenhum risco encontrado nos itens 1 a 7, em 2026-11-28: a capacidade ainda não tem código, e o
código existente que ela vai alcançar, o menu do shell, tem a varredura dele em `shell.md`.

## Dúvidas

- D1. O conteúdo do menu principal do site: grupos, seções, links, descrições e destaques. É a
  decisão que destrava a implementação. Decisão (2026-11-29): o menu principal é a navegação
  `menu` do `cms`, com "Início" na frente (`docs/specs/cms/menu-do-site.md`, D1). Os grupos são
  os dela, e os cabeçalhos de dentro dos grupos são as seções dos painéis. Descrição por link e
  coluna de destaques continuam em aberto, na D2.
- D2. A forma dos dados. O painel precisa de seções (colunas com título), de descrição por link e,
  talvez, de uma coluna de destaques. Recomendação: ampliar o `ItemMenu` com `descricao` e com um
  nível de seção dentro do grupo (grupo, seção, link), e o destaque como uma seção marcada, para
  manter uma árvore só, com o mesmo filtro e o mesmo cache. Alternativa: uma estrutura própria para
  o menu do site. Decisão: pendente.
- D3. Abrir com o ponteiro por cima ou só por clique. Recomendação: por cima, com a espera curta,
  em tela larga com mouse, e por clique, toque e teclado sempre. Alternativa: só por clique, mais
  previsível e igual em todo aparelho. Decisão: pendente.
- D4. O fundo da página com o painel aberto. Recomendação: camada clara com desfoque leve, como no
  Stripe, que tira a atenção da página. Alternativas: só a sombra do cartão, ou a camada sem
  desfoque, mais leve para aparelho modesto. Decisão: pendente.
- D5. A tela estreita. Recomendação: o drawer de hoje, com grupos e seções em `<details>`.
  Alternativa: o painel em tela cheia. Decisão: pendente.
- D6. Os tokens de movimento. A referência usa cerca de 250, 330 e 500 ms, e o oficial só tem
  `--duracao` (180 ms). Recomendação: tokens novos no oficial para o menu (curta, média e longa),
  zerados com `prefers-reduced-motion`. Alternativa: reaproveitar `--duracao`, com um movimento
  mais curto que o do Stripe. Decisão: pendente.

## Fora do escopo

- O menu do usuário (V8-SHELL-024) e a sidebar.
- Destaques dinâmicos, como as últimas notícias dentro do painel.
- Busca dentro do menu.
