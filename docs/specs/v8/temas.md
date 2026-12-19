# V8: temas e modos

Status: implementado
Última verificação: 2026-12-12 (branch `v8-capa-recorte`, sobre o commit `dee41b8e3`)
Código principal: `cmj/v8/services/s_global.py`, `_frontend/v8/src/css/app.css`,
`_frontend/v8/src/css/temas/`, `cmj/v8/views.py`
Testes: `cmj/v8/tests/test_temas.py`, `cmj/v8/tests/test_ds.py`,
`_frontend/v8/tests/css/temas.spec.js`, `_frontend/v8/tests/core/fonte.spec.js`,
`_frontend/v8/tests/core/shell.spec.js`, `_frontend/v8/tests/core/global.spec.js`
Quando ler: Antes de mexer em temas, modos claro e escuro, paleta, fonte ou no CSS de um tema.

Tema é o design do v8: cores, fontes, arredondamentos, sombras e, se preciso, regras CSS próprias.
Modo é claro ou escuro. Todo tema tem os dois modos, e os dois são escolhas independentes.

O tema `oficial` é o CSS padrão do v8: a customização do que vem do Tailwind e do Reka UI. Os outros
temas partem dele e só alteram o que quiserem. A lista de temas é fixa no código. Cada navegador
pode escolher um tema da lista, guardado em cookie, e todas as páginas do v8 passam a abrir nele.

```text
_frontend/v8/src/css/
├─ app.css                 Tailwind, @source e um @import por tema, o oficial primeiro
└─ temas/
   ├─ oficial/             index.css, tokens.css e o CSS dos elementos, shell, componentes e overlays
   ├─ verde/               index.css, tokens.css e, opcional, regras.css
   └─ ...
```

## Escopo

- Serviço: `cmj/v8/services/s_global.py` (registro de temas e de modos, preferências, cookie).
- CSS: `_frontend/v8/src/css/app.css` e as pastas de `_frontend/v8/src/css/temas/`.
- Pontos de entrada: `<html data-tema>` em toda página do v8 e as rotas de tema do design system
  (`/v8/ds/temas/`, `/v8/ds/temas/<nome>/` e `/v8/ds/temas/<nome>/usar/`), cujas páginas estão em
  `ds.md`.
- Legado tocado: nenhum. Nada fora de `cmj/v8`, `_templates/v8`, `_frontend/v8` e `docs/` muda.

Regras de outras specs que mudam com esta (D2):

| Spec | Regras | Mudança |
| --- | --- | --- |
| `arquitetura.md` | V8-ARQ-051 | Retirada: os tokens passam a ficar no `tokens.css` de cada tema (V8-TEMA-011) |
| `shell.md` | V8-SHELL-042 | Retirada: substituída pelas regras de cor de cada tema (V8-TEMA-012 e 013) |
| `shell.md` | V8-SHELL-020, 040, 041, 052 | Mesmo comportamento, com "modo" no lugar de "tema": cookie `v8_modo`, atributo `data-modo`, botão `data-v8-acao="modo"` |
| `templates.md` | V8-TPL-013, 016, 021, 041 | `<html>` passa a ter sempre `data-tema`; o botão do cabeçalho passa a ser o de modo |
| `arquitetura.md` | V8-ARQ-004, 023, 067 | Os cookies de preferência passam a ser `v8_tema`, `v8_modo` e `v8_sidebar`; o JSON global ganha `modo` |
| `overlays.md`, `shell.md`, `templates.md` | Evidências em CSS | O CSS do v8 passa para `css/temas/oficial/` |

## Regras

### Tema e modo

- V8-TEMA-001 [implementado] Tema é o design; modo é `claro` ou `escuro`. Todo tema define os dois
  modos. Trocar o tema não muda o modo, e trocar o modo não muda o tema. Evidência:
  `cmj/v8/services/s_global.py::preferencias`, `_frontend/v8/src/core/shell.js:244`.
- V8-TEMA-002 [implementado] Os temas são um registro fixo em `s_global.TEMAS`, de nome para rótulo,
  com `oficial` como padrão. O nome tem só minúsculas, dígitos e hífen, começa por letra e não é o
  nome de um modo. Registro fora dessas regras impede o projeto de subir. Evidência:
  `cmj/v8/services/s_global.py::validar_temas`, `cmj/v8/services/s_global.py::TEMAS`.
- V8-TEMA-003 [implementado] Cada tema do registro tem a pasta `css/temas/<nome>/`, com `index.css`,
  e `app.css` importa os `index.css` na ordem do registro, com o `oficial` primeiro. Não há pasta
  nem import de tema fora do registro. Evidência: `_frontend/v8/src/css/app.css:11`.

### CSS

- V8-TEMA-010 [implementado] `css/temas/oficial/` reúne o CSS padrão do v8: tokens, elementos HTML,
  shell, componentes, overlays e componentes base. Só o oficial declara `@theme` e classes de
  componente. Evidência: `_frontend/v8/src/css/temas/oficial/index.css:5`,
  `_frontend/v8/src/css/temas/oficial/tokens.css:357`.
- V8-TEMA-011 [implementado] Tokens (`--paleta-*`, `--cor-*`, `--z-*`, `--duracao*`, `--curva`,
  `--largura-*`, `--altura-*`, `--raio*`, `--deslocamento-*`, `--desfoque`, `--fonte-*`,
  `--sombra-*`) só são definidos no `tokens.css` de um tema. Camadas e movimento (`--z-*`, `--duracao`, `--curva`) só no oficial.
  Evidência: `_frontend/v8/src/css/temas/oficial/tokens.css:2`.
- V8-TEMA-012 [implementado] Cor literal só existe no `tokens.css` de um tema. Evidência:
  `_frontend/v8/src/css/temas/oficial/tokens.css:2`.
- V8-TEMA-013 [implementado] No oficial, toda `--cor-*` tem valor no modo claro, no escuro e no
  bloco que vale sem modo escolhido, que segue `prefers-color-scheme` sem JavaScript. Evidência:
  `_frontend/v8/src/css/temas/oficial/tokens.css:23`,
  `_frontend/v8/src/css/temas/oficial/tokens.css:193`,
  `_frontend/v8/src/css/temas/oficial/tokens.css:269`.
- V8-TEMA-014 [implementado] Um tema só redefine tokens que existem no oficial, sempre sob
  `:root[data-tema="<nome>"]`. Cor redefinida aparece nos três blocos do tema (claro, escuro e sem
  modo escolhido), para que a cor de um modo não vaze para o outro. Evidência:
  `_frontend/v8/src/css/temas/verde/tokens.css:6`, `_frontend/v8/src/css/temas/terracota/tokens.css:6`.
- V8-TEMA-015 [implementado] As regras CSS próprias de um tema ficam em `regras.css`, na camada
  `temas`, que fica acima de `components` e abaixo de `utilities`. Todo seletor dele começa por
  `:root[data-tema="<nome>"]`. Tema não declara `@theme`, `@import`, `@font-face` nem `@layer` com
  outro nome. Evidência: `_frontend/v8/src/css/temas/contraste/regras.css:5`.
- V8-TEMA-016 [implementado] O `@theme inline` do oficial é o único e expõe ao Tailwind as cores
  semânticas, as fontes e os raios, por `var()`. Com isso as utilities seguem o tema e o modo em
  vigor. A paleta padrão do Tailwind continua fora. Evidência:
  `_frontend/v8/src/css/temas/oficial/tokens.css:357`.
- V8-TEMA-017 [implementado] `font-family` e `box-shadow` fora do `tokens.css` usam token, e
  `border-radius` usa token, `0` ou `50%`. Evidência:
  `_frontend/v8/src/css/temas/oficial/tokens.css:171`,
  `_frontend/v8/src/css/temas/oficial/tokens.css:173`,
  `_frontend/v8/src/css/temas/oficial/shell.css:20`.
- V8-TEMA-018 [implementado] O oficial tem uma paleta própria, a da casa: tokens `--paleta-*`, de valor
  fixo e iguais nos dois modos, com as cores da foto da fachada da Câmara
  (`_frontend/v8/fotos/foto_chao_camara_paisagem.jpg`). São cinco matizes: céu, brise, palmeira,
  areia e ipê, mais o branco das aletas. O tom medido na foto está marcado no arquivo; os outros são
  o mesmo matiz, mais claro ou mais escuro. Só o valor de uma `--cor-*` usa a paleta: CSS,
  componente e template usam a cor semântica (D11). Evidência: `_frontend/v8/src/css/temas/oficial/tokens.css:31`, `_frontend/v8/src/css/temas/oficial/tokens.css:64`.
- V8-TEMA-019 [implementado] O azul do céu é a cor da ação. O laranja do brise é o acento
  (`--cor-acento`, `-forte` para texto e `-suave` para fundo) e marca só o que está acontecendo: a
  página em que a pessoa está, o que está ao vivo, a estreia marcada. A única exceção é a pesquisa
  da capa, com o contorno do campo e o botão no acento (`docs/specs/cms/capa-destaques.md`,
  CMS-CAP-038): nenhum outro botão é laranja (D12). O link sob o ponteiro usa o mesmo matiz, por
  um token próprio (V8-TEMA-030). Em todo tema e nos dois
  modos, texto, ação e estados têm contraste de ao menos 4,5:1 com o fundo deles, e o foco e o
  acento, de ao menos 3:1, calculado no teste. Evidência: `_frontend/v8/src/css/temas/oficial/tokens.css:74`, `_frontend/v8/src/css/temas/oficial/shell.css:1293`.

### Aplicação

- V8-TEMA-020 [implementado] Toda página do v8 sai com `<html data-tema="<nome>">`, sempre com um
  nome do registro: o tema que a página de prévia fixa, senão o do cookie `v8_tema` se estiver no
  registro, senão `oficial`. Evidência: `cmj/v8/services/s_global.py::tema_em_vigor`,
  `cmj/v8/templatetags/v8_tags.py::_preferencias`, `_templates/v8/base_v8.html:3`.
- V8-TEMA-021 [implementado] `#v8-global` informa `tema`, sempre um nome do registro, e `modo`, que
  é `claro`, `escuro` ou `null`. Evidência: `cmj/v8/services/s_global.py::dados_globais`,
  `_frontend/v8/src/stores/GlobalStore.js:25`.
- V8-TEMA-022 [implementado] A prévia de um tema não grava nada: abrir `/v8/ds/temas/<nome>/` não
  cria nem altera cookie. Evidência: `cmj/v8/views.py::DemoClienteView.get`.
- V8-TEMA-023 [implementado] "Usar este tema" é um `POST` que grava `v8_tema` e redireciona para a
  lista de temas, com mensagem. Dali em diante as páginas do v8 abrem nesse tema, naquele navegador.
  Funciona sem JavaScript. Evidência: `cmj/v8/views.py::DemoApiClienteView.put`,
  `_templates/v8/v8/ds/vitrine.html:4`.
- V8-TEMA-024 [implementado] `/v8/ds/temas/` lista os temas do registro, na ordem dele, cada um com
  rótulo, link para a prévia e o botão de usar, e marca o tema em vigor. Evidência:
  `cmj/v8/services/s_ds.py::temas`, `_templates/v8/v8/ds/temas.html:6`.
- V8-TEMA-025 [implementado] Ao carregar a página e ao trocar o modo, `<meta name="theme-color">`
  recebe o valor de `--cor-barra-navegador` em vigor, que cada tema pode redefinir. Evidência:
  `_frontend/v8/src/core/shell.js:244`.
- V8-TEMA-026 [implementado] O v8 tem uma família de letra só, a Archivo (licença livre OFL), num
  arquivo variável de peso e largura servido pelo próprio portal, sem pedido a terceiros. Nos
  títulos ela fica mais larga, pelo token `--fonte-titulo-largura`; no texto, na largura normal.
  Enquanto o arquivo não chega, ou sem ele, vale a fonte do sistema. Um tema pode trocar as fontes
  pelos tokens, mas não declara `@font-face` (V8-TEMA-015) (D10). Evidência: `_frontend/v8/src/css/temas/oficial/tokens.css:11`, `_frontend/v8/src/css/temas/oficial/tokens.css:185`, `_frontend/v8/src/css/temas/oficial/elementos.css:11`.
- V8-TEMA-027 [implementado] O texto corrido das páginas do site para em `--largura-leitura`, cerca de
  80 letras por linha. Imagem, tabela e galeria continuam na largura da página. Evidência: `_frontend/v8/src/css/temas/oficial/elementos.css:159`, `_frontend/v8/src/css/temas/oficial/tokens.css:165`.
- V8-TEMA-028 [implementado] Nenhum arquivo de `src/assets/`, que o build copia inteiro para o
  `dist/`, passa de 2 MiB: acima disso o plugin do service worker interrompe o build. A exceção é
  `src/assets/mapas/`, que ele não guarda (`componentes.md`, V8-CMP-077). A foto
  original fica em `_frontend/v8/fotos/`, fora do que é publicado, e o site usa as versões
  reduzidas de `assets/imgs/`. Evidência: `_templates/v8/v8/partials/cms/capa/abertura.html:15`.
- V8-TEMA-029 [implementado] Grupos que aparecem lado a lado e trocam entre si, como os do Acesso
  Rápido, têm um matiz cada um: `--cor-grupo-1` (céu), `-2` (palmeira) e `-3` (ipê), com o tom suave
  para o fundo (`-suave`) e a cor do texto sobre ele (`--cor-sobre-grupo-*`). O laranja do brise não
  entra, porque tem outro significado (V8-TEMA-019). O nome do grupo está sempre escrito: a cor
  ajuda, mas não informa sozinha. No tema de alto contraste os três são iguais. Evidência: `_frontend/v8/src/css/temas/oficial/tokens.css:81`, `_frontend/v8/src/css/temas/contraste/tokens.css:22`.
- V8-TEMA-030 [implementado] O link sob o ponteiro ou com o foco do teclado muda de cor, e não ganha
  sublinhado (D13). A cor é `--cor-link-ponteiro`, de matiz oposto ao do link, e
  `--cor-link-ponteiro-profunda` sobre fundo escuro: a faixa azul da capa, o rodapé e a faixa do
  parlamentar, que a escolhem por `--v8-link-ponteiro`. Detalhes:
  - a regra vale para todo `a` do `.v8-body`; o componente com cor própria, como o botão e o item de
    menu suspenso, continua respondendo pelo fundo;
  - no menu da topbar, muda a cor do nome, sem barra embaixo; sobre o vidro (`shell.md`,
    V8-SHELL-066), o item ganha também o fundo opaco do topo;
  - em todo tema e nos dois modos, a cor tem ao menos 4,5:1 com o fundo. O terracota, cuja ação já é
    alaranjada, usa um azul; o de alto contraste mantém todo link sublinhado.

  Evidência: `_frontend/v8/src/css/temas/oficial/tokens.css:78`, `_frontend/v8/src/css/temas/oficial/shell.css:38`, `_frontend/v8/src/css/temas/oficial/shell.css:1258`.
- V8-TEMA-031 [implementado] A imagem que é link cresce 5% com o ponteiro em cima, em
  `--duracao-zoom`, sem a caixa nem a página mudarem de tamanho: o link corta a sobra (D14). Vale nos
  cartões de destaque, notícia, vídeo e álbum, na galeria, no bloco de imagem, na transmissão ao vivo
  e nas notícias vizinhas, em que o ponteiro conta no cartão inteiro. A imagem sem link não muda, para
  não prometer um clique. Não acontece em aparelho sem ponteiro que paire nem com
  `prefers-reduced-motion`. Evidência: `_frontend/v8/src/css/temas/oficial/componentes.css:388`, `_frontend/v8/src/css/temas/oficial/elementos.css:317`, `_frontend/v8/src/css/temas/oficial/tokens.css:155`.

## Requisitos de segurança

- V8-TEMA-040 [implementado] Nome de tema só chega ao HTML, ao JSON e ao cookie depois de conferido
  no registro. Cookie com outro valor vale como `oficial`, e as rotas de prévia e de uso existem só
  para os nomes do registro: outro nome responde 404. Itens da varredura: 4 e 6. Evidência:
  `cmj/v8/urls.py::urlpatterns_ds`, `cmj/v8/services/s_global.py::tema_em_vigor`.
- V8-TEMA-041 [implementado] Qualquer pessoa, inclusive anônima, pode usar um tema no próprio
  navegador (D9). A rota aceita só `POST` com CSRF e não grava nada além do cookie, que só muda a
  aparência daquele navegador. Item da varredura: 1. Evidência:
  `cmj/v8/views.py::DemoApiNegadoView`, `cmj/v8/services/s_ds.py::EXIGE_USAR_TEMA`.
- V8-TEMA-042 [implementado] O redirecionamento depois de usar um tema é fixo: `next`, `Referer` e o
  corpo da requisição são ignorados. Item da varredura: 6. Evidência:
  `cmj/v8/views.py::DemoApiNegadoView.get`.
- V8-TEMA-043 [implementado] O cookie `v8_tema` sai com `Path=/` (V8-ARQ-004), `SameSite=Lax`,
  `HttpOnly`, `Secure` fora de DEBUG e um valor do registro. Item da varredura: 6. Evidência:
  `cmj/v8/services/s_global.py::cookie_tema`.
- V8-TEMA-044 [implementado] O trecho do menu em `{% cache %}` não depende do tema, e o CSS de todos
  os temas é o mesmo arquivo estático. Item da varredura: 5. Evidência:
  `_templates/v8/v8/shell/menu.html:6`.

## Riscos de segurança

Nenhum risco encontrado nos itens 1 a 7, em 2026-11-22, na revisão do código escrito.

## Dúvidas

- D1. Nomes de tema e de modo. Até aqui o código chamava o claro e o escuro de "tema" (cookie
  `v8_tema`, `<html data-theme>`). Recomendação: renomear para "modo" (`v8_modo`, `data-modo`) e
  deixar "tema" para o design (`v8_tema`, `data-tema`), porque o v8 só tem a demonstração e o custo
  é o menor possível agora. Quem tinha escolhido o escuro volta uma vez ao padrão do sistema.
  Alternativa: manter `v8_tema` e `data-theme` para o modo e dar outro nome ao design. Decisão
  (2026-11-22): renomear.
- D2. Como registrar as mudanças nas outras specs. Recomendação: V8-ARQ-051 e V8-SHELL-042
  recebem `[retirada]`, substituídas pelas regras V8-TEMA, porque o que elas exigiam (um arquivo
  único de tokens, dois temas) deixa de valer. As demais da tabela do Escopo mantêm o ID e têm texto
  e evidência atualizados, como na D9 de `templates.md`. Decisão (2026-11-22): a recomendação.
- D3. Escolha do tema. Recomendação: lista fixa no código, escolha por navegador em cookie, e sem
  escolha vale o `oficial`. Alternativa: só a prévia, sem escolha. Decisão (2026-11-22): escolha
  por cookie, valendo para todo o v8 naquele navegador.
- D4. O que um tema pode mudar. Recomendação: só tokens. Alternativa: tokens e regras CSS próprias.
  Decisão (2026-11-22): tokens e regras CSS (V8-TEMA-015).
- D5. Onde ficam as pastas. O pedido fala em uma subpasta `oficial` na pasta `css` e em temas que a
  customizam. Recomendação: `css/temas/oficial/` ao lado de `css/temas/<nome>/`, espelhando a URL
  `/v8/ds/temas/<nome>/`. Alternativa: `css/oficial/` e `css/temas/<nome>/`. Decisão
  (2026-11-22): `css/temas/<nome>/`, com o oficial ao lado dos outros.
- D6. Três blocos de cor por tema ou `light-dark()`. Com `light-dark()` cada tema teria um bloco só,
  mas o piso de navegadores sobe para Safari 17.5, Chrome 123 e Firefox 120, e o JavaScript deixa
  de conseguir ler `--cor-barra-navegador` diretamente. Recomendação: três blocos, com teste de
  paridade. Decisão (2026-11-22): três blocos.
- D7. `data-tema` sempre emitido, inclusive com `oficial`. Recomendação: sempre, para o CSS e os
  testes terem um único caso. Alternativa: só quando o tema não é o oficial. Decisão
  (2026-11-22): sempre.
- D8. Temas de exemplo. O pedido trouxe os nomes `tema1`, `tema2` e `tema3`, e o conteúdo exercita
  uma capacidade do mecanismo em cada um: só cores; cores, fonte dos títulos e raios; e alto
  contraste com `regras.css`. Recomendação: manter os três como estão. Alternativas: renomeá-los
  pelo que são, ou deixar só o oficial. Decisão (2026-11-22): renomear para `verde` (Verde),
  `terracota` (Terracota) e `contraste` (Alto contraste), com o mesmo conteúdo.
- D9. Quem pode escolher o tema. Com o design system público (D1 de `ds.md`), as opções eram
  qualquer pessoa, qualquer autenticado ou só superusuário. Recomendação: qualquer pessoa, porque o
  cookie só muda a aparência do próprio navegador, sem dado pessoal nem efeito para outros.
  Decisão (2026-11-22): qualquer pessoa, inclusive anônima.

- D10. Fonte própria. A versão de 2026-11-22 usava só a fonte do sistema, e a aparência mudava de um
  computador para outro. Recomendação: a Archivo, uma família só, hospedada no portal, mais larga
  nos títulos, como o prédio. Alternativa: continuar na fonte do sistema. Decisão (2026-12-11): a
  Archivo.
- D11. Paleta. Pedido do responsável (2026-12-11): a foto da fachada é a inspiração das cores do
  portal. Na implementação, a paleta fica numa camada própria de tokens, e as cores semânticas
  apontam para ela; o fundo é claro e frio, como a nuvem da foto, e não creme, para o laranja
  aparecer só onde informa. O topo do oficial passa a seguir a superfície, e os temas verde,
  terracota e contraste trocam a antiga cor do topo pela cor profunda (`shell.md`, V8-SHELL-064).

- D12. O laranja na pesquisa da capa. Pedido do responsável (2026-12-11), depois de ver na tela: o
  contorno do campo e o botão na cor de acento. A favor: a pesquisa é a tarefa da abertura, e a cor
  a liga aos brises da foto, ao lado. Contra: o acento deixa de dizer uma coisa só. Decisão
  (2026-12-11): o laranja, como exceção única, que o teste cobra; e o acento do modo claro fica um
  tom mais fechado, para o texto branco do botão ter 4,5:1.
- D13. O link sob o ponteiro (V8-TEMA-030). Pedido do responsável (2026-12-12): como padrão, o
  destaque pela mudança de cor, com base no que se sabe de interface, e sem sublinhado. O azul mais
  claro ou mais escuro quase não se percebe, porque o link já é azul e o título, quase preto. O
  laranja da foto é a cor complementar do azul, e o par dos dois é dos que melhor se distinguem no
  daltonismo. Contra: o acento deixa de ser só de "o que está acontecendo"; por isso a cor tem token
  próprio.
- D14. O zoom das imagens (V8-TEMA-031). Pedido do responsável (2026-12-12): um pequeno zoom com o
  ponteiro em cima, sem mexer no tamanho da caixa. Na implementação, só a imagem que é link.

## Fora do escopo

- Guardar o tema no perfil do usuário, no banco.
- Fonte web pedida a outro servidor, e itálico próprio da Archivo: o navegador inclina a letra normal.
- Carregar o CSS de cada tema separadamente: todos vão no mesmo arquivo.
- Rebuild de `dist/`.
