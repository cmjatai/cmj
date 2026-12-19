# Transferegov: justificativas e pareceres (lote 4 da parte 4)

Status: implementado; as seis dúvidas decididas pelo responsável em 2026-12-04, todas na recomendação
Última verificação: 2026-12-04 (commit `a9ed19122`)
Código principal: `cmj/transferegov/coleta/catalogo.py`, `cmj/transferegov/coleta/mascara.py`,
`cmj/transferegov/coleta/conteudo.py`, `cmj/transferegov/unificado/textos.py`,
`cmj/transferegov/unificado/transformador.py`, `cmj/transferegov/services/s_telas.py`
Testes: `cmj/transferegov/tests/test_justificativas.py`, `_frontend/v8/tests/transferegov/dossie.spec.js`
Quando ler: Antes de mexer em justificativas e pareceres ou no mascaramento de dado pessoal na
captura.

Esta é a mini-spec do quarto lote de fontes de detalhe da parte 4 do `roteiro.md`. São os textos
que dizem **por que** a transferência foi pedida e **o que a análise do órgão concluiu**:
- a justificativa da proposta: problema, público-alvo, resultados esperados;
- os pareceres das análises técnica, de mérito e financeira, com o resultado de cada uma.

Sondagem de 2026-12-04, na API real, com os três municípios de desenvolvimento:

- **Discricionárias:** a justificativa vem numa fonte própria (`justificativas-proposta`), uma por
  proposta: 263 das 269 de Jataí. O filtro `id_proposta` aceita lista. A justificativa tem em
  média 1.400 caracteres e chega a 5.000. Os outros campos (interesses recíprocos, público-alvo,
  problema, resultados, relação com os objetivos) chegam a 500. O campo de **capacidade técnica**
  é um atestado do proponente: em 12 deles há nome e CPF de quem assina, e em 4, telefone.
- **Parcerias:** o problema, o público-alvo, o resultado esperado e a relação com os objetivos já
  vêm na captura da proposta. A análise (`analise-proposta`) traz fase, resultado, tipos de
  análise e um parecer de cerca de 3.500 caracteres; 9 dos 61 pareceres têm um e-mail
  institucional.
- **Fundo a fundo:** o diagnóstico e os objetivos já vêm na captura do plano de ação. As análises
  (`planos-acao-analises`) trazem tipo, resultado, data e parecer. Os nomes e cargos dos
  responsáveis estão numa fonte à parte.
- **Especiais:** as análises do plano de trabalho (`planos-trabalho-analises-especiais`) trazem o
  órgão, a situação, o parecer e o valor reprovado. O filtro é inteiro, então vai uma consulta por
  plano de trabalho. O histórico da análise traz os nomes dos responsáveis.
- **TED:** a justificativa já vem na captura do plano de ação. As análises e os pareceres estão em
  duas fontes (`planos-acao-analises` e `planos-acao-pareceres`); há e-mail e telefone em alguns
  pareceres.
- **Custo:** cerca de 70 chamadas a mais numa execução completa dos três municípios de
  desenvolvimento, que hoje usa 295 das 500. Com Jataí só, perto de 20 a mais.

## Escopo

- App que recebe o código: `cmj.transferegov`.
- Coleta: seis fontes de detalhe no catálogo e a máscara de dado pessoal nos campos de texto do
  lote, aplicada na captura, antes do hash.
- Registro unificado: dois registros derivados novos, o texto e a análise da transferência,
  refeitos com ela; versão 6 do normalizador. Fica em `unificado/` e em
  `models/m_unificado.py`, com migration.
- Telas: as seções "Justificativa" e "Análises e pareceres" no dossiê. Ficam em
  `services/s_telas.py`, no template e na ilha do dossiê.
- Pontos de entrada: os mesmos das partes anteriores. Não há rota nova.
- Legado tocado: nenhum além do app.

### Fontes do lote

| Módulo | Fonte | Chave | Pai | Filtro | Consulta |
| --- | --- | --- | --- | --- | --- |
| Discricionárias | `justificativas-proposta` | `id_proposta` | `propostas` | `id_proposta` | Lote de até 100 |
| Parcerias | `analise-proposta` | `id_analise_proposta` | `proposta` | `id_proposta` | Lote de até 100 |
| Fundo a fundo | `planos-acao-analises` | `id_analise_plano_acao` | `planos-acao` | `id_plano_acao` | Lote de até 100 |
| Especiais | `planos-trabalho-analises-especiais` | `id_plano_trabalho_analise_pt` | `planos-trabalho-especiais` | `id_plano_trabalho` | Uma por pai |
| TED | `planos-acao-analises` | `id_analise` | `planos-acao` | `id_plano_acao` | Lote de até 100 |
| TED | `planos-acao-pareceres` | `id_parecer` | `planos-acao` | `id_plano_acao` | Lote de até 100 |

### Textos da transferência

| Tipo | Discricionárias (`justificativas-proposta`) | Parcerias (proposta) | Fundo a fundo (plano de ação) | TED (plano de ação) |
| --- | --- | --- | --- | --- |
| Justificativa | `justificativa` | (não há) | (não há) | `tx_justificativa_plano_acao` |
| Diagnóstico ou problema | `problema_a_ser_resolvido` | `ds_problema_proposta` | `diagnostico_plano_acao` | (não há) |
| Objetivos | `relacao_proposta_objetivos_pro` | `ds_relacao_proposta_objetivo_diretrizes` | `objetivos_plano_acao` | (não há) |
| Público-alvo | `publico_alvo` | `ds_publico_alvo_proposta` | (não há) | (não há) |
| Resultados esperados | `resultados_esperados` | `ds_resultado_esperado_proposta` | (não há) | (não há) |
| Interesses recíprocos | `caracterizacao_interesses_reci` | (não há) | (não há) | (não há) |

As especiais não têm texto de justificativa nestas fontes.

### Análises da transferência

| Campo | Parcerias | Fundo a fundo | Especiais | TED (análises) | TED (pareceres) |
| --- | --- | --- | --- | --- | --- |
| Data | `dh_analise_proposta` | `data_analise_plano_acao` | `data_analise_pt` | (não há) | `dt_data_parecer` |
| Tipo | `in_fase_analise` e os `tp_analise` de `tipos_analise` | `tipo_analise_plano_acao` | `nome_orgao_analise_pt` | (não há) | `tp_analise_parecer` |
| Resultado | `in_resultado_analise` | `tipo_resultado_analise_plano_acao` | `situacao_parecer_analise_pt` | `resultado_analise` | `resultado_parecer` |
| Parecer | `ds_parecer` | `parecer_analise_plano_acao` | `texto_parecer_analise_pt` | `tx_justificativa_analise` | `tx_parecer` |

## Regras

### Coleta

- TGV-JUS-001 [implementado] O catálogo ganha as fontes da tabela "Fontes do lote", cada uma depois
  da fonte-pai (D1). Evidência: `cmj/transferegov/coleta/catalogo.py::CatalogoDeFontes.padrao`.
- TGV-JUS-002 [implementado] O campo de capacidade técnica das justificativas das discricionárias é
  descartado na captura (D2). Evidência: `cmj/transferegov/coleta/catalogo.py::CatalogoDeFontes`.
- TGV-JUS-003 [implementado] Nos campos de texto do lote (as fontes novas e os campos de texto das
  tabelas acima que já vêm nas capturas principais), o CPF, o e-mail e o telefone escritos no
  texto são trocados por "[CPF omitido]", "[e-mail omitido]" e "[telefone omitido]" na captura,
  antes do hash: nada disso é guardado (D3). Evidência:
  `cmj/transferegov/coleta/mascara.py::MascaraDeDadosPessoais`,
  `cmj/transferegov/coleta/conteudo.py::ConteudoDaFonte.__init__`.

### Registro unificado

- TGV-JUS-020 [implementado] O texto e a análise da transferência são registros derivados, apagados
  e refeitos inteiros a cada transformação dela, como as metas (TGV-MET-020) (D4).
  Evidência: `cmj/transferegov/models/m_unificado.py::TextoDaTransferencia`, `cmj/transferegov/models/m_unificado.py::AnaliseDaTransferencia`, `cmj/transferegov/unificado/transformador.py::TransformadorDeCapturas.gravar_textos`.
- TGV-JUS-021 [implementado] Os textos são os da tabela "Textos da transferência", na ordem dela; o
  texto vazio não entra. Evidência: `cmj/transferegov/unificado/textos.py::Textos`.
- TGV-JUS-022 [implementado] As análises são as da tabela "Análises da transferência", da mais
  recente para a mais antiga, com as sem data no fim e desempate pela chave. Evidência: `cmj/transferegov/unificado/textos.py::Analises`, `cmj/transferegov/unificado/textos.py::OrdemDasAnalises`.
- TGV-JUS-023 [implementado] Os textos e as análises ficam fora do histórico campo a campo e fora
  do texto de busca (D5). Evidência:
  `cmj/transferegov/unificado/normalizadores.py::Normalizador.fontes_de_detalhe`,
  `cmj/transferegov/unificado/transformador.py::TransformadorDeCapturas.texto_de_busca`.
- TGV-JUS-024 [implementado] O normalizador passa à versão 6, e a execução seguinte refaz todas as
  transferências (TGV-UNI-052). Evidência:
  `cmj/transferegov/unificado/normalizadores.py::RegistroDeNormalizadores`.

### Telas

- TGV-JUS-040 [implementado] O dossiê tem a seção "Justificativa", quando há texto, com o rótulo e
  o texto de cada um, e a seção "Análises e pareceres", quando há análise, com a data, o tipo, o
  resultado e o parecer de cada uma, o parecer recolhido (D6). Sem JavaScript, as mesmas seções
  vêm no HTML. Evidência: `cmj/transferegov/services/s_telas.py::JustificativaDoDossie`, `_templates/v8/v8/partials/transferegov/dossie.html:16`, `_frontend/v8/src/modules/transferegov/componentes/DossieDaTransferencia.vue:108`.

## Requisitos de segurança

- TGV-JUS-060 [implementado] O lote não cria rota HTTP, tela nem rota na API gerada. Os textos saem
  só pelo dossiê, que exige a permissão de leitura (TGV-TEL-002) e o cookie da troca de portal (TGV-TEL-002), e os
  models novos seguem o serviço dos registros do app (TGV-COL-006). Item da varredura: 1.
  Evidência: `cmj/transferegov/services/s_registros.py::ServicoDeRegistroDoTransferegov`,
  `cmj/transferegov/models/m_unificado.py::TextoDaTransferencia`.
- TGV-JUS-061 [implementado] Os nomes e cargos dos responsáveis pelas análises (fundo a fundo e
  especiais) não são coletados, a capacidade técnica é descartada e CPF, e-mail e telefone no
  texto são mascarados na captura (TGV-JUS-002 e 003). Itens da varredura: 2 e 5.
  Evidência: `cmj/transferegov/coleta/catalogo.py::CatalogoDeFontes`,
  `cmj/transferegov/coleta/mascara.py::MascaraDeDadosPessoais`.
- TGV-JUS-062 [implementado] Os textos e os pareceres são texto puro, nunca marcados como HTML
  seguro, com as quebras de linha da fonte mostradas como texto (TGV-ROT-022). Item da varredura:
  4. Evidência: `_templates/v8/v8/partials/transferegov/dossie.html:19`.
- TGV-JUS-063 [implementado] O dossiê lê os textos e as análises de uma transferência num número
  fixo de consultas. Item da varredura: 7. Evidência:
  `cmj/transferegov/services/s_telas.py::ServicoDasTelas.dossie`.

## Riscos de segurança

Nenhum risco encontrado nos itens 1 a 7 no legado alcançado (2026-12-04, por leitura do código):
o lote só toca o próprio app. Fica um risco residual no conteúdo da fonte: um nome de pessoa
escrito no meio de um parecer não é detectável por padrão e passa pela máscara (D3).

## Dúvidas

- D1. Quais fontes entram. Opções:
  - (a) a justificativa das discricionárias, as análises e os pareceres dos outros quatro
    módulos e os textos que já vêm nas capturas principais, deixando de fora os responsáveis
    pelas análises (nomes e cargos de servidores);
  - (b) também os responsáveis.

  Recomendação: (a). Os nomes dos servidores não ajudam a acompanhar a transferência e são dado
  pessoal. Decisão (2026-12-04): (a).
- D2. Capacidade técnica das discricionárias. Opções:
  - (a) descartar na captura;
  - (b) guardar com o CPF e o telefone mascarados.

  Recomendação: (a). É um atestado do proponente sobre a própria equipe, com o nome de quem
  assina, e não diz por que a transferência foi pedida. Decisão (2026-12-04): (a).
- D3. Dado pessoal no texto livre. Opções:
  - (a) mascarar CPF, e-mail e telefone na captura, antes do hash, nos campos de texto do lote;
    nomes ficam, porque não há como detectá-los com segurança;
  - (b) mostrar como a fonte traz;
  - (c) não mostrar o texto dos pareceres, só a data, o tipo e o resultado.

  Recomendação: (a). Os textos dizem por que a transferência existe e o que o órgão concluiu, o
  que (c) perderia. Os contatos não acrescentam nada ao acompanhamento. Mascarar antes do hash faz
  com que nada disso seja guardado, nem nas versões. As capturas principais com texto mascarado
  ganham uma versão nova uma vez. Decisão (2026-12-04): (a).
- D4. Onde ficam os textos e as análises. Opções:
  - (a) dois registros derivados, o texto e a análise da transferência, refeitos com ela;
  - (b) campos de texto na própria transferência.

  Recomendação: (a). Os módulos têm conjuntos diferentes de textos e várias análises por
  transferência. Decisão (2026-12-04): (a).
- D5. Busca. Opções:
  - (a) os textos fora da busca, por ora;
  - (b) dentro.

  Recomendação: (a). Os textos longos pesam no índice de trigramas da busca, e o objeto, que já
  está na busca, resume a transferência. Pode entrar depois, com medição. Decisão (2026-12-04): (a).
- D6. Pareceres longos no dossiê. Opções:
  - (a) recolhidos, cada um abrindo pelo título (data, tipo e resultado), o mais recente
    primeiro;
  - (b) todos abertos.

  Recomendação: (a). Um parecer das parcerias tem cerca de 3.500 caracteres, e há transferência
  com seis pareceres. Decisão (2026-12-04): (a).

## Fora do escopo

- Responsáveis pelas análises (D1).
- Textos na busca (D5).
- Histórico das análises das especiais (`plano-trabalho-analise-historico-especiais`), com os
  nomes dos responsáveis.
- Indicadores de resultado das parcerias (`proposta-resultado-indicador`).
- Solicitações de ajuste do plano de trabalho das discricionárias (`solicitacao-ajuste-pt`).
