# CMS: vídeo e áudio no texto

Status: implementado; aprovado pelo responsável em 2026-11-29
Última verificação: 2026-11-29 (commit `e8e85d4af`)
Código principal: `cmj/cms/services/s_incorporacao.py`, `cmj/cms/migrador/`,
`_templates/v8/v8/partials/cms/blocos.html`
Testes: `cmj/cms/tests/test_incorporacao.py`
Quando ler: Antes de mexer no bloco de incorporação de vídeo e de áudio ou no isolamento do
`iframe`.

Esta é a mini-spec da parte D2 do `roteiro.md`. No portal atual, a redação cola numa parte de
vídeo ou de áudio o código do player (um `iframe`), e a página o exibe como está. No `cms` essa
parte vira um bloco de incorporação, que guarda só o endereço do conteúdo: quem escreve o
`iframe` é a página. Com isso entram no v8 as notícias e as páginas que só esperavam por esse
bloco.

As quatro dúvidas foram decididas pelo responsável em 2026-11-29, todas na opção recomendada,
e todas as regras estão implementadas, com teste. As regras gerais estão em `modelo.md`, CMS-MOD-038 e 039,
em `migrador.md`, CMS-MIG-066 e 126, e em `servicos.md`, CMS-SRV-110. Os números vêm de medição
feita em 2026-11-29 no banco de desenvolvimento, com a sessão em somente leitura.

## O que os dados mostram

Nas notícias e nas páginas institucionais há 512 partes de vídeo e 14 de áudio, em 488
documentos:

| O que a parte guarda | Partes |
| --- | --- |
| Código de `iframe` | 509 |
| Nada, só o vínculo com um vídeo do canal ou os dados dele | 16 |
| Outro código, sem `iframe` (uma publicação de rede social) | 1 |

Os endereços dos `iframe` são de sete origens: um serviço de vídeo (488), um de áudio (14) e
outras cinco, com 8 partes ao todo.

Há 4 partes de que não sai endereço: a da publicação de rede social e 3 sem código e sem vídeo
do canal ligado.

Dos 488 documentos, 183 só esperam por este bloco: 169 com vídeo e 14 com áudio, além de texto
e imagem. Os outros 305 têm também galeria ou arquivo e continuam esperando as partes D3 e D4.

## Escopo

- App que recebe o código: `cmj.cms`. A cópia fica no pacote do migrador; a decisão sobre o
  endereço, num serviço; a exibição, numa parcial de `_templates/v8/v8/partials/cms/`.
- Pontos de entrada planejados: o endereço da notícia e o da página, que já existem, e o command
  e a task do migrador.
- Legado tocado: `_frontend/v8/src/css/temas/oficial/elementos.css` (proporção do player, que
  pede rebuild do v8, deixado para o final). O sigad e o app de vídeos são só lidos.
- Fica para depois: a página de vídeo do espelho do canal e a galeria de vídeos (D10); a lista
  de áudios e a rádio (D11).

## Regras

### Cópia

- CMS-INC-001 [implementado] É copiada a notícia ou a página cujo conteúdo é só texto, imagem,
  vídeo e áudio. A que tem galeria ou arquivo continua esperando a parte dela.
  Evidência: `cmj/cms/migrador/origem.py::LeitorDaOrigem`,
  `cmj/cms/migrador/origem.py::LeitorDaOrigem.capas`.
- CMS-INC-002 [implementado] A parte de vídeo ou de áudio vira bloco de incorporação, com o título e
  a descrição dela e o endereço do conteúdo.
  Evidência: `cmj/cms/migrador/transformacao.py::TransformadorDePagina`.
- CMS-INC-003 [implementado] O endereço é o `src` do primeiro `iframe` do código colado. Nada mais
  do código é aproveitado: nem atributos, nem marcação em volta.
  Evidência: `cmj/cms/services/s_incorporacao.py::LeitorDeIframe`,
  `cmj/cms/services/s_incorporacao.py::EnderecosDeIncorporacao.do_codigo`.
- CMS-INC-004 [implementado] Sem `iframe` no código, o endereço vem do vídeo do canal ligado à parte
  ou ao documento, pelo vínculo de vídeo ou pelo identificador guardado nos dados dela. O bloco
  aponta o registro do vídeo quando o vínculo existe.
  Evidência: `cmj/cms/migrador/transformacao.py::TransformadorDePagina`,
  `cmj/cms/migrador/origem.py::LeitorDaOrigem._citacoes`,
  `cmj/cms/services/s_incorporacao.py::EnderecosDeIncorporacao.do_video`.
- CMS-INC-005 [implementado] A parte de que não sai endereço `http` ou `https` não vira bloco e sai
  como divergência. A página é copiada sem ela.
  Evidência: `cmj/cms/migrador/transformacao.py::TransformadorDePagina.incorporacao`.
- CMS-INC-006 [implementado] O endereço sem esquema, começado por duas barras, é gravado com
  `https`.
  Evidência: `cmj/cms/services/s_incorporacao.py::EnderecosDeIncorporacao.aceito`.

### Exibição

- CMS-INC-010 [implementado] O bloco de incorporação é exibido como um `iframe` escrito pela página,
  com o endereço do bloco, o título como rótulo acessível, carregamento adiado e tela cheia
  permitida. O título e a descrição aparecem acima dele, como hoje.
  Evidência: `_templates/v8/v8/partials/cms/blocos.html:15`,
  `cmj/cms/services/s_pagina_tela.py::MontadorDaPagina._bloco`.
- CMS-INC-011 [implementado] O player ocupa a largura do texto, na proporção de vídeo. O de um
  serviço de áudio conhecido usa uma faixa baixa, e o de um serviço que incorpora uma página
  para ler ou preencher, como um formulário, uma área alta. As duas listas de serviços ficam
  num lugar só, no código.
  Evidência: `cmj/cms/services/s_incorporacao.py::FormatoDeIncorporacao`,
  `_frontend/v8/src/css/temas/oficial/elementos.css:196`.
- CMS-INC-012 [implementado] O `iframe` é o único elemento do `cms` que carrega conteúdo de outra
  origem, e existe só neste bloco. A política de HTML do `cms` continua sem aceitar `iframe` em
  texto. A exceção é a miniatura do vídeo do canal, uma imagem de host de lista fechada
  (`videos.md`, CMS-VID-032).
  Evidência: `_templates/v8/v8/partials/cms/blocos.html:20`,
  `cmj/cms/services/s_html.py::PoliticaDeHtml.from_settings`.

## Requisitos de segurança

Modelagem feita em 2026-11-29 sobre a cópia e a exibição, pelos sete itens da varredura de
`docs/specs/README.md`.

- CMS-INC-020 [implementado] O endereço gravado é sempre `http` ou `https`, com host. `javascript:`,
  `data:`, endereço relativo e qualquer outro esquema não viram bloco. Item da varredura: 4.
  Evidência: `cmj/cms/services/s_incorporacao.py::EnderecosDeIncorporacao.aceito`.
- CMS-INC-021 [implementado] O `iframe` sai com o endereço escapado como atributo e com isolamento:
  o conteúdo incorporado roda os próprios scripts, abre tela cheia e envia formulário dentro do
  próprio quadro, mas não navega a página do portal nem abre janela de aviso nela. Item da varredura: 4.
  Evidência: `_templates/v8/v8/partials/cms/blocos.html:20`.
- CMS-INC-022 [implementado] Nada do código colado é executado nem exibido como marcação: `script`,
  manipulador de evento, `srcdoc` e o que estiver fora do `src` são descartados.
  Item da varredura: 4.
  Evidência: `cmj/cms/services/s_incorporacao.py::LeitorDeIframe`.
- CMS-INC-023 [implementado] A cópia não pede nada ao endereço incorporado nem a serviço externo.
  Item da varredura: 5.
  Evidência: `cmj/cms/migrador/origem.py::LeitorDaOrigem._citacoes`.
- CMS-INC-024 [implementado] O bloco segue a leitura da página: quem não lê a página não recebe o
  endereço. Item da varredura: 1.
  Evidência: `cmj/cms/services/s_leitura.py:133`.

## Desenho

| Peça | Onde | Padrão | Papel |
| --- | --- | --- | --- |
| `EnderecoDeIncorporacao` | serviços | Value Object, com extrator | Tira o endereço de um código colado e diz se ele serve |
| `FormatoDeIncorporacao` | serviços | Strategy | Proporção de vídeo ou faixa de áudio, pelo host |
| Transformação da parte | migrador | Strategy | Parte de vídeo ou de áudio para a projeção do bloco |
| Parcial do bloco | templates | | O `iframe` escrito pela página |

## Riscos de segurança

Nenhum: a parte só lê o legado (2026-11-29).

## Dúvidas

- D1. Isolamento do `iframe` (CMS-INC-021). Opções: (a) `sandbox` com scripts, mesma origem do
  próprio conteúdo, formulário dentro do quadro, tela cheia e janelas novas, sem permissão de
  navegar a página do portal;
  mais `referrerpolicy` restrita; (b) sem `sandbox`, como hoje. Com (a), os players de vídeo e
  de áudio funcionam, e uma página incorporada mal-intencionada não consegue redirecionar o
  portal. Recomendação: (a). Decisão (2026-11-29): (a). Na conferência apareceu uma página
  que incorpora um formulário (a pesquisa de satisfação): o envio de formulário dentro do
  quadro foi permitido, porque sem ele o formulário não funciona, e não afeta a página do
  portal.
- D2. Parte sem `iframe` (CMS-INC-005). Uma parte guarda o código de uma publicação de rede
  social, que depende de um script da própria rede. Opções: (a) não vira bloco e sai como
  divergência, para a redação trocar pelo `iframe`; (b) aceitar esse código, o que pede executar
  script de terceiro na página. Recomendação: (a). Decisão (2026-11-29): (a).
- D3. Origens do endereço. A decisão de 2026-11-28 foi aceitar `iframe` de qualquer origem.
  Opções: (a) manter: qualquer host, desde que `http` ou `https`; (b) lista de hosts aceitos.
  Recomendação: (a), que é a decisão já tomada; o isolamento da D1 é o que protege a página.
  Decisão (2026-11-29): (a), sem lista de hosts.
- D4. Estatísticas do vídeo. Na parte sem código, o portal atual mostra o player do canal com
  visualizações e curtidas. Opções: (a) no v8, só o player; as estatísticas ficam para a página
  de vídeo, na D10; (b) mostrar também aqui. Recomendação: (a). Decisão (2026-11-29): (a).

## Fora do escopo

- Página e galeria de vídeos do canal, transmissão ao vivo e rádio.
- Edição do bloco: o `cms` está em somente leitura.
- Bloco de arquivo e de galeria.
