# CMS: vídeos

Status: implementado; aprovado pelo responsável em 2026-11-30
Última verificação: 2026-11-30 (commit `f302f1add`)
Código principal: `cmj/cms/services/s_videos.py`, `cmj/cms/views/v_videos.py`,
`cmj/cms/migrador/`, `_templates/v8/v8/cms/video.html`, `_templates/v8/v8/cms/videos.html`,
`_templates/v8/v8/partials/cms/cartao_de_video.html`
Testes: `cmj/cms/tests/test_videos.py`
Quando ler: Antes de mexer nas páginas de vídeo ou na lista paginada dos vídeos de uma seção.

Esta é a mini-spec da parte D10 do `roteiro.md`. No portal atual, `/galerias/videos` mostra os
vídeos do canal da Câmara: um cartão para cada página de vídeo, com a miniatura, a duração e as
visualizações, 24 por página. A página de vídeo tem o título, a descrição e o player. No `cms`,
a página de vídeo do canal aponta o registro do vídeo no app de vídeos, e não guarda cópia dos
dados dele (`modelo.md`, CMS-MOD-032). Esta parte copia as páginas de vídeo, mostra a página de
vídeo e a lista de vídeos no v8, e resolve a última página ainda fora do `cms`,
`tv-cmj/ao-vivo`.

As seis dúvidas foram decididas pelo responsável em 2026-11-29, todas na opção recomendada, e
todas as regras estão implementadas, com teste. As regras do player estão em `incorporacao.md`; as da lista paginada, em `listagem.md`; as
gerais, em `modelo.md`, CMS-MOD-032 e 039 e D12, e em `migrador.md`, CMS-MIG-062. Os números vêm
de medição feita em 2026-11-29 no banco de desenvolvimento, com a sessão em somente leitura.

## O que os dados mostram

O sigad tem 2.916 páginas de vídeo: 2.915 públicas e 1 restrita, todas com a marca de listagem,
uma sem data de publicação.

| Grupo | Páginas | Como o player está guardado |
| --- | --- | --- |
| Espelho do canal, em `galerias/videos` | 2.590 | Vínculo com o registro do vídeo; 261 têm também o código de `iframe` |
| Antigas, em 10 seções sob `old` | 326 | Código de `iframe`; 310 têm também vínculo com um registro de vídeo |

Cada página tem um contêiner e uma parte de vídeo (3 têm duas). Há 93 imagens próprias, em 92
páginas, todas sob `old`: no espelho do canal nenhuma página tem imagem própria. Três páginas
têm parlamentar ligado. Nenhuma guarda texto no próprio documento.

O app de vídeos tem 2.590 registros de vídeo, um por página do espelho. Cada registro guarda os
dados que o YouTube devolveu: título, descrição, data, miniaturas, duração, contagens de
visualização e de curtida e o estado de transmissão. Todos estão hoje como vídeo gravado. As
miniaturas estão todas em `i.ytimg.com`. O título do documento difere do título do registro em
6 das 2.900 páginas com vínculo, e a descrição, em 53.

Das 14 seções de apresentação vídeos, 13 são públicas e 1 é restrita, a
`old/sessoes/sessoes-plenarias/2019`. Onze têm páginas de vídeo; `old/sessoes`, `old/sessoes/sessoes-plenarias` e
`old/sessoes/sessoes-plenarias/2014` não têm nenhuma, e as duas primeiras só agrupam as de
baixo. Cada seção lista só as páginas dela. As cinco caixas de destaque de vídeo estão vazias.

A página `tv-cmj/ao-vivo` é uma notícia com o player da transmissão ao vivo, de `zoevideos.net`,
e um link para o canal. A classe dela, `tv-cmj`, é de redirecionamento para `/galerias/videos` e
não tem seção acima: por isso a página não foi copiada (divergência `pagina_sem_secao`). O menu
geral tem um atalho para ela. Uma das duas partes de vídeo dela está vazia e já sai como
divergência (`incorporacao.md`, CMS-INC-005).

## Escopo

- App que recebe o código: `cmj.cms`. A cópia fica no pacote do migrador; a leitura dos dados do
  vídeo e a lista, em serviços; as telas, em `views/`, com templates em `_templates/v8/v8/cms/`.
- Pontos de entrada: o endereço da seção de vídeos, pelo despachante, com o parâmetro
  `page`; o endereço da página de vídeo; o command e a task do migrador.
- Legado tocado: `_frontend/v8/src/css/temas/oficial/elementos.css` (cartão de vídeo). O sigad e
  o app de vídeos são só lidos; as tasks do app de vídeos continuam como estão.
- Fica para depois: os vídeos e a transmissão ao vivo na capa (E3); os áudios e a página da
  rádio (D11); a entrega das 93 imagens próprias pelo `cms` (D23); o serviço que garante a
  página de cada vídeo novo do canal e a troca das tasks do app de vídeos (Fase F); o
  compartilhamento (F7).

## Regras

### Cópia

- CMS-VID-001 [implementado] O documento de vídeo é copiado como página do tipo vídeo, com as datas,
  a visibilidade, a marca de listagem, os parlamentares e os blocos dele, como as demais
  páginas. A parte de vídeo vira bloco de incorporação (`incorporacao.md`, CMS-INC-002 a 006).
  Evidência: `cmj/cms/migrador/origem.py::LeitorDaOrigem`,
  `cmj/cms/migrador/transformacao.py::TransformadorDePagina`.
- CMS-VID-002 [implementado] A página de vídeo cuja seção é a do espelho do canal aponta o registro
  do vídeo, achado pelo vínculo de vídeo do documento. A página de vídeo de outra seção é uma
  página de vídeo comum, sem apontar registro, mesmo quando o documento tem vínculo
  (`modelo.md`, D12).
  Evidência: `cmj/cms/migrador/transformacao.py::TransformadorDePagina`,
  `cmj/cms/migrador/transformacao.py::Acertos`.
- CMS-VID-003 [implementado] A página guarda o título e a descrição do documento do sigad. Os dados
  do vídeo (identificador, duração, contagens, miniatura e estado de transmissão) não são
  copiados: a tela os lê do registro do vídeo.
  Evidência: `cmj/cms/migrador/gravacao.py::GravadorDoDestino._gravar_pagina`,
  `cmj/cms/services/s_videos.py::VideosDoCanal`.
- CMS-VID-004 [implementado] A cópia só lê o banco: não pede nada ao YouTube nem a outro serviço, e
  não abre arquivo.
  Evidência: `cmj/cms/migrador/origem.py::LeitorDaOrigem._citacoes`.
- CMS-VID-005 [implementado] A página de uma classe de redirecionamento que não tem seção acima vai
  para a seção a que a classe redireciona, com o mesmo endereço. É o caso de `tv-cmj/ao-vivo`,
  que vai para `galerias/videos`. Sem seção de destino, o caso continua saindo como
  divergência.
  Evidência: `cmj/cms/migrador/transformacao.py::TransformadorDeSecoes`,
  `cmj/cms/migrador/transformacao.py:134`.

### Página de vídeo

- CMS-VID-010 [implementado] O endereço da página do tipo vídeo abre a página no v8, com o título, a
  descrição, a data de publicação e o player, que é o bloco de incorporação, com o isolamento de
  `incorporacao.md`, CMS-INC-021. A imagem própria da página é só a miniatura dela nas listas e
  não aparece na página, como hoje.
  Evidência: `cmj/cms/views/v_pagina.py::PaginaDoCmsView`, `_templates/v8/v8/cms/video.html:12`,
  `cmj/cms/services/s_videos.py::MontadorDoVideo`.
- CMS-VID-011 [implementado] Quando a página aponta um registro de vídeo, a tela mostra também a
  duração e as contagens guardadas nele. Sem registro, ou com o registro sem esses dados, a tela
  mostra só o que a página tem.
  Evidência: `cmj/cms/services/s_videos.py::MontadorDoVideo`,
  `_templates/v8/v8/partials/cms/dados_do_video.html:7`.
- CMS-VID-012 [implementado] A página de vídeo mostra a anterior e a próxima, que são páginas de
  vídeo da mesma seção que o usuário lê e que têm a marca de listagem, e os parlamentares
  ligados, como a notícia (`noticia.md`, CMS-NOT-012 e 020). Não mostra relacionadas.
  Evidência: `cmj/cms/services/s_videos.py::VizinhosDoVideo`, `_templates/v8/v8/cms/video.html:17`.
- CMS-VID-013 [implementado] Quem não lê a página recebe a resposta de endereço inexistente do v8.
  Evidência: `cmj/cms/services/s_pagina_tela.py::LocalizadorDePagina.pagina_de`.

### Lista de vídeos

- CMS-VID-020 [implementado] O endereço da seção de apresentação vídeos, sem página de capa, abre a
  lista das páginas do tipo vídeo da própria seção que o usuário lê e que têm a marca de
  listagem, da publicação mais nova para a mais antiga, em páginas de 24, pelo parâmetro `page`,
  como a listagem de seção (`listagem.md`, CMS-LIS-011 a 014).
  Evidência: `cmj/cms/services/s_videos.py::ListaDeVideosDaSecao`,
  `cmj/cms/services/s_videos.py::MontadorDeVideos`, `cmj/cms/views/v_ligados.py::DespachoDoCms`.
- CMS-VID-021 [implementado] O cartão tem a miniatura, a duração, o título, que é o link para a
  página, a data de publicação e as contagens. A miniatura é a primeira imagem da página ou, sem
  ela, a do registro do vídeo. Sem nenhuma das duas, o cartão sai sem imagem.
  Evidência: `_templates/v8/v8/partials/cms/cartao_de_video.html:3`,
  `cmj/cms/services/s_videos.py::RetratosDeVideo`.
- CMS-VID-022 [implementado] O vídeo que o registro diz estar em transmissão aparece marcado como "Ao
  vivo agora", e o que está agendado, como "Estreia programada", com a data. Esses dois não
  mostram duração nem contagens.
  Evidência: `_templates/v8/v8/partials/cms/dados_do_video.html:3`,
  `cmj/cms/services/s_videos.py::LeitorDoVideo.ler`.
- CMS-VID-023 [implementado] A seção sem vídeo mostra o aviso de que não há vídeos, e as seções logo
  abaixo que o usuário lê aparecem como links, como na listagem de seção (`listagem.md`,
  CMS-LIS-024). A trilha é Início, as seções acima e a seção, por último e sem link.
  Evidência: `_templates/v8/v8/cms/videos.html:25`,
  `cmj/cms/services/s_listagem.py::MontadorDaListagem.subsecoes`,
  `cmj/cms/services/s_pagina_tela.py::TrilhaDasSecoes.niveis_da_secao`.
- CMS-VID-024 [implementado] A página restrita aparece na lista, marcada como restrita, só para quem
  a lê.
  Evidência: `cmj/cms/services/s_videos.py::MontadorDeVideos.cartoes`,
  `_templates/v8/v8/partials/cms/cartao_de_video.html:7`.

## Requisitos de segurança

Modelagem feita em 2026-11-29 sobre os dois endereços e a cópia, pelos sete itens da varredura
de `docs/specs/README.md`.

- CMS-VID-030 [implementado] A seção e as páginas são buscadas pelos serviços delas, com o usuário
  da requisição, e a contagem de páginas da lista é feita sobre a mesma consulta. O registro do
  vídeo só é lido por meio de uma página que o usuário lê. Item da varredura: 1.
  Evidência: `cmj/cms/services/s_videos.py::MontadorDeVideos.montar`,
  `cmj/cms/services/s_listagem.py::LocalizadorDeSecao.secao_de`,
  `cmj/cms/services/s_videos.py::RetratosDeVideo.de`.
- CMS-VID-031 [implementado] Do registro do vídeo saem só o identificador, a duração, as contagens,
  a miniatura e o estado de transmissão. Quem criou ou alterou o registro, a execução da coleta
  e o restante dos dados guardados não aparecem. Item da varredura: 2.
  Evidência: `cmj/cms/services/s_videos.py::VideosDoCanal`,
  `cmj/cms/services/s_videos.py::DadosDoVideo`.
- CMS-VID-032 [implementado] O endereço da miniatura só é usado se for `https` e de um host de uma
  lista fechada, que começa com `i.ytimg.com`. Fora disso o cartão sai sem imagem. O endereço do
  player segue `incorporacao.md`, CMS-INC-020. Item da varredura: 3.
  Evidência: `cmj/cms/services/s_videos.py::MiniaturasAceitas`,
  `cmj/cms/services/s_videos.py::LeitorDoVideo.miniatura`.
- CMS-VID-033 [implementado] Todo texto vindo do registro do vídeo ou da página sai com escape, e a
  descrição, como texto sem marcação. A duração e as contagens só são exibidas depois de
  conferidas como duração e como número; valor fora do formato não aparece. Item da
  varredura: 4.
  Evidência: `cmj/cms/services/s_videos.py::LeitorDoVideo.duracao`,
  `cmj/cms/services/s_videos.py::LeitorDoVideo.contagem`, `_templates/v8/v8/cms/video.html:14`.
- CMS-VID-034 [implementado] Nenhuma tela do `cms` chama o YouTube nem outro serviço: os dados do
  vídeo são os já guardados pelo app de vídeos. Da requisição só é lido o parâmetro `page`,
  convertido para inteiro antes de qualquer consulta. Itens da varredura: 3 e 6.
  Evidência: `cmj/cms/views/v_listagem.py::SecaoDoCmsView.get`,
  `cmj/cms/services/s_videos.py::VideosDoCanal`.
- CMS-VID-035 [implementado] A lista e a página fazem um número fixo de consultas, qualquer que seja
  o número de vídeos, e a lista nunca lê mais de 24 páginas nem os registros de vídeo de outras.
  Item da varredura: 7.
  Evidência: `cmj/cms/services/s_videos.py::MontadorDeVideos.cartoes`,
  `cmj/cms/services/s_videos.py::MontadorDeVideos`.

## Desenho

| Peça | Onde | Padrão | Papel |
| --- | --- | --- | --- |
| Tipos de página do migrador | migrador | | O documento de vídeo entra entre os tipos copiados, e a página do espelho aponta o registro |
| `SecoesDasPaginas` | migrador | Strategy | A seção da página: a mais próxima acima ou, sem ela, a de destino do redirecionamento; diz também quais classes são o espelho do canal |
| `MiniaturasAceitas` | serviços | Specification | A lista fechada de hosts de miniatura |
| `DadosDoVideo` | serviços | Value Object | Duração, contagens, miniatura e estado, já conferidos |
| `LeitorDoVideo` | serviços | Adapter | Dos dados guardados pelo app de vídeos para `DadosDoVideo` |
| `VideosDoCanal` | serviços | Repository | Lê, numa consulta, só as partes do registro que a tela mostra |
| `RetratosDeVideo` | serviços | Repository | Por página, a miniatura (a imagem dela ou a do registro) e os dados do vídeo |
| `ListaDeVideosDaSecao` | serviços | Query Object | As páginas de vídeo da seção que o usuário lê, na ordem |
| `VizinhosDoVideo` | serviços | Query Object | A anterior e a próxima, na mesma seção |
| `CartaoDeVideo`, `VideosProntos`, `VideoPronto` | serviços | Value Object | Os dados prontos para os templates |
| `MontadorDeVideos`, `MontadorDoVideo` | serviços | Builder | A página pedida da lista e a página de vídeo, com consultas fixas |
| `VideosDoCmsView` | views | | Herda das telas de seção; lê `page` e responde |
| Tela da página | views | | A tela das páginas ganha o template e o montador do tipo vídeo |
| `ConferidorDeVideos` | conferência | | Camada `videos` do `cms_conferir`: a ordem dos vídeos nos dois portais |

A seção do espelho do canal é achada pelo endereço, `galerias/videos`, na lista de acertos do
migrador, e não pelo número da classe.

Sem componente Vue: a lista e a página são HTML do Django.

## Diferenças esperadas na conferência

- `old/sessoes` e `old/sessoes/sessoes-plenarias` respondem como inexistentes no portal atual e
  abrem a lista, vazia, no `cms` (`migrador.md`, CMS-MIG-053).
- As 21 páginas de vídeo públicas de `old/sessoes/sessoes-plenarias/2019`, que é restrita, abrem
  no portal atual e não no `cms` (`migrador.md`, CMS-MIG-061).
- O cartão e a página mostram a data de publicação, onde o portal atual mostra "há quanto
  tempo" (D3).

## Riscos de segurança

Nenhum: a parte só lê o legado (2026-11-29).

## Dúvidas

- D1. Título e descrição da página de vídeo (CMS-VID-003). `migrador.md`, CMS-MIG-062, diz que
  título e descrição não são copiados, mas a página do `cms` precisa de título para a trilha, o
  menu, a ordenação e a busca, e o documento difere do registro em 6 títulos e 53 descrições,
  onde a redação os corrigiu. Opções: (a) a página guarda o título e a descrição do documento,
  como as outras páginas, e só os dados do vídeo vêm do registro, com a CMS-MIG-062 ajustada; (b)
  a página guarda o título só como cópia de trabalho, e a tela mostra sempre o título e a
  descrição do registro, como está escrito hoje. Recomendação: (a). Decisão (2026-11-29): (a).
- D2. Miniatura do cartão (CMS-VID-021 e 032). Nenhuma página do espelho tem imagem própria: a
  miniatura de hoje é carregada de `i.ytimg.com`. `incorporacao.md`, CMS-INC-012, diz que o
  `iframe` é o único elemento do `cms` que carrega conteúdo de outra origem. Opções: (a) o
  cartão usa a miniatura do registro do vídeo, só de host de lista fechada, e a CMS-INC-012
  ganha essa exceção; (b) o cartão do vídeo do canal sai sem miniatura, só com título e dados;
  (c) guardar as miniaturas no portal, o que pede baixar 2.590 imagens de fora e fica para a
  parte de mídia (D23). Recomendação: (a). Decisão (2026-11-29): (a).
- D3. O que o cartão e a página mostram do vídeo (CMS-VID-011 e 021). Hoje o cartão mostra a
  duração, as visualizações, as curtidas e há quanto tempo o vídeo foi publicado. As contagens
  são as da última coleta do app de vídeos. Opções: (a) duração, data de publicação,
  visualizações e curtidas, como hoje, com a data no lugar de "há quanto tempo"; (b) só duração
  e data, sem contagens. Recomendação: (a). Decisão (2026-11-29): (a).
- D4. Anterior e próxima na página de vídeo (CMS-VID-012). Hoje a página de vídeo usa a mesma
  tela da notícia, com anterior, próxima e relacionadas. Opções: (a) anterior e próxima entre os
  vídeos da mesma seção, sem relacionadas; (b) sem nenhuma das duas; (c) tudo como a notícia.
  Recomendação: (a). Decisão (2026-11-29): (a).
- D5. A página `tv-cmj/ao-vivo` (CMS-VID-005). Opções: (a) regra geral: a página de classe de
  redirecionamento sem seção acima vai para a seção de destino do redirecionamento, que aqui é
  `galerias/videos`, e continua abrindo no endereço dela, como notícia, com o player da
  transmissão; ela não entra na lista de vídeos, que só tem páginas do tipo vídeo; (b) um acerto
  só para esse endereço; (c) a classe `tv-cmj` vira seção com destino de redirecionamento
  (`listagem.md`, CMS-LIS-002), o que muda a regra de que classe de redirecionamento não vira
  seção. Recomendação: (a). Decisão (2026-11-29): (a).
- D6. Seções de vídeos sem vídeo. `old/sessoes`, `old/sessoes/sessoes-plenarias` e
  `old/sessoes/sessoes-plenarias/2014` não têm página de vídeo. Opções: (a) o `cms` as atende
  também, com o aviso e os links das seções abaixo, como na listagem de seção; (b) só é atendida
  a seção que tem vídeo. Recomendação: (a). Decisão (2026-11-29): (a).

## Fora do escopo

- Vídeos e transmissão ao vivo na capa do portal.
- Destaque de vídeos em carrossel: as caixas de hoje estão vazias.
- Criação da página de um vídeo novo do canal pelo `cms` e mudança nas tasks do app de vídeos.
- Ligação de sessões e matérias a trechos de vídeo.
- Guarda de miniaturas no portal.
