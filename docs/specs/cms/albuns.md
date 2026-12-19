# CMS: álbuns

Status: implementado; aprovado pelo responsável em 2026-11-29
Última verificação: 2026-11-29 (commit `e7e2a1d1a`)
Código principal: `cmj/cms/services/s_albuns.py`, `cmj/cms/views/v_albuns.py`,
`cmj/cms/migrador/`, `_templates/v8/v8/cms/albuns.html`,
`_templates/v8/v8/partials/cms/cartao_de_album.html`
Testes: `cmj/cms/tests/test_albuns.py`
Quando ler: Antes de mexer nas páginas de álbum ou na lista de álbuns do portal.

Esta é a mini-spec da parte D9 do `roteiro.md`. No portal atual, `/galerias/imagens` mostra os
álbuns de fotos: um cartão para cada galeria publicada no portal, esteja ela numa notícia, numa
página ou num documento próprio de galeria. No `cms`, as galerias das notícias e das páginas já
existem como blocos (parte D4). Esta parte copia os documentos de galeria, mostra a página de
álbum no v8 e a lista dos álbuns, paginada.

As quatro dúvidas foram decididas pelo responsável em 2026-11-29, todas na opção recomendada, e
todas as regras estão implementadas, com teste. As regras da galeria estão em `galeria.md`; as da listagem, em `listagem.md`. Os números vêm de
medição feita em 2026-11-29 no banco de desenvolvimento, com a sessão em somente leitura.

## O que os dados mostram

A lista de hoje tem 652 galerias públicas:

| Onde está a galeria | Galerias | No `cms` hoje |
| --- | --- | --- |
| Em notícia | 401 | sim, como bloco de galeria |
| Em página institucional | 9 | sim |
| Em documento de galeria | 242 | não |

Há 244 documentos de galeria, todos na seção `galerias/imagens`: 242 públicos e 2 privados. Cada
um tem título, descrição, um texto de apresentação e uma parte de galeria. Juntas, as galerias
deles citam 4.835 imagens, todas do Banco de Imagens, que ainda não estão no `cms`.

A lista é global: mostra as galerias de todo o portal, e não só as dos documentos da seção. Cada
cartão tem a primeira imagem, o título e a descrição do documento, e o número de fotos. O
clique abre um visualizador sobre a lista; o endereço da galeria, pedido direto, é recusado. Há
ainda um botão para baixar as fotos do álbum num arquivo, que é da parte D24.

Duas seções usam hoje essa tela: `galerias/imagens` e `galerias`. As 14 seções do Banco de
Imagens, que são restritas e têm outra tela, foram copiadas com a mesma apresentação delas.

## Escopo

- App que recebe o código: `cmj.cms`. A cópia fica no pacote do migrador; a consulta dos álbuns,
  num serviço; as telas, em `views/`, com templates em `_templates/v8/v8/cms/`.
- Pontos de entrada planejados: o endereço da seção de galerias, pelo despachante, com o
  parâmetro `page`; o endereço da página de álbum; o command e a task do migrador.
- Legado tocado: `_frontend/v8/src/css/temas/oficial/elementos.css` (cartão de álbum). O sigad
  é só lido.
- Fica para depois: o visualizador de imagens, com a imagem grande e a troca entre fotos, que é
  do trabalho de frontend do v8; o Banco de Imagens como tela interna (D12); a entrega da imagem
  pelo `cms` (D23); o arquivo com as fotos do álbum (D24); o compartilhamento (F7).

## Regras

### Cópia

- CMS-ALB-001 [implementado] O documento de galeria é copiado como página do tipo galeria, com o
  título, a descrição, o texto, as datas, a visibilidade e os blocos dele, como as demais
  páginas. A parte de galeria vira bloco de galeria, com os itens e as mídias de álbum
  (`galeria.md`, CMS-GAL-010 a 017).
  Evidência: `cmj/cms/migrador/origem.py::LeitorDaOrigem`,
  `cmj/cms/migrador/transformacao.py::TransformadorDePagina`.
- CMS-ALB-002 [implementado] A cópia não abre, não mede e não move arquivo: das imagens citadas são
  copiados só os registros.
  Evidência: `cmj/cms/migrador/gravacao.py::GravadorDoDestino`.
- CMS-ALB-003 [implementado] A seção do Banco de Imagens é copiada com apresentação própria, de
  acervo, e não mais como seção de galerias.
  Evidência: `cmj/cms/migrador/transformacao.py::TransformadorDeSecoes`,
  `cmj/cms/models/m_secao.py::Secao.Apresentacao`.

### Página de álbum

- CMS-ALB-010 [implementado] O endereço da página do tipo galeria abre a página no v8, com o título,
  a descrição, o texto e a grade de miniaturas da galeria, como a galeria numa notícia
  (`galeria.md`, CMS-GAL-030 a 032).
  Evidência: `cmj/cms/views/v_ligados.py::DespachoDoCms`,
  `_templates/v8/v8/partials/cms/blocos.html:38`.
- CMS-ALB-011 [implementado] Quem não lê a página recebe a resposta de endereço inexistente do v8.
  Evidência: `cmj/cms/services/s_pagina_tela.py::LocalizadorDePagina.pagina_de`.

### Lista de álbuns

- CMS-ALB-020 [implementado] O endereço da seção de apresentação galerias abre a lista de álbuns:
  um cartão para cada bloco de galeria, com pelo menos uma imagem, de página que o usuário lê e
  que tem a marca de aparecer nas listagens, qualquer que seja a seção e o tipo da página.
  Evidência: `cmj/cms/services/s_albuns.py::AlbunsQueOUsuarioLe`,
  `cmj/cms/views/v_ligados.py::DespachoDoCms`.
- CMS-ALB-021 [implementado] A ordem é a da publicação da página, da mais nova para a mais antiga; no
  empate, da criada por último para a primeira. A lista é paginada em 24, pelo parâmetro `page`,
  como a listagem de seção (`listagem.md`, CMS-LIS-012 e 013).
  Evidência: `cmj/cms/services/s_albuns.py::AlbunsQueOUsuarioLe.do`,
  `cmj/cms/services/s_albuns.py::MontadorDeAlbuns`.
- CMS-ALB-022 [implementado] O cartão tem a primeira imagem da galeria, o título e a descrição da
  página, sem marcação, a data de publicação e o número de fotos. O título é o link para a
  página que tem a galeria, na altura do bloco dela.
  Evidência: `_templates/v8/v8/partials/cms/cartao_de_album.html:2`,
  `cmj/cms/services/s_albuns.py::MontadorDeAlbuns.cartoes`.
- CMS-ALB-023 [implementado] A página restrita aparece na lista, marcada como restrita, só para quem
  a lê.
  Evidência: `cmj/cms/services/s_albuns.py::MontadorDeAlbuns.cartoes`,
  `_templates/v8/v8/partials/cms/cartao_de_album.html:6`.
- CMS-ALB-024 [implementado] A trilha é Início, as seções acima que o usuário lê e a seção, por
  último e sem link.
  Evidência: `cmj/cms/services/s_pagina_tela.py::TrilhaDasSecoes.niveis_da_secao`.

## Requisitos de segurança

Modelagem feita em 2026-11-29 sobre os dois endereços, pelos sete itens da varredura de
`docs/specs/README.md`.

- CMS-ALB-030 [implementado] A seção e as páginas são buscadas pelos serviços delas, com o usuário
  da requisição, e a contagem de páginas da lista é feita sobre a mesma consulta: o número de
  páginas não revela álbum que o usuário não lê. Item da varredura: 1.
  Evidência: `cmj/cms/services/s_albuns.py::AlbunsQueOUsuarioLe.do`,
  `cmj/cms/services/s_listagem.py::LocalizadorDeSecao.secao_de`.
- CMS-ALB-031 [implementado] A imagem de um álbum do acervo só aparece no cartão quando uma página
  que o usuário lê a cita; o álbum interno continua fora do alcance de quem não consulta o
  acervo (`galeria.md`, CMS-GAL-040). Item da varredura: 1.
  Evidência: `cmj/cms/services/s_albuns.py::MontadorDeAlbuns._primeiras_imagens`.
- CMS-ALB-032 [implementado] O cartão não mostra quem criou ou alterou a página nem o caminho do
  arquivo no armazenamento. Item da varredura: 2.
  Evidência: `_templates/v8/v8/partials/cms/cartao_de_album.html:5`.
- CMS-ALB-033 [implementado] Da requisição só é lido o parâmetro `page`, convertido para inteiro
  antes de qualquer consulta. Títulos e descrições saem com escape. Itens da varredura: 3 e 4.
  Evidência: `cmj/cms/views/v_listagem.py::SecaoDoCmsView.get`,
  `_templates/v8/v8/partials/cms/cartao_de_album.html:7`.
- CMS-ALB-034 [implementado] A lista faz um número fixo de consultas, qualquer que seja o número de
  álbuns e de fotos, e nunca lê mais de 24 álbuns nem conta as fotos uma a uma. Item da
  varredura: 7.
  Evidência: `cmj/cms/services/s_albuns.py::MontadorDeAlbuns.cartoes`,
  `cmj/cms/services/s_albuns.py::MontadorDeAlbuns._primeiras_imagens`.

## Desenho

| Peça | Onde | Padrão | Papel |
| --- | --- | --- | --- |
| Tipos de página do migrador | migrador | | O documento de galeria entra entre os tipos copiados |
| Apresentação de acervo | model e migrador | | O Banco de Imagens deixa de ser seção de galerias |
| `AlbunsQueOUsuarioLe` | serviços | Query Object | Os blocos de galeria das páginas que o usuário lê, na ordem |
| `CartaoDeAlbum`, `AlbunsProntos` | serviços | Value Object | Os dados prontos para o template |
| `MontadorDeAlbuns` | serviços | Builder | A página pedida da lista, com a primeira imagem e a contagem de cada álbum |
| `AlbunsDoCmsView` | views | | Herda das telas de seção; lê `page` e responde |
| `ConferidorDeAlbuns` | conferência | | Camada `albuns` do `cms_conferir`: a lista inteira, na mesma ordem nos dois portais |

## Diferenças esperadas na conferência

- A galeria sem imagem aparece na lista de hoje, com zero fotos, e não é álbum no `cms`. São 2.
- A galeria de página pública sob seção restrita aparece na lista de hoje e não na do `cms`
  (`migrador.md`, CMS-MIG-061). É 1.
- A seção `galerias` responde como inexistente no portal atual e abre a lista no `cms`
  (`migrador.md`, CMS-MIG-053).

## Riscos de segurança

Nenhum: a parte só lê o legado (2026-11-29).

## Dúvidas

- D1. Quais galerias a lista mostra (CMS-ALB-020). Opções: (a) todas as do portal, como hoje:
  as das notícias, as das páginas e as dos documentos de galeria, 652 públicas; (b) só as dos
  documentos de galeria, 242, e as das notícias ficam só nas notícias. Recomendação: (a).
  Decisão (2026-11-29): (a).
- D2. O clique no cartão (CMS-ALB-022). Hoje ele abre um visualizador sobre a lista. Opções: (a)
  leva à página que tem a galeria, na altura dela, onde está a grade de miniaturas; (b) abre um
  visualizador sobre a lista, o que pede um componente Vue novo. Recomendação: (a), com o
  visualizador deixado para o trabalho de frontend do v8, onde ele serve também à galeria das
  notícias. Decisão (2026-11-29): (a).
- D3. A página de álbum (CMS-ALB-010). Opções: (a) a mesma tela das páginas, com o texto e a
  grade de miniaturas; (b) uma tela própria de álbum. Recomendação: (a). Decisão (2026-11-29): (a).
- D4. A seção `galerias` (CMS-ALB-020). Ela é privada no portal atual e migra como pública por
  acerto antigo (`migrador.md`, CMS-MIG-053). Opções: (a) abre a mesma lista de álbuns que
  `galerias/imagens`, como faria hoje para quem a lê; (b) não é atendida pelo `cms`.
  Recomendação: (a). Decisão (2026-11-29): (a).

## Fora do escopo

- Visualizador de imagens.
- Arquivo com as fotos do álbum.
- Banco de Imagens como tela interna e envio de fotos.
