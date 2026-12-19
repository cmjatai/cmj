# Transferegov: coleta

Status: implementado; regras acordadas pelo responsável em 2026-12-03, com as seis dúvidas decididas
Última verificação: 2026-12-03 (commit `5be60b71f`)
Código principal: `cmj/transferegov/`, `cmj/settings/transferegov.py`, `cmj/celery.py`,
`conftest.py`
Testes: `cmj/transferegov/tests/`
Quando ler: Antes de criar ou mexer em `cmj/transferegov`, na coleta, no catálogo das fontes, nos
tetos ou no teste de contrato.

Esta é a mini-spec da parte 1 do `roteiro.md`. Ela entrega o mecanismo genérico de coleta, com que
o app vai trazer todo o Transferegov, e o usa nas fontes principais dos cinco módulos.

- **Catálogo:** cada fonte é declarada com os filtros, a chave, o jeito de chegar a um município e
  a conferência do registro.
- **Abrangência:** os municípios monitorados, num registro do banco ligado ao cadastro de municípios
  do portal.
- **Ponto de controle:** nada é baixado sem um plano dentro dos tetos das settings.
- **Réplica:** fiel e versionada, aplicada por município e módulo.
- **Operação:** task periódica, registro de cada execução e um command.

Não há tela, rota HTTP nem rota na API gerada. O registro unificado, que as telas vão ler, é a
parte 2.

## Escopo

- App que recebe o código: `cmj.transferegov`, novo. Pacotes por papel: `coleta/` (configuração,
  cliente, catálogo, alcance, plano, aplicação, trava e diário), `models/`, `services/`, `tasks/`,
  `management/commands/`, `openapi/` (as cópias versionadas) e `tests/`, com as respostas gravadas.
- Pontos de entrada planejados: o command `transferegov_coletar` e a task periódica
  `task_transferegov_coletar`.
- Legado tocado:
  - `cmj/settings/apps.py` (`CMJ_APPS`) e `cmj/settings/project.py`, que agrega o arquivo de
    settings do app, como faz com o do `cms`;
  - `cmj/celery.py` (agenda);
  - `conftest.py` e `pyproject.toml` (marcador e exceção do teste de contrato);
  - `docs/backend/convencoes.md` e `CLAUDE.md` (a fila `cq_base` passa a atender também o app;
    lista de specs).
- Legado só lido: o cadastro de municípios (`cmj.core.models.Municipio`, cujo `id` é o código
  IBGE).
- Fonte: a da seção "Fonte" do `roteiro.md`. Sondagem de 2026-12-03, por chamadas de leitura à API
  e pelo OpenAPI de cada módulo.

## Conceitos

| Conceito | O que é |
| --- | --- |
| Fonte | Um endpoint de um módulo, como `discricionarias/propostas` |
| Fonte principal | A que dá o registro principal do módulo para um município (tabela abaixo) |
| Abrangência | Os municípios monitorados ativos |
| Unidade de coleta | Um módulo de um município: é lida inteira e aplicada inteira |
| Consulta | Uma fonte com os filtros que chegam a um município |
| Sonda | A chamada de uma consulta com uma página de um registro, que só serve para saber o total |
| Plano | As consultas de uma etapa, com o total e as páginas de cada uma |
| Orçamento | O teto de chamadas de uma execução, contando as sondas |
| Captura | A cópia local de um registro de uma fonte, com o conteúdo atual dele |
| Versão | Cada conteúdo distinto que uma captura já teve |
| Execução | Uma rodada da coleta, com o resultado de cada unidade |
| Data da fonte | O valor de `/data-atualizacao` do módulo, que diz quando a fonte foi carregada |

### Fontes principais

Como cada fonte chega a um município e como o registro é conferido (sondagem de 2026-12-03):

| Módulo | Fonte | Consulta | Conferência do registro | Chave |
| --- | --- | --- | --- | --- |
| Discricionárias | `propostas` e `propostas-canceladas` | `cod_munic_ibge` igual ao código IBGE | `cod_munic_ibge` igual ao código (vem como texto numa fonte e como número na outra) | `id_proposta` |
| Parcerias | `proposta` | `cd_ibge_recebedor` igual ao código | `cd_ibge_recebedor` igual ao código | `id_proposta` |
| Fundo a fundo | `planos-acao` | `nome_municipio_ente_recebedor_plano_acao` com o nome; o filtro pelo código responde 500 na origem | `codigo_ibge_municipio_ente_recebedor_plano_acao` igual ao código: o nome "Mineiros" também traz Mineiros do Tietê (SP) | `id_plano_acao` |
| Especiais | `beneficiarios-especiais` | `uf_beneficiario` e `nome_beneficiario` | UF igual e nome igual a "MUNICIPIO DE" seguido do nome do município, sem acento | `id_beneficiario` |
| Especiais | `planos-acao-especiais`, depois da anterior | `id_beneficiario` de cada beneficiário conferido | `id_beneficiario` entre os conferidos | `id_plano_acao` |
| TED | `planos-acao` | `sigla_unidade_descentralizada`, uma consulta por unidade do município | sigla igual à da unidade: o filtro "UFJ" também traz a UFJF (Juiz de Fora), em 21 de 25 planos | `id_plano_acao` |

Em 2026-12-03, nas fontes principais:

| Município | Propostas | Canceladas | Parcerias | Fundo a fundo pelo nome |
| --- | --- | --- | --- | --- |
| Jataí (5211909) | 263 | 6 | 10 | 5 |
| Rio Verde (5218805) | 421 | 18 | 38 | 28 |
| Mineiros (5213103) | 333 | 22 | 13 | 10, com Mineiros do Tietê |

Goiás inteiro tem 56.234 propostas, e o país, 1.162.662.

## Regras

### App e configuração

- TGV-COL-001 [implementado] O app `cmj.transferegov` existe, com rótulo `transferegov`, e está em
  `CMJ_APPS`. O código fica em classes com padrão de projeto declarado, sem funções soltas nos
  módulos. Evidência: `cmj/transferegov/apps.py::AppConfig`, `cmj/settings/apps.py::CMJ_APPS`.
- TGV-COL-002 [implementado] A configuração vem de settings próprias do app, lidas por uma peça só.
  Valor ausente ou inválido vale o padrão:

  | Setting | O que é | Padrão |
  | --- | --- | --- |
  | `TRANSFEREGOV_URL_BASE` | Endereço base da API | o host oficial |
  | `TRANSFEREGOV_ABRANGENCIA_INICIAL` | Abrangência inicial (TGV-COL-017) | `5211909:UFJ` |
  | `TRANSFEREGOV_TETO_MUNICIPIOS` | Teto de municípios | 3 |
  | `TRANSFEREGOV_TETO_REGISTROS_POR_CONSULTA` | Teto de registros por consulta | 2.000 |
  | `TRANSFEREGOV_TETO_CHAMADAS` | Teto de chamadas por execução | 500 (era 300 até 2026-12-04) |
  | `TRANSFEREGOV_COLETA_INTERVALO` | Intervalo da agenda, em segundos | 3.600 |

  Evidência: `cmj/transferegov/coleta/configuracao.py::ConfiguracaoDaColeta`,
  `cmj/settings/transferegov.py::TRANSFEREGOV_URL_BASE`.
- TGV-COL-003 [implementado] Um teste de arquitetura reprova função definida no nível do módulo em
  `cmj/transferegov`, fora das tasks do Celery, dos testes e das migrations, e reprova o uso de
  marcação de texto como HTML seguro no app. Evidência: `cmj/transferegov/tests/test_arquitetura.py::test_nenhuma_funcao_no_nivel_do_modulo_fora_das_tasks`, `cmj/transferegov/tests/test_arquitetura.py::test_nenhuma_classe_montada_dentro_de_funcao`, `cmj/transferegov/tests/test_arquitetura.py::test_nenhum_texto_marcado_como_html_seguro`.

### Registros

- TGV-COL-005 [implementado] A parte cria cinco registros: o município monitorado, a execução, o
  resultado de cada unidade na execução, a captura e a versão da captura. Evidência: `cmj/transferegov/models/m_abrangencia.py::MunicipioMonitorado`, `cmj/transferegov/models/m_coleta.py::ExecucaoDaColeta`, `cmj/transferegov/models/m_coleta.py::ResultadoDaColeta`, `cmj/transferegov/models/m_coleta.py::Captura`, `cmj/transferegov/models/m_coleta.py::VersaoDaCaptura`.
- TGV-COL-006 [implementado] Nenhum dos cinco aceita gravação por usuário. O serviço de cada um, pelo
  contrato do serviço do model, recusa criar, alterar e excluir. Lê quem tem a permissão de
  leitura do model (o superusuário tem todas; `docs/specs/transferegov/telas.md`, TGV-TEL-002). Só a coleta grava as execuções, os resultados, as capturas e as versões, e só o serviço da
  abrangência grava o município monitorado. Evidência: `cmj/transferegov/services/s_registros.py::ServicoDeRegistroDoTransferegov`, `cmj/transferegov/services/s_abrangencia.py::ServicoDeAbrangencia.monitorar`.

### Cliente da API

- TGV-COL-010 [implementado] Um cliente só fala com a API. Ele faz só GET, só por HTTPS, só para o
  host configurado, com tempo limite de conexão e de leitura. Não segue redirecionamento, e a
  resposta tem de ser um objeto JSON. Evidência: `cmj/transferegov/coleta/cliente.py::ClienteTransferegov.obter`, `cmj/transferegov/coleta/cliente.py::ClienteTransferegov.json`.
- TGV-COL-011 [implementado] Erro de conexão, tempo esgotado e resposta 5xx são tentados até três vezes
  no total, com espera crescente entre as tentativas. Resposta 4xx não é tentada de novo.
  Evidência: `cmj/transferegov/coleta/cliente.py::ClienteTransferegov.obter`.
- TGV-COL-012 [implementado] As páginas são lidas com `tamanho_da_pagina=200`, o máximo da API. O
  envelope tem de trazer `data` (lista), `total_pages`, `total_items`, `page_number` e
  `page_size`; fora disso, a unidade falha. Evidência:
  `cmj/transferegov/coleta/cliente.py::EnvelopeDaPagina`,
  `cmj/transferegov/coleta/cliente.py::ClienteTransferegov.pagina`.
- TGV-COL-013 [implementado] O cliente faz uma pausa mínima entre as chamadas e recusa a resposta acima
  de um tamanho máximo. Evidência: `cmj/transferegov/coleta/cliente.py::ClienteTransferegov.obter`,
  `cmj/transferegov/coleta/cliente.py::ClienteTransferegov.json`.
- TGV-COL-014 [implementado] O cliente se identifica por um `User-Agent` fixo, sem e-mail nem dado de
  pessoa. Evidência: `cmj/transferegov/coleta/cliente.py::ClienteTransferegov`,
  `cmj/transferegov/coleta/cliente.py::ClienteTransferegov.obter`.

### Abrangência

- TGV-COL-015 [implementado] A abrangência é o conjunto dos municípios monitorados ativos. Cada um
  aponta para um município do cadastro do portal, cujo `id` é o código IBGE, e guarda as siglas
  das unidades do TED com sede nele. Evidência: `cmj/transferegov/models/m_abrangencia.py::MunicipioMonitorado`, `cmj/transferegov/services/s_abrangencia.py::ServicoDeAbrangencia.ativos`.
- TGV-COL-016 [implementado] Monitorar um município exige que ele exista no cadastro, com uma das 27
  UFs, e que os ativos continuem dentro do teto de municípios. Fora disso, o pedido é recusado.
  Deixar de monitorar desativa o registro sem apagá-lo, e as capturas do município ficam.
  Evidência: `cmj/transferegov/services/s_abrangencia.py::ServicoDeAbrangencia.monitorar`, `cmj/transferegov/services/s_abrangencia.py::ServicoDeAbrangencia.deixar_de_monitorar`.
- TGV-COL-017 [implementado] A abrangência só muda pelo command. Enquanto não há nenhum município
  monitorado, nem inativo, a primeira execução grava a abrangência inicial das settings, cujo
  formato é `código[:sigla,sigla][;código...]`. O padrão é Jataí, com a UFJ. Entrada inválida é
  ignorada. Evidência: `cmj/transferegov/services/s_abrangencia.py::ServicoDeAbrangencia.semear_se_vazia`, `cmj/transferegov/coleta/configuracao.py::EntradaDaAbrangencia.ler`, `cmj/transferegov/services/s_coleta.py::ServicoDeColeta.conduzir`.
- TGV-COL-018 [implementado] Se os municípios ativos passam do teto (porque o teto baixou), a execução
  não coleta nada e registra o resultado "abrangência acima do teto". Evidência:
  `cmj/transferegov/services/s_coleta.py::ServicoDeColeta.conduzir`.

### Catálogo

- TGV-COL-020 [implementado] Um catálogo declara cada fonte usada: módulo, caminho, filtros
  permitidos, campo da chave, campos descartados, fonte-pai e a estratégia que monta as consultas
  de um município e confere o registro. As fontes de um módulo são lidas na ordem do catálogo,
  com a fonte-pai antes. Evidência: `cmj/transferegov/coleta/catalogo.py::Fonte`,
  `cmj/transferegov/coleta/catalogo.py::CatalogoDeFontes`.
- TGV-COL-021 [implementado] O OpenAPI de cada módulo fica versionado no app. Um teste reprova o
  catálogo que use filtro, chave ou campo descartado que não exista na cópia versionada.
  Evidência: `cmj/transferegov/coleta/contrato.py::ContratoOpenApi.divergencias`.
- TGV-COL-022 [implementado] O cliente recusa, antes de chamar, o filtro que o catálogo não permite
  para a fonte. A API ignora filtro desconhecido sem erro: em 2026-12-03, `/propostas` com um
  filtro de nome errado devolveu as 1.162.662 propostas do país. Evidência: `cmj/transferegov/coleta/catalogo.py::Fonte.nao_permitidos`, `cmj/transferegov/coleta/cliente.py::ClienteTransferegov.pagina`.
- TGV-COL-023 [implementado] Se o total de uma consulta passa do teto de registros por consulta, a
  unidade não é baixada nem aplicada, e o resultado dela é "teto excedido". Evidência:
  `cmj/transferegov/coleta/unidade.py::ColetaDaUnidade.ler`.
- TGV-COL-024 [implementado] A opção `--conferir-openapi` do command baixa o OpenAPI publicado de cada
  módulo e relata as fontes do catálogo cujo filtro, chave ou campo descartado sumiu ou não está
  na cópia versionada. A task não faz essa comparação. Evidência: `cmj/transferegov/coleta/contrato.py::ConferenciaDoOpenApi`, `cmj/transferegov/management/commands/transferegov_coletar.py::Command.acao_conferir_openapi`.

### Plano e orçamento

- TGV-COL-025 [implementado] Nada é baixado sem plano. Antes de ler as páginas de uma fonte numa
  unidade, a coleta sonda cada consulta (uma página de um registro), para saber o total e as
  páginas de que vai precisar. Evidência:
  `cmj/transferegov/coleta/plano.py::PlanoDaConsulta.sondar`,
  `cmj/transferegov/coleta/unidade.py::ColetaDaUnidade.ler`.
- TGV-COL-026 [implementado] O orçamento é o teto de chamadas da execução, contadas as sondas e as
  novas tentativas. Antes de baixar as páginas de uma fonte, se o que já foi gasto mais o
  previsto passa do orçamento, a execução para ali. A unidade em curso e as que faltavam ficam
  com "orçamento excedido", e a execução também. O cliente também recusa a chamada que passaria
  do teto. Evidência: `cmj/transferegov/coleta/unidade.py::ColetaDaUnidade.ler`, `cmj/transferegov/coleta/cliente.py::ClienteTransferegov.obter`, `cmj/transferegov/services/s_coleta.py::ServicoDeColeta.conduzir`.
- TGV-COL-027 [implementado] A fonte que depende de outra (os planos das especiais, do beneficiário) é
  planejada depois que a fonte-pai da mesma unidade foi lida e conferida. Evidência: `cmj/transferegov/coleta/alcance.py::AlcancePorPai`, `cmj/transferegov/coleta/unidade.py::ColetaDaUnidade.ler`.
- TGV-COL-028 [implementado] A opção `--planejar` do command sonda as consultas das fontes sem pai e
  mostra o plano de cada unidade: as consultas, os totais e as chamadas previstas. Ela não baixa
  páginas, não grava nada e respeita o orçamento. Evidência:
  `cmj/transferegov/services/s_coleta.py::ServicoDeColeta.planejar`.

### O que é coletado

- TGV-COL-030 [implementado] Cada execução lê as fontes principais da tabela acima para cada município
  da abrangência. Evidência: `cmj/transferegov/coleta/catalogo.py::CatalogoDeFontes.padrao`,
  `cmj/transferegov/services/s_coleta.py::ServicoDeColeta.conduzir`.
- TGV-COL-031 [implementado] Todo registro é conferido contra o município da consulta, pela coluna de
  conferência da tabela. O que não confere é descartado e contado na execução. Evidência: `cmj/transferegov/coleta/unidade.py::ColetaDaUnidade.ler`, `cmj/transferegov/coleta/alcance.py::AlcancePorNomeConferidoPeloIbge.confere`, `cmj/transferegov/coleta/alcance.py::AlcancePorUnidades.confere`.
- TGV-COL-032 [implementado] Cada fonte tem capturas próprias: a mesma chave em duas fontes, como uma
  proposta em `propostas` e em `propostas-canceladas`, são duas capturas. Juntá-las é da parte 2.
  Evidência: `cmj/transferegov/models/m_coleta.py::Captura.Meta`.
- TGV-COL-033 [implementado] Os campos descartados saem do conteúdo antes do cálculo do hash e antes de
  qualquer gravação: o e-mail, o telefone e o fax do proponente nas duas fontes das
  discricionárias, e o e-mail da Câmara nos planos das especiais. Evidência: `cmj/transferegov/coleta/catalogo.py::CatalogoDeFontes`, `cmj/transferegov/coleta/conteudo.py::ConteudoDaFonte.__init__`.

### Captura e versões

- TGV-COL-040 [implementado] A captura é única por fonte e chave, garantido pelo banco. Ela guarda:
  - o município da consulta que a trouxe e o conteúdo atual, com o hash dele;
  - quando foi vista pela primeira e pela última vez, e a execução que a viu por último;
  - quando for o caso, desde quando está ausente da fonte.

  Evidência: `cmj/transferegov/models/m_coleta.py::Captura`,
  `cmj/transferegov/coleta/aplicador.py::AplicadorDeCapturas.aplicar`.
- TGV-COL-041 [implementado] Cada conteúdo distinto de uma captura vira uma versão, gravada só quando o
  hash muda. A primeira versão nasce com a captura, e a coleta nunca altera nem apaga uma versão.
  Evidência: `cmj/transferegov/coleta/aplicador.py::AplicadorDeCapturas.aplicar`.
- TGV-COL-042 [implementado] O hash é o SHA-256 do conteúdo sem os campos descartados, em JSON com as
  chaves em ordem: mudança só em campo descartado não cria versão. Evidência:
  `cmj/transferegov/coleta/conteudo.py::ConteudoDaFonte.hash`.
- TGV-COL-043 [implementado] A captura que volta a aparecer na fonte perde a marca de ausente; se o
  conteúdo mudou, ganha versão. Evidência:
  `cmj/transferegov/coleta/aplicador.py::AplicadorDeCapturas.aplicar`.
- TGV-COL-044 [implementado] Quando a consulta de um município traz uma chave que já tem captura de
  outro município, a captura não muda, e a execução conta o registro como repetido.
  Evidência: `cmj/transferegov/coleta/aplicador.py::AplicadorDeCapturas.aplicar`.

### Aplicação e ausência

- TGV-COL-050 [implementado] A unidade lê todas as fontes do módulo antes de gravar, e grava tudo numa
  transação: ou a unidade é aplicada inteira, ou nada dela é gravado. Evidência:
  `cmj/transferegov/coleta/unidade.py::ColetaDaUnidade.executar`.
- TGV-COL-051 [implementado] A falha de uma unidade não impede as outras, e a execução registra o
  resultado de cada uma. Evidência: `cmj/transferegov/coleta/unidade.py::ColetaDaUnidade.executar`.
- TGV-COL-052 [implementado] A captura da unidade que não veio na leitura completa da fonte é marcada
  como ausente, nunca apagada. Evidência:
  `cmj/transferegov/coleta/aplicador.py::AplicadorDeCapturas.aplicar`.
- TGV-COL-053 [implementado] A marcação de ausência tem duas travas:
  - leitura vazia de uma fonte que tem capturas presentes nunca marca ausência;
  - quando as ausências de uma fonte passam do maior entre 5% das capturas presentes e 10
    registros, nenhuma é marcada, o resto é aplicado, e a unidade fica com "ausência retida".

  A marcação acima do limite só acontece pelo command, com `--ausencias-acima-do-limite`.
  Evidência: `cmj/transferegov/coleta/aplicador.py::LimiteDeAusencia`, `cmj/transferegov/coleta/aplicador.py::AplicadorDeCapturas.ausentes`.
- TGV-COL-054 [implementado] A coleta grava em lote e por atualização de queryset, sem os sinais
  globais (auditoria, rede social e aviso de sincronização) e sem índice de busca.
  Evidência: `cmj/transferegov/coleta/aplicador.py::AplicadorDeCapturas.aplicar`,
  `cmj/transferegov/coleta/diario.py::DiarioDaExecucao.abrir`.

### Execução

- TGV-COL-060 [implementado] Toda execução que consegue a trava deixa registro: quem a pediu (task ou
  command), início, fim, resultado, chamadas feitas e mensagem. Para cada unidade, o resultado
  guarda:
  - o módulo, o município e a data da fonte;
  - as consultas, as páginas e as chamadas;
  - os registros lidos, novos, alterados, ausentes, descartados pela conferência e repetidos;
  - a mensagem de falha.

  Evidência: `cmj/transferegov/coleta/diario.py::DiarioDaExecucao.registrar`,
  `cmj/transferegov/models/m_coleta.py::ResultadoDaColeta`.
- TGV-COL-061 [implementado] O resultado de uma unidade é um destes: coletada, sem carga nova na fonte,
  falhou, teto excedido, ausência retida ou orçamento excedido. O da execução é um destes:
  concluída, concluída com falhas (alguma unidade falhou ou passou do teto), orçamento excedido
  ou abrangência acima do teto. Evidência: `cmj/transferegov/models/m_coleta.py::ResultadoDaColeta`,
  `cmj/transferegov/services/s_coleta.py::SituacaoDaExecucao`.
- TGV-COL-062 [implementado] Antes das unidades de um módulo, a execução lê a data da fonte. A unidade
  cuja última aplicação (coletada ou ausência retida) tem a mesma data fica "sem carga nova na
  fonte" e não é lida. `--forcar` coleta mesmo assim. Evidência: `cmj/transferegov/services/s_coleta.py::ServicoDeColeta.conduzir`, `cmj/transferegov/coleta/diario.py::DiarioDaExecucao.ultima_data_aplicada`.
- TGV-COL-063 [implementado] Uma execução por vez. A trava é a consultiva do PostgreSQL, de sessão, com
  chave constante do app. Quem não a consegue não espera, não lê a fonte e não grava. O command e
  a task disputam a mesma trava. Evidência: `cmj/transferegov/coleta/trava.py::TravaDaColeta`,
  `cmj/transferegov/services/s_coleta.py::ServicoDeColeta.executar`.
- TGV-COL-064 [implementado] A execução concluída em que nenhuma unidade foi lida é apagada depois de
  7 dias, com os resultados dela; as demais ficam. A mais recente nunca é apagada. A limpeza é
  feita pela própria execução. Evidência:
  `cmj/transferegov/coleta/diario.py::DiarioDaExecucao.limpar`,
  `cmj/transferegov/services/s_coleta.py::ServicoDeColeta.conduzir`.

### Command

- TGV-COL-070 [implementado] O command `transferegov_coletar` tem as opções da tabela. Sem opção, ele
  faz a mesma execução da task.

  | Opção | O que faz |
  | --- | --- |
  | `--modulo` | Limita a execução a um módulo |
  | `--municipio` | Limita a execução a um município da abrangência |
  | `--forcar` | Ignora a data da fonte (TGV-COL-062) |
  | `--ausencias-acima-do-limite` | Marca as ausências que passaram do limite (TGV-COL-053) |
  | `--simular` | Faz a execução inteira e desfaz tudo no fim, inclusive o registro dela |
  | `--planejar` | Mostra o plano (TGV-COL-028) |
  | `--relatorio` | Não coleta: mostra as últimas execuções e as capturas presentes, ausentes e as versões por fonte e município |
  | `--conferir-openapi` | Compara o OpenAPI publicado com a cópia versionada (TGV-COL-024) |
  | `--abrangencia` | Lista a abrangência |
  | `--monitorar CÓDIGO` | Monitora ou reativa um município; com `--unidades-ted A,B`, grava as unidades do TED dele |
  | `--deixar-de-monitorar CÓDIGO` | Desativa um município |

  Evidência: `cmj/transferegov/management/commands/transferegov_coletar.py::Command.add_arguments`.
- TGV-COL-071 [implementado] O command termina com código 1 quando a execução não termina como
  concluída, quando não consegue a trava e quando a abrangência recusa o pedido.
  Evidência: `cmj/transferegov/management/commands/transferegov_coletar.py::Command.acao_executar`.

### Task e agenda

- TGV-COL-080 [implementado] A task `task_transferegov_coletar` roda na fila `cq_base`, sem argumento,
  e chama o mesmo serviço do command. Evidência:
  `cmj/transferegov/tasks/t_coleta.py::task_transferegov_coletar`.
- TGV-COL-081 [implementado] A agenda é montada a partir do intervalo da configuração por uma classe
  própria, em `cmj/celery.py`, como a do migrador do `cms`. Por padrão a coleta roda a cada hora,
  e o intervalo zero a desliga. Evidência:
  `cmj/transferegov/coleta/configuracao.py::AgendaDaColeta`, `cmj/celery.py:44`.
- TGV-COL-082 [implementado] A task agendada expira no intervalo e tem limite de tempo. O resultado
  dela não é guardado no banco de resultados do Celery: o registro é a execução.
  Evidência: `cmj/transferegov/tasks/t_coleta.py::task_transferegov_coletar`,
  `cmj/transferegov/coleta/configuracao.py::AgendaDaColeta.entradas`.

### Testes

- TGV-COL-090 [implementado] Os testes usam respostas gravadas da API real, em
  `cmj/transferegov/tests/respostas/`, servidas por um dublê da sessão HTTP. As respostas são
  reduzidas a poucos registros, e os campos de contato levam valores fictícios.
  Evidência: `cmj/transferegov/tests/dubles.py::ApiFalsa`,
  `cmj/transferegov/tests/dubles.py::Respostas`.
- TGV-COL-091 [implementado] Um teste de contrato fala com a API real: confere que cada consulta do
  catálogo para Jataí continua filtrando (total abaixo do teto) e que o envelope não mudou. Ele só
  roda quando o `-m` do pytest pede o marcador `transferegov_api_real`; fora disso, é pulado.
  Evidência:
  `cmj/transferegov/tests/test_contrato_api.py::test_cada_consulta_de_jatai_continua_filtrando`,
  `conftest.py::ExcecaoDoVigia.pedida`.

## Requisitos de segurança

- TGV-COL-100 [implementado] A parte não cria rota HTTP, tela nem rota na API gerada. A task não recebe
  argumento, e o command só alcança quem tem acesso ao servidor. Item da varredura: 1.
  Evidência: `cmj/transferegov/tasks/t_coleta.py::task_transferegov_coletar`.
- TGV-COL-101 [implementado] O cliente só alcança o host configurado, por HTTPS e com GET. Ele não
  segue redirecionamento, e o caminho de cada chamada vem do catálogo ou de uma lista fixa do
  código, nunca de entrada externa. Itens da varredura: 4 e 6. Evidência: `cmj/transferegov/coleta/cliente.py::ClienteTransferegov.obter`.
- TGV-COL-102 [implementado] Os campos de contato descartados (TGV-COL-033) não são guardados, e nenhum
  conteúdo da fonte vai para log, registro de execução ou saída do command. A falha leva a fonte,
  a página e o código da resposta. Itens da varredura: 2 e 5. Evidência: `cmj/transferegov/coleta/cliente.py::FalhaDaFonte.mensagem`, `cmj/transferegov/coleta/conteudo.py::ConteudoDaFonte.__init__`.
- TGV-COL-103 [implementado] O conteúdo da fonte é dado, nunca código. É lido como JSON e gravado pelo
  ORM, sem SQL montado com ele, e nenhum texto dele é marcado como HTML seguro. Item da varredura:
  4. Evidência: `cmj/transferegov/coleta/cliente.py::ClienteTransferegov.json`, `cmj/transferegov/tests/test_arquitetura.py::test_nenhum_texto_marcado_como_html_seguro`.
- TGV-COL-104 [implementado] O custo de uma execução é limitado: teto de municípios, teto de registros
  por consulta, teto de chamadas, pausa entre chamadas, tamanho máximo de resposta, limite de tempo
  da task e uma execução por vez. Item da varredura: 7. Evidência: `cmj/transferegov/coleta/configuracao.py::ConfiguracaoDaColeta`, `cmj/transferegov/coleta/cliente.py::ClienteTransferegov`.
- TGV-COL-105 [implementado] A configuração tem padrão seguro. Sem variável, valem o host oficial,
  Jataí, o intervalo e os tetos padrão. Valor inválido vale o padrão, e endereço que não seja
  HTTPS com host volta ao oficial. Item da varredura: 6. Evidência: `cmj/transferegov/coleta/configuracao.py::ConfiguracaoDaColeta.inteiro`, `cmj/transferegov/coleta/configuracao.py::ConfiguracaoDaColeta.endereco`.
- TGV-COL-106 [implementado] As respostas gravadas no repositório, que é público, não trazem dado de
  contato real. Item da varredura: 2. Evidência:
  `cmj/transferegov/tests/test_seguranca.py::test_respostas_gravadas_nao_trazem_contato_real`.
- TGV-COL-107 [implementado] A coleta não provoca envio à rede social, registro de auditoria por
  captura, atualização do índice de busca nem aviso pelo WebSocket (TGV-COL-054). Item da
  varredura: 5. Evidência: `cmj/transferegov/coleta/aplicador.py::AplicadorDeCapturas.aplicar`.
- TGV-COL-108 [implementado] A exceção do vigia de rede vale só para o teste marcado e só para o host
  da API e os endereços que esse nome resolve; os outros testes e os outros destinos continuam
  barrados. Item da varredura: 6. Evidência: `conftest.py::VigiaDeRede.excecao`,
  `conftest.py::ExcecaoDoVigia`.

## Desenho

| Peça | Padrão | Papel |
| --- | --- | --- |
| `ConfiguracaoDaColeta` e `EntradaDaAbrangencia` | Value Object | Leem as settings uma vez, com `from_settings()`, e entregam os valores validados |
| `AgendaDaColeta` | Builder | Monta a entrada do agendamento do Celery |
| `ClienteTransferegov` | Gateway | HTTP, tempo limite, novas tentativas, pausa, orçamento e tamanho máximo; recebe a sessão HTTP e o relógio no construtor |
| `Fonte` e `CatalogoDeFontes` | Value Object e Registry | Cada fonte com filtros, chave, descartados, pai e alcance |
| `ContratoOpenApi` | Repository | Lê a cópia versionada do OpenAPI e compara o catálogo com ela |
| `AlcancePorCodigoIbge`, `AlcancePorNomeConferidoPeloIbge`, `AlcancePorBeneficiario`, `AlcancePorPai` e `AlcancePorUnidades` | Strategy | Como chegar a um município em cada fonte e como conferir o registro |
| `MunicipioDaAbrangencia`, `Consulta` e `TextoNormalizado` | Value Object | O município sem o ORM, a consulta e o texto sem acento |
| `ConteudoDaFonte` | Value Object | O conteúdo sem os descartados e o hash dele |
| `PlanoDaConsulta` e `OrcamentoDaExecucao` | Value Object e Specification | O total sondado e se as páginas cabem no orçamento |
| `Paginador` | Iterator | Percorre as páginas de uma consulta |
| `ColetaDaUnidade` | Template Method | Para cada fonte: consultas, sondas, orçamento, páginas e conferência; no fim, a aplicação |
| `AplicadorDeCapturas` e `LimiteDeAusencia` | Unit of Work e Specification | Hashes, capturas, versões e ausências, gravados em lote numa transação |
| `TravaDaColeta` | Guarda de recurso | Trava consultiva de sessão, com chave constante |
| `DiarioDaExecucao` | Repository | Registro da execução e dos resultados, última data aplicada e limpeza |
| `RelatorioDaColeta` | Builder | As linhas do `--relatorio` |
| `ServicoDeAbrangencia` | Service | Regras da abrangência |
| `ServicoDeColeta` | Facade | O ponto que a task e o command chamam |
| `ServicoDeRegistroDoTransferegov` | Service, pelo contrato | Recusa as gravações por usuário e limita a leitura a quem tem a permissão de leitura do model |

## Riscos de segurança

Nenhum risco encontrado nos itens 1 a 7 no legado alcançado (2026-12-03, por leitura do código):
a parte só acrescenta código, e os toques no legado são o registro do app, a agenda e a exceção do
vigia de rede, cobertos por TGV-COL-100 a 108.

## Dúvidas

Decididas pelo responsável em 2026-12-03, todas na opção (a).

- D1. Frequência da coleta (TGV-COL-081). A fonte é recarregada uma vez por dia, em horários que
  mudam de um módulo para outro. Opções: (a) a cada hora, pulando o que não teve carga nova
  (TGV-COL-062); (b) uma vez por dia, em horário fixo; (c) a cada seis horas. Decisão (2026-12-03):
  (a).
- D2. Task ligada por padrão (TGV-COL-081). Opções: (a) ligada, e o intervalo zero desliga; (b)
  desligada até o responsável ligar. Decisão (2026-12-03): (a): o histórico só conta a partir da
  primeira carga (TGV-ROT-005).
- D3. Campos de contato (TGV-COL-033). Opções: (a) descartar na captura, por lista fechada no
  catálogo; (b) guardar tudo e restringir a saída. Decisão (2026-12-03): (a). Endereço e nomes de
  entidades e de parlamentares ficam, porque são institucionais.
- D4. Como achar os TED (TGV-COL-015 e 030). A fonte não filtra por localidade. Opções: (a) uma
  lista de unidades com sede no município, pela sigla, no município monitorado; (b) só os planos
  cujo beneficiário cite o município; (c) deixar o TED para depois. Decisão (2026-12-03): (a). A
  sigla exata é obrigatória: das 25 respostas do filtro "UFJ", só 4 são da UFJ.
- D5. Limite de ausência (TGV-COL-053). Opções: (a) o maior entre 5% das capturas presentes e 10
  registros, como no migrador do `cms`; (b) só a trava da leitura vazia. Decisão (2026-12-03): (a).
- D6. Como ver as execuções antes das telas (TGV-COL-070). Opções: (a) `--relatorio`; (b) o admin
  do Django. Decisão (2026-12-03): (a).

## Fora do escopo

- Registro unificado, situação normalizada, histórico por campo e eventos da linha do tempo
  (parte 2).
- Telas, inclusive a do estado das coletas (parte 3).
- Fontes de detalhe: instrumento, metas, etapas, emendas, apoiadores, justificativas, programas,
  empenhos e pagamentos (lotes da parte 4).
- Varredura nacional das fontes, para quando a abrangência passar de alguns municípios (parte 6).
- Comparação automática do OpenAPI pela task: só pelo command (TGV-COL-024).
