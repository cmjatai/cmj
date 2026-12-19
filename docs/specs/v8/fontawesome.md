# v8: ícones do Font Awesome

Status: implementado; aprovado pelo responsável em 2026-12-06. As dúvidas foram decididas em
2026-12-05, todas na recomendação
Última verificação: 2026-12-05 (commit `33ff9e8fb`)
Código principal: `cmj/v8/services/s_fontawesome.py`, `_frontend/v8/build/fontawesome.mjs`,
`_templates/v8/v8/partials/icone_fa.html`, `_frontend/v8/src/core/IconeFa.vue`
Testes: `cmj/v8/tests/test_fontawesome.py`, `_frontend/v8/tests/build/fontawesome.spec.js`,
`_frontend/v8/tests/core/icone-fa.spec.js`, `_frontend/v8/tests/cms/acesso-rapido.spec.js`
Quando ler: Antes de mexer nos ícones do Font Awesome no v8.

O v8 tem um sprite próprio de 28 ícones, desenhados à mão (`ds.md`, V8-DS-008), e nenhum do
Font Awesome. Mas o conteúdo do portal guarda ícones do Font Awesome: os atalhos copiados do
sigad trazem o nome do ícone como classe do Font Awesome, e por isso a Transparência, os Serviços
e o Acesso Rápido do v8 saíram sem ícone (`docs/specs/cms/transparencia.md`, D7, e
`docs/specs/cms/acesso-rapido.md`, D4). Esta spec traz o Font Awesome para o v8 sem fonte de
ícones e sem script: o desenho do ícone sai do pacote oficial e é escrito no HTML pelo Django.

## Como é hoje

- O v6 usa o pacote de desenhos do Font Awesome 7 com o componente Vue dele, e a biblioteca
  inteira (sólido, regular e marcas) entra no JavaScript (`_frontend/v6/src/main.js:19` a 26). O
  ícone só aparece com JavaScript.
- O v2018 usa o pacote `@fortawesome/fontawesome-free` 7, com a fonte de ícones.
- No `cms`, 57 dos 188 atalhos têm ícone, com nomes de três gerações do Font Awesome: só o nome
  (`fa-info`, `fa-bullhorn`), a família curta (`fas fa-balance-scale`, `fas fa-sitemap fa-fw`) e a
  família longa (`fa-solid fa-gear`, `fa-regular fa-newspaper`, `fa-brands fa-searchengin`).
  Parte dos nomes é de versões antigas e só existe hoje como apelido (`balance-scale`, de
  `scale-balanced`; `info-circle`, de `circle-info`).
- O pacote `@fortawesome/fontawesome-free` 7.3.1 traz, em `metadata/icon-families.json`, o desenho
  de cada ícone (caixa e traçado) e os apelidos, e em `metadata/shims.yml` os nomes do Font
  Awesome 4 com o nome e a família de hoje. São 1.422 desenhos sólidos, 169 regulares e 572 de
  marcas. Um ícone sólido tem cerca de 1 KB como SVG; a fonte da família sólida tem 119 KB, e o
  sprite dela, 876 KB.

## Escopo

- Código: `_frontend/v8` (dependência, passo do build e componente), `cmj/v8` (leitura do arquivo
  gerado, tradução do nome e tag de template) e os cartões do `cms` que mostram atalhos.
- Pede rebuild do v8, que gera o arquivo dos ícones.
- Fica de fora: o menu do cabeçalho, que continua sem ícone (`docs/specs/cms/menu-do-site.md`,
  CMS-MEN-015); a troca dos ícones do sprite do v8; a escolha do ícone pela redação (F3).

## Regras

### Ícones

- V8-FA-001 [implementado] O v8 desenha os ícones do Font Awesome Free, da mesma versão maior do v6 e do
  v2018, a partir do pacote oficial `@fortawesome/fontawesome-free`. Não usa fonte de ícones, nem
  script, nem componente que carregue a biblioteca inteira (D1). Evidência: `_frontend/v8/package.json:21`, `_frontend/v8/build/fontawesome.mjs:76`, `_templates/v8/v8/partials/icone_fa.html:1`.
- V8-FA-002 [implementado] O build do v8 gera, a partir do pacote, os arquivos dos ícones no `dist/`:
  um por família (sólido, regular e marcas), com a caixa e o traçado de cada ícone, e um com os
  apelidos, os nomes do Font Awesome 4, a versão e a atribuição da licença. Os arquivos ficam em
  `dist/v8/fontawesome/` e, como o resto do `dist/`, também saem publicados entre os estáticos,
  sem que nenhuma página os peça (D5). Evidência: `_frontend/v8/build/fontawesome.mjs:43`, `_frontend/v8/build/fontawesome.mjs:76`, `_frontend/v8/vite.config.js:116`, `cmj/settings/frontend.py::V8_FONTAWESOME_DIR`.
- V8-FA-003 [implementado] A tag `v8_fa` escreve o ícone como `<svg>` no HTML, com a classe `v8-icone`
  (o tamanho dos ícones do v8 e a cor do texto), a caixa do desenho e um comentário curto com a
  atribuição da licença (D4). O ícone é decorativo: oculto ao leitor de tela e fora do Tab. Com
  rótulo, leva `role="img"` e o rótulo. Evidência: `cmj/v8/templatetags/v8_tags.py::v8_fa`, `_templates/v8/v8/partials/icone_fa.html:1`, `cmj/v8/services/s_fontawesome.py::IconePronto.atribuicao`.
- V8-FA-004 [implementado] O nome aceita as formas gravadas hoje: a família longa (`fa-solid`,
  `fa-regular`, `fa-brands`), a curta (`fas`, `far`, `fab`), o `fa` do Font Awesome 4 e o nome sem
  família, procurado no sólido e, sem ele, no regular e nas marcas. Os modificadores (`fa-fw`,
  `fa-lg`, `fa-2xs`, `fa-classic` e os demais) são ignorados, e vale o primeiro nome do texto que
  existe. O nome de hoje e o apelido vêm primeiro, como no CSS do pacote que o v6 e o v2018
  usam; o nome do Font Awesome 4 só vale quando o texto não diz a família e nenhum nome dele existe
  hoje, e então vira o nome e a família que o pacote indica. Evidência: `cmj/v8/services/s_fontawesome.py::TradutorDeNomes.ler`, `cmj/v8/services/s_fontawesome.py::TradutorDeNomes.candidatos`, `cmj/v8/services/s_fontawesome.py::TradutorDeNomes.familias_de`.
- V8-FA-005 [implementado] Nome que não existe, família sem o ícone ou arquivo de ícones ausente não
  desenham nada e não derrubam a tela; o caso fica no log, sem o texto do nome. Evidência: `cmj/v8/services/s_fontawesome.py::ArquivosDeIcones._ler`, `cmj/v8/services/s_fontawesome.py::IconesFontAwesome.icone`.
- V8-FA-006 [implementado] Nas ilhas do Vue, o componente `IconeFa` recebe o desenho já resolvido pelo
  Django, nos dados da ilha (largura, altura e traçado), e desenha o mesmo desenho, com a mesma
  classe e o mesmo tratamento para o leitor de tela. O Vue não lê os arquivos dos ícones nem monta
  HTML. A atribuição da licença fica no HTML da página, escrito pelo Django: o compilador do Vue
  tira os comentários do template. Evidência: `cmj/v8/services/s_fontawesome.py::IconePronto.dados`,
  `_frontend/v8/src/core/IconeFa.vue:1`.
- V8-FA-007 [implementado] Os ícones do shell e da interface continuam no sprite do v8. O Font Awesome
  serve aos ícones que vêm do conteúdo e às telas novas que precisem de um ícone que o sprite não
  tem (D3). Evidência: `_templates/v8/v8/shell/icones.html:1`.

### Onde aparece

- V8-FA-010 [implementado] Os cartões da Transparência e dos Serviços (`docs/specs/cms/transparencia.md`)
  e os do Acesso Rápido, na página dele e na capa (`docs/specs/cms/acesso-rapido.md`), mostram o
  ícone do atalho antes do rótulo, quando o atalho tem um (D2). O cartão é o mesmo das demais telas
  da D15, que mostram o ícone do mesmo jeito. Evidência: `cmj/cms/services/s_transparencia.py::MontadorDaTransparencia.cartao`, `cmj/cms/services/s_acesso_rapido.py::MontadorDoAcessoRapido.grupos`, `_templates/v8/v8/partials/cms/cartao_da_transparencia.html:5`, `_templates/v8/v8/partials/cms/acesso_rapido.html:11`, `_frontend/v8/src/modules/cms/ilhas/AcessoRapido.vue:22`.

## Requisitos de segurança

Modelagem feita em 2026-12-05, pelos sete itens da varredura de `docs/specs/README.md`.

- V8-FA-040 [implementado] O nome do ícone vem do registro, nunca da requisição. Ele é reduzido a uma
  família de lista fechada e a um nome de letras, números e hífen; nada do nome entra no HTML, que
  recebe só o desenho do arquivo gerado do pacote. Itens da varredura: 3 e 4. Evidência: `cmj/v8/services/s_fontawesome.py::TradutorDeNomes.ler`, `_templates/v8/v8/partials/icone_fa.html:1`.
- V8-FA-041 [implementado] O ícone é embutido no HTML: nenhuma requisição a outra origem, nenhum
  script e nenhuma fonte baixada. Item da varredura: 6. Evidência: `_templates/v8/v8/partials/icone_fa.html:1`.
- V8-FA-042 [implementado] Cada arquivo de família é lido uma vez por processo, só quando um ícone dela
  é pedido: com as três famílias, são cerca de 2 MB por processo (1,1 MB do sólido, 0,7 MB das
  marcas e 0,1 MB do regular e dos nomes, medidos em 2026-12-05). Cada ícone acrescenta cerca de
  0,6 KB ao HTML; no Acesso Rápido, o desenho vai também nos dados da ilha. Item da varredura: 7.
  Evidência: `cmj/v8/services/s_fontawesome.py::ArquivosDeIcones.from_settings`,
  `cmj/v8/services/s_fontawesome.py::ArquivosDeIcones._arquivo`.

## Desenho

| Peça | Onde | Padrão | Papel |
| --- | --- | --- | --- |
| Passo `iconesFontAwesome` | `_frontend/v8/build/` e `vite.config.js` | | Gera os arquivos do `dist/v8/fontawesome/` a partir do pacote, no build |
| `NomeDoIcone` | `cmj/v8/services/s_fontawesome.py` | Value Object | A família e o nome, lidos do texto gravado |
| `TradutorDeNomes` | idem | Strategy | Família curta, longa, do Font Awesome 4 ou ausente; apelidos e nomes antigos |
| `ArquivosDeIcones` | idem | Repository | Lê os arquivos gerados, uma família por vez, uma vez por processo; `from_settings()` acha o `dist/` |
| `IconePronto` | idem | Value Object | Largura, altura e traçado do ícone |
| `IconesFontAwesome` | idem | Facade | Do texto gravado ao ícone pronto, ou nenhum |
| `v8_fa` | `cmj/v8/templatetags/v8_tags.py` | | Tag de inclusão, com o parcial `v8/partials/icone_fa.html` |
| `IconeFa.vue` | `_frontend/v8/src/core/` | | O mesmo `<svg>`, a partir do desenho recebido |

Decisões tomadas na implementação, em 2026-12-05, pela opção que seria a recomendada:

- O componente `IconeFa` fica em `src/core/`, com os outros componentes de infraestrutura do v8
  (`IslandHost` e `ZoneOutlet`): ele não é componente base do design system, que fica em
  `src/componentes/` sobre o Reka UI (`componentes.md`, V8-CMP-001).
- O endereço do pacote fica no módulo do passo do build, e não no `vite.config.js`, que segue sem
  citar o Font Awesome (`arquitetura.md`, V8-ARQ-055).
- O nome sem família é procurado no sólido e, sem ele, no regular e nas marcas: assim o nome de
  marca gravado sem `fab` também aparece.
- O arquivo de ícones ausente vale vazio até o processo reiniciar: no dev, os ícones aparecem
  depois do rebuild do v8, que reinicia o ambiente.
- Nenhum teste lê os arquivos do build: uma fixture automática aponta a pasta dos ícones para
  um lugar vazio, e o teste que desenha ícones pede a amostra (`icones_fa`). Assim o resultado
  dos testes não muda com o build feito ou não.
- O `package-lock.json` do v8 ganha o pacote no `npm update` do rebuild, e o squash leva os dois
  arquivos juntos.

## Dúvidas

- D1. Como o Font Awesome entra no v8 (V8-FA-001). Opções: (a) o desenho de cada ícone escrito no
  HTML pelo Django, a partir dos arquivos gerados do pacote no build; (b) a fonte de ícones, como o
  v2018; (c) o componente Vue com a biblioteca inteira, como o v6; (d) outro conjunto de ícones,
  como o Lucide ou o Tabler, com tradução dos nomes gravados. Recomendação: (a): funciona sem
  JavaScript, não baixa fonte, não some quando o visitante força outra fonte e lê os nomes
  gravados. Decisão (2026-12-05): (a).
- D2. Onde o ícone aparece (V8-FA-010). Opções: (a) nos cartões da Transparência, dos Serviços e
  do Acesso Rápido, revendo a D7 de `transparencia.md` e a D4 de `acesso-rapido.md`; (b) em lugar
  nenhum por ora. Recomendação: (a). Decisão (2026-12-05): (a), com Transparência, Acesso Rápido
  e Serviços pedidos pelo responsável.
- D3. O sprite do v8 (V8-FA-007). Opções: (a) continua para o shell e a interface, e o Font
  Awesome serve ao conteúdo e ao que o sprite não tem; (b) o sprite é trocado pelo Font Awesome.
  Recomendação: (a). Decisão (2026-12-05): (a).
- D4. Atribuição da licença dos ícones, CC BY 4.0 (V8-FA-003). Opções: (a) um comentário curto em
  cada ícone, como nos arquivos do pacote; (b) só uma menção numa página de créditos.
  Recomendação: (a). Decisão (2026-12-05): (a).

- D5. Publicação dos arquivos gerados (V8-FA-002), levantada na revisão. Opções: (a) ficam no
  `dist/v8/fontawesome/` e saem publicados entre os estáticos, cerca de 1,45 MB que nenhuma página
  pede; (b) são gravados fora das pastas de estáticos, numa pasta versionada só do servidor. São
  dados públicos do pacote, e (b) pede um segundo lugar versionado fora do `dist/`.
  Recomendação: (a). Decisão (2026-12-05, na recomendação): (a).

## Fora do escopo

- Ícone no menu do cabeçalho e no mapa do site.
- Troca dos ícones do sprite do v8.
- Escolha do ícone do atalho pela redação, que vem com as telas de operador (F3).
