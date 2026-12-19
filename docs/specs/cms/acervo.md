# CMS: acervo

Status: implementado; aprovado pelo responsável em 2026-11-30
Última verificação: 2026-11-30 (commit `cffd3833e`)
Código principal: `cmj/cms/services/s_acervo.py`, `cmj/cms/views/v_acervo.py`,
`cmj/cms/migrador/`, `_templates/v8/v8/cms/acervo.html`, `_templates/v8/v8/cms/album.html`
Testes: `cmj/cms/tests/test_acervo.py`
Quando ler: Antes de mexer no Banco de Imagens, nos álbuns e mídias do acervo, no grupo `CMS -
Acervo` ou na tela interna.

Esta é a mini-spec da parte D12 do `roteiro.md`. No portal atual, o Banco de Imagens é uma
árvore de seções restritas, uma por ano, com os álbuns de fotos da casa: é o acervo de onde as
galerias das notícias tiram as imagens. No `cms` o álbum é interno (`modelo.md`, CMS-MOD-053) e
hoje só existem os álbuns e as imagens que alguma galeria cita. Esta parte copia o resto do
acervo e mostra, no v8, a tela interna dele, para quem tem a permissão de consultar o acervo.

As oito dúvidas foram decididas pelo responsável em 2026-11-29, e todas as regras estão
implementadas, com teste. As regras gerais estão em `servicos.md`, CMS-SRV-036, 037, 057, 090 e 114, e em `galeria.md`,
CMS-GAL-010 a 021 e 040. Os números vêm de medição feita em 2026-11-29 no banco de
desenvolvimento, com a sessão em somente leitura.

## O que os dados mostram

O Banco de Imagens tem 14 seções de ano, de `banco-de-imagens/2013` a `banco-de-imagens/2026`,
todas restritas, sob a seção `banco-de-imagens`, também restrita.

| O que | No portal atual | No `cms` hoje | No `cms` depois da D9 | Falta para esta parte |
| --- | --- | --- | --- | --- |
| Álbuns | 768 | 400 | 639 | 129 |
| Imagens | 60.316 | 10.184 | 14.982 | 45.334 |

Dos 768 álbuns, 458 são restritos, 309 são públicos e 1 é privado. Das imagens, 34.452 são
restritas e 25.864 são públicas, 14.378 destas em álbum que não é público. Todas as imagens têm
mídia, com uma versão cada: 59.979 JPEG, 333 PNG e 4 TIFF. Quase todas têm descrição e autor, e
576 têm título. Pelo tamanho: 202 álbuns têm até 20 imagens, 358 têm de 21 a 100, 184 têm de 101
a 300, 22 têm mais de 300 e 2 não têm imagem.

A tela de hoje:

- o endereço da seção de ano mostra os álbuns dela que o usuário lê, 24 por página, do mais novo
  para o mais antigo: a primeira imagem, o título, a descrição e o número de fotos;
- o endereço do álbum mostra a grade de miniaturas das imagens dele;
- cada miniatura leva à página da imagem, com o título, a descrição, a imagem grande e o link de
  volta para o álbum.

Quem lê hoje: as seções são restritas, e a seção restrita é lida por quem está no grupo
`Sigad - Visualização de itens com Status de Restrito`, que tem 30 pessoas no banco de
desenvolvimento (conferido em 2026-11-30). Quatro seções de ano
têm regra por permissão, que as mesmas pessoas atendem. Cinco pessoas criaram os álbuns.

Hoje o álbum público e a imagem pública abrem pelo endereço para qualquer pessoa, mesmo estando
sob seção restrita: o portal atual confere a visibilidade do próprio registro. No `cms` o álbum
não tem visibilidade: é interno para todos, e a imagem dele só chega ao público quando uma
página a cita (`galeria.md`, CMS-GAL-040).

Nenhum bloco de texto do `cms` aponta direto para um endereço do Banco de Imagens: as páginas
só usam o acervo pelas citações das galerias.

No `cms`, a permissão de consultar o acervo é a de listar álbuns (`cms.list_album`), que o
serviço do álbum e o da mídia já consultam. Nenhum grupo a recebe ainda.

## Escopo

- App que recebe o código: `cmj.cms`. A cópia fica no pacote do migrador; a consulta do acervo,
  num serviço; as telas, em `views/`, com templates em `_templates/v8/v8/cms/`.
- Pontos de entrada: o endereço da seção de apresentação acervo e o do álbum, pelo
  despachante, com o parâmetro `page`; o command e a task do migrador; as rotas geradas
  `/api/cms/album/` e `/api/cms/midia/`, que já existem e passam a ter quem as leia.
- Legado tocado: `cmj/globalrules/map_rules.py` (o grupo novo `CMS - Acervo`, com a permissão de
  consultar o acervo) e `_frontend/v8/src/css/temas/oficial/elementos.css` (cartão de álbum e
  grade, se a da D9 não bastar). O sigad é só lido.
- Depende da D9 (`albuns.md`, CMS-ALB-003): a apresentação de acervo das 14 seções de ano.
- Fica para depois: a entrega da imagem pelo `cms`, com a conferência de leitura (D23); o
  arquivo com as fotos do álbum (D24); o visualizador de imagens, que é do trabalho de frontend
  do v8; o envio de fotos, a edição de álbum e a escolha de imagem do acervo para uma galeria
  (Fase F).

## Regras

### Cópia

- CMS-ACV-001 [implementado] Todo álbum do Banco de Imagens que não é privado é copiado como
  `Album`, com o título, a descrição, a data e a seção de ano dele, tenha ou não imagem citada
  por alguma página.
  Evidência: `cmj/cms/migrador/origem.py::LeitorDaOrigem.ids_de_pagina`,
  `cmj/cms/migrador/transformacao.py:732`.
- CMS-ACV-002 [implementado] Toda imagem de um álbum copiado vira mídia do álbum, com o título, a
  descrição, o autor, a ordem dela no álbum, as versões e o caminho, como a imagem citada
  (`galeria.md`, CMS-GAL-012). A imagem sem versão com arquivo sai como divergência.
  Evidência: `cmj/cms/migrador/transformacao.py::TransformadorDeAlbum`,
  `cmj/cms/migrador/transformacao.py::TransformadorDeAlbum.projetar`.
- CMS-ACV-003 [implementado] A cópia não abre, não mede e não move arquivo: copia o caminho, o tipo
  de conteúdo, quem enviou e a data da versão.
  Evidência: `cmj/cms/migrador/gravacao.py::GravadorDoDestino`.
- CMS-ACV-004 [implementado] O álbum privado não é copiado e sai como divergência. Se uma galeria
  cita imagem dele, a imagem continua vindo pela citação, como hoje.
  Evidência: `cmj/cms/migrador/migrador.py::MigradorDoSigad._pagina`,
  `cmj/cms/migrador/origem.py::LeitorDaOrigem._citacoes`.
- CMS-ACV-005 [implementado] O álbum é uma unidade de trabalho do migrador, com impressão digital
  própria: a task copia o álbum novo e o que mudou, dentro do teto dela, e a carga inicial é
  feita pelo command, sem teto. No teto, um álbum pesa como dez páginas. O álbum cuja projeção
  não mudou não é regravado.
  Evidência: `cmj/cms/migrador/migrador.py::MigradorDoSigad._pagina`,
  `cmj/cms/migrador/migrador.py::MigradorDoSigad`,
  `cmj/cms/migrador/gravacao.py::GravadorDoDestino.acervo`.
- CMS-ACV-006 [implementado] O álbum que some da origem é apagado do `cms` com as mídias dele que
  nenhuma página cita; a mídia citada fica, sem álbum. A imagem que some de um álbum segue a
  mesma regra. A exclusão respeita o limite de exclusão do migrador.
  Evidência: `cmj/cms/migrador/gravacao.py::GravadorDoDestino`,
  `cmj/cms/migrador/migrador.py::MigradorDoSigad._albuns`.
- CMS-ACV-007 [implementado] O endereço que o álbum tem hoje é copiado como caminho canônico dele.
  Evidência: `cmj/cms/migrador/gravacao.py::GravadorDoDestino.acervo`,
  `cmj/cms/models/m_caminho.py::Caminho`.

### Acesso

- CMS-ACV-010 [implementado] A permissão de consultar o acervo é a de listar álbuns. Ela fica num
  grupo próprio, `CMS - Acervo`, com a de ver o detalhe do álbum e a de listar e ver o detalhe
  da mídia. O grupo nasce vazio e é preenchido pelo responsável; o grupo de leitura de conteúdo
  restrito não a recebe (D3; ajusta `servicos.md`, D10). Nenhuma permissão de gravação vai para
  grupo nesta parte.
  Evidência: `cmj/globalrules/map_rules.py::rules_cms_acervo`,
  `cmj/cms/services/s_acervo.py::ConsultaAoAcervo`.
- CMS-ACV-011 [implementado] A tela do acervo exige ler a seção e ter a permissão de consultar o
  acervo. Quem lê a seção por regra de acesso e não tem a permissão não vê álbum nenhum.
  Evidência: `cmj/cms/views/v_acervo.py::AcervoDoCmsView.get`,
  `cmj/cms/services/s_acervo.py::LocalizadorDeAlbum.album_de`.
- CMS-ACV-012 [implementado] O álbum não tem visibilidade própria: o que era público no portal
  atual passa a ser lido só por quem consulta o acervo.
  Evidência: `cmj/cms/services/s_leitura.py:168`.

- CMS-ACV-013 [implementado] O menu do usuário do v8 tem o item "Banco de Imagens", que leva à
  seção de entrada do acervo, só para quem o consulta e lê essa seção (D8). O item vem do
  `cms`, pela porta de menu: o v8 não conhece o endereço.
  Evidência: `cmj/cms/services/s_menu_do_site.py::FonteDoMenuDoSite.do_usuario`,
  `cmj/cms/services/s_acervo.py::EntradaDoAcervo`,
  `cmj/v8/services/s_menu.py::PortaDeMenu.do_usuario`.

### Lista de álbuns

- CMS-ACV-020 [implementado] O endereço da seção de apresentação acervo abre a lista dos álbuns da
  seção, do mais novo para o mais antigo pela data do álbum; no empate, do criado por último
  para o primeiro. A lista é paginada em 24, pelo parâmetro `page`, como a listagem de seção
  (`listagem.md`, CMS-LIS-012 e 013).
  Evidência: `cmj/cms/services/s_acervo.py::AlbunsDaSecao`,
  `cmj/cms/services/s_acervo.py::MontadorDoAcervo`, `cmj/cms/views/v_ligados.py::DespachoDoCms`.
- CMS-ACV-021 [implementado] O cartão do álbum tem a primeira imagem, o título, que é o link para o
  álbum, a descrição sem marcação, a data e o número de fotos. O álbum sem imagem aparece sem
  imagem, com zero fotos.
  Evidência: `cmj/cms/services/s_acervo.py::MontadorDoAcervo.cartoes`,
  `_templates/v8/v8/partials/cms/cartao_de_album.html:2`.
- CMS-ACV-022 [implementado] A tela mostra as seções logo abaixo e a trilha como a listagem de seção
  (`listagem.md`, CMS-LIS-024 e 025). A seção `banco-de-imagens`, que é de lista, continua sendo
  a porta de entrada, com os links dos anos.
  Evidência: `_templates/v8/v8/cms/acervo.html:12`,
  `cmj/cms/services/s_pagina_tela.py::TrilhaDasSecoes.niveis_da_secao`.

### Página do álbum

- CMS-ACV-030 [implementado] O endereço do álbum abre o título, a descrição, a data e a grade de
  miniaturas das imagens dele, na ordem do álbum, paginada em 48, pelo parâmetro `page`.
  Evidência: `cmj/cms/services/s_acervo.py::MontadorDoAlbum`,
  `cmj/cms/views/v_ligados.py::DespachoDoCms`.
- CMS-ACV-031 [implementado] Cada miniatura abre a imagem grande, em outra aba, e mostra o título,
  a descrição e o autor da imagem, como o item de galeria (`galeria.md`, CMS-GAL-030 a 032).
  Não há página própria de imagem.
  Evidência: `_templates/v8/v8/cms/album.html:17`, `cmj/cms/services/s_acervo.py::ImagemDoAcervo`.
- CMS-ACV-032 [implementado] A imagem é pedida no endereço canônico da mídia, em largura de uma
  lista fechada, e continua sendo entregue pelo portal atual até a D23.
  Evidência: `cmj/cms/services/s_acervo.py::MontadorDoAlbum.imagens`,
  `cmj/cms/services/s_acervo.py::MontadorDoAlbum`.
- CMS-ACV-033 [implementado] A trilha é Início, as seções acima que o usuário lê e o álbum, por
  último e sem link.
  Evidência: `cmj/cms/services/s_pagina_tela.py::TrilhaDasSecoes.niveis_do_album`,
  `cmj/cms/services/s_trilhas.py::TrilhaDaPaginaDoCms.trilha`.

## Requisitos de segurança

Modelagem feita em 2026-11-29 sobre a cópia, as duas telas e a API, pelos sete itens da
varredura de `docs/specs/README.md`.

- CMS-ACV-040 [implementado] Anônimo, e autenticado sem a permissão de consultar o acervo, recebem
  nos endereços da seção de acervo e do álbum a resposta de endereço inexistente do v8, igual à
  de endereço que não existe, sem redirecionamento e sem o título do álbum. Item da varredura: 1.
  Evidência: `cmj/cms/views/v_acervo.py::AcervoDoCmsView.get`,
  `cmj/cms/services/s_acervo.py::LocalizadorDeAlbum`.
- CMS-ACV-041 [implementado] A seção, os álbuns e as mídias saem pelos serviços deles, com o
  usuário da requisição, e a contagem de páginas e de fotos é feita sobre a mesma consulta.
  Nenhuma tela busca álbum ou mídia direto no model. Item da varredura: 1.
  Evidência: `cmj/cms/services/s_acervo.py::AlbunsDaSecao.da`,
  `cmj/cms/services/s_acervo.py::MidiasDoAlbum.do`.
- CMS-ACV-042 [implementado] Ter a permissão de consultar o acervo não dá leitura de página
  restrita, e ler página restrita não dá o acervo: as duas são conferidas em separado e
  ficam em grupos diferentes. Item da varredura: 1.
  Evidência: `cmj/cms/services/s_acervo.py::ConsultaAoAcervo.permite`,
  `cmj/globalrules/map_rules.py::rules_cms_acervo`.
- CMS-ACV-043 [implementado] Na API, o álbum e a mídia sem citação só saem para quem consulta o
  acervo, e continuam sem ser públicos. A mídia de álbum citada por página que o usuário lê
  continua saindo para ele, sem o álbum. Item da varredura: 1.
  Evidência: `cmj/cms/services/s_leitura.py:140`, `cmj/cms/services/s_leitura.py::ServicoDoAlbum`.
- CMS-ACV-044 [implementado] O álbum privado e as imagens dele não entram no `cms` pelo acervo, e a
  divergência dele não leva título nem descrição. Item da varredura: 2.
  Evidência: `cmj/cms/migrador/migrador.py::MigradorDoSigad._pagina`.
- CMS-ACV-045 [implementado] As telas não mostram quem enviou a imagem, a data de envio nem o
  caminho do arquivo no armazenamento. Do álbum e da imagem saem só o título, a descrição, o
  autor e a data. Item da varredura: 2.
  Evidência: `cmj/cms/services/s_acervo.py::ImagemDoAcervo`, `_templates/v8/v8/cms/album.html:17`.
- CMS-ACV-046 [implementado] Da requisição só é lido o parâmetro `page`, convertido para inteiro
  antes de qualquer consulta. O endereço da imagem é montado do caminho gravado da mídia, nunca
  de valor da requisição. Item da varredura: 3.
  Evidência: `cmj/cms/views/v_acervo.py::AlbumDoAcervoView.get`,
  `cmj/cms/services/s_acervo.py::MontadorDoAlbum.imagens`.
- CMS-ACV-047 [implementado] Título, autor e data saem com escape, e a descrição, pela tag de
  conteúdo do `cms`. O link da imagem abre em outra aba sem dar à página aberta acesso à do
  portal. Item da varredura: 4.
  Evidência: `_templates/v8/v8/cms/album.html:18`, `_templates/v8/v8/cms/album.html:17`.
- CMS-ACV-048 [implementado] A resposta das duas telas é privada: não vai para cache compartilhado.
  Item da varredura: 5.
  Evidência: `cmj/cms/views/v_acervo.py::AcervoDoCmsView.get`.
- CMS-ACV-049 [implementado] As duas telas fazem um número fixo de consultas, qualquer que seja o
  tamanho da seção e do álbum, nunca leem mais de 24 álbuns nem mais de 48 imagens, e não
  contam as fotos uma a uma. Nenhuma requisição abre arquivo nem gera miniatura no `cms`.
  Item da varredura: 7.
  Evidência: `cmj/cms/services/s_acervo.py::MontadorDoAcervo.cartoes`,
  `cmj/cms/services/s_acervo.py::MontadorDoAlbum.montar`.

## Desenho

| Peça | Onde | Padrão | Papel |
| --- | --- | --- | --- |
| `TransformadorDeAlbum` | migrador | Strategy | Do álbum com as imagens para a projeção do álbum inteiro, igual à que a citação projeta |
| `ProjecaoDeAcervo` | migrador | Value Object | O álbum, o endereço dele e as mídias, com digital própria |
| Álbum no `MigradorDoSigad` e no `GravadorDoDestino` | migrador | | Candidatos pela digital, teto, gravação, exclusão por ausência com o limite |
| Caminho do álbum | model | | O álbum passa a ser um dos alvos do caminho (migration `0011`) |
| `Album.acervo_digital` | model | | A digital da projeção do álbum inteiro: sem mudança nela, nada é regravado |
| Grupo do acervo | `map_rules.py` | | `CMS - Acervo`, novo e vazio, com listar e ver álbum e mídia |
| `ConsultaAoAcervo` | serviços | Specification | Quem consulta o acervo |
| `AlbunsDaSecao` | serviços | Query Object | Os álbuns da seção que o usuário consulta, na ordem |
| `MidiasDoAlbum` | serviços | Query Object | As mídias do álbum que o usuário consulta, na ordem |
| `LocalizadorDeAlbum` | serviços | Service | O álbum de um caminho, para quem o consulta e lê a seção dele |
| `ImagemDoAcervo`, `AcervoPronto`, `AlbumPronto` | serviços | Value Object | Os dados prontos para os templates; o cartão é o `CartaoDeAlbum` da D9 |
| `MontadorDoAcervo`, `MontadorDoAlbum` | serviços | Builder | A página pedida da lista e a do álbum, com consultas fixas |
| `AcervoDoCmsView`, `AlbumDoAcervoView` | views | | Leem `page`, chamam o montador e respondem, com resposta privada |
| `EntradaDoAcervo` e item do menu do usuário | serviços | Service | O endereço de entrada do acervo para quem o consulta; o item chega ao v8 pela porta de menu |
| `ConferidorDeAcervo` | conferência | | Camada `acervo` do `cms_conferir`: álbuns e imagens da origem contra o destino, e os endereços fechados ao anônimo |

A imagem citada de álbum privado deixa de levar o álbum para o `cms`: vem só como mídia, sem
álbum (CMS-ACV-004).

## Diferenças esperadas na conferência

- O álbum público e a imagem pública do Banco de Imagens abrem hoje pelo endereço para qualquer
  pessoa; no `cms`, só para quem consulta o acervo (CMS-ACV-012).
- A página de cada imagem deixa de existir: a miniatura abre a imagem (CMS-ACV-031).
- O álbum privado não aparece (CMS-ACV-004).

## Riscos de segurança

Nenhum registrado nesta spec: a parte só lê o legado (2026-11-29).

## Dúvidas

- D1. Onde fica a tela interna. Opções: (a) nos endereços de hoje, `banco-de-imagens/<ano>` e o
  do álbum, pelo despachante, com a trilha das seções; (b) numa rota própria do v8, sob
  `/admin/cms/acervo`, no menu da Administração, e os endereços de hoje deixam de responder no
  v8. Recomendação: (a): os endereços já existem, as seções já são restritas e quem usa o acervo
  já os conhece. Decisão (2026-11-29): (a).
- D2. Endereço do álbum (CMS-ACV-007). O caminho do `cms` hoje aponta seção, página, mídia ou
  destino. Opções: (a) o álbum vira mais um alvo do caminho, com o endereço de hoje, o que pede
  migration; (b) o álbum abre sob o endereço da seção, por um parâmetro com o número dele.
  Recomendação: (a): todo endereço do `cms` é um caminho, e o de hoje continua valendo.
  Decisão (2026-11-29): (a).
- D3. Quem consulta o acervo (CMS-ACV-010). Opções: (a) as 17 pessoas do grupo de leitura de
  restritos, como `servicos.md`, D10, já decidiu, com a permissão posta no grupo; (b) um grupo
  novo, só do acervo, preenchido à mão. Recomendação: (a). Decisão (2026-11-29): (b). O grupo
  nasce vazio: até o responsável preenchê-lo, só o superusuário consulta o acervo no v8, e quem
  o lê hoje pelo grupo de restritos continua lendo pelo portal atual.
- D4. Álbum privado (CMS-ACV-004). É um só, lido hoje apenas por quem o criou. Opções: (a) não é
  copiado e sai como divergência; (b) é copiado como os demais, e passa a ser visto por quem
  consulta o acervo. Recomendação: (a). Decisão (2026-11-29): (a).
- D5. Álbum e imagem que hoje são públicos (CMS-ACV-012). São 309 álbuns e 25.864 imagens que
  qualquer pessoa abre pelo endereço. Opções: (a) passam a ser internos, como todo álbum, e o
  público só vê a imagem que uma página cita; (b) o álbum ganha visibilidade, e o público
  continua abrindo esses endereços, o que reabre `modelo.md`, CMS-MOD-053. Recomendação: (a).
  Decisão (2026-11-29): (a).
- D6. Página da imagem (CMS-ACV-031). Opções: (a) não há página de imagem: a miniatura abre a
  imagem grande, como na galeria das notícias; (b) uma página por imagem, como hoje, com o link
  de volta para o álbum. Recomendação: (a), com o visualizador deixado para o trabalho de
  frontend do v8. Decisão (2026-11-29): (a).
- D7. Busca no acervo. Hoje não há: a consulta é por ano e por página. Opções: (a) esta parte
  entrega a navegação por ano, como hoje, e a busca por título e descrição fica para quando o
  acervo ganhar edição; (b) busca por texto já nesta parte, o que pede campo de busca e índice
  no álbum. Recomendação: (a). Decisão (2026-11-29): (a).
- D8. Entrada no menu. Hoje o Banco de Imagens não está em menu nenhum. Opções: (a) um item
  "Banco de Imagens" no menu do usuário do v8, só para quem consulta o acervo; (b) só pelo
  endereço, como hoje. Recomendação: (a). Decisão (2026-11-29): (a).

## Fora do escopo

- Entrega do arquivo e das miniaturas pelo `cms`.
- Arquivo com as fotos do álbum.
- Envio de fotos, edição de álbum e escolha de imagem do acervo para uma página.
- Visualizador de imagens e busca.
