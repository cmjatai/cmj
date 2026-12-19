# CMS: capa, sessões da quinzena

Status: implementado; aprovado pelo responsável em 2026-12-05. As dúvidas foram decididas no
mesmo dia por delegação do responsável, todas na recomendação
Última verificação: 2026-12-11 (branch `v8-tema-oficial`, sobre o commit `d7c718280`)
Código principal: `cmj/cms/services/s_capa_sessoes.py`, `cmj/cms/services/s_capa.py`,
`cmj/cms/conferencia/capa.py`, `_templates/v8/v8/partials/cms/capa/sessoes.html`
Testes: `cmj/cms/tests/test_capa_sessoes.py`
Quando ler: Antes de mexer no bloco "Sessões em Destaque" da capa.

Esta é a mini-spec da parte E4 do `roteiro.md`. No portal atual, a capa tem, ao lado do
carrossel de notícias principais, o quadro "Sessões em Destaque": as sessões plenárias, reuniões
e audiências da quinzena, com a situação da pauta de cada uma. Ninguém escolhe essas sessões: a
lista sai de uma regra sobre as datas do cadastro do sistema legislativo. O `cms` não copia
nada: lê o cadastro a cada requisição, como a E2 lê o de parlamentares
(`capa-parlamentares.md`). A capa já tem a moldura e o registro de blocos
(`capa-destaques.md`, CMS-CAP-034). Esta parte acrescenta o bloco, sem cópia nova e sem model
novo.

As regras da moldura da capa estão em `capa-destaques.md`. Os números vêm de medição feita em
2026-12-05 no banco de desenvolvimento, com a sessão em somente leitura, e o comportamento de
hoje, da leitura do código do portal atual.

## Como é hoje

O quadro é montado pelo filtro `sessaoplenaria_quinzena`
(`cmj/core/templatetags/common_cmj_tags.py::sessaoplenaria_quinzena`) e desenhado por
`_templates/v2018/path/widget_sessoesplenarias_quinzena.html`. No mesmo arquivo há o
`sessaoplenaria_quinzena_old` e o `sessaoplenaria_semanal`, que nenhum template usa. A regra do
filtro:

- a quinzena atual é escolhida pelo dia de hoje: até o dia 15 é a primeira, do dia 1 ao 15;
  depois, a segunda, do dia 16 ao último dia do mês (`common_cmj_tags.py:564`). Só quando hoje
  está entre 1 e 15 de dezembro a quinzena atual vai até o dia 31 (`common_cmj_tags.py:572`); de
  16 a 31 de dezembro, ela vai do 16 ao 31;
- conta como sessão só o registro do tipo geral "Sessão". O fim da quinzena é ajustado para o
  dia da última sessão dela (`common_cmj_tags.py:575`);
- até esse dia, o quadro mostra todos os registros, de qualquer tipo, do início da quinzena até
  ele. No dia seguinte, passa à quinzena seguinte (`common_cmj_tags.py:589`), que nunca é
  estendida: se hoje é até o dia 15, ela vai do dia 16 ao fim do mês (em dezembro, de 16 a 31);
  senão, do dia 1 ao 15 do mês seguinte (vinda de novembro, de 1 a 15 de dezembro). O quadro
  soma os registros de outro tipo que vieram depois da última sessão da quinzena atual
  (`common_cmj_tags.py:601`);
- a lista sai em ordem decrescente de data de abertura, de hora e de id do registro, sem teto
  (`common_cmj_tags.py:614`). A hora é texto livre no cadastro
  (`sapl/sessao/models.py::SessaoPlenaria`) e é ordenada como texto, na ordem do banco, e não como
  horário: "9:00" conta como posterior a "14:42", e "14;06" fica entre "14:06" e "14:07". Essa ordem
  decide também quais registros vieram depois da última sessão.

Em produção, o resultado fica 30 minutos em cache (`common_cmj_tags.py:618`). O quadro está no
primeiro fragmento da capa, que fica 7 dias em cache para quem não edita documentos
(`_templates/v2018/path/pagina_inicial.html:16`). Gravar ou apagar uma sessão derruba os dois
(`sapl/sessao/signals.py::signal_sessao_sessaoplenaria`); gravar um documento do sigad derruba só o
fragmento. A virada do dia não derruba nada: até a próxima gravação, a capa pode mostrar a lista de
um dia anterior. Com `DEBUG`, o cache é o nulo do Django (`cmj/settings/project.py::CACHES`), e o
filtro calcula a lista a cada chamada.

Cada sessão mostra:

- o nome curto que o cadastro monta (`epigrafe`, `sapl/sessao/models.py:293` e `358`), com o
  número, o tipo e, conforme a numeração do tipo, a quinzena, o mês e o ano; na reunião, o nome
  da comissão. O título próprio, que 4 registros têm, não entra. O nome é o link para o resumo
  da sessão (`widget_sessoesplenarias_quinzena.html:12`). Numa reunião sem comissão, o nome curto
  lança erro (`sapl/sessao/models.py::SessaoPlenaria.str_short`), que o template do Django relança
  por vir de uma property, e a capa cai; hoje não há caso;
- a abertura, com a data por extenso, pelo formato do idioma, como "11 de Dezembro de 2026", e a
  hora como foi cadastrada, e o tipo (linha 14);
- a legislatura e a sessão legislativa, no texto do cadastro, como "21ª (2025 - 2028) (Atual)"
  (linha 17). A marca "(Atual)" sai pela data do relógio do processo
  (`sapl/decorators.py::vigencia_atual.display_atual`);
- a situação em etiquetas coloridas (linha 20): "Pauta em Elaboração" quando a pauta não foi
  publicada; com ela publicada, "Pauta Publicada" e o tipo geral seguido de "Em Andamento",
  "Realizada" ou "Cancelada", pelos marcadores de iniciada e finalizada.

Não há link para pauta, ata, vídeo nem para a lista de sessões.

Em tela larga, o quadro é uma coluna de 5/12 ao lado do carrossel, que fica com 7/12
(`_templates/v2018/path/pagina_inicial_parte1.html:90`, `widget_sessoesplenarias_quinzena.html:6`). A coluna tem a altura fixa de 60% da
janela e rola por dentro (`_frontend/v2018/src/__globals/2018/scss/layouts/__layout_sessao.scss:4`
e `14`). Sem sessão, a coluna some e o carrossel ocupa a largura toda. Em tela estreita, o
quadro fica abaixo do carrossel.

Quem lê: o cadastro de sessões é público. Na API gerada, a sessão sai para qualquer pessoa
(`sapl/rules/map_rules.py::rules_group_sessao`). O resumo da sessão não filtra nada
(`sapl/sessao/views/resumos.py:535`) e, com a pauta em elaboração, mostra só a identificação e um
aviso (`_templates/v2018/sessao/resumos/index.html:65`). A marca de pauta publicada esconde de quem
não opera o cadastro a tela de detalhe da sessão
(`sapl/sessao/views/__init__.py::SessaoCrud.DetailView.get_queryset`). Ela também tira a sessão da
pesquisa de pauta, para qualquer pessoa (`sapl/sessao/forms.py:960` e `975`), e, no resumo, os links
de pauta e de ata e o PDF (`resumos/index.html:21` e `52`). A pesquisa pública de sessões lista
também as de pauta em elaboração, mas, para quem não opera o cadastro, sem o link do nome
(`_templates/v2018/sessao/sessaoplenaria_filter.html:86`). O v6 faz o mesmo
(`_frontend/v6/src/modules/sessao/SessaoPlenariaItemList.vue:3`) e não abre o conteúdo da sessão de
pauta em elaboração (`_frontend/v6/src/modules/sessao/SessaoPlenariaView.vue:16`). O registro em si
continua listado para o anônimo: na API, na pesquisa de sessões e no quadro da capa, que dá a todo
registro o link para o resumo.

O mesmo filtro faz pulsar o ícone "Sessões Online" do cabeçalho do portal atual
(`_templates/v2018/base_header.html:60`).

## O que os dados mostram

| Medida | Quantidade |
| --- | --- |
| Registros no cadastro de sessões | 1.320; de 78 a 86 por ano, de 2022 a 2026 |
| Do tipo geral "Sessão" | 1.109: ordinária 911, extraordinária 133, ordinária virtual 47, extraordinária virtual 8, de posse 5, especial 5 |
| De outros tipos gerais | reunião de comissão 203, Jovem Vereador 5, audiência pública 3 |
| Desde 2024 | 247: 236 realizadas, 5 com a pauta publicada e sem marca de iniciada, 6 com a pauta em elaboração, todas futuras (de 7 a 11 de dezembro de 2026) |
| Quadro de hoje (2026-12-05) | 7 registros, de 3 a 11 de dezembro: a sessão especial de 3/12, realizada, a reunião da Comissão de Constituição, Justiça e Redação e as cinco sessões ordinárias de 7 a 11/12, as seis últimas com a pauta em elaboração |
| Dias simulados, de 2024-01-01 a 2026-12-05 | 1.070 |
| Dias com o quadro vazio | 208, nos recessos de janeiro e de julho e no fim de dezembro |
| Registros no quadro | de 3 a 5 em 645 dias; no máximo 9 (2026-08-14) |
| Dias em que o quadro já mostrava a quinzena seguinte | 350; em 30 deles, com registros que sobraram da quinzena atual; nenhum com registro no mesmo dia da última sessão, depois dela |
| Dias em que só a quinzena do calendário daria outra lista | 412 |
| Horas de abertura fora do formato hh:mm | 10, como "14", "9:00" e "14;06" |
| Ordem da hora no quadro | a do texto, pelo banco: em 2018-03-19, a reunião das "9:00" sai antes da sessão das "14:42" do mesmo dia, como se fosse posterior |
| Reuniões sem comissão | 0 |
| Custo do quadro de hoje | 30 consultas, 25 delas das sessões: 3 do filtro e 22 de tipo, legislatura, sessão legislativa e, na reunião, comissão, lidos um a um; e 4,3 KB |

A reprodução da regra deu, para hoje, a mesma lista do filtro do portal atual. A regra escrita
abaixo, com uma consulta só sobre uma janela de no máximo 31 dias, deu a mesma lista da
reprodução em todos os 1.090 dias simulados, de 2024-01-01 a 2026-12-25. Duas leituras soltas
de dezembro dariam outra lista: tomar dezembro inteiro como primeira quinzena, em 9 dias (de 16
a 20 de dezembro de 2024 e de 16 a 19 de dezembro de 2025), e estender ao dia 31 a quinzena
seguinte vinda de novembro, em 6 (2024-11-29 e 30 e de 2025-11-27 a 30). As duas pediriam uma
janela de 46 dias.

## Escopo

- App que recebe o código: `cmj.cms`. A escolha das sessões e o bloco ficam em serviços; o
  desenho, num parcial da pasta da capa, em `_templates/v8/v8/partials/cms/capa/`.
- Pontos de entrada: nenhum novo. O bloco aparece na raiz do portal com a troca de portal
  ligada, pela tela da capa da E1.
- Legado tocado: `_frontend/v8/src/css/temas/oficial/elementos.css` (os cartões das sessões e a
  etiqueta da situação), que pede rebuild do v8. O cadastro de sessões é só lido; o filtro do
  portal atual não muda.
- A regra fica em dois lugares até o portal atual sair do ar: no filtro dele e no serviço do
  `cms`. O teste de paridade (CMS-CSE-021) e a conferência (CMS-CSE-020) seguram os dois iguais.
- O migrador não muda, e não há model nem migration.
- Fica para depois: os demais blocos da capa (E3 e E5); o cache da capa (F2).

## Regras

### Escolha das sessões

- CMS-CSE-001 [implementado] O dia de hoje é a data local do portal, dada pelo relógio que o serviço
  recebe. A quinzena atual é escolhida pelo dia de hoje: até o dia 15 é a primeira, do dia 1 ao
  15; depois, a segunda, do dia 16 ao último dia do mês. Só quando hoje está entre 1 e 15 de
  dezembro a quinzena atual vai até o dia 31; de 16 a 31 de dezembro, ela vai do 16 ao 31. A
  quinzena seguinte nunca é estendida: se hoje é até o dia 15, ela vai do dia 16 ao fim do mês
  (em dezembro, de 16 a 31); senão, do dia 1 ao 15 do mês seguinte (vinda de novembro, de 1 a 15
  de dezembro). Evidência: `cmj/cms/services/s_capa_sessoes.py::QuinzenasDoDia.de`,
  `cmj/cms/services/s_capa_sessoes.py::SessoesDaQuinzena.escolher`.
- CMS-CSE-002 [implementado] Para o fim da quinzena, conta como sessão só o registro do tipo geral
  "Sessão" do cadastro: hoje, a ordinária, a extraordinária, a especial, a de posse e as
  virtuais. Reuniões de comissão, audiências públicas e sessões do Jovem Vereador entram na
  lista, mas não movem o fim. O fim ajustado da quinzena atual é o dia da última sessão dela,
  ou o último dia da quinzena, se ela não tem sessão. Evidência:
  `cmj/cms/services/s_capa_sessoes.py::SessoesDaQuinzena.da_janela`.
- CMS-CSE-003 [implementado] Enquanto hoje não passou do fim ajustado, o bloco mostra os registros de
  qualquer tipo do primeiro dia da quinzena atual até o fim ajustado. Evidência:
  `cmj/cms/services/s_capa_sessoes.py::SessoesDaQuinzena.da_janela`.
- CMS-CSE-004 [implementado] A partir do dia seguinte ao fim ajustado, o bloco passa à quinzena
  seguinte: mostra os registros dela inteira e também os que vieram depois da última sessão da
  quinzena atual, na mesma ordem da CMS-CSE-005, e antes do início da quinzena seguinte. A
  contagem é por dia inteiro: a lista começa no dia do mais antigo desses registros, ou no
  primeiro dia da quinzena seguinte, se não há nenhum. Evidência:
  `cmj/cms/services/s_capa_sessoes.py::SessoesDaQuinzena.da_janela`.
- CMS-CSE-005 [implementado] A lista sai em ordem decrescente de data de abertura, depois de hora e
  depois do id do registro, como hoje. A hora é comparada como o texto do cadastro, na ordem do
  banco (a do `ORDER BY` da consulta), e não como horário: "9:00" conta como posterior a
  "14:42". A lista tem no máximo 12 registros: passando disso, ficam de fora os mais antigos
  (D6). Evidência: `cmj/cms/services/s_capa_sessoes.py::SessoesDaQuinzena`,
  `cmj/cms/services/s_capa_sessoes.py::SessoesDaQuinzena.escolher`.
- CMS-CSE-006 [implementado] Sem registro na lista, o bloco não aparece, nem como espaço vazio
  (`capa-destaques.md`, CMS-CAP-034). Evidência:
  `cmj/cms/services/s_capa_sessoes.py::SessoesProntas`,
  `cmj/cms/services/s_capa.py::MontadorDaCapa.montar`.
- CMS-CSE-007 [implementado] As sessões são lidas do cadastro do sistema legislativo a cada
  requisição, numa consulta só, sobre a janela que vai do primeiro dia da quinzena atual ao
  último da seguinte, com no máximo 31 dias. O `cms` não guarda cópia delas e não usa o cache
  do filtro do portal atual (D1 e D2). Evidência:
  `cmj/cms/services/s_capa_sessoes.py::QuinzenasDoDia.janela`,
  `cmj/cms/services/s_capa_sessoes.py::SessoesDaQuinzena.lidos`.
- CMS-CSE-008 [implementado] A lista é a mesma para qualquer pessoa, anônima ou não: não depende de
  quem pede (CMS-CSE-040). Evidência: `cmj/cms/services/s_capa_sessoes.py::BlocoDeSessoes.dados`.

### Bloco na capa

- CMS-CSE-010 [implementado] O bloco "Sessões em Destaque" é registrado entre os blocos da capa logo
  depois dos destaques principais (`capa-destaques.md`, CMS-CAP-034 e D11),
  com título de segundo nível. Evidência: `cmj/cms/services/s_capa.py::BlocosDaCapa.todos`, `cmj/cms/services/s_capa_sessoes.py::BlocoDeSessoes`, `_templates/v8/v8/partials/cms/capa/sessoes.html:3`.
- CMS-CSE-011 [implementado] Cada registro mostra o nome curto que o cadastro monta, como título de
  terceiro nível e link para o resumo da sessão; a data de abertura por extenso, com o dia da
  semana, e a hora como foi cadastrada; o nome do tipo; e a legislatura e a sessão legislativa
  no formato do cadastro, como "21ª (2025 - 2028) (Atual)" e "2º (2026 - 2026) (Atual)". O bloco
  monta esses dois textos com o número e os anos, e põe a marca "(Atual)" quando o dia de hoje
  da escolha (CMS-CSE-001) está entre o início e o fim do período, e não pelo relógio do
  processo (D4 e D7). Todo registro tem o link, também o de pauta em elaboração (D5).
  Evidência: `cmj/cms/services/s_capa_sessoes.py::TextoDoPeriodo.__str__`, `cmj/cms/services/s_capa_sessoes.py::SessaoDaCapa.momento_de`, `cmj/cms/services/s_capa_sessoes.py::BlocoDeSessoes.sessao`, `_templates/v8/v8/partials/cms/capa/sessoes.html:8`, `_templates/v8/v8/partials/cms/capa/sessoes.html:10`.
- CMS-CSE-012 [implementado] Cada registro mostra a situação em texto: "Pauta em elaboração", quando
  a pauta não foi publicada; com a pauta publicada, "Pauta publicada" e, pelos marcadores do
  cadastro, o tipo geral seguido de "em andamento" (iniciada e não finalizada), "realizada"
  (iniciada e finalizada) ou "cancelada" (finalizada sem ter sido iniciada). O marcador sem
  valor conta como não marcado. A cor não distingue nada sozinha. Evidência: `cmj/cms/services/s_capa_sessoes.py::SituacaoDaSessao.textos`, `_templates/v8/v8/partials/cms/capa/sessoes.html:15`.
- CMS-CSE-013 [implementado] O bloco ocupa a largura toda da capa, abaixo dos destaques principais.
  Os registros ficam em cartões lado a lado, quantos couberem na largura, sem consulta de
  mídia; em tela estreita, um sob o outro. Não há rolagem interna (D3). Evidência: `_frontend/v8/src/css/temas/oficial/elementos.css:406`.
- CMS-CSE-014 [implementado] O registro cujo nome o cadastro não consegue montar, como uma reunião sem
  comissão, aparece com o número e o nome do tipo, e o bloco não cai. Evidência:
  `cmj/cms/services/s_capa_sessoes.py::BlocoDeSessoes.nome`.

### Conferência

- CMS-CSE-020 [implementado] A camada `capa` do `cms_conferir` compara, para o dia de hoje, a lista do
  filtro do portal atual com a do bloco do `cms`, pelos ids dos registros, na mesma ordem, e,
  com o tipo da capa ligado no servidor, confere que a tela mostra os mesmos nomes. O bloco é
  montado com um relógio fixo na data local do momento, a mesma que o filtro lê. A conferência
  roda só no ambiente de desenvolvimento (`conferencia.md`, CMS-CNF-070), em que o cache é o
  nulo do Django: ali o filtro calcula a lista a cada chamada e não guarda nada, e a
  conferência não apaga nem grava chave de cache. Evidência:
  `cmj/cms/conferencia/capa.py::ConferidorDaCapa._sessoes`,
  `cmj/cms/conferencia/capa.py::ConferidorDaCapa._tela`.
- CMS-CSE-021 [implementado] Um teste compara a escolha do bloco com a do filtro do portal atual numa
  série de datas que cobre: as duas quinzenas; de 1 a 15 e de 16 a 20 de dezembro, com sessão
  nos dois trechos; a virada do ano; a passagem para a quinzena seguinte, inclusive a de
  novembro para dezembro, nos últimos dias de novembro depois da última sessão; os registros
  que sobram dela; e um dia com reunião e sessão em horas que o texto ordena fora da ordem de
  horário, como "9:00" e "14:42". O relógio do filtro é trocado por `mock.patch` do
  `timezone.localdate` que ele usa, já que o projeto não tem biblioteca de relógio; o serviço do
  `cms` recebe o relógio no construtor. O cache dos testes é o nulo, e o filtro calcula a lista
  a cada chamada. Evidência:
  `cmj/cms/tests/test_capa_sessoes.py::test_mesma_escolha_do_filtro_do_portal_atual_dia_a_dia`.

## Requisitos de segurança

Modelagem feita em 2026-12-05 sobre o bloco, pelos sete itens da varredura de
`docs/specs/README.md`.

- CMS-CSE-040 [implementado] O bloco mostra os mesmos registros a qualquer pessoa, como o portal
  atual: o cadastro de sessões é público no sistema legislativo. O registro com a pauta em
  elaboração aparece com os campos que a pesquisa pública de sessões já mostra dele: nome,
  data, hora, tipo, legislatura, sessão legislativa e situação. O link para o resumo é o único
  item que a pesquisa pública não dá a esse registro, para quem não opera o cadastro; o resumo
  é público por endereço e, nesse caso, mostra só a identificação e o aviso. O bloco não leva à
  tela de detalhe do cadastro, nem à pauta, à ata ou ao PDF. Item da varredura: 1.
  Evidência: `cmj/cms/services/s_capa_sessoes.py::BlocoDeSessoes.dados`,
  `_templates/v8/v8/partials/cms/capa/sessoes.html:8`.
- CMS-CSE-041 [implementado] O bloco lê do cadastro só: o número da sessão; a data e a hora de
  abertura; o nome, o tipo geral e o tipo de numeração do tipo; na reunião, o nome da comissão;
  o número e as datas de início e de fim da legislatura e da sessão legislativa; os três
  marcadores da situação; e o id do registro, usado só no link. O número, o tipo de numeração e
  a comissão servem só ao nome curto, e as datas dos períodos, só à marca "(Atual)". Os
  metadados, o estado do painel, os endereços de áudio e de vídeo e os arquivos de pauta, ata e
  anexo não são lidos. Item da varredura: 2. Evidência:
  `cmj/cms/services/s_capa_sessoes.py::SessoesDaQuinzena`.
- CMS-CSE-042 [implementado] O bloco não lê parâmetro nenhum da requisição, não lê arquivo e não tem
  link para arquivo da sessão. O endereço do resumo é montado pelo nome da rota do sistema
  legislativo, com o id do registro. Item da varredura: 3. Evidência: `cmj/cms/services/s_capa_sessoes.py::BlocoDeSessoes.sessao`, `cmj/cms/views/v_capa.py::CapaDoCmsView`.
- CMS-CSE-043 [implementado] Nome, tipo, legislatura, sessão legislativa e hora saem com escape.
  Nenhum texto do cadastro é marcado como HTML seguro, e nada é montado por script.
  Item da varredura: 4. Evidência: `_templates/v8/v8/partials/cms/capa/sessoes.html:8`.
- CMS-CSE-044 [implementado] A resposta da capa para o anônimo não leva nada de um usuário, e a de
  quem entrou é privada (`capa-destaques.md`, CMS-CAP-045). O bloco não lê nem grava o cache do
  portal atual. Item da varredura: 5. Evidência: `cmj/cms/views/v_capa.py::CapaDoCmsView`,
  `cmj/cms/services/s_capa_sessoes.py::SessoesDaQuinzena.lidos`.
- CMS-CSE-045 [implementado] O bloco faz uma consulta só, qualquer que seja o número de registros e
  de reuniões entre eles, com o tipo, a comissão, a legislatura e a sessão legislativa trazidos
  junto, sobre uma janela de no máximo 31 dias. Nunca mostra mais de 12 registros, não lê
  configuração nova e não faz requisição a outra origem. Itens da varredura: 6 e 7.
  Evidência: `cmj/cms/services/s_capa_sessoes.py::SessoesDaQuinzena.escolher`,
  `cmj/cms/services/s_capa_sessoes.py::SessoesDaQuinzena.lidos`.

## Desenho

| Peça | Onde | Padrão | Papel |
| --- | --- | --- | --- |
| `QuinzenasDoDia` | serviços | Value Object | De uma data, a quinzena atual (até o dia 31 só quando hoje está entre 1 e 15 de dezembro), a seguinte, nunca estendida, e a janela de leitura (CMS-CSE-001 e 007) |
| `SessoesDaQuinzena` | serviços | Query Object | Lê a janela numa consulta só, com o relógio e o teto recebidos no construtor, já na ordem do banco da CMS-CSE-005; a consulta traz junto o tipo, a comissão, a legislatura e a sessão legislativa, só com os campos de CMS-CSE-041. Aplica o fim ajustado, a passagem à quinzena seguinte, os registros que sobram, pela posição na lista ordenada e sem comparar horas em Python, e o teto (CMS-CSE-002 a 005 e 007). Devolve os registros e o dia de hoje que usou |
| `SituacaoDaSessao` | serviços | Value Object | O texto da situação, a partir da pauta publicada, dos marcadores de iniciada e finalizada e do tipo geral (CMS-CSE-012) |
| `TextoDoPeriodo` | serviços | Value Object | O texto da legislatura ou da sessão legislativa no formato do cadastro, com o número, o sinal do ordinal e os anos, e a marca "(Atual)" pelo dia de hoje da escolha (CMS-CSE-011, D7) |
| `SessaoDaCapa`, `SessoesProntas` | serviços | Value Object | Os dados prontos para o template. `SessaoDaCapa` leva o valor do atributo `datetime` pronto: a data e, quando a hora cadastrada está no formato hh:mm, com hora de 00 a 23 e minuto de 00 a 59, a hora; a hora como foi cadastrada vai à parte, para o texto. `SessoesProntas` é falso sem registro, e o bloco não aparece (CMS-CSE-006) |
| `BlocoDeSessoes` | serviços | Strategy | Segue o contrato `BlocoDaCapa` sem herdar dele, como o de Acesso Rápido (`acesso-rapido.md`, CMS-ARS-021): nome `sessoes`, ordem 15, entre os destaques principais (10) e o Acesso Rápido (20), e os dados. Recebe `SessoesDaQuinzena` no construtor; monta o nome curto, com a reserva de CMS-CSE-014, os textos dos períodos e o endereço do resumo pelo nome da rota |
| `BlocosDaCapa.padrao()` | serviços | Registry | Ganha o bloco novo |
| `partials/cms/capa/sessoes.html` | templates | | O desenho do bloco: `section` com `h2`, lista de cartões, `h3` com o link e `time` com o valor pronto do `SessaoDaCapa` no atributo `datetime`. O texto visível mostra sempre a data por extenso, com o dia da semana, e a hora como foi cadastrada |
| CSS da capa | `elementos.css` | | A grade dos cartões das sessões e a etiqueta da situação, com as cores e a borda dos tokens que já existem |
| `ConferidorDaCapa` | conferência | | Ganha a comparação do bloco (CMS-CSE-020), com o relógio fixo na data local do momento. Recebe no construtor, como as colaboradoras dos outros blocos, a fábrica de `SessoesDaQuinzena`, o filtro do portal atual, o `BlocoDeSessoes` que monta os nomes esperados na tela e o relógio |

O bloco fica num módulo próprio de serviços, `s_capa_sessoes.py`, que não importa o `s_capa.py`:
o `s_capa.py` só o registra. Assim os blocos das partes E3 a E5 não disputam o mesmo módulo.
Sem componente Vue: o bloco é HTML do Django (`roteiro.md`, CMS-ROT-014 a 017).

Testes planejados, em `cmj/cms/tests/test_capa_sessoes.py`: as regras de escolha contra o
serviço, com o relógio trocado (datas nas duas quinzenas, de 1 a 15 e de 16 a 31 de dezembro,
a virada do ano, a quinzena sem sessão, a passagem, inclusive a vinda de novembro, e os
registros que sobram); o dia de hoje pela data local, com o relógio em UTC perto da meia-noite
(CMS-CSE-001); a ordem pela hora como texto, com "9:00" e "14:42" no mesmo dia
(CMS-CSE-005); a paridade com o filtro do portal atual (CMS-CSE-021); o mesmo bloco para
anônimo, conta sem vínculo, leitor de restritos e superusuário; o número fixo de consultas com
1 e com 12 registros, entre eles uma reunião de comissão; os textos da situação nas cinco
combinações dos marcadores, inclusive o marcador sem valor (CMS-CSE-012); a reunião sem
comissão, que aparece com o número e o nome do tipo, sem derrubar o bloco (CMS-CSE-014); o link
para o resumo também no registro de pauta em elaboração, a data por extenso com o dia da
semana, a hora como foi cadastrada e o atributo `datetime` sem a hora fora do formato
(CMS-CSE-011); a marca "(Atual)" pelo relógio trocado, e não pelo do processo nem pela data da
sessão, com sessões de dois anos na lista da virada (CMS-CSE-011, D7); o escape e a ausência
de link para arquivo no parcial; e a ordem do bloco na capa.

## Diferenças esperadas na conferência

- O bloco fica abaixo dos destaques principais, na largura toda, e não ao lado deles (D3).
- A data ganha o dia da semana; hoje sai por extenso sem ele, como "11 de Dezembro de 2026". A
  hora sai como foi cadastrada, como hoje.
- A situação sai em texto com a inicial maiúscula só na primeira palavra, sem as cores de hoje.
- O registro cujo nome o cadastro não monta, como uma reunião sem comissão, aparece com o número
  e o nome do tipo (CMS-CSE-014). No portal atual ele derruba a capa. Hoje não há caso.
- A marca "(Atual)" da legislatura e da sessão legislativa segue o dia de hoje do bloco, e não o
  relógio do processo, como no portal atual (D7). Nos dados de hoje, os dois dão o mesmo texto.
- O bloco mostra a lista do dia e a situação do momento. Em produção, o portal atual guarda a
  lista por até 30 minutos, num cache que não cai na virada do dia, e o fragmento da capa até a
  próxima gravação de sessão ou de documento: depois da virada do dia, a capa dele pode mostrar
  a lista de um dia anterior. A conferência não vê essa defasagem: compara com o filtro
  (`conferencia.md`, CMS-CNF-010) e roda só no ambiente de desenvolvimento, em que o cache é o
  nulo do Django (CMS-CSE-020).
- O teto de 12 registros não corta nada nos dados de hoje: o máximo medido foi 9.

Decisões tomadas na implementação, em 2026-12-05, pela opção que seria a recomendada:

- O relógio é o mesmo dos outros blocos da capa: uma função que devolve o momento, com o fuso,
  e o dia de hoje é a data local dele. `SessoesDaQuinzena.escolher()` devolve o dia usado e os
  registros, nessa ordem.
- O nome curto é o `epigrafe` do cadastro, chamado sobre os registros da consulta única: ele só
  usa campos que a consulta já traz e não faz consulta nova. Qualquer erro dele leva à reserva
  da CMS-CSE-014, `<número>ª <nome do tipo>`, como "1ª Comissões Temáticas".
- A data aparece como "Sexta-feira, 11 de Dezembro de 2026 às 08:00", no formato do idioma do
  portal, e o atributo `datetime` sai como `2026-12-11T08:00`, sem fuso, ou só com a data
  quando a hora está fora do formato. Abertura, tipo, legislatura e sessão legislativa ficam
  numa lista de definições, com os rótulos do quadro de hoje.
- A situação sai em etiquetas de texto iguais, com a borda e a cor de texto suave dos tokens, e
  sem cor por situação, como a lista de diferenças esperadas diz.
- A conferência compara a lista inteira do filtro com a do bloco. Num dia com mais de 12
  registros, a diferença aparece, com as duas contagens: é a do teto (D6), que os dados de hoje
  não alcançam. Ela conta os registros do portal atual em `capa_sessoes_conferidas` e aponta
  `sessoes`, quando as listas diferem, e `sessoes_na_tela`, quando a tela mostra outros nomes.
- O teste de paridade percorre todos os dias de outubro de 2025 a fevereiro de 2026 num cadastro
  montado para cobrir os casos da CMS-CSE-021. Ele acusa a diferença quando, de propósito, se
  tira a extensão de dezembro, se estende a quinzena seguinte vinda de novembro ou se ordena a
  hora de outro jeito.

## Riscos de segurança

Nenhum risco encontrado nos itens 1 a 7 (2026-12-05): a parte só lê o cadastro de sessões, que
é público no sistema legislativo, mostra os mesmos campos do quadro do portal atual, e o link do
registro com a pauta em elaboração leva ao resumo, que é público por endereço e, nesse caso,
mostra só a identificação e o aviso.

## Dúvidas

- D1. Que regra escolhe as sessões (CMS-CSE-001 a 005). Opções: (a) a regra de hoje inteira: a
  quinzena do calendário, com a primeira de dezembro até o dia 31, o fim ajustado à última
  sessão, a passagem à quinzena seguinte no dia depois dela e os registros que sobram; (b) só a
  quinzena do calendário; (c) as próximas sessões a partir de hoje, sem quinzena. A opção (b)
  daria outra lista em 412 dos 1.070 dias simulados. Recomendação: (a): é a mesma lista do
  portal atual, conferível dia a dia, e a passagem evita que o quadro mostre só sessões passadas
  nos últimos dias da quinzena.
  Decisão (2026-12-05, por delegação do responsável, na recomendação): (a).
- D2. Onde fica a regra (CMS-CSE-007). Opções: (a) num serviço do `cms`, que lê o cadastro de
  sessões, como a E2 lê o de parlamentares; o filtro do portal atual fica como está; (b) num
  serviço novo em `sapl/sessao`, usado pelo filtro e pelo `cms`; (c) o `cms` chama o filtro do
  portal atual. A opção (b) muda um app do sistema legislativo sem pedido; a (c) traz o cache
  de 30 minutos compartilhado, que em produção não cai na virada do dia, e a consulta por
  sessão, e lê o relógio por dentro, sem injeção. Recomendação: (a), com o teste de paridade
  (CMS-CSE-021). A regra pode passar ao sistema legislativo quando as telas de sessão forem
  reformuladas, como a lista de parlamentares (a antiga parte D14 do roteiro).
  Decisão (2026-12-05, por delegação do responsável, na recomendação): (a).
- D3. Disposição (CMS-CSE-013). Opções: (a) abaixo dos destaques principais, na largura toda,
  com os registros em cartões lado a lado; (b) ao lado dos destaques em tela larga, como hoje,
  nas duas colunas da grade da capa, com rolagem interna na coluna das sessões. Pesos: a faixa
  de destaques da E1 foi desenhada e aprovada na largura toda, e numa coluna cairia para cerca
  de 540 px por destaque, em 1280 px de largura; a lista vai de 1 a 9 registros e some em 208 de 1.070 dias, e com (b)
  a faixa mudaria de largura ao longo do ano; a coluna de hoje rola por dentro, o que pede foco
  pelo teclado (e-MAG e WCAG 2.1.1) e cria uma rolagem dentro da outra; em tela estreita as duas
  opções dão a ordem de hoje. Recomendação: (a).
  Decisão (2026-12-05, por delegação do responsável, na recomendação): (a).
- D4. O que cada registro mostra (CMS-CSE-011 e 012). Opções: (a) como hoje: nome com link, data
  e hora, tipo, legislatura, sessão legislativa e situação; (b) sem a legislatura e a sessão
  legislativa, que na capa são quase sempre as atuais; (c) como hoje, mais os links para pauta,
  ata e vídeo, como a pesquisa de sessões. Recomendação: (a): mesmo conteúdo do portal atual; a
  opção (c) traz arquivos e endereços de vídeo para a capa, o que fica com as telas da sessão.
  Decisão (2026-12-05, por delegação do responsável, na recomendação): (a).
- D5. Link do registro com a pauta em elaboração (CMS-CSE-011 e 040). Hoje 6 registros estão
  nessa situação, todos futuros e todos no quadro de hoje. Opções: (a) como hoje: todo
  registro leva ao resumo, que é público e avisa que a pauta está em elaboração; (b) só o de
  pauta publicada tem link, como na pesquisa de sessões e no v6. Recomendação: (a).
  Decisão (2026-12-05, por delegação do responsável, na recomendação): (a).
- D6. Teto (CMS-CSE-005). Opções: (a) no máximo 12 registros, deixando de fora os mais antigos,
  como os outros blocos da capa têm teto (`capa-destaques.md`, CMS-CAP-021;
  `capa-parlamentares.md`, CMS-CPL-004); (b) sem teto, como hoje. O máximo medido foi 9.
  Recomendação: (a).
  Decisão (2026-12-05, por delegação do responsável, na recomendação): (a).
- D7. Texto da legislatura e da sessão legislativa (CMS-CSE-011). O texto do cadastro leva a
  marca "(Atual)" pela data do relógio do processo
  (`sapl/decorators.py::vigencia_atual.display_atual`, nos `__str__` de
  `sapl/parlamentares/models.py:60` e `110`), e não pelo relógio que o serviço recebe (CMS-CSE-001).
  Opções: (a) o bloco monta o texto no formato do cadastro, com o número e os anos, e a marca pelo
  dia de hoje da escolha; (b) o bloco usa o texto do cadastro, e a marca segue o relógio do
  processo; os testes com o relógio trocado não a verificam. Pesos: a (b) deixa no bloco um
  colaborador escondido, contra a injeção de dependência do projeto, e, num teste que simula 2024,
  mostra a lista de 2024 com a marca do dia real; a (a) repete um formato de uma linha de cada
  `__str__`. Recomendação: (a). Decisão (2026-12-05, por delegação do responsável, na recomendação):
  (a).

## Fora do escopo

- Vídeos, transmissão ao vivo e popups (E3 e E5).
- O ícone "Sessões Online" do cabeçalho do portal atual, que pulsa quando há sessão na quinzena:
  é do cabeçalho, e não da capa.
- As telas da sessão (resumo, pauta, ata, pesquisa) no v8: são do sistema legislativo, com
  roteiro próprio. O link do bloco leva ao resumo do portal atual, como o da matéria na notícia
  (`noticia.md`, CMS-NOT-013).
- Os filtros `sessaoplenaria_quinzena_old` e `sessaoplenaria_semanal`, que nenhum template usa.
- Cache da capa e teste de carga (F2).
