# Transferegov: registro unificado

Status: implementado; regras acordadas pelo responsável em 2026-12-03, com as sete dúvidas decididas
Última verificação: 2026-12-03 (commit `baa569337`)
Código principal: `cmj/transferegov/unificado/`, `cmj/transferegov/models/m_unificado.py`,
`cmj/transferegov/services/s_unificado.py`
Testes: `cmj/transferegov/tests/`
Quando ler: Antes de mexer no registro único da transferência, nas situações, na linha do tempo ou
no histórico.

Esta é a mini-spec da parte 2 do `roteiro.md`. A parte 1 guarda o que cada fonte devolveu, do
jeito que veio. Esta parte transforma as capturas num registro só para os cinco módulos, a
**transferência**. Ela tem campos tipados, as segmentações que as telas vão filtrar
(TGV-ROT-013), a situação normalizada, os eventos da linha do tempo e o histórico campo a campo.
As telas, o Gantt e a API do portal leem dela (TGV-ROT-006). Não há tela nesta parte.

O mapeamento campo a campo saiu de duas fontes:

- as capturas de Jataí no banco de desenvolvimento (2026-12-03);
- os registros já normalizados do painel que inspirou o app, de 20/11/2026.

Cruzados pelo id de origem, os 263 registros das discricionárias e os registros dos outros
quatro módulos do painel foram todos achados nas capturas. Depois de implementada, a parte foi
conferida contra o painel em Jataí (banco de desenvolvimento, 2026-12-03). A situação normalizada
e a soma dos repasses bateram registro a registro nas discricionárias, especiais, parcerias e
fundo a fundo. A exceção são os 2 TED do painel, que ele marca em execução a partir de outra
fonte, o termo de execução, que é lote da parte 4. Onde o painel usou um campo que não
diz o que o nome dele promete, esta spec diverge e diz por quê (dúvidas D6 e D7).

## Escopo

- App que recebe o código: `cmj.transferegov`, com um pacote novo `unificado/`
  (normalizadores, mapas de situação e de recebedor, eventos e histórico), os models em
  `models/m_unificado.py` e o serviço em `services/s_unificado.py`.
- Pontos de entrada: a mesma execução da coleta, depois da aplicação de cada unidade, e uma opção
  nova do command para refazer o registro unificado. Não há rota HTTP nem tela.
- Legado tocado: nenhum além do próprio app.

## Conceitos

| Conceito | O que é |
| --- | --- |
| Fonte de transferência | A fonte cuja captura vira uma transferência (tabela abaixo) |
| Transferência | O registro unificado de uma captura de fonte de transferência |
| Normalizador | A peça que transforma o conteúdo de uma fonte nos campos da transferência |
| Situação normalizada | Uma das situações comuns aos cinco módulos (TGV-UNI-020) |
| Tipo de recebedor | Município, fundo municipal, entidade, órgão federal ou outro |
| Evento | Um marco ou um período da linha do tempo de uma transferência |
| Mudança | A troca do valor de um campo da transferência entre duas versões da captura |

### Fontes de transferência e campos

O beneficiário das especiais não é transferência: é o ente que recebe, e dá contexto aos planos.

| Campo | Discricionárias (`propostas` e `propostas-canceladas`) | Parcerias (`proposta`) | Fundo a fundo (`planos-acao`) | Especiais (`planos-acao-especiais`) | TED (`planos-acao`) |
| --- | --- | --- | --- | --- | --- |
| número | `nr_proposta` | (não há) | `codigo_plano_acao` | `codigo_plano_acao` | `codigo_plano_acao` |
| recebedor | `nm_proponente` | `nm_ente_recebedor` | `nome_fundo_vinculado_plano_acao` ou `nome_ente_recebedor_plano_acao` | o beneficiário da unidade | `unidade_descentralizada` |
| órgão | `desc_orgao_sup` | (não há) | `nome_orgao_repassador_plano_acao` | (não há) | `descentralizada_sup` |
| programa | (lote de programas da parte 4) | (não há) | `nome_fundo_repassador_plano_acao` | `descricao_programacao_orcamentaria_plano_acao` | (não há) |
| modalidade | `modalidade` | (não há) | (não há) | `modalidade_plano_acao` | (não há) |
| objeto | `objeto_proposta` | `ds_objeto` | `objetivos_plano_acao` | `descricao_programacao_orcamentaria_plano_acao` | `tx_objeto_plano_acao` |
| situação na fonte | `sit_proposta` (o mapa lê `sit_proposta_grupo`, D1) | `situacao_proposta` | `situacao_plano_acao` | `situacao_plano_acao` | `tx_situacao_plano_acao` |
| parlamentar e emenda | (lote da parte 4) | (lote da parte 4) | (não há) | `nome_parlamentar_emenda_plano_acao` e `numero_emenda_parlamentar_plano_acao` | (não há) |
| ano | `ano_prop` | `ano_proposta` | (do início da vigência) | `ano_plano_acao` | `aa_ano_plano_acao` |
| valor global | `vl_global_prop` | `vl_total_planejamento_gastos` | `valor_total_plano_acao` | custeio + investimento | `vl_total_plano_acao` |
| valor de repasse | `vl_repasse_prop` | `vl_total_planejamento_gastos` | `valor_total_repasse_plano_acao` | custeio + investimento | `vl_total_plano_acao` |
| contrapartida | `vl_contrapartida_prop` | (não há) | `valor_recursos_proprios_plano_acao` | (não há) | (não há) |
| envio | `dia_proposta` | `dt_proposta` | (não há, D7) | (não há, D7) | (não há, D7) |
| resultado da análise | `data_analise_pb` | (não há) | (não há) | (não há) | (não há) |
| celebração ou aceite | `data_event_celebracao` (D6) | (não há) | (não há) | `data_aceite_plano_acao` | (não há) |
| vigência | `dia_inic_vigencia_proposta` a `dia_fim_vigencia_proposta` | (não há) | `data_inicio_vigencia_plano_acao` a `data_fim_vigencia_plano_acao` | (não há) | `dt_inicio_vigencia` a `dt_fim_vigencia` |

## Regras

### Registro

- TGV-UNI-001 [implementado] Cada captura de fonte de transferência tem uma transferência, única por
  captura e garantida pelo banco. A captura do beneficiário das especiais não tem. Evidência: `cmj/transferegov/models/m_unificado.py::Transferencia`, `cmj/transferegov/unificado/normalizadores.py::RegistroDeNormalizadores`.
- TGV-UNI-002 [implementado] A transferência guarda o módulo, a fonte, a chave de origem e as
  segmentações, que são campos indexados: UF, município, tipo de recebedor, recebedor, órgão,
  programa, modalidade, situação na fonte, situação normalizada, parlamentar, emenda e ano.
  Evidência: `cmj/transferegov/models/m_unificado.py::Transferencia`,
  `cmj/transferegov/models/m_unificado.py::Transferencia.Meta`.
- TGV-UNI-003 [implementado] Os valores ficam em decimal e as datas em data. O que a fonte não traz
  fica vazio, nunca zero nem data inventada: "não informado" é diferente de zero.
  Evidência: `cmj/transferegov/unificado/conversao.py::ConversorDaFonte`,
  `cmj/transferegov/unificado/conversao.py::CamposNormalizados`.
- TGV-UNI-004 [implementado] A transferência guarda o hash da captura de onde veio e a versão do
  normalizador que a montou. Evidência: `cmj/transferegov/unificado/transformador.py::TransformadorDeCapturas.preencher`.
- TGV-UNI-005 [implementado] A transferência de uma captura ausente da fonte fica marcada como
  ausente, desde a mesma data, e nunca é apagada. Evidência:
  `cmj/transferegov/unificado/transformador.py::TransformadorDeCapturas.preencher`.

### Normalização

- TGV-UNI-010 [implementado] Cada fonte de transferência tem um normalizador, escolhido por um
  registro de normalizadores, que faz o mapeamento da tabela acima. Evidência: `cmj/transferegov/unificado/normalizadores.py::Normalizador`, `cmj/transferegov/unificado/normalizadores.py::RegistroDeNormalizadores`.
- TGV-UNI-011 [implementado] Valor que não se converte (data inválida, número em texto quebrado) fica
  vazio, e a transferência anota o campo que não se converteu. A transformação não falha por
  isso. Evidência: `cmj/transferegov/unificado/conversao.py::ConversorDaFonte.__init__`,
  `cmj/transferegov/unificado/conversao.py::ConversorDaFonte.data`.
- TGV-UNI-012 [implementado] Vigência com início depois do fim é guardada como veio e marcada como
  inconsistente. Nada é corrigido em silêncio. Evidência:
  `cmj/transferegov/unificado/normalizadores.py::Normalizador.normalizar`.
- TGV-UNI-013 [implementado] O valor das especiais é a soma de custeio e investimento. Evidência: `cmj/transferegov/unificado/normalizadores.py::NormalizadorDeEspecial.extrair`.

### Situação e recebedor

- TGV-UNI-020 [implementado] A situação normalizada é uma destas: cadastrada, em análise, em
  complementação, aprovada, aceita, em execução, rejeitada, cancelada ou outra. O mapa de cada
  módulo leva o texto da fonte, comparado sem acento, sem maiúsculas e sem a diferença entre
  espaço e sublinhado, à situação normalizada (D1). O lote do instrumento acrescentou quatro, da
  prestação de contas (`instrumento.md`, TGV-INS-022). Evidência: `cmj/transferegov/unificado/situacao.py::MapaDeSituacao`, `cmj/transferegov/unificado/normalizadores.py::NormalizadorDeProposta.situacao`.
- TGV-UNI-021 [implementado] Texto de situação fora do mapa vira "outra", e o `--relatorio` lista os
  textos sem mapa, com a quantidade de cada um. Evidência: `cmj/transferegov/unificado/situacao.py::MapaDeSituacao.normalizar`, `cmj/transferegov/coleta/relatorio.py::RelatorioDaColeta.linhas_das_situacoes_sem_mapa`.
- TGV-UNI-022 [implementado] As propostas da fonte de canceladas têm a situação normalizada
  "cancelada", seja qual for o texto. Evidência:
  `cmj/transferegov/unificado/normalizadores.py::NormalizadorDeCancelada.situacao`.
- TGV-UNI-023 [implementado] O tipo de recebedor é decidido por regras de cada módulo, pela natureza
  jurídica e pelo nome (D2). O que nenhuma regra decide vira "outro". Evidência: `cmj/transferegov/unificado/recebedor.py::ClassificadorPorRegras`, `cmj/transferegov/unificado/recebedor.py::ClassificadoresDeRecebedor`.

### Linha do tempo

- TGV-UNI-030 [implementado] Os eventos de uma transferência saem das datas dela:
  - envio, resultado da análise e celebração ou aceite são marcos de uma data, e o lote do
    instrumento acrescentou a assinatura e o prazo da prestação de contas (TGV-INS-024);
  - a vigência é um período.

  Todo evento diz que a origem dele é a fonte. Evidência: `cmj/transferegov/unificado/eventos.py::MontadorDeEventos.eventos`.
- TGV-UNI-031 [implementado] Quando a transferência não tem fim de vigência, um evento de fim
  projetado sai da data de resultado ou, sem ela, do envio mais 180 dias, e diz que a origem dele
  é estimada (D3). Evidência:
  `cmj/transferegov/unificado/eventos.py::MontadorDeEventos.fim_projetado`.
- TGV-UNI-032 [implementado] Os eventos de uma transferência são refeitos inteiros a cada mudança
  dela: são derivados, e não guardam histórico próprio. Evidência: `cmj/transferegov/unificado/transformador.py::TransformadorDeCapturas.refazer_derivados`.

### Histórico

- TGV-UNI-040 [implementado] Cada troca de valor de um campo da transferência entre duas versões
  consecutivas da captura vira uma mudança. A mudança guarda o campo, o valor anterior, o valor
  novo, a data da versão nova e a versão (D5). Evidência: `cmj/transferegov/unificado/historico.py::ComparadorDeCampos.diferencas`, `cmj/transferegov/unificado/transformador.py::TransformadorDeCapturas.historico`.
- TGV-UNI-041 [implementado] A primeira versão não gera mudança: o registro só nasce.
  Evidência: `cmj/transferegov/unificado/transformador.py::TransformadorDeCapturas.historico`.
- TGV-UNI-042 [implementado] O histórico é reconstruído a partir das versões das capturas: a primeira
  transformação de uma captura percorre todas as versões dela, em ordem. Assim, o histórico conta
  desde a primeira carga da parte 1, mesmo que esta parte chegue à produção depois
  (TGV-ROT-005). Evidência:
  `cmj/transferegov/unificado/transformador.py::TransformadorDeCapturas.transformar`,
  `cmj/transferegov/unificado/transformador.py::TransformadorDeCapturas.historico`.

### Execução

- TGV-UNI-050 [implementado] Depois de aplicar as capturas de uma unidade, na mesma transação, a
  coleta transforma as capturas novas, as alteradas e as que mudaram de presente para ausente, ou
  o contrário. Evidência: `cmj/transferegov/coleta/unidade.py::ColetaDaUnidade.executar`,
  `cmj/transferegov/coleta/unidade.py::ColetaDaUnidade.transformar`.
- TGV-UNI-051 [implementado] A transformação é incremental: só refaz a transferência cujo hash de
  captura ou versão do normalizador mudou. Evidência:
  `cmj/transferegov/unificado/transformador.py::TransformadorDeCapturas.pendentes`.
- TGV-UNI-052 [implementado] Quando a versão do normalizador sobe, a execução seguinte refaz as
  transferências da versão antiga, e com elas os eventos e o histórico. A falha dessa
  transformação fica registrada na execução, que termina como concluída com falhas, sem cair.
  `--refazer-unificado` no command faz o mesmo sob pedido, sem chamar a API. Evidência: `cmj/transferegov/services/s_coleta.py::ServicoDeColeta.transformar_pendentes`, `cmj/transferegov/services/s_unificado.py::ServicoDoRegistroUnificado.refazer`, `cmj/transferegov/management/commands/transferegov_coletar.py::Command.acao_refazer_unificado`.
- TGV-UNI-053 [implementado] A transformação grava em lote, sem os sinais globais, como a coleta
  (TGV-COL-054). O resultado da unidade conta as transferências criadas e alteradas.
  Evidência: `cmj/transferegov/unificado/transformador.py::TransformadorDeCapturas.transformar`,
  `cmj/transferegov/unificado/transformador.py::TransformadorDeCapturas.refazer_derivados`.

## Requisitos de segurança

- TGV-UNI-060 [implementado] A parte não cria rota HTTP, tela nem rota na API gerada. Os registros
  novos seguem o serviço dos registros do app: ninguém grava por usuário, e lê quem tem a permissão de
  leitura do model (TGV-COL-006). Item da varredura: 1. Evidência: `cmj/transferegov/services/s_registros.py::ServicoDeRegistroDoTransferegov`, `cmj/transferegov/models/m_unificado.py::Transferencia`.
- TGV-UNI-061 [implementado] A transferência não tem campo de contato, e o recebedor é sempre uma
  pessoa jurídica: ente, fundo, entidade ou órgão. O histórico só registra campos da
  transferência, nunca o conteúdo cru da captura. Itens da varredura: 2 e 5.
  Evidência: `cmj/transferegov/models/m_unificado.py::Transferencia`,
  `cmj/transferegov/unificado/historico.py::ComparadorDeCampos`.
- TGV-UNI-062 [implementado] Texto da fonte (objeto, recebedor, programa) é texto puro, nunca marcado
  como HTML seguro (TGV-ROT-022). Item da varredura: 4. Evidência:
  `cmj/transferegov/tests/test_arquitetura.py::test_nenhum_texto_marcado_como_html_seguro`.
- TGV-UNI-063 [implementado] Refazer o registro unificado não chama a API e tem custo limitado ao
  volume das capturas da abrangência. Item da varredura: 7. Evidência:
  `cmj/transferegov/services/s_unificado.py::ServicoDoRegistroUnificado.refazer`.

## Riscos de segurança

Nenhum risco encontrado nos itens 1 a 7 no legado alcançado (2026-12-03, por leitura do código):
a parte só lê as capturas do próprio app.

## Dúvidas

- D1. Mapa da situação normalizada (TGV-UNI-020). O painel do especialista usou este mapa, visto
  nos dados dele:
  - discricionárias: "Aprovados" vira aprovada; "Rejeitados", "Rejeitados por Impedimento
    técnico" e "Eliminada em Chamamento Público" viram rejeitada; "Enviado para Análise", "em
    Análise" e as variações com "Complementado Enviado para Análise" viram em análise; "em
    Complementação" vira em complementação; "Cadastrados" vira cadastrada;
  - especiais: "CIENTE" vira aceita;
  - parcerias: "Aprovada" vira aprovada;
  - fundo a fundo: "AUTORIZADO" vira aprovada e "EM COMPLEMENTACAO" vira em complementação.

  Nas discricionárias, a fonte já traz o grupo da situação (`sit_proposta_grupo`): Aprovadas,
  Rejeitadas, Em Análise pelo Órgão Concedente, Cadastradas e Em Complementação. Em Jataí, as
  contas batem com o painel (85 aprovadas, 76 rejeitadas). Mapear os 5 grupos é mais firme que
  mapear cada texto, que a fonte pode reescrever.

  Opções: (a) mapa no código: nas discricionárias, pelo grupo; nos outros módulos, pelo texto,
  completando com os textos novos (TED: "APROVADO", "REJEITADO" e "EM_ELABORACAO", que viraria
  cadastrada), e validar com o especialista; (b) mapa no banco, editável por tela, que só existe
  na parte 3. Recomendação: (a). Os textos sem mapa ficam visíveis no relatório (TGV-UNI-021).
  Decisão (2026-12-03): (a). Na implementação entraram dois textos que o painel não tinha:
  "IMPEDIDO", das especiais, vira rejeitada, como os "Rejeitados por Impedimento técnico" das
  discricionárias; e "EM_ELABORACAO", do TED, vira cadastrada. O responsável deu o aval aos dois
  em 2026-12-03.
- D2. Regras do tipo de recebedor (TGV-UNI-023). Proposta:
  - discricionárias e parcerias: pela natureza jurídica e pelo nome. Nas discricionárias, a
    natureza "Administração Pública Municipal" cobre também o Fundo Municipal de Saúde, que o nome
    separa. Município vira município, fundo público vira fundo municipal, organização da
    sociedade civil, fundação privada e cooperativa viram entidade, e administração federal vira
    órgão federal;
  - fundo a fundo: fundo municipal;
  - especiais: município;
  - TED: órgão federal.

  Opções: (a) essas regras; (b) só município e "outros", sem detalhar. Recomendação: (a), que é
  o que o filtro por tipo de recebedor pede. Decisão (2026-12-03): (a).
- D3. Fim projetado (TGV-UNI-031). O painel desenha uma barra até o envio mais 180 dias quando
  não há fim de vigência. Opções: (a) guardar o evento projetado aqui, marcado como estimado;
  (b) deixar a projeção para o desenho da tela, na parte 3; (c) não projetar. Recomendação: (a):
  o Gantt e os alertas leem o mesmo dado, e a marca "estimada" segue o TGV-ROT-024. Decisão (2026-12-03):
  (a).
- D4. Busca textual (número, objeto, recebedor, órgão, parlamentar). Opções: (a) na parte 3, com
  a tela que a usa; (b) já nesta parte, com o campo de busca e o índice de trigramas.
  Recomendação: (a), para não criar índice sem consulta. Decisão (2026-12-03): (a).
- D5. O que entra no histórico (TGV-UNI-040). Opções: (a) só os campos da transferência; (b)
  também os campos crus da captura, que mudam por motivos técnicos (conta bancária, códigos
  internos) e enchem o histórico de ruído. Recomendação: (a). As versões cruas continuam
  guardadas na parte 1. Decisão (2026-12-03): (a).
- D6. Data de celebração das discricionárias. O painel chamou de "assinatura" o campo
  `data_event_celebracao`, mas a assinatura do convênio está no instrumento (`dia_assin_conv`),
  que é do lote da parte 4. Opções: (a) chamar de "celebração" aqui, e a assinatura entra com o
  instrumento; (b) chamar de assinatura desde já. Recomendação: (a). Decisão (2026-12-03): (a).
- D7. Envio do fundo a fundo, das especiais e do TED. O painel usou o início da vigência, ou o
  aceite, como data de envio. Opções: (a) deixar o envio vazio quando a fonte não o traz, e a
  linha do tempo começa na vigência ou no aceite; (b) repetir o painel. Recomendação: (a), pela
  regra de não inventar data (TGV-UNI-003). Decisão (2026-12-03): (a).

## Fora do escopo

- Telas, Gantt, filtros e busca (parte 3).
- Parlamentar e emenda das discricionárias e das parcerias, que vêm das fontes de emenda (lote da
  parte 4).
- Assinatura, publicação e prestação de contas do convênio (lote do instrumento, parte 4).
