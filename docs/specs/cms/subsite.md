# CMS: subsite

Status: implementado; aprovado pelo responsável em 2026-11-29
Última verificação: 2026-11-29 (commit `87ab49534`)
Código principal: `cmj/cms/services/s_subsite.py`, `cmj/cms/services/s_listagem.py`,
`cmj/cms/views/v_subsite.py`, `cmj/cms/views/v_listagem.py`, `_templates/v8/v8/cms/subsite.html`,
`_templates/v8/v8/partials/cms/lateral_do_subsite.html`
Testes: `cmj/cms/tests/test_subsite.py`
Quando ler: Antes de mexer na seção de subsite, na moldura com faixa de capa e tema ou nas notícias
relacionadas.

Esta é a mini-spec da parte D6 do `roteiro.md`. No portal atual, o subsite é uma seção com uma
capa própria: uma faixa colorida com a imagem de capa, o conteúdo da página de capa numa coluna
e, na outra, o texto de apresentação e as notícias relacionadas à seção. No `cms`, as duas
páginas de capa passam a ser copiadas, e o endereço da seção de subsite abre essa tela no v8.

As cinco dúvidas foram decididas pelo responsável em 2026-11-29, todas na opção recomendada, e
todas as regras estão implementadas, com teste. As regras gerais estão em `modelo.md`, CMS-MOD-011 a 013, e em `migrador.md`, CMS-MIG-056. Os
números vêm de medição feita em 2026-11-29 no banco de desenvolvimento, com a sessão em somente
leitura.

## O que os dados mostram

Há 2 seções de subsite, as duas públicas, sob `institucional`, cada uma com uma página de capa:

| Seção | Capa | Blocos da capa | Notícias relacionadas | Notícias da própria seção |
| --- | --- | --- | --- | --- |
| `institucional/egel` | Quem Somos | 29 textos, 10 imagens, 8 galerias, em 21 contêineres | 35 | 9 |
| `institucional/procuradoria-da-mulher` | Procuradoria da Mulher | 6 textos, 4 imagens, em 5 contêineres | 9 | 0 |

As duas capas são as únicas páginas do portal ainda fora do `cms`, além da `tv-cmj/ao-vivo`.
Cada capa guarda no próprio documento um texto em markdown, com a equipe e os contatos. Cada
seção guarda um estilo livre, que não é copiado (CMS-MIG-056): o da Procuradoria da Mulher dá
à faixa de capa um fundo rosa, e o da EGEL esconde a faixa, de modo que a imagem de capa dela
aparece só no conteúdo. As 9 notícias da seção `institucional/egel` já estão
no `cms` e abrem como notícia comum.

A lista de notícias de hoje é a das notícias relacionadas à seção, e não a das notícias da
própria seção, em páginas de 24.

## Escopo

- App que recebe o código: `cmj.cms`. A cópia fica no pacote do migrador; a consulta das
  relacionadas, no serviço da listagem; a tela, em `views/`, com template em
  `_templates/v8/v8/cms/`.
- Pontos de entrada planejados: o endereço da seção de subsite, pelo despachante, com o
  parâmetro `page`; o command e a task do migrador.
- Legado tocado: `_frontend/v8/src/css/temas/oficial/elementos.css` (faixa de capa e colunas,
  que pede rebuild do v8, deixado para o final). O sigad é só lido.
- Fica para depois: o menu próprio do subsite, que hoje não existe; as metatags (D25).

## Regras

### Cópia

- CMS-SUB-001 [implementado] A página com o template de capa de subsite é copiada como página
  institucional, com os blocos dela, como as demais páginas.
  Evidência: `cmj/cms/migrador/origem.py::LeitorDaOrigem.capas`.
- CMS-SUB-002 [implementado] A seção de subsite recebe o tema da lista fechada que corresponde a
  ela, por um acerto decidido, por endereço: `egel` e `procuradoria-da-mulher`. A que não tem
  tema próprio fica com o padrão e, se guarda estilo livre, sai como divergência. O estilo livre
  da classe continua sem ser copiado.
  Evidência: `cmj/cms/migrador/transformacao.py::Acertos`,
  `cmj/cms/migrador/transformacao.py::TransformadorDeSecoes.projetar.pronta`,
  `cmj/cms/migrador/transformacao.py::TransformadorDeSecoes.projetar`.

### Despacho

- CMS-SUB-005 [implementado] O endereço da seção de apresentação subsite tem tipo próprio, com ou
  sem página de capa, e é atendido pela tela de subsite.
  Evidência: `cmj/cms/services/s_caminhos.py::ResolvedorDeCaminhos`,
  `cmj/cms/views/v_ligados.py::DespachoDoCms`.
- CMS-SUB-006 [implementado] O endereço da página de capa redireciona para o da seção, como o de
  toda capa (`pagina-institucional.md`, CMS-PIN-031).
  Evidência: `cmj/cms/services/s_pagina_tela.py::LocalizadorDePagina.endereco_de_exibicao`,
  `cmj/cms/services/s_caminhos.py::ResolvedorDeCaminhos`.

### Exibição

- CMS-SUB-010 [implementado] A tela tem, abaixo da trilha do v8: a faixa de capa, com o título da
  seção e a primeira imagem da página de capa, e duas colunas. Em tela estreita as colunas ficam
  uma sob a outra. Com a imagem na faixa, o título fica só para leitor de tela.
  Evidência: `_templates/v8/v8/cms/subsite.html:6`, `_templates/v8/v8/cms/subsite.html:10`.
- CMS-SUB-011 [implementado] A primeira coluna tem os blocos da capa, menos o texto do próprio
  documento e a imagem que foi para a faixa. No tema sem faixa de imagem, que é o `egel`, a
  imagem fica no conteúdo, como hoje.
  Evidência: `cmj/cms/services/s_subsite.py::MioloDaCapa`,
  `cmj/cms/services/s_subsite.py::MioloDaCapa.de`.
- CMS-SUB-012 [implementado] A segunda coluna tem o texto do próprio documento e, abaixo, as
  notícias relacionadas à seção, com o mesmo cartão e a mesma paginação da listagem de seção
  (`listagem.md`, CMS-LIS-012, 013, 021 e 023).
  Evidência: `_templates/v8/v8/partials/cms/lateral_do_subsite.html:4`,
  `cmj/cms/services/s_subsite.py::MontadorDoSubsite.montar`.
- CMS-SUB-013 [implementado] As notícias relacionadas são as páginas do tipo notícia, de qualquer
  seção, que têm a seção do subsite entre as relacionadas, que o usuário lê e que têm a marca
  de aparecer nas listagens, da mais nova para a mais antiga.
  Evidência: `cmj/cms/services/s_listagem.py::RelacionadasDaSecao`.
- CMS-SUB-014 [implementado] A seção de subsite sem página de capa, ou cuja capa o usuário não lê,
  mostra só o título da seção e as notícias relacionadas.
  Evidência: `cmj/cms/services/s_subsite.py::MioloDaCapa.de`.
- CMS-SUB-015 [implementado] O tema da seção sai como um atributo da tela, com valor da lista
  fechada, e a cor da faixa vem do CSS do v8. Nenhum estilo vem do banco.
  Evidência: `_templates/v8/v8/cms/subsite.html:5`, `cmj/cms/services/s_subsite.py::TemasDeSubsite`.
- CMS-SUB-017 [implementado] A moldura do subsite, que é a faixa, o tema e as duas colunas, não
  depende de onde vêm o conteúdo e as notícias: o miolo e a fonte das notícias são peças
  entregues ao montador, e a lateral, com a apresentação e as notícias, é um parcial que a tela
  de outro tipo de área inclui; cada tela estende o layout do v8 diretamente (V8-TPL-050). Os padrões
  são a página de capa e as notícias relacionadas à seção.
  Evidência: `cmj/cms/services/s_subsite.py::MontadorDoSubsite`, `_templates/v8/v8/cms/subsite.html:14`, `_templates/v8/v8/partials/cms/lateral_do_subsite.html:3`.
- CMS-SUB-016 [implementado] A trilha é Início, as seções acima que o usuário lê e a seção, por
  último e sem link. O título do documento é o da seção.
  Evidência: `cmj/cms/services/s_pagina_tela.py::TrilhaDasSecoes.niveis_da_secao`,
  `cmj/cms/views/v_listagem.py::SecaoDoCmsView.get`.

## Requisitos de segurança

Modelagem feita em 2026-11-29 sobre o endereço da seção, pelos sete itens da varredura de
`docs/specs/README.md`.

- CMS-SUB-020 [implementado] A seção é buscada pelo serviço dela: quem não a lê recebe a resposta de
  endereço inexistente do v8, sem redirecionamento. A capa, os blocos e as notícias saem pelos
  serviços deles, com o usuário da requisição. Item da varredura: 1.
  Evidência: `cmj/cms/services/s_listagem.py::LocalizadorDeSecao.secao_de`,
  `cmj/cms/services/s_subsite.py::MioloDaCapa.de`.
- CMS-SUB-021 [implementado] Da requisição só é lido o parâmetro `page`, convertido para inteiro
  antes de qualquer consulta. Item da varredura: 3.
  Evidência: `cmj/cms/views/v_listagem.py::SecaoDoCmsView.get`.
- CMS-SUB-022 [implementado] O tema só é aceito se estiver na lista fechada; valor de fora dela vira
  o padrão, na cópia e na tela. Nenhum CSS, classe ou atributo de estilo vem do banco ou da
  requisição. Item da varredura: 4.
  Evidência: `cmj/cms/services/s_subsite.py::TemasDeSubsite.de`,
  `cmj/cms/migrador/transformacao.py::Acertos.tema_de_subsite`.
- CMS-SUB-023 [implementado] A tela faz um número fixo de consultas, qualquer que seja o número de
  blocos e de notícias relacionadas, e nunca lê mais de 24 notícias. Item da varredura: 7.
  Evidência: `cmj/cms/services/s_subsite.py::MioloDaCapa.de`,
  `cmj/cms/services/s_listagem.py::MontadorDaListagem`.

## Desenho

| Peça | Onde | Padrão | Papel |
| --- | --- | --- | --- |
| `TemasDeSubsite` | serviços | Registry | Lista fechada de temas e o que cada um muda na moldura |
| Acerto de tema | migrador | | O tema de cada seção de subsite, por endereço |
| `ResolvedorDeCaminhos` | serviços | Strategy | Tipo próprio da seção de subsite, com ou sem capa |
| `RelacionadasDaSecao` | serviços | Query Object | As notícias relacionadas à seção que o usuário lê; é a fonte de notícias padrão |
| `MioloDaCapa` | serviços | Strategy | O miolo padrão: apresentação, blocos e imagem de faixa tirados da página de capa |
| `MolduraDoSubsite`, `MioloPronto`, `SubsitePronto` | serviços | Value Object | Os dados prontos para o template |
| `MontadorDoSubsite` | serviços | Builder | Junta a moldura, o miolo e a página de notícias, com as peças recebidas |
| `SecaoDoCmsView` | views | Template Method | O que toda tela de seção faz: leitura, destino, `page`, endereço canônico |
| `SubsiteDoCmsView` | views | | Chama o montador e responde |

A página de parlamentar (D13) é o segundo uso previsto da moldura: entra com outro miolo, a
ficha do parlamentar, e outra fonte de notícias, as ligadas a ele. O menu próprio e a página
interna dentro da moldura ficam para o levantamento dela.

O texto de apresentação é reconhecido pelo papel de origem do bloco, que é o texto do próprio
documento do sigad. Quando o `cms` ganhar edição (Fase F), esse bloco precisa de uma marca
própria.

## Diferenças esperadas na conferência

- O portal atual não mostra o título da seção na tela do subsite; o v8 o tem na faixa de capa.

## Riscos de segurança

Nenhum: a parte só lê o legado (2026-11-29).

## Dúvidas

- D1. Tema de cada subsite (CMS-SUB-002 e 015). Hoje cada seção tem a faixa dela, num
  estilo livre que não é copiado: rosa na Procuradoria, escondida na EGEL. Opções: (a) a lista fechada ganha um tema por subsite, `egel`
  e `procuradoria-da-mulher`, com a cor de faixa de hoje escrita no CSS do v8; (b) os dois ficam
  com o tema padrão, com a faixa na cor do portal. Recomendação: (a). Decisão (2026-11-29): (a).
- D2. Colunas (CMS-SUB-010 a 012). Opções: (a) duas colunas, como hoje: o conteúdo da capa de
  um lado, o texto de apresentação e as notícias do outro; (b) uma coluna só: faixa, texto de
  apresentação, conteúdo da capa e notícias. Recomendação: (a). Decisão (2026-11-29): (a).
- D3. Quais notícias a tela lista (CMS-SUB-013). Opções: (a) as relacionadas à seção, como hoje
  (35 e 9); (b) as relacionadas e também as da própria seção, o que acrescenta as 9 notícias de
  `institucional/egel` que não estiverem relacionadas. Recomendação: (a). Decisão (2026-11-29): (a).
- D4. Imagem da faixa (CMS-SUB-010 e 011). Hoje é a primeira imagem da capa, mostrada inteira na
  faixa e fora do conteúdo. Opções: (a) como hoje; (b) a faixa só tem o título da seção, e a
  imagem fica no conteúdo. Recomendação: (a). Decisão (2026-11-29): (a).
- D5. Subsite como conceito genérico (CMS-SUB-017), levantada pelo responsável: uma área
  parcialmente isolada, com cara própria, de que a página de parlamentar (D13) também é um caso.
  Opções: (a) moldura única, com miolo e fonte de notícias trocáveis, pronta para a D13
  reaproveitar; (b) tela só para os dois subsites de hoje; (c) trazer já o menu próprio e a
  página interna para a moldura. Recomendação: (a). Decisão (2026-11-29): (a).

## Fora do escopo

- Menu próprio do subsite e páginas internas com a moldura do subsite.
- CSS livre por seção.
- Metatags e compartilhamento.
