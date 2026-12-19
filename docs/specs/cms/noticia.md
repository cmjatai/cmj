# CMS: página de notícia

Status: implementado; a tela foi aprovada pelo responsável em 2026-11-29
Última verificação: 2026-11-29 (commit `34301af5d`)
Código principal: `cmj/cms/services/s_noticia.py`, `cmj/cms/migrador/`,
`cmj/cms/views/v_pagina.py`, `_templates/v8/v8/cms/noticia.html`,
`_templates/v8/v8/partials/cms/`
Testes: `cmj/cms/tests/test_noticia.py`
Quando ler: Antes de mexer na página de notícia do v8 ou na cópia das notícias, com parlamentares,
matérias e apelidos.

Esta é a mini-spec da parte D1 do `roteiro.md`, a primeira fatia pública da Fase D. A página
institucional (C3) provou o caminho com 29 páginas. A notícia é o grosso do conteúdo: a parte
copia as notícias de texto e imagem, com os parlamentares e as matérias ligados a elas, e mostra
a página de notícia no v8, no mesmo endereço, com o que a de hoje tem em volta do texto: os
parlamentares, as matérias, a anterior e a próxima, e as relacionadas.

As sete dúvidas foram decididas pelo responsável em 2026-11-29, todas na opção recomendada, e
todas as regras estão implementadas, com teste. As regras gerais da cópia estão em `migrador.md`,
CMS-MIG-060 a 094; as da leitura, em `servicos.md`, CMS-SRV-030 a 035. Os números vêm de medição
feita em 2026-11-29 no banco de desenvolvimento, com a sessão em somente leitura.

## O que os dados mostram

O sigad tem 11.824 notícias. Pelo conteúdo:

| Grupo | Notícias |
| --- | --- |
| Só texto e imagem | 11.127 |
| Com vídeo, áudio, galeria ou arquivo no conteúdo | 697 |

Das 11.824: 10.701 são públicas, 1.118 restritas e 5 privadas; 10.588 estão na seção `noticias`
e 1.115 sob `old`; 8.441 têm parlamentar ligado, 2.620 têm matéria legislativa e 44 têm seção
relacionada; 7.422 têm endereço do portal anterior; 11.816 guardam texto no próprio documento,
além dos blocos; 5 estão fora das listagens. Nenhuma notícia pública está sem data de
publicação.

## Escopo

- App que recebe o código: `cmj.cms`. A cópia fica no pacote do migrador; a regra de anterior,
  próxima e relacionadas, num serviço; a tela, em `views/`, com template em
  `_templates/v8/v8/cms/`.
- Pontos de entrada planejados: o endereço da notícia, pelo despachante, só com a troca de
  portal ligada; e o command e a task do migrador, que já existem.
- Legado tocado: `_frontend/v8/src/css/temas/oficial/elementos.css`, com o estilo dos
  parlamentares, das matérias e dos cartões de notícia, o que pede rebuild do v8 (fica para o
  final, por decisão do responsável). O sigad e os apps do SAPL são só lidos.
- Fica para as partes seguintes: a notícia com vídeo, áudio, arquivo ou galeria (D2 a D4); a
  listagem da seção de notícias (D5); a notícia aberta pelo endereço da página de um
  parlamentar (D13); o endereço curto e o código de barras (D25); compartilhamento e aviso da
  LGPD (F7).

## Regras

### Cópia

- CMS-NOT-001 [implementado] É copiada a notícia cujo conteúdo é só texto e imagem. A que tem vídeo,
  áudio, galeria ou arquivo não é copiada nesta parte e continua só no portal atual.
  Evidência: `cmj/cms/migrador/origem.py::LeitorDaOrigem.capas`.
- CMS-NOT-002 [implementado] A notícia migra como página do tipo notícia, pelas mesmas regras da
  página institucional: agregado inteiro, identidade pela origem, impressão digital em dois
  níveis, exclusão por ausência e HTML pela política do `cms` (`migrador.md`).
  Evidência: `cmj/cms/migrador/transformacao.py::TransformadorDePagina`,
  `cmj/cms/migrador/origem.py::LeitorDaOrigem`.
- CMS-NOT-003 [implementado] As ligações da notícia com parlamentares, com matérias legislativas e
  com seções relacionadas são copiadas.
  Evidência: `cmj/cms/migrador/transformacao.py::TransformadorDePagina.projetar`,
  `cmj/cms/migrador/gravacao.py::GravadorDoDestino._gravar_pagina`.
- CMS-NOT-004 [implementado] A página institucional ligada a matéria ou a parlamentar, que a parte
  C3 deixou de fora, passa a ser copiada, com as mesmas ligações.
  Evidência: `cmj/cms/migrador/origem.py::LeitorDaOrigem.capas`.
- CMS-NOT-005 [implementado] O endereço do portal anterior vira apelido da página, e o de uma parte
  de imagem, apelido da mídia (`migrador.md`, CMS-MIG-092). O apelido que colide com outro
  endereço não é gravado e sai como divergência. O endereço antigo com ponto ou com parâmetros
  não é endereço de conteúdo do `cms`: não vira apelido e continua atendido pelo portal atual.
  Evidência: `cmj/cms/migrador/transformacao.py::TransformadorDePagina`,
  `cmj/cms/migrador/gravacao.py::GravadorDoDestino._gravar_pagina`,
  `cmj/cms/migrador/gravacao.py::GravadorDoDestino._midia`.
- CMS-NOT-006 [implementado] A carga inicial das notícias é feita pelo command, sem teto. Depois
  dela, a task leva as mudanças, com o teto dela.
  Evidência: `cmj/cms/management/commands/cms_migrar.py::Command.handle`.

### Tela

- CMS-NOT-010 [implementado] O endereço canônico de uma notícia copiada abre a página de notícia no
  v8. O tipo só é ligado no despachante depois da aprovação visual do responsável; antes, pela
  configuração de conferência (`pagina-institucional.md`, CMS-PIN-034). A notícia foi aprovada
  em 2026-11-29 e está ligada.
  Evidência: `cmj/cms/views/v_ligados.py::DespachoDoCms`,
  `cmj/cms/views/v_pagina.py::PaginaDoCmsView`.
- CMS-NOT-011 [implementado] A página usa o layout `app_topbar` e mostra, nesta ordem: os
  parlamentares ligados, o título, a descrição, o autor e a data de publicação, os blocos, as
  matérias ligadas, a anterior e a próxima, e as relacionadas.
  Evidência: `_templates/v8/v8/cms/noticia.html:6`.
- CMS-NOT-012 [implementado] Cada parlamentar ligado aparece com o avatar e o nome parlamentar, e
  leva à página dele no portal, que é a seção do parlamentar, quando o usuário a lê. O avatar é
  o do v8 (`docs/specs/v8/avatar.md`): a fotografia recortada pelo enquadramento do cadastro, em
  256 px, decorativo porque o nome vem ao lado; sem fotografia, as iniciais do nome. (Até
  2026-12-05 saía o arquivo original da fotografia, e o parlamentar sem fotografia aparecia só
  com o nome.)
  Evidência: `_templates/v8/v8/partials/cms/parlamentares.html:8`,
  `cmj/cms/services/s_noticia.py::LigacoesDaPagina`,
  `cmj/cms/services/s_noticia.py::LigacoesDaPagina.parlamentares_de`.
- CMS-NOT-013 [implementado] Cada matéria ligada aparece com a sigla do tipo, o número e o ano, a
  data de apresentação, a autoria e a ementa, e leva à tela da matéria. O texto original é
  oferecido quando existe.
  Evidência: `_templates/v8/v8/partials/cms/materias.html:1`,
  `cmj/cms/services/s_noticia.py::LigacoesDaPagina.parlamentares_de`.
- CMS-NOT-014 [implementado] A trilha é o Início, as seções acima e a notícia (`trilhas.md`,
  CMS-TRI-017).
  Evidência: `cmj/cms/views/v_pagina.py::PaginaDoCmsView`.
- CMS-NOT-015 [implementado] A página tem título de aba e descrição nas metatags e não tem Vue.
  Evidência: `_templates/v8/v8/cms/noticia.html:4`.
- CMS-NOT-016 [implementado] A página institucional ligada a parlamentar ou a matéria mostra essas
  ligações com as mesmas peças da notícia.
  Evidência: `_templates/v8/v8/cms/pagina.html:1`,
  `cmj/cms/services/s_noticia.py::VizinhasDaNoticia._prontas`.

### Anterior, próxima e relacionadas

- CMS-NOT-020 [implementado] A anterior e a próxima são procuradas, pela data de publicação, entre
  as notícias da mesma seção que o usuário lê e que têm a marca de aparecer nas listagens: as
  que têm algum dos parlamentares da notícia ou, quando ela não tem parlamentar, as que também
  não têm. A notícia sem data de publicação não tem as duas.
  Evidência: `cmj/cms/services/s_noticia.py::VizinhasDaNoticia.candidatas`,
  `cmj/cms/services/s_noticia.py::PrimeiraImagem._de_galeria`.
- CMS-NOT-021 [implementado] As relacionadas são até 4 notícias, as mais recentes, de qualquer
  seção, que o usuário lê e que têm a marca de aparecer nas listagens: com algum dos
  parlamentares da notícia ou, quando ela não tem, sem parlamentar.
  Evidência: `cmj/cms/services/s_noticia.py::VizinhasDaNoticia.candidatas`.
- CMS-NOT-022 [implementado] Anterior, próxima e relacionadas são sempre do tipo notícia, e a
  própria notícia nunca aparece entre elas.
  Evidência: `cmj/cms/services/s_noticia.py::PrimeiraImagem._de_galeria`.
- CMS-NOT-023 [implementado] Cada uma aparece com o título, a data de publicação e a primeira
  imagem dela, quando tem, e leva ao endereço canônico.
  Evidência: `cmj/cms/services/s_noticia.py::VizinhasDaNoticia.de`,
  `_templates/v8/v8/partials/cms/vizinha.html:1`.
- CMS-NOT-024 [implementado] A regra fica num serviço só, que recebe a página e o usuário. A tela
  não escreve consulta.
  Evidência: `cmj/cms/services/s_noticia.py::PrimeiraImagem._de_galeria`.

## Requisitos de segurança

Modelagem feita em 2026-11-29 sobre o endereço da notícia e a cópia, pelos sete itens da
varredura de `docs/specs/README.md`.

- CMS-NOT-030 [implementado] A notícia que o usuário não lê responde como endereço inexistente, pelo
  v8. Vale para a restrita, a privada, a pública fora do período e a pública sob seção restrita.
  Item da varredura: 1.
  Evidência: `cmj/cms/views/v_pagina.py::PaginaDoCmsView`.
- CMS-NOT-031 [implementado] Anterior, próxima e relacionadas saem do serviço de leitura da página:
  a notícia que o usuário não lê não aparece ali, nem o título. Item da varredura: 1.
  Evidência: `cmj/cms/services/s_noticia.py::PrimeiraImagem._de_galeria`.
- CMS-NOT-032 [implementado] A tela só responde a `GET` e `HEAD` e não grava nada: abrir a notícia
  não cria endereço curto nem registro nenhum. Item da varredura: 1.
  Evidência: `cmj/cms/views/v_pagina.py:21`.
- CMS-NOT-033 [implementado] Do parlamentar a página mostra só o nome parlamentar e a fotografia, e
  da matéria, o que a tela pública da matéria já mostra. Nenhum dado pessoal além desses.
  Item da varredura: 2.
  Evidência: `cmj/cms/services/s_noticia.py:65`.
- CMS-NOT-034 [implementado] Título, descrição, autor, nomes e ementa saem com escape, e o HTML dos
  blocos, só pela tag de conteúdo do `cms`. Item da varredura: 4.
  Evidência: `_templates/v8/v8/cms/noticia.html:9`, `_templates/v8/v8/partials/cms/materias.html:1`.
- CMS-NOT-035 [implementado] A página faz um número fixo de consultas, que não cresce com o número
  de blocos, de parlamentares, de matérias nem de notícias da seção. Item da varredura: 7.
  Evidência: `cmj/cms/services/s_noticia.py::VizinhasDaNoticia.de`,
  `cmj/cms/services/s_noticia.py::LigacoesDaPagina`.
- CMS-NOT-036 [implementado] A execução da task continua com custo limitado depois da carga: a
  detecção de mudança das notícias é feita no banco, e só a que mudou é lida e transformada.
  Item da varredura: 7.
  Evidência: `cmj/cms/migrador/origem.py::LeitorDaOrigem.ids_de_album`.

## Desenho

| Peça | Onde | Padrão | Papel |
| --- | --- | --- | --- |
| Escopo da cópia | migrador | Specification | Quais documentos raiz esta versão copia: tipo e partes aceitas |
| `VizinhasDaNoticia` | serviços | Query Object | Anterior, próxima e relacionadas, pela leitura do usuário |
| `PessoasEMaterias` | serviços | Repository | Parlamentares e matérias ligados, lidos dos apps do SAPL, com consultas fixas |
| `NoticiaPronta` | serviços | Value Object | O que o template recebe |
| `MontadorDaNoticia` | serviços | Builder, sobre o montador da página | Junta a página, as ligações e as vizinhas |
| Tela da notícia | `views/` | View sobre a base de página do v8 | Busca pelo serviço e responde |

## Riscos de segurança

Nenhum: a parte só lê o legado (2026-11-29).

## Dúvidas

- D1. Quais notícias a parte copia (CMS-NOT-001). Opções: (a) as 11.127 de texto e imagem; as
  697 com vídeo, áudio, galeria ou arquivo esperam as partes D2 a D4; (b) todas, deixando de
  fora os blocos que ainda não existem, o que mostraria notícia incompleta no v8.
  Recomendação: (a), como na página institucional. Decisão (2026-11-29): (a).
- D2. Anterior e próxima (CMS-NOT-020). Hoje são procuradas na mesma seção, entre as notícias
  com algum dos parlamentares da notícia, ou sem parlamentar quando ela não tem. Opções: (a)
  manter essa regra; (b) simplificar: a anterior e a próxima da seção, pela data, sem olhar
  parlamentar. Recomendação: (a): é o comportamento de hoje, e na notícia de um vereador leva à
  próxima dele. Decisão (2026-11-29): (a).
- D3. Relacionadas (CMS-NOT-021). Hoje são 4 notícias de qualquer seção, pelo mesmo critério de
  parlamentar; com mais de 4 parlamentares, sai uma por parlamentar. Opções: (a) as 4 mais
  recentes pelo critério de parlamentar, sem a regra especial de "uma por parlamentar"; (b)
  igual a hoje, com a regra especial; (c) sem relacionadas. Recomendação: (a): a regra especial
  dá resultado em ordem de cadastro do parlamentar, e não por data. Decisão (2026-11-29): (a).
- D4. Endereço curto e código de barras. Hoje a página os mostra, e é a leitura da página que
  cria o endereço curto de quem ainda não tem, o que o `cms` não faz em `GET`. Opções: (a) não
  aparecem nesta parte; entram na D25, com o levantamento dos endereços curtos; (b) a página
  mostra o endereço curto que já existe, sem criar. Recomendação: (a). Decisão (2026-11-29): (a).
- D5. Matérias ligadas (CMS-NOT-013). Hoje o bloco de cada matéria traz também a localização
  atual, o status, a última tramitação e as idas a plenário. Opções: (a) o essencial: tipo,
  número, ano, data, autoria, ementa e o texto original, com o link para a tela da matéria, onde
  está o resto; (b) tudo o que aparece hoje. Com (b) a página passa a fazer consultas de
  tramitação e de votação por matéria. Recomendação: (a). Decisão (2026-11-29): (a).
- D6. Notícia aberta pelo endereço da página do parlamentar (`/parlamentar/<nome>/<notícia>`).
  Hoje esse endereço mostra a mesma notícia, com anterior e próxima só daquele parlamentar.
  Opções: (a) continua no portal atual até a parte D13, da página do parlamentar; (b) entra
  nesta parte. Recomendação: (a). Decisão (2026-11-29): (a).
- D7. Carga no desenvolvimento (CMS-NOT-006). Opções: (a) rodo a carga das notícias no banco de
  desenvolvimento pelo command, para a conferência e os prints; são cerca de 11 mil páginas e
  as mídias delas; (b) carga só de uma amostra. Recomendação: (a): a paridade de conteúdo por
  amostra e o custo da task só se medem com a carga inteira. Decisão (2026-11-29): (a).

## Fora do escopo

- Listagem de notícias e capa do portal.
- Vídeo, áudio, arquivo e galeria no conteúdo.
- Entrega do arquivo de imagem e miniaturas pelo `cms`: as imagens continuam saindo pelo portal
  atual, no mesmo endereço.
- Edição: o `cms` está em somente leitura.
