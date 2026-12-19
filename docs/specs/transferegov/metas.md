# Transferegov: metas e etapas (lote 2 da parte 4)

Status: implementado; as sete dúvidas decididas pelo responsável em 2026-12-03, todas na recomendação
Última verificação: 2026-12-03 (commit `dd19f027f`)
Código principal: `cmj/transferegov/coleta/catalogo.py`, `cmj/transferegov/coleta/detalhes.py`,
`cmj/transferegov/unificado/cronograma.py`, `cmj/transferegov/unificado/transformador.py`,
`cmj/transferegov/models/m_unificado.py`, `cmj/transferegov/services/s_telas.py`
Testes: `cmj/transferegov/tests/test_metas.py`, `_frontend/v8/tests/transferegov/dossie.spec.js`,
`_frontend/v8/tests/componentes/dados.spec.js`
Quando ler: Antes de mexer em metas e etapas, na tabela do dossiê ou no Gantt de segundo nível.

Esta é a mini-spec do segundo lote de fontes de detalhe da parte 4 do `roteiro.md`: as **metas** e
as **etapas** do plano de trabalho de cada transferência, o cronograma físico do que vai ser feito
com o dinheiro. Com elas, o dossiê ganha a lista das metas e o **Gantt de segundo nível**: abaixo
da barra da transferência, uma barra por meta e por etapa que tenha datas.

O painel do especialista não tinha esse nível: ele é do roteiro do portal.

Sondagem de 2026-12-03, na API real:

- **Discricionárias:** 330 metas em Jataí, de 255 propostas, inclusive de propostas rejeitadas, e
  862 etapas, todas com início e fim. Em 136 das 218 metas com etapa há uma etapa só, em geral com
  a mesma descrição da meta. Metas e etapas trazem o endereço e o CEP da obra.
- **Parcerias:** uma meta por proposta, quase sempre, com as etapas dentro dela
  (`etapas_proposta`), sem consulta própria. Das 74 etapas dos três municípios, 62 têm datas; as
  outras trazem só meses relativos (`nr_inicio`, `nr_fim`), sem dizer relativos a quê.
- **Fundo a fundo:** metas e ações, sem datas.
- **Especiais:** a meta é do executor, e o executor é do plano de ação; os dois filtros são
  inteiros, então vai uma consulta por pai. A meta não tem datas, só a quantidade de meses. O
  executor traz os dados bancários da conta do repasse.
- **TED:** 9 metas e 31 etapas nos planos de Jataí, todas com início e fim.
- **Filtros:** os de metas e etapas das discricionárias, das parcerias, do fundo a fundo e do TED
  são texto no OpenAPI e aceitam lista (`instrumento.md`, TGV-INS-002).
- **Custo estimado de uma execução completa dos três municípios de desenvolvimento:** cerca de 150
  chamadas a mais que as 112 de hoje, das quais cerca de 56 são das especiais, uma por pai. Cabe
  no teto de 300. Se não coubesse, as unidades que sobram ficariam para a execução seguinte
  (TGV-COL-026). Com Jataí só, como na produção, fica perto de 60 chamadas a mais.

## Escopo

- App que recebe o código: `cmj.transferegov`.
- Coleta: nove fontes de detalhe no catálogo, em cadeia (a etapa é detalhe da meta, que é detalhe
  da fonte principal), e o hash dos detalhes passa a cobrir os detalhes dos detalhes.
- Registro unificado: dois registros derivados novos, a meta e a etapa da transferência, refeitos
  com ela, como os eventos; versão 4 do normalizador. Fica em `unificado/` e em
  `models/m_unificado.py`, com migration.
- Telas: a seção "Metas e etapas" no dossiê, as linhas do cronograma no Gantt do dossiê e o recuo
  por nível no componente `LinhaDoTempo` do design system do v8
  (`docs/specs/v8/componentes.md`, V8-CMP-049).
- Pontos de entrada: os mesmos das partes anteriores. Não há rota nova.
- Legado tocado: nenhum além do app e do componente de linha do tempo do v8.

### Fontes do lote

| Módulo | Fonte | Chave | Pai | Filtro | Consulta |
| --- | --- | --- | --- | --- | --- |
| Discricionárias | `meta-crono-fisico` | `id_meta` | `propostas` | `id_proposta` | Lote de até 100 |
| Discricionárias | `etapa-crono-fisico` | `id_etapa` | `meta-crono-fisico` | `id_meta` | Lote de até 100 |
| Parcerias | `meta-proposta` | `id_meta_proposta` | `proposta` | `id_proposta` | Lote de até 100 |
| Fundo a fundo | `planos-acao-metas` | `id_meta_plano_acao` | `planos-acao` | `id_plano_acao` | Lote de até 100 |
| Fundo a fundo | `planos-acao-metas-acoes` | `id_acao_meta_plano_acao` | `planos-acao-metas` | `id_meta_plano_acao` | Lote de até 100 |
| Especiais | `executores-especiais` | `id_executor` | `planos-acao-especiais` | `id_plano_acao` | Uma por pai |
| Especiais | `meta-especiais` | `id_meta` | `executores-especiais` | `id_executor` | Uma por pai |
| TED | `planos-acao-metas` | `id_meta` | `planos-acao` | `id_plano_acao` | Lote de até 100 |
| TED | `planos-acao-metas-etapas` | `id_etapa` | `planos-acao-metas` | `id_meta` | Lote de até 100 |

### Campos da meta e da etapa

| Campo | Discricionárias | Parcerias | Fundo a fundo | Especiais | TED |
| --- | --- | --- | --- | --- | --- |
| Número da meta | `nr_meta` | `cd_meta` | `numero_meta_plano_acao` | `sequencial_meta` | `nr_numero_meta` |
| Descrição da meta | `desc_meta` | `nm_meta` | `nome_meta_plano_acao` | `desc_meta`, ou `nome_meta` | `tx_nome_meta` |
| Período da meta | `data_inicio_meta` e `data_fim_meta` | (não há) | (não há) | (não há) | `dt_inicio_vigencia_meta` e `dt_fim_vigencia_meta` |
| Valor da meta | `vl_meta` | (não há) | `valor_meta_plano_acao` | soma dos `vl_*_meta` | `vl_valor_unitario_meta` vezes `nr_quantidade_meta`, ou só o unitário sem quantidade |
| Etapa | `etapa-crono-fisico` | `etapas_proposta` da meta | `planos-acao-metas-acoes` | (não há) | `planos-acao-metas-etapas` |
| Número da etapa | `nr_etapa` | `cd_etapa` | `numero_acao_meta_plano_acao` | — | `nr_numero_etapa` |
| Descrição da etapa | `desc_etapa` | `nm_etapa` | `nome_acao_meta_plano_acao` | — | `tx_nome_etapa` |
| Período da etapa | `data_inicio_etapa` e `data_fim_etapa` | `dt_inicio` e `dt_fim` | (não há) | — | `dt_inicio_vigencia_etapa` e `dt_fim_vigencia_etapa` |
| Valor da etapa | `vl_etapa` | (não há) | `valor_acao_meta_plano_acao` | — | `vl_valor_unitario_etapa` vezes `nr_quantidade_etapa`, ou só o unitário sem quantidade |

## Regras

### Coleta

- TGV-MET-001 [implementado] O catálogo ganha as fontes da tabela "Fontes do lote", cada uma depois
  da fonte-pai, com a consulta que o tipo do filtro permite (TGV-INS-001 e 002) (D1).
  Evidência: `cmj/transferegov/coleta/catalogo.py::CatalogoDeFontes.padrao`.
- TGV-MET-002 [implementado] Campos descartados: o endereço e o CEP das metas e das etapas das
  discricionárias (D4) e os dados bancários do executor das especiais (banco, agência, conta,
  dígitos e situação do dado bancário). Evidência:
  `cmj/transferegov/coleta/catalogo.py::CatalogoDeFontes`.
- TGV-MET-003 [implementado] A ligação vale em cadeia: a captura de detalhe de um detalhe guarda a
  captura de detalhe de que depende, como a etapa guarda a meta (TGV-INS-006). Evidência:
  `cmj/transferegov/coleta/detalhes.py::LigadorDeDetalhes.ligar_fonte`.
- TGV-MET-004 [implementado] O hash dos detalhes de uma captura inclui, de cada detalhe presente, a
  fonte, a chave, o hash e o hash dos detalhes dele. Ele é refeito de baixo para cima, na
  transação da unidade: a mudança numa etapa muda o hash da meta e o da captura principal, e a
  transferência é refeita (TGV-INS-007 e 026). Evidência: `cmj/transferegov/coleta/detalhes.py::LigadorDeDetalhes.ligar`, `cmj/transferegov/coleta/detalhes.py::LigadorDeDetalhes.refazer_hashes`.

### Registro unificado

- TGV-MET-020 [implementado] A meta e a etapa da transferência são registros derivados, apagados e
  refeitos inteiros a cada transformação da transferência, como os eventos (TGV-UNI-032) (D6).
  Evidência: `cmj/transferegov/models/m_unificado.py::MetaDaTransferencia`, `cmj/transferegov/models/m_unificado.py::EtapaDaTransferencia`, `cmj/transferegov/unificado/transformador.py::TransformadorDeCapturas.refazer_derivados`.
- TGV-MET-021 [implementado] Os campos da meta e da etapa são os da tabela "Campos da meta e da
  etapa": número, descrição, início, fim e valor. Na meta e na etapa, o que a fonte não traz fica
  vazio, e a conversão segue a TGV-UNI-003. Evidência: `cmj/transferegov/unificado/cronograma.py::Cronograma`, `cmj/transferegov/unificado/cronograma.py::CronogramaDasDiscricionarias`, `cmj/transferegov/unificado/cronograma.py::CronogramaDasEspeciais`, `cmj/transferegov/unificado/cronograma.py::CronogramaDoTed`.
- TGV-MET-022 [implementado] A etapa só tem período quando a fonte traz as duas datas. A etapa das
  parcerias com meses relativos fica sem período (D5). Evidência: `cmj/transferegov/unificado/cronograma.py::Cronograma.periodo`, `cmj/transferegov/unificado/cronograma.py::CronogramaDasParcerias`.
- TGV-MET-023 [implementado] Metas e etapas ficam na ordem do número da fonte, comparado como número
  quando é número e como texto quando não é, com desempate pela chave. Evidência:
  `cmj/transferegov/unificado/cronograma.py::OrdemDoNumero`.
- TGV-MET-024 [implementado] As metas e as etapas não entram no histórico campo a campo (D7). As
  versões delas continuam nas capturas, e o histórico só percorre as versões das fontes de detalhe
  que mudam os campos da transferência, como o instrumento (TGV-INS-025). Evidência: `cmj/transferegov/unificado/transformador.py::TransformadorDeCapturas.historico`, `cmj/transferegov/unificado/normalizadores.py::RegistroDeNormalizadores.fontes_do_historico`.
- TGV-MET-025 [implementado] O normalizador passa à versão 4, e a execução seguinte refaz todas as
  transferências (TGV-UNI-052). Evidência:
  `cmj/transferegov/unificado/normalizadores.py::RegistroDeNormalizadores`.

### Telas

- TGV-MET-040 [implementado] O dossiê tem a seção "Metas e etapas", quando há meta: uma tabela com
  número, descrição, período e valor de cada meta e, abaixo de cada uma, as etapas dela. Sem
  JavaScript, a mesma tabela vem no HTML. Evidência: `cmj/transferegov/services/s_telas.py::CronogramaDoDossie`, `_templates/v8/v8/partials/transferegov/dossie.html:73`, `_frontend/v8/src/modules/transferegov/componentes/DossieDaTransferencia.vue:213`.
- TGV-MET-041 [implementado] O Gantt do dossiê mostra, abaixo da linha da transferência, uma linha
  por meta e por etapa que tenha período, na ordem da TGV-MET-023, com a etapa sob a meta e o
  recuo de cada nível (D2 e D3). Evidência: `cmj/transferegov/services/s_telas.py::CronogramaDoDossie.linhas`, `_frontend/v8/src/modules/transferegov/componentes/DossieDaTransferencia.vue:439`.
- TGV-MET-042 [implementado] O JSON do dossiê leva as metas, cada uma com as etapas, e as linhas do
  cronograma no formato do Gantt (TGV-TEL-050). Evidência:
  `cmj/transferegov/services/s_telas.py::ServicoDasTelas.dossie`.
- TGV-MET-043 [implementado] O componente `LinhaDoTempo` aceita um `nivel` em cada linha (0, 1 ou 2),
  que recua o rótulo, sem conhecer o domínio (D3). Evidência: `_frontend/v8/src/componentes/LinhaDoTempo.vue:357`, `_frontend/v8/src/css/temas/oficial/dados.css:296`.

## Requisitos de segurança

- TGV-MET-060 [implementado] O lote não cria rota HTTP, tela nem rota na API gerada. As metas e as
  etapas saem só pelo dossiê, que exige a permissão de leitura (TGV-TEL-002) e o cookie da troca de portal
  (TGV-TEL-002), e os models novos seguem o serviço dos registros do app (TGV-COL-006). Item da
  varredura: 1. Evidência:
  `cmj/transferegov/services/s_registros.py::ServicoDeRegistroDoTransferegov`,
  `cmj/transferegov/models/m_unificado.py::MetaDaTransferencia`.
- TGV-MET-061 [implementado] Endereço, CEP e dados bancários não são guardados (TGV-MET-002), e a
  meta e a etapa não têm campo de pessoa. Itens da varredura: 2 e 5. Evidência: `cmj/transferegov/coleta/catalogo.py::CatalogoDeFontes`, `cmj/transferegov/models/m_unificado.py::MetaDaTransferencia`.
- TGV-MET-062 [implementado] A descrição da meta e da etapa é texto puro, nunca marcado como HTML
  seguro (TGV-ROT-022). Item da varredura: 4. Evidência: `_templates/v8/v8/partials/transferegov/dossie.html:73`.
- TGV-MET-063 [implementado] O dossiê lê as metas e as etapas de uma transferência num número fixo
  de consultas, qualquer que seja a quantidade delas. Item da varredura: 7. Evidência:
  `cmj/transferegov/services/s_telas.py::ServicoDasTelas.dossie`.

## Riscos de segurança

Nenhum risco encontrado nos itens 1 a 7 no legado alcançado (2026-12-03, por leitura do código):
o lote só toca o próprio app e a apresentação do componente de linha do tempo do v8.

## Dúvidas

- D1. Quais módulos entram. Opções:
  - (a) os cinco, com as nove fontes da tabela; o Gantt de segundo nível só desenha o que tem
    datas (discricionárias, parcerias e TED), e as metas do fundo a fundo e das especiais
    aparecem só na tabela do dossiê;
  - (b) só os três com datas, deixando o fundo a fundo e as especiais para depois.

  Recomendação: (a). O dossiê fica completo nos cinco módulos. As especiais custam cerca de 56
  chamadas por execução completa nos três municípios de desenvolvimento, uma por pai, e cabem no
  teto. Decisão (2026-12-03): (a).
- D2. Onde fica o Gantt de segundo nível. Opções:
  - (a) no dossiê: a linha da transferência e, abaixo, as metas e as etapas;
  - (b) também no explorador, abrindo uma transferência dentro do Gantt de portfólio.

  Recomendação: (a). O explorador tem centenas de linhas, e abrir uma no lugar pede outra leitura
  do servidor; isso cabe numa parte própria, se fizer falta. Decisão (2026-12-03): (a).
- D3. Como o Gantt distingue meta e etapa. Opções:
  - (a) um `nivel` genérico em cada linha do `LinhaDoTempo`, que recua o rótulo, e o rótulo diz
    "Meta 1" ou "Etapa 1.2";
  - (b) sem mudar o componente: só o rótulo distingue.

  Recomendação: (a). O recuo mostra a hierarquia sem ler o rótulo, e o componente continua sem
  domínio. Decisão (2026-12-03): (a).
- D4. Endereço e CEP das metas e etapas das discricionárias. Opções:
  - (a) descartar na captura;
  - (b) guardar sem mostrar, para um mapa futuro.

  Recomendação: (a). Em programas de habitação, o endereço pode ser o de uma família, e o
  município da transferência já está no registro. Um mapa, se vier, decide de novo. Decisão
  (2026-12-03): (a).
- D5. Etapas das parcerias com meses relativos. Opções:
  - (a) ficam na tabela, sem período e sem barra;
  - (b) calcular as datas a partir do início da vigência.

  Recomendação: (a), pela regra de não inventar data (TGV-UNI-003): a fonte não diz relativos a
  quê são os meses. Decisão (2026-12-03): (a).
- D6. Onde ficam as metas e as etapas. Opções:
  - (a) dois models derivados, a meta e a etapa da transferência, refeitos com ela;
  - (b) nenhum model: o dossiê lê as capturas na hora.

  Recomendação: (a). As telas leem só o registro unificado (TGV-ROT-006), e a leitura fica com
  consultas fixas. Decisão (2026-12-03): (a).
- D7. Histórico das metas. Opções:
  - (a) fora do histórico campo a campo, com as versões guardadas nas capturas;
  - (b) dentro, como mudanças da transferência.

  Recomendação: (a). Uma meta que muda de descrição ou de data encheria o histórico, e o histórico
  é dos campos da transferência (TGV-UNI-061). Decisão (2026-12-03): (a).

## Fora do escopo

- Gantt de segundo nível no explorador (D2).
- Localização das metas em mapa (D4).
- Itens do plano de aplicação (`plano-aplicado-detalhado`, `item-proposta`) e cronograma de
  desembolso: lote da execução financeira.
- Finalidade das especiais (`finalidade-especiais`) e indicadores de resultado das parcerias.
- Execução física das metas (percentual executado): não vem nestas fontes.
