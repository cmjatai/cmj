# CMS: arquivo no texto

Status: implementado; aprovado pelo responsável em 2026-11-29
Última verificação: 2026-11-29 (commit `a412c156b`)
Código principal: `cmj/cms/migrador/transformacao.py`, `cmj/cms/services/s_arquivo.py`,
`cmj/cms/services/s_pagina_tela.py`, `_templates/v8/v8/partials/cms/blocos.html`
Testes: `cmj/cms/tests/test_arquivo.py`
Quando ler: Antes de mexer no bloco de arquivo da página ou no cartão com o link do arquivo.

Esta é a mini-spec da parte D3 do `roteiro.md`. No portal atual, a parte de arquivo de uma
notícia ou de uma página aparece como um cartão com ícone, título e descrição, que abre o
arquivo. No `cms` ela vira um bloco de arquivo, que aponta a mídia. Com isso entram no v8 as
notícias e as páginas que só esperavam por esse bloco.

As três dúvidas foram decididas pelo responsável em 2026-11-29, todas na opção recomendada, e
todas as regras estão implementadas, com teste. As regras gerais estão em `modelo.md`, CMS-MOD-035 e 050,
e em `migrador.md`, CMS-MIG-067, 082 e 091. Os números vêm de medição feita em 2026-11-29 no
banco de desenvolvimento, com a sessão em somente leitura.

## O que os dados mostram

Nas notícias e nas páginas institucionais há 124 partes de arquivo, em 115 documentos: 122
arquivos são PDF e 1 é documento de texto; 1 parte não tem mídia. Cinquenta têm título e 26 têm
descrição. Uma notícia guarda o arquivo num contêiner de arquivos, tipo de contêiner que no
portal atual também oferece os arquivos dele juntados num só.

Dos 115 documentos, 114 só esperam por este bloco. O outro tem também galeria e continua
esperando a parte D4.

## Escopo

- App que recebe o código: `cmj.cms`. A cópia fica no pacote do migrador, e a exibição, na
  parcial de blocos de `_templates/v8/v8/partials/cms/`.
- Pontos de entrada planejados: o endereço da notícia e o da página, que já existem, e o command
  e a task do migrador.
- Legado tocado: `_frontend/v8/src/css/temas/oficial/elementos.css` (cartão do arquivo, que pede
  rebuild do v8, deixado para o final). O sigad é só lido.
- Fica para depois: a entrega do arquivo pelo `cms`, com a conferência de leitura (D23); o
  arquivo único montado de um contêiner de arquivos (D24).

## Regras

### Cópia

- CMS-ARQ-001 [implementado] É copiada a notícia ou a página cujo conteúdo é só texto, imagem,
  vídeo, áudio e arquivo. A que tem galeria continua esperando a parte dela.
  Evidência: `cmj/cms/migrador/origem.py::LeitorDaOrigem`,
  `cmj/cms/migrador/origem.py::LeitorDaOrigem.capas`.
- CMS-ARQ-002 [implementado] A parte de arquivo vira bloco de arquivo, com o título, a descrição e
  o autor dela, apontando a mídia, com as versões e o caminho do arquivo copiados como os da
  imagem.
  Evidência: `cmj/cms/migrador/transformacao.py::TransformadorDePagina`,
  `cmj/cms/migrador/gravacao.py::GravadorDoDestino`.
- CMS-ARQ-003 [implementado] A parte de arquivo sem mídia, ou cuja mídia fica sem versão com
  arquivo, não vira bloco e sai como divergência (`migrador.md`, CMS-MIG-067 e 083).
  Evidência: `cmj/cms/migrador/transformacao.py::TransformadorDePagina.arquivo`,
  `cmj/cms/migrador/transformacao.py::TransformadorDePagina`.
- CMS-ARQ-004 [implementado] O endereço da parte vira o caminho canônico da mídia: é o endereço em
  que o arquivo abre hoje.
  Evidência: `cmj/cms/migrador/gravacao.py::GravadorDoDestino._midia`.
- CMS-ARQ-005 [implementado] O contêiner de arquivos é tratado como um contêiner comum: os arquivos
  dele viram blocos, um a um, na ordem.
  Evidência: `cmj/cms/migrador/origem.py::LeitorDaOrigem`.

### Exibição

- CMS-ARQ-010 [implementado] O bloco de arquivo aparece como um cartão com o título, ou "Arquivo"
  quando não há, a descrição, o autor e o tipo do arquivo. O título é o link, que abre o arquivo
  em outra aba, no endereço da mídia.
  Evidência: `_templates/v8/v8/partials/cms/blocos.html:22`,
  `cmj/cms/services/s_pagina_tela.py::MontadorDaPagina._bloco`.
- CMS-ARQ-011 [implementado] O tipo exibido sai do tipo de conteúdo da versão em uso, por uma lista
  curta de nomes (PDF, documento, planilha, imagem); fora dela, "Arquivo". O `cms` não lê o
  arquivo para saber o tipo nem o tamanho.
  Evidência: `cmj/cms/services/s_arquivo.py::NomeDoTipoDeArquivo`,
  `cmj/cms/services/s_pagina_tela.py::MontadorDaPagina._tipos_de_conteudo`.
- CMS-ARQ-012 [implementado] O bloco cuja mídia não tem endereço não é exibido.
  Evidência: `cmj/cms/services/s_pagina_tela.py::MontadorDaPagina._bloco`.

## Requisitos de segurança

Modelagem feita em 2026-11-29 sobre a cópia e a exibição, pelos sete itens da varredura de
`docs/specs/README.md`.

- CMS-ARQ-020 [implementado] O link do arquivo é montado do caminho gravado da mídia, nunca de valor
  da requisição nem do caminho do arquivo no armazenamento, que não aparece na página.
  Item da varredura: 3.
  Evidência: `cmj/cms/services/s_pagina_tela.py::MontadorDaPagina._bloco`,
  `_templates/v8/v8/partials/cms/blocos.html:25`.
- CMS-ARQ-021 [implementado] A cópia não abre, não mede e não move arquivo: copia o caminho, o tipo
  de conteúdo, quem enviou e a data da versão. Item da varredura: 3.
  Evidência: `cmj/cms/migrador/transformacao.py::TransformadorDePagina`,
  `cmj/cms/migrador/gravacao.py::GravadorDoDestino`.
- CMS-ARQ-022 [implementado] O bloco segue a leitura da página, e a página não mostra quem enviou o
  arquivo nem a data de revisão dele. Item da varredura: 2.
  Evidência: `cmj/cms/services/s_leitura.py:133`, `_templates/v8/v8/partials/cms/blocos.html:24`.
- CMS-ARQ-023 [implementado] Título e autor saem com escape, a descrição, pela tag de conteúdo do
  `cms`, e o link abre em outra aba sem dar à página aberta acesso à do portal.
  Item da varredura: 4.
  Evidência: `_templates/v8/v8/partials/cms/blocos.html:25`.

## Desenho

| Peça | Onde | Padrão | Papel |
| --- | --- | --- | --- |
| Transformação da parte | migrador | Strategy | Parte de arquivo para a projeção do bloco, com a mídia |
| `NomeDoTipoDeArquivo` | serviços | Strategy | Do tipo de conteúdo para o nome exibido |
| Parcial do bloco | templates | | O cartão do arquivo |

## Riscos de segurança

Nenhum: a parte só lê o legado (2026-11-29).

## Dúvidas

- D1. Contêiner de arquivos (CMS-ARQ-005). Uma notícia usa esse tipo de contêiner, com um
  arquivo. Opções: (a) no v8 os arquivos aparecem um a um, e o arquivo único montado fica para a
  D24; (b) a notícia espera a D24. Recomendação: (a). Decisão (2026-11-29): (a).
- D2. O que o cartão mostra (CMS-ARQ-010 e 022). Hoje ele mostra também a data da última revisão
  e o nome de quem a fez. Opções: (a) título, descrição, autor e tipo do arquivo, sem data de
  revisão e sem nome de usuário, como `servicos.md` decide para a página (CMS-SRV-042); (b) como
  hoje. Recomendação: (a). Decisão (2026-11-29): (a).
- D3. Como o arquivo abre. Opções: (a) link em outra aba, no endereço de hoje, que o portal
  atual continua entregando até a D23; (b) visualizador de PDF dentro da página.
  Recomendação: (a). Decisão (2026-11-29): (a).

## Fora do escopo

- Entrega do arquivo e conferência de leitura pelo `cms`.
- Arquivo único montado de um contêiner de arquivos e pacote de galeria.
- Envio de arquivo: o `cms` está em somente leitura.
