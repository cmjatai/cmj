# CMS: painel de Acesso à Informação

Status: implementado; aprovado pelo responsável em 2026-12-04
Última verificação: 2026-12-12 (branch `v8-capa-recorte`, sobre o commit `901eb9425`)
Código principal: `cmj/cms/services/s_acesso_informacao.py`, `cmj/cms/migrador/navegacao.py`,
`cmj/v8/services/s_menu.py`, `_templates/v8/v8/shell/acesso_informacao.html`,
`_frontend/v8/src/core/shell.js`, `_frontend/v8/src/css/temas/oficial/shell.css`
Testes: `cmj/cms/tests/test_acesso_informacao.py`, `_frontend/v8/tests/core/shell.spec.js`
Quando ler: Antes de mexer no painel de Acesso à Informação do shell do v8 ou na navegação dele.

Esta é a mini-spec da parte D16 do `roteiro.md`. No portal atual, o cabeçalho de toda página tem,
ao lado da busca, o botão "Acesso à Informação", que abre um painel com os atalhos da
Transparência em colunas. Ao lado do botão ficam o link do Radar da Transparência Pública e o
selo do Programa Nacional de Transparência Pública (PNTP). O conteúdo do painel sai de uma
marcação própria das classes do CMS atual, a de Acesso à Informação, com o número da coluna
(`dados.md`, SIGAD-DAD-047). Esta parte põe o painel no shell do v8, em toda tela com shell. O
conteúdo vem do `cms` pela porta de menu que o menu do site já usa (`menu-do-site.md`).

O levantamento do painel de hoje está na spec de legado da Transparência do sigad (`pntp.md`),
que fica fora do `master` com as outras specs de legado que têm risco anotado. As regras gerais
estão em `modelo.md`, CMS-MOD-060 a 068, e em `navegacao.md`. A tela da Transparência é da D15,
e o Acesso Rápido, da D17: esta parte não as toca. Os números vêm de medição feita em 2026-12-04
no banco de desenvolvimento, com a sessão em somente leitura, e da página inicial do portal
local, aberta como anônimo. As oito dúvidas foram decididas pelo responsável em 2026-12-04,
todas na recomendação.

## O que os dados mostram

O portal atual monta o painel assim:
- parte da classe raiz marcada para o Acesso à Informação que tem o menor código;
- as filhas marcadas dela são as categorias, distribuídas em colunas pelo algarismo das unidades
  do número de coluna;
- as filhas marcadas de cada categoria são os itens, e as filhas marcadas de cada item, os
  subitens.

A árvore vem só da relação de pai e filha. As relações entre classes e a marca PNTP, que montam
a Transparência, não contam.

| O que | Quanto |
| --- | --- |
| Classes marcadas para o Acesso à Informação | 110 |
| Raízes marcadas | 1, `transparencia` |
| Categorias | 15, em 4 colunas de 4, 4, 4 e 3 |
| Itens | 89, 2 deles não públicos: o anônimo vê 87 |
| Subitens | nenhum |
| Classes marcadas cujo pai não é marcado, que não aparecem | 5: 4 sob `transparencia/inicio`, que não é pública, e 1 sob `servicos/servidores` |
| Categorias e itens com descrição | nenhum |
| Itens que levam a classe de redirecionamento | 88 de 89 |

A navegação `transparencia` do `cms` já guarda a coluna das categorias (`navegacao.md`,
CMS-NAV-033) e tem as mesmas 15 categorias, nas mesmas colunas e na mesma ordem. Abaixo delas,
porém, ela segue a árvore PNTP. Para o anônimo, o resultado difere do painel em 8 itens:

| Categoria | Só no painel de hoje | Só na navegação `transparencia` |
| --- | --- | --- |
| Informações Institucionais | | Documentos Administrativos |
| Atos Normativos | Pesquisa de Atos Normativos | |
| Recursos Humanos | Programa de Estágios | |
| SIC | SIC - Serviço de Informação ao Cidadão | |
| Atos Legislativos | Atividade Legislativa | Leis Ordinárias, Decretos Legislativos e Resoluções, no topo da lista |

Três dos quatro itens que só o painel tem são do ramo de serviços, que a Transparência filtra. O
quarto, "Programa de Estágios", não é PNTP: é uma seção, sem atalho no `cms` hoje. Das 110
classes marcadas, 104 já têm atalho. As 6 sem atalho são "Programa de Estágios", um item não
público e as 4 de `transparencia/inicio`.

O link do Radar da Transparência Pública, para `https://radardatransparencia.atricon.org.br`,
está escrito no template. O selo é uma imagem do frontend do v2018, trocada a cada ano. Nenhum
dos dois vem do banco.

O painel de hoje fica em cache por 7 dias, numa chave sem usuário. Quem tem permissão de editar
classes vê nele os itens não públicos, em vermelho, e os links de edição.

No v8, o shell já tem a faixa da marca, a topbar com o menu principal vindo do `cms` e a área do
usuário. Montar todas as navegações para o anônimo custa 4 consultas. `/v8/` abre com o shell
também sem o cookie da troca de portal, e o menu do `cms` aparece nele.

## Escopo

- App que recebe o código:
  - o painel no shell fica em `cmj.v8`, no serviço de menu, na tag e nos templates do shell, sem
    o v8 conhecer o `cms`;
  - a fonte do conteúdo fica nos serviços de `cmj.cms` e chega ao v8 pela porta de menu que o
    `cms` já registra;
  - com a D1 na opção recomendada, a cópia da navegação nova fica no pacote do migrador, e a
    conferência dela, no pacote de conferência.
- Pontos de entrada planejados:
  - nenhuma rota nova: o painel aparece em toda página do v8 com shell;
  - o command e a task do migrador passam a copiar a navegação do painel;
  - as rotas geradas dos registros de navegação já existem e não mudam.
- Legado tocado. O sigad e o v2018 são só lidos.
  - No v8:
    - `cmj/v8/services/s_menu.py` (porta e fonte padrão), `s_menu_item.py` e
      `cmj/v8/templatetags/v8_tags.py`;
    - `_templates/v8/v8/layouts/_shell.html` (block `faixa`) e uma parcial nova em
      `_templates/v8/v8/shell/`;
    - `_frontend/v8/src/core/shell.js`, `_frontend/v8/src/css/temas/oficial/shell.css` e as
      imagens do selo e das marcas em `_frontend/v8/src/assets/imgs/acesso/` (D6).
  - No `cms`: `s_menu_do_site.py`, um serviço novo, `migrador/navegacao.py`,
    `conferencia/navegacao.py` e `s_mapa.py`.
- Specs que mudam:
  - `docs/specs/v8/shell.md`: V8-SHELL-001, 025, 035 e 060;
  - `docs/specs/v8/templates.md`: V8-TPL-021;
  - `menu-do-site.md`: CMS-MEN-001;
  - `navegacao.md`: CMS-NAV-002, 033 e 060;
  - `mapa-do-site.md`: CMS-MAP-004;
  - `modelo.md`: a tabela de correspondência.
- Fica para depois: a tela da Transparência (D15), o Acesso Rápido e os Serviços (D17), a busca do
  cabeçalho e a edição das navegações (F3).

## Regras

### Fonte do painel

- CMS-AIN-001 [implementado] O painel é a navegação `acesso-a-informacao`, de título "Acesso à
  Informação", copiada das classes marcadas para o Acesso à Informação, com a mesma árvore que o
  portal atual mostra (D1). Ela não tem atalho de raiz. Evidência:
  `cmj/cms/migrador/navegacao.py::ArvoreDoAcessoAInformacao`,
  `cmj/cms/migrador/navegacao.py::ArvoreDoAcessoAInformacao.raiz_id`.
- CMS-AIN-002 [implementado] As categorias são os itens de primeiro nível da navegação; os itens, os
  de segundo; e os subitens, os de terceiro. Só a categoria tem número de coluna (`modelo.md`,
  CMS-MOD-065). Evidência: `cmj/cms/migrador/navegacao.py::ArvoreDoAcessoAInformacao.sob`,
  `cmj/cms/migrador/navegacao.py::ArvoreDoAcessoAInformacao.coluna`.
- CMS-AIN-003 [implementado] A navegação `transparencia` deixa de guardar o número de coluna, que só
  existe na navegação do painel (muda `navegacao.md`, CMS-NAV-033). Evidência:
  `cmj/cms/migrador/navegacao.py::ArvorePntp.coluna`.
- CMS-AIN-004 [implementado] A navegação do painel não entra no mapa do site, para não acrescentar a
  ele um bloco que repete a Transparência (muda `mapa-do-site.md`, CMS-MAP-004).
  Evidência: `cmj/cms/services/s_mapa.py::MontadorDoMapa`.

### Cópia

- CMS-AIN-010 [implementado] A raiz é a classe raiz marcada para o Acesso à Informação que tem o
  menor código. As categorias são as filhas marcadas dela; os itens, as filhas marcadas de cada
  categoria; e os subitens, as filhas marcadas de cada item. Relações entre classes e a marca
  PNTP não contam. Evidência: `cmj/cms/migrador/navegacao.py::ArvoreDoAcessoAInformacao`.
- CMS-AIN-011 [implementado] Entre as categorias, a ordem é a do número de coluna, como está gravado,
  e, no empate, a do código da classe; nos outros níveis, a do código. A categoria sem número de
  coluna, gravada com zero, fica na coluna 1, antes das outras dela, como hoje.
  Evidência: `cmj/cms/migrador/navegacao.py::ArvoreDoAcessoAInformacao.__init__`.
- CMS-AIN-012 [implementado] Cada classe vira um item de atalho, com o atalho da classe, o mesmo das
  outras navegações (`navegacao.md`, CMS-NAV-010 a 016): a seção, o destino do redirecionamento
  ou, sem alvo válido, nenhum, com a divergência. Evidência:
  `cmj/cms/migrador/navegacao.py::TransformadorDeNavegacoes.arvores`.
- CMS-AIN-013 [implementado] A classe marcada que não é pública vira item inativo (`navegacao.md`,
  CMS-NAV-032). Evidência: `cmj/cms/migrador/navegacao.py::TransformadorDeNavegacoes.arvores`.
- CMS-AIN-014 [implementado] Não vira item e sai como divergência, como no menu geral (CMS-NAV-023) e
  conforme a D7:
  - a classe marcada cujo pai, abaixo da raiz, não é marcado (hoje são 5);
  - a classe marcada mais funda que o terceiro nível (hoje nenhuma).

  Evidência: `cmj/cms/migrador/navegacao.py::ArvoreDoAcessoAInformacao.sob`,
  `cmj/cms/migrador/navegacao.py::TransformadorDeNavegacoes._fora_da_arvore`.
- CMS-AIN-015 [implementado] A navegação é copiada com as outras, na segunda passada, e segue as
  regras de cópia delas (`navegacao.md`, CMS-NAV-040 a 044):
  - é achada pela origem;
  - não grava nada quando nada mudou;
  - o que sumiu é apagado.

  Evidência: `cmj/cms/migrador/navegacao.py::TransformadorDeNavegacoes.arvores`,
  `cmj/cms/migrador/gravacao.py::GravadorDoDestino`.

### Painel

- CMS-AIN-020 [implementado] O painel de um usuário é a navegação do painel pronta para ele, com uma
  regra só em todos os níveis: só os itens ativos, com os de cima ativos, cujo alvo ele lê
  (`navegacao.md`, CMS-NAV-050). Vale também para o superusuário: o painel não mostra item
  inativo nem link de edição (D4). Evidência:
  `cmj/cms/services/s_acesso_informacao.py::PainelDoAcessoAInformacao.montar`,
  `cmj/cms/services/s_acesso_informacao.py::PainelDoAcessoAInformacao._itens`.
- CMS-AIN-021 [implementado] A categoria que fica sem item para o usuário não aparece, e a coluna sem
  categoria também não. Evidência:
  `cmj/cms/services/s_acesso_informacao.py::PainelDoAcessoAInformacao.montar`,
  `cmj/cms/services/s_acesso_informacao.py::DistribuicaoEmColunas.colunas`.
- CMS-AIN-022 [implementado] A coluna da categoria é o algarismo das unidades do número de coluna,
  de 1 a 9; o zero vale como coluna 10, a última (`dados.md`, SIGAD-DAD-047). As colunas vazias
  não ocupam lugar, e as demais ficam na ordem do número delas. Dentro da coluna, as categorias
  seguem a ordem da navegação. Evidência:
  `cmj/cms/services/s_acesso_informacao.py::DistribuicaoEmColunas`,
  `cmj/cms/services/s_acesso_informacao.py::DistribuicaoEmColunas.coluna`.
- CMS-AIN-023 [implementado] O título da categoria é texto, sem link, como hoje (D8). O item e o
  subitem são links para o alvo do atalho, com o rótulo dele, e o subitem fica abaixo do item.
  Evidência: `_templates/v8/v8/shell/acesso_informacao.html:16`, `_templates/v8/v8/shell/acesso_informacao_itens.html:3`.
- CMS-AIN-024 [implementado] A descrição do atalho, quando existe, sai abaixo do rótulo como texto
  puro, sem marcação. O ícone e o código de transparência do atalho não são mostrados, como hoje.
  Evidência: `cmj/cms/services/s_acesso_informacao.py::PainelDoAcessoAInformacao._itens`,
  `_templates/v8/v8/shell/acesso_informacao_itens.html:3`.
- CMS-AIN-025 [implementado] O link para fora do portal abre em outra aba, sem dar à página aberta
  acesso à do portal, como no menu (`menu-do-site.md`, CMS-MEN-014). Evidência: `_templates/v8/v8/shell/acesso_informacao_itens.html:3`.

### No shell do v8

- CMS-AIN-030 [implementado] A porta de menu do v8 entrega também o painel: a fonte registrada o
  monta, e a fonte padrão, sem o `cms`, entrega o painel vazio. O v8 continua sem importar o
  `cms` (muda CMS-MEN-001 e V8-SHELL-001). Evidência: `cmj/v8/services/s_menu.py::PainelDeAcesso`, `cmj/v8/services/s_menu.py::FonteDeMenuPadrao.painel`, `cmj/v8/services/s_menu.py::PortaDeMenu.painel`, `cmj/cms/services/s_menu_do_site.py::FonteDoMenuDoSite.painel`.
- CMS-AIN-031 [implementado] A falha da fonte ao montar o painel não derruba a página. O painel fica
  vazio, e do erro fica só o nome da classe no registro de erros, como no menu (CMS-MEN-003).
  Evidência: `cmj/v8/services/s_menu.py::PortaDeMenu.painel`.
- CMS-AIN-032 [implementado] Nos três layouts com shell, o painel fica na faixa da marca, à direita,
  com o botão "Acesso à Informação" e o selo (D2; muda V8-SHELL-060 e V8-TPL-021). O `minimal` não o tem, e o portal atual continua com o painel dele.
  Evidência: `_templates/v8/v8/layouts/_shell.html:48`, `_templates/v8/v8/shell/acesso_informacao.html:8`.
- CMS-AIN-033 [implementado] Com o painel vazio, não aparece nenhum dos dois: nem o botão, nem o selo. Evidência: `_templates/v8/v8/shell/acesso_informacao.html:6`.
- CMS-AIN-034 [implementado] O painel aparece em toda página do v8 com shell, com ou sem o cookie da
  troca de portal, como o menu principal: dentro de `/v8/` e nas telas que o cookie liga.
  Evidência: `_templates/v8/v8/layouts/_shell.html:48`.
- CMS-AIN-035 [implementado] O link do Radar da Transparência Pública fica no rodapé, à direita da
  assinatura (D9), fixo no template, e abre em outra aba (D5). A marca dele só existe para papel
  branco: vai numa plaquinha branca, nos dois modos.
  O selo e as marcas do SIC e do Radar são imagens do v8, que o CSS do tema põe no lugar: assim
  elas aparecem também no ambiente de desenvolvimento. O link do Radar e o selo têm nome para o
  leitor de tela, e o do selo diz o que ele é; a marca do SIC, ao lado do texto do botão, é
  decorativa (D6). Evidência: `_templates/v8/v8/layouts/_shell.html:147`, `_templates/v8/v8/shell/acesso_informacao_marcas.html:2`, `_frontend/v8/src/css/temas/oficial/shell.css:1650`.

### Abrir e fechar

- CMS-AIN-040 [implementado] O painel é HTML do Django, sem Vue (D3):
  - é um `<details>`, cujo resumo é o botão, e abre sem JavaScript;
  - todos os links estão na página, para quem não tem JavaScript e para a busca.

  Evidência: `_templates/v8/v8/shell/acesso_informacao.html:8`.
- CMS-AIN-041 [implementado] Com JavaScript, o painel fecha como os grupos do menu do cabeçalho e o
  menu do usuário (muda V8-SHELL-025 e 035):
  - ao clicar fora dele;
  - ao abrir um grupo do menu ou o menu do usuário;
  - com ESC, que devolve o foco ao botão.

  Abrir o painel fecha os grupos abertos. A página sempre chega com o painel fechado.
  Evidência: `_frontend/v8/src/core/shell.js:26`.
- CMS-AIN-042 [implementado] Em tela larga, o painel aberto cobre a página logo abaixo da faixa, na
  largura do conteúdo, com as colunas lado a lado. Em tela estreita, as colunas ficam uma abaixo
  da outra, e o selo passa para dentro do painel. Evidência: `_frontend/v8/src/css/temas/oficial/shell.css:590`, `_frontend/v8/src/css/temas/oficial/shell.css:670`.
- CMS-AIN-043 [implementado] O conteúdo do painel é um `nav` com o rótulo "Acesso à Informação". O
  título de cada categoria rotula a lista dos itens dela e não entra na hierarquia de títulos da
  página. Cores, sombras, camadas e movimento vêm dos tokens do tema que já existem.
  Evidência: `_templates/v8/v8/shell/acesso_informacao.html:10`, `_templates/v8/v8/shell/acesso_informacao.html:16`.

### Cache e custo

- CMS-AIN-050 [implementado] O HTML do painel fica em cache, numa entrada própria. A chave é formada
  pela versão do menu e pela parte que a fonte informa: a geração do conteúdo e o grupo de
  leitura do usuário (`menu-do-site.md`, CMS-MEN-020 e 021). Mudança copiada pelo migrador
  aparece no painel na requisição seguinte. Evidência: `_templates/v8/v8/shell/acesso_informacao.html:4`, `cmj/v8/templatetags/v8_tags.py::v8_menu_fonte`.
- CMS-AIN-051 [implementado] Com o cache preenchido, o painel não faz consulta: a parte da chave é
  calculada uma vez por requisição e serve ao menu e ao painel. Evidência:
  `cmj/v8/templatetags/v8_tags.py::_CHAVE_DA_FONTE`.
- CMS-AIN-052 [implementado] Sem cache, montar o painel custa um número fixo de consultas, que não
  cresce com o número de itens. Evidência:
  `cmj/cms/services/s_acesso_informacao.py::PainelDoAcessoAInformacao.montar`.

### Conferência

- CMS-AIN-060 [implementado] O command `cms_conferir`, na camada `navegacao`, compara, para anônimo,
  a navegação do painel com a árvore que o portal atual monta para o painel (muda `navegacao.md`,
  CMS-NAV-060). Compara as categorias, as colunas, a ordem, os níveis, os rótulos e o endereço de
  cada item; o endereço de uma classe de redirecionamento é igualado ao destino dela.
  Evidência: `cmj/cms/conferencia/navegacao.py::ArvoresDoPortalAtual._acesso`,
  `cmj/cms/conferencia/navegacao.py::ConferidorDeNavegacao._nivel`.

## Requisitos de segurança

Modelagem feita em 2026-12-04 sobre o painel no shell, a fonte do `cms` e a cópia, pelos sete
itens da varredura de `docs/specs/README.md`.

- CMS-AIN-070 [implementado] O painel não protege nada, só esconde. O item cujo alvo o usuário não lê
  não aparece em nenhum nível, nem o rótulo nem o endereço. Quem protege cada tela é a view dela.
  Item da varredura: 1. Evidência:
  `cmj/cms/services/s_acesso_informacao.py::PainelDoAcessoAInformacao.montar`.
- CMS-AIN-071 [implementado] O conteúdo do painel não depende de permissão: não há item marcado para
  operador nem link de edição. Assim, nada que só um perfil vê entra numa entrada de cache que
  outro recebe. Item da varredura: 5. Evidência: `_templates/v8/v8/shell/acesso_informacao.html:4`.
- CMS-AIN-072 [implementado] Isolamento no cache. Itens da varredura: 2 e 5. Evidência: `_templates/v8/v8/shell/acesso_informacao.html:4`, `cmj/cms/services/s_menu_do_site.py::GrupoDeLeitura`.
  - Usuários de grupos de leitura diferentes nunca recebem o painel um do outro, e o usuário com
    regra de acesso tem entrada só dele.
  - O trecho em cache não tem nome, e-mail, token nem outro dado do usuário.
  - A parte da chave que identifica o usuário não aparece no HTML.
- CMS-AIN-073 [implementado] Itens da varredura: 3 e 4. Evidência: `_templates/v8/v8/shell/acesso_informacao_itens.html:3`, `_templates/v8/v8/shell/acesso_informacao.html:16`.
  - O endereço de cada link vem do registro do atalho, conferido na cópia: caminho do portal ou
    endereço `http` ou `https` (`navegacao.md`, CMS-NAV-073).
  - Rótulo, descrição e título saem com escape, e nenhum template do painel usa `|safe`
    (V8-TPL-063).
  - Nenhum valor da requisição entra no painel.
- CMS-AIN-074 [implementado] A navegação do painel segue a regra das outras na API: nenhum dos
  registros é público, e o item só sai para quem o lê (`navegacao.md`, CMS-NAV-052 e 072).
  Item da varredura: 2. Evidência: `cmj/api/views_cms.py:11`.
- CMS-AIN-075 [implementado] O endereço do Radar e as imagens são fixos no código do v8. Nada no painel
  vem de configuração nem de arquivo apontado por valor de fora. Itens da varredura: 3 e 6.
  Evidência: `_templates/v8/v8/layouts/_shell.html:147`, `_templates/v8/v8/shell/acesso_informacao_marcas.html:2`.
- CMS-AIN-076 [implementado] Abrir e fechar o painel não faz requisição ao servidor, e montá-lo custa
  um número fixo de consultas (CMS-AIN-052). Item da varredura: 7. Evidência: `_templates/v8/v8/shell/acesso_informacao.html:8`, `cmj/cms/services/s_acesso_informacao.py::PainelDoAcessoAInformacao.montar`.

## Desenho

| Peça | Onde | Padrão | Papel |
| --- | --- | --- | --- |
| `PainelDeAcesso` | `cmj.v8`, serviço de menu | Value Object | O título e as colunas, cada uma com as categorias e os itens, como `ItemMenu` |
| `ItemMenu` | `cmj.v8` | Value Object | Ganha a descrição, em texto puro |
| `PortaDeMenu` | `cmj.v8` | Porta | Ganha o pedido do painel, com a mesma proteção contra a falha da fonte |
| `FonteDeMenuPadrao` | `cmj.v8` | Null Object | Sem o `cms`, o painel vazio |
| Tag do painel e parcial `v8/shell/acesso_informacao.html` | `cmj.v8` e templates | | O HTML do painel, em cache, no block `faixa` |
| Fechamento do painel | `shell.js` | | Entra no mesmo fechamento dos grupos do cabeçalho |
| `PainelDoAcessoAInformacao` | `cmj.cms`, serviços | Adapter | Da navegação pronta para o painel do v8 |
| `DistribuicaoEmColunas` | `cmj.cms`, serviços | Strategy | A coluna pelo algarismo das unidades e a ordem das colunas |
| `FonteDoMenuDoSite` | `cmj.cms`, serviços | Adapter | Entrega o painel à porta, com a parte da chave de cache do menu |
| `ArvoreDoAcessoAInformacao` | migrador | Strategy | Como a navegação do painel é lida das marcas do sigad, ao lado de `ArvoreDoMenu` e `ArvorePntp` |
| Árvore do painel em `ArvoresDoPortalAtual` | conferência | Repository | O painel de hoje, lido como o filtro de template do portal atual o lê |
| `MontadorDoMapa` | serviços | Builder | Deixa a navegação do painel fora do mapa |

## Diferenças esperadas na conferência

- O link de cada item leva direto ao destino, e não ao endereço da classe, que hoje redireciona
  para ele. São 86 dos 87 itens do anônimo.
- O link para fora do portal abre em outra aba (CMS-AIN-025); hoje abre na mesma.
- Quem edita classes não vê os 2 itens não públicos em vermelho nem os links de edição
  (CMS-AIN-020).
- A aparência é a do v8.
- Com a D1 na opção (b), há também os 8 itens da segunda tabela de "O que os dados mostram" e a
  nova ordem de "Atos Legislativos".

## Riscos de segurança

Nenhum: a parte só lê o legado (2026-12-04).

## Dúvidas

- D1. **De onde vem o painel** (CMS-AIN-001 a 004 e 010 a 015). A divisão das partes previa o
  painel montado da navegação `transparencia`, com a coluna das categorias que ela já guarda
  (CMS-NAV-033). A medição mostra que, abaixo das categorias, o painel de hoje segue outra árvore
  e difere dessa navegação em 8 itens. Opções:
  - (a) uma navegação própria, `acesso-a-informacao`, copiada das marcas de Acesso à Informação,
    igual ao painel de hoje. Os itens apontam os mesmos atalhos das outras navegações, e só
    "Programa de Estágios" ganha atalho. Pede um trecho novo no migrador e na conferência, sem
    migration.
  - (b) a navegação `transparencia`, sem cópia nova. Saem do painel "SIC - Serviço de Informação
    ao Cidadão", "Pesquisa de Atos Normativos", "Atividade Legislativa" e "Programa de Estágios".
    Entram "Documentos Administrativos" e três atos normativos, que passam a abrir a lista de
    "Atos Legislativos". As regras de cópia (CMS-AIN-010 a 015) saem, CMS-AIN-001 a 004 passam a
    falar da navegação `transparencia`, e a conferência espera as 8 diferenças.

  Recomendação: (a): o painel continua igual, e a categoria SIC não perde o link do próprio
  serviço de informação ao cidadão, que é o centro do Acesso à Informação. Decisão (2026-12-04): (a).
- D2. **Onde fica o botão** (CMS-AIN-032). Hoje ele fica no cabeçalho, à direita, ao lado da busca,
  e o cabeçalho rola com a página. Opções:
  - (a) na faixa da marca, à direita, com o Radar e o selo. Ali há espaço, e o lugar corresponde
    ao de hoje; o botão sai de vista com a faixa quando a página rola, como hoje.
  - (b) na topbar, antes do botão de modo. Fica sempre à vista, mas na barra que já tem o problema
    de sobreposição do menu.
  - (c) como último item do menu principal.

  Recomendação: (a). Decisão (2026-12-04): (a).
- D3. **Como o painel abre** (CMS-AIN-040). Opções:
  - (a) `<details>` do HTML do Django, como os grupos do menu e o menu do usuário, fechado pelo
    `shell.js`. Não usa Vue, funciona sem JavaScript, e os links ficam no HTML.
  - (b) uma ilha com o `Popover` do design system.

  Recomendação: (a): é o mínimo de Vue numa área pública, e o shell já faz assim. Decisão (2026-12-04): (a).
- D4. **Item que o usuário não lê e marcações para operador** (CMS-AIN-020 e 071). Hoje o painel
  confere a visibilidade só no segundo nível. Quem edita classes vê os não públicos em vermelho e
  os links de edição, num cache sem o usuário na chave. Opções:
  - (a) uma regra só, para todos os níveis e todos os perfis: só o que o usuário lê. Nada de
    vermelho nem de link de edição, que ficam para as telas de operador (F3).
  - (b) o superusuário vê também os inativos, marcados, com o painel dele fora do cache.

  Recomendação: (a). Decisão (2026-12-04): (a).
- D5. **O link do Radar** (CMS-AIN-035). Opções:
  - (a) fixo no template do painel, como as redes sociais do rodapé do v8;
  - (b) um atalho do `cms`, editável quando houver a tela de navegações (F3).

  Recomendação: (a): é um link só, que não muda, e não tem registro no sigad para copiar. Decisão (2026-12-04): (a).
- D6. **O selo e as marcas** (CMS-AIN-035). Hoje o botão tem a marca do SIC, o link tem a marca do
  Radar, e o selo é a imagem "diamante 2026" do PNTP. Opções:
  - (a) as três imagens passam ao frontend do v8, com texto alternativo. O selo continua trocado
    por código a cada ano, como hoje, e a troca pede rebuild do v8.
  - (b) só texto, sem as imagens.

  Recomendação: (a): é a cara do portal de hoje, e o selo mostra o reconhecimento na avaliação. Decisão (2026-12-04): (a).
- D7. **Classes marcadas fora da árvore** (CMS-AIN-014). São 5 com o pai sem a marca, e hoje não
  aparecem. Vale só com a D1 em (a). Opções:
  - (a) não viram item e saem como divergência, como no menu geral (CMS-NAV-023);
  - (b) viram item inativo na raiz.

  Recomendação: (a). Decisão (2026-12-04): (a).
- D8. **O título da categoria** (CMS-AIN-023). Opções:
  - (a) texto sem link, como hoje;
  - (b) link para a seção da categoria, que abre a tela da Transparência da D15.

  Recomendação: (a): o painel é a lista dos atalhos, e a seção da categoria só tem tela no v8
  depois da D15. Decisão (2026-12-04): (a).
- D9. **O lugar do Radar** (CMS-AIN-035). Ele ficava na faixa da marca, entre o botão e o selo (D2).
  Decisão do responsável (2026-12-11), ao ver o topo novo: sai do topo e vai para o rodapé, à direita
  da assinatura do portal, em toda largura de tela. O selo continua na faixa.

## Fora do escopo

- A tela da Transparência e a das categorias dela (D15).
- O Acesso Rápido e os Serviços (D17).
- A busca do cabeçalho, que hoje fica ao lado do botão.
- A edição das navegações e do painel (F3).
- O ajuste do cabeçalho com dez itens em larguras intermediárias, que fica para um trabalho só de
  frontend (decisão do responsável, 2026-11-29).
- Os painéis largos do menu principal (`docs/specs/v8/menu-paineis.md`).
