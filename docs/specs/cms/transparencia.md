# CMS: Transparência

Status: implementado; aprovado pelo responsável em 2026-12-04
Última verificação: 2026-12-04 (commit `73f55b201`)
Código principal: `cmj/cms/services/s_transparencia.py`, `cmj/cms/views/v_transparencia.py`,
`cmj/cms/migrador/navegacao.py`, `cmj/cms/conferencia/transparencia.py`
Testes: `cmj/cms/tests/test_transparencia.py`
Quando ler: Antes de mexer nas telas de Transparência, Serviços, Acesso Rápido e Institucional do v8
ou na busca delas.

Esta é a mini-spec da parte D15 do `roteiro.md`. No portal atual, as classes com o template da
Transparência mostram, num painel do v2018, a árvore das classes marcadas a partir da classe da
página: um menu de categorias, uma busca feita no navegador e uma lista de cartões. O mesmo
template serve a Transparência, os Serviços, o Acesso Rápido, o Institucional e as categorias
abaixo deles. No `cms`, essas árvores já são navegações, copiadas a cada execução do migrador
(`navegacao.md`), e as classes viraram seções de apresentação Transparência. Esta parte abre o
endereço dessas seções no v8, com a árvore lida da navegação pronta do usuário e a busca feita no
servidor.

As regras das navegações estão em `navegacao.md`; as da leitura, em `servicos.md`, CMS-SRV-038;
as da trilha das seções, em `trilhas.md`, CMS-TRI-017. O comportamento de hoje vem do
levantamento de legado da Transparência, do Acesso Rápido, dos Serviços e do Acesso à Informação,
guardado fora do `master`, e da leitura do código do portal atual. Os números vêm de medição feita
em 2026-12-04 no banco de desenvolvimento, com a sessão em somente leitura, e das páginas do
portal local abertas como anônimo. As oito dúvidas foram decididas pelo responsável em
2026-12-04: a D1 em (c), junto com a D1 da D17 (`acesso-rapido.md`), e as demais na
recomendação.

## O que os dados mostram

São 38 seções de apresentação Transparência:

| Grupo | Seções | Hoje |
| --- | --- | --- |
| Raízes com árvore | 4: Transparência, Serviços, Acesso Rápido e Institucional | Painel com a árvore da classe |
| Categorias públicas com árvore | 20 | Painel com a árvore da categoria |
| Com destino de redirecionamento | 9 | Redirecionam; uma leva a `/transparencia?categoria=560` |
| Restritas, sem destino | 4 | Endereço inexistente para anônimo |
| Com página de capa | 1, restrita | Abrem a página de capa |

As navegações que alimentam essas telas, como o anônimo as recebe:

| Navegação | Itens | Categorias | Itens finais | Para fora do portal | Com código de transparência |
| --- | --- | --- | --- | --- | --- |
| Transparência | 102 | 15 | 87, de 84 atalhos | 46 | 73 |
| Acesso Rápido | 51 | 3 | 48 | 21 | 29 |
| Serviços | 15 | 3 | 12 | 7 | 2 |
| Institucional | 8 | 0 | 8 | 0 | 0 |

Todas as categorias são itens de primeiro nível que apontam uma seção de apresentação
Transparência, e cada categoria já tem endereço próprio. Uma delas, Convênios e Transferências,
tem destino: o endereço dela leva à raiz da Transparência, e os 3 itens dela só aparecem lá. Na
Transparência, 3 atalhos aparecem em duas categorias. A navegação inteira, de todas as chaves, sai
em 4 consultas.

Nas 24 seções públicas com árvore, os itens finais do `cms` são os mesmos do portal atual, na
mesma ordem, em 20. As 4 diferenças são todas do Acesso Rápido: a página dele sai vazia hoje e
tem 48 itens no `cms`, e as três categorias dele mostram hoje 3, 2 e 2 itens, contra 24, 8 e 16.
Hoje, a página de cada categoria filtra pela marca de serviço da própria classe, e os grupos do
Acesso Rápido são de serviço, enquanto quase todos os itens deles vêm da Transparência, que não
é. A capa atual mostra os 48, em abas.

Os 138 atalhos das quatro navegações:

- 72 têm código de transparência.
- 49 têm ícone, escrito como classe do Font Awesome, que o v8 desenha desde 2026-12-05
  (`docs/specs/v8/fontawesome.md`).
- 18 têm subtítulo. No portal atual, 14 deles têm marcação: quadro de aviso, negrito, itálico,
  quebra de linha e lista. A cópia guardou o subtítulo como texto puro, cortado em 250
  caracteres, e 9 foram cortados; o maior tem 741 caracteres de texto.
- 5 têm descrição, toda em texto simples.
- 56 dos 102 rótulos da Transparência têm acento.

Hoje a busca é feita no navegador, só no título, sem ignorar acentos. A categoria escolhida vai
para o endereço como `?categoria=<número da classe>`. Nenhum texto de página usa esse parâmetro;
o único uso é o destino de Convênios e Transferências, que aponta uma classe que não existe, e o
painel abre a raiz.

Os 7 documentos marcados como PNTP estão em duas seções restritas: 6 em Estrutura Parlamentar e
1 em Estrutura Administrativa, de que ele é a página de capa. Os 7 já são páginas públicas no
`cms`. Nenhum aparece em árvore que o anônimo veja. A seção Planejamento e Prestação de Contas
tem 6 páginas públicas sem a marca, que o painel de hoje não mostra.

Sem o cache, o portal atual faz 309 consultas para montar a árvore da Transparência, 157 para a
do Acesso Rápido e 48 para a dos Serviços. A página guarda a árvore por 7 dias e tem 119 KB na
Transparência e de 86 a 91 KB nas demais.

## Escopo

- App que recebe o código: `cmj.cms`. A escolha da árvore, a busca e a montagem da tela ficam em
  serviços; a tela, em `views/`, com template em `_templates/v8/v8/cms/` e o cartão num parcial
  de `_templates/v8/v8/partials/cms/`.
- Pontos de entrada planejados:
  - o endereço da seção de apresentação Transparência, pelo despachante, com o parâmetro
    `search`;
  - a camada `transparencia` do `cms_conferir`;
  - o command e a task do migrador, cuja cópia muda pela D5 e pela D6.
- Legado tocado:
  - `_frontend/v8/src/css/temas/oficial/elementos.css`, para o menu de categorias, os grupos e o
    cartão, só com tokens existentes; pede rebuild do v8, deixado para o final;
  - `sapl/sanitize.py`, por causa do subtítulo do atalho (D6).

  O sigad é só lido.
- Ligado no despachante: o tipo `secao:transparencia`. Ele abre de uma vez a Transparência, os
  Serviços, o Acesso Rápido, o Institucional e as categorias deles.
- Fica para depois:
  - o painel de Acesso à Informação do cabeçalho (D16);
  - o bloco de Acesso Rápido da capa (D17);
  - a edição das navegações e as telas de operador (F3);
  - a cópia de link e o compartilhamento (F7);
  - o cache para a virada de leitura (F2);
  - as metatags (D25).

## Regras

### Despacho

- CMS-TRA-001 [implementado] O endereço da seção de apresentação Transparência sem página de capa tem
  o tipo `secao:transparencia` e é atendido pela tela da Transparência. A seção com página de
  capa abre a página de capa, como hoje. Evidência:
  `cmj/cms/services/s_caminhos.py::ResolvedorDeCaminhos._resolver`,
  `cmj/cms/views/v_ligados.py::DespachoDoCms`.
- CMS-TRA-002 [implementado] A seção com destino de redirecionamento leva a ele, como as demais seções
  (`listagem.md`, CMS-LIS-007), e quem não lê a seção recebe a resposta de endereço inexistente
  do v8. Evidência: `cmj/cms/views/v_listagem.py::SecaoDoCmsView.get`.
- CMS-TRA-003 [implementado] O tipo é um só para as quatro raízes e para as categorias delas: ligá-lo
  abre todas, sem exceção por endereço. Evidência: `cmj/cms/views/v_ligados.py::DespachoDoCms`.

### Árvore da tela

- CMS-TRA-010 [implementado] A árvore da tela vem da navegação pronta do usuário (`navegacao.md`,
  CMS-NAV-050). Se a seção é a raiz de uma navegação, a árvore é a navegação inteira. Se não é,
  vale o primeiro item que aponta a seção e tem itens abaixo, procurado fora do menu geral, na
  ordem das navegações e da árvore, e a árvore são os itens abaixo dele. Evidência:
  `cmj/cms/services/s_transparencia.py::RaizDaTransparencia`.
- CMS-TRA-011 [implementado] Se a seção fica sem árvore, ou se a árvore sai vazia para o usuário, a
  tela mostra o título e o aviso "Não há itens nesta seção.", sem erro. Evidência: `_templates/v8/v8/cms/transparencia.html:29`.
- CMS-TRA-012 [implementado] Os itens finais aparecem agrupados pela categoria mais próxima, que é o
  item com itens abaixo, na ordem da árvore. Os itens finais logo abaixo da raiz vêm primeiro, sem
  título de grupo. O título de cada grupo é o rótulo da categoria, com link para o alvo dela.
  Evidência: `cmj/cms/services/s_transparencia.py::ConteudoEmArvore`,
  `_templates/v8/v8/partials/cms/transparencia_grupos.html:4`.
- CMS-TRA-013 [implementado] O atalho que está em duas categorias aparece nas duas, cada vez sob a sua.
  Evidência: `cmj/cms/services/s_transparencia.py::ConteudoEmArvore.grupos`.
- CMS-TRA-014 [implementado] A tela tem o menu de categorias da navegação de onde veio a árvore: a
  raiz e as categorias, aninhadas, cada uma com link para o alvo dela. A categoria da tela atual,
  ou a raiz na tela da raiz, sai marcada como a página atual. Em tela estreita, o menu vem antes
  da lista. A categoria cuja seção tem destino leva a ele, como qualquer link para a seção; os
  itens dela aparecem na tela da raiz. Evidência: `cmj/cms/services/s_transparencia.py::MontadorDaTransparencia.menu`, `_templates/v8/v8/partials/cms/transparencia_menu.html:4`.
- CMS-TRA-015 [implementado] A categoria é escolhida pelo endereço, porque cada categoria é uma seção
  com tela própria. A tela não lê o parâmetro `categoria`: o pedido que o traz é atendido como se
  ele não existisse (D2). Evidência: `cmj/cms/views/v_transparencia.py::TransparenciaDoCmsView.get`.
- CMS-TRA-016 [implementado] A trilha é Início, as seções acima que o usuário lê e a seção, por último
  e sem link (`trilhas.md`, CMS-TRI-017). O título da tela e o do documento são o da seção.
  Evidência: `cmj/cms/views/v_listagem.py::SecaoDoCmsView.get`.
- CMS-TRA-017 [implementado] As categorias do Acesso Rápido seguem a regra geral e mostram a árvore
  da navegação dele. O conteúdo principal da tela é trocável por navegação: a árvore é o padrão,
  e a página da raiz do Acesso Rápido mostra o bloco de abas e cartões da D17
  (`acesso-rapido.md`, CMS-ARS-020) (D1).
  Evidência: `cmj/cms/services/s_transparencia.py::ConteudosDaTransparencia`.

### Cartão

- CMS-TRA-020 [implementado] O cartão mostra:
  - o código de transparência, quando há;
  - o rótulo, que é o link para o alvo do atalho;
  - o subtítulo;
  - a descrição.

  Antes do rótulo vem o ícone guardado no atalho, do Font Awesome, escrito como SVG no HTML
  (`docs/specs/v8/fontawesome.md`, V8-FA-010; D7, revista em 2026-12-05). O atalho sem ícone, ou
  com nome que o pacote não tem, fica só com o rótulo. Evidência: `cmj/cms/services/s_transparencia.py::MontadorDaTransparencia.cartao`, `_templates/v8/v8/partials/cms/cartao_da_transparencia.html:4`.
- CMS-TRA-021 [implementado] O subtítulo e a descrição saem só pela tag de HTML do `cms`, que aplica a
  política de HTML. O rótulo e o código saem com escape. Evidência: `_templates/v8/v8/partials/cms/cartao_da_transparencia.html:7`, `cmj/cms/migrador/navegacao.py::TransformadorDeNavegacoes._atalho`.
- CMS-TRA-022 [implementado] O link do cartão leva direto ao alvo do atalho: a seção, a página, o
  caminho do portal ou o endereço externo. Ele não passa pelo endereço antigo da classe, que
  continua redirecionando (`navegacao.md`, CMS-NAV-013). Evidência: `cmj/cms/services/s_navegacao.py::MontadorDeNavegacao._do_atalho`, `_templates/v8/v8/partials/cms/cartao_da_transparencia.html:5`.
- CMS-TRA-023 [implementado] O link para fora do portal abre em outra aba, sem dar à página aberta
  acesso à do portal, como no menu e no mapa do site. Evidência: `_templates/v8/v8/partials/cms/cartao_da_transparencia.html:5`.
- CMS-TRA-024 [implementado] A tela não tem link de operador: nem o de administrar a classe, nem o de
  criar documento, nem o de editar ou de copiar o link do cartão (D8). Evidência: `_templates/v8/v8/partials/cms/cartao_da_transparencia.html:3`.

### Busca

- CMS-TRA-030 [implementado] A tela tem um formulário de busca enviado por GET, no parâmetro `search`,
  o mesmo de hoje, sem script: a resposta é a própria tela com o resultado (D3).
  Evidência: `_templates/v8/v8/cms/transparencia.html:7`.
- CMS-TRA-031 [implementado] A busca procura nos itens finais da árvore da tela: na tela da raiz, na
  navegação inteira; na de uma categoria, só nela. Os campos procurados são o rótulo, o
  subtítulo, a descrição sem marcação e o código de transparência. O texto é dividido em
  palavras, sem acento e sem diferença de maiúsculas, e todas as palavras têm de aparecer, como na
  busca textual padrão do projeto (D4). Evidência:
  `cmj/cms/services/s_transparencia.py::ItemComAsPalavras`,
  `cmj/cms/services/s_transparencia.py::MontadorDaTransparencia.buscar`.
- CMS-TRA-032 [implementado] O resultado lista os itens na ordem da árvore, cada um com o rótulo da
  categoria dele. O atalho que está em duas categorias sai uma vez só, com a primeira. A tela
  diz quantos itens foram achados; sem nenhum, mostra o aviso de que nada foi achado para o texto
  buscado. O menu de categorias continua na tela. Evidência: `cmj/cms/services/s_transparencia.py::MontadorDaTransparencia.buscar`, `_templates/v8/v8/cms/transparencia.html:20`.
- CMS-TRA-033 [implementado] O texto buscado vale até 100 caracteres, sem espaços nas pontas e sem
  caracteres de controle; o que passa disso é cortado. Texto vazio, ou só com espaços, dá a tela
  sem busca. Nenhum texto faz a tela responder erro. Evidência:
  `cmj/cms/services/s_transparencia.py::TextoDaBusca`.
- CMS-TRA-034 [implementado] O campo de busca volta preenchido com o texto buscado. Evidência: `_templates/v8/v8/cms/transparencia.html:9`.

### Documentos marcados como PNTP

- CMS-TRA-040 [implementado] O migrador copia cada documento público marcado como PNTP como um item de
  atalho para a página dele, logo abaixo do item da classe do documento, depois das classes, em
  cada navegação em que a classe está. Na navegação em que a classe aparece mais de uma vez, o
  documento fica só sob a primeira. Como qualquer item, o da página que o usuário não lê não é
  entregue (D5). Evidência: `cmj/cms/migrador/navegacao.py::TransformadorDeNavegacoes._documentos`,
  `cmj/cms/migrador/origem.py::LeitorDaOrigem.relacoes`.
- CMS-TRA-041 [implementado] O item do documento é achado pela origem, e a cópia é repetível: o
  documento que perde a marca ou deixa de ser público perde o item. A mudança avança a versão do
  transformador (`migrador.md`, CMS-MIG-025). Evidência:
  `cmj/cms/migrador/gravacao.py::GravadorDoDestino`,
  `cmj/cms/migrador/projecao.py::VERSAO_DO_TRANSFORMADOR`.

### Conferência

- CMS-TRA-050 [implementado] O command `cms_conferir` ganha a camada `transparencia`. Ela olha cada
  seção de apresentação Transparência sem página de capa e sem destino que o anônimo lê. Para
  cada uma, compara os itens finais da tela do v8 com a árvore que o portal atual monta para a
  mesma classe, lida sem o cache da página: rótulo e endereço de cada item, na ordem. O endereço
  antigo de uma classe conta pelo destino do caminho de redirecionamento dele.
  Evidência: `cmj/cms/conferencia/transparencia.py::ArvoreDoPortalAtual`,
  `cmj/cms/conferencia/transparencia.py::ConferidorDaTransparencia._arvore`.
- CMS-TRA-051 [implementado] A mesma camada confere, para o anônimo, que a seção restrita responde
  como inexistente no v8 e que a seção com destino leva ao mesmo lugar nos dois portais.
  Evidência: `cmj/cms/conferencia/transparencia.py::ConferidorDaTransparencia._restrita`,
  `cmj/cms/conferencia/transparencia.py::ConferidorDaTransparencia._com_destino`.
- CMS-TRA-052 [implementado] As diferenças esperadas desta spec ficam declaradas na lista da
  conferência (`conferencia.md`, CMS-CNF-013). Evidência:
  `cmj/cms/conferencia/transparencia.py::ConferidorDaTransparencia.comparar`.

## Requisitos de segurança

Modelagem feita em 2026-12-04 sobre o endereço da seção, a busca, a cópia dos documentos e a
camada de conferência, pelos sete itens da varredura de `docs/specs/README.md`.

- CMS-TRA-060 [implementado] A seção é buscada pelo serviço dela, com o usuário da requisição. A
  restrita responde como inexistente a quem não a lê, sem título nem destino.
  Item da varredura: 1. Evidência: `cmj/cms/views/v_listagem.py::SecaoDoCmsView.get`.
- CMS-TRA-061 [implementado] A árvore, o menu e a busca usam só os itens que a navegação pronta
  entrega ao usuário. O item inativo e o item cujo alvo ele não lê não aparecem em nenhum deles,
  nem na contagem do resultado. Item da varredura: 1. Evidência:
  `cmj/cms/services/s_transparencia.py::MontadorDaTransparencia.montar`.
- CMS-TRA-062 [implementado] O texto buscado nunca entra numa consulta ao banco nem num endereço: é
  comparado em memória com os itens já lidos e volta à tela só com escape.
  Itens da varredura: 4 e 5. Evidência:
  `cmj/cms/services/s_transparencia.py::ItemComAsPalavras.atende`.
- CMS-TRA-063 [implementado] O endereço de cada link vem do registro do atalho, conferido na cópia.
  Nenhum valor da requisição entra num link. Itens da varredura: 3 e 4. Evidência:
  `cmj/cms/services/s_transparencia.py::MontadorDaTransparencia.cartao`.
- CMS-TRA-064 [implementado] A resposta da seção restrita, ou pedida por usuário autenticado, não é
  guardada em cache compartilhado, como a da listagem (`listagem.md`, CMS-LIS-036).
  Item da varredura: 5. Evidência: `cmj/v8/views.py::responder_pagina`.
- CMS-TRA-065 [implementado] A tela faz um número fixo de consultas, com ou sem busca, qualquer que
  seja o número de itens e de navegações. Item da varredura: 7. Evidência:
  `cmj/cms/services/s_transparencia.py::MontadorDaTransparencia.montar`.
- CMS-TRA-066 [implementado] A parte não cria rota na API. Navegação, item e atalho continuam fora do
  que é público na API (`navegacao.md`, CMS-NAV-072). Item da varredura: 2. Evidência: `cmj/api/views_cms.py:11`.
- CMS-TRA-067 [implementado] Só o documento público vira item. O alvo dele é a página do `cms`, cuja
  leitura é conferida a cada pedido, e não um endereço copiado. Item da varredura: 1.
  Evidência: `cmj/cms/migrador/navegacao.py::TransformadorDeNavegacoes._atalho_do_documento`.

## Desenho

| Peça | Onde | Padrão | Papel |
| --- | --- | --- | --- |
| `TextoDaBusca` | serviços | Value Object | O parâmetro `search` já conferido, e as palavras dele sem acento, pela `BuscaTextual` do projeto |
| `CartaoDaTransparencia`, `GrupoDaTransparencia`, `CategoriaDoMenu`, `TransparenciaPronta` | serviços | Value Object | Os dados prontos para o template |
| `RaizDaTransparencia`, `RaizDaTela` | serviços | Strategy, Value Object | Acha, na navegação pronta, a raiz da tela de uma seção: a navegação e, fora da raiz dela, o item (CMS-TRA-010) |
| `ItemComAsPalavras` | serviços | Specification | Diz se um item final tem todas as palavras buscadas |
| `MontadorDaTransparencia` | serviços | Builder | Monta o menu e os grupos, ou o resultado da busca. Recebe no construtor o `MontadorDeNavegacao`, a raiz e a busca |
| `TransparenciaDoCmsView` | views | | Herda das telas de seção, sem paginação. Lê `search` pelo `TextoDaBusca`, chama o montador e responde |
| `ConteudoEmArvore`, `ConteudosDaTransparencia` | serviços | Strategy, Registry | O conteúdo principal da tela por navegação: a árvore, por padrão; a D17 registra o bloco de Acesso Rápido para a raiz da navegação `acesso-rapido` (CMS-TRA-017) |
| `DocumentosPntp`, `SemDocumentos` | migrador | Strategy, Null Object | Os documentos públicos marcados como PNTP sob cada classe da árvore; o menu geral não tem documentos (D5) |
| `EnderecoNoCms`, `ArvoreDoPortalAtual`, `CartoesDaTela` | conferência | Strategy, Adapter | Para onde leva o endereço antigo; a árvore de hoje, sem o cache, agrupada como a tela do v8; os cartões da tela |
| `ConferidorDaTransparencia` | conferência | | Camada `transparencia` do `cms_conferir` |

A tela estende diretamente um layout do v8 (`docs/specs/v8/templates.md`, V8-TPL-050). O cartão
fica num parcial, para que a D16 e a D17 possam reaproveitá-lo.

## Diferenças esperadas na conferência

- As categorias do Acesso Rápido mostram 24, 16 e 8 itens, e hoje mostram 3, 2 e 2. A página
  dele, que hoje sai vazia, mostra o bloco de abas da D17, com os 48 cartões (CMS-TRA-017, D1).
- O cartão leva direto ao destino do atalho, e não ao endereço antigo da classe, que redireciona
  para o mesmo lugar (CMS-TRA-022).
- Hoje, o atalho que está em duas categorias mostra no cartão a categoria do último pai visitado.
  No `cms`, cada posição mostra a sua (CMS-TRA-013).
- O subtítulo perde as classes de estilo do portal atual, como a do quadro de aviso, que a
  política não deixa passar.
- O ícone do cartão é o mesmo do portal atual, desenhado como SVG, e não pela fonte de ícones
  (D7).
- Os links de editar, de copiar o link e de administrar a classe não existem no `cms` (D8).
- `?categoria=` não escolhe a categoria (CMS-TRA-015).
- A busca acha sem acento e procura também no subtítulo, na descrição e no código
  (CMS-TRA-031).

Conferência em desenvolvimento, em 2026-12-04, depois da cópia com a versão 14: 24 seções
comparadas, com os itens finais iguais e na mesma ordem, menos as 4 do Acesso Rápido, que são as
diferenças acima; 9 seções com destino levando ao mesmo lugar nos dois portais; 4 restritas
respondendo como inexistentes no v8. A camada de navegação também fica sem diferença, com os 7
documentos copiados como itens: estão sob itens inativos e não aparecem ao anônimo, como hoje.

## Riscos de segurança

Nenhum: a parte só lê o legado (2026-12-04).

## Dúvidas

- D1. Página do Acesso Rápido e das categorias dele (CMS-TRA-017). **Consequência prática:** o
  conteúdo muda em relação a hoje. Hoje, a página do Acesso Rápido sai vazia e as das categorias
  mostram só os itens de serviço (3, 2 e 2). Opções:
  - (a) seguem a regra geral, com a árvore da navegação do Acesso Rápido: 48 itens na página e
    24, 16 e 8 nas categorias, os mesmos da capa;
  - (b) reproduzem hoje: a página vazia e as categorias filtradas pela marca de serviço;
  - (c) a página do Acesso Rápido mostra o bloco de abas e cartões da D17, e as categorias seguem
    (a).

  Recomendação: (a). Se a D17 escolher pôr o bloco dela na página, vale (c), sem mudar o resto
  desta spec. A decisão é compartilhada com a D17. Decisão (2026-12-04): (c).
- D2. Como escolher a categoria (CMS-TRA-014 e 015). Opções:
  - (a) cada categoria é a página da seção dela, e o menu de categorias da navegação aparece em
    todas as telas da navegação, com a atual marcada; `?categoria=` é ignorado;
  - (b) a tela da raiz filtra no servidor por `?categoria=<número do item do cms>`, e os links
    antigos, com o número da classe, deixam de funcionar;
  - (c) como (a), e o pedido com `?categoria=<número da classe>` redireciona para a página da
    categoria, achada pela origem do item.

  Recomendação: (a). Toda categoria já tem endereço; nenhum texto usa o parâmetro; e o único
  destino que o usa aponta uma classe que não existe. Com (a), a categoria Convênios e
  Transferências, que tem destino para a raiz, não tem tela própria, como hoje não tem. Decisão (2026-12-04): (a).
- D3. Onde roda a busca (CMS-TRA-030). Opções:
  - (a) no servidor, por GET, sem script;
  - (b) numa ilha Vue que filtra no navegador a lista que o Django já montou;
  - (c) as duas: o formulário funciona sem script, e a ilha filtra enquanto se digita.

  Recomendação: (a), pelo mínimo de Vue nas telas públicas. A ilha de (c) pode vir depois, no
  trabalho de frontend do v8. Decisão (2026-12-04): (a).
- D4. O que a busca procura (CMS-TRA-031). Opções:
  - (a) rótulo, subtítulo, descrição e código de transparência, sem acento, com todas as palavras
    exigidas;
  - (b) só o rótulo, sem acento;
  - (c) como hoje: só o rótulo, com acento, num trecho contínuo.

  Recomendação: (a): o código é o que quem avalia a transparência procura, e 56 dos 102 rótulos
  têm acento. Decisão (2026-12-04): (a).
- D5. Os 7 documentos marcados como PNTP (CMS-TRA-040 e 041), deixados para esta parte pela D5
  de `navegacao.md`. **Consequência prática:** muda a cópia e a versão do transformador. Opções:
  - (a) viram itens de atalho para a página, abaixo do item da classe deles. Com os dados de
    hoje, ficam sob itens inativos e não aparecem fora das telas de operador, como hoje não
    aparecem ao anônimo;
  - (b) a tela de uma seção da Transparência lista, abaixo da árvore, as páginas da própria seção
    que o usuário lê, sem marca nenhuma. Planejamento e Prestação de Contas ganharia 6 páginas
    que hoje não aparecem;
  - (c) a marca PNTP é copiada para a página, num campo novo (migration), e a tela lista as
    páginas marcadas da seção;
  - (d) a marca não é copiada, e os documentos só são achados pelo endereço deles.

  Recomendação: (a). É o caminho que `modelo.md` já prevê para a marca PNTP, não pede migration,
  e quem lê a seção restrita perde só a lista de 6 páginas que hoje vê nela. Decisão (2026-12-04): (a).
- D6. Subtítulo do atalho (CMS-TRA-020 e 021). **Consequência prática:** migration e nova cópia.
  Hoje, o subtítulo é HTML e chega a 741 caracteres de texto. A cópia o guardou como texto puro e
  cortou 9 em 250 caracteres. Opções:
  - (a) o subtítulo passa a HTML saneado pela política, sem limite de tamanho. Isso pede
    migration, que só alarga o campo e é compatível com a versão em execução, a declaração no
    saneamento e nova versão do transformador. Muda o texto de CMS-NAV-006 e 074;
  - (b) continua texto puro e cortado, com reticências no corte;
  - (c) texto puro sem corte: migration só do tamanho.

  Recomendação: (a): mesmo conteúdo, e é no cartão desta parte que o subtítulo aparece pela
  primeira vez. Decisão (2026-12-04): (a).
- D7. Ícone do cartão (CMS-TRA-020). Hoje, 49 atalhos têm ícone do Font Awesome. Opções:
  - (a) o cartão não usa o ícone do atalho, como o menu do cabeçalho (CMS-MEN-015);
  - (b) tabela de equivalência do Font Awesome para o sprite do v8;
  - (c) um ícone fixo do sprite em todo cartão.

  Recomendação: (a). Decisão (2026-12-04): (a). Revista em 2026-12-05 pelo responsável, com o
  Font Awesome no v8 (`docs/specs/v8/fontawesome.md`): o cartão mostra o ícone do atalho.
- D8. Links de operador (CMS-TRA-024). Hoje, quem tem permissão vê o link de administrar a
  classe, o de criar documento e, em cada cartão, os de editar e de copiar o link. Opções:
  - (a) nenhum nesta parte: as telas de operador do `cms` vêm na F3, e a cópia de link, na F7;
  - (b) links para a administração do sigad até a virada de escrita.

  Recomendação: (a): o `cms` está em somente leitura, e o link ao sigad prenderia o v8 aos
  números das classes. Decisão (2026-12-04): (a).

## Fora do escopo

- O painel de Acesso à Informação do cabeçalho, que tem navegação própria (D16,
  `acesso-informacao.md`).
- O bloco de Acesso Rápido da capa, com abas e cartões (D17).
- A página de capa da seção, que já é atendida como página (C3).
- A edição das navegações e dos atalhos (F3), a cópia de link (F7), o cache (F2) e as metatags
  (D25).
