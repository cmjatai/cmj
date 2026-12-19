# CMS: áudios e rádio

Status: implementado; aprovado pelo responsável em 2026-11-30
Última verificação: 2026-11-30 (commit `3ddee8dd1`)
Código principal: `cmj/cms/services/s_audios.py`, `cmj/cms/services/s_listagem.py`,
`cmj/cms/views/v_listagem.py`, `cmj/cms/migrador/`
Testes: `cmj/cms/tests/test_audios.py`
Quando ler: Antes de mexer nas páginas de áudio, na página da rádio ou na lista dos áudios.

Esta é a mini-spec da parte D11 do `roteiro.md`. No portal atual, `/galerias/audios` lista os
áudios publicados, cada um num documento próprio, com o player de um serviço de áudio. A página
da rádio, `/radio-cmj/ao-vivo`, é um desses documentos, com o player da transmissão ao vivo. No
`cms`, o player já existe como bloco de incorporação (parte D2), mas os documentos de áudio não
são copiados. Esta parte os copia, mostra a página de áudio e a da rádio no v8 e a lista de
áudios, paginada.

As quatro dúvidas foram decididas pelo responsável em 2026-11-29, todas na opção recomendada,
e todas as regras estão implementadas, com teste. As regras do bloco de incorporação estão em `incorporacao.md`; as da listagem, em `listagem.md`;
as da página de notícia, em `noticia.md`. Os números vêm de medição feita em 2026-11-29 no banco
de desenvolvimento, com a sessão em somente leitura.

## O que os dados mostram

Há 46 documentos de áudio, todos públicos e com a marca de listagem:

| Seção | Documentos | Publicados em | Player |
| --- | --- | --- | --- |
| `galerias/audios`, pública | 45 | 2018 | serviço de áudio (`w.soundcloud.com`) |
| `radio-cmj`, restrita | 1, "Ao Vivo" | 2017 | player da transmissão (`zoevideos.net`) |

Cada documento tem uma parte de áudio, com o código de um `iframe`; nenhuma está sem `iframe`.
Dois têm também imagem. Quarenta têm parlamentar ligado; nenhum tem matéria. Todos guardam texto
no próprio documento, e 6 têm descrição. Fora deles há 14 partes de áudio em notícias, que já
estão no `cms` desde a D2.

A tela da lista de áudios de hoje é a mesma da listagem em linha das notícias, com os documentos
de áudio no lugar das notícias, 24 por página: são 2 páginas. O cartão não toca o áudio: leva à
página do documento, que usa a tela de notícia.

A rádio:

- o item "Rádio Câmara - Ao Vivo" do menu geral leva a `/radio-cmj/ao-vivo`, e a classe
  `midias/radio-camara-ao-vivo` redireciona para o mesmo endereço;
- `/radio-cmj/ao-vivo` é o documento "Ao Vivo", público, e hoje abre para qualquer pessoa;
- a seção dele, `radio-cmj`, é restrita, e o endereço dela responde como inexistente ao anônimo;
- o player é um `iframe` de 40 px de altura, só com os controles de áudio.

No `cms` há 2 seções de apresentação de áudios, `galerias/audios` e `radio-cmj`, sem páginas, e
nenhuma página do tipo áudio. Pela regra da página pública sob seção restrita (`migrador.md`,
CMS-MIG-061), a página da rádio seria copiada e ficaria escondida pela seção.

O formato do player é decidido hoje pelo host do endereço (`incorporacao.md`, CMS-INC-011): o
serviço de áudio sai baixo, e o resto, na proporção de vídeo. O host do player da rádio não está
entre os de áudio, e o mesmo serviço também transmite vídeo.

## Escopo

- App que recebe o código: `cmj.cms`. A cópia fica no pacote do migrador; a lista reaproveita o
  serviço da listagem de seção; as telas, em `views/`, com templates em `_templates/v8/v8/cms/`.
- Pontos de entrada: o endereço da seção de áudios, pelo despachante, com o parâmetro
  `page`; o endereço da página de áudio, que inclui o da rádio; o command e a task do migrador.
- Legado tocado: nenhum arquivo do v8 além dos templates do `cms`. O sigad é só lido.
- Fica para depois: a galeria de vídeos e a TV ao vivo (D10); tocar o áudio na própria lista;
  programação e grade da rádio, que o portal atual não tem; o compartilhamento (F7).

## Regras

### Cópia

- CMS-AUD-001 [implementado] O documento de áudio é copiado como página do tipo áudio, com o título,
  a descrição, o texto, as datas, a visibilidade, a marca de listagem, os parlamentares ligados
  e os blocos dele, como as demais páginas. A parte de áudio vira bloco de incorporação
  (`incorporacao.md`, CMS-INC-002 a 006).
  Evidência: `cmj/cms/migrador/origem.py::LeitorDaOrigem`,
  `cmj/cms/migrador/transformacao.py::TransformadorDePagina`.
- CMS-AUD-002 [implementado] A cópia não pede nada ao serviço de áudio nem ao da transmissão: do
  código colado só é aproveitado o endereço do `iframe`.
  Evidência: `cmj/cms/services/s_incorporacao.py::EnderecosDeIncorporacao.do_codigo`.
- CMS-AUD-003 [implementado] A seção `radio-cmj` migra como pública, por acerto decidido, na mesma
  lista dos demais acertos de seção (`migrador.md`, CMS-MIG-053): ela só guarda a página da
  rádio, que é pública.
  Evidência: `cmj/cms/migrador/transformacao.py::Acertos`.

### Página de áudio

- CMS-AUD-010 [implementado] O endereço da página do tipo áudio abre a página no v8, com a tela da
  notícia: título, descrição, data de publicação, parlamentares ligados e os blocos, entre eles o
  player.
  Evidência: `cmj/cms/views/v_pagina.py::PaginaDoCmsView`,
  `cmj/cms/services/s_audios.py::MontadorDoAudio`.
- CMS-AUD-011 [implementado] A página de áudio mostra a anterior e a próxima entre as páginas de
  áudio da mesma seção que o usuário lê e que têm a marca de listagem. Não mostra relacionadas.
  Evidência: `cmj/cms/services/s_audios.py::VizinhosDoAudio`,
  `cmj/cms/services/s_videos.py::VizinhosDoVideo.de`.
- CMS-AUD-012 [implementado] Na página do tipo áudio, todo bloco de incorporação sai no formato de
  áudio, baixo, qualquer que seja o host do endereço. Nas demais páginas o formato continua
  decidido pelo host (`incorporacao.md`, CMS-INC-011).
  Evidência: `cmj/cms/services/s_audios.py::MontadorDoAudio.no_formato`.
- CMS-AUD-013 [implementado] A página da rádio é uma página de áudio como as outras: abre no
  endereço de hoje, `/radio-cmj/ao-vivo`, e o item do menu geral e o redirecionamento que levam
  a ela continuam valendo.
  Evidência: `cmj/cms/views/v_ligados.py::DespachoDoCms`.

### Lista de áudios

- CMS-AUD-020 [implementado] O endereço da seção de apresentação áudios abre a lista das páginas do
  tipo áudio da própria seção que o usuário lê e que têm a marca de listagem, da publicação mais
  nova para a mais antiga, 24 por página, pelo parâmetro `page`, como a listagem de seção
  (`listagem.md`, CMS-LIS-010 a 014).
  Evidência: `cmj/cms/services/s_listagem.py::ListaDaSecao`,
  `cmj/cms/views/v_listagem.py::ListagemDoCmsView.contexto`,
  `cmj/cms/views/v_ligados.py::DespachoDoCms`.
- CMS-AUD-021 [implementado] O cartão é o da listagem de seção: imagem, quando a página tem, data,
  título, que é o link para a página, descrição e parlamentares. O cartão não traz o player:
  a lista não carrega nada de outra origem.
  Evidência: `_templates/v8/v8/partials/cms/cartao.html:2`,
  `cmj/cms/services/s_listagem.py::MontadorDaListagem.cartoes`.
- CMS-AUD-022 [implementado] A tela, a paginação, a página fora do intervalo, a seção sem áudio, as
  seções abaixo, a trilha e o título do documento seguem a listagem de seção (`listagem.md`,
  CMS-LIS-013 e 020 a 026).
  Evidência: `cmj/cms/views/v_listagem.py::AudiosDoCmsView`,
  `_templates/v8/v8/partials/cms/lista_de_noticias.html:9`.

## Requisitos de segurança

Modelagem feita em 2026-11-29 sobre os dois endereços, pelos sete itens da varredura de
`docs/specs/README.md`.

- CMS-AUD-030 [implementado] A seção e as páginas são buscadas pelos serviços delas, com o usuário
  da requisição: quem não lê recebe a resposta de endereço inexistente do v8, e a contagem de
  páginas da lista é feita sobre a mesma consulta. Item da varredura: 1.
  Evidência: `cmj/cms/services/s_listagem.py::LocalizadorDeSecao.secao_de`,
  `cmj/cms/services/s_listagem.py::ListaDaSecao.da`.
- CMS-AUD-031 [implementado] O player é o `iframe` do bloco de incorporação, com o endereço gravado
  na cópia, `http` ou `https`, escapado como atributo e com o mesmo isolamento
  (`incorporacao.md`, CMS-INC-020 a 022). O formato de áudio só muda a altura. Itens da
  varredura: 3 e 4.
  Evidência: `_templates/v8/v8/partials/cms/blocos.html:20`,
  `cmj/cms/services/s_audios.py::MontadorDoAudio.no_formato`.
- CMS-AUD-032 [implementado] Da requisição só é lido o parâmetro `page`, convertido para inteiro
  antes de qualquer consulta. Título, descrição e nomes saem com escape. Itens da varredura: 3
  e 4.
  Evidência: `cmj/cms/views/v_listagem.py::SecaoDoCmsView.get`,
  `_templates/v8/v8/partials/cms/cartao.html:6`.
- CMS-AUD-033 [implementado] A página e o cartão não mostram quem criou ou alterou o documento. Do
  parlamentar saem só o nome parlamentar e a fotografia. Item da varredura: 2.
  Evidência: `_templates/v8/v8/partials/cms/parlamentares.html:9`,
  `cmj/cms/services/s_noticia.py::LigacoesDaPagina.parlamentares_de`.
- CMS-AUD-034 [implementado] A lista e a página fazem um número fixo de consultas, e o servidor não
  faz requisição a outra origem para montar nenhuma das duas. Item da varredura: 7.
  Evidência: `cmj/cms/services/s_listagem.py::MontadorDaListagem.cartoes`,
  `cmj/cms/services/s_audios.py::MontadorDoAudio.montar`.

## Desenho

| Peça | Onde | Padrão | Papel |
| --- | --- | --- | --- |
| Tipos de página do migrador | migrador | | O documento de áudio entra entre os tipos copiados |
| Acerto de seção | migrador | | `radio-cmj` entra na lista das seções que migram públicas |
| `ListaDaSecao` | serviços | Query Object | Passa a receber o tipo de página que lista: notícia ou áudio |
| `VizinhosDoAudio` | serviços | Query Object | A anterior e a próxima entre os áudios da seção; herda a busca dos vídeos, com o tipo trocado |
| `MontadorDoAudio` | serviços | Builder | A página pronta com todo player no formato de áudio, as ligações e as vizinhas |
| `AudiosDoCmsView` | views | | A tela da listagem, com a lista do tipo áudio e o aviso dela |
| `PaginaDoCmsView` | views | | Ligada também à página do tipo áudio, com o template da notícia e o montador do áudio |
| `ConferidorDeListagem` | conferência | | A camada `listagem` do `cms_conferir` passa a cobrir as seções de áudios |

A anterior e a próxima não usam o critério de parlamentar das notícias: são os áudios vizinhos
da seção, pela data.

## Diferenças esperadas na conferência

- A seção `radio-cmj` responde como inexistente no portal atual e abre a lista dela no `cms`
  (CMS-AUD-003).
- No portal atual a página de áudio não tem anterior nem próxima, porque a busca de hoje só
  olha notícias; no `cms` tem (D3).

## Riscos de segurança

Nenhum: a parte só lê o legado (2026-11-29). O player da rádio e o do serviço de áudio são
conteúdo de terceiros dentro de `iframe` isolado, como já é nas notícias.

## Dúvidas

- D1. A página da rádio sob seção restrita (CMS-AUD-003 e 013). Hoje `/radio-cmj/ao-vivo` abre
  para todos, e a seção `radio-cmj` é restrita; pela regra do `cms` a seção esconderia a página,
  e o item do menu deixaria de abrir. Opções: (a) a seção `radio-cmj` migra como pública, por
  acerto, como `old` e `galerias`; com isso `/radio-cmj`, que hoje responde como inexistente ao
  anônimo, passa a abrir a lista de áudios dela, com um item; (b) a seção continua restrita e a
  rádio só abre no v8 para quem lê restritos; (c) a classe é tornada pública no editor do portal
  atual, sem acerto no código. Recomendação: (a). Decisão (2026-11-29): (a).
- D2. A lista de áudios (CMS-AUD-020 a 022). Opções: (a) a mesma tela da listagem de seção, com
  as páginas de áudio no lugar das notícias, como hoje; (b) uma lista com o player em cada
  cartão, o que carregaria até 24 players de outra origem por página. Recomendação: (a).
  Decisão (2026-11-29): (a).
- D3. A página de áudio (CMS-AUD-010 e 011). Opções: (a) a tela da notícia, com parlamentares, e
  anterior e próxima entre os áudios da mesma seção, sem relacionadas; (b) a tela da notícia sem
  anterior e próxima; (c) uma tela própria de áudio. Recomendação: (a). Decisão (2026-11-29): (a).
- D4. Formato do player (CMS-AUD-012). O player da rádio tem 40 px de altura hoje, e o host dele
  não está entre os de áudio: sairia na proporção de vídeo. O mesmo serviço também transmite
  vídeo, então o host não serve para decidir. Opções: (a) na página do tipo áudio, toda
  incorporação sai no formato de áudio; (b) incluir o host da transmissão entre os de áudio, o
  que erraria o formato de um vídeo do mesmo serviço; (c) deixar o player da rádio na proporção
  de vídeo. Recomendação: (a). Decisão (2026-11-29): (a).

## Fora do escopo

- Tocar o áudio na lista e player próprio do portal.
- Programação da rádio e arquivo de transmissões.
- Galeria de vídeos e TV ao vivo.
