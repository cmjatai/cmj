# CMS: orquestrador de trilhas

Status: implementado; aprovado pelo responsável em 2026-11-29
Última verificação: 2026-11-29 (commit `d712477f7`)
Código principal: `cmj/cms/services/s_trilhas.py`, `cmj/cms/services/s_trilha_registro.py`,
`cmj/cms/models/m_trilha.py`, `cmj/cms/migrador/trilhas.py`, `cmj/cms/views/v_trilhas.py`,
`cmj/v8/services/s_trilha.py`, `cmj/v8/views.py`
Testes: `cmj/cms/tests/test_trilhas.py`
Quando ler: Antes de levar uma tela para o v8 ou de mexer em trilha de rota: é daqui que vem a
trilha de toda tela migrada.

A trilha é a linha de navegação que vai do Início até a tela atual. Esta spec define um ponto
único que responde qual é a trilha de qualquer tela do v8: página do CMS, tela do CRUD gerado ou
tela de qualquer app que venha a ser migrado. Os registros que dizem onde cada tela se pendura
ficam no banco e são mantidos numa tela administrativa. A regra fica no serviço, e a tela é a do
CRUD gerado, como nas demais specs do projeto.

O orquestrador substitui duas coisas. No portal atual, a trilha de uma tela de fora do CMS é
achada comparando o endereço dela, ou o nome da rota, com o destino de redirecionamento das
classes do CMS (`dados.md`, SIGAD-DAD-030 a 034). No v8, cada view escreve a trilha pronta no
código, que é só a base inicial do shell (`docs/specs/v8/shell.md`, V8-SHELL-021).

Todas as regras estão implementadas, com teste, desde a segunda etapa da parte C6 do
`roteiro.md` (2026-11-29). As sete dúvidas foram decididas pelo responsável em 2026-11-29, e as regras estão na opção
escolhida. Os números vêm de medição feita em 2026-11-29 no banco de desenvolvimento, com a sessão
em somente leitura.

## Escopo

- App que recebe o serviço: `cmj.cms`. O registro é o `TrilhaDeRota` de `modelo.md`.
- Pontos de entrada planejados: a porta de trilha do v8, usada por toda página do v8; a tela
  administrativa de trilhas, pelo CRUD gerado, em `/admin/cms/trilhaderota`; a tela de
  conferência das rotas; e a carga inicial, pelo command do migrador.
- Legado tocado: `cmj/v8/views.py` e `cmj/v8/services/` (a porta e o fim da trilha pronta),
  `cmj/v8/autocrud.py` e `cmj/v8/services/s_autocrud.py` (níveis do CRUD gerado),
  `cmj/v8/services/s_menu_administracao.py` (item do menu), `cmj/v8/urls_raiz.py` (rota da
  tela) e `cmj/globalrules/map_rules.py` (grupo). As telas do v2018 não mudam.
- Specs que mudam: `docs/specs/v8/shell.md` (V8-SHELL-021) e `docs/specs/crud/telas-v8.md`
  (CRUD-TEL-004).
- Decisão do responsável (2026-11-29): a trilha é resolvida por um orquestrador, para todos os
  apps, com os registros no banco, mantidos em tela administrativa, e a regra no serviço. Não
  fica fixa no código nem em arquivo de configuração.

## Conceitos

| Conceito | O que é |
| --- | --- |
| Trilha | Sequência de níveis do Início até a tela atual; o último é a tela e não é link |
| Âncora | O item de navegação sob o qual uma tela se pendura |
| Níveis da tela | Os níveis que só a tela conhece, porque levam o nome do registro: a lista, o registro, a ação |
| Registro de trilha | `TrilhaDeRota`: diz, para uma rota ou para um app inteiro, qual é a âncora |
| Alcance | Se o registro vale para uma rota ou para todas as rotas de um namespace |

## Regras

### Registro

- CMS-TRI-001 [implementado] O registro de trilha guarda o alcance (rota ou namespace), o nome da
  rota ou do namespace, os parâmetros opcionais, o item de navegação que serve de âncora, um
  rótulo opcional e se está ativo.
  Evidência: `cmj/cms/models/m_trilha.py::TrilhaDeRota`.
- CMS-TRI-002 [implementado] O registro é único por alcance, nome e parâmetros.
  Evidência: `cmj/cms/models/m_trilha.py::TrilhaDeRota.Meta`.
- CMS-TRI-003 [implementado] O registro sem âncora pendura a tela direto no Início.
  Evidência: `cmj/cms/services/s_trilhas.py::TrilhaPorRegistro.trilha`.
- CMS-TRI-004 [implementado] O registro de trilha é próprio do `cms`: não tem origem no sigad, o
  migrador não o altera, e ele é gravado pela tela administrativa desde a parte que o cria,
  mesmo com o `cms` em somente leitura.
  Evidência: `cmj/cms/services/s_trilha_registro.py::ServicoDaTrilhaDeRota`,
  `cmj/cms/models/m_trilha.py::TrilhaDeRota`.

### Como a trilha é resolvida

- CMS-TRI-010 [implementado] Toda página do v8 que tem trilha a pede ao orquestrador, informando o
  nome da rota que a atendeu, os argumentos da requisição, o título da tela e os níveis da tela.
  Nenhuma view escreve âncora nem trilha pronta. A página que não declara níveis, como a
  inicial e as de erro, fica sem trilha, como antes.
  Evidência: `cmj/v8/views.py::dados_layout`, `cmj/v8/views.py::requisicao_do_cliente`.
- CMS-TRI-011 [implementado] O registro que vale é o primeiro ativo desta ordem: o da rota com os
  parâmetros que a requisição traz; o da rota sem parâmetros; o do namespace mais específico da
  rota.
  Evidência: `cmj/cms/services/s_trilhas.py::RepositorioDeTrilhas.achar`.
- CMS-TRI-012 [implementado] A trilha é formada, nesta ordem, pelo Início, pela raiz da
  navegação da âncora, quando a navegação tem uma (`navegacao.md`, CMS-NAV-035), pelos itens
  acima da âncora, pela âncora, pelos níveis da tela e pela tela.
  Evidência: `cmj/cms/services/s_trilhas.py::TrilhaPorRegistro.trilha`.
- CMS-TRI-013 [implementado] O nível de um item de navegação leva ao alvo do atalho dele. O item sem
  alvo, como grupo e cabeçalho, sai sem link, e o separador não sai.
  Evidência: `cmj/cms/services/s_trilhas.py::TrilhaPorRegistro._linha`,
  `cmj/cms/services/s_trilhas.py::TrilhaPorRegistro.trilha`.
- CMS-TRI-014 [implementado] Quando a tela atual é o próprio alvo da âncora, a âncora é o último
  nível e não se repete.
  Evidência: `cmj/cms/services/s_trilhas.py::TrilhaPorRegistro._e_a_tela`,
  `cmj/cms/services/s_trilhas.py::TrilhaPorRegistro.trilha`.
- CMS-TRI-015 [implementado] O rótulo do registro, quando existe, substitui o título da tela na
  trilha. A trilha não muda o título nem o subtítulo da página.
  Evidência: `cmj/cms/services/s_trilhas.py::TrilhaPorRegistro.trilha`.
- CMS-TRI-016 [implementado] A tela sem registro recebe o Início, os níveis dela e ela mesma. Ela
  nunca recebe a trilha de outra tela por semelhança de endereço.
  Evidência: `cmj/cms/services/s_trilhas.py::OrquestradorDeTrilhas.trilha`,
  `cmj/v8/services/s_trilha.py::FonteDeTrilhaPadrao`.
- CMS-TRI-017 [implementado] A página do `cms` não usa registro de trilha: a trilha dela é o Início,
  as seções acima, com o rótulo curto ou o título de cada uma, e a página.
  Evidência: `cmj/cms/services/s_trilhas.py::TrilhaDaPaginaDoCms`,
  `cmj/cms/views/v_pagina.py::PaginaDoCmsView.get`.
- CMS-TRI-018 [implementado] A âncora diz também qual item do menu fica marcado como ativo, quando o
  menu o mostra: a página recebe o id do item de navegação da âncora, para o menu do site, que
  é de outra parte.
  Evidência: `cmj/cms/services/s_trilhas.py::TrilhaPorRegistro.trilha`,
  `cmj/v8/views.py::dados_layout`.

### Níveis da tela

- CMS-TRI-020 [implementado] O CRUD gerado informa os níveis dele (a lista, o registro e a ação),
  como hoje, e deixa de começar a trilha: onde a lista se pendura vem do registro de trilha.
  Evidência: `cmj/v8/services/s_autocrud.py::TelasDoCrud.niveis`,
  `cmj/v8/autocrud.py::V8CrudMixin.render_to_response`.
- CMS-TRI-021 [implementado] Dentro de uma zona do v8, os níveis da rota do cliente continuam sendo
  acrescentados depois da trilha do servidor.
  Evidência: `cmj/v8/views.py::dados_layout`, `_frontend/v8/src/core/ZoneOutlet.vue:31`.

### Serviço do registro

- CMS-TRI-030 [implementado] O serviço do registro recusa nome que não é de rota nem de namespace
  existente no portal, parâmetro que não tem a forma `chave=valor` e âncora que não é item de
  navegação.
  Evidência: `cmj/cms/services/s_trilha_registro.py::ServicoDaTrilhaDeRota.validar_no_model`.
- CMS-TRI-031 [implementado] As escolhas de rota e de namespace da tela vêm da lista de rotas do
  portal. O usuário escolhe; não digita padrão de endereço.
  Evidência: `cmj/cms/views/v_trilhas.py::EscolhasDeRota`,
  `cmj/cms/services/s_trilha_registro.py::CatalogoDeRotas.rotas_de_pagina`.
- CMS-TRI-032 [implementado] O orquestrador guarda os registros em memória, por versão. A versão
  sai dos próprios registros, numa consulta por requisição: gravar ou excluir um registro a
  avança em todos os processos, e a mudança vale na requisição seguinte.
  Evidência: `cmj/cms/services/s_trilhas.py::RepositorioDeTrilhas.versao`,
  `cmj/cms/services/s_trilhas.py::RepositorioDeTrilhas.registros`.
- CMS-TRI-033 [implementado] Quando o item de navegação de uma âncora deixa de existir, o registro
  fica sem âncora e aparece na tela de conferência.
  Evidência: `cmj/cms/migrador/gravacao.py::GravadorDoDestino`,
  `cmj/cms/services/s_trilhas.py::ConferenciaDeTrilhas.pendencias`.

### Telas

- CMS-TRI-040 [implementado] A tela administrativa de trilhas é o CRUD gerado do registro, com a
  troca de portal ligada, e tem item no menu da Administração.
  Evidência: `cmj/cms/views/v_trilhas.py:22`, `cmj/v8/urls_raiz.py:40`,
  `cmj/v8/services/s_menu_administracao.py::MENU_ADMINISTRACAO`.
- CMS-TRI-041 [implementado] A tela de conferência lista as rotas de página do portal, com a trilha
  que cada uma recebe e de onde ela veio: registro da rota, registro do namespace ou nenhum. Ela
  filtra as rotas sem registro e mostra os registros cujo nome não existe mais nas rotas e os
  que estão sem âncora.
  Evidência: `cmj/cms/views/v_trilhas.py::ConferenciaDeTrilhasView`,
  `cmj/cms/services/s_trilhas.py::ConferenciaDeTrilhas`,
  `_templates/v8/v8/cms/trilhas_conferencia.html:1`.
- CMS-TRI-042 [implementado] As duas telas exigem as permissões do registro, que o grupo de estrutura,
  `CMS - Estrutura`, recebe em `map_rules.py`. O grupo nasce vazio e recebe também a leitura dos
  registros de estrutura: navegação, item, atalho, regra de acesso, execução e divergência do
  migrador. Ter a permissão de listar um desses registros é o que dá a leitura dele.
  Evidência: `cmj/globalrules/map_rules.py:366`,
  `cmj/cms/views/v_trilhas.py::ConferenciaDeTrilhasView`.
- CMS-TRI-043 [implementado] Na tela de conferência, o nome de cada rota é link: leva à edição do
  registro que decide a trilha dela, à lista dos registros da rota, quando são vários só com
  parâmetros, ou ao cadastro já com a rota preenchida, quando não há nenhum. A rota coberta só
  pelo registro do namespace oferece as duas coisas: editar o do namespace e criar o dela. As
  pendências levam à edição do registro. Os links só aparecem para quem tem a permissão de
  alterar ou de criar, e o cadastro só aceita como valor inicial um nome que existe nas rotas
  do portal. Pedido do responsável em 2026-11-29, ao ver a tela.
  Evidência: `cmj/cms/views/v_trilhas.py::AcoesDaConferencia`,
  `cmj/cms/views/v_trilhas.py::_TrilhaDeRota.CreateView.get_initial`,
  `_templates/v8/v8/cms/trilhas_conferencia.html:25`.

### Carga inicial

- CMS-TRI-050 [implementado] A carga inicial cria um registro para cada rota a que uma classe do
  sigad leva, pelo nome da rota ou por endereço que resolve para rota nomeada, com a âncora no
  item de navegação que veio dessa classe e os parâmetros do endereço. A classe que não tem
  item, como a de redirecionamento por nome de rota, usa o da classe mais próxima acima. O
  endereço que cai no conteúdo do CMS não é tela de fora dele e não gera registro. Hoje 5 classes guardam
  nome de rota e 71 guardam endereço que resolve para rota nomeada, 22 delas com parâmetros.
  Evidência: `cmj/cms/migrador/trilhas.py::CargaInicialDeTrilhas.executar`,
  `cmj/cms/migrador/trilhas.py::CargaInicialDeTrilhas._rota_de`.
- CMS-TRI-051 [implementado] Quando mais de uma classe leva à mesma rota com os mesmos parâmetros,
  a âncora é a primeira na ordem em que o portal atual as escolhe, e a carga informa quantas
  ficaram de fora por repetição.
  Evidência: `cmj/cms/migrador/trilhas.py::CargaInicialDeTrilhas._ordem`,
  `cmj/cms/migrador/trilhas.py::CargaInicialDeTrilhas.executar`.
- CMS-TRI-052 [implementado] A carga inicial só cria o registro que falta. Ela não altera nem recria
  registro, e roda só por pedido, pelo command `cms_migrar --carga-de-trilhas`, nunca pela
  task.
  Evidência: `cmj/cms/migrador/trilhas.py::CargaInicialDeTrilhas.executar`,
  `cmj/cms/management/commands/cms_migrar.py::Command.carga_de_trilhas`.

### Porta no v8

- CMS-TRI-060 [implementado] O v8 define a porta de trilha e uma fonte padrão, que devolve o Início,
  os níveis da tela e a tela. O `cms` registra o orquestrador como a fonte. O v8 não importa o
  `cms`.
  Evidência: `cmj/v8/services/s_trilha.py::PortaDeTrilha`, `cmj/cms/apps.py::AppConfig.ready`.
- CMS-TRI-061 [implementado] A função que monta os dados do layout deixa de receber a trilha pronta
  e passa a receber os níveis da tela. A falha do orquestrador não derruba a página: a trilha
  sai pela fonte padrão, e a falha é registrada.
  Evidência: `cmj/v8/views.py::requisicao_do_cliente`,
  `cmj/v8/services/s_trilha.py::PortaDeTrilha.trilha`.

## Requisitos de segurança

Modelagem feita em 2026-11-29 sobre a porta de trilha, as duas telas e a carga inicial, pelos
sete itens da varredura de `docs/specs/README.md`.

- CMS-TRI-070 [implementado] O item de navegação e a seção que o usuário não lê não aparecem na
  trilha dele: nem o link, nem o nome. Item da varredura: 1.
  Evidência: `cmj/cms/services/s_trilhas.py::TrilhaPorRegistro._linha`.
- CMS-TRI-071 [implementado] Gravar e excluir registro de trilha exige a permissão do model e passa
  pelo serviço. A tela de conferência só lê, e nenhuma das duas grava em `GET`.
  Item da varredura: 1.
  Evidência: `cmj/cms/views/v_trilhas.py::ConferenciaDeTrilhasView`,
  `cmj/cms/services/s_trilha_registro.py::ServicoDaTrilhaDeRota`.
- CMS-TRI-072 [implementado] O registro de trilha não é público na API, e a tela de conferência só
  responde a quem tem a permissão. Item da varredura: 2.
  Evidência: `cmj/globalrules/map_rules.py:366`,
  `cmj/cms/views/v_trilhas.py::ConferenciaDeTrilhasView`.
- CMS-TRI-073 [implementado] O rótulo é texto puro, exibido com escape. O registro não guarda
  endereço: todo link da trilha vem do alvo de um atalho ou do nome de uma rota.
  Item da varredura: 4.
  Evidência: `cmj/cms/models/m_trilha.py::TrilhaDeRota`, `_templates/v8/v8/layouts/_shell.html:65`.
- CMS-TRI-074 [implementado] O nome de rota é conferido contra a lista de rotas do portal, e os
  parâmetros são só comparados com os da requisição, por igualdade. Nenhum valor do registro é
  interpretado como expressão regular nem como template. Item da varredura: 4.
  Evidência: `cmj/cms/services/s_trilha_registro.py::ParametrosDeTrilha`,
  `cmj/cms/services/s_trilhas.py::RegistroDeTrilha.casa`.
- CMS-TRI-075 [implementado] A trilha que depende do usuário não entra em cache compartilhado.
  Item da varredura: 5.
  Evidência: `cmj/v8/views.py::TrilhaDaPagina.resolver`.
- CMS-TRI-076 [implementado] Resolver a trilha de uma tela não faz consulta ao banco por nível, e a
  tela de conferência é paginada. Item da varredura: 7.
  Evidência: `cmj/cms/services/s_trilhas.py::TrilhaPorRegistro._linha`,
  `cmj/cms/views/v_trilhas.py::ConferenciaDeTrilhasView.get`.

## Desenho

| Peça | Onde | Padrão | Papel |
| --- | --- | --- | --- |
| Porta de trilha e fonte padrão | serviços do v8 | Porta e adaptador, Null Object | O que o shell pede; a fonte padrão vale sem o `cms` |
| Orquestrador de trilhas | serviços do `cms` | Facade, Chain of Responsibility | Escolhe quem resolve: página do `cms`, tela com registro, tela sem registro |
| Resolvedor de cada caso | serviços do `cms` | Strategy | Monta os níveis de um dos três casos |
| Repositório de trilhas | serviços do `cms` | Repository | Lê os registros e os guarda por versão (CMS-TRI-032) |
| Catálogo de rotas | serviços do `cms` | Repository | Lista as rotas e os namespaces do portal, para a validação, as escolhas e a conferência |
| Trilha e nível | serviços do `cms` | Value Object | A sequência de pares de rótulo e endereço que o shell recebe |
| Serviço do registro | serviços do `cms`, ligado em `TrilhaDeRota.service` | Contrato do serviço do model | Validação, escolhas e avanço da versão |
| Carga inicial | pacote do migrador | Builder | Monta os registros a partir das classes do sigad (CMS-TRI-050 a 052) |

Cada peça recebe as colaboradoras no construtor. O orquestrador recebe o usuário e os dados da
tela, nunca a requisição.

## Riscos de segurança

Nenhum: a spec descreve funcionalidade nova (2026-11-29).

## Dúvidas

- D1. Alcance do registro (CMS-TRI-011). O portal tem 3.048 rotas nomeadas em 27 namespaces;
  tirando o admin do Django e a API, sobram cerca de 1.200, e os apps maiores passam de 100
  rotas cada. Opções: (a) registro por rota, com o do namespace como reserva para as rotas do
  app que não têm registro próprio; (b) só por rota. Recomendação: (a): um registro por app já
  dá trilha a todas as telas dele. Decisão (2026-11-29): (a).
- D2. Hierarquia dentro do app, como lista, registro e ação (CMS-TRI-020). Opções: (a) a tela
  informa os níveis dela, e o banco diz onde ela se pendura e com que rótulo; (b) os níveis
  também ficam no banco, com um registro apontando outro como pai. O nome do registro aberto,
  como o da matéria, só a tela conhece, e o CRUD gerado já sabe os níveis de todo model.
  Recomendação: (a). Decisão (2026-11-29): (a).
- D3. Trilha diferente por parâmetro (CMS-TRI-001 e 011). A mesma tela aparece em mais de um
  ponto da navegação conforme o filtro: a pesquisa de matérias é o destino de 11 itens, e a de
  normas, de 10. Opções: (a) o registro pode ter parâmetros, e o que casa com os da requisição
  vale antes do registro sem parâmetros; (b) uma trilha só por rota. Com (b), a pesquisa de
  matérias mostra a mesma trilha em qualquer filtro. Recomendação: (a). Decisão (2026-11-29): (a).
- D4. Tela sem registro (CMS-TRI-016). Opções: (a) Início, os níveis da tela e a tela; (b) sem
  trilha nenhuma. Recomendação: (a). Decisão (2026-11-29): (a).
- D5. Trilha pelo endereço do atalho (`modelo.md`, CMS-MOD-072). A regra de hoje do modelo dá
  trilha à tela cujo endereço é o alvo de um atalho, sem registro. Opções: (a) retirar: toda
  trilha de tela de fora do CMS vem de registro, e a carga inicial cria os que hoje viriam do
  atalho; (b) manter as duas formas. Recomendação: (a): com uma forma só, a tela administrativa
  mostra tudo o que decide uma trilha. Decisão (2026-11-29): (a).
- D6. Carga inicial (CMS-TRI-050 a 052). Opções: (a) criada uma vez, a partir das classes do
  sigad, e revista na tela de conferência; (b) começar vazia e cadastrar tudo à mão.
  Recomendação: (a): são cerca de 30 rotas já decididas nos dados de hoje.
  Decisão (2026-11-29): (a).
- D7. Telas do v2018. Opções: (a) continuam com a trilha de hoje; o orquestrador serve só o
  v8; (b) a trilha do v2018 passa a ler o orquestrador já, o que é um toque no legado.
  Recomendação: (a). Decisão (2026-11-29): (a). Depois da virada de escrita, o que ainda for do
  v2018 passa a ler a navegação do `cms` (`roteiro.md`, CMS-ROT-028).

## Fora do escopo

- O menu do site e o mapa do site: partes próprias do `roteiro.md`.
- O que os registros de navegação e de atalho guardam: `modelo.md`.
- A trilha das telas do v2018 antes da virada de escrita.
- A migração das telas dos outros apps: cada uma, ao migrar, informa só os níveis dela.
