# Transferegov: sala de situação (parte 6)

Status: implementado nos três lotes (TGV-SAL-001 a 013 e 060 a 064); dúvidas D1 a D11 decididas pelo responsável em 2026-12-04, todas na recomendação
Última verificação: 2026-12-04 (commit `59b4ed179`)
Código principal: `cmj/transferegov/services/s_sala.py`, `cmj/transferegov/services/s_recortes.py`,
`cmj/transferegov/services/s_diagnostico.py`,
`cmj/transferegov/views/v_telas.py`, `_templates/v8/v8/transferegov/sala.html`,
`_frontend/v8/src/modules/transferegov/ilhas/SalaDeSituacao.vue`,
`_frontend/v8/src/modules/transferegov/componentes/sala/`,
`_frontend/v8/src/modules/transferegov/componentes/FiltrosDasTransferencias.vue`
Testes: `cmj/transferegov/tests/test_sala.py`, `_frontend/v8/tests/transferegov/sala.spec.js`
Quando ler: Antes de mexer na sala de situação em tela cheia.

Esta é a mini-spec do segundo item da parte 6 do `roteiro.md`, pedido pelo responsável em
2026-12-04: a **sala de situação**, uma tela de acompanhamento em tela cheia, com abas, gráficos,
alertas e uma diagramação própria. A inspiração é o painel do especialista
(`__notebooks_private/transferegov/obeya-jatai.html`, "OBEYA TGOV — Sala de Guerra de Captação"),
mas a tela é nossa, com o design system do v8 e os cálculos e filtros aprimorados (pedido do
responsável: "utilize as ideias... mas construa o nosso, aprimorando cálculos e filtros dentro do
nosso design").

Leitura do painel do especialista (2026-12-04): sete abas (Comando, Radar, Gantt, Pareto,
Diagnóstico, Emendas, Execução), cabeçalho com município, população, PIB, data de referência,
relógio e contador de alertas, e uma gaveta com o registro e o parecer. As regras estão no próprio
HTML: indicadores (repasse aprovado, taxa de aprovação, propostas ativas, "valor em jogo",
emendas, per capita, repasse/PIB), funil cadastro → análise → aprovação → celebração, carta de
controle p da aprovação anual, radar de modalidades em cinco eixos, semáforo de prazos
(vencida, âmbar até 90 dias, análise acima de 180 dias), achados "Kaizen" por limites fixos
(órgão líder acima de 40% do repasse, vigências vencidas, análise média acima de 180 dias,
rejeição anual acima da média + 1σ, indicações de emenda sem proposta), PDCA e Hoshin com metas
fixas, e Ishikawa e cinco porquês por palavra-chave no objeto da proposta rejeitada, com
hipóteses fixas.

Nenhum dado novo do Transferegov é preciso: o app já coleta tudo o que o painel usa, e mais. Ficam
fora deste item a população e o PIB (fonte do IBGE, D11) e as indicações de emenda ainda sem
proposta (`emendas.md`, fora do escopo).

## Escopo

- App que recebe o código: `cmj.transferegov`, com o serviço em `services/s_sala.py`.
- Pontos de entrada: a página `/transferencias-federais/sala-de-situacao`, no layout `minimal`
  do v8, com uma ilha Vue, e o JSON `/v8/transferegov/sala/`, os dois só no conjunto da troca de
  portal e para quem tem a permissão de leitura, como as outras telas (TGV-TEL-002). Um botão "Sala de situação" ao lado de
  "Programas abertos", no cabeçalho do explorador.
- Design system: tipos novos no `Grafico` (radar, funil e faixas de controle), com amostra na
  vitrine (D9).
- Legado tocado: `cmj/v8/urls_raiz.py` (as rotas novas). Nenhum outro.

### Abas (D1)

| Aba | Conteúdo | Ideia de origem | Aprimoramento |
| --- | --- | --- | --- |
| Visão geral | Indicadores, evolução anual, funil, repasse por módulo, radar dos módulos | Comando | Indicadores pelas nossas situações (D3); funil pelas datas reais de cada etapa, com o tempo mediano entre elas |
| Carteira | Tabela da seleção, com prazo, situação e valor, e o dossiê na gaveta | Radar | A `Tabela` do design system, ordenável, com os filtros da sala |
| Linha do tempo | O Gantt de portfólio, com a janela do gráfico | Gantt | O `LinhaDoTempo` já existente, com os riscos de prazo |
| Concentração | Paretos de órgão e de autor de emenda, rejeições por ano e índice de concentração | Pareto | Índice de Herfindahl-Hirschman, além da parte do órgão líder |
| Diagnóstico | Achados por regra, carta de controle e causas prováveis de rejeição | Diagnóstico, Kaizen, PDCA, Ishikawa | D5 |
| Emendas | Cartões por autor (parlamentar, bancada, comissão) e o total por autor | Emendas | Pela chave normalizada do autor (`emendas.md`, TGV-EME-040) |
| Execução | Empenhado, desembolsado e executado por mês e por ano, e os lançamentos | Execução | Os cinco módulos, não só especiais e fundo a fundo |
| Oportunidades | Os programas abertos do município | (nossa) | `programas-abertos.md` |

### Alertas (D6)

| Alerta | Regra |
| --- | --- |
| Vigência vencida | O prazo "vencida" do explorador (TGV-TEL-030, D11 das telas) |
| Vigência a vencer | Fim da vigência em até 90 dias |
| Análise parada | Em análise há mais de 180 dias, contados do envio |
| Prestação de contas atrasada | TGV-INS-042 |
| Programa aberto encerrando | Janela de proposta do município fechando em até 7 dias (`programas-abertos.md`) |

## Regras

- TGV-SAL-001 [implementado] A sala de situação é uma página do v8 no layout `minimal`, em tela cheia,
  com o cabeçalho (município, fonte e data da carga, relógio e contador de alertas), os filtros e
  as abas da tabela "Abas" (D1, D8). Evidência: `cmj/transferegov/services/s_sala.py::AbaDaSala`, `cmj/transferegov/views/v_telas.py::SalaView`, `_templates/v8/v8/transferegov/sala.html:6`, `_frontend/v8/src/modules/transferegov/ilhas/SalaDeSituacao.vue:8`.
- TGV-SAL-002 [implementado] Os filtros são os do explorador, inclusive o período, comuns a todas as
  abas e guardados no endereço; um link leva a seleção ao explorador e o explorador leva a dele à
  sala (D2). Evidência: `cmj/transferegov/services/s_telas.py::FiltrosDaConsulta.do_get`, `_frontend/v8/src/modules/transferegov/componentes/FiltrosDasTransferencias.vue:9`, `_frontend/v8/src/modules/transferegov/ilhas/SalaDeSituacao.vue:356`, `_templates/v8/v8/transferegov/explorador.html:12`, `_frontend/v8/src/modules/transferegov/ilhas/ExploradorDeTransferencias.vue:66`.
- TGV-SAL-003 [implementado] Todo número sai do serviço, sobre as situações normalizadas e os prazos do
  portal (D3); o Vue só desenha (TGV-TEL-077). O que é calculado é rotulado (TGV-TEL-071).
  Evidência: `cmj/transferegov/services/s_sala.py::ServicoDaSala.montar`.
- TGV-SAL-004 [implementado] Os indicadores da visão geral são os da D4, e cada um abre a carteira
  filtrada pelo que ele conta: um recorte de lista fechada no endereço (`recorte`: aprovadas, em
  análise, valor em jogo, com emenda, vigência vencida, a vencer, análise parada e prestação de
  contas atrasada), aplicado à base antes dos filtros, das facetas e dos totais, e que vale também
  no explorador, como ficha removível. Os recortes de prazo usam o próprio classificador. Evidência: `cmj/transferegov/services/s_sala.py::IndicadoresDaSala`, `cmj/transferegov/services/s_recortes.py::RecortesDaSelecao`, `cmj/transferegov/services/s_recortes.py::RecortesDaSelecao.aplicar`, `cmj/transferegov/services/s_telas.py::ServicoDasTelas.comum`, `_frontend/v8/src/modules/transferegov/ilhas/SalaDeSituacao.vue:385`.
- TGV-SAL-005 [implementado] O funil conta as transferências que chegaram a cada etapa (enviada,
  decidida, aprovada, celebrada, em execução ou concluída) e mostra o tempo mediano entre uma
  etapa e a seguinte, pelas datas registradas. Evidência:
  `cmj/transferegov/services/s_sala.py::FunilDaSala`.
- TGV-SAL-006 [implementado] A concentração traz a parte do órgão líder e o índice de
  Herfindahl-Hirschman do repasse aprovado por órgão, com a faixa (desconcentrado abaixo de
  1.500, moderado até 2.500, concentrado acima). Evidência:
  `cmj/transferegov/services/s_sala.py::ConcentracaoDaSala`.
- TGV-SAL-007 [implementado] A aba Diagnóstico segue a D5 e começa pelos achados por regra, cada um com o
  nível (crítico, atenção ou informação), o número no título e, quando há, o destino na sala: a
  aba, com o recorte ou os filtros que mostram o que ele conta. Os gatilhos do painel de origem,
  aprimorados: vigências vencidas, prestação de contas atrasada, análise parada (crítica quando a
  mediana do tempo em análise passa de 180 dias), vigências a vencer, concentração pela faixa do
  índice (TGV-SAL-006), a taxa de aprovação fora do padrão pela carta de controle (TGV-SAL-010),
  a parte das rejeições sem motivo registrado (a partir de 50%) e o tipo de objeto com rejeição
  alta (TGV-SAL-012). No mesmo nível, os prazos vêm primeiro. Evidência: `cmj/transferegov/services/s_diagnostico.py::AchadosDoDiagnostico`, `cmj/transferegov/services/s_diagnostico.py::DiagnosticoDaSala`, `cmj/transferegov/services/s_sala.py::ServicoDaSala.montar`, `_frontend/v8/src/modules/transferegov/componentes/sala/DiagnosticoDaSala.vue:8`, `_frontend/v8/src/modules/transferegov/ilhas/SalaDeSituacao.vue:391`.
- TGV-SAL-008 [implementado] Os alertas seguem a tabela "Alertas": o contador fica no cabeçalho, e uma
  gaveta lista os alertas por tipo, cada um abrindo o dossiê (D6). Evidência: `cmj/transferegov/services/s_sala.py::AlertasDaSala`, `_frontend/v8/src/modules/transferegov/ilhas/SalaDeSituacao.vue:494`, `_frontend/v8/src/modules/transferegov/componentes/sala/AlertasDaSala.vue:57`.
- TGV-SAL-009 [implementado] O modo de apresentação segue a D7: desligado por padrão, o botão
  "Apresentar" do cabeçalho o liga e o desliga ("Parar apresentação"). Ligado, a sala troca de
  aba a cada 60 s, na ordem das abas, e cada troca, pelo rodízio ou por quem olha, recomeça a
  contagem; a cada 5 minutos as respostas guardadas envelhecem e a aba à vista é pedida de novo.
  Uma linha sob o cabeçalho diz que está apresentando, qual é a próxima aba e a hora da última
  atualização; o relógio do cabeçalho segue. O modo fica no endereço (`apresentar=1`), para a TV
  abrir a página já apresentando; o rodízio substitui o endereço, sem encher o histórico, e o
  modo não vai ao JSON. Evidência: `_frontend/v8/src/modules/transferegov/ilhas/SalaDeSituacao.vue:31`, `_frontend/v8/src/modules/transferegov/ilhas/SalaDeSituacao.vue:64`, `_frontend/v8/src/modules/transferegov/ilhas/SalaDeSituacao.vue:488`, `_frontend/v8/src/modules/transferegov/ilhas/SalaDeSituacao.vue:488`, `_frontend/v8/src/modules/transferegov/ilhas/SalaDeSituacao.vue:488`, `_frontend/v8/src/modules/transferegov/ilhas/SalaDeSituacao.vue:488`, `_frontend/v8/src/modules/transferegov/ilhas/SalaDeSituacao.vue:488`, `_frontend/v8/src/modules/transferegov/ilhas/SalaDeSituacao.vue:488`.
- TGV-SAL-010 [implementado] A carta de controle p da taxa de aprovação por ano: a média p̄ é a
  das aprovadas sobre as decididas dos anos da carta; os limites de 2σ e 3σ de cada ano saem do
  número de decididas dele (σ = √(p̄(1 − p̄)/n)), presos entre 0 e 100%, e aparecem em degraus;
  ano com menos de 3 decididas fica fora, citado. Os sinais seguem as regras de Western Electric
  da D5 (um ponto além de 3σ; dois de três seguidos além de 2σ, do mesmo lado; oito seguidos do
  mesmo lado da média), com o lado, os anos e o ponto em destaque (abaixo, em perigo; acima, em
  sucesso); os números ficam numa tabela. Evidência: `cmj/transferegov/services/s_diagnostico.py::RegrasDeWesternElectric`, `cmj/transferegov/services/s_diagnostico.py::CartaDeControleP`, `_frontend/v8/src/modules/transferegov/componentes/sala/DiagnosticoDaSala.vue:57`.
- TGV-SAL-011 [implementado] As causas prováveis de rejeição (o grupo "rejeitada ou cancelada" do
  portal) saem do motivo registrado, procurado nesta ordem: o parecer (o da análise que rejeitou,
  senão o da última com parecer), a situação na fonte e a situação do portal (cancelada, contas
  rejeitadas). O motivo é a primeira classe de uma lista fechada com um termo no texto; parecer
  sem termo conhecido é "outro motivo", e sem nada, "sem motivo registrado", que fica por último.
  Cada motivo traz a quantidade, a parte, a base e até 5 exemplos, o parecer primeiro, com o trecho
  em volta do termo, como texto. Evidência: `cmj/transferegov/services/s_diagnostico.py::ClassificadorDeMotivo`, `cmj/transferegov/services/s_diagnostico.py::PareceresDasRejeitadas`, `cmj/transferegov/services/s_diagnostico.py::CausasDeRejeicao`, `cmj/transferegov/services/s_diagnostico.py::TrechoDoTexto`, `_frontend/v8/src/modules/transferegov/componentes/sala/DiagnosticoDaSala.vue:147`.
- TGV-SAL-012 [implementado] A rejeição por tipo de objeto: cada decidida ganha um tipo pelos termos do
  objeto (lista fechada, com "outros objetos" no fim), e cada tipo traz as decididas, as
  rejeitadas e a taxa, contra a do conjunto; o tipo com pelo menos 5 decididas e 15 pontos acima
  dela é destacado. Evidência: `cmj/transferegov/services/s_diagnostico.py::TiposDeObjeto`, `cmj/transferegov/services/s_diagnostico.py::CausasDeRejeicao`, `_frontend/v8/src/modules/transferegov/componentes/sala/DiagnosticoDaSala.vue:207`.
- TGV-SAL-013 [implementado] Na visão geral, o funil usa o tipo `funil` do design system, e os eixos dos
  módulos, o tipo `radar` (D9), além da tabela: cada eixo vai de 0 a 100, volume e valor em
  relação ao maior módulo, aprovação e execução em percentual, e regularidade sobre os anos do
  período da seleção, do primeiro ao último com transferência. Evidência: `cmj/transferegov/services/s_sala.py::ModulosDaSala.radar`, `_frontend/v8/src/modules/transferegov/componentes/sala/VisaoGeralDaSala.vue:73`, `_frontend/v8/src/modules/transferegov/componentes/sala/VisaoGeralDaSala.vue:144`.

## Requisitos de segurança

- TGV-SAL-060 [implementado] As duas rotas ficam só no conjunto da troca de portal e exigem a
  permissão de leitura, como as outras telas do app (TGV-TEL-001 e 002). Item da varredura: 1.
  Evidência: `cmj/v8/urls_raiz.py::urlpatterns`, `cmj/transferegov/views/v_telas.py::SalaView`,
  `cmj/transferegov/views/v_telas.py::SalaJsonView`.
- TGV-SAL-061 [implementado] A sala só mostra campos que as outras telas já mostram: nada de dado
  pessoal, e os textos da fonte (objeto, parecer) como texto puro (TGV-ROT-022 e 023). Itens da
  varredura: 2, 4 e 5. Evidência: `cmj/transferegov/services/s_sala.py::AlertasDaSala`,
  `cmj/transferegov/services/s_sala.py::ServicoDaSala`.
- TGV-SAL-062 [implementado] Os parâmetros são os do explorador, de listas fechadas ou convertidos
  (TGV-TEL-012). Item da varredura: 4. Evidência:
  `cmj/transferegov/services/s_telas.py::FiltrosDaConsulta.do_get`,
  `cmj/transferegov/services/s_sala.py::AbaDaSala`.
- TGV-SAL-063 [implementado] O JSON da sala é montado num número fixo de consultas agregadas,
  qualquer que seja a seleção, e a carteira é paginada. Item da varredura: 7. Evidência:
  `cmj/transferegov/services/s_sala.py::ServicoDaSala.montar`.
- TGV-SAL-064 [implementado] O modo de apresentação pede o JSON só quando a aba à vista muda ou a
  cada 5 minutos, um pedido por vez (o anterior é cancelado); com a página escondida, não troca de
  aba nem pede nada, e a atualização vencida é feita uma vez quando ela volta. Item da varredura:
  7. Evidência: `_frontend/v8/src/modules/transferegov/ilhas/SalaDeSituacao.vue:466`, `_frontend/v8/src/modules/transferegov/ilhas/SalaDeSituacao.vue:476`, `_frontend/v8/src/modules/transferegov/ilhas/SalaDeSituacao.vue:488`.

## Riscos de segurança

Nenhum risco encontrado nos itens 1 a 7 no legado alcançado (2026-12-04, por leitura do código).

## Dúvidas

- D1. Abas. Recomendação: as oito da tabela "Abas", com nomes do portal: o "Radar" vira
  "Carteira", e "Oportunidades" (os programas abertos) é nossa. Decisão (2026-12-04, do responsável): a recomendação.
- D2. Filtros. Recomendação: os do explorador, numa barra recolhível no topo, comuns a todas as
  abas, com o link de ida e volta ao explorador. Decisão (2026-12-04, do responsável): a recomendação.
- D3. Definições de situação e prazo. Opções: (a) as do portal, para o mesmo número aparecer
  igual em toda tela; (b) as do painel do especialista. Recomendação: (a). Decisão (2026-12-04, do responsável): a recomendação.
- D4. Indicadores da visão geral. Recomendação: repasse aprovado, taxa de aprovação, propostas
  ativas, "valor em jogo" (ativas mais aprovadas vigentes), valor das emendas, empenhado,
  desembolsado e prestação de contas atrasada; per capita e repasse/PIB só com a D11.
  Decisão (2026-12-04, do responsável): a recomendação.
- D5. Diagnóstico. Opções: (a) achados por regra, com o número e o link para a carteira filtrada
  (os gatilhos do "Kaizen", aprimorados: aging pela mediana, concentração pelo índice), a carta de
  controle p com as regras de Western Electric (um ponto além de 3σ, dois de três além de 2σ, oito
  seguidos do mesmo lado) e as causas prováveis de rejeição pelo parecer registrado e pelo objeto,
  com o trecho do parecer; PDCA e Hoshin ficam de fora, porque são metas e iniciativas de gestão
  para a prefeitura, não dados; (b) também PDCA e Hoshin, como no painel. Recomendação: (a).
  Decisão (2026-12-04, do responsável): a recomendação.
- D6. Alertas. Recomendação: os da tabela "Alertas", com o contador no cabeçalho e a gaveta.
  Decisão (2026-12-04, do responsável): a recomendação.
- D7. Modo de apresentação, para TV. Recomendação: atualização automática a cada 5 minutos,
  relógio no cabeçalho e um rodízio das abas (60 s por aba), desligado por padrão, ligado por um
  botão "Apresentar". Decisão (2026-12-04, do responsável): a recomendação.
- D8. Visual. Opções: (a) o tema em vigor do v8 (oficial, claro ou escuro), sem tema novo; (b) o
  tema "sala de situação" de TGV-TEL-079, escuro, no estilo do painel. Recomendação: (a), como
  pediu o responsável ("dentro do nosso design"). Decisão (2026-12-04, do responsável): a recomendação.
- D9. Gráficos novos no design system. Recomendação: tipos `radar` e `funil` e faixas de controle
  no `Grafico`, com amostra na vitrine e teste, em vez de gráfico próprio do módulo.
  Decisão (2026-12-04, do responsável): a recomendação.
- D10. Entrega em lotes. Recomendação: lote 1 com a página, o cabeçalho, os filtros, os alertas e
  as abas Visão geral, Carteira, Linha do tempo, Concentração, Emendas, Execução e
  Oportunidades; lote 2 com o Diagnóstico e os gráficos novos; lote 3 com o modo de
  apresentação. Decisão (2026-12-04, do responsável): a recomendação.
- D11. População e PIB. Recomendação: um item à parte, com a fonte do IBGE na coleta; até lá, sem
  per capita nem repasse/PIB. Decisão (2026-12-04, do responsável): a recomendação.

## Fora do escopo

- População e PIB (D11) e as indicações de emenda sem proposta.
- PDCA e Hoshin, se a D5 ficar em (a).
- Tema escuro no estilo do painel, se a D8 ficar em (a).
