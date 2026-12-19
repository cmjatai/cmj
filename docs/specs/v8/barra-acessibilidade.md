# V8: barra de acessibilidade

Status: implementado; aprovado pelo responsável em 2026-11-29
Última verificação: 2026-12-11 (branch `v8-tema-oficial`, sobre o commit `d7c718280`)
Código principal: `_templates/v8/v8/shell/acessibilidade.html`,
`_templates/v8/v8/layouts/_shell.html`, `cmj/v8/services/s_global.py`,
`_frontend/v8/src/core/acessibilidade.js`, `_frontend/v8/src/css/temas/oficial/shell.css`
Testes: `cmj/v8/tests/test_acessibilidade.py`, `_frontend/v8/tests/core/acessibilidade.spec.js`,
`_frontend/v8/tests/core/shell.spec.js`
Quando ler: Antes de mexer na barra de acessibilidade do v8.

Esta é a mini-spec da parte D26 do roteiro do `cms` (`docs/specs/cms/roteiro.md`). O portal
atual tem, no topo de toda página, uma barra de acessibilidade: atalhos para o conteúdo, a
página inicial, a pesquisa e o mapa do site, VLibras, alto contraste, tamanho da letra, fale
conosco e a página sobre acessibilidade. O v8 ganha essa barra, acima da faixa da marca, em
todas as telas com shell, com a aparência da de hoje. O que cada botão faz foi repensado sobre
o que o v8 já tem: temas, modo e cookies de preferência.

As seis dúvidas foram decididas pelo responsável em 2026-11-29, todas na opção recomendada, e
todas as regras estão implementadas, com teste. Em 2026-12-11 a barra foi redesenhada com o topo
novo (D7).

## O que existe hoje

No portal atual (`_templates/v2018/base_accessibility.html` e o módulo `Acessibilidade.js`):

| Item | O que faz hoje | Tecla |
| --- | --- | --- |
| Ir para Conteúdo | Leva ao conteúdo da página | 1 |
| Página Inicial | Leva a `/` | 2 |
| Pesquisa Textual | Leva a `/pesquisar/` | 3 |
| Mapa do Site | Leva a `/mapa-do-site` | 4 |
| A- | Reduz o tamanho da letra do corpo, de 10% em 10%, até 70%; guardado no navegador | 5 |
| A+ | Aumenta o tamanho da letra, de 10% em 10%, até 180% | 6 |
| A | Volta ao tamanho padrão | sem tecla |
| VLibras | Liga e desliga o tradutor para Libras: grava um cookie, recarrega a página, e o servidor passa a incluir o script de `vlibras.gov.br` | 7 |
| Alto Contraste | Liga e desliga uma classe no corpo da página; guardado no navegador | 8 |
| Fale Conosco | Leva a `/fale-conosco` | 9 |
| Acessibilidade | Leva a `/acessibilidade` | 0 |

As teclas são as que a página `/acessibilidade` do portal descreve, conferida em 2026-11-29:
valem com Alt Gr, ou com Ctrl e Alt juntos, mais o número da fileira de cima do teclado. Quem as
atende é um trecho do `Acessibilidade.js`, em qualquer lugar da página, inclusive com o cursor
num campo de texto, onde Alt Gr com número digita um caractere no teclado brasileiro. Os
atributos `accesskey` do HTML da barra não batem com essa tabela e não são a referência.

Em tela estreita a barra vira um botão "Acessibilidade", que abre os itens.

No v8 já existem: o link "Ir para o conteúdo", que só aparece com o foco do teclado; o tema
`contraste`, de alto contraste, com modo claro e escuro, hoje escolhido só na página de temas; e
os cookies de preferência `v8_tema`, `v8_modo` e `v8_sidebar`, lidos pelo Django, que já entrega
a página no estado certo.

## Escopo

- Onde: a região nova `acessibilidade` do `_shell.html`, acima da faixa da marca, nos três
  layouts com shell. O layout `minimal` não tem barra.
- Serviço: `s_global` ganha as preferências novas, lidas dos cookies com lista fechada.
- Pontos de entrada planejados: nenhuma rota nova. Os botões agem no navegador, pelo `shell.js`.
- Componente Vue: nenhum. A barra é HTML do Django.
- Legado tocado: `templates.md`, V8-TPL-020 (a ordem das regiões ganha a barra); `shell.md`,
  V8-SHELL-060 (a faixa deixa de vir logo depois do link de pular); `arquitetura.md`,
  V8-ARQ-004 (cookies de preferência novos).
- Fica para depois: a tela do mapa do site no v8 (D8 do roteiro do `cms`) e a da página de
  acessibilidade, que hoje abrem pelo portal atual, nos mesmos endereços.

## Regras

### Barra

- V8-ACE-001 [implementado] Nos três layouts com shell, a barra de acessibilidade é a primeira região
  da página: fica à esquerda, na barra de serviço, acima da faixa da marca (`shell.md`,
  V8-SHELL-064). Ela sai da tela com a rolagem, como a faixa.
  Evidência: `_templates/v8/v8/layouts/_shell.html:11`.
- V8-ACE-002 [implementado] A barra é um `nav` com o rótulo "Acessibilidade" e tem, nesta ordem: o
  painel dos atalhos, que o botão "Acessibilidade" abre (V8-ACE-009), e os controles, sempre à vista
  (V8-ACE-013): tamanho da letra (A-, A, A+), alto contraste, VLibras e modo escuro
  (`shell.md`, V8-SHELL-041).
  Evidência: `_templates/v8/v8/shell/acessibilidade.html:4`, `_templates/v8/v8/shell/acessibilidade.html:27`.
- V8-ACE-003 [implementado] O link de pular de hoje, que só aparece com o foco do teclado, continua
  sendo o primeiro elemento que recebe foco na página, antes da barra. O painel
  repete o atalho para o conteúdo, como primeiro item, com a tecla 1.
  Evidência: `_templates/v8/v8/layouts/_shell.html:6`, `_templates/v8/v8/shell/acessibilidade.html:9`.
- V8-ACE-004 [implementado] Os atalhos, fale conosco e acessibilidade são links comuns, para os
  mesmos endereços de hoje, e funcionam sem JavaScript.
  Evidência: `_templates/v8/v8/shell/acessibilidade.html:11`.
- V8-ACE-005 [implementado] As teclas de atalho são as que a página de acessibilidade do portal
  descreve: Alt Gr, ou Ctrl e Alt juntos, mais um número da fileira de cima do teclado. 1 a 4
  são os atalhos, 5 reduz a letra, 6 aumenta, 7 é o VLibras, 8 o alto contraste, 9 o fale
  conosco e 0 a página de acessibilidade. O painel diz o número de cada
  um, ao lado do atalho ou na lista das teclas dos controles.
  Evidência: `_frontend/v8/src/core/acessibilidade.js:162`, `_templates/v8/v8/shell/acessibilidade.html:19`.
- V8-ACE-008 [implementado] A tecla de atalho não age enquanto o foco está num campo de texto, numa
  área de edição ou numa caixa de escolha: ali a combinação continua digitando o caractere dela.
  Evidência: `_frontend/v8/src/core/acessibilidade.js:157`.
- V8-ACE-006 [retirada] Em tela estreita a barra ficava recolhida num botão, e em tela larga, sempre
  aberta, com os onze itens por extenso. Substituída por V8-ACE-009 e V8-ACE-013.
- V8-ACE-009 [implementado] Os seis atalhos (conteúdo, página inicial, pesquisa, mapa do site, fale
  conosco e a página sobre acessibilidade) ficam num painel, um `<details>` fechado, que o botão
  "Acessibilidade" abre em qualquer largura, com ou sem JavaScript. O painel fecha como o menu do
  usuário: com um clique fora, ao abrir outro painel do topo e com ESC, que devolve o foco ao
  botão. O atalho para o conteúdo, que não sai da página, também o fecha.
  Evidência: `_templates/v8/v8/shell/acessibilidade.html:5`, `_frontend/v8/src/core/shell.js:25`, `_frontend/v8/src/core/acessibilidade.js:180`.
- V8-ACE-007 [implementado] Sem JavaScript, os botões que dependem dele (VLibras, alto contraste e
  tamanho da letra) não aparecem; os links continuam.
  Evidência: `_frontend/v8/src/css/temas/oficial/shell.css:288`.
- V8-ACE-013 [implementado] Os controles que mudam a página (tamanho da letra, alto contraste, VLibras
  e modo escuro) ficam sempre à vista, fora do painel, em qualquer largura: o ajuste custa um
  toque. Em tela larga têm ícone e nome; abaixo de 64rem, só o ícone, com o nome para o leitor de
  tela. O controle ligado inverte as cores da barra. Com a letra aumentada, a barra quebra em mais
  de uma linha, em vez de sair da tela.
  Evidência: `_templates/v8/v8/shell/acessibilidade.html:35`, `_frontend/v8/src/css/temas/oficial/shell.css:298`, `_frontend/v8/src/css/temas/oficial/shell.css:176`.

### Alto contraste

- V8-ACE-010 [implementado] O botão de alto contraste liga e desliga o tema `contraste` do v8, sem
  recarregar a página, e informa o estado por `aria-pressed`.
  Evidência: `_frontend/v8/src/core/acessibilidade.js:43`.
- V8-ACE-011 [implementado] A escolha fica no cookie `v8_contraste`, separado do cookie do tema. Com
  ele ligado, o Django entrega a página com o tema `contraste`; desligado, com o tema escolhido
  antes, que o botão traz consigo para a volta sem recarregar. A prévia de um tema continua
  mostrando o tema da prévia.
  Evidência: `cmj/v8/services/s_global.py::tema_em_vigor`,
  `_templates/v8/v8/shell/acessibilidade.html:35`.
- V8-ACE-012 [implementado] O alto contraste não muda o modo: claro e escuro continuam valendo, pelo
  botão de modo.
  Evidência: `cmj/v8/services/s_global.py::tema_em_vigor`.

### Tamanho da letra

- V8-ACE-020 [implementado] A+, A e A- mudam o tamanho da letra da página inteira, em passos de uma
  lista fechada, de 87,5% a 150%, sem recarregar. O botão A volta ao tamanho padrão. No primeiro e no
  último passo, o botão que não tem mais para onde ir fica desabilitado.
  Evidência: `_frontend/v8/src/core/acessibilidade.js:82`, `_frontend/v8/src/core/acessibilidade.js:57`.
- V8-ACE-021 [implementado] O passo fica no cookie `v8_fonte`, e o Django entrega a página já com
  ele, em `<html data-fonte>`. Sem cookie, vale o tamanho padrão, e o atributo não é emitido.
  Evidência: `_templates/v8/base_v8.html:3`, `cmj/v8/services/s_global.py::preferencias`.
- V8-ACE-022 [implementado] O tamanho escolhido soma com o zoom do navegador, sem substituí-lo: é
  aplicado sobre o tamanho de letra que o navegador informa.
  Evidência: `_frontend/v8/src/css/temas/oficial/shell.css:68`.

### VLibras

- V8-ACE-030 [implementado] O script do VLibras, que vem de `vlibras.gov.br`, só é carregado depois
  que a pessoa liga o botão. Página aberta com o VLibras desligado não faz requisição nenhuma a
  esse endereço.
  Evidência: `_frontend/v8/src/core/acessibilidade.js:92`.
- V8-ACE-031 [implementado] Ligar grava o cookie `v8_vlibras` e carrega o tradutor na própria
  página, sem recarregar. Com o cookie ligado, o Django marca a página (`<html data-vlibras>`), e
  o script do v8 carrega o tradutor nas páginas seguintes, também no layout sem barra. Desligar
  apaga a escolha e recarrega a página. O botão informa o estado por `aria-pressed`.
  Evidência: `_frontend/v8/src/core/acessibilidade.js:123`, `_templates/v8/base_v8.html:3`.

## Requisitos de segurança

Modelagem feita em 2026-11-29 sobre a barra e os cookies novos, pelos sete itens da varredura de
`docs/specs/README.md`.

- V8-ACE-050 [implementado] Valor de `v8_contraste`, `v8_fonte` ou `v8_vlibras` fora da lista válida
  é ignorado, no Django e no navegador, e nunca chega ao HTML. Item da varredura: 6.
  Evidência: `cmj/v8/services/s_global.py::preferencias`,
  `_frontend/v8/src/core/acessibilidade.js:69`.
- V8-ACE-051 [implementado] O endereço do script do VLibras é fixo no código do frontend, com
  `https`, e não vem de cookie, de atributo da página nem da requisição. O HTML do Django nunca
  traz esse endereço. Item da varredura: 3.
  Evidência: `_frontend/v8/src/core/acessibilidade.js:17`.
- V8-ACE-052 [implementado] Os cookies novos guardam só a preferência, sem dado do usuário, e têm os
  mesmos atributos dos outros cookies de preferência do v8. Item da varredura: 2.
  Evidência: `_frontend/v8/src/core/cookies.js:27`.
- V8-ACE-053 [implementado] A barra não tem dado próprio de um usuário nem depende de permissão: é
  igual para todos. Itens da varredura: 1 e 5.
  Evidência: `_templates/v8/v8/shell/acessibilidade.html:3`.

## Riscos de segurança

Nenhum encontrado nos itens 1 a 7 (2026-11-29). O script do VLibras é de terceiro e roda na
página do portal quando ligado; isso já é assim no portal atual, e a regra V8-ACE-030 reduz a
exposição a quem liga o tradutor.

## Dúvidas

- D1. Teclas de atalho (V8-ACE-005 e 008). Opções: (a) as mesmas de hoje, com Alt Gr ou
  Ctrl e Alt mais o número, como a página de acessibilidade descreve, sem agir quando o foco
  está num campo de texto; (b) as mesmas de hoje, agindo em qualquer lugar, inclusive em campo de
  texto, como o código atual; (c) barra sem teclas de atalho. Recomendação: (a).
  Decisão (2026-11-29): (a).
- D2. Alto contraste (V8-ACE-010 a 012). Opções: (a) o botão liga o tema `contraste` que o v8 já
  tem, por um cookie próprio, e desligar volta ao tema de antes; (b) uma folha de estilo nova, só
  para a barra, como a classe de hoje. Recomendação: (a). Decisão (2026-11-29): (a).
- D3. Tamanho da letra (V8-ACE-020 a 022). Opções: (a) A+, A e A-, em cinco passos, de 87,5% a
  150%, guardados em cookie para a página já chegar no tamanho certo; (b) não ter os botões, e
  deixar o zoom do navegador fazer isso. Recomendação: (a). Decisão (2026-11-29): (a).
- D4. VLibras (V8-ACE-030 e 031). Opções: (a) o script de fora só carrega depois que a pessoa
  liga o botão, e a escolha fica guardada; (b) carregar sempre, em toda página; (c) deixar o
  VLibras fora do v8 por ora. Recomendação: (a). Decisão (2026-11-29): (a).
- D5. Tela estreita (V8-ACE-006). Opções: (a) a barra recolhida num botão "Acessibilidade", como
  hoje; (b) a barra escondida em tela estreita. Recomendação: (a). Decisão (2026-11-29): (a).
- D6. Rolagem (V8-ACE-001). Opções: (a) a barra sai da tela com a rolagem, como a faixa da
  marca, e volta no topo; (b) a barra fica sempre à vista, acima do cabeçalho.
  Recomendação: (a). Decisão (2026-11-29): (a).

- D7. A barra no topo novo. Opções: (a) os controles sempre à vista e os seis atalhos com tecla num
  painel; (b) tudo num painel só; (c) tudo à vista, por extenso, como até aqui. Recomendação: (a): a
  linha fica leve, o ajuste continua a um toque, e tudo continua no HTML, para quem avalia o
  portal. Decisão (2026-12-11): (a). Revê a D5.

## Fora do escopo

- A tela do mapa do site e a da página de acessibilidade no v8.
- Leitor de tela próprio, régua de leitura e outros recursos que o portal atual não tem.
