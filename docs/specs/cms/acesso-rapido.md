# CMS: Acesso Rápido

Status: implementado; aprovado pelo responsável em 2026-12-04
Última verificação: 2026-12-12 (branch `v8-capa-recorte`, sobre o commit `ce3d9e504`)
Código principal: `cmj/cms/services/s_acesso_rapido.py`,
`_templates/v8/v8/partials/cms/acesso_rapido.html`, `_frontend/v8/src/modules/cms/ilhas/AcessoRapido.vue`,
`cmj/cms/conferencia/acesso_rapido.py`
Testes: `cmj/cms/tests/test_acesso_rapido.py`, `_frontend/v8/tests/cms/acesso-rapido.spec.js`
Quando ler: Antes de mexer no bloco de Acesso Rápido, na página dele ou nas abas na capa.

Esta é a mini-spec da parte D17 do `roteiro.md`. No portal atual, o Acesso Rápido é um bloco da
capa, "Acesso Rápido aos Serviços CMJ". O bloco tem três abas, e cada aba tem cartões com ícone e
rótulo (seção do Acesso Rápido da capa em `sigad/pntp.md`, no branch `sigad-riscos`). O `cms` já copia a
navegação `acesso-rapido` desde a C6 (`navegacao.md`). Nesta parte, o bloco passa a ser montado a
partir dela, aparece numa tela do v8 antes de a capa existir (D1) e fica pronto para a capa
registrá-lo quando a E1 vier. A tela das seções de Transparência, que inclui as páginas de
Serviços e de Acesso Rápido, é da D15. O painel de Acesso à Informação é da D16. As oito
dúvidas foram decididas pelo responsável em 2026-12-04, todas na recomendação; a D1 junto com
a D1 da D15 (`transparencia.md`), que ficou em (c).

As regras gerais estão em outras specs:

- a leitura da navegação: `navegacao.md`, CMS-NAV-030 a 035, 050 a 053, 070 e 075, e
  `servicos.md`, CMS-SRV-038;
- o uso do Vue nas telas públicas: `roteiro.md`, CMS-ROT-013 a 017;
- o contrato de bloco da capa: `capa-destaques.md`, CMS-CAP-034, e a peça `BlocoDaCapa` do
  desenho dela.

As regras abaixo seguem a opção recomendada de cada dúvida. A regra que depende de uma dúvida
cita o número dela.

Os números foram medidos em 2026-12-04, no banco de desenvolvimento, com a sessão em somente
leitura. As páginas do portal atual foram abertas como anônimo.

## O que os dados mostram

A navegação `acesso-rapido` tem 52 itens: 3 grupos no primeiro nível e 49 itens abaixo deles.
Nenhum item está num nível mais fundo. Um item está inativo. O atalho de raiz leva à seção
`/acesso-rapido`.

| Grupo | Itens abaixo | Cartões para anônimo | Cartões com ícone |
| --- | --- | --- | --- |
| Cidadãos | 25 | 24 | |
| Proposições | 16 | 16 | |
| Servidores | 8 | 8 | |
| Total | 49 | 48 | 36 |

A capa do portal atual mostra exatamente esses grupos e cartões, na mesma ordem:

- **Abas e títulos.** São três abas, sem ícone. O título do bloco é um texto fixo do template.
- **Destino dos cartões.** O link de cada cartão é o endereço da classe, que redireciona. No
  `cms`, o atalho aponta o destino direto: 7 alvos são seções, 24 são caminhos do portal e 21 são
  endereços externos. Os externos vão ao portal de acesso à informação, ao webmail, ao protocolo
  e aos sistemas administrativos.
- **Ícones.** Dos 48 cartões, 36 têm ícone. O ícone é guardado como classe do Font Awesome: são
  28 nomes distintos, em três estilos (`fa-solid`, `fas`, `fa-brands`). O sprite do v8 tem 28
  símbolos próprios, com nomes em português, e não usa o Font Awesome. Somando todos os atalhos
  do `cms`, são 50 com ícone e 39 nomes distintos.
- **Atalhos repetidos.** Cinco atalhos aparecem em dois grupos e saem como cartão nos dois:
  "Atividade Legislativa", "Legislação Municipal", "Emendas Impositivas", "Pautas das Sessões" e
  "Transmissão das Sessões".
- **Subtítulo e descrição.** Treze cartões têm subtítulo e nenhum tem descrição. A capa não
  mostra nenhum dos dois.
- **Classes fora do PNTP.** Três das relações entre classes apontam classe fora do PNTP:
  - "Credenciamento de Imprensa" não é pública. Vira item inativo e não aparece, como hoje.
  - "Acessibilidade" e "Acesso Administrativo ao Portal de Transparência" são públicas e
    aparecem, como hoje.

  O levantamento de legado fala em 4 referências (`sigad/dados.md`, D5). Contadas relação por
  relação, são 3.
- **Custo.** Para montar o bloco, a capa atual faz 157 consultas à árvore. Por isso ela guarda o
  bloco em cache por 7 dias, exceto para quem pode alterar documento. O montador de navegação do
  `cms` entrega a mesma navegação a um anônimo em 4 consultas.
- **Ações de operador.** O superusuário vê, em cada aba e em cada cartão, o link para a
  administração da classe no sigad.

A página `/acesso-rapido` do portal atual responde, mas o painel dela sai só com a raiz, sem
nenhum item (`sigad/pntp.md`, no branch `sigad-riscos`). A de `/servicos` tem 15 itens. No `cms`, as duas são seções com a
apresentação de Transparência, cuja tela é da D15.

Fora da capa e das páginas de seção, as duas navegações aparecem em poucos lugares:

- O mapa do site do v8 já as mostra (D8, `mapa-do-site.md`).
- Os Serviços também aparecem como um item do menu geral, que leva a `/servicos` (D7).
- A barra lateral do v2018 tem uma lista chamada "Acesso Rápido" com 4 links para `/doc`, mas
  ela é escrita no template e não vem da navegação (`_templates/v2018/base_sidebar.html:71`).

Nenhum outro template ou serviço lê essas navegações.

## Escopo

- **App que recebe o código:** `cmj.cms`. Cada peça fica num lugar:

  | Peça | Onde |
  | --- | --- |
  | Montagem do bloco | `services/s_acesso_rapido.py` |
  | Parcial do bloco | `_templates/v8/v8/partials/cms/acesso_rapido.html` |
  | Ilha das abas | `_frontend/v8/src/modules/cms/ilhas/`, registrada em `_frontend/v8/src/core/ilhas.js` |
  | Estilo do bloco | `_frontend/v8/src/css/temas/oficial/acesso-rapido.css`, só com tokens |
  | Camada da conferência | `conferencia/acesso_rapido.py` |

- **Pontos de entrada planejados:** nenhum endereço novo. O bloco entra na tela da seção raiz da
  navegação, que é da D15 (D1), e, depois, na capa da E1. A conferência ganha uma camada no
  `cms_conferir`, que já existe.
- **Legado tocado:** nenhum código do sigad. Do v8, só o registro de ilhas e o `elementos.css`.
- **Fica para outras partes:**
  - o registro do bloco na capa: E1;
  - as páginas de Serviços, de Acesso Rápido e dos grupos como tela: D15;
  - o painel de Acesso à Informação: D16;
  - o cache para a virada de leitura: F2;
  - a edição da navegação e dos atalhos: F3.

## Regras

### Bloco

- CMS-ARS-001 [implementado] O bloco é montado a partir da navegação `acesso-rapido`, pela peça que
  entrega a navegação pronta a um usuário (CMS-NAV-050). Ele não lê classe do sigad e não tem
  registro próprio. A chave da navegação é fixa no código.
  Evidência: `cmj/cms/services/s_acesso_rapido.py::MontadorDoAcessoRapido`,
  `cmj/cms/services/s_acesso_rapido.py::MontadorDoAcessoRapido.montar`.
- CMS-ARS-002 [implementado] Cada item de primeiro nível da navegação é um grupo do bloco, na ordem
  da navegação. Os itens de atalho logo abaixo dele são os cartões do grupo, na ordem. Não
  aparecem no bloco os itens de nível mais fundo nem os itens de grupo, de cabeçalho ou de
  separador no segundo nível.
  Evidência: `cmj/cms/services/s_acesso_rapido.py::MontadorDoAcessoRapido.grupos`.
- CMS-ARS-003 [implementado] O grupo que fica sem cartão para o usuário não aparece. O bloco também
  não aparece, sem erro e sem deixar espaço vazio, quando a navegação não existe ou não tem
  nenhum grupo para o usuário.
  Evidência: `cmj/cms/services/s_acesso_rapido.py::AcessoRapidoPronto.__bool__`,
  `_templates/v8/v8/partials/cms/acesso_rapido.html:3`.
- CMS-ARS-004 [implementado] O atalho que está em mais de um grupo aparece como cartão em cada um
  deles, como hoje (`modelo.md`, CMS-MOD-063). Cada cartão é identificado pelo item da navegação,
  e não pelo atalho, de modo que a repetição não gera identificador repetido na página.
  Evidência: `cmj/cms/services/s_acesso_rapido.py::CartaoDeAcesso`,
  `_frontend/v8/src/modules/cms/ilhas/AcessoRapido.vue:80`.
- CMS-ARS-005 [implementado] O rótulo do grupo é o rótulo do item e não é link, como a aba de hoje.
  Evidência: `_templates/v8/v8/partials/cms/acesso_rapido.html:9`.
- CMS-ARS-006 [implementado] O cartão mostra o rótulo do atalho, que é o link. Não mostra subtítulo
  nem descrição, como hoje. Evidência: `_templates/v8/v8/partials/cms/acesso_rapido.html:11`.
- CMS-ARS-007 [implementado] O link do cartão é o alvo do atalho: o endereço canônico da seção ou da
  página, o caminho do portal ou o endereço externo. Ele não passa pelo endereço antigo da
  classe, que hoje redireciona. O link para fora do portal abre em outra aba, sem dar à página
  aberta acesso à do portal, como no menu e no mapa do site (CMS-MEN-014 e CMS-MAP-011).
  Evidência: `_templates/v8/v8/partials/cms/acesso_rapido.html:11`, `_frontend/v8/src/modules/cms/ilhas/AcessoRapido.vue:20`.
- CMS-ARS-008 [implementado] O título do bloco é o título da navegação, hoje "Acesso Rápido" (D5).
  Na página da seção raiz da navegação, o bloco não repete o título, porque o título da página
  já o diz. Evidência: `_templates/v8/v8/partials/cms/acesso_rapido.html:5`, `_templates/v8/v8/partials/cms/transparencia_acesso_rapido.html:2`.
- CMS-ARS-009 [implementado] Os títulos do bloco seguem a hierarquia da tela em que ele entra. O
  parcial recebe o nível do título do bloco, e o título de cada grupo fica um nível abaixo.
  Evidência: `_templates/v8/v8/partials/cms/acesso_rapido.html:5`, `_templates/v8/v8/partials/cms/acesso_rapido.html:9`.

### Abas

- CMS-ARS-010 [implementado] Sem JavaScript, o bloco é legível inteiro. Os grupos aparecem em
  sequência, cada um com o seu título e a lista dos seus cartões, e todos os links estão no HTML
  que o Django entrega (CMS-ROT-014). Evidência: `_templates/v8/v8/partials/cms/acesso_rapido.html:6`.
- CMS-ARS-011 [implementado] Com JavaScript, uma ilha mostra os grupos em abas, com o componente
  `Abas` do design system. O componente preserva os papéis ARIA e o teclado das abas
  (`docs/specs/v8/componentes.md`, V8-CMP-005). A primeira aba vem aberta, como hoje (D2).
  Evidência: `_frontend/v8/src/modules/cms/ilhas/AcessoRapido.vue:50`, `_frontend/v8/src/core/ilhas.js:25`.
- CMS-ARS-012 [implementado] A ilha recebe os dados em propriedades escritas na própria página: o
  rótulo de cada grupo e de cada cartão, o link, a marca de externo e, se houver, o ícone. São os
  mesmos dados do HTML, nada a mais. A ilha não chama a API (CMS-ROT-016) e não monta HTML de
  conteúdo (CMS-ROT-017). Evidência:
  `cmj/cms/services/s_acesso_rapido.py::AcessoRapidoPronto.props`,
  `_templates/v8/v8/partials/cms/acesso_rapido.html:6`.
- CMS-ARS-013 [implementado] Escolher uma aba não muda o endereço nem o histórico do navegador.
  Evidência: `_frontend/v8/src/modules/cms/ilhas/AcessoRapido.vue:3`.
- CMS-ARS-014 [implementado] As abas têm aparência de botões soltos, na largura do nome, e cada grupo
  tem um matiz da foto da Câmara (`docs/specs/v8/temas.md`, V8-TEMA-029), pela posição: céu,
  palmeira e ipê; do quarto em diante, a sequência recomeça. O matiz vale para o botão, cheio quando
  é o escolhido e no tom suave quando não é, para o painel e para o ladrilho dos ícones. Para o
  teclado e o leitor de tela continuam sendo abas (CMS-ARS-011). Os grupos em sequência, sem
  JavaScript, têm o mesmo desenho (D9). Evidência: `_frontend/v8/src/css/temas/oficial/acesso-rapido.css:24`, `_frontend/v8/src/css/temas/oficial/acesso-rapido.css:84`.
- CMS-ARS-015 [implementado] O número máximo de colunas acompanha o de atalhos do grupo: até 8, duas;
  até 16, três; acima disso, quatro. Com isso os grupos ficam com alturas próximas, e trocar de grupo
  não faz a página embaixo pular. A coluna tem largura mínima, que cresce com a letra: quando não
  cabem todas, sobram menos colunas. Evidência: `_frontend/v8/src/css/temas/oficial/acesso-rapido.css:171`, `_frontend/v8/src/css/temas/oficial/acesso-rapido.css:155`.
- CMS-ARS-016 [implementado] O cartão que sai do portal leva uma seta depois do nome, com o nome "abre
  em outra aba" para o leitor de tela. Ela não entra no texto do link. Evidência: `_templates/v8/v8/partials/cms/acesso_rapido.html:11`, `_frontend/v8/src/modules/cms/ilhas/AcessoRapido.vue:32`.
- CMS-ARS-017 [implementado] Com JavaScript, só o primeiro grupo aparece até a ilha montar as abas, na
  mesma altura que o bloco terá depois: a página não encolhe ao abrir. Se a ilha não vier, por falha
  na rede, os outros grupos aparecem em 4 segundos. Todos os links estão no HTML desde o início
  (CMS-ARS-010). Evidência: `_frontend/v8/src/css/temas/oficial/acesso-rapido.css:239`, `_frontend/v8/src/css/temas/oficial/tokens.css:156`.
- CMS-ARS-018 [implementado] Com título, os botões dos grupos ficam na linha dele, à direita, e o
  painel embaixo, na largura toda. Quando os dois não cabem lado a lado, os botões descem e começam à
  esquerda. Antes de a ilha montar, o título do primeiro grupo já ocupa o lugar dos botões, e o bloco
  tem a mesma altura (D10). Evidência: `_frontend/v8/src/css/temas/oficial/acesso-rapido.css:101`.

### Onde o bloco aparece

- CMS-ARS-020 [implementado] Na página da seção raiz da navegação `acesso-rapido`, hoje
  `/acesso-rapido`, o bloco é o conteúdo principal (D1). Essa página é a tela das seções de
  Transparência, da D15. A tela recebe esse conteúdo por um ponto de troca de conteúdo
  (Strategy), sem conhecer o Acesso Rápido. Evidência:
  `cmj/cms/views/v_transparencia.py::TransparenciaDoCmsView.montador_padrao`,
  `cmj/cms/services/s_acesso_rapido.py::MioloDeAcessoRapido`.
- CMS-ARS-021 [implementado] A peça do bloco tem a interface de bloco da capa prevista na E1
  (`BlocoDaCapa`: nome, ordem e os dados do bloco para o usuário). Quando a capa existir, ela
  registra o bloco na ordem de CMS-CAP-034, sem refazê-lo. Evidência:
  `cmj/cms/services/s_acesso_rapido.py::BlocoDeAcessoRapido`.
- CMS-ARS-022 [implementado] O parcial do bloco é o mesmo em todo lugar em que ele entra. Nenhuma
  página estende outra (`docs/specs/v8/templates.md`, V8-TPL-050). Evidência: `_templates/v8/v8/partials/cms/transparencia_acesso_rapido.html:2`.

### Ícone e ações de operador

- CMS-ARS-025 [implementado] O cartão mostra, antes do rótulo, o ícone guardado no atalho, do Font
  Awesome, escrito como SVG no HTML e, na ilha, desenhado a partir dos mesmos dados
  (`docs/specs/v8/fontawesome.md`, V8-FA-006 e 010; D4, revista em 2026-12-05). O atalho sem
  ícone, ou com nome que o pacote não tem, leva o ícone de documento do sprite, para os nomes
  ficarem alinhados (D9). O menu do site continua sem
  ícone (CMS-MEN-015). Evidência: `cmj/cms/services/s_acesso_rapido.py::CartaoDeAcesso`.
- CMS-ARS-028 [implementado] O bloco não tem link de operador (D6). A edição da navegação e dos
  atalhos é da F3, que acrescenta o atalho para a tela de navegações para quem lê a estrutura.
  Evidência: `_templates/v8/v8/partials/cms/acesso_rapido.html:11`.

### Conferência

- CMS-ARS-030 [implementado] O command `cms_conferir` ganha a camada `acesso-rapido`, que compara duas
  coisas, para anônimo:
  - os dados: os grupos e os cartões do bloco do `cms`, lado a lado com a árvore que a capa atual
    lê, obtida pela mesma função dela (`app_pntp_content` com a classe `acesso-rapido`,
    CMS-CNF-010). Compara rótulo, ordem e destino de cada cartão, com o endereço da classe
    trocado pelo destino do redirecionamento dela;
  - a tela: o bloco da capa atual, pedido sem o cookie, com o bloco na tela do v8 onde ele
    aparece (D1), pedido com o cookie. Os grupos e os cartões têm de ser os mesmos, na mesma
    ordem. Evidência: `cmj/cms/conferencia/acesso_rapido.py::AcessoRapidoDoPortalAtual`, `cmj/cms/conferencia/acesso_rapido.py::BlocoNaTela`, `cmj/cms/conferencia/acesso_rapido.py::ConferidorDeAcessoRapido.comparar`.
- CMS-ARS-031 [implementado] Cada diferença esperada fica declarada na lista da conferência, ligada à
  regra que a criou (CMS-CNF-013). Evidência:
  `cmj/cms/conferencia/acesso_rapido.py::ConferidorDeAcessoRapido._diferir`.

## Requisitos de segurança

Modelagem feita em 2026-12-04 sobre o bloco, a ilha e a camada da conferência, pelos sete itens
da varredura de `docs/specs/README.md`.

- CMS-ARS-040 [implementado] O item cujo alvo o usuário não lê não aparece no bloco. Não saem nem o
  rótulo nem o link, nem no HTML nem nas propriedades da ilha. O item inativo também não aparece
  (CMS-NAV-070 e 071). Os testes de acesso por perfil cobrem anônimo, conta sem vínculo, leitor
  de restritos e superusuário (CMS-ROT-030). Item da varredura: 1. Evidência: `cmj/cms/services/s_acesso_rapido.py::MontadorDoAcessoRapido.montar`, `cmj/cms/services/s_navegacao.py::MontadorDeNavegacao.prontas`.
- CMS-ARS-041 [implementado] O bloco não cria rota e a ilha não chama a API. Navegação, item e atalho
  seguem sem acesso público pela API (CMS-NAV-072). Item da varredura: 2. Evidência: `cmj/api/views_cms.py:11`.
- CMS-ARS-042 [implementado] Da requisição, o bloco só usa o usuário. Nenhum parâmetro escolhe a
  navegação, o grupo ou a aba. Itens da varredura: 1 e 3. Evidência:
  `cmj/cms/services/s_acesso_rapido.py::MontadorDoAcessoRapido`.
- CMS-ARS-043 [implementado] Os rótulos saem com escape. O link é o alvo conferido na cópia: caminho
  relativo do portal ou endereço `http` ou `https` (CMS-NAV-073). Nenhum valor do banco vira
  classe CSS, atributo de estilo, nome de arquivo ou código: o nome de ícone guardado no atalho
  não chega ao HTML. As propriedades da ilha vão por `json_script`. Item da varredura: 4.
  Evidência: `_templates/v8/v8/partials/cms/acesso_rapido.html:6`, `_templates/v8/v8/partials/cms/acesso_rapido.html:11`.
- CMS-ARS-044 [implementado] Esta parte não guarda o bloco em cache no servidor (D7). Um cache futuro
  terá na chave a geração do conteúdo e o grupo de leitura, como o menu (CMS-MEN-020 e 021),
  porque o bloco muda conforme o leitor. A resposta segue a política de cache da tela em que o
  bloco entra (CMS-ROT-033). Item da varredura: 5. Evidência: `cmj/v8/views.py::responder_pagina`.
- CMS-ARS-045 [implementado] O link externo abre em outra aba com `rel="noopener noreferrer"`. O bloco
  não carrega script, folha de estilo nem imagem de outro site. Item da varredura: 6.
  Evidência: `_templates/v8/v8/partials/cms/acesso_rapido.html:11`, `_frontend/v8/src/modules/cms/ilhas/AcessoRapido.vue:21`.
- CMS-ARS-046 [implementado] Montar o bloco faz um número fixo de consultas, qualquer que seja o
  número de grupos e cartões (CMS-NAV-075). Um teste fixa esse teto (CMS-CNF-006).
  Item da varredura: 7. Evidência:
  `cmj/cms/services/s_acesso_rapido.py::MontadorDoAcessoRapido.montar`.

## Desenho

| Peça | Onde | Padrão | Papel |
| --- | --- | --- | --- |
| `CartaoDeAcesso`, `GrupoDeAcesso`, `AcessoRapidoPronto` | serviços | Value Object | Os dados prontos para o template e para a ilha |
| `MontadorDoAcessoRapido` | serviços | Builder | Converte a navegação pronta (CMS-NAV-050) em grupos e cartões, com a poda de CMS-ARS-002 e 003. Recebe o `MontadorDeNavegacao` no construtor |
| `BlocoDeAcessoRapido` | serviços | Strategy | O bloco com a interface de `BlocoDaCapa` da E1: nome, ordem e os dados para o usuário |
| `MioloDeAcessoRapido` | serviços | Strategy | O conteúdo da página da seção raiz da navegação, entregue ao ponto de troca da tela da D15 (D1) |
| `partials/cms/acesso_rapido.html` | templates | | O HTML sem JavaScript, com o nível de título recebido, dentro da ilha |
| Ilha `cms-acesso-rapido` | `_frontend/v8/src/modules/cms/ilhas/` | | As abas, com o componente `Abas` do design system |
| `TransparenciaDoCmsView.montador_padrao` | views | | Junta as peças: registra o miolo para a navegação `acesso-rapido` no ponto de troca da tela da D15, que não conhece o Acesso Rápido |
| `AcessoRapidoDoPortalAtual`, `BlocoNaTela` | conferência | Adapter, Strategy | A árvore que a capa atual lê, pela mesma função dela; os grupos e os cartões de uma resposta, da capa atual ou do v8 |
| `ConferidorDeAcessoRapido` | conferência | | A camada `acesso-rapido` do `cms_conferir` |

O bloco não precisa de model, de migration nem de mudança no migrador. A navegação já é copiada
desde a C6 e já é conferida contra a árvore do portal atual (CMS-NAV-060). É o primeiro módulo
do `cms` no frontend do v8: a ilha tem teste no vitest e pede o rebuild do v8, que fica com o
responsável.

## Diferenças esperadas na conferência

- O link do cartão é o destino do atalho, e não o endereço antigo da classe, que hoje
  redireciona (CMS-ARS-007).
- O link para fora do portal abre em outra aba (CMS-ARS-007).
- O ícone do cartão é o do portal atual, desenhado como SVG, e não pela fonte de ícones
  (CMS-ARS-025, D4, revista em 2026-12-05).
- O título do bloco é o da navegação, e não "Acesso Rápido aos Serviços CMJ" (CMS-ARS-008, D5).
- Não há links de administração da classe (CMS-ARS-028, D6).
- A página `/acesso-rapido`, vazia hoje, mostra o bloco (CMS-ARS-020, D1).

Conferência em desenvolvimento, em 2026-12-04: os 3 grupos e os 48 cartões do bloco são os
mesmos da capa atual, na mesma ordem e com o mesmo destino, nos dados e na tela. Nenhuma das
diferenças acima aparece como diferença: o destino é comparado depois de trocado pelo do
redirecionamento, e o ícone, o título e os links de operador não são comparados.

## Riscos de segurança

Nenhum: a parte só lê o legado (2026-12-04).

## Dúvidas

- D1. Onde o bloco aparece antes de a capa existir (CMS-ARS-020 e 021). A E1 ainda não foi feita
  e as dúvidas dela não foram decididas. Opções:
  - (a) o bloco é o conteúdo principal da página `/acesso-rapido`, que é tela da D15 e hoje sai
    vazia. A capa registra o mesmo bloco quando a E1 vier;
  - (b) a D17 espera a E1 e entra só como bloco da capa, e a página `/acesso-rapido` fica com o
    que a D15 decidir para as seções de Transparência;
  - (c) o bloco entra já na página "Início" do v8, que a E1 vai substituir pela capa. Isso pede
    uma porta nova entre o `cmj.v8` e o `cms`;
  - (d) o bloco é feito, mas sem lugar visível, conferido só por testes e pela conferência de
    dados, e aprovado na E1.

  Recomendação: (a). É o único jeito de ver e aprovar o bloco antes da capa sem mexer em código
  fora do `cms`. A página hoje vazia ganha o conteúdo que o nome promete, e a capa reaproveita o
  parcial e o serviço. A decisão é compartilhada com a D15, cuja tela precisa oferecer o ponto de
  troca de conteúdo. Decisão (2026-12-04): (a).
- D2. As abas (CMS-ARS-010 a 013). Opções:
  - (a) o Django entrega os grupos em sequência, legíveis sem JavaScript, e uma ilha com o
    componente `Abas` do design system os transforma em abas;
  - (b) abas com um script próprio, sem Vue, como um gatilho novo em HTML do v8. Isso muda o
    núcleo do frontend e o `docs/frontend/v8.md`;
  - (c) sem abas: os três grupos em sequência, sem JavaScript.

  Recomendação: (a). O componente já existe, com acessibilidade testada, e o roteiro admite ilha
  onde há interação (CMS-ROT-014). Com (c), o bloco fica três vezes mais alto na capa. Decisão (2026-12-04): (a).
- D3. Recorte da parte. O roteiro diz "Navegações de Acesso Rápido e de Serviços", mas a navegação
  de Serviços só aparece na página dela (D15), no menu (D7) e no mapa do site (D8). Opções:
  - (a) a D17 fica só com o bloco de Acesso Rápido, e a linha do roteiro muda de texto;
  - (b) a D17 também monta os Serviços em abas, na página `/servicos`, no lugar do que a D15
    mostrar ali.

  Recomendação: (a). Decisão (2026-12-04): (a).
- D4. Ícones dos cartões (CMS-ARS-025). **Consequência prática:** com (a), 36 dos 48 cartões
  perdem o ícone que a capa mostra hoje. Opções:
  - (a) sem ícone, como no menu (CMS-MEN-015);
  - (b) uma tabela de equivalência dos 28 nomes do Font Awesome para símbolos novos no sprite do
    v8. Cada símbolo novo aparece na vitrine (V8-DS-008), e o nome sem equivalente fica sem ícone;
  - (c) o atalho passa a guardar o nome de um símbolo do v8. O migrador converte os nomes por
    tabela, e a redação escolhe o símbolo na F3. Isso muda `navegacao.md`, CMS-NAV-010 e 074.

  Recomendação: (a) agora. A escolha entre (b) e (c) fica para um trabalho só dos ícones do v8,
  que só troca a CMS-ARS-025. Decisão (2026-12-04): (a). Revista em 2026-12-05 pelo
  responsável, com o Font Awesome no v8 (`docs/specs/v8/fontawesome.md`): o cartão mostra o ícone
  do atalho, pelo nome que ele já guarda, sem tabela de equivalência.
- D5. Título do bloco (CMS-ARS-008). Opções:
  - (a) o título da navegação, hoje "Acesso Rápido", que a F3 deixa editar;
  - (b) o texto fixo de hoje, "Acesso Rápido aos Serviços CMJ", escrito no template.

  Recomendação: (a). Decisão (2026-12-04): (a).
- D6. Links de operador (CMS-ARS-028). Opções:
  - (a) nenhum nesta parte; a F3 acrescenta o atalho para a tela de navegações;
  - (b) link para a administração da classe no sigad, para o superusuário, como hoje.

  Recomendação: (a). O `cms` está em somente leitura, e o link levaria a uma tela que deixa de
  valer na virada de escrita. Decisão (2026-12-04): (a).
- D7. Cache (CMS-ARS-044). Opções:
  - (a) sem cache nesta parte, já que o bloco custa 4 consultas, contra 157 hoje; o cache da capa
    entra na F2, como a E1 recomenda na D4 dela;
  - (b) já com cache, com a geração do conteúdo e o grupo de leitura na chave, como o menu.

  Recomendação: (a). Decisão (2026-12-04): (a).
- D8. O quadro "Soluções de Terceiros" da capa atual, que a E1 deixou para decidir junto com esta
  parte (`capa-destaques.md`, D8). O quadro não é lista de atalhos: tem dois logotipos, textos
  de apresentação, avisos de responsabilidade e 3 links externos, todos escritos no template
  (`_templates/v2018/path/widget__aplicativos_moveis.html:79`). Opções:
  - (a) fica fora do Acesso Rápido e fora da capa do `cms`, até virar conteúdo que a redação
    mantenha, na F3;
  - (b) os 3 links viram um quarto grupo do bloco, o que exige criar navegação ou atalhos que o
    sigad não tem, com o `cms` ainda em somente leitura;
  - (c) é copiado como HTML fixo para o template da capa, na E1.

  Recomendação: (a). Decisão (2026-12-04): (a). Revista pelo responsável (2026-12-12): o quadro
  entra na capa do v8 como bloco próprio, fora do Acesso Rápido (`capa-solucoes.md`, D1).

- D9. A aparência do bloco. Pedido do responsável (2026-12-12): analisar o conteúdo e a dinâmica das
  abas e dar vida à seção com a paleta. O que a análise mostrou: 24, 16 e 8 atalhos em cada grupo, e
  a página subia e descia até 190 px a cada troca; 12 dos 16 atalhos de "Proposições" sem ícone; 13
  dos 24 de "Cidadãos" saindo do portal sem aviso; e os três grupos empilhados ao abrir, que
  encolhiam pela metade quando as abas montavam. Decisões, ao ver na tela: um matiz por grupo;
  as abas não ocupam a largura toda; e, em vez da forma de aba, botões soltos, com as cores de
  cada grupo mantidas.
- D10. Os botões na linha do título (CMS-ARS-018). Pedido do responsável (2026-12-12): à frente do
  título, alinhados à direita. Sem o fio que os outros títulos da capa têm.

## Fora do escopo

- A tela das seções de Transparência, que inclui as páginas de Serviços, de Acesso Rápido e dos
  grupos (`/acesso-rapido/cidadaos` e as demais): D15.
- O painel de Acesso à Informação: D16.
- A moldura da capa e o registro dos blocos dela: E1.
- O cache para a virada de leitura: F2. A edição da navegação, dos atalhos e dos ícones: F3.
- O redirecionamento do endereço antigo de cada classe de atalho (`navegacao.md`, CMS-NAV-013),
  que continua atendido pelo portal atual.
- A lista "Acesso Rápido" da barra lateral do v2018, escrita no template. O shell do v8 não tem
  essa barra.
