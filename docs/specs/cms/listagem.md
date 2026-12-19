# CMS: listagem de seção

Status: implementado; aprovado pelo responsável em 2026-11-29
Última verificação: 2026-11-29 (commit `562d27749`)
Código principal: `cmj/cms/services/s_listagem.py`, `cmj/cms/views/v_listagem.py`,
`cmj/cms/services/s_caminhos.py`, `_templates/v8/v8/cms/listagem.html`,
`_templates/v8/v8/partials/cms/`
Testes: `cmj/cms/tests/test_listagem.py`
Quando ler: Antes de mexer na lista paginada das notícias de uma seção sem capa ou na marca de
listagem.

Esta é a mini-spec da parte D5 do `roteiro.md`. No portal atual, o endereço de uma seção sem
página de capa mostra a lista das notícias dela, da mais nova para a mais antiga, 24 por
página. No `cms` esse endereço passa a ser atendido no v8: a lista paginada das notícias que o
usuário lê e que têm a marca de aparecer nas listagens.

As seis dúvidas foram decididas pelo responsável em 2026-11-29, todas na opção recomendada ou
na implementada, e todas as regras estão implementadas, com teste. As regras gerais estão em `servicos.md`, CMS-SRV-033, 035 e 114, e em `modelo.md`, CMS-MOD-011.
Os números vêm de medição feita em 2026-11-29 no banco de desenvolvimento, com a sessão em
somente leitura.

## O que os dados mostram

O `cms` tem 262 seções sem página de capa. Pela apresentação e pela tela que as atende hoje:

| Apresentação no `cms` | Tela de hoje | Seções | Parte |
| --- | --- | --- | --- |
| Lista | Listagem em linha | 27 (15 públicas, 12 restritas) | D5 |
| Lista | Transparência (PNTP) | 37 | D15 |
| Lista | Página dos parlamentares | 1 | fora do escopo do `cms` (era a D14) |
| Lista | Mapa do site | 1 | D8 |
| Página de parlamentar | Página de parlamentar | 164 | D13 |
| Galerias, vídeos, áudios, subsite | As telas próprias | 32 | D6, D9 a D12 |

As 39 seções da Transparência, dos parlamentares e do mapa do site foram copiadas com a
apresentação de lista, mas hoje não mostram lista de notícias: cada uma tem a tela dela.

Das 27 seções de lista, 9 têm notícia: `noticias` (10.588), quatro sob `old/old` (de 235 a
322 cada), `institucional/procuradoria-geral` (78), `popup` (15), `old/momento-camara` (14,
restrita) e `transparencia/documentos` (2). As outras 18 abrem hoje uma lista vazia. Nas seções
de lista há 27 páginas institucionais que não são capa: a lista de hoje não as mostra, só as
notícias.

Cinco notícias estão sem a marca de listagem. Hoje elas ficam fora da lista só para o anônimo.

## Escopo

- App que recebe o código: `cmj.cms`. A consulta da lista fica num serviço; a tela, em `views/`,
  com template em `_templates/v8/v8/cms/`.
- Pontos de entrada planejados: o endereço da seção, pelo despachante, com o parâmetro `page`.
- Legado tocado: `_frontend/v8/src/css/temas/oficial/elementos.css` (cartão da lista e
  paginação, que pede rebuild do v8, deixado para o final). O sigad é só lido.
- Fica para depois: a Transparência (D15), a lista de parlamentares (era a D14, fora do escopo do `cms` desde 2026-12-05), o mapa do site (D8),
  as galerias, os vídeos e os áudios (D9 a D11), o subsite (D6), a página de parlamentar (D13),
  o compartilhamento (F7) e as metatags (D25).

## Regras

### Cópia

- CMS-LIS-001 [implementado] A seção que hoje é da Transparência, a da página dos parlamentares e a
  do mapa do site são copiadas com apresentação própria de cada uma, e não mais como lista. A
  apresentação de lista fica só para a seção que hoje mostra a listagem em linha.
  Evidência: `cmj/cms/migrador/transformacao.py::TransformadorDeSecoes`,
  `cmj/cms/models/m_secao.py::Secao.Apresentacao`.

- CMS-LIS-002 [implementado] A seção guarda o destino de redirecionamento que a classe dela tem
  hoje, já conferido: caminho do portal, que o endereço completo do próprio portal também vira,
  ou endereço `http` ou `https`. O destino que não é nem um nem outro, e a marca de item sem
  link, não são copiados.
  Evidência: `cmj/cms/migrador/transformacao.py::TransformadorDeSecoes`,
  `cmj/cms/models/m_secao.py::Secao`.

### Despacho

- CMS-LIS-005 [implementado] O endereço de uma seção sem página de capa tem tipo próprio por
  apresentação. Só o da apresentação de lista é atendido pelo `cms`; os demais continuam com o
  portal atual até a parte deles.
  Evidência: `cmj/cms/services/s_caminhos.py::ResolvedorDeCaminhos._resolver`,
  `cmj/cms/views/v_ligados.py::DespachoDoCms`.
- CMS-LIS-006 [implementado] O endereço de uma seção com página de capa continua abrindo a capa
  (`pagina-institucional.md`, CMS-PIN-031).
  Evidência: `cmj/cms/services/s_caminhos.py::ResolvedorDeCaminhos._resolver`.
- CMS-LIS-007 [implementado] O endereço da seção de lista que tem destino de redirecionamento leva
  a ele, com redirecionamento temporário, como hoje, e a lista não é montada.
  Evidência: `cmj/cms/views/v_listagem.py::SecaoDoCmsView.get`.

### Lista

- CMS-LIS-010 [implementado] A lista tem as páginas do tipo notícia da própria seção que o usuário
  lê e que têm a marca de aparecer nas listagens. As notícias das seções abaixo não entram.
  Evidência: `cmj/cms/services/s_listagem.py::ListaDaSecao`.
- CMS-LIS-011 [implementado] A ordem é da publicação mais nova para a mais antiga; no empate, da
  criada por último para a primeira. A notícia sem data de publicação vai para o fim.
  Evidência: `cmj/cms/services/s_listagem.py::ListaDaSecao.da`.
- CMS-LIS-012 [implementado] A lista é paginada em 24 por página, pelo parâmetro `page`. O tamanho
  da página não vem da requisição.
  Evidência: `cmj/cms/services/s_listagem.py::MontadorDaListagem`,
  `cmj/cms/views/v_listagem.py::SecaoDoCmsView`.
- CMS-LIS-013 [implementado] Página que não é número inteiro positivo, ou que passa da última,
  recebe a resposta de endereço inexistente do v8. A seção sem notícia tem uma página só, vazia.
  Evidência: `cmj/cms/services/s_listagem.py::NumeroDaPagina.de`,
  `cmj/cms/services/s_listagem.py::MontadorDaListagem.montar`.
- CMS-LIS-014 [implementado] A notícia sem endereço canônico não entra na lista.
  Evidência: `cmj/cms/services/s_listagem.py::ListaDaSecao.da`,
  `cmj/cms/services/s_listagem.py::MontadorDaListagem.cartoes`.

### Exibição

- CMS-LIS-020 [implementado] A tela mostra o título da seção, a descrição dela, quando há, a lista
  e a paginação. Sem notícia, mostra o aviso de que não há notícias.
  Evidência: `_templates/v8/v8/cms/listagem.html:8`, `_templates/v8/v8/partials/cms/lista_de_noticias.html:9`.
- CMS-LIS-021 [implementado] Cada notícia aparece como um cartão com a primeira imagem, a data de
  publicação, o título, que é o link para a notícia, a descrição sem marcação e os parlamentares
  ligados, com o avatar e o nome (`noticia.md`, CMS-NOT-012), cada um com o link da página dele
  quando o usuário a lê.
  Evidência: `_templates/v8/v8/partials/cms/cartao.html:2`,
  `cmj/cms/services/s_listagem.py::MontadorDaListagem.cartoes`,
  `cmj/cms/services/s_noticia.py::PrimeiraImagem`.
- CMS-LIS-022 [implementado] A notícia restrita aparece marcada como restrita para quem a lê.
  Evidência: `_templates/v8/v8/partials/cms/cartao.html:5`,
  `cmj/cms/services/s_listagem.py::MontadorDaListagem.cartoes`.
- CMS-LIS-023 [implementado] A paginação tem anterior, próxima, a primeira, a última e as páginas
  vizinhas da atual, com a atual marcada, e os links guardam só o parâmetro `page`.
  Evidência: `cmj/cms/services/s_listagem.py::FaixaDePaginas`,
  `_templates/v8/v8/partials/cms/paginacao.html:3`.
- CMS-LIS-024 [implementado] As seções logo abaixo que o usuário lê aparecem como uma lista de
  links, na ordem delas, com o rótulo ou, sem ele, o título.
  Evidência: `cmj/cms/services/s_listagem.py::MontadorDaListagem.subsecoes`,
  `_templates/v8/v8/cms/listagem.html:12`.
- CMS-LIS-025 [implementado] A trilha é Início, as seções acima que o usuário lê e a seção, por
  último e sem link (`trilhas.md`, CMS-TRI-017).
  Evidência: `cmj/cms/services/s_pagina_tela.py::TrilhaDasSecoes.niveis_da_secao`,
  `cmj/cms/services/s_trilhas.py::TrilhaDaPaginaDoCms.trilha`.
- CMS-LIS-026 [implementado] O título do documento é o da seção; da segunda página em diante, leva
  o número da página.
  Evidência: `cmj/cms/views/v_listagem.py::SecaoDoCmsView.get`.

## Requisitos de segurança

Modelagem feita em 2026-11-29 sobre o endereço da seção, pelos sete itens da varredura de
`docs/specs/README.md`.

- CMS-LIS-030 [implementado] A seção é buscada pelo serviço dela: quem não a lê recebe a resposta de
  endereço inexistente do v8, igual à de endereço que não existe, sem redirecionamento.
  Item da varredura: 1.
  Evidência: `cmj/cms/services/s_listagem.py::LocalizadorDeSecao.secao_de`,
  `cmj/cms/views/v_listagem.py::SecaoDoCmsView.get`.
- CMS-LIS-031 [implementado] A lista e os links das seções abaixo saem pelos serviços da página e da
  seção, com o usuário da requisição. A contagem de páginas é feita sobre a mesma consulta: o
  número de páginas não revela notícia que o usuário não lê. Item da varredura: 1.
  Evidência: `cmj/cms/services/s_listagem.py::ListaDaSecao.da`,
  `cmj/cms/services/s_listagem.py::MontadorDaListagem.subsecoes`.
- CMS-LIS-032 [implementado] O cartão não mostra quem criou ou alterou a notícia nem a data de
  alteração. Do parlamentar saem só o nome parlamentar e a fotografia. Item da varredura: 2.
  Evidência: `_templates/v8/v8/partials/cms/parlamentares.html:8`,
  `cmj/cms/services/s_noticia.py::LigacoesDaPagina.parlamentares_de`.
- CMS-LIS-033 [implementado] Da requisição só é lido o parâmetro `page`, convertido para inteiro
  antes de qualquer consulta. Nenhum valor da requisição entra em filtro, ordenação ou link.
  Item da varredura: 3.
  Evidência: `cmj/cms/services/s_listagem.py::NumeroDaPagina`,
  `cmj/cms/views/v_listagem.py::SecaoDoCmsView.get`.
- CMS-LIS-034 [implementado] Título, descrição e nomes saem com escape; a descrição do cartão, como
  texto sem marcação. Item da varredura: 4.
  Evidência: `_templates/v8/v8/partials/cms/cartao.html:7`,
  `cmj/cms/services/s_listagem.py::MontadorDaListagem.cartoes`.
- CMS-LIS-035 [implementado] A tela faz um número fixo de consultas, qualquer que seja o tamanho da
  seção e a página pedida, e nunca lê mais de 24 notícias (`servicos.md`, CMS-SRV-114).
  Item da varredura: 7.
  Evidência: `cmj/cms/services/s_listagem.py::MontadorDaListagem.montar`,
  `cmj/cms/services/s_listagem.py::MontadorDaListagem.cartoes`.
- CMS-LIS-036 [implementado] A resposta da lista de seção restrita, ou pedida por usuário
  autenticado, não é guardada em cache compartilhado. Item da varredura: 2.
  Evidência: `cmj/v8/views.py::responder_pagina`, `cmj/cms/views/v_listagem.py::SecaoDoCmsView.get`.
- CMS-LIS-037 [implementado] O destino do redirecionamento vem só do registro da seção, conferido na
  cópia, e nunca de valor da requisição. Quem não lê a seção recebe a resposta de endereço
  inexistente, sem o destino. Item da varredura: 3.
  Evidência: `cmj/cms/views/v_listagem.py::SecaoDoCmsView.get`,
  `cmj/cms/migrador/transformacao.py::TransformadorDeSecoes.destino`.

## Desenho

| Peça | Onde | Padrão | Papel |
| --- | --- | --- | --- |
| Apresentações novas e destino | model e migrador | | Transparência, parlamentares e mapa do site deixam de ser lista; a seção guarda o destino de redirecionamento |
| `ResolvedorDeCaminhos` | serviços | Strategy | Tipo da seção sem capa, por apresentação |
| `ListaDaSecao` | serviços | Query Object | As notícias da seção que o usuário lê, na ordem |
| `ListagemPronta`, `CartaoDeNoticia`, `ElosDaPaginacao` | serviços | Value Object | Os dados prontos para o template |
| `MontadorDaListagem` | serviços | Builder | Junta a página pedida, os endereços, as imagens, os parlamentares e as seções abaixo |
| `PrimeiraImagem` | serviços | Repository | A imagem que representa cada notícia: a do primeiro bloco de imagem ou, sem ele, a primeira da primeira galeria |
| `TrilhaDaPaginaDoCms` | serviços | Strategy | No orquestrador, passa a resolver também a trilha da seção |
| `ConferidorDeListagem` | conferência | | Camada `listagem` do `cms_conferir`: a ordem das notícias na primeira, na do meio e na última página de cada seção |
| `ListagemDoCmsView` | views | | Lê `page`, chama o montador e responde |

## Riscos de segurança

Nenhum: a parte só lê o legado (2026-11-29).

## Diferenças esperadas na conferência

- Para o usuário autenticado, a notícia pública sem a marca de listagem aparece na lista de
  hoje e não aparece na do `cms` (`servicos.md`, CMS-SRV-035). São 5 notícias.
- O cartão de hoje tem os botões de compartilhamento, que são da parte F7.
- A seção `old` responde como inexistente no portal atual e abre no `cms`, vazia: ela migra
  como pública por decisão (`migrador.md`, CMS-MIG-053).

## Dúvidas

- D1. Seções copiadas como lista que não são lista (CMS-LIS-001). Opções: (a) criar as
  apresentações de Transparência, de parlamentares e de mapa do site, com migration e versão
  nova do transformador, e a D5 atende só a de lista; (b) manter como está e decidir no código
  pela origem do registro. Recomendação: (a). Decisão (2026-11-29): (a).
- D2. O que a lista mostra (CMS-LIS-010). Opções: (a) só notícias, como hoje; (b) notícias e
  páginas institucionais da seção, o que faria aparecer 27 páginas que hoje não aparecem em
  lista nenhuma. Recomendação: (a). Decisão (2026-11-29): (a).
- D3. O que o cartão mostra (CMS-LIS-021). Hoje ele tem imagem, data, título, fotografias dos
  parlamentares, descrição, um trecho do texto e os botões de compartilhamento. Opções: (a)
  imagem, data, título, descrição e parlamentares com fotografia e nome, sem o trecho do texto e
  sem compartilhamento, que fica para a F7; (b) também o trecho do texto, tirado do primeiro
  bloco de texto. Recomendação: (a). Decisão (2026-11-29): (a).
- D4. Página fora do intervalo (CMS-LIS-013). Opções: (a) endereço inexistente, como hoje; (b)
  redirecionar para a última página. Recomendação: (a). Decisão (2026-11-29): (a).
- D5. Seções de lista sem notícia. Dezoito seções abrem hoje uma lista vazia. Opções: (a) o
  `cms` as atende também, com o aviso de que não há notícias; (b) só é atendida a seção com
  notícia, e as vazias continuam no portal atual. Recomendação: (a). Decisão (2026-11-29): (a).
- D6. Seção de lista que hoje redireciona (CMS-LIS-002 e 007). A decisão ficou para esta parte
  em `navegacao.md`, D4. São 10 seções com destino, 2 delas de lista: `atos-normativos/portarias`
  e `atividade-legislativa`. Opções: (a) a seção guarda o destino e o endereço dela redireciona,
  como hoje; (b) a seção abre a lista dela, e o redirecionamento deixa de existir.
  Recomendação: (a). Decisão (2026-11-29): (a).

## Fora do escopo

- Transparência, lista de parlamentares, mapa do site, galerias, vídeos, áudios, subsite e
  página de parlamentar.
- Compartilhamento, metatags e a capa do portal.
- Busca e filtro dentro da lista.
