# Transferegov: painéis (parte 5)

Status: implementado; D1 a D7 decididas em 2026-12-04 pela recomendação, por delegação do responsável; D8 a D12 decididas pelo responsável
Última verificação: 2026-12-04 (branch `transferegov`, sobre o commit `1ec98b5a8`)
Código principal: `cmj/transferegov/services/s_paineis.py`, `cmj/transferegov/services/s_telas.py`,
`cmj/transferegov/services/s_periodo.py`, `_templates/v8/v8/partials/transferegov/filtros.html`,
`cmj/transferegov/views/v_telas.py`, `cmj/v8/urls_raiz.py`,
`_templates/v8/v8/partials/transferegov/painel.html`,
`_frontend/v8/src/modules/transferegov/componentes/PainelDeTransferencias.vue`,
`_frontend/v8/src/modules/transferegov/ilhas/ExploradorDeTransferencias.vue`
Testes: `cmj/transferegov/tests/test_paineis.py`, `cmj/transferegov/tests/test_telas.py`,
`_frontend/v8/tests/transferegov/painel.spec.js`
Quando ler: Antes de mexer na visão de painéis do explorador, nos indicadores ou nos gráficos.

Esta é a mini-spec da parte 5 do `roteiro.md`: os **painéis** do explorador, a terceira visão, ao
lado da lista e da linha do tempo. Com os mesmos filtros e a mesma busca, ela mostra:
- os indicadores da seleção;
- a evolução anual;
- o repasse por módulo;
- os Paretos por órgão e por autor de emenda;
- a execução financeira por ano.

Os gráficos usam o componente `Grafico` do design system (`docs/specs/v8/componentes.md`,
V8-CMP-060 a 065), o primeiro do v8, sobre o ECharts (TGV-ROT-008).

As leituras interpretativas do painel que inspirou o app ficam de fora, como pede a TGV-ROT-010:
diagnóstico por palavra-chave, PDCA, carta de controle, hoshin, kaizen, Ishikawa e cinco porquês.
Os painéis só somam e contam o registro unificado.

Em 2026-12-04 o responsável delegou as decisões desta parte: cada uma foi tomada pela recomendação
e está registrada na seção Dúvidas.

## Escopo

- App que recebe o código: `cmj.transferegov`, com o serviço dos painéis em
  `services/s_paineis.py`.
- Pontos de entrada: a visão `painel` do explorador (`/transferencias-federais?visao=painel`) e
  o JSON do v8 dela (`/v8/transferegov/painel/`), as duas com o mesmo acesso da parte 3.
- Legado tocado: `cmj/v8/urls_raiz.py` (a rota nova do JSON) e o componente de gráficos do design
  system do v8.

### Painéis

| Painel | Conteúdo | Gráfico |
| --- | --- | --- |
| Indicadores | Taxa de aprovação, em execução, empenhado, desembolsado e prestação de contas atrasada; a quantidade e o repasse ficam nos totais do explorador, acima das visões (D13) | Nenhum: números com rótulo, numa linha |
| Evolução anual | Transferências por ano, por grupo de situação, e o repasse do ano | Barras empilhadas com linha no segundo eixo |
| Repasse por módulo | Soma do repasse de cada módulo | Rosca |
| Pareto por órgão | Repasse dos dez maiores órgãos e o resto, com o acumulado | Barras com linha do acumulado |
| Pareto por autor | Valor das emendas dos dez maiores autores (parlamentar, bancada ou comissão) e o resto, com o acumulado | Barras com linha do acumulado |
| Execução financeira por ano | Empenhado, desembolsado e executado declarado por ano | Barras agrupadas |

### Grupos de situação da evolução

| Grupo | Situações normalizadas |
| --- | --- |
| Em análise | cadastrada, em análise, em complementação |
| Aprovada | aprovada, aceita |
| Em execução | em execução, aguardando prestação de contas, em prestação de contas |
| Concluída | concluída |
| Rejeitada ou cancelada | rejeitada, cancelada, contas rejeitadas |
| Outra | outra |

## Regras

- TGV-PAI-001 [implementado] O explorador tem a visão `painel`, ao lado da lista e da linha do tempo,
  com os mesmos filtros, facetas, busca, totais e fonte (TGV-TEL-010 a 013) (D1). Evidência:
  `cmj/transferegov/services/s_telas.py::FiltrosDaConsulta`,
  `cmj/transferegov/services/s_telas.py::ServicoDasTelas.painel`,
  `_templates/v8/v8/transferegov/explorador.html:19`,
  `_frontend/v8/src/modules/transferegov/ilhas/ExploradorDeTransferencias.vue:189`.
- TGV-PAI-002 [implementado] Os números dos painéis saem do serviço, por agregação no banco sobre a
  seleção filtrada; o Vue só desenha (TGV-TEL-077). Evidência:
  `cmj/transferegov/services/s_paineis.py::PainelDasTransferencias.montar`,
  `_frontend/v8/src/modules/transferegov/componentes/PainelDeTransferencias.vue:51`.
- TGV-PAI-003 [implementado] Os painéis são os da tabela "Painéis" (D2). Os indicadores ficam numa
  linha a partir da largura média, cada cartão com a largura do conteúdo, o rótulo no canto
  superior esquerdo e o valor inteiro e centralizado; abaixo,
  dois por linha, e um no celular (D13). Os gráficos vão dois por linha, e o último, quando fica
  sozinho, ocupa a linha inteira (decisão do responsável, 2026-12-04). Evidência: `cmj/transferegov/services/s_paineis.py::PainelDasTransferencias.indicadores`,
  `_frontend/v8/src/modules/transferegov/componentes/PainelDeTransferencias.vue:11`,
  `cmj/transferegov/services/s_paineis.py::PainelDasTransferencias.evolucao`, `cmj/transferegov/services/s_paineis.py::PainelDasTransferencias.por_modulo`, `cmj/transferegov/services/s_paineis.py::PainelDasTransferencias.pareto_de_orgaos`, `cmj/transferegov/services/s_paineis.py::PainelDasTransferencias.execucao_por_ano`.
- TGV-PAI-004 [implementado] A taxa de aprovação é a parte das decididas que foi aprovada: as dos
  grupos aprovada, em execução e concluída, sobre essas mais as do grupo rejeitada ou cancelada.
  Ela é rotulada como calculada (TGV-TEL-071) (D7). Evidência:
  `cmj/transferegov/services/s_paineis.py::PainelDasTransferencias.taxa_de_aprovacao`.
- TGV-PAI-005 [implementado] A evolução anual agrupa as situações pela tabela "Grupos de situação da
  evolução", e a transferência sem ano fica de fora dela (D3). Evidência:
  `cmj/transferegov/services/s_paineis.py::GruposDeSituacao`,
  `cmj/transferegov/services/s_paineis.py::PainelDasTransferencias.evolucao`.
- TGV-PAI-006 [implementado] Os Paretos mostram os dez maiores e, quando há mais, um "Outros" com a
  soma do resto, e o percentual acumulado sobre o total. O de autor soma as emendas da seleção
  pela chave do autor (TGV-EME-040), seja parlamentar, bancada ou comissão, e tem esse nome (D4 e
  D8). Evidência: `cmj/transferegov/services/s_paineis.py::Pareto`,
  `cmj/transferegov/services/s_paineis.py::PainelDasTransferencias.pareto_de_parlamentares`.
- TGV-PAI-007 [implementado] A prestação de contas atrasada conta as transferências da seleção com
  esse prazo (TGV-INS-042). Evidência:
  `cmj/transferegov/services/s_paineis.py::PainelDasTransferencias.contas_atrasadas`.
- TGV-PAI-008 [implementado] Sem JavaScript, a visão traz os indicadores e uma tabela por gráfico,
  com os mesmos números (D5). Evidência: `_templates/v8/v8/partials/transferegov/painel.html:2`,
  `cmj/transferegov/services/s_paineis.py::PainelDasTransferencias.tabela`.
- TGV-PAI-009 [implementado] Os gráficos usam o componente `Grafico` do design system, com a paleta
  do tema e um só azul por gráfico (D6), e cada um tem título e rótulo acessível. Evidência:
  `_frontend/v8/src/modules/transferegov/componentes/PainelDeTransferencias.vue:51`,
  `cmj/transferegov/services/s_paineis.py::GruposDeSituacao`.

### Período

Pedido do responsável no teste em navegador (2026-12-04): um limitador de tempo no painel, como o
da linha do tempo (Tudo, 10 anos, 5 anos, 2 anos, Ano corrente e o deslizante de anos). Por decisão
dele (D9), o período é um filtro do explorador e vale nas três visões.

- TGV-PAI-010 [implementado] O explorador tem um período de anos (`de` e `ate`), filtro comum às três
  visões, como os outros filtros, que fica no endereço ao trocar de visão e aparece como ficha
  (D9). Evidência: `cmj/transferegov/services/s_telas.py::FiltrosDaConsulta`,
  `_frontend/v8/src/modules/transferegov/endereco.js:49`,
  `_frontend/v8/src/modules/transferegov/componentes/FiltrosDasTransferencias.vue:180`.
- TGV-PAI-011 [implementado] O período filtra a seleção pelo ano da transferência, o mesmo que agrupa
  a evolução e a execução: indicadores, totais, facetas, a lista, a linha do tempo e todos os
  gráficos acompanham. Com um período escolhido, a transferência sem ano fica de fora; o período
  que cobre o domínio inteiro vale como "Tudo" (D10). Evidência:
  `cmj/transferegov/services/s_telas.py::FacetasDaConsulta.filtrar`,
  `cmj/transferegov/services/s_periodo.py::DominioDoPeriodo.intervalo`.
- TGV-PAI-012 [implementado] O controle é o componente `IntervaloDeAnos` do design system, o mesmo da
  linha do tempo (`docs/specs/v8/componentes.md`, V8-CMP-053): atalhos Tudo, 10 anos, 5 anos,
  2 anos e Ano corrente, contados do ano de hoje, e um deslizante entre o menor e o maior ano do
  domínio. O endereço muda ao escolher um atalho ou ao soltar o deslizante (D11). Evidência:
  `_frontend/v8/src/modules/transferegov/componentes/FiltrosDasTransferencias.vue:47`,
  `_frontend/v8/src/modules/transferegov/componentes/FiltrosDasTransferencias.vue:270`.
- TGV-PAI-013 [implementado] O serviço devolve o período em vigor, o domínio (menor e maior ano da
  seleção sem o período, estendidos até o ano de hoje) e os atalhos com o intervalo de cada um,
  para o controle e os links se montarem sem calcular regra. Evidência:
  `cmj/transferegov/services/s_periodo.py::PeriodoDaConsulta`,
  `cmj/transferegov/services/s_periodo.py::PeriodoDaConsulta.ativo`,
  `cmj/transferegov/services/s_telas.py::ServicoDasTelas.comum`.
- TGV-PAI-014 [implementado] Sem JavaScript, os atalhos aparecem como links, e o formulário dos
  filtros leva o período em vigor (D12). Evidência:
  `_templates/v8/v8/partials/transferegov/filtros.html:36`,
  `_templates/v8/v8/partials/transferegov/filtros.html:4`.

## Requisitos de segurança

- TGV-PAI-060 [implementado] A rota do JSON fica só no conjunto da troca de portal
  (`cmj/v8/urls_raiz.py`) e exige a permissão de leitura, como as outras da parte 3 (TGV-TEL-001 e 002):
  anônimo e usuário comum não a alcançam. Item da varredura: 1. Evidência:
  `cmj/v8/urls_raiz.py::urlpatterns`, `cmj/transferegov/views/v_telas.py::PainelJsonView`.
- TGV-PAI-061 [implementado] Os painéis só agregam campos da transferência e das emendas, sem dado de
  pessoa. Itens da varredura: 2 e 5. Evidência:
  `cmj/transferegov/services/s_paineis.py::PainelDasTransferencias.montar`.
- TGV-PAI-062 [implementado] Os parâmetros da visão são os mesmos do explorador, de listas fechadas
  ou convertidos (TGV-TEL-012), e nomes e rótulos saem como texto. Item da varredura: 4.
  Evidência: `cmj/transferegov/services/s_telas.py::FiltrosDaConsulta`,
  `_templates/v8/v8/partials/transferegov/painel.html:10`.
- TGV-PAI-063 [implementado] O painel é montado num número fixo de consultas agregadas, qualquer que
  seja o tamanho da seleção, além da leitura dos campos do prazo para a contagem das atrasadas.
  Item da varredura: 7. Evidência:
  `cmj/transferegov/services/s_paineis.py::PainelDasTransferencias.montar`.
- TGV-PAI-064 [implementado] `de` e `ate` são anos inteiros entre 1900 e 2100; valor fora disso, ou
  `de` depois de `ate`, é ignorado, e o período não acrescenta mais que uma consulta agregada (o
  domínio). Itens da varredura: 4 e 7. Evidência:
  `cmj/transferegov/services/s_telas.py::FiltrosDaConsulta.periodo_do_get`,
  `cmj/transferegov/services/s_periodo.py::PeriodoDaConsulta.dominio`.

## Riscos de segurança

Nenhum risco encontrado nos itens 1 a 7 no legado alcançado (2026-12-04, por leitura do código),
nem na revisão do código escrito (2026-12-04): a rota nova segue o acesso das outras do explorador,
os agregados não levam campo de pessoa e os nomes saem escapados no HTML e como texto no gráfico.

## Dúvidas

- D1. Onde ficam os painéis. Opções: (a) uma visão do explorador, com os mesmos filtros; (b) uma
  página própria. Recomendação: (a): o filtro do explorador vira o recorte do painel sem nada
  novo para aprender. Decisão (2026-12-04, pela recomendação, por delegação do responsável): (a).
- D2. Quais painéis. Recomendação: os da tabela "Painéis", descritivos, deixando de fora as
  leituras interpretativas (TGV-ROT-010), o radar de modalidades e o funil, que repetem a
  evolução. Decisão (2026-12-04, pela recomendação, por delegação do responsável): a
  recomendação.
- D3. Situações na evolução. Opções: (a) seis grupos; (b) as treze situações. Recomendação: (a):
  treze séries empilhadas não se leem. Decisão (2026-12-04, pela recomendação, por delegação do
  responsável): (a).
- D4. Tamanho dos Paretos. Recomendação: dez maiores e "Outros", com o acumulado. Decisão
  (2026-12-04, pela recomendação, por delegação do responsável): a recomendação.
- D5. Sem JavaScript. Recomendação: tabelas com os mesmos números, que também servem de
  alternativa acessível aos gráficos (V8-CMP-063). Decisão (2026-12-04, pela recomendação, por
  delegação do responsável): a recomendação.
- D6. Paleta. Recomendação: a do tema, pelo componente (V8-CMP-062), com os grupos de situação em
  cores distintas e com sentido: aprovada em sucesso, em execução na primária, concluída na
  primária forte, rejeitada ou cancelada em perigo, em análise em informação e outra no texto
  suave. Aprovada e concluída não dividem a cor, para que as séries empilhadas se distingam.
  Decisão (2026-12-04, pela recomendação, por delegação do responsável): a recomendação.
  Revisão (2026-12-04, decisão do responsável no teste no navegador): o tema oficial tem quatro
  azuis (informação, realce, primária e primária forte), e no modo escuro dois deles coincidem;
  em análise, em execução, concluída e a linha do repasse não se distinguiam. Passa a valer um só
  azul por gráfico: em análise no texto suave, aprovada em aviso, em execução na primária,
  concluída em sucesso, rejeitada ou cancelada em perigo, outra na borda e a linha do repasse na
  cor do texto (`componentes.md`, D13).
- D7. Taxa de aprovação. Opções: (a) aprovadas sobre decididas; (b) aprovadas sobre todas.
  Recomendação: (a): as em análise ainda não foram decididas e puxariam a taxa para baixo.
  Decisão (2026-12-04, pela recomendação, por delegação do responsável): (a).
- D8. Autores coletivos no Pareto de emendas. No teste no navegador, o "Pareto das emendas por
  parlamentar" mostrou bancadas e comissões ao lado dos parlamentares. Opções: (a) renomear para
  "por autor", mantendo todos; (b) só as emendas individuais; (c) barras coloridas pelo tipo de
  emenda; (d) manter. Recomendação: (a): o valor das coletivas é real e sairia do total.
  Decisão (2026-12-04, do responsável): (a).
- D9. Onde vale o período. Opções: (a) só na visão painel, como a página só na lista; (b) em
  todas as visões, como um filtro da consulta (na linha do tempo, ao lado do zoom do Gantt).
  Recomendação: (a). Decisão (2026-12-04, do responsável): (b).
- D10. O que o período faz. Opções: (a) filtra a seleção pelo ano da transferência, e tudo
  acompanha; (b) só recorta os gráficos por ano. Recomendação: (a). Decisão (2026-12-04, do
  responsável): (a).
- D11. Como montar o controle. Opções: (a) extrair os atalhos e o deslizante da `LinhaDoTempo`
  para um componente do design system, usado pelos dois; (b) copiar os controles; (c) só os
  atalhos. Recomendação: (a). Decisão (2026-12-04, do responsável): (a).
- D12. Sem JavaScript. Opções: (a) os atalhos como links; (b) nada. Recomendação: (a). Decisão
  (2026-12-04, do responsável): (a).
- D13. Indicadores numa linha. Os sete não cabiam em sete colunas iguais com o dinheiro inteiro,
  e "Transferências" e "Repasse" repetiam os totais do explorador, logo acima. Opções: (a) tirar
  os repetidos e pôr os cinco restantes numa linha, com a largura do conteúdo; (b) manter os sete
  numa linha com a largura do conteúdo, com os rótulos longos quebrados em várias linhas;
  (c) manter os sete com o dinheiro abreviado. Recomendação: (a). Decisão (2026-12-04, do
  responsável): (a).

## Fora do escopo

- Leituras interpretativas do painel de origem (TGV-ROT-010).
- Mapa, radar e funil.
- Exportação dos painéis.
- Painéis na parte pública do portal (TGV-ROT-025).
