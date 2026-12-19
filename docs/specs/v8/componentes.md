# V8: componentes base

Status: implementado
Última verificação: 2026-12-12 (branch `zoneamento-conferencia`, sobre o commit `49414695e`)
Código principal: `_frontend/v8/src/componentes/`, `_frontend/v8/src/css/temas/oficial/primitivos.css`,
`_frontend/v8/src/css/temas/oficial/campos.css`, `_frontend/v8/src/css/temas/oficial/estrutura.css`,
`_frontend/v8/src/css/temas/oficial/datas.css`, `_frontend/v8/src/css/temas/oficial/cor.css`,
`_frontend/v8/src/css/temas/oficial/dados.css`, `_frontend/v8/src/componentes/graficos/`,
`_frontend/v8/src/css/temas/oficial/mapa.css`, `_frontend/v8/src/componentes/mapas/`
Testes: `_frontend/v8/tests/componentes/componentes.spec.js`,
`_frontend/v8/tests/componentes/campos.spec.js`,
`_frontend/v8/tests/componentes/estrutura.spec.js`, `_frontend/v8/tests/componentes/datas.spec.js`,
`_frontend/v8/tests/componentes/cor.spec.js`, `_frontend/v8/tests/componentes/textos.spec.js`,
`_frontend/v8/tests/componentes/dados.spec.js`, `_frontend/v8/tests/componentes/graficos.spec.js`,
`_frontend/v8/tests/componentes/mapa.spec.js`, `_frontend/v8/tests/build/mapa.spec.js`,
`_frontend/v8/tests/zoneamento/conferencia.spec.js`
Quando ler: Antes de criar ou mexer em componente base do v8 sobre o Reka UI.

Componentes Vue de uso geral, construídos sobre as primitivas do Reka UI e vestidos pelo tema em
vigor. São a base das telas do v8 e aparecem na vitrine do design system (`ds.md`). Cobrem todas
as primitivas do Reka UI que têm visual próprio; as que duplicam o que o v8 já tem e as que não têm
visual ficam fora (Fora do escopo). O grupo "Dados" reúne os que nenhuma primitiva cobre e que as
telas de dados pedem, como as do Transferegov (`docs/specs/transferegov/telas.md`, TGV-TEL-079).

### Base

| Componente | Primitivas do Reka UI | Uso |
| --- | --- | --- |
| `Abas` | Tabs | Painéis alternados na mesma área |
| `Sanfona` | Accordion | Seções que abrem e fecham |
| `Dica` | Tooltip | Texto curto ao passar o mouse ou focar |
| `Popover` | Popover | Painel flutuante ancorado num gatilho |
| `MenuSuspenso` | DropdownMenu | Lista de ações aberta por um botão |
| `Selecao` | Select | Escolha de um valor numa lista |
| `CaixaMarcacao` | Checkbox | Marcar ou desmarcar, com estado indeterminado |
| `GrupoOpcoes` | RadioGroup | Uma opção entre várias |
| `Chave` | Switch | Liga e desliga |

### Campos

| Componente | Primitivas do Reka UI | Uso |
| --- | --- | --- |
| `Rotulo` | Label | Rótulo de campo |
| `Alternador` | Toggle | Botão que fica pressionado |
| `GrupoAlternadores` | ToggleGroup | Um ou vários valores entre botões lado a lado |
| `Deslizante` | Slider | Número, ou intervalo, numa faixa |
| `CampoNumero` | NumberField | Número com botões de mais e menos, formatado em pt-BR |
| `CampoCodigo` | PinInput | Código com uma casa por caractere |
| `CampoEtiquetas` | TagsInput | Lista de textos digitados como etiquetas |
| `TextoEditavel` | Editable | Texto que vira campo no lugar |
| `Avaliacao` | Rating | Nota em estrelas |
| `SelecaoBusca` | Combobox | Escolha numa lista filtrada pelo texto digitado |
| `Autocompletar` | Autocomplete | Texto livre com sugestões |
| `ListaOpcoes` | Listbox | Lista de opções sempre visível |
| `GrupoEtiquetas` | TagGroup | Etiquetas existentes, selecionáveis e removíveis |

### Navegação e estrutura

| Componente | Primitivas do Reka UI | Uso |
| --- | --- | --- |
| `Recolhivel` | Collapsible | Um trecho que abre e fecha |
| `BarraFerramentas` | Toolbar | Botões, links e alternadores agrupados |
| `BarraMenus` | Menubar | Menus de aplicativo na horizontal |
| `MenuContexto` | ContextMenu | Menu do botão direito |
| `MenuNavegacao` | NavigationMenu | Links de navegação com painéis |
| `CartaoFlutuante` | HoverCard | Prévia ao passar o mouse num link |
| `Paginacao` | Pagination | Páginas de uma lista |
| `Etapas` | Stepper | Passos de um processo |
| `Arvore` | Tree | Itens hierárquicos que abrem e fecham |
| `Divisor` | Splitter | Painéis com divisória arrastável |
| `AreaRolagem` | ScrollArea | Rolagem com barra própria, para mantê-la sempre à vista; nas outras áreas, a rolagem fina já vem (`shell.md`, V8-SHELL-037) |
| `Separador` | Separator | Linha entre conteúdos |
| `Avatar` | Avatar | Imagem de pessoa, com iniciais na falta dela; tamanhos `sm` a `xl`, contorno e modo decorativo; o par do Django é a tag `v8_avatar` (`avatar.md`) |
| `Progresso` | Progress | Barra de progresso |
| `Proporcao` | AspectRatio | Caixa com proporção fixa |

### Datas e horas

| Componente | Primitivas do Reka UI | Uso |
| --- | --- | --- |
| `Calendario` | Calendar | Escolha de um dia num calendário |
| `CalendarioPeriodo` | RangeCalendar | Escolha de um período num calendário |
| `CampoData` | DateField | Data digitada por partes |
| `CampoPeriodo` | DateRangeField | Período digitado por partes |
| `SeletorData` | DatePicker | Data digitada ou escolhida num calendário |
| `SeletorPeriodo` | DateRangePicker | Período digitado ou escolhido num calendário |
| `CampoHora` | TimeField | Hora digitada por partes |
| `CampoIntervaloHoras` | TimeRangeField | Intervalo de horas |
| `SeletorMes` | MonthPicker | Escolha de um mês |
| `SeletorMeses` | MonthRangePicker | Escolha de um intervalo de meses |
| `SeletorAno` | YearPicker | Escolha de um ano |
| `SeletorAnos` | YearRangePicker | Escolha de um intervalo de anos |

### Cor

| Componente | Primitivas do Reka UI | Uso |
| --- | --- | --- |
| `AreaCor` | ColorArea | Cor escolhida num plano de dois canais |
| `CampoCor` | ColorField | Cor digitada em hexadecimal |
| `DeslizanteCor` | ColorSlider | Um canal da cor numa faixa |
| `AmostraCor` | ColorSwatch | Amostra de uma cor |
| `PaletaCores` | ColorSwatchPicker | Escolha entre cores prontas |

### Dados

| Componente | Primitivas do Reka UI | Uso |
| --- | --- | --- |
| `Tabela` | Nenhuma: a classe `v8-tabela` | Linhas de dados, com ordenação pelo cabeçalho e seleção de linha |
| `Etiqueta` | Nenhuma: a classe `v8-etiqueta` | Texto curto com o tom de uma cor semântica |
| `BarraDeFiltros` | Nenhuma | Controles de filtro e os filtros aplicados como fichas removíveis |
| `LinhaDoTempo` | Nenhuma: compõe `Recolhivel`, `IntervaloDeAnos` e `Etiqueta` | Gantt sem biblioteca, com grupos, marcos, hoje e zoom por anos |
| `IntervaloDeAnos` | Nenhuma: compõe `GrupoAlternadores` e `Deslizante` | Período de anos por atalhos ("Tudo", "10 anos", "5 anos", "2 anos", "Ano corrente") e deslizante |

### Gráficos

| Componente | Biblioteca | Uso |
| --- | --- | --- |
| `Grafico` | Apache ECharts (`echarts/core`, renderizador SVG) | Barra, linha e rosca por atalho; o `option` do ECharts para os casos ricos, como o Pareto |

## Escopo

- Frontend: a pasta `componentes` de `_frontend/v8/src/` e o CSS dos componentes no tema oficial.
- Pontos de entrada: nenhum novo. Os componentes são usados por ilhas, zonas e overlays, e a
  vitrine os mostra numa seção por grupo, cada uma com a sua ilha.
- Dependência declarada: `@internationalized/date`, que o Reka UI já instalava, passa a constar do
  `package.json` do v8, porque os componentes de data convertem os valores com ela (D5).
- Legado tocado: nenhum.

## Regras

- V8-CMP-001 [implementado] Os componentes base ficam em `src/componentes/`, um por arquivo, com os
  nomes das tabelas acima, e cada um usa as primitivas do Reka UI correspondentes. Evidência:
  `_frontend/v8/src/componentes/Abas.vue:43`, `_frontend/v8/src/componentes/Selecao.vue:91`.
- V8-CMP-002 [implementado] Cada componente é um invólucro fino: recebe os dados por props e devolve
  o valor por `v-model`, sem regra de negócio e sem requisição ao servidor. Evidência:
  `_frontend/v8/src/componentes/Abas.vue:56`, `_frontend/v8/src/componentes/Chave.vue:44`.
- V8-CMP-003 [implementado] O visual vem de classes `v8-*` do tema oficial, e os estados são lidos
  dos atributos que o Reka UI põe nos elementos (`data-state`, `data-disabled`, `data-highlighted`,
  `data-placeholder`), sem estado visual próprio em JavaScript. Evidência:
  `_frontend/v8/src/css/temas/oficial/primitivos.css:7`,
  `_frontend/v8/src/css/temas/oficial/primitivos.css:295`.
- V8-CMP-004 [implementado] O conteúdo flutuante de `Dica`, `Popover`, `MenuSuspenso` e `Selecao`
  vai para o `body` e usa a camada `--z-popover`, que fica acima de drawers, modals e toasts. Aberto
  dentro de um modal, ESC fecha só o flutuante. `SelecaoBusca` e `Autocompletar` usam a lista de
  `Selecao`, e `SeletorData` e `SeletorPeriodo` abrem o calendário na moldura do `Popover`, com a
  mesma camada. Evidência:
  `_frontend/v8/src/css/temas/oficial/primitivos.css:110`,
  `_frontend/v8/src/componentes/Popover.vue:6`.
- V8-CMP-005 [implementado] Os papéis ARIA e o teclado das primitivas são preservados: abas com
  `tablist` e `tab`, menu com `menu` e `menuitem`, seleção com `combobox`, e caixa de marcação,
  opção e chave com `checkbox`, `radio` e `switch`. Os componentes não interceptam tecla nem mudam
  `tabindex`, para valer o teclado do Reka UI. Evidência: `_frontend/v8/src/componentes/Abas.vue:7`.
- V8-CMP-006 [implementado] `CaixaMarcacao`, `GrupoOpcoes`, `Chave` e `Selecao`, com `name` e dentro
  de um `<form>`, participam do envio nativo do formulário. Evidência:
  `_frontend/v8/src/componentes/Selecao.vue:4`, `_frontend/v8/src/componentes/Chave.vue:7`.
- V8-CMP-007 [implementado] Os componentes não usam cor, raio, sombra, duração nem camada literais:
  tudo vem dos tokens, e por isso seguem o tema e o modo em vigor. Evidência:
  `_frontend/v8/src/css/temas/oficial/primitivos.css:105`.
- V8-CMP-009 [implementado] O valor escolhido na `Selecao` fica numa linha só, com reticências
  quando não cabe, e o texto inteiro vai no `title` do gatilho: um rótulo longo não aumenta a
  altura do campo nem desalinha a linha de uma barra de filtros. O `GrupoAlternadores` não quebra
  o texto de um botão; na tela estreita, os botões passam para a linha de baixo. Evidência:
  `_frontend/v8/src/componentes/Selecao.vue:13`, `_frontend/v8/src/css/temas/oficial/primitivos.css:225`,
  `_frontend/v8/src/css/temas/oficial/campos.css:15`.

### Grupos

- V8-CMP-010 [implementado] Os componentes de campo da tabela "Campos" ficam em `src/componentes/`,
  cada um sobre a primitiva indicada. `GrupoAlternadores`, `Deslizante`, `CampoNumero`,
  `CampoCodigo`, `CampoEtiquetas`, `TextoEditavel`, `Avaliacao`, `SelecaoBusca`, `Autocompletar` e
  `ListaOpcoes`, com `name` e dentro de um `<form>`, participam do envio nativo. O `Alternador`
  participa como uma caixa de marcação, com um campo oculto próprio: vai o `value` só quando está
  pressionado (D6). Evidência: `_frontend/v8/src/componentes/Deslizante.vue:8`,
  `_frontend/v8/src/componentes/SelecaoBusca.vue:6`, `_frontend/v8/src/componentes/Alternador.vue:11`.
- V8-CMP-011 [implementado] `CampoNumero` formata e lê o número no idioma pt-BR, e no formulário vai o
  número sem formatação. Evidência: `_frontend/v8/src/componentes/CampoNumero.vue:10`.
- V8-CMP-012 [implementado] Na `PaletaCores` e na `ListaOpcoes`, a escolha trocada pelo código não leva
  o foco nem rola a página até o componente; a da pessoa continua movendo o foco. Sem isso, a
  página que preenche a escolha depois de abrir, como a vitrine, saltava até ela. Evidência:
  `_frontend/v8/src/componentes/PaletaCores.vue:9`, `_frontend/v8/src/componentes/ListaOpcoes.vue:8`.
- V8-CMP-020 [implementado] Os componentes da tabela "Navegação e estrutura" ficam em
  `src/componentes/`, cada um sobre a primitiva indicada. O conteúdo flutuante de `BarraMenus`,
  `MenuContexto` e `CartaoFlutuante` vai para o `body`, na camada `--z-popover`, e o painel do
  `MenuNavegacao` também usa essa camada. Evidência: `_frontend/v8/src/componentes/MenuContexto.vue:9`,
  `_frontend/v8/src/css/temas/oficial/estrutura.css:112`.
- V8-CMP-030 [implementado] Os componentes da tabela "Datas e horas" ficam em `src/componentes/`, cada
  um sobre a primitiva indicada, no idioma pt-BR: o usuário vê e digita `DD/MM/AAAA`, horas no
  relógio de 24 horas e meses por extenso. Por baixo, o v-model é texto ISO: `AAAA-MM-DD` para dia,
  `HH:MM` para hora, `AAAA-MM` para mês e `AAAA` para ano, e `{ inicio, fim }` para período e
  intervalo. Texto que não é uma data válida vale como vazio. A conversão fica num só módulo,
  `src/componentes/datas.js`. Evidência: `_frontend/v8/src/componentes/datas.js:34`, `_frontend/v8/src/componentes/Calendario.vue:2`.
- V8-CMP-031 [implementado] Mês e ano escolhidos saem sem o dia nem o mês de hoje: `SeletorMes` devolve
  só ano e mês, e `SeletorAno`, só o ano. Com `name`, todo componente de data põe o valor no
  formulário num campo oculto próprio, no mesmo texto ISO do v-model; período e intervalo vão em
  `<name>_inicio` e `<name>_fim`, vazios quando não preenchidos.
  Evidência: `_frontend/v8/src/componentes/datas.js:44`, `_frontend/v8/src/componentes/datas.js:53`, `_frontend/v8/src/componentes/CampoPeriodo.vue:61`.
- V8-CMP-035 [implementado] Os componentes da tabela "Cor" ficam em `src/componentes/`, cada um sobre
  a primitiva indicada, com o v-model em texto hexadecimal. O código não tem cor literal: as cores
  de amostra da vitrine são lidas dos tokens do tema em vigor. Evidência: `_frontend/v8/src/componentes/PaletaCores.vue:2`, `_frontend/v8/src/modules/ds/ilhas/DsCor.vue:71`.
- V8-CMP-008 [implementado] Os textos que o Reka UI traz em inglês (rótulos de botões de mais e menos,
  de páginas, de remover, de mostrar opções, de passos e de calendário) saem em português nos
  componentes. Evidência: `_frontend/v8/src/componentes/datas.js:13`, `_frontend/v8/src/componentes/Etapas.vue:39`, `_frontend/v8/src/componentes/Paginacao.vue:17`.

### Dados

- V8-CMP-045 [implementado] Os componentes da tabela "Dados" ficam em `src/componentes/`, um por
  arquivo, em `<script setup>` com as seções na ordem do projeto. Não têm primitiva própria do Reka
  UI: são Vue sobre classes do tema, e a `LinhaDoTempo` compõe outros componentes base. São
  invólucros finos, como os demais (V8-CMP-002): recebem os dados por props, devolvem por
  `v-model` e eventos, não fazem requisição nem calculam regra, e não renderizam HTML recebido. O
  CSS do grupo fica em `dados.css` do oficial, importado como os outros grupos, só com tokens, sem
  `z-index` e com o movimento em `--duracao`. Evidência:
  `_frontend/v8/src/componentes/LinhaDoTempo.vue:181`, `_frontend/v8/src/css/temas/oficial/index.css:15`,
  `_frontend/v8/src/css/temas/oficial/dados.css:343`.
- V8-CMP-046 [implementado] `Tabela` recebe `colunas` (`{ chave, rotulo, ordenavel, ordenarPor,
  alinhar }`) e `linhas` (com `id`), mostra `linha[chave]` ou o slot `celula-<chave>` (com `linha`
  e `valor`) e, sem linhas, o `rotuloVazio`. Os cabeçalhos são `th scope="col"`; a coluna ordenável
  tem um botão dentro do `th` e `aria-sort`. O `v-model:ordem` é a chave da coluna (ou o
  `ordenarPor` dela, quando a chave da ordem difere da do campo), com `-` na frente no sentido
  decrescente: o primeiro clique numa coluna pede o crescente, e o seguinte alterna. A tabela não
  ordena: quem a usa pede os dados na ordem. Com `selecionavel` (o padrão), cada linha recebe foco e
  emite `selecionar(linha)` no clique e no Enter. Evidência: `_frontend/v8/src/componentes/Tabela.vue:15`,
  `_frontend/v8/src/componentes/Tabela.vue:53`, `_frontend/v8/src/componentes/Tabela.vue:127`.
- V8-CMP-047 [implementado] `Etiqueta` recebe `tom` (`neutra`, `sucesso`, `aviso`, `perigo` ou
  `info`) e o texto no slot, na classe `v8-etiqueta` com o modificador do tom; tom desconhecido vale
  como `neutra`. Os modificadores ficam em `componentes.css`, para servir também às páginas Django,
  e usam só as cores semânticas que o tema já tem; `-ok` continua como sinônimo de `-sucesso`. O
  texto diz o significado: a cor nunca é o único sinal. Evidência:
  `_frontend/v8/src/componentes/Etiqueta.vue:31`, `_frontend/v8/src/css/temas/oficial/componentes.css:226`.
- V8-CMP-048 [implementado] `BarraDeFiltros` põe os controles do slot numa área própria e, abaixo,
  os filtros de `ativos` (`{ chave, rotulo, valor }`) como fichas, cada uma com um botão de remover
  com nome acessível ("Remover o filtro UF: GO"), mais o botão "Limpar filtros". Emite
  `remover(chave)` e `limpar`, sem guardar filtro nenhum. Evidência:
  `_frontend/v8/src/componentes/BarraDeFiltros.vue:30`, `_frontend/v8/src/componentes/BarraDeFiltros.vue:51`.
- V8-CMP-049 [implementado] `LinhaDoTempo` recebe `linhas` (`{ id, grupo, rotulo, subrotulo,
  inicio, fim, fim_estimado, analise_ate, marcos, tom, rotulo_do_tom }`, datas em ISO) e `hoje`.
  Agrupa por `grupo`, do mais recente ao mais antigo, com os três primeiros abertos e os outros
  recolhíveis (`gruposAbertos`; `agrupar` desliga os grupos). Cada linha tem a barra do `inicio` ao
  `fim`, a cor do `tom`, o trecho de análise listrado até `analise_ate`, o fim estimado tracejado e
  rotulado "estimado" (`fim_estimado` é a data projetada, ou `true` quando o próprio `fim` é
  projetado; o rótulo fica sob o trecho, com o fundo da linha, e a linha de hoje passa por trás
  dele, sem cortar o texto) e os marcos com uma forma por tipo (envio, resultado, celebração, fim). Um tipo sem
  forma própria pode escolher, em `tiposDeMarco`, a estrela ou o triângulo (`forma`); sem
  escolha, fica com o círculo vazado. O `nivel` da linha (0, 1 ou 2) recua o rótulo, para a linha
  que fica sob outra (`docs/specs/transferegov/metas.md`, TGV-MET-043). A linha de
  hoje cruza as linhas e aparece no eixo, e a legenda mostra os tons presentes, a análise, o
  estimado, os tipos de marco e hoje. Clicar numa linha emite `selecionar(id)`. Evidência:
  `_frontend/v8/src/componentes/LinhaDoTempo.vue:62`, `_frontend/v8/src/componentes/LinhaDoTempo.vue:108`,
  `_frontend/v8/src/componentes/LinhaDoTempo.vue:455`, `_frontend/v8/src/componentes/LinhaDoTempo.vue:393`, `_frontend/v8/src/css/temas/oficial/dados.css:365`.
- V8-CMP-050 [implementado] O zoom da `LinhaDoTempo` é o `IntervaloDeAnos` (V8-CMP-053) sobre o
  domínio do primeiro ao último ano das datas e de hoje: as predefinições "Tudo", "10 anos",
  "5 anos" e "2 anos" (os anos que terminam no de hoje, dentro do que os dados alcançam) e "Ano
  corrente", e um intervalo de anos no `Deslizante`. Mexer no intervalo tira a marca da
  predefinição; dados novos reaplicam a que está marcada. A barra fora da janela é recortada. O
  zoom tem o rótulo visível "Janela do gráfico", que o separa de um filtro de período (decisão do
  responsável, 2026-12-04). Evidência: `_frontend/v8/src/componentes/LinhaDoTempo.vue:10`,
  `_frontend/v8/src/componentes/LinhaDoTempo.vue:16`, `_frontend/v8/src/componentes/LinhaDoTempo.vue:455`,
  `_frontend/v8/src/componentes/LinhaDoTempo.vue:393`.
- V8-CMP-054 [implementado] A `LinhaDoTempo` é um contêiner: quando ela própria tem 64rem ou
  mais, a coluna dos rótulos passa de 14rem para 20rem. Rótulo e subrótulo de cada linha vão até
  duas linhas, com reticências, e o texto inteiro fica no `title` e no nome acessível da linha
  (V8-CMP-051) (decisão do responsável, 2026-12-04). Evidência: `_frontend/v8/src/componentes/LinhaDoTempo.vue:79`,
  `_frontend/v8/src/css/temas/oficial/dados.css:156`, `_frontend/v8/src/css/temas/oficial/dados.css:306`,
  `_frontend/v8/src/css/temas/oficial/dados.css:512`.
- V8-CMP-051 [implementado] Cada linha da `LinhaDoTempo` é um botão, que recebe foco e responde ao
  teclado, com o nome acessível em texto: rótulo, período, análise, fim estimado, marcos com data
  e o rótulo do tom. O rótulo do tom também aparece na linha, numa `Etiqueta` do mesmo tom, e por
  isso a cor nunca é o único sinal. O movimento usa `--duracao`, que o tema zera com
  `prefers-reduced-motion`. Evidência: `_frontend/v8/src/componentes/LinhaDoTempo.vue:73`,
  `_frontend/v8/src/componentes/LinhaDoTempo.vue:86`, `_frontend/v8/src/componentes/LinhaDoTempo.vue:455`.
- V8-CMP-052 [implementado] Os componentes do grupo "Dados" aparecem na vitrine pela ilha
  `ds-dados`, com dados fixos e fictícios e sem requisição, na seção própria "Dados" (D9,
  `ds.md`, V8-DS-019). Evidência: `_frontend/v8/src/core/ilhas.js:11`,
  `_templates/v8/v8/partials/ds/dados.html:2`.
- V8-CMP-053 [implementado] `IntervaloDeAnos` escolhe um período de anos num domínio (`min`, `max`
  e o ano de `hoje`): atalhos "Tudo", "10 anos", "5 anos", "2 anos" e "Ano corrente", contados do
  ano de hoje e limitados ao domínio, e um `Deslizante` de anos com o texto do intervalo. O
  v-model é `[primeiro, ultimo]`, e `null` vale como o domínio inteiro; o atalho marcado vem do
  `v-model:atalho` ou, sem ele, do próprio intervalo. `update:modelValue` acompanha o arraste, e
  `confirmar` sai ao escolher um atalho e ao soltar o deslizante, que avisa o fim do arraste pelo
  evento `confirmar` (o `valueCommit` do Reka). A regra dos atalhos fica num módulo de funções
  puras, que a `LinhaDoTempo` também usa (D14). Evidência: `_frontend/v8/src/componentes/anos.js:6`,
  `_frontend/v8/src/componentes/anos.js:23`, `_frontend/v8/src/componentes/anos.js:49`,
  `_frontend/v8/src/componentes/IntervaloDeAnos.vue:104`, `_frontend/v8/src/componentes/IntervaloDeAnos.vue:114`,
  `_frontend/v8/src/componentes/Deslizante.vue:10`, `_frontend/v8/src/modules/ds/ilhas/DsDados.vue:61`.

### Gráficos

O grupo nasceu nos painéis do transferegov (`docs/specs/transferegov/paineis.md`), a primeira
tela do v8 com gráfico. O ECharts é a biblioteca única de gráficos do v8 (decisão do responsável
de 2026-12-03, no levantamento do transferegov). As dúvidas D10 a D12 foram decididas em
2026-12-04 pela recomendação, por delegação do responsável.

- V8-CMP-060 [implementado] `Grafico` fica em `src/componentes/Grafico.vue` e importa o ECharts por
  partes (`echarts/core`, os gráficos de barra, linha, pizza, funil e radar, os componentes de grade, dica,
  legenda e acessibilidade, e o renderizador SVG), numa peça própria que os testes podem trocar
  (D10). Evidência: `_frontend/v8/src/componentes/graficos/motor.js:8`,
  `_frontend/v8/src/componentes/graficos/motor.js:11`.
- V8-CMP-061 [implementado] Atalhos por tipo: `tipo` (`barras`, `linhas`, `rosca`, `funil` ou `radar`), `categorias`,
  `series` (`{ nome, valores, tipo?, eixo?, cor? }`), `empilhado`, `horizontal`, `formato` (`moeda`,
  `quantidade` ou `percentual`) e `formatoSecundario` montam o `option`. Uma série pode trocar de
  tipo (barra com linha) e usar o segundo eixo (`eixo: 1`), com o formato secundário. O `opcao`
  recebido é mesclado por cima, para os casos ricos. A montagem é uma função pura, testada sem
  navegador. Evidência: `_frontend/v8/src/componentes/graficos/opcao.js:342`,
  `_frontend/v8/src/componentes/graficos/opcao.js:288`.
- V8-CMP-062 [implementado] As cores saem dos tokens do tema em vigor (`--cor-texto`, `--cor-borda`,
  `--cor-superficie` e a paleta), sem cor literal nem token novo (D11). A paleta começa pelas cores
  de matiz distinto, com um só azul (`--cor-primaria`, `--cor-sucesso`, `--cor-aviso`,
  `--cor-perigo` e `--cor-texto-suave`), e só depois traz os outros azuis do tema (`--cor-info`,
  `--cor-realce` e `--cor-primaria-forte`) (D13). A série pode pedir um desses tokens pelo nome
  (`cor`). O gráfico é refeito quando o tema ou o modo da página mudam. Evidência:
  `_frontend/v8/src/componentes/graficos/opcao.js:9`,
  `_frontend/v8/src/componentes/graficos/opcao.js:22`,
  `_frontend/v8/src/componentes/graficos/opcao.js:292`, `_frontend/v8/src/componentes/Grafico.vue:74`.
- V8-CMP-063 [implementado] O gráfico acompanha o tamanho do contêiner, é descartado ao desmontar e
  tem um rótulo acessível (`rotulo`) e a descrição gerada pelo módulo de acessibilidade do
  ECharts (`aria`). A legenda e os rótulos dos eixos cabem na área, medidos na fonte em vigor: a
  grade desce conforme as linhas da legenda, e o rótulo de categoria longo é truncado (e girado,
  no eixo deitado), com o nome inteiro na dica. Quem usa o componente deve dar os números também
  em texto ou tabela: a cor não é o único sinal (D12). Evidência: `_frontend/v8/src/componentes/Grafico.vue:5`,
  `_frontend/v8/src/componentes/Grafico.vue:131`, `_frontend/v8/src/componentes/Grafico.vue:150`,
  `_frontend/v8/src/componentes/graficos/opcao.js:359`, `_frontend/v8/src/componentes/graficos/opcao.js:361`, `_frontend/v8/src/componentes/graficos/opcao.js:94`, `_frontend/v8/src/componentes/graficos/opcao.js:330`, `_frontend/v8/src/componentes/graficos/opcao.js:330`.
- V8-CMP-064 [implementado] O componente não faz requisição e não renderiza HTML recebido: rótulos e
  valores entram como texto, e a dica é montada pelo ECharts, que escapa os nomes, com os valores
  formatados pelo componente. Evidência: `_frontend/v8/src/componentes/graficos/opcao.js:132`.
- V8-CMP-065 [implementado] `Grafico` aparece na vitrine pela ilha `ds-graficos`, na seção própria
  "Gráficos" (`ds.md`, V8-DS-020), com dados fixos e fictícios: barras empilhadas, linha, rosca,
  um Pareto com o acumulado no segundo eixo, funil, radar e uma carta de controle com faixas e
  pontos em destaque. Evidência: `_frontend/v8/src/core/ilhas.js:12`,
  `_templates/v8/v8/partials/ds/graficos.html:2`, `_frontend/v8/src/modules/ds/ilhas/DsGraficos.vue:49`.
- V8-CMP-066 [implementado] `tipo="funil"` desenha a primeira série como funil, com as etapas na
  ordem das categorias (sem reordenar), a largura proporcional ao valor (de 0 ao maior), uma só
  cor (a da série ou a primeira da paleta) e, ao lado de cada etapa, o rótulo com o valor e a
  parte da primeira etapa. Sem legenda; a dica traz o valor formatado. Nasceu na sala de situação
  do transferegov (`docs/specs/transferegov/sala-de-situacao.md`, D9). Evidência:
  `_frontend/v8/src/componentes/graficos/opcao.js:154`.
- V8-CMP-067 [implementado] `tipo="radar"` desenha um eixo por categoria e uma área por série, nas
  cores da paleta, com a legenda quando há mais de uma série. Cada eixo vai de `minimo` (ou 0) a
  `maximo` ou, sem ele, ao maior valor das séries naquele eixo. Com o tamanho da área, o radar
  fica abaixo da legenda, com espaço para os nomes dos eixos. Quem usa o radar com unidades
  diferentes nos eixos manda os valores já em escala comum (D9 da sala de situação). Evidência:
  `_frontend/v8/src/componentes/graficos/opcao.js:196`.
- V8-CMP-068 [implementado] Nos tipos com eixos, `faixas` (`[{ nome, inferior, superior, cor?,
  degraus? }]`) desenha faixas preenchidas atrás das séries, de `inferior` a `superior` em cada
  categoria, em degraus quando pedido, fora da dica e com uma entrada só na legenda; uma série
  aceita `destaques` (`[{ indice, cor? }]`, pontos maiores na cor do token, perigo sem ela) e
  `tracejado`; `minimo` e `maximo` fixam o eixo de valor. Juntos, montam a carta de controle.
  Evidência: `_frontend/v8/src/componentes/graficos/opcao.js:242`,
  `_frontend/v8/src/componentes/graficos/opcao.js:274`,
  `_frontend/v8/src/componentes/graficos/opcao.js:292`,
  `_frontend/v8/src/componentes/graficos/opcao.js:330`, `_frontend/v8/src/componentes/Grafico.vue:74`.

### Mapas

Um mapa com áreas coloridas sobre o mapa de fundo do portal. Nasceu na tela do zoneamento
(`docs/specs/zoneamento/tela.md`, ZON-TEL-010 a 033), que decidiu o fundo e as bibliotecas, e não sabe
nada dela: recebe as áreas por props.

- V8-CMP-070 [implementado] `Mapa` fica em `src/componentes/Mapa.vue`. A MapLibre GL, o leitor de PMTiles e
  o estilo do Protomaps entram só pela peça `mapas/motor.js`, importada quando o mapa é montado e que os
  testes podem trocar. Evidência: `_frontend/v8/src/componentes/Mapa.vue:100`, `_frontend/v8/src/componentes/mapas/motor.js:4`.
- V8-CMP-071 [implementado] O fundo é um arquivo só, em `src/assets/mapas/`, baixado em pedaços. O mapa abre
  na área escolhida, na `vista` pedida ou no recorte inteiro, e o centro não sai do recorte, lido do
  próprio arquivo. O crédito ao OpenStreetMap, com a data dos dados, fica sempre à vista.
  Evidência: `_frontend/v8/src/componentes/mapas/fundo.js:4`, `_frontend/v8/src/componentes/mapas/motor.js:72`, `_frontend/v8/src/componentes/mapas/geometria.js:58`, `_frontend/v8/src/componentes/Mapa.vue:108`.
- V8-CMP-072 [implementado] `areas` (`[{ id, nome, cor, geometria, pintura? }]`, `MultiPolygon` em longitude e
  latitude) vem com a de maior precedência primeiro, que fica por cima. `pintura` é a parte que a área
  pinta, quando não é toda: nesse caso o contorno sai tracejado. A `escolhida` (`v-model`) ganha contorno
  forte, o resto do mapa escurece, as cores das outras recuam e a câmera a enquadra, descontando a
  `folga` e sem viagem para quem pede menos movimento. `pintar` falso esconde as cores das outras.
  Evidência: `_frontend/v8/src/componentes/mapas/estilo.js:30`, `_frontend/v8/src/componentes/mapas/estilo.js:54`, `_frontend/v8/src/componentes/Mapa.vue:234`.
- V8-CMP-073 [implementado] O clique escolhe a área que aparece pintada no ponto e avisa todas as que estão
  ali, as outras por ordem de precedência (`ponto`); fora das áreas, desfaz a escolha. O nome da área sob o ponteiro aparece como texto,
  nunca como HTML. Evidência: `_frontend/v8/src/componentes/Mapa.vue:243`, `_frontend/v8/src/componentes/Mapa.vue:251`, `_frontend/v8/src/componentes/mapas/geometria.js:24`.
- V8-CMP-074 [implementado] As cores das áreas, do destaque, da sombra e dos nomes saem dos tokens do tema, e o
  mapa é refeito quando o tema ou o modo da página mudam. As ruas e a água são as do estilo do
  Protomaps, claro ou escuro. Cada tipo de zona tem um token próprio, `--cor-zoneamento-*`.
  Evidência: `_frontend/v8/src/componentes/mapas/estilo.js:6`, `_frontend/v8/src/componentes/Mapa.vue:179`, `_frontend/v8/src/css/temas/oficial/tokens.css:117`.
- V8-CMP-075 [implementado] O componente não pede nada a servidor de terceiros nem faz requisição de dados. Sem
  suporte gráfico ou sem o arquivo do fundo, emite `falha`, e quem o usa mostra o conteúdo de outro
  jeito. É descartado ao desmontar. Evidência: `_frontend/v8/src/componentes/Mapa.vue:114`, `_frontend/v8/src/componentes/Mapa.vue:137`, `_frontend/v8/src/componentes/mapas/fundo.js:12`.
- V8-CMP-076 [implementado] `Mapa` aparece na vitrine pela ilha `ds-mapas`, na seção "Mapas" (`ds.md`,
  V8-DS-026), com áreas fictícias, o painel suspenso e o aviso. `embutido` é para o mapa dentro de uma
  página que rola: a roda do mouse só aproxima com Ctrl, e o toque, com dois dedos.
  Evidência: `_frontend/v8/src/modules/ds/ilhas/DsMapas.vue:8`, `_frontend/v8/src/componentes/mapas/motor.js:80`.
- V8-CMP-077 [implementado] No build, as bibliotecas do mapa ficam num pedaço próprio (314 KB comprimidos, medido
  em 2026-12-12), baixado só na tela que tem mapa. O processo de apoio da MapLibre sai como `.js`, porque
  o nginx não entrega `.mjs` como JavaScript. Nada disso, nem o arquivo do fundo, é guardado de antemão
  pelo service worker. Evidência: `_frontend/v8/vite.config.js:191`, `_frontend/v8/vite.config.js:198`, `_frontend/v8/vite.config.js:65`.
- V8-CMP-078 [implementado] `abaixo`, no formato de `areas`, desenha de leve o que havia antes, por baixo e sem
  clique; com `previa`, na cor normal, para ver como o conjunto fica. Por cima de outras, a cor da área é
  mais forte, para não se misturar com a de baixo. O que muda nas props antes do primeiro quadro, como numa
  aba escondida, é aplicado quando o estilo carrega. Evidência: `_frontend/v8/src/componentes/mapas/estilo.js:65`, `_frontend/v8/src/componentes/Mapa.vue:119`.
- V8-CMP-079 [implementado] Com `fixa`, o clique não troca a área escolhida: só avisa as que estão no ponto
  (`ponto`). É para a página em que a área escolhida é o assunto, e há um formulário sobre ela ao lado.
  Evidência: `_frontend/v8/src/componentes/Mapa.vue:245`.

## Requisitos de segurança

- V8-CMP-040 [implementado] Os componentes não renderizam HTML recebido por prop: rótulos e textos
  são interpolados como texto. Item da varredura: 4. Evidência:
  `_frontend/v8/src/componentes/Abas.vue:18`.

## Riscos de segurança

Nenhum risco encontrado nos itens 1 a 7, em 2026-11-22, na revisão do código escrito, nem em
2026-12-03, na do grupo "Dados" (sem requisição, sem HTML recebido, só dados por props), nem em
2026-12-04, na do grupo "Gráficos" (sem requisição, sem HTML recebido nem formatador de dica com
HTML), nem em 2026-12-12, na do grupo "Mapas" (nada de servidor de terceiros, nomes como texto; o único
HTML é o crédito, fixo no código).

## Dúvidas

- D1. Nomes dos componentes. Recomendação: em português, como o resto do v8 (`Abas`, `Sanfona`,
  `Dica`, `MenuSuspenso`, `Selecao`, `CaixaMarcacao`, `GrupoOpcoes`, `Chave`), mantendo `Popover`,
  que não tem nome corrente em português. Alternativa: os nomes do Reka UI em inglês. Decisão
  (2026-11-22): em português.
- D2. Quais primitivas entram agora. Decisão (2026-11-22): o lote essencial desta spec; as demais
  primitivas do Reka UI ficam como prioridade do próximo plano (Fora do escopo).
- D3. Uma spec própria para os componentes. Recomendação: sim, separada de `ds.md`, porque a
  biblioteca vai crescer e não é assunto da página da vitrine. Decisão (2026-11-22): spec própria.

- D4. O que entra em "todo o Reka UI". Decisão (2026-11-22): só as primitivas com visual novo. Ficam
  fora as que duplicam o que o v8 já tem e os utilitários sem visual (Fora do escopo).
- D5. Declarar `@internationalized/date` no `package.json`. Os componentes de data precisam dela
  para ir e voltar do texto ISO, e o Reka UI não a reexporta. Recomendação: declarar a mesma versão
  já instalada (3.12.4), mudando só o `package.json` e o lock. Alternativa: componentes de data com
  v-model nos objetos de data do Reka, sem conversão, o que leva esse tipo para quem usa o
  componente. Decisão (2026-11-22): declarar.
- D6. `Alternador` no formulário. O Toggle do Reka UI 2.11 gera um campo oculto que nunca fica
  marcado, então o valor não iria no envio. Recomendação: um campo oculto próprio no componente,
  que envia o `value` só quando pressionado, como uma caixa de marcação. Alternativa: deixar o
  `Alternador` fora do formulário. Decisão (2026-11-22): campo oculto próprio.
- D7. Nomes dos componentes novos. Recomendação: em português, como os do primeiro lote (tabelas
  acima), mantendo `Avatar`. Decisão (2026-11-22): em português, junto com a D1.
- D8. Formato em que os componentes de data entregam o valor ao código e ao servidor. O usuário
  sempre vê e digita `DD/MM/AAAA`. Recomendação: texto ISO (V8-CMP-030), o mesmo dos formulários do
  Django e da API, e `{ inicio, fim }` para períodos. Alternativas: o texto como o usuário vê, ou os
  objetos de data do Reka. Decisão (2026-11-22): texto ISO.
- D9. Seção própria do grupo "Dados" na vitrine. Uma seção nova exige uma entrada em
  `s_ds.SECOES` e o nome dela no teste de V8-DS-010 (`cmj/v8/tests/test_ds.py`). Até isso, a ilha
  `ds-dados` fica na parcial da seção "Componentes base", com um título "Dados". Recomendação:
  seção própria, "Dados", depois de "Seletores de cor", com a parcial `dados.html` e uma regra
  V8-DS em `ds.md`. Decisão (2026-12-03): a recomendação (V8-DS-019).

- D10. Como carregar o ECharts. Recomendação: por partes, com o renderizador SVG, numa peça
  (`graficos/motor.js`) que o componente usa e os testes trocam; o `vue-echarts` não entra.
  Decisão (2026-12-04, pela recomendação, por delegação do responsável): a recomendação.
- D11. Paleta das séries. Opções: (a) os tokens que o tema já tem; (b) tokens novos de gráfico.
  Recomendação: (a), sem cor nova; um tema que precise de outra paleta cria os tokens depois.
  Decisão (2026-12-04, pela recomendação, por delegação do responsável): (a).
- D12. Acessibilidade. Recomendação: rótulo e descrição do ECharts no componente, e os números em
  texto ou tabela por quem usa, porque a descrição gerada não substitui os dados. Decisão
  (2026-12-04, pela recomendação, por delegação do responsável): a recomendação.
- D14. Intervalo de anos como componente. O responsável pediu, no teste dos painéis do
  transferegov, o limitador de período da linha do tempo também no painel
  (`docs/specs/transferegov/paineis.md`, D11). Opções: (a) extrair os atalhos e o deslizante da
  `LinhaDoTempo` para um componente do grupo "Dados", usado pelos dois; (b) copiar os controles.
  Recomendação: (a). Decisão (2026-12-04, do responsável): (a) (V8-CMP-053).
- D13. Ordem da paleta. No teste dos painéis no navegador, o tema oficial mostrou quatro azuis
  (primária, primária forte, informação e realce), e no modo escuro o realce e a primária forte
  coincidem: séries vizinhas nesses tokens não se distinguem. Opções: (a) um só azul por gráfico,
  com a paleta começando pelas cores de matiz distinto; (b) manter a ordem; (c) tokens novos de
  gráfico, reabrindo a D11. Recomendação: (a). Decisão (2026-12-04, do responsável): (a).

## Fora do escopo

- Primitivas do Reka UI que duplicam o v8: Dialog, AlertDialog e Drawer (a pilha de overlays do v8
  já usa o Dialog), Toast (os toasts do v8) e Form e Field (o `CampoForm` e os erros do Django).
- Utilitários sem visual: ConfigProvider, FocusScope, VisuallyHidden, Primitive, Presence,
  Teleport, Viewport, Collection, DismissableLayer, RovingFocus e Popper.
- Conferir no jsdom a navegação por setas das primitivas: fica para a conferência no navegador.
- Componentes de regra de negócio do projeto: o grupo "Dados" é genérico, e cada módulo o compõe.
- Substituir as classes `v8-*` usadas nas páginas Django por componentes Vue.
