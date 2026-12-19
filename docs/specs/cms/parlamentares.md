# CMS: lista de parlamentares

Status: desejado; fora do escopo do `cms` desde 2026-12-05, por decisão do responsável (adiada
em 2026-11-30). Guardada como referência para a reformulação de `sapl/parlamentares`: nada
desta spec é implementado no roteiro do `cms`, e as dúvidas ficam sem decisão
Última verificação: 2026-11-30 (commit `cffd3833e`)
Código principal: a criar
Testes: a criar
Quando ler: Antes de reformular a lista de parlamentares; o `cms` deixou a lista fora do escopo, e
esta spec é referência.

Esta era a mini-spec da parte D14 do `roteiro.md`, retirada do escopo do `cms` em 2026-12-05.
No portal atual, `/parlamentar` mostra os parlamentares de uma legislatura. No `cms`, a seção
`parlamentar` já existe, com a apresentação de lista de parlamentares, mas o endereço dela
continua atendido pelo portal atual.

Por decisão do responsável (2026-11-30), a tela não é do `cms`: é do sistema legislativo, com a
regra num serviço de `sapl.parlamentares` e a tela no v8, descritas em
`docs/specs/parlamentares/lista-por-legislatura.md`. Ao `cms` cabem três coisas: entregar o
endereço da seção a essa tela, dizer o endereço da página de cada parlamentar e dar a trilha.

As regras do despachante estão em `despachante.md`; as das telas de seção e da trilha, em
`listagem.md`; as da página do parlamentar, em `parlamentar.md`. Os números vêm de medição feita
em 2026-11-30 no banco de desenvolvimento, com a sessão em somente leitura.

## O que os dados mostram

- Há uma seção de apresentação lista de parlamentares, `parlamentar`, pública, sem página de
  capa e sem destino de redirecionamento. O despachante resolve o endereço dela como
  `secao:parlamentares`, que não está ligado.
- As 164 seções de página de parlamentar ficam abaixo dela, todas com o parlamentar apontado.
- Dos 171 parlamentares com algum mandato, 164 têm seção; os 10 da legislatura atual têm.
- Hoje o despachante só conhece telas do próprio `cms`, e o v8 só importa o `cms` no módulo das
  rotas da troca de portal.

## Escopo

- App que recebe o código: `cmj.cms`: o registro de telas de fora, a tela que adapta a seção, a
  fonte da porta de páginas de parlamentar e o registro dela na inicialização do app.
- Pontos de entrada planejados: o endereço da seção de apresentação lista de parlamentares,
  pelo despachante, com os parâmetros `l` e `sl`, que só a tela de fora lê.
- Legado tocado: `cmj/v8/urls_raiz.py`, onde a tela do v8 é registrada. O migrador não muda.
- Fica para depois: a camada de conferência dos dois portais, se a D9 da spec da tela decidir
  por ela; as metatags (D25); o compartilhamento (F7).

## Regras

### Endereço

- CMS-PLS-001 [desejado] O `cms` tem um registro de telas de fora, por tipo de endereço. A tela
  do v8 da lista de parlamentares é registrada nele para o tipo `secao:parlamentares`, no módulo
  das rotas da troca de portal, o único do v8 que importa o `cms`. Evidência: a criar.
- CMS-PLS-002 [desejado] O endereço da seção de apresentação lista de parlamentares, sem página
  de capa, é atendido por uma tela de seção do `cms` que só adapta: busca a seção, trata o
  destino de redirecionamento e o endereço canônico como as demais telas de seção
  (`listagem.md`, CMS-LIS-005 e 007) e entrega a requisição à tela registrada, com o título, a
  descrição, o endereço e a seção, para a trilha. Evidência: a criar.
- CMS-PLS-003 [desejado] Sem tela registrada para o tipo, o endereço continua com o portal
  atual: o tipo não é ligado. O `cms` não importa o serviço legislativo nem conhece `l` e `sl`.
  Evidência: a criar.
- CMS-PLS-004 [desejado] A trilha da tela é Início, as seções acima que o usuário lê e a seção,
  por último e sem link, pelo orquestrador de trilhas, com a seção como registro da tela
  (`listagem.md`, CMS-LIS-025). Evidência: a criar.

### Página de cada parlamentar

- CMS-PLS-010 [desejado] O `cms` registra, na inicialização do app, a fonte da porta de páginas
  de parlamentar do v8. Para uma lista de parlamentares e um usuário, a fonte devolve o
  endereço canônico da seção de cada um, só das seções que o usuário lê. Evidência: a criar.
- CMS-PLS-011 [desejado] O parlamentar sem seção, ou com seção que o usuário não lê, não vem na
  resposta: quem pergunta decide o que fazer, e a tela legislativa leva à ficha do sistema
  legislativo. A regra é a mesma do link do parlamentar na notícia (`noticia.md`, CMS-NOT-012),
  e as duas usam a mesma consulta. Evidência: a criar.

## Requisitos de segurança

Modelagem feita em 2026-11-30 sobre o endereço e a porta, pelos sete itens da varredura de
`docs/specs/README.md`.

- CMS-PLS-030 [desejado] A seção é buscada pelo serviço dela, com o usuário da requisição: quem
  não a lê recebe a resposta de endereço inexistente do v8, antes de a tela de fora ser chamada.
  Item da varredura: 1. Evidência: a criar.
- CMS-PLS-031 [desejado] A fonte da porta lê as seções pelo serviço delas, com o usuário
  informado, e devolve só o endereço: nenhum outro dado da seção nem do parlamentar. Itens da
  varredura: 1 e 2. Evidência: a criar.
- CMS-PLS-032 [desejado] A tela do `cms` não lê parâmetro nenhum da requisição, e o endereço de
  redirecionamento, quando há, vem do registro da seção. O registro de telas de fora é
  preenchido só em código, na montagem das rotas: nenhum valor de requisição, de settings ou do
  banco escolhe a tela. Item da varredura: 3. Evidência: a criar.
- CMS-PLS-033 [desejado] A fonte da porta faz um número fixo de consultas para a lista inteira,
  qualquer que seja o número de parlamentares. A falha da tela de fora é tratada pelo
  despachante como a de qualquer tela do `cms` (`despachante.md`). Item da varredura: 7.
  Evidência: a criar.

## Desenho

| Peça | Onde | Padrão | Papel |
| --- | --- | --- | --- |
| `TelasDeFora` | serviços do despacho | Registry | Por tipo de endereço, a tela de outro app que o atende; nasce vazio |
| Registro da tela do v8 | `cmj/v8/urls_raiz.py` | | `secao:parlamentares` recebe a tela da lista de parlamentares |
| `SecaoComTelaDeFora` | views | Adapter, sobre o Template Method das telas de seção | Busca a seção e entrega a requisição à tela registrada, com título, descrição, endereço e seção |
| `DespachoDoCms` | views | Registry | Liga o tipo ao adaptador só quando há tela registrada |
| `PaginasDeParlamentarDoCms` | serviços | Repository | A fonte da porta: endereço da seção de cada parlamentar que o usuário lê |
| `LigacoesDaPagina` | serviços | Repository | Passa a usar a mesma consulta de endereços da fonte |
| Registro da fonte | `cmj/cms/apps.py` | | Como a fonte de trilha e a de menu |

A porta de páginas de parlamentar é do v8 (`docs/specs/parlamentares/lista-por-legislatura.md`,
PARL-LEG-016): o v8 não importa o `cms`, e o `cms` se registra nela, como já faz com a trilha e
com o menu.

## Riscos de segurança

Nenhum: a parte só lê (2026-11-30).

## Dúvidas

- D1. Como a tela do v8 chega ao despachante (CMS-PLS-001 e 002). Opções: (a) registro de telas
  de fora no `cms`, preenchido no módulo das rotas da troca de portal, e um adaptador de seção
  que chama a tela registrada: o `cms` não conhece a regra legislativa e o v8 continua sem
  importar o `cms`; (b) uma tela de seção do `cms` que importa direto o montador do v8, já que o
  `cms` hoje importa as views do v8: mais curto, mas a tela fica presa ao `cms` e não serve à
  lista `/parl` quando ela migrar. Recomendação: (a).
- D2. O que o adaptador entrega à tela (CMS-PLS-002). Opções: (a) um objeto pequeno e neutro,
  com título, descrição, endereço e o registro para a trilha, sem a tela conhecer o model de
  seção; (b) a própria seção. Recomendação: (a).
- D3. Ligação do tipo (CMS-PLS-003). Opções: (a) o tipo `secao:parlamentares` entra na lista de
  aprovados depois da aprovação visual, como os demais, e só responde havendo tela registrada;
  (b) ligado sempre que houver tela registrada, sem lista de aprovados. Recomendação: (a).

## Fora do escopo

- A regra de quem aparece na lista, a tela e os parâmetros `l` e `sl`: são da spec da tela.
- A página de cada parlamentar, que é da D13.
- A lista `/parl` do sistema legislativo. Quando ela for migrada para o v8, as duas telas viram
  uma só, e a seção `parlamentar` pode ganhar destino de redirecionamento.
