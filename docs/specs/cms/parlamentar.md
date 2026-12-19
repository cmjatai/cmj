# CMS: página do parlamentar

Status: implementado; aprovado pelo responsável em 2026-12-04
Última verificação: 2026-12-04 (commit `a25243751`)
Código principal: `cmj/cms/services/s_parlamentar.py`, `cmj/cms/services/s_caminhos.py`,
`cmj/cms/views/v_parlamentar.py`, `_templates/v8/v8/cms/parlamentar.html`,
`_templates/v8/v8/partials/cms/ficha_do_parlamentar.html`
Testes: `cmj/cms/tests/test_parlamentar.py`
Quando ler: Antes de mexer na página do parlamentar no v8, na ficha ou nas notícias ligadas a ele.

Esta é a mini-spec da parte D13 do `roteiro.md`. No portal atual, cada parlamentar tem uma
página em `/parlamentar/<endereço>`: no alto, a imagem de capa, a fotografia, o nome e um menu
com as telas dele no sistema legislativo; abaixo, duas colunas, uma com a ficha (dados do
cadastro, equipe, biografia, participações em Mesas Diretoras e em comissões) e outra com as
notícias ligadas a ele, em páginas de 24. No `cms`, as 164 seções de página de parlamentar já
existem, cada uma apontando o parlamentar dela (`modelo.md`, CMS-MOD-014), mas o endereço delas
ainda é atendido pelo portal atual. Esta parte abre esse endereço no v8.

A página de parlamentar é o segundo caso do subsite como conceito genérico (`subsite.md`,
CMS-SUB-017 e D5): reaproveita a moldura, que é a faixa, o tema e as duas colunas, com outro
miolo, a ficha do parlamentar, e outra fonte de notícias, as ligadas a ele. Os dados do
parlamentar são os do cadastro do sistema legislativo: o `cms` não guarda cópia deles.

As dez dúvidas foram decididas pelo responsável em 2026-11-30, todas na opção recomendada, e
todas as regras estão implementadas, com teste. As regras da moldura estão em `subsite.md`; as da lista paginada e do cartão de notícia, em
`listagem.md`; as do parlamentar na notícia, em `noticia.md`, CMS-NOT-012. Os números vêm de
medição feita em 2026-11-30 no banco de desenvolvimento, com a sessão em somente leitura, e o
comportamento de hoje, da leitura do código do portal atual.

## O que os dados mostram

| Medida | Quantidade |
| --- | --- |
| Parlamentares no cadastro | 172 |
| Parlamentares ativos | 10 |
| Classes de página de parlamentar, todas públicas, todas em `parlamentar/<endereço>` | 164 |
| Parlamentares sem página, todos inativos | 8 |
| Classes de página de parlamentar com página de capa | 0 |
| Documentos dentro das classes de página de parlamentar | 0 |
| Classes abaixo das de página de parlamentar, as duas de redirecionamento e sem documento | 2 |

As notícias da página não são as da classe: são as ligadas ao parlamentar, e todas estão na
seção `noticias`.

| Medida | Quantidade |
| --- | --- |
| Notícias ligadas a algum parlamentar | 8.441 |
| Ligações entre notícia e parlamentar, todas com parlamentar que tem página | 8.952 |
| Notícias ligadas a mais de um parlamentar | 260 |
| Parlamentares com alguma notícia | 39 |
| Parlamentares com mais de 24 notícias, isto é, com mais de uma página de lista | 33 |
| Maior número de notícias de um parlamentar | 878 |
| Parlamentares com página e sem nenhuma notícia | 125 |
| Ligações de parlamentar com áudio e com vídeo | 42 e 3 |

Do cadastro dos 164 parlamentares com página: 123 têm fotografia, 15 têm imagem de capa, 152
têm biografia, 10 têm o texto da equipe, 84 têm participação em Mesa Diretora e 33 em comissão.
A biografia é HTML: 151 têm marcação e 46 têm estilo embutido. O texto da equipe é markdown.
O e-mail e o telefone só aparecem hoje para o parlamentar ativo: os 10 têm e-mail e 5 têm
telefone.

O que a tela de hoje tem a mais, e de onde vem:

- O menu no alto leva a telas do sistema legislativo: a ficha do parlamentar, a pesquisa das
  matérias de autoria dele, as comissões, as filiações partidárias, os mandatos e os
  afastamentos. Outros itens só aparecem a quem tem permissão ou é superusuário.
- Um painel com gráfico das matérias de autoria do parlamentar, montado no navegador com uma
  biblioteca carregada de outro site.
- As participações em Mesas Diretoras e em comissões não aparecem para um parlamentar
  específico, escolhido no template pelo número do registro (`dados.md`, SIGAD-DAD-057 e D4).
- Cada notícia da lista, quando é de um parlamentar só, tem o link para um endereço alternativo
  dela, `parlamentar/<endereço>/<endereço da notícia>`. Nesse endereço a notícia abre com a tela
  comum de notícia, sem a moldura do parlamentar; a anterior e a próxima ficam restritas às
  notícias dele.

No `cms` hoje: as 164 seções têm apresentação de página de parlamentar, todas com o
parlamentar preenchido, todas públicas, sem tema, sem capa e sem página; o despachante resolve
o endereço delas como `secao:parlamentar`, que não está ligado. As 2 classes abaixo não viraram
seção: são redirecionamentos, já copiados. As 8.441 notícias ligadas já estão no `cms`, com as
ligações. A seção `parlamentar`, da lista por legislatura, resolve como `secao:parlamentares`.

## Escopo

- App que recebe o código: `cmj.cms`. A leitura do cadastro do parlamentar, a ficha e a fonte
  das notícias ficam em serviços; a tela, em `views/`, com template em `_templates/v8/v8/cms/`,
  que estende o do subsite.
- Pontos de entrada planejados: o endereço da seção de página de parlamentar, pelo despachante,
  com o parâmetro `page`; o endereço alternativo da notícia sob a página do parlamentar (D3).
- Legado tocado: `_frontend/v8/src/css/temas/oficial/elementos.css` (faixa do parlamentar, ficha
  e menu), que pede rebuild do v8, deixado para o final. O sigad e o cadastro de parlamentares
  são só lidos. O migrador muda só se a D1 pedir o tema gravado na seção.
- Fica para depois: a lista de parlamentares por legislatura, que é tela do sistema legislativo
  (era a D14, fora do escopo do `cms` desde 2026-12-05); as notícias de parlamentares na capa (E2); o painel de matérias em gráfico (D6 desta
  spec); as metatags (D25); o compartilhamento (F7); a página para o parlamentar que não tem
  seção; a entrega de uma seção a quem cuida só dela (`servicos.md`, Fase F).

## Regras

### Despacho

- CMS-PAR-001 [implementado] O endereço da seção de apresentação página de parlamentar tem tipo
  próprio, com ou sem página de capa, e é atendido pela tela da página de parlamentar, como o
  subsite (`subsite.md`, CMS-SUB-005). Evidência:
  `cmj/cms/services/s_caminhos.py::ResolvedorDeCaminhos`,
  `cmj/cms/views/v_ligados.py::DespachoDoCms`.
- CMS-PAR-002 [implementado] A seção de página de parlamentar que não aponta parlamentar não tem
  ficha: a tela mostra o título da seção e a lista de notícias vazia, sem erro.
  Evidência: `cmj/cms/services/s_parlamentar.py::MioloDoParlamentar.de`,
  `cmj/cms/services/s_parlamentar.py::NoticiasDoParlamentar.criterio`,
  `_templates/v8/v8/cms/parlamentar.html:14`.
- CMS-PAR-003 [implementado] O endereço formado pelo da página do parlamentar seguido de um
  endereço de uma notícia, o canônico ou um anterior, redireciona para o endereço canônico da
  notícia, quando o usuário lê a seção e a notícia. Fora disso, a resposta é a de endereço
  inexistente do v8. O endereço sob a página que não leva a uma notícia continua com o portal
  atual.
  Evidência: `cmj/cms/services/s_caminhos.py::EnderecosSobParlamentar`, `cmj/cms/services/s_caminhos.py::ResolvedorDeCaminhos.resolver`, `cmj/cms/services/s_parlamentar.py::DestinoSobParlamentar.de`, `cmj/cms/views/v_parlamentar.py::NoticiaSobParlamentarView`.

### Moldura

- CMS-PAR-010 [implementado] A tela usa a moldura do subsite: faixa, tema e duas colunas, que em
  tela estreita ficam uma sob a outra (`subsite.md`, CMS-SUB-010 e 017). O tema é o da página de
  parlamentar, da lista fechada. Evidência: `cmj/cms/views/v_parlamentar.py::ParlamentarDoCmsView`, `cmj/cms/services/s_subsite.py::TemasDeSubsite.da_secao`, `_templates/v8/v8/cms/parlamentar.html:7`.
- CMS-PAR-011 [implementado] A faixa tem a imagem de capa do parlamentar, quando ele tem, a
  fotografia e o nome parlamentar, que é o título da tela. Sem imagem de capa, a faixa sai na
  cor do tema. A fotografia é o avatar do v8 no tamanho `xl`, com contorno
  (`docs/specs/v8/avatar.md`): recortada pelo enquadramento do cadastro, em 256 px; sem
  fotografia, as iniciais do nome. (Até 2026-12-05 saía o arquivo original, e sem fotografia o
  ícone de perfil.) Evidência: `cmj/cms/services/s_parlamentar.py::MioloDoParlamentar.de`, `_templates/v8/v8/cms/parlamentar.html:9`, `_templates/v8/v8/cms/parlamentar.html:12`.
- CMS-PAR-012 [implementado] Abaixo do nome, a faixa tem o menu do parlamentar: links para a ficha
  dele, a atividade legislativa, as comissões, as filiações partidárias, os mandatos e os
  afastamentos, nas telas do sistema legislativo. Só entra o link cuja tela existe e que
  qualquer visitante alcança; a atividade legislativa só entra para o parlamentar que tem
  registro de autor. Evidência: `cmj/cms/services/s_parlamentar.py::MenuDoParlamentar`, `cmj/cms/services/s_parlamentar.py::MenuDoParlamentar._da_atividade`, `_templates/v8/v8/cms/parlamentar.html:17`.
- CMS-PAR-013 [implementado] A trilha é Início, as seções acima que o usuário lê e a seção do
  parlamentar, por último e sem link, pela porta de trilhas do v8 (`trilhas.md`). O título do
  documento é o da seção. Evidência: `cmj/cms/views/v_listagem.py::SecaoDoCmsView.get`,
  `cmj/cms/views/v_parlamentar.py:17`.

### Ficha

- CMS-PAR-020 [implementado] A primeira coluna é a ficha do parlamentar, lida do cadastro do
  sistema legislativo a cada requisição: nome parlamentar, nome completo e se está ativo na
  Casa. O `cms` não guarda cópia de nenhum desses dados. Evidência: `cmj/cms/services/s_parlamentar.py::CadastroDoParlamentar.ficha`, `_templates/v8/v8/partials/cms/ficha_do_parlamentar.html:3`.
- CMS-PAR-021 [implementado] O e-mail e o telefone só aparecem para o parlamentar ativo, e só os
  que estiverem preenchidos. Evidência:
  `cmj/cms/services/s_parlamentar.py::CadastroDoParlamentar.ficha`.
- CMS-PAR-022 [implementado] O texto da equipe, que é markdown, e a biografia, que é HTML, saem pela
  política de HTML do `cms`, na hora de exibir (`fundacao.md`, CMS-FUN-014). O campo vazio não
  deixa título nem espaço. Evidência: `cmj/cms/services/s_parlamentar.py::CadastroDoParlamentar.ficha`, `cmj/cms/services/s_parlamentar.py::CadastroDoParlamentar._html`, `_templates/v8/v8/partials/cms/ficha_do_parlamentar.html:10`.
- CMS-PAR-023 [implementado] A ficha lista as participações do parlamentar em Mesas Diretoras, com
  o cargo e o período, da mais recente para a mais antiga, e as participações em comissões, com
  a sigla, o nome, o cargo e o período, cada uma com o link para a composição. Sem
  participações, o quadro não aparece. Evidência: `cmj/cms/services/s_parlamentar.py::CadastroDoParlamentar.mesas`, `cmj/cms/services/s_parlamentar.py::CadastroDoParlamentar.comissoes`, `_templates/v8/v8/partials/cms/ficha_do_parlamentar.html:27`.
- CMS-PAR-024 [implementado] Nenhuma regra da tela depende do número do registro de um parlamentar.
  Evidência: `cmj/cms/services/s_parlamentar.py::CadastroDoParlamentar.mesas`,
  `cmj/cms/services/s_parlamentar.py::CadastroDoParlamentar.comissoes`.

### Notícias

- CMS-PAR-030 [implementado] A segunda coluna lista as páginas do tipo notícia, de qualquer seção,
  ligadas ao parlamentar da seção, que o usuário lê e que têm a marca de aparecer nas
  listagens, da publicação mais nova para a mais antiga. Evidência:
  `cmj/cms/services/s_parlamentar.py::NoticiasDoParlamentar`.
- CMS-PAR-031 [implementado] A lista usa o mesmo cartão e a mesma paginação da listagem de seção,
  em páginas de 24, pelo parâmetro `page` (`listagem.md`, CMS-LIS-012, 013, 021 e 023). O link
  de cada cartão é o endereço canônico da notícia. Evidência:
  `cmj/cms/views/v_parlamentar.py::ParlamentarDoCmsView`,
  `cmj/cms/services/s_listagem.py::MontadorDaListagem`.
- CMS-PAR-032 [implementado] O parlamentar sem notícia mostra o aviso de que não há notícias, e a
  ficha continua aparecendo. Evidência: `cmj/cms/views/v_parlamentar.py::ParlamentarDoCmsView`.

## Requisitos de segurança

Modelagem feita em 2026-11-30 sobre o endereço da seção e o endereço alternativo da notícia,
pelos sete itens da varredura de `docs/specs/README.md`.

- CMS-PAR-040 [implementado] A seção é buscada pelo serviço dela: quem não a lê recebe a resposta de
  endereço inexistente do v8, sem redirecionamento. As notícias saem pelo serviço da página, com
  o usuário da requisição, e a contagem de páginas da lista é feita sobre a mesma consulta. O
  redirecionamento do endereço alternativo só acontece para notícia que o usuário lê.
  Item da varredura: 1. Evidência: `cmj/cms/views/v_listagem.py::SecaoDoCmsView.get`,
  `cmj/cms/services/s_parlamentar.py::DestinoSobParlamentar.de`.
- CMS-PAR-041 [implementado] Do cadastro do parlamentar saem só os campos da ficha: nome
  parlamentar, nome completo, situação, e-mail e telefone do ativo, equipe, biografia,
  fotografia e imagem de capa. Documentos pessoais, data de nascimento, endereço e telefone de
  residência, dados de instrução e os demais campos nunca chegam ao contexto do template: a
  ficha é montada com uma lista fechada de campos. Item da varredura: 2. Evidência: `cmj/cms/services/s_parlamentar.py::CadastroDoParlamentar`, `cmj/cms/services/s_parlamentar.py::CadastroDoParlamentar.ficha`.
- CMS-PAR-042 [implementado] Da requisição só é lido o parâmetro `page`, convertido para inteiro
  antes de qualquer consulta. O parlamentar vem da seção, nunca de parâmetro. O destino do
  redirecionamento do endereço alternativo é sempre um endereço canônico gravado no `cms`, e não
  um trecho do endereço pedido. Itens da varredura: 3 e 6. Evidência: `cmj/cms/views/v_listagem.py::SecaoDoCmsView.get`, `cmj/cms/services/s_parlamentar.py::NoticiasDoParlamentar.criterio`, `cmj/cms/services/s_parlamentar.py::DestinoSobParlamentar.de`.
- CMS-PAR-043 [implementado] A biografia e o texto da equipe passam pela política de HTML do `cms`
  antes de sair: script, manipulador de evento, `iframe`, classe e estilo que não seja
  alinhamento são retirados. Nomes, cargos, e-mail e telefone saem com escape. Nenhum CSS,
  classe ou atributo de estilo vem do banco. Item da varredura: 4. Evidência: `cmj/cms/services/s_parlamentar.py::CadastroDoParlamentar._html`, `_templates/v8/v8/partials/cms/ficha_do_parlamentar.html:14`, `_templates/v8/v8/cms/parlamentar.html:14`.
- CMS-PAR-044 [implementado] Os links do menu do parlamentar são montados pelo nome da rota, com o
  identificador do parlamentar ou do autor dele; nenhum endereço vem do banco ou da requisição.
  O menu não tem item que dependa de permissão: as telas de operação ficam no sistema
  legislativo. Itens da varredura: 1 e 3. Evidência:
  `cmj/cms/services/s_parlamentar.py::MenuDoParlamentar.montar`,
  `cmj/cms/services/s_parlamentar.py::MenuDoParlamentar._da_rota`.
- CMS-PAR-045 [implementado] A tela não carrega script nem biblioteca de outro site e não chama
  serviço de fora. Item da varredura: 6. Evidência: `_templates/v8/v8/cms/parlamentar.html:1`, `_templates/v8/v8/partials/cms/ficha_do_parlamentar.html:1`.
- CMS-PAR-046 [implementado] A tela faz um número fixo de consultas, qualquer que seja o número de
  notícias, de participações em Mesas e em comissões, e nunca lê mais de 24 notícias.
  Item da varredura: 7. Evidência: `cmj/cms/services/s_parlamentar.py::CadastroDoParlamentar`,
  `cmj/cms/services/s_listagem.py::MontadorDaListagem`.

## Desenho

| Peça | Onde | Padrão | Papel |
| --- | --- | --- | --- |
| `ResolvedorDeCaminhos` | serviços | Strategy | A apresentação página de parlamentar entra entre as que têm tela própria mesmo com capa; o endereço que não é de nenhum caminho vai ao `EnderecosSobParlamentar` |
| `EnderecosSobParlamentar`, `NoticiaSobParlamentar` | serviços | Query Object, Value Object | Acham, em até duas consultas, a seção de página de parlamentar no começo do endereço e a notícia no resto; tipo `parlamentar:noticia` |
| `TemasDeSubsite` | serviços | Registry | Ganha o tema da página de parlamentar, escolhido pela apresentação da seção (`POR_APRESENTACAO`), sem mudar a lista de temas que a seção grava |
| `CadastroDoParlamentar` | serviços | Repository | Lê do sistema legislativo, em quatro consultas, só os campos da lista fechada, as participações em Mesas e em comissões e o registro de autor |
| `FichaDoParlamentar`, `ParticipacaoPronta`, `ItemDoMenu` | serviços | Value Object | Os dados prontos para o template, com a biografia e a equipe já saneadas |
| `MenuDoParlamentar` | serviços | Builder | Os links do menu, montados pelo nome das rotas que existem |
| `MioloDoParlamentar`, `MioloDoParlamentarPronto` | serviços | Strategy, Value Object | O miolo da moldura: a ficha e o menu no lugar dos blocos da capa, e a imagem de capa para a faixa; mesma interface de `MioloDaCapa` |
| `NoticiasDoParlamentar` | serviços | Query Object | Subclasse de `ListaDaSecao`, que ganhou o gancho `criterio`: as notícias ligadas ao parlamentar da seção, com a leitura, a marca e a ordem da listagem |
| `DestinoSobParlamentar` | serviços | Service | O endereço canônico da notícia, só para quem lê a seção e a notícia |
| `MontadorDoSubsite` | serviços | Builder | O mesmo da D6, montado com o miolo e a fonte de notícias do parlamentar |
| `ParlamentarDoCmsView` | views | Template Method | Herda de `SubsiteDoCmsView` e troca o template e o `montador_padrao` |
| `NoticiaSobParlamentarView` | views | | Redireciona para o endereço canônico da notícia, sem cache compartilhado |
| `cms/parlamentar.html` | templates | | Estende o layout `app_topbar` diretamente, como toda página do v8 (V8-TPL-050), com a marcação da moldura do subsite; a ficha fica no parcial `ficha_do_parlamentar.html`, e a lateral é o parcial `lateral_do_subsite.html`, o mesmo do subsite |
| `ConferidorDeParlamentar` | conferência | | Camada `parlamentar` do `cms_conferir`: a ordem das notícias de cada página e o endereço da primeira notícia sob a página |

O `MioloPronto` de hoje leva blocos, apresentação e imagem de capa. A ficha é um conteúdo de
outra forma: o valor entregue pelo miolo do parlamentar acrescenta a ficha e o menu, e o
template troca o bloco do miolo para exibi-los. A moldura e o montador não mudam.

O nome na faixa é o nome parlamentar do cadastro; o título do documento e o último nível da
trilha são o título da seção. Os dois diferem em 5 das 164 seções do banco de desenvolvimento
(por exemplo, "Patrick" e "Marcos Patrick").

Sem componente Vue: a tela é HTML do Django (`roteiro.md`, CMS-ROT-015 a 017). A fotografia
é o avatar do v8 (`docs/specs/v8/avatar.md`), com as iniciais na falta dela.

A imagem de capa é o arquivo do cadastro do parlamentar, entregue pelo endereço de mídia de
hoje. A fotografia, desde 2026-12-05, é a variação recortada de 256 px da API (D9).

## Diferenças esperadas na conferência

A camada `parlamentar` do `cms_conferir` (2026-12-04, banco de desenvolvimento) conferiu as 164
seções, 230 páginas de lista e 2.002 notícias na mesma ordem, e o endereço da primeira notícia
sob a página de cada um dos 39 parlamentares com notícia, sem nenhuma diferença. Diferem do
portal atual, por decisão:

- O link de cada notícia da lista é o endereço canônico, e não o endereço sob a página do
  parlamentar, que no v8 redireciona para ele (D3).
- A ficha não tem o gráfico das matérias (D6) e mostra Mesas e comissões de todo parlamentar
  que as tem (D8).
- A biografia e a equipe perdem o estilo embutido que não é alinhamento (D5).

## Riscos de segurança

Nenhum: a parte só lê o legado (2026-11-30).

## Dúvidas

- D1. Faixa e tema da moldura (CMS-PAR-010 e 011). Hoje o alto da página tem a imagem de capa
  do parlamentar, que 15 dos 164 têm, a fotografia e o nome. Opções: (a) um tema novo na lista
  fechada, o da página de parlamentar, aplicado pela apresentação da seção, sem gravar nada na
  seção: faixa com a imagem de capa quando existe, na cor do portal quando não, com a fotografia
  e o nome; (b) o tema padrão do subsite, só com o nome na faixa, e a fotografia na ficha; (c)
  tema gravado em cada seção pelo migrador, o que pede acerto e migration. Recomendação: (a).
  Decisão (2026-11-30): (a).
- D2. Menu próprio do parlamentar (CMS-PAR-012 e 044), deixado para esta parte pela D5 de
  `subsite.md`. Hoje o menu leva a telas do sistema legislativo, e parte dos itens depende de
  permissão. Opções: (a) menu fixo na faixa, só com os links públicos: ficha, atividade
  legislativa, comissões, filiações, mandatos e afastamentos; os itens de operador ficam nas
  telas do sistema legislativo; (b) sem menu: só um link para a ficha no sistema legislativo;
  (c) menu configurável no banco, por seção, como uma navegação do `cms`, que serviria também
  aos outros subsites. Recomendação: (a); a opção (c) fica para quando um subsite precisar de
  menu que a redação mantenha.
  Decisão (2026-11-30): (a).
- D3. Página interna dentro da moldura (CMS-PAR-003), deixada para esta parte pela D5 de
  `subsite.md`. Hoje a notícia de um parlamentar só tem um endereço alternativo sob a página
  dele, que abre a tela comum de notícia, sem a moldura. Opções: (a) o endereço alternativo
  redireciona para o canônico da notícia, que já mostra o parlamentar com o link para a página
  dele e já escolhe a anterior e a próxima pelo parlamentar; (b) a notícia abre dentro da
  moldura do parlamentar, com a faixa e o menu, no endereço alternativo; (c) o endereço
  alternativo continua atendido pelo portal atual até a parte dos apelidos (D25).
  Recomendação: (a).
  Decisão (2026-11-30): (a).
- D4. O que a ficha mostra (CMS-PAR-020, 021 e 023). Opções: (a) o que a tela mostra hoje: nome
  parlamentar, nome completo, situação, e-mail e telefone do ativo, equipe, biografia, Mesas
  Diretoras e comissões; (b) o mesmo, mais partido e mandatos, que hoje só estão nas telas do
  sistema legislativo; (c) só nome, situação, biografia e o link para a ficha completa no
  sistema legislativo. Recomendação: (a).
  Decisão (2026-11-30): (a).
- D5. Biografia e equipe (CMS-PAR-022 e 043). Hoje as duas saem sem saneamento na exibição, e 46
  biografias têm estilo embutido. Opções: (a) as duas passam pela política de HTML do `cms`: do
  estilo fica só o alinhamento, como no resto do conteúdo; (b) saem como estão gravadas.
  Recomendação: (a).
  Decisão (2026-11-30): (a).
- D6. Painel de matérias em gráfico. Hoje a ficha tem um gráfico das matérias de autoria do
  parlamentar, com biblioteca carregada de outro site. Opções: (a) fica fora desta parte: o
  menu já leva à atividade legislativa; o gráfico volta depois, como ilha do v8, com os dados
  entregues pelo Django; (b) uma tabela simples, em HTML, com a contagem das matérias por tipo;
  (c) a ilha Vue com o gráfico já nesta parte. Recomendação: (a).
  Decisão (2026-11-30): (a).
- D7. Quais notícias a página lista (CMS-PAR-030). Opções: (a) só as do tipo notícia ligadas ao
  parlamentar, como hoje; (b) também os áudios e os vídeos ligados a ele, que são 42 e 3.
  Recomendação: (a).
  Decisão (2026-11-30): (a).
- D8. O parlamentar para o qual a tela de hoje esconde Mesas e comissões (CMS-PAR-024;
  `dados.md`, D4). Opções: (a) sem exceção: os quadros aparecem para quem tem participação;
  (b) manter a exceção, com uma marca no registro, e não pelo número dele. Recomendação: (a),
  salvo se houver motivo para a exceção que o código não diz.
  Decisão (2026-11-30): (a).
- D9. Fotografia e imagem de capa (CMS-PAR-011). Hoje saem recortadas pela região escolhida no
  cadastro, em miniatura gerada no servidor. Opções: (a) o arquivo do cadastro pelo endereço de
  mídia, como a fotografia na notícia, com o enquadramento pelo CSS, sem o recorte escolhido;
  (b) a miniatura recortada, gerada como hoje, o que grava a miniatura no armazenamento na
  primeira exibição. Recomendação: (a) agora, e o recorte fica para a parte de mídia (D23).
  Decisão (2026-11-30): (a). Revista em 2026-12-05, para a fotografia, com o avatar do v8
  (`docs/specs/v8/avatar.md`): o recorte do cadastro, pela variação de 256 px da API, gerada uma
  vez por parlamentar. A imagem de capa continua em (a).
- D10. Parlamentar sem seção. São 8, todos inativos. Opções: (a) continuam sem página, como
  hoje; (b) o migrador ou um acerto cria a seção de cada um. Recomendação: (a).
  Decisão (2026-11-30): (a).

## Fora do escopo

- Lista de parlamentares por legislatura, com Mesa e comissões (era a D14; fora do escopo do
  `cms` desde 2026-12-05, fica para a reformulação de `sapl/parlamentares`).
- Notícias de parlamentares na capa do portal (E2).
- Gráfico das matérias do parlamentar.
- Edição da página pelo parlamentar ou pela equipe dele.
- Menu configurável por subsite e páginas internas com a moldura.
- Metatags e compartilhamento.
