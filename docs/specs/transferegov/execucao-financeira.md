# Transferegov: execução financeira (lote 6 da parte 4)

Status: implementado; as cinco dúvidas decididas em 2026-12-04 pela recomendação, por delegação do responsável
Última verificação: 2026-12-04 (commit `60bea3f79`)
Código principal: `cmj/transferegov/coleta/catalogo.py`, `cmj/transferegov/unificado/execucao.py`,
`cmj/transferegov/unificado/transformador.py`, `cmj/transferegov/services/s_telas.py`
Testes: `cmj/transferegov/tests/test_execucao.py`, `_frontend/v8/tests/transferegov/dossie.spec.js`
Quando ler: Antes de mexer nos valores de execução financeira ou nos lançamentos do dossiê.

Esta é a mini-spec do sexto e último lote de fontes de detalhe da parte 4 do `roteiro.md`: o
**dinheiro da transferência depois da aprovação**:
- quanto a União empenhou;
- quanto desembolsou ao recebedor;
- quanto o recebedor declarou ter executado;
- o saldo em conta.

Os valores ficam na transferência, para os painéis da parte 5. Os documentos que os compõem vão
para o dossiê.

Em 2026-12-04 o responsável delegou as decisões das dúvidas deste lote: cada uma foi tomada pela
recomendação e está registrada na seção Dúvidas.

Sondagem de 2026-12-04, na API real, com os três municípios de desenvolvimento:

- **Discricionárias:** o instrumento, já coletado (`instrumento.md`), traz o valor empenhado, o
  desembolsado e o saldo em conta do convênio, com a data de competência do saldo. Não há fonte
  de empenho nem de pagamento por proposta.
- **Parcerias:** os empenhos (`empenho-parceria`, 50 nos três municípios) e os documentos hábeis
  de transferência financeira (`documento-habil`, tipo "TF", 45) são da parceria, que é detalhe
  da proposta. Os filtros por `id_parceria` aceitam lista. O favorecido e o credor são o próprio
  recebedor (fundo municipal).
- **Fundo a fundo:** os empenhos (`empenhos`) e os relatórios de gestão (`relatorios-gestao`, com
  o valor executado declarado, parcial ou final, e a situação da análise) são do plano de ação; os
  filtros aceitam lista. O relatório tem textos livres (descritivo, resultados).
- **Especiais:** os empenhos (`empenhos-especiais`) e os relatórios de gestão
  (`relatorios-gestao-novos-especiais`) são do plano de ação; os filtros são inteiros, uma
  consulta por plano.
- **TED:** os valores estão em fontes de terceiro nível (itens das notas de crédito e das
  programações financeiras).
- Nenhum empenho da amostra é de anulação ou reforço: todos "Global" ou "Estimativo", enviados.

## Escopo

- App que recebe o código: `cmj.transferegov`.
- Coleta: seis fontes de detalhe no catálogo, com a máscara de dado pessoal nos textos dos
  relatórios de gestão.
- Registro unificado: quatro valores da execução na transferência, fora do histórico; um registro
  derivado novo, o lançamento financeiro da transferência; versão 8 do normalizador. Com
  migration.
- Telas: a seção "Execução financeira" no dossiê.
- Pontos de entrada: os mesmos das partes anteriores. Não há rota nova.
- Legado tocado: nenhum além do app.

### Fontes do lote

| Módulo | Fonte | Chave | Pai | Filtro | Consulta |
| --- | --- | --- | --- | --- | --- |
| Parcerias | `empenho-parceria` | `id_empenho_parceria` | `parceria` | `id_parceria` | Lote de até 100 |
| Parcerias | `documento-habil` | `id_documento_habil` | `parceria` | `id_parceria` | Lote de até 100 |
| Fundo a fundo | `empenhos` | `id_empenho` | `planos-acao` | `id_plano_acao` | Lote de até 100 |
| Fundo a fundo | `relatorios-gestao` | `id_relatorio_gestao` | `planos-acao` | `id_plano_acao` | Lote de até 100 |
| Especiais | `empenhos-especiais` | `id_empenho` | `planos-acao-especiais` | `id_plano_acao` | Uma por pai |
| Especiais | `relatorios-gestao-novos-especiais` | `id_relatorio_gestao_novo` | `planos-acao-especiais` | `id_plano_acao` | Uma por pai |

### Valores da execução

| Valor | Discricionárias (instrumento) | Parcerias | Fundo a fundo | Especiais |
| --- | --- | --- | --- | --- |
| Empenhado | `vl_empenhado_conv` | soma de `valor_empenho` | soma de `valor_empenho` | soma de `valor_empenho` |
| Desembolsado | `vl_desembolsado_conv` | soma de `vl_documento_habil` | (não há) | (não há) |
| Executado declarado | (não há) | (não há) | `valor_executado_relatorio_gestao` do relatório mais recente | `valor_executado_relatorio_gestao_novo` do relatório mais recente |
| Saldo em conta | `vl_saldo_conta` | (não há) | (não há) | (não há) |

### Lançamentos

| Tipo | Data | Número | Situação | Valor |
| --- | --- | --- | --- | --- |
| Empenho (parcerias) | `data_emissao` | `numero_empenho` | `nome_tipo_empenho` | `valor_empenho` |
| Desembolso (parcerias) | `dt_emissao` | `nr_documento_habil` | `in_situacao_dh` | `vl_documento_habil` |
| Empenho (fundo a fundo) | `data_emissao_empenho` | `numero_empenho` | `descricao_situacao_empenho` | `valor_empenho` |
| Relatório de gestão (fundo a fundo) | `data_relatorio_gestao` | `tipo_relatorio_gestao` | `situacao_relatorio_gestao` | `valor_executado_relatorio_gestao` |
| Empenho (especiais) | `data_emissao_empenho` | `numero_empenho` | `descricao_situacao_empenho` | `valor_empenho` |
| Relatório de gestão (especiais) | `data_relatorio_gestao_novo` | `tipo_relatorio_gestao_novo` | `situacao_relatorio_gestao_novo` | `valor_executado_relatorio_gestao_novo` |

## Regras

### Coleta

- TGV-FIN-001 [implementado] O catálogo ganha as fontes da tabela "Fontes do lote", cada uma depois
  da fonte-pai (D1). Evidência: `cmj/transferegov/coleta/catalogo.py::CatalogoDeFontes.padrao`.
- TGV-FIN-002 [implementado] Os textos livres dos relatórios de gestão do fundo a fundo passam pela
  máscara de dado pessoal na captura (TGV-JUS-003). Evidência:
  `cmj/transferegov/coleta/catalogo.py::CatalogoDeFontes`.

### Registro unificado

- TGV-FIN-020 [implementado] A transferência ganha os valores da tabela "Valores da execução":
  empenhado, desembolsado, executado declarado e saldo em conta. As somas são simples, dos
  documentos presentes da fonte, sem deduzir anulação; o que o módulo não tem fica vazio (D2).
  Evidência: `cmj/transferegov/models/m_unificado.py::Transferencia`, `cmj/transferegov/unificado/execucao.py::Execucao.soma`, `cmj/transferegov/unificado/execucao.py::ExecucaoDasDiscricionarias`.
- TGV-FIN-021 [implementado] Os valores da execução ficam fora do histórico campo a campo e são
  refeitos a cada transformação da transferência (D3). Evidência: `cmj/transferegov/unificado/transformador.py::TransformadorDeCapturas.preencher`, `cmj/transferegov/unificado/transformador.py::TransformadorDeCapturas`.
- TGV-FIN-022 [implementado] O lançamento financeiro da transferência é um registro derivado, com
  tipo, data, número, situação e valor, da tabela "Lançamentos", do mais recente para o mais
  antigo, os sem data no fim. Nenhum dado do favorecido ou do credor vai para ele (D3 e D4).
  Evidência: `cmj/transferegov/models/m_unificado.py::LancamentoDaTransferencia`, `cmj/transferegov/unificado/execucao.py::OrdemDosLancamentos`, `cmj/transferegov/unificado/transformador.py::TransformadorDeCapturas.gravar_lancamentos`.
- TGV-FIN-023 [implementado] O relatório de gestão mais recente é o de data mais recente, com
  desempate pela maior chave. Evidência:
  `cmj/transferegov/unificado/execucao.py::Execucao.mais_recente`.
- TGV-FIN-024 [implementado] O normalizador passa à versão 8, e a execução seguinte refaz todas as
  transferências (TGV-UNI-052). Evidência:
  `cmj/transferegov/unificado/normalizadores.py::RegistroDeNormalizadores`.

### Telas

- TGV-FIN-040 [implementado] O dossiê tem a seção "Execução financeira", quando há valor ou
  lançamento: os valores da execução, o percentual desembolsado do repasse, rotulado como
  calculado (D5), e a tabela dos lançamentos. Sem JavaScript, a mesma seção vem no HTML.
  Evidência: `cmj/transferegov/services/s_telas.py::ExecucaoDoDossie`, `_templates/v8/v8/partials/transferegov/dossie.html:37`, `_frontend/v8/src/modules/transferegov/componentes/DossieDaTransferencia.vue:137`.

## Requisitos de segurança

- TGV-FIN-060 [implementado] O lote não cria rota HTTP, tela nem rota na API gerada; os valores e os
  lançamentos saem só pelas telas da parte 3, que exigem a permissão de leitura (TGV-TEL-002) e o cookie da troca de
  portal (TGV-TEL-002), e o model novo segue o serviço dos registros do app (TGV-COL-006). Item da
  varredura: 1. Evidência:
  `cmj/transferegov/services/s_registros.py::ServicoDeRegistroDoTransferegov`,
  `cmj/transferegov/models/m_unificado.py::LancamentoDaTransferencia`.
- TGV-FIN-061 [implementado] Do favorecido e do credor, nada vai para a transferência nem para o
  lançamento, e os textos dos relatórios são mascarados na captura (D4). Itens da varredura: 2 e
  5. Evidência: `cmj/transferegov/unificado/execucao.py::LancamentoNormalizado`.
- TGV-FIN-062 [implementado] O dossiê lê os lançamentos de uma transferência num número fixo de
  consultas. Item da varredura: 7. Evidência:
  `cmj/transferegov/services/s_telas.py::ServicoDasTelas.dossie`.

## Riscos de segurança

Nenhum risco encontrado nos itens 1 a 7 no legado alcançado (2026-12-04, por leitura do código).

## Dúvidas

- D1. Quais módulos. Opções: (a) discricionárias (pelo instrumento), parcerias, fundo a fundo e
  especiais, com o TED fora; (b) também o TED, pelas fontes de terceiro nível. Recomendação: (a):
  o TED pediria três fontes encadeadas para dois termos em Jataí, e a execução dele é de crédito
  entre órgãos federais. Decisão (2026-12-04, pela recomendação, por delegação do responsável):
  (a).
- D2. Como somar. Opções: (a) somas simples dos documentos da fonte, sem deduzir anulação, com o
  tipo de cada documento no lançamento; (b) interpretar tipos de anulação e reforço.
  Recomendação: (a): a amostra não tem anulação, e deduzir sem ver o dado seria inventar regra
  (TGV-UNI-003). Decisão (2026-12-04, pela recomendação, por delegação do responsável): (a).
- D3. Onde ficam. Opções: (a) os valores como campos da transferência, fora do histórico, e os
  documentos como lançamentos derivados; (b) tudo em registros derivados. Recomendação: (a): os
  painéis da parte 5 somam e filtram pelos valores direto na transferência. Fora do histórico,
  porque cada desembolso encheria o histórico, e os lançamentos já contam essa história. Decisão
  (2026-12-04, pela recomendação, por delegação do responsável): (a).
- D4. Favorecido e credor. Opções: (a) fora da transferência e dos lançamentos; (b) no
  lançamento. Recomendação: (a): o favorecido é o próprio recebedor, e em outros casos pode ser
  pessoa. Decisão (2026-12-04, pela recomendação, por delegação do responsável): (a).
- D5. Percentual desembolsado. Opções: (a) calculado na tela, desembolsado sobre o repasse,
  rotulado como calculado (TGV-TEL-071); (b) campo gravado. Recomendação: (a). Decisão
  (2026-12-04, pela recomendação, por delegação do responsável): (a).

## Fora do escopo

- TED (D1).
- Pagamentos a fornecedores (subtransações, ordens de pagamento ao favorecido final, extratos):
  trazem dados de pessoas e de empresas que não são o recebedor.
- Interpretação de anulação e reforço de empenho (D2).
- Painéis de execução: parte 5.
