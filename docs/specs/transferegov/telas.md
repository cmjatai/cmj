# Transferegov: telas no v8

Status: implementado; regras acordadas pelo responsável em 2026-12-03, com as onze dúvidas decididas; acesso revisto em 2026-12-04 (D1)
Última verificação: 2026-12-04 (commit `ffccb59fa`)
Código principal: `cmj/transferegov/services/s_telas.py`, `cmj/transferegov/views/`,
`cmj/v8/urls_raiz.py`, `_templates/v8/v8/transferegov/`, `_templates/v8/v8/partials/transferegov/`,
`_frontend/v8/src/modules/transferegov/`
Testes: `cmj/transferegov/tests/`, `_frontend/v8/tests/transferegov/`
Quando ler: Antes de mexer no explorador no v8, no JSON dele ou na página das coletas.

Esta é a mini-spec da parte 3 do `roteiro.md`. As telas de exploração dos dados formam uma
aplicação Vue, o **explorador** (TGV-ROT-015). Ele junta, com o mesmo estado de filtros:

- a lista das transferências, com filtros, busca e totais;
- a linha do tempo, que é o Gantt de portfólio do painel que inspirou o app, agora com dados
  vivos;
- o dossiê de cada transferência, que abre por cima da lista ou numa página própria.

A primeira tela sai renderizada pelo Django, legível sem JavaScript. Dali em diante, o Vue pede
os dados a endpoints JSON próprios do v8. Filtros, ordenação, totais, prazo e linhas do Gantt
são calculados pelo mesmo serviço Python, que serve a página e o JSON: o Vue só desenha. A tela
de operador das coletas não é tela de exploração e fica como página Django.

O resto segue o precedente do `cms`. As rotas existem só no conjunto da troca de portal, e as
views e os templates ficam no app, sobre as bases do v8 (`docs/frontend/v8.md`;
`docs/specs/cms/roteiro.md`, CMS-ROT-010 e 011).

## Escopo

- App que recebe o código: `cmj.transferegov`.
  - Views em `views/v_*.py`: as páginas sobre `PaginaV8View` e o JSON sobre `JsonV8View`, os
    dois com `AcessoV8Mixin`, de `cmj/v8/views.py`.
  - O serviço das telas em `services/s_telas.py`: leitura dos filtros, consulta, facetas,
    ordenação, paginação, totais, prazo, linhas do Gantt, dossiê e frescor da fonte.
- Templates em `_templates/v8/v8/transferegov/` e parciais em
  `_templates/v8/v8/partials/transferegov/`.
- Frontend em `_frontend/v8/src/modules/transferegov/` (ilhas e componentes), com testes em
  `_frontend/v8/tests/transferegov/`.
- Legado tocado:
  - `cmj/v8/urls_raiz.py` (rotas das páginas e do JSON), o único módulo do v8 que pode
    importar o app;
  - `_frontend/v8/src/core/ilhas.js` (registro das ilhas).
- Partes anteriores que mudam:
  - a transferência ganha o campo de busca, que a transformação preenche, com a versão do
    normalizador subindo para 2 (D4);
  - a TGV-COL-100 continua valendo para o conjunto de rotas comum do portal, onde o app
    segue sem rota.
- Depois do deploy, por dado e não por código: o registro de trilha do app na tela
  administrativa das trilhas do `cms` (CMS-TRI-040).

## Regras

### Acesso e endereços

- TGV-TEL-001 [implementado] As rotas ficam só no conjunto da troca de portal (`cmj/v8/urls_raiz.py`),
  nestes endereços (D2):

  | Rota | Endereço |
  | --- | --- |
  | Página do explorador | `/transferencias-federais`, com a visão e os filtros no endereço |
  | Dossiê em página própria | `/transferencias-federais/<id>` |
  | JSON da lista | `/v8/transferegov/transferencias/` |
  | JSON da linha do tempo | `/v8/transferegov/linha-do-tempo/` |
  | JSON do dossiê | `/v8/transferegov/transferencias/<id>/` |
  | Página de operador | `/admin/transferegov/coletas` |

  Evidência: `cmj/v8/urls_raiz.py::urlpatterns`.
- TGV-TEL-002 [implementado] Toda rota de `/transferencias-federais` e do JSON delas (explorador,
  dossiê, linha do tempo, painel, programas abertos e sala de situação) exige, na própria view,
  a permissão de leitura da transferência (`transferegov.list_transferencia`), além do cookie da
  troca de portal, porque o cookie continua valendo depois do logout. Tem a permissão o
  superusuário, que tem todas, e o grupo "Testadores do V8" (`docs/specs/v8/portal.md`,
  V8-PORTAL-014), que recebe a leitura da transferência (`list_` e `detail_`) pelo
  `map_rules`; como são permissões comuns, também podem ser dadas a outro usuário ou grupo
  pelas telas de usuário. A página de operador das coletas continua só com o superusuário (D1).
  Evidência: `cmj/transferegov/views/v_telas.py::AcessoDoTransferegov`,
  `cmj/transferegov/views/v_telas.py::ColetasView`,
  `cmj/globalrules/map_rules.py::rules_v8_testadores`.
- TGV-TEL-003 [implementado] A leitura passa pelo serviço do model (`visiveis` e `pode`), com o
  usuário, que confere a permissão de leitura do model (`list_` ou `detail_`). A view não decide
  quem vê o quê. Evidência: `cmj/transferegov/services/s_telas.py::ServicoDasTelas.base`,
  `cmj/transferegov/services/s_telas.py::ServicoDasTelas.dossie`.
- TGV-TEL-004 [implementado] Abrir as telas ao público é decisão do responsável (TGV-ROT-025) e
  muda o `exige` das views e o serviço, numa parte própria; o cartão da capa do v8 acompanha
  (`docs/specs/cms/capa-solucoes.md`, CMS-CSO-040). Evidência:
  `cmj/transferegov/views/v_telas.py::AcessoDoTransferegov`.

### Explorador

- TGV-TEL-010 [implementado] A página do explorador aplica os filtros do endereço e o Django entrega,
  legíveis sem JavaScript:
  - os filtros;
  - os totais;
  - a fonte;
  - a primeira página da lista, em tabela.

  Os dados iniciais da aplicação vão em `json_script`, e a ilha `transferegov-explorador` monta
  a aplicação sobre esse conteúdo. Evidência: `cmj/transferegov/views/v_telas.py::ExploradorView`,
  `_templates/v8/v8/transferegov/explorador.html:15`.
- TGV-TEL-011 [implementado] Na aplicação, filtro, busca, ordenação, página e visão (lista ou linha do
  tempo) atualizam o endereço sem recarregar a página e pedem os dados ao JSON do v8, pelo cliente
  HTTP do v8. Abrir o mesmo endereço em outra aba dá a mesma tela (D10). Evidência: `_frontend/v8/src/modules/transferegov/ilhas/ExploradorDeTransferencias.vue:258`, `_frontend/v8/src/modules/transferegov/ilhas/ExploradorDeTransferencias.vue:287`, `cmj/transferegov/services/s_telas.py::FiltrosDaConsulta.do_get`.
- TGV-TEL-012 [implementado] Os filtros são: UF, município, módulo, tipo de recebedor, órgão,
  situação, ano, parlamentar e busca. O de parlamentar lê as emendas, pela chave normalizada do
  nome (`emendas.md`, TGV-EME-040). Os nomes dos parâmetros e dos valores vêm de listas
  fechadas, ou são convertidos para o tipo do campo; valor desconhecido é ignorado, sem erro.
  Evidência: `cmj/transferegov/services/s_telas.py::FiltrosDaConsulta.do_get`,
  `cmj/transferegov/services/s_telas.py::LeitorDeParametro`.
- TGV-TEL-013 [implementado] Cada filtro oferece as opções presentes no resultado dos outros filtros,
  com a quantidade de cada uma: são as facetas (D9). Evidência: `cmj/transferegov/services/s_telas.py::FacetasDaConsulta`, `cmj/transferegov/services/s_telas.py::FacetasDaConsulta.calcular`, `_frontend/v8/src/modules/transferegov/componentes/FiltrosDasTransferencias.vue:224`.
- TGV-TEL-014 [implementado] A ordenação vem de uma lista fechada de chaves (ano, número, repasse,
  situação, envio e fim da vigência), nos dois sentidos. O padrão é o envio mais recente
  primeiro. Evidência: `cmj/transferegov/services/s_telas.py::OrdemDaConsulta`,
  `cmj/transferegov/services/s_telas.py::OrdemDaConsulta.ordenar`.
- TGV-TEL-015 [implementado] A busca divide o texto em palavras sem acento e exige todas no campo de
  busca da transferência, que junta número, objeto, recebedor, órgão, programa, código do
  programa (`programas-abertos.md`, TGV-PAB-007), parlamentar e emenda. É a `BuscaTextual` do
  projeto, com o índice de trigramas dela (D4).
  Evidência: `cmj/transferegov/services/s_telas.py::FacetasDaConsulta.filtrar`,
  `cmj/transferegov/unificado/transformador.py::TransformadorDeCapturas.texto_de_busca`.
- TGV-TEL-016 [implementado] A lista vem em páginas de 50. Colunas: ano, número, módulo, recebedor,
  órgão ou parlamentar, objeto resumido, valor de repasse, situação, prazo, envio e fim da
  vigência. A transferência ausente da fonte aparece com a marca "ausente da fonte desde" (D8).
  Acima da lista vêm os totais do filtrado, em três caixas iguais, como os indicadores do painel,
  dividindo a largura (uma por linha no celular), com o rótulo no canto superior esquerdo e o
  valor centralizado:
  quantidade, soma do repasse e soma da contrapartida.
  Evidência: `cmj/transferegov/services/s_telas.py::ServicoDasTelas.lista`, `cmj/transferegov/services/s_telas.py::ServicoDasTelas.linha_da_lista`, `_frontend/v8/src/modules/transferegov/componentes/TabelaDeTransferencias.vue:3`.
- TGV-TEL-017 [implementado] Clicar numa linha, na lista ou na linha do tempo, abre o dossiê num
  painel lateral, com os dados do JSON do dossiê, e oferece o endereço da página própria dele.
  Evidência: `_frontend/v8/src/modules/transferegov/ilhas/ExploradorDeTransferencias.vue:305`, `_frontend/v8/src/modules/transferegov/componentes/PainelDoDossie.vue:82`.
- TGV-TEL-018 [implementado] A barra de filtros do explorador é uma grade de 12 colunas, pela
  largura da própria barra (decisão do responsável, 2026-12-04). Na barra larga, em três linhas:
  UF (1), município (2), módulo, tipo de recebedor e órgão (3 cada); situação e parlamentar
  (3 cada) e busca (6); ano (2) e período (10). A primeira coluna tem um mínimo, para a UF caber.
  Na barra média, as colunas dobram e a busca fica sozinha na linha; na estreita, cada campo ocupa
  a linha, menos UF e município, que dividem a primeira. Os campos enchem a coluna. Evidência:
  `_frontend/v8/src/modules/transferegov/componentes/FiltrosDasTransferencias.vue:18`,
  `_frontend/v8/src/modules/transferegov/componentes/FiltrosDasTransferencias.vue:147`.

### Linha do tempo

- TGV-TEL-020 [implementado] A linha do tempo tem uma linha por transferência filtrada:
  - agrupada por ano, com os três anos mais recentes abertos;
  - a barra vai da primeira data (envio, início da vigência ou celebração) ao fim da vigência,
    com o trecho de análise destacado;
  - marcos de envio, resultado, celebração e fim;
  - o fim projetado aparece tracejado e rotulado como estimado;
  - linha de hoje;
  - zoom (tudo, 10 anos, 5 anos, 2 anos e ano corrente) e intervalo de anos;
  - cor da barra pelo prazo.

  Evidência: `cmj/transferegov/services/s_telas.py::ServicoDasTelas.linha_do_gantt`, `_frontend/v8/src/componentes/LinhaDoTempo.vue:1`.
- TGV-TEL-021 [implementado] Acima do Gantt fica um painel com os maiores riscos de prazo, até 10:
  as vencidas primeiro (as mais recentes antes, D11), depois as a vencer (as mais próximas
  antes) e depois as análises paradas (as mais antigas antes). Vigência encerrada não é risco. O
  painel é uma tabela compacta do design system (prazo, número, recebedor e repasse à direita),
  e cada linha abre o dossiê (decisão do responsável, 2026-12-04).
  Evidência: `cmj/transferegov/services/s_telas.py::ServicoDasTelas.maiores_riscos`, `_frontend/v8/src/modules/transferegov/componentes/LinhaDoTempoDeTransferencias.vue:27`, `_frontend/v8/src/modules/transferegov/componentes/LinhaDoTempoDeTransferencias.vue:88`.
- TGV-TEL-022 [implementado] A linha do tempo traz até 1.000 linhas. Acima disso, o JSON devolve só a
  contagem, e a tela pede mais filtro (D6). Evidência: `cmj/transferegov/services/s_telas.py::ServicoDasTelas.dados_da_linha_do_tempo`, `_frontend/v8/src/modules/transferegov/componentes/LinhaDoTempoDeTransferencias.vue:4`.
- TGV-TEL-023 [implementado] O Gantt é um componente próprio, sem biblioteca, reaproveitado no dossiê
  com a linha de uma transferência só. Evidência: `_frontend/v8/src/modules/transferegov/componentes/DossieDaTransferencia.vue:248`.

### Prazo

- TGV-TEL-030 [implementado] O prazo é calculado pelo serviço, com os limiares do painel do
  especialista (D5):

  | Situação da transferência | Prazo |
  | --- | --- |
  | Rejeitada ou cancelada | encerrada |
  | Em análise | "em análise há N dias"; parada quando N passa de 180 |
  | Com fim de vigência passado há até um ano | vencida |
  | Com fim de vigência passado há mais de um ano | vigência encerrada (D11) |
  | Com fim de vigência em até 90 dias | a vencer |
  | Com fim de vigência mais longe | em dia |
  | Sem fim de vigência | sem prazo |

  Evidência: `cmj/transferegov/services/s_telas.py::ClassificadorDePrazo`,
  `cmj/transferegov/services/s_telas.py::ClassificadorDePrazo.classificar`.
- TGV-TEL-031 [implementado] O prazo usa as cores semânticas que os temas do v8 já têm (perigo,
  aviso, informação e sucesso), sem cor nova. Evidência: `cmj/transferegov/services/s_telas.py::TomDaSituacao`, `_frontend/v8/src/modules/transferegov/componentes/TabelaDeTransferencias.vue:15`.

### Dossiê

- TGV-TEL-040 [implementado] O dossiê mostra os campos da transferência com rótulos, a situação
  normalizada ao lado do texto da fonte, os valores, as datas, o tipo de recebedor e, quando for
  o caso, a ausência da fonte. Evidência: `cmj/transferegov/services/s_telas.py::CamposDoDossie`,
  `cmj/transferegov/services/s_telas.py::CamposDoDossie.campos`.
- TGV-TEL-041 [implementado] A linha do tempo do registro mostra o Gantt de uma linha e a lista dos
  eventos em ordem, com a origem de cada um (fonte ou estimada) e a vigência inconsistente
  marcada. Evidência: `cmj/transferegov/services/s_telas.py::ServicoDasTelas.dossie`, `_frontend/v8/src/modules/transferegov/componentes/DossieDaTransferencia.vue:269`.
- TGV-TEL-042 [implementado] O histórico lista as mudanças em ordem: o campo com rótulo, o valor
  anterior, o valor novo e a data. Evidência: `cmj/transferegov/services/s_telas.py::ServicoDasTelas.dossie`, `_frontend/v8/src/modules/transferegov/componentes/DossieDaTransferencia.vue:296`.
- TGV-TEL-043 [implementado] A página própria do dossiê sai renderizada pelo Django, legível sem
  JavaScript, e a ilha `transferegov-dossie` monta o mesmo componente do painel lateral, com os
  dados da própria página (D7). Evidência: `cmj/transferegov/views/v_telas.py::DossieView`, `_templates/v8/v8/transferegov/dossie.html:9`, `_frontend/v8/src/modules/transferegov/ilhas/PaginaDoDossie.vue:2`.
- TGV-TEL-044 [implementado] Transferência que não existe ou que o usuário não vê responde 404, na
  página e no JSON. Evidência: `cmj/transferegov/views/v_telas.py::DossieView`,
  `cmj/transferegov/views/v_telas.py::DossieJsonView`.

### JSON do v8

- TGV-TEL-050 [implementado] Os três endpoints são só de leitura e usam o mesmo serviço da página,
  com os mesmos parâmetros do endereço dela. A resposta da lista e a da linha do tempo trazem
  também as facetas, os totais e a fonte. Evidência: `cmj/transferegov/views/v_telas.py::ListaJsonView`, `cmj/transferegov/views/v_telas.py::LinhaDoTempoJsonView`, `cmj/transferegov/views/v_telas.py::DossieJsonView`.
- TGV-TEL-051 [implementado] Os endpoints só respondem GET, e o erro segue o formato de resposta do
  v8. Evidência: `cmj/transferegov/views/v_telas.py::AcessoDoTransferegov`.
- TGV-TEL-052 [implementado] Nenhum model do app fica público na API gerada (TGV-ROT-021): o JSON do
  v8 entrega só os campos que as telas mostram. Evidência:
  `cmj/transferegov/views/v_telas.py::JsonDoTransferegov`.

### Coletas

- TGV-TEL-060 [implementado] A página de operador, renderizada pelo Django com o layout de barra
  lateral, mostra:
  - a abrangência (municípios, ativos, unidades do TED e teto);
  - as últimas execuções, paginadas, com o resultado de cada unidade;
  - a data da fonte de cada módulo;
  - as situações sem mapa.

  É uma página própria, só de leitura (D3). Evidência: `cmj/transferegov/views/v_telas.py::ColetasView`, `cmj/transferegov/services/s_telas.py::PainelDasColetas`.
- TGV-TEL-061 [implementado] Nenhuma tela nem endpoint grava ou dispara coleta, task ou chamada à API
  do Transferegov: a operação continua pelo command. Evidência: `cmj/transferegov/views/v_telas.py::ColetasView`, `cmj/transferegov/services/s_telas.py::ServicoDasTelas`.

### Fonte e cálculo

- TGV-TEL-070 [implementado] O explorador e o dossiê mostram a fonte (dados abertos do Transferegov),
  a data da última carga de cada módulo e a data da última execução concluída (TGV-ROT-024). No
  explorador, a fonte fica no fim, depois das visões (decisão do responsável, 2026-12-04).
  Evidência: `cmj/transferegov/services/s_telas.py::FrescorDaFonte`,
  `_frontend/v8/src/modules/transferegov/componentes/FonteDosDados.vue:15`.
- TGV-TEL-071 [implementado] O que o portal calcula aparece rotulado como calculado ou estimado: a
  situação normalizada, o tipo de recebedor, o prazo e o fim projetado. Evidência: `cmj/transferegov/services/s_telas.py::CamposDoDossie`, `_templates/v8/v8/partials/transferegov/fonte.html:7`.

### Trilha

- TGV-TEL-075 [implementado] As views informam só os próprios níveis à trilha do v8:
  - o explorador não tem nível;
  - o dossiê tem o explorador como nível.

  A âncora vem do orquestrador de trilhas do `cms`. Sem registro, a trilha é o Início, os
  níveis e a tela. Evidência: `cmj/transferegov/views/v_telas.py::ExploradorView.get`,
  `cmj/transferegov/views/v_telas.py::DossieView.get`.

### Frontend

- TGV-TEL-076 [implementado] O código fica em `_frontend/v8/src/modules/transferegov/`, com:
  - componentes novos em `<script setup>`, com as seções na ordem do projeto;
  - os componentes base do design system (seleção, seleção com busca, paginação, abas, painel
    lateral, dica, deslizante);
  - CSS só com tokens, sem cor literal;
  - toda requisição pelo cliente HTTP do v8.

  Evidência: `_frontend/v8/src/modules/transferegov/ilhas/ExploradorDeTransferencias.vue:142`, `_frontend/v8/src/modules/transferegov/ilhas/ExploradorDeTransferencias.vue:143`.
- TGV-TEL-077 [implementado] O Vue não calcula regra: prazo, situação, totais e facetas chegam
  prontos do servidor. Evidência: `_frontend/v8/src/modules/transferegov/formatos.js:71`, `_frontend/v8/src/modules/transferegov/componentes/FiltrosDasTransferencias.vue:224`.
- TGV-TEL-078 [implementado] Os componentes têm testes no Vitest; as views, as páginas e o JSON têm
  testes no pytest. Evidência: `cmj/transferegov/tests/test_telas.py:1`, `_frontend/v8/tests/transferegov/explorador.spec.js:1`.
- TGV-TEL-079 [implementado] Os componentes que o explorador pede e o design system ainda não tem
  entram no próprio design system, no grupo "Dados" de `docs/specs/v8/componentes.md`, com
  amostra na vitrine e teste: `Tabela`, `Etiqueta`, `BarraDeFiltros` e `LinhaDoTempo` (o Gantt,
  sem domínio). O módulo do transferegov só os compõe. As telas seguem o design system oficial e
  os temas dele. Um tema "sala de situação", com o visual do painel do especialista, fica para
  depois, como tema nomeado opcional do v8 (decisão do responsável, 2026-12-03).
  Evidência: `_frontend/v8/src/modules/transferegov/componentes/FiltrosDasTransferencias.vue:105`, `_frontend/v8/src/componentes/Tabela.vue:1`.

## Desenho

### Parâmetros do endereço

A página do explorador e o JSON da lista e da linha do tempo entendem os mesmos parâmetros:

| Parâmetro | Valor |
| --- | --- |
| `visao` | `lista` (padrão), `linha-do-tempo` ou `painel` (`paineis.md`) |
| `uf`, `municipio`, `modulo`, `tipo`, `orgao`, `situacao`, `ano`, `parlamentar` | um valor de cada faceta; `municipio` é o código IBGE e `tipo` é o tipo de recebedor |
| `de`, `ate` | o período de anos, de 1900 a 2100 (`paineis.md`, TGV-PAI-010 e 064) |
| `recorte` | o recorte de um indicador ou alerta da sala, de lista fechada (`sala-de-situacao.md`, TGV-SAL-004) |
| `busca` | texto livre |
| `ordem` | uma chave da lista fechada, com `-` na frente para o sentido decrescente; padrão `-envio` |
| `pagina` | número a partir de 1 (só na lista) |

### Respostas do JSON

Valores em dinheiro vão como texto decimal (`"1234.50"`) e datas em ISO. Quem formata para a tela
é o Vue. Rótulo e tom de situação e de prazo vêm prontos do servidor.

- **Comum à lista e à linha do tempo:**
  - `filtros`: os valores aplicados;
  - `facetas`: para cada filtro, uma lista de `{valor, rotulo, quantidade}`;
  - `totais`: `{quantidade, repasse, contrapartida}`;
  - `fonte`: `{modulos: [{modulo, rotulo, data_da_fonte}], ultima_execucao}`;
  - `periodo`: `{de, ate, rotulo, min, max, hoje, atalhos: [{chave, rotulo, de, ate, ativo}]}`
    (`paineis.md`, TGV-PAI-013).
- **Lista:**
  - `ordem` e `ordens` (`[{valor, rotulo}]`);
  - `pagina` (`{numero, paginas, tamanho, total}`);
  - `linhas`, cada uma com `id`, `endereco`, `ano`, `numero`, `modulo`, `modulo_rotulo`,
    `recebedor`, `orgao_ou_parlamentar`, `objeto` (resumido), `repasse`, `situacao`
    (`{valor, rotulo, tom}`), `prazo` (`{nivel, rotulo, tom}`), `envio`, `fim_vigencia` e
    `ausente_desde`.
- **Linha do tempo:**
  - `hoje`, `teto`, `acima_do_teto`;
  - `riscos`: até 10, no formato das linhas da lista;
  - `linhas`, cada uma com `id`, `endereco`, `grupo` (o ano), `rotulo`, `subrotulo`, `inicio`,
    `fim`, `fim_estimado`, `analise_ate`, `marcos` (`[{tipo, data, rotulo}]`), `prazo`,
    `situacao` e `repasse`.

  Acima do teto, `linhas` e `riscos` vêm vazios.
- **Dossiê:**
  - `id`, `endereco`, `titulo`, `hoje`, `situacao`, `prazo`, `ausente_desde`;
  - `campos`: `[{chave, rotulo, valor, tipo, calculado}]`, em que `tipo` é `texto`, `moeda`,
    `data` ou `ano`;
  - `linha`: a linha do tempo da transferência, no formato acima;
  - `eventos`: `[{tipo, rotulo, inicio, fim, origem, inconsistente}]`;
  - `mudancas`: `[{campo, rotulo, antes, depois, em}]`;
  - `fonte`.

### Tons

O tom é o nome da cor semântica do tema (`sucesso`, `aviso`, `perigo`, `info` ou `neutra`):

| Valor | Tom |
| --- | --- |
| Situação aprovada, aceita ou em execução | `sucesso` |
| Situação em análise | `info` |
| Situação em complementação | `aviso` |
| Situação rejeitada | `perigo` |
| Situação cancelada, cadastrada ou outra | `neutra` |
| Prazo vencido | `perigo` |
| Prazo a vencer ou análise parada | `aviso` |
| Prazo em análise | `info` |
| Prazo em dia | `sucesso` |

As situações e os prazos da prestação de contas, que vieram com o instrumento, têm os tons de
`instrumento.md` (TGV-INS-041 e 042).
| Prazo encerrado, vigência encerrada ou sem prazo | `neutra` |

### Ilhas

| Ilha | Componente | Props |
| --- | --- | --- |
| `transferegov-explorador` | `modules/transferegov/ilhas/ExploradorDeTransferencias.vue` | `inicial` (a resposta da lista, ou da linha do tempo, conforme a visão), `visao` e `enderecos` (`{lista, linha_do_tempo, dossie}`, este com `{id}` no lugar do número) |
| `transferegov-dossie` | `modules/transferegov/ilhas/PaginaDoDossie.vue` | `dossie` (a resposta do dossiê) |

## Requisitos de segurança

- TGV-TEL-080 [implementado] Anônimo, conta sem vínculo e conta comum são recusados em todas as
  páginas e em todos os endpoints, como o v8 recusa (V8-PORTAL-010). Veem as telas quem tem a
  leitura da transferência (TGV-TEL-002), e a página das coletas, só o superusuário. Testes por
  perfil (anônimo, conta comum, grupo "Testadores do V8" e superusuário), com e sem o cookie.
  Item da varredura: 1. Evidência: `cmj/transferegov/views/v_telas.py::AcessoDoTransferegov`.
- TGV-TEL-081 [implementado] Nenhum valor do endereço vira nome de campo, SQL ou template
  (TGV-TEL-012 e 014). Item da varredura: 4. Evidência: `cmj/transferegov/services/s_telas.py::LeitorDeParametro`, `cmj/transferegov/services/s_telas.py::OrdemDaConsulta.ordenar`.
- TGV-TEL-082 [implementado] O texto da fonte é escapado: no template, sem `|safe`; no Vue, sem
  `v-html`. Os dados iniciais só chegam por `json_script` (V8-TPL-063 e V8-ARQ-062). Itens da
  varredura: 4 e 5. Evidência: `_templates/v8/v8/transferegov/explorador.html:15`, `_templates/v8/v8/partials/transferegov/lista.html:1`.
- TGV-TEL-083 [implementado] Nenhuma tela nem endpoint entrega dado de contato nem o conteúdo cru da
  captura (TGV-ROT-023). Item da varredura: 2. Evidência: `cmj/transferegov/services/s_telas.py::ServicoDasTelas.linha_da_lista`, `cmj/transferegov/services/s_telas.py::CamposDoDossie`.
- TGV-TEL-084 [implementado] O custo é limitado:
  - lista em páginas de 50 e linha do tempo com teto de linhas;
  - número de consultas por resposta que não cresce com o número de linhas;
  - nenhuma resposta dispara coleta, task ou chamada externa (V8-ARQ-069).

  Item da varredura: 7. Evidência: `cmj/transferegov/services/s_telas.py::ServicoDasTelas`.
- TGV-TEL-085 [implementado] As respostas são privadas (`Cache-Control: private`), e nenhum trecho
  vai para cache compartilhado. Item da varredura: 5. Evidência:
  `cmj/transferegov/views/v_telas.py::JsonDoTransferegov.responder`.

## Riscos de segurança

Nenhum risco encontrado nos itens 1 a 7 no legado alcançado (2026-12-03, por leitura do código
e da síntese das convenções do v8). Os toques no legado são as rotas no `urls_raiz` e o registro
das ilhas.

## Dúvidas

- D1. Acesso nesta parte (TGV-TEL-002). Opções: (a) só superusuário, na view e no serviço, até
  o responsável decidir abrir; (b) um grupo novo de leitura. Recomendação: (a). Decisão (2026-12-03):
  (a). Revista em 2026-12-04, a pedido do responsável ("basta que esteja no grupo Testadores do
  V8"): o acesso passa a ser a permissão de leitura da transferência, dada ao grupo pelo
  `map_rules`, em vez de reusar a permissão de ligar o v8 ou conferir o nome do grupo; e a
  página das coletas, que é a operação da coleta e fica fora de `/transferencias-federais`,
  segue só com o superusuário. Decisão (2026-12-04, do responsável): as duas na recomendação.
- D2. Endereços (TGV-TEL-001). Opções:
  - (a) os da tabela;
  - (b) dentro da seção de Transparência do portal;
  - (c) `/transferegov/...` nas páginas.

  Recomendação: (a). Contra (b): a Transparência já tem "Convênios e transferências recebidas",
  que são da própria Câmara (item do PNTP), e misturar as do município com as da Câmara
  confunde. Contra (c): o nome do sistema federal não diz nada a quem lê. O JSON fica sob
  `/v8/`, como tudo o que o frontend do v8 chama. Decisão (2026-12-03): (a).
- D3. Tela de operador (TGV-TEL-060). Opções: (a) página Django própria, só de leitura; (b) o
  CRUD gerado, que exige grupo, permissão e layout em YAML. Recomendação: (a). Decisão (2026-12-03):
  (a).
- D4. Busca textual (TGV-TEL-015). Opções: (a) campo de busca na transferência, preenchido pela
  transformação, com o índice de trigramas da `BuscaTextual`; a versão do normalizador sobe para
  2; (b) busca em vários campos, sem índice. Recomendação: (a). Decisão (2026-12-03): (a).
- D5. Limiares do prazo (TGV-TEL-030). Opções: (a) os do painel (90 dias e 180 dias), como
  constantes no serviço; (b) configuráveis nas settings. Recomendação: (a). Decisão (2026-12-03): (a).
- D6. Teto da linha do tempo (TGV-TEL-022). Opções: (a) 1.000 linhas, e acima disso a tela pede
  filtro; (b) sem teto. Recomendação: (a). Decisão (2026-12-03): (a).
- D7. Dossiê (TGV-TEL-017 e 043). Opções: (a) painel lateral no explorador e também uma página
  própria, renderizada pelo Django, que serve de link direto para cada transferência; (b) só o
  painel lateral. Recomendação: (a): cada transferência fica com um endereço que se pode
  compartilhar e que a busca encontra quando abrir ao público. Decisão (2026-12-03): (a).
- D8. Ausentes na lista (TGV-TEL-016). Opções: (a) aparecem, com a marca; (b) somem por padrão,
  com um filtro para mostrar. Recomendação: (a). Decisão (2026-12-03): (a).
- D9. Facetas (TGV-TEL-013). Opções: (a) cada filtro mostra as opções presentes no resultado dos
  outros filtros, com a quantidade, numa consulta agrupada por filtro, em número fixo por
  resposta; (b) opções fixas, tiradas da base inteira. Recomendação: (a), que é o ganho em
  filtros que motivou a aplicação Vue. Decisão (2026-12-03): (a).
- D10. Estado no endereço (TGV-TEL-011). Opções: (a) visão e filtros no endereço, que o servidor
  também entende, e cada combinação vira link; (b) estado só na memória da aplicação.
  Recomendação: (a). Decisão (2026-12-03): (a).

- D11. Vigência terminada há muito tempo (TGV-TEL-020, 021 e 030). Com os dados reais de Jataí, a
  regra do painel do especialista, em que toda vigência terminada é "vencida", enche os maiores
  riscos de convênios de 2008 e 2009, vencidos há mais de 6.000 dias. Opções: (a) "vencida" só
  até um ano depois do fim da vigência, e depois "vigência encerrada", em tom neutro e fora dos
  riscos, com as vencidas mais recentes primeiro; (b) manter como o painel; (c) só inverter a
  ordem. Recomendação: (a). O risco real de um convênio encerrado é a prestação de contas, que
  chega com o lote do instrumento, na parte 4. Decisão (2026-12-03): (a).

## Fora do escopo

- Painéis, indicadores e gráficos (parte 5, com o componente de ECharts), que entram no
  explorador como mais uma visão.
- Abertura ao público e entrada nos menus do portal (TGV-ROT-025).
- Justificativa, parecer, instrumento, metas e etapas no dossiê (lotes da parte 4).
- Exportação da lista em planilha ou PDF.
