# CMS: menu do site

Status: implementado; aprovado pelo responsável em 2026-11-29
Última verificação: 2026-11-29 (commit `085f6cd16`)
Código principal: `cmj/v8/services/s_menu.py`, `cmj/v8/services/s_menu_item.py`,
`cmj/cms/services/s_menu_do_site.py`, `cmj/cms/services/s_trilhas.py`,
`_templates/v8/v8/shell/menu.html`, `_templates/v8/v8/shell/menu_itens.html`
Testes: `cmj/cms/tests/test_menu_do_site.py`, `cmj/v8/tests/test_shell.py`
Quando ler: Antes de mexer no menu principal do v8, no cache do menu ou no item da página atual.

Esta é a mini-spec da parte D7 do `roteiro.md`. Hoje o menu principal do v8, o do cabeçalho, só
tem "Início", escrito no código. O menu geral do portal já está no `cms` desde a C6, como a
navegação `menu`. Esta parte faz o menu principal do v8 sair dessa navegação, para o usuário da
requisição, sem o v8 conhecer o `cms`: por uma porta, como a da trilha.

As cinco dúvidas foram decididas pelo responsável em 2026-11-29, todas na opção recomendada, e
todas as regras estão implementadas, com teste.

A aparência em painéis largos, com animação, é outra spec (`docs/specs/v8/menu-paineis.md`) e
não entra aqui: o menu continua com os grupos que abrem por clique, como o v8 já faz. Esta parte
decide a D1 daquela spec, que é o conteúdo do menu. As regras da navegação estão em
`navegacao.md`; as do menu do v8, em `docs/specs/v8/shell.md`, V8-SHELL-001 a 012.

## O que os dados mostram

Medição de 2026-11-29 no banco de desenvolvimento, com a sessão em somente leitura. A navegação
`menu` tem 61 itens para o anônimo, em dois níveis:

| Tipo | Itens | Exemplo |
| --- | --- | --- |
| Atalho | 46 | "Notícias", que leva a `/noticias` |
| Grupo | 4 | "Institucional", "Vereadores", "Mídias", "Atos Normativos" |
| Cabeçalho | 4 | "Leis Municipais", dentro de "Atos Normativos" |
| Separador | 7 | |

No primeiro nível são 9 itens: 4 grupos, 1 atalho com itens abaixo ("Atividade Legislativa",
que tem endereço próprio e 9 filhos) e 4 atalhos simples. Um atalho guarda ícone, escrito como
classe do Font Awesome, que o v8 não tem. Nenhum atalho do menu leva para fora do portal, mas a
navegação aceita endereço externo.

## Escopo

- App que recebe o código: a porta fica em `cmj.v8`, no serviço de menu; a fonte que lê a
  navegação fica em `cmj.cms` e é registrada na inicialização do app, como a de trilhas.
- Pontos de entrada planejados: nenhuma rota nova. O menu aparece em toda página do v8 com shell.
- Legado tocado: `cmj/v8/services/s_menu.py`, `s_menu_item.py`, as tags do menu e os templates
  `_templates/v8/v8/shell/menu*.html`; `_frontend/v8/src/css/temas/oficial/shell.css` (cabeçalho
  e separador dentro do grupo). Mudam as regras V8-SHELL-001, 004 e 010.
- Fica para depois: os painéis largos (`menu-paineis.md`); o mapa do site (D8); os menus da
  Transparência, do Acesso Rápido e dos Serviços (D15 a D17); a edição do menu (Fase F).

## Regras

### Porta e fonte

- CMS-MEN-001 [implementado] O v8 tem uma porta de menu para o menu principal e para o painel de
  Acesso à Informação (`acesso-informacao.md`, CMS-AIN-030). Sem fonte registrada, o menu
  principal é o de hoje, só "Início", e o painel fica vazio. O v8 não importa o `cms`.
  Evidência: `cmj/v8/services/s_menu.py::PortaDeMenu`,
  `cmj/v8/services/s_menu.py::FonteDeMenuPadrao`.
- CMS-MEN-002 [implementado] O `cms` registra na porta a fonte que entrega a navegação `menu`, pelo
  serviço de navegação, para o usuário da requisição: só os itens ativos cujo alvo ele lê, com a
  poda de grupo vazio, de cabeçalho sem item e de separador sobrando (`navegacao.md`).
  Evidência: `cmj/cms/apps.py::AppConfig.ready`,
  `cmj/cms/services/s_menu_do_site.py::FonteDoMenuDoSite.itens`.
- CMS-MEN-003 [implementado] A falha da fonte não derruba a página: o menu principal volta a ser o
  de sem fonte, e do erro fica só o nome da classe no registro de erros.
  Evidência: `cmj/v8/services/s_menu.py::PortaDeMenu._pedir`.
- CMS-MEN-004 [implementado] Os outros menus do v8, o do usuário, o da Administração e o da
  demonstração, continuam escritos no código.
  Evidência: `cmj/v8/services/s_menu.py::MenuVisivel.arvore`.

### O que o menu mostra

- CMS-MEN-010 [implementado] "Início" continua sendo o primeiro item, fixo, e leva à raiz do portal.
  Depois dele vêm os itens da navegação, na ordem dela.
  Evidência: `cmj/cms/services/s_menu_do_site.py::FonteDoMenuDoSite.itens`.
- CMS-MEN-011 [implementado] O grupo vira grupo do menu, com os itens dele dentro. O atalho sem
  itens abaixo vira link.
  Evidência: `cmj/cms/services/s_menu_do_site.py::FonteDoMenuDoSite._item`.
- CMS-MEN-012 [implementado] O atalho que tem itens abaixo vira grupo com o rótulo dele, e o
  endereço próprio dele entra como o primeiro link do grupo, com o mesmo rótulo.
  Evidência: `cmj/cms/services/s_menu_do_site.py::FonteDoMenuDoSite._item`.
- CMS-MEN-013 [implementado] Dentro de um grupo, o cabeçalho aparece como título, sem link, e o
  separador, como uma linha. Nenhum dos dois recebe foco.
  Evidência: `_templates/v8/v8/shell/menu_itens.html:3`, `_templates/v8/v8/shell/menu_itens.html:5`, `cmj/cms/services/s_menu_do_site.py::FonteDoMenuDoSite._item`.
- CMS-MEN-014 [implementado] O link para fora do portal abre em outra aba, sem dar à página aberta
  acesso à do portal.
  Evidência: `_templates/v8/v8/shell/menu_itens.html:14`.
- CMS-MEN-015 [implementado] O ícone guardado no atalho não é usado no menu do cabeçalho: os ícones
  do v8 são de uma lista própria.
  Evidência: `cmj/cms/services/s_menu_do_site.py::FonteDoMenuDoSite._item`.
- CMS-MEN-016 [implementado] O item marcado como o da página atual é aquele em que a trilha da tela
  se pendura, quando ele está no menu; o grupo dele sai aberto para a barra lateral e para a
  tela estreita. A view que informa um item ativo pelo `id` continua valendo.
  Evidência: `cmj/v8/views.py::TrilhaDaPagina.resolver`,
  `cmj/cms/services/s_menu_do_site.py::FonteDoMenuDoSite.ativo`.
- CMS-MEN-017 [implementado] A página e a seção do `cms` se penduram no item do menu geral que
  aponta o nível da trilha mais próximo da tela, ou a própria tela: uma notícia de `noticias`
  marca "Notícias". Só item ativo ancora, e a busca é uma consulta.
  Evidência: `cmj/cms/services/s_trilhas.py::AncoraPelaTrilha`,
  `cmj/cms/services/s_trilhas.py::TrilhaDaPaginaDoCms.trilha`.

### Cache

- CMS-MEN-020 [implementado] O HTML do menu principal continua em cache, e a chave ganha a parte
  que a fonte informa: a geração do conteúdo e o grupo de leitura do usuário. Mudança copiada
  pelo migrador aparece no menu na requisição seguinte.
  Evidência: `_templates/v8/v8/shell/menu.html:6`, `cmj/v8/templatetags/v8_tags.py::v8_menu_fonte`,
  `cmj/cms/services/s_menu_do_site.py::GrupoDeLeitura.chave`.
- CMS-MEN-021 [implementado] O grupo de leitura é um de três: quem lê só o público, quem lê os
  restritos, e o próprio usuário, quando ele tem regra de acesso em seção ou página.
  Evidência: `cmj/cms/services/s_menu_do_site.py::GrupoDeLeitura.de`.
- CMS-MEN-022 [implementado] Com o cache preenchido, a página gasta com o menu principal um número
  fixo e pequeno de consultas, só para montar a chave.
  Evidência: `cmj/cms/services/s_menu_do_site.py::GrupoDeLeitura.chave`.

## Requisitos de segurança

Modelagem feita em 2026-11-29 sobre o menu principal, pelos sete itens da varredura de
`docs/specs/README.md`.

- CMS-MEN-030 [implementado] O menu não protege nada, só esconde: o item cujo alvo o usuário não lê
  não aparece nem com o rótulo, e quem protege cada tela é a view dela. Item da varredura: 1.
  Evidência: `cmj/cms/services/s_navegacao.py::MontadorDeNavegacao._do_atalho`.
- CMS-MEN-031 [implementado] Usuários de grupos de leitura diferentes nunca recebem o menu um do
  outro pelo cache, e o usuário com regra de acesso tem entrada só dele. Item da varredura: 5.
  Evidência: `cmj/cms/services/s_menu_do_site.py::GrupoDeLeitura.de`.
- CMS-MEN-032 [implementado] O trecho em cache não tem nome, e-mail nem outro dado do usuário; a
  parte da chave que identifica o usuário não aparece no HTML. Item da varredura: 2.
  Evidência: `_templates/v8/v8/shell/menu.html:6`.
- CMS-MEN-033 [implementado] O endereço de cada link vem do registro do atalho, conferido na cópia:
  caminho do portal ou endereço `http` ou `https`. Rótulos e títulos saem com escape. Nenhum
  valor da requisição entra no menu. Itens da varredura: 3 e 4.
  Evidência: `_templates/v8/v8/shell/menu_itens.html:14`,
  `cmj/cms/services/s_navegacao.py::MontadorDeNavegacao._do_atalho`.
- CMS-MEN-034 [implementado] Montar o menu faz um número fixo de consultas, qualquer que seja o
  número de itens. Item da varredura: 7.
  Evidência: `cmj/cms/services/s_navegacao.py::MontadorDeNavegacao._montar`.

## Desenho

| Peça | Onde | Padrão | Papel |
| --- | --- | --- | --- |
| `PortaDeMenu` | `cmj.v8`, serviço de menu | Porta | Guarda a fonte do menu principal e nunca deixa a falha dela derrubar a página |
| `FonteDeMenuPadrao` | `cmj.v8` | Null Object | O menu de hoje: só "Início" |
| `ItemMenu` | `cmj.v8` | Value Object | Ganha o tipo (link, grupo, cabeçalho, separador) e a marca de externo |
| `FonteDoMenuDoSite` | `cmj.cms`, serviços | Adapter | Da navegação pronta para os itens do menu do v8 |
| `GrupoDeLeitura` | `cmj.cms`, serviços | Strategy | A parte da chave de cache: geração e grupo de leitura |
| `AncoraPelaTrilha` | `cmj.cms`, serviços | Query Object | O item do menu em que a tela do `cms` se pendura |

## Riscos de segurança

Nenhum encontrado nos itens 1 a 7 (2026-11-29).

## Dúvidas

- D1. Conteúdo do menu principal, que é a D1 de `menu-paineis.md`. Opções: (a) a navegação
  `menu` do `cms`, como está hoje no portal, com "Início" na frente; os cabeçalhos de dentro dos
  grupos serão as seções dos painéis, quando eles vierem; (b) um menu novo, redesenhado para o
  v8, a definir. Recomendação: (a). Decisão (2026-11-29): (a).
- D2. Atalho com itens abaixo (CMS-MEN-012). É um caso: "Atividade Legislativa". Opções: (a)
  vira grupo, com o endereço próprio como primeiro link; (b) vira grupo e perde o endereço
  próprio. Recomendação: (a). Decisão (2026-11-29): (a).
- D3. Item da página atual (CMS-MEN-016). Opções: (a) o item em que a trilha da tela se pendura,
  sem mexer nas views; (b) nenhum item marcado por enquanto. Recomendação: (a).
  Decisão (2026-11-29): (a).
- D4. Ícones (CMS-MEN-015). Opções: (a) o menu do cabeçalho não usa o ícone do atalho; (b)
  criar uma tabela de equivalência do Font Awesome para os ícones do v8. Recomendação: (a).
  Decisão (2026-11-29): (a).
- D5. "Início" (CMS-MEN-010). Opções: (a) continua como primeiro item fixo; (b) sai, e só a
  marca leva à página inicial. Recomendação: (a). Decisão (2026-11-29): (a).

## Fora do escopo

- Painéis largos com animação.
- O ajuste do cabeçalho com dez itens em larguras intermediárias: fica para um trabalho só de
  frontend, com o v8 mais maduro (decisão do responsável, 2026-11-29).
- Edição do menu pelo `cms`.
- Menus da Transparência, do Acesso Rápido e dos Serviços, e o mapa do site.
