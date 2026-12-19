# Transferegov: instrumento (lote 1 da parte 4)

Status: implementado; as nove dúvidas decididas pelo responsável em 2026-12-03, todas na recomendação
Última verificação: 2026-12-03 (commit `addcd39ef`)
Código principal: `cmj/transferegov/coleta/catalogo.py`, `cmj/transferegov/coleta/alcance.py`,
`cmj/transferegov/coleta/detalhes.py`, `cmj/transferegov/unificado/instrumento.py`,
`cmj/transferegov/unificado/situacao.py`, `cmj/transferegov/services/s_telas.py`
Testes: `cmj/transferegov/tests/test_instrumento.py`, `cmj/transferegov/tests/test_arquitetura.py`,
`_frontend/v8/tests/transferegov/linha-do-tempo.spec.js`
Quando ler: Antes de mexer no instrumento da transferência, na situação de execução ou no prazo da
prestação de contas.

Esta é a mini-spec do primeiro lote de fontes de detalhe da parte 4 do `roteiro.md`: o
**instrumento**, o termo que formaliza a transferência depois da proposta ou do plano. Pelo
instrumento, o registro unificado passa a saber se a transferência foi assinada, se está em
execução, em que pé está a prestação de contas e até quando ela vence. Com isso, o prazo calculado
das telas troca a vigência vencida pelo risco real de um convênio encerrado, a prestação de contas
(`telas.md`, D11).

Sondagem de 2026-12-03, na API real, com as capturas de Jataí, Rio Verde e Mineiros:

- **Lista de valores:** as fontes do instrumento são filtradas pelo id do registro principal, e
  quatro dos cinco filtros aceitam vários valores separados por vírgula. O OpenAPI das
  discricionárias diz isso; nos outros três, o filtro é texto e a lista funcionou. Um valor só
  casa exato: `id_plano_acao=12` não traz o 124 nem o 1289. Nas especiais, o filtro é inteiro, e a
  lista recebe 422.
- **Tamanho do lote:**
  - 100 ids voltaram em cerca de 1 s;
  - 200 ids, em 11 s;
  - os 269 ids das discricionárias de Jataí, de uma vez, deram erro 500.
- **Custo:** com lotes de 100, os 84 instrumentos de Jataí vieram em 3 consultas, e os 240 dos
  três municípios, em 11. Uma consulta por proposta custaria cerca de 540 chamadas só em Jataí,
  contadas as sondas: acima do teto de 300 por execução.
- **Instrumentos das discricionárias:**
  - todos são de propostas da fonte `propostas`, nenhum de `propostas-canceladas`, e cada proposta
    tem no máximo um;
  - a vigência do instrumento é igual à da proposta nos 84 de Jataí;
  - em 58 deles, a data de celebração da proposta está vazia, e a assinatura está no instrumento.
- **Contagens que mudam todo dia:** `dia_expirar` e `dia_pc_atrasado` são contagens de dias
  calculadas pela fonte a cada carga (OpenAPI), não dados do convênio.
- **Mais de um registro por pai:** um plano de ação do fundo a fundo tem dois termos de adesão, e
  um plano de ação das especiais tem dois planos de trabalho.

## Escopo

- App que recebe o código: `cmj.transferegov`.
- Coleta: uma fonte de detalhe por módulo no catálogo; uma estratégia de alcance nova, por lote de
  pais; a ligação da captura de detalhe com a captura principal; e o hash dos detalhes. Fica em
  `coleta/` e em `models/m_coleta.py`, com migration.
- Registro unificado: os campos do instrumento na transferência; as situações novas e o mapa da
  situação do instrumento; os eventos novos; o histórico com as versões dos detalhes; e a versão 3
  do normalizador. Fica em `unificado/` e em `models/m_unificado.py`, com migration.
- Telas: os campos do instrumento no dossiê, os tons e os prazos novos, e os marcos novos no Gantt.
  Ficam em `services/s_telas.py`; os marcos tocam o componente `LinhaDoTempo` do design system do
  v8 (`docs/specs/v8/componentes.md`, V8-CMP-049).
- Pontos de entrada: os mesmos das partes 1 a 3 (task, command, explorador, dossiê e JSON do v8).
  Não há rota nova.
- Legado tocado: nenhum além do app e do componente de linha do tempo do v8.

### Fontes do lote

| Módulo | Fonte | Chave | Pai | Filtro | Consulta |
| --- | --- | --- | --- | --- | --- |
| Discricionárias | `instrumento` | `id_instrumento` | `propostas` | `id_proposta` | Lote de até 100 |
| Parcerias | `parceria` | `id_parceria` | `proposta` | `id_proposta` | Lote de até 100 |
| Fundo a fundo | `termos-adesao` | `id_termo_adesao` | `planos-acao` | `id_plano_acao` | Lote de até 100 |
| Especiais | `planos-trabalho-especiais` | `id_plano_trabalho` | `planos-acao-especiais` | `id_plano_acao` | Uma por pai |
| TED | `termos-execucao` | `id_termo` | `planos-acao` | `id_plano_acao` | Lote de até 100 |

Em todas, o valor do filtro é a chave do pai.

### Campos do instrumento na transferência

| Campo | Discricionárias | Parcerias | Fundo a fundo | Especiais | TED |
| --- | --- | --- | --- | --- | --- |
| Número do instrumento | `nr_convenio` | `cd_parceria` | (não há) | (não há) | (não há) |
| Situação do instrumento na fonte | `sit_convenio` | `in_situacao_parceria` | `situacao_termo_adesao` | `situacao_plano_trabalho` | `tx_situacao_termo` |
| Assinatura | `dia_assin_conv` | `dh_assinatura` | `data_assinatura_termo_adesao` | (não há) | `dt_assinatura_termo` |
| Publicação | `dia_publ_conv` | `dt_publicacao` da publicação mais recente em `publicacoes_parceria` | (não usada) | (não há) | `dt_divulgacao_termo` |
| Prazo da prestação de contas | `dia_limite_prest_contas`, só com assinatura | (não há) | (não há) | (não há) | (não há) |
| Vigência | (a da proposta) | (a da proposta) | (a do plano) | `data_inicio_execucao_plano_trabalho` e `data_fim_execucao_plano_trabalho` | (a do plano) |

No fundo a fundo, a data de publicação do termo de adesão não é usada: em 4 dos 14 termos, ela é
anterior à assinatura, e parece ser a do modelo do termo, não a do termo assinado.

## Regras

### Coleta

- TGV-INS-001 [implementado] O catálogo ganha as fontes de detalhe da tabela "Fontes do lote", uma por
  módulo, cada uma com a fonte principal do módulo como pai. Elas são lidas na mesma unidade que a
  fonte principal, depois dela (TGV-COL-020 e 027). Evidência: `cmj/transferegov/coleta/catalogo.py::CatalogoDeFontes.padrao`, `cmj/transferegov/coleta/catalogo.py::CatalogoDeFontes.com_pai`.
- TGV-INS-002 [implementado] A fonte de detalhe consulta pelas chaves dos pais conferidos na mesma
  unidade. Quando a cópia versionada do OpenAPI tipa o filtro como texto, as chaves vão em lotes de
  até 100, separadas por vírgula, numa consulta por lote; quando o tipa de outro jeito, vai uma
  consulta por pai. Um teste reprova a fonte que usa lote num filtro que não é texto (D1).
  Evidência: `cmj/transferegov/coleta/alcance.py::AlcancePorPaiEmLote`,
  `cmj/transferegov/coleta/contrato.py::ContratoOpenApi.aceita_lista`,
  `cmj/transferegov/coleta/contrato.py::ContratoOpenApi.divergencias`.
- TGV-INS-003 [implementado] Entram todos os pais conferidos da unidade, qualquer que seja a situação
  deles (D2). Evidência: `cmj/transferegov/coleta/alcance.py::AlcancePorPai.valores`,
  `cmj/transferegov/coleta/unidade.py::ColetaDaUnidade.ler`.
- TGV-INS-004 [implementado] O registro de detalhe só entra se o valor do campo do pai está entre as
  chaves consultadas; o resto é descartado e contado (TGV-COL-031). Evidência:
  `cmj/transferegov/coleta/alcance.py::AlcancePorPai.confere`.
- TGV-INS-005 [implementado] Os campos descartados do instrumento das discricionárias são as
  contagens de dias que a fonte refaz a cada carga (`dia_expirar` e `dia_pc_atrasado`), para que o
  passar dos dias não crie versão, e os nomes de pessoas (`nm_resp_ex_proponente`,
  `nm_resp_concedente` e `responsavel_analise_tecnica`) (D3, TGV-COL-033). Evidência:
  `cmj/transferegov/coleta/catalogo.py::CatalogoDeFontes`.
- TGV-INS-006 [implementado] A captura de detalhe guarda a captura principal: a da fonte-pai, do mesmo
  município, cuja chave é o valor do campo do pai. Evidência: `cmj/transferegov/models/m_coleta.py::Captura`, `cmj/transferegov/coleta/detalhes.py::LigadorDeDetalhes.ligar_fonte`.
- TGV-INS-007 [implementado] A captura principal guarda o hash dos detalhes: o SHA-256 da lista
  ordenada de fonte, chave e hash das capturas de detalhe presentes dela. Ele é refeito na mesma
  transação da unidade, depois da aplicação de todas as fontes, para as capturas principais da
  unidade. Evidência: `cmj/transferegov/coleta/detalhes.py::HashDosDetalhes`, `cmj/transferegov/coleta/detalhes.py::LigadorDeDetalhes.refazer_hashes`, `cmj/transferegov/coleta/unidade.py::ColetaDaUnidade.executar`.
- TGV-INS-008 [implementado] As fontes de detalhe seguem sem mudança o teto por consulta, o plano, o
  orçamento e a marcação de ausência da parte 1 (TGV-COL-023 a 027 e 052 a 053).
  Evidência: `cmj/transferegov/coleta/unidade.py::ColetaDaUnidade.ler`.

### Registro unificado

- TGV-INS-020 [implementado] O normalizador da fonte principal recebe, além do conteúdo, os conteúdos
  das capturas de detalhe presentes dela. Quando há mais de um registro da mesma fonte de detalhe,
  vale o de maior chave (D6). Evidência:
  `cmj/transferegov/unificado/instrumento.py::Instrumento.escolher`,
  `cmj/transferegov/unificado/normalizadores.py::Normalizador.normalizar`.
- TGV-INS-021 [implementado] A transferência ganha os campos da tabela "Campos do instrumento na
  transferência": número do instrumento, situação do instrumento na fonte, assinatura, publicação
  e prazo da prestação de contas. O que o módulo não tem fica vazio, e a conversão segue a
  TGV-UNI-003. Evidência: `cmj/transferegov/unificado/instrumento.py::InstrumentoDasDiscricionarias`, `cmj/transferegov/unificado/instrumento.py::InstrumentoDasParcerias`, `cmj/transferegov/unificado/instrumento.py::InstrumentoDoFundoAFundo`, `cmj/transferegov/unificado/instrumento.py::InstrumentoDoTed`, `cmj/transferegov/models/m_unificado.py::Transferencia`.
- TGV-INS-022 [implementado] Há quatro situações normalizadas novas:
  - aguardando prestação de contas;
  - em prestação de contas;
  - concluída;
  - contas rejeitadas.

  Quando a situação do instrumento está no mapa do módulo, ela decide a situação normalizada. Fora
  do mapa, conhecida e sem decisão, ou sem instrumento, vale a situação da proposta ou do plano. O
  mapa compara o texto como o da TGV-UNI-020, e o `--relatorio` lista também os textos do
  instrumento que o mapa não conhece, com a quantidade de cada um (TGV-UNI-021) (D4 e D5):

  | Módulo | Situação do instrumento na fonte | Situação normalizada |
  | --- | --- | --- |
  | Discricionárias | Em execução | em execução |
  | Discricionárias | Aguardando Prestação de Contas | aguardando prestação de contas |
  | Discricionárias | Prestação de Contas enviada para Análise; Prestação de Contas em Análise; Prestação de Contas Comprovada em Análise; Prestação de Contas em Complementação | em prestação de contas |
  | Discricionárias | Prestação de Contas Concluída; Prestação de Contas Aprovada; Prestação de Contas Aprovada com Ressalvas | concluída |
  | Discricionárias | Prestação de Contas Rejeitada | contas rejeitadas |
  | Discricionárias | Convênio Anulado; Convênio Rescindido; Cancelado | cancelada |
  | Discricionárias | Proposta/Plano de Trabalho Aprovado | (não decide: o convênio não foi assinado) |
  | TED | CUMPRIMENTO_OBJETO_INICIADO | em execução |

  Evidência: `cmj/transferegov/unificado/situacao.py::MapaDeSituacaoDoInstrumento`, `cmj/transferegov/unificado/normalizadores.py::Normalizador.situacao_final`, `cmj/transferegov/coleta/relatorio.py::RelatorioDaColeta.linhas_das_situacoes_do_instrumento_sem_mapa`, `cmj/transferegov/models/m_unificado.py::Transferencia.Situacao`.
- TGV-INS-023 [implementado] Nas especiais, a vigência vem do período de execução do plano de
  trabalho (D9). Evidência: `cmj/transferegov/unificado/instrumento.py::InstrumentoDasEspeciais`.
- TGV-INS-024 [implementado] A linha do tempo ganha dois marcos, com origem na fonte: a assinatura e o
  prazo da prestação de contas (TGV-UNI-030). Evidência:
  `cmj/transferegov/unificado/eventos.py::MontadorDeEventos`.
- TGV-INS-025 [implementado] O histórico campo a campo inclui as versões das capturas de detalhe: as
  versões da captura principal e as dos detalhes são percorridas juntas, em ordem de captura, com
  desempate pelo id. A mudança que veio de uma versão de detalhe aponta para ela (TGV-UNI-040 a
  042). A primeira versão de um detalhe não gera mudança: ela completa o registro, como a primeira
  versão da captura (TGV-UNI-041). Assim, a chegada do lote não enche o histórico de mudanças
  datadas do dia da carga, e a data real da assinatura fica no marco dela. Evidência:
  `cmj/transferegov/unificado/transformador.py::TransformadorDeCapturas.historico`.
- TGV-INS-026 [implementado] A transferência também é refeita quando o hash dos detalhes da captura
  principal difere do que ela gravou (TGV-UNI-051). Evidência:
  `cmj/transferegov/unificado/transformador.py::TransformadorDeCapturas.pendentes`.
- TGV-INS-027 [implementado] O número do instrumento entra no texto de busca (TGV-TEL-015).
  Evidência: `cmj/transferegov/unificado/transformador.py::TransformadorDeCapturas`.
- TGV-INS-028 [implementado] O normalizador passa à versão 3, e a execução seguinte refaz todas as
  transferências (TGV-UNI-052). Evidência:
  `cmj/transferegov/unificado/normalizadores.py::RegistroDeNormalizadores`.

### Telas

- TGV-INS-040 [implementado] O dossiê mostra os campos do instrumento que não estão vazios, com o
  rótulo de cada um (TGV-TEL-040). Evidência:
  `cmj/transferegov/services/s_telas.py::CamposDoDossie`.
- TGV-INS-041 [implementado] Os tons das situações novas são:
  - aguardando prestação de contas: `aviso`;
  - em prestação de contas: `info`;
  - concluída: `neutra`;
  - contas rejeitadas: `perigo`.

  O filtro e as facetas de situação mostram as quatro (TGV-TEL-012). Evidência: `cmj/transferegov/services/s_telas.py::TomDaSituacao`.
- TGV-INS-042 [implementado] O prazo calculado considera a prestação de contas (D7). As regras que já
  existiam continuam valendo para o que não está abaixo:

  | Situação | Prazo | Tom |
  | --- | --- | --- |
  | Concluída | "contas concluídas" | `neutra` |
  | Contas rejeitadas | "contas rejeitadas" | `perigo` |
  | Em prestação de contas | "contas em análise" | `info` |
  | Em execução ou aguardando prestação de contas, com prazo da prestação de contas, até o fim da vigência | As regras atuais da vigência | — |
  | Em execução ou aguardando prestação de contas, com prazo da prestação de contas, depois da vigência e até o prazo | "prestação de contas até DD/MM/AAAA" | `aviso` |
  | Em execução ou aguardando prestação de contas, com prazo da prestação de contas, depois do prazo | "prestação de contas atrasada há N dias", sem o limite de um ano da D11 de `telas.md` | `perigo` |

  Evidência: `cmj/transferegov/services/s_telas.py::ClassificadorDePrazo`,
  `cmj/transferegov/services/s_telas.py::ClassificadorDePrazo.prestacao_de_contas`.
- TGV-INS-043 [implementado] A lista dos maiores riscos segue esta ordem:
  1. a prestação de contas atrasada;
  2. a vencida;
  3. a que vence em breve;
  4. a prestação de contas dentro do prazo;
  5. a análise parada.

  Dentro de cada nível: a atrasada de maior atraso antes; a vencida mais recente antes; a que vence
  e a que está no prazo, as mais próximas antes; e a análise parada mais antiga antes.
  Evidência: `cmj/transferegov/services/s_telas.py::ServicoDasTelas`.
- TGV-INS-044 [implementado] O Gantt do explorador e o do dossiê mostram os marcos de assinatura e de
  prazo da prestação de contas, com a estrela e o triângulo, e os dois na legenda (D8). As formas
  são do componente `LinhaDoTempo`, que continua sem conhecer o domínio: quem o usa escolhe a forma
  de cada tipo de marco (`docs/specs/v8/componentes.md`, V8-CMP-049).
  Evidência: `cmj/transferegov/services/s_telas.py::ServicoDasTelas.linha_do_gantt`, `_frontend/v8/src/componentes/LinhaDoTempo.vue:361`, `_frontend/v8/src/modules/transferegov/formatos.js:62`.

## Requisitos de segurança

- TGV-INS-060 [implementado] O lote não cria rota HTTP, tela nem rota na API gerada. Os campos novos
  saem só pelas telas da parte 3, que exigem a permissão de leitura (TGV-TEL-002) e o cookie da troca de portal
  (TGV-TEL-002). Item da varredura: 1. Evidência:
  `cmj/transferegov/views/v_telas.py::AcessoDoTransferegov`.
- TGV-INS-061 [implementado] Nome de pessoa do instrumento não é guardado (TGV-INS-005), e a
  transferência não ganha campo de pessoa. Itens da varredura: 2 e 5. Evidência: `cmj/transferegov/coleta/catalogo.py::CatalogoDeFontes`, `cmj/transferegov/models/m_unificado.py::Transferencia`.
- TGV-INS-062 [implementado] A lista de valores de uma consulta em lote só leva chaves de capturas
  conferidas, só com dígitos, no máximo 100 por consulta. O cliente continua recusando o filtro fora
  do catálogo (TGV-COL-022). Item da varredura: 7. Evidência: `cmj/transferegov/coleta/alcance.py::AlcancePorPai.valores`, `cmj/transferegov/coleta/alcance.py::AlcancePorPaiEmLote`.
- TGV-INS-063 [implementado] O texto do instrumento (situação, documento publicado) é texto puro, nunca
  marcado como HTML seguro (TGV-ROT-022). Item da varredura: 4. Evidência: `_templates/v8/v8/partials/transferegov/dossie.html:10`.

## Riscos de segurança

Nenhum risco encontrado nos itens 1 a 7 no legado alcançado (2026-12-03, por leitura do código):
o lote só toca o próprio app e a apresentação do componente de linha do tempo do v8.

## Dúvidas

- D1. Como alcançar as fontes de detalhe. Opções:
  - (a) em lotes de até 100 chaves separadas por vírgula, quando o OpenAPI tipa o filtro como
    texto, e uma consulta por pai nos demais;
  - (b) sempre uma consulta por pai, que só cabe no teto de 300 chamadas se ele subir.

  Recomendação: (a). Decisão (2026-12-03): (a).
- D2. Quais pais consultar. Opções:
  - (a) todos os pais conferidos;
  - (b) só os aprovados ou aceitos.

  Recomendação: (a). Com lotes, o custo é quase o mesmo, e o alcance não depende do mapa de
  situação. Decisão (2026-12-03): (a).
- D3. Nomes de pessoas no instrumento das discricionárias: o responsável pelo proponente (o
  prefeito), o do concedente (o ministro) e o da análise técnica. Opções:
  - (a) descartar na captura, como os contatos (TGV-COL-033);
  - (b) guardar sem mostrar.

  Recomendação: (a). As telas não precisam deles, e eles seguem públicos na fonte. Decisão
  (2026-12-03): (a).
- D4. Como o instrumento entra na situação. Opções:
  - (a) uma situação só, com o ciclo de vida inteiro: o instrumento avança a situação da proposta,
    e há quatro situações novas;
  - (b) a situação continua a da proposta, e a execução vira um campo à parte;
  - (c) só "em execução", que já existe, como o painel do especialista.

  Recomendação: (a). Uma situação só é a leitura mais simples para quem acompanha, e o texto da
  proposta e o do instrumento ficam guardados em campos próprios. Decisão (2026-12-03): (a).
- D5. Quais módulos têm o instrumento no mapa de situação. Opções:
  - (a) as discricionárias e o TED, como na tabela da TGV-INS-022;
  - (b) também o fundo a fundo, com o termo "ASSINADO" como "em execução", e as especiais, com o
    plano de trabalho "Aprovado" como "em execução".

  Recomendação: (a). Nas parcerias, a situação da parceria repete a da proposta. No fundo a
  fundo e nas especiais, o termo e o plano não dizem se o dinheiro está sendo executado. Nas
  discricionárias, "Proposta/Plano de Trabalho Aprovado" fica fora do mapa: os 13 com esse texto
  não foram assinados. Decisão (2026-12-03): (a).
- D6. Mais de um registro de detalhe para o mesmo pai. Opções:
  - (a) vale o de maior chave, que é o mais recente na fonte;
  - (b) vale o de assinatura mais recente.

  Recomendação: (a). A chave sempre existe, e a assinatura nem sempre. Decisão (2026-12-03): (a).
- D7. A prestação de contas no prazo calculado. Opções:
  - (a) as regras da TGV-INS-042, com a prestação de contas atrasada sem o limite de um ano;
  - (b) manter só a vigência.

  Recomendação: (a). A prestação de contas atrasada é o risco que a D11 de `telas.md` deixou para
  este lote, e ela não perde a importância com o tempo: o convênio que não presta contas
  continua pendente. Decisão (2026-12-03): (a).
- D8. Os marcos novos no Gantt. Opções:
  - (a) assinatura e prazo da prestação de contas no Gantt do explorador e no do dossiê, com forma
    própria no componente do design system: uma estrela na assinatura, como no painel do
    especialista;
  - (b) só no dossiê, como campos, sem marco novo.

  Recomendação: (a). A mudança no componente é pequena, mas pede teste no Vitest e o rebuild do
  v8. Decisão (2026-12-03): (a).
- D9. Vigência das especiais. Opções:
  - (a) o período de execução do plano de trabalho;
  - (b) continuar sem vigência.

  Recomendação: (a). Hoje as especiais não têm vigência, e o Gantt as desenha só pelo aceite.
  Decisão (2026-12-03): (a).

## Fora do escopo

- Valores da execução do instrumento (empenhado, desembolsado, saldo em conta, rendimento):
  lote da execução financeira.
- Percentual de execução física, metas e etapas: lote de metas e etapas.
- Termos aditivos, prorrogações e o histórico dos termos (`termos-adesao-historico`).
- Pareceres e análises do plano de trabalho.
- Emendas e apoiadores: lote de emendas.
