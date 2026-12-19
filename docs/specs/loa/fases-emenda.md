# LOA: fases da emenda

Status: implementado
Última verificação: 2026-11-19 (commit `9a51c6f0a`); evidências de linha conferidas em 2026-11-20
(commit `fa949f70d`); LOA-FASE-073 em 2026-12-07 (commit `9b6b2a81d`)
Código principal: `cmj/loa/models/m_emendaloa.py`, `cmj/loa/views/v_emendaloa.py`,
`cmj/loa/forms/f_emendaloa.py`, `cmj/loa/models/m_agrupamento.py`, `cmj/api/loa/views/`,
`cmj/loa/services/s_emendaloa.py`, `cmj/loa/services/s_emendaloaregistrocontabil.py`
Testes: `cmj/loa/tests/test_fases_emenda.py` (`python -m pytest cmj/loa/tests -m spec`)
Quando ler: Antes de mexer nas fases da emenda.

As regras `[observado]` descrevem o comportamento atual, obtido por leitura do código, sem executar
os fluxos. As regras de negócio confirmadas em 2026-11-19 estão em "Regras acordadas": `[acordado]`
indica que o código já atendia, `[desejado]` indica que ele ainda precisa mudar e `[implementado]`
indica uma regra `[desejado]` já corrigida e coberta por teste. Quando uma regra `[observado]`
conflitar com uma delas, vale a regra acordada: várias regras observadas descrevem o código anterior à
implementação.

## Ordem de implementação

**Os testes vêm antes de qualquer correção.** Não altere código de produção para atender às regras
`[desejado]` antes de concluir a etapa 1.

1. **Testes:** escreva testes para as regras `[acordado]` e `[desejado]`, ligados aos IDs com
   `@pytest.mark.spec("LOA-FASE-NNN")`. O marker precisa ser registrado no `pyproject.toml`, porque o
   projeto usa `--strict-markers`. Testes de `[acordado]` devem passar. Testes de `[desejado]` devem
   falhar, mostrando a divergência atual. Comece por inclusão em agrupamento (LOA-FASE-058 a 060),
   cancelamento de coletiva (056 e 057) e dono da coletiva (064), e siga para as transições e permissões.
2. **Revisão:** apresente o resultado dos testes antes de iniciar as correções.
3. **Implementação:** corrija uma regra ou um grupo pequeno de regras por vez, até o teste passar, e
   marque cada uma como `[implementado]`.

## Escopo

Valores de `EmendaLoa.fase`, transições, histórico e efeitos da fase sobre edição, registro contábil,
agrupamento e proposição.

## Fases

| Valor | Constante | Rótulo |
| --- | --- | --- |
| -10 | `TRANSFORMADA_EM_COLETIVA` | Transformada em Emenda Coletiva |
| 10 | `PROPOSTA` | Proposta Legislativa |
| 12 | `PROPOSTA_LIBERADA` | Proposta Liberada para Edição Contábil |
| 15 | `EDICAO_CONTABIL` | Em edição pela Contabilidade |
| 17 | `LIBERACAO_CONTABIL` | Liberado pela Contabilidade e/ou Aguardando Protocolo |
| 20 | `EM_TRAMITACAO` | Matéria protocolada, em tramitação |
| 25 | `APROVACAO_LEGISLATIVA` | Aprovada no Processo Legislativo |
| 30 | `APROVACAO_LEGAL` | Aprovada |
| 40 | `IMPEDIMENTO_TECNICO` | Impedimento Técnico |
| 50 | `EMENDA_REDEFINIDA` | Emenda Redefinida/Sanada |
| 60 | `EMENDA_EM_EXECUCAO` | Em Execução |
| 99 | `EMENDA_FINALIZADA` | Finalizada |

Evidência: `cmj/loa/models/m_emendaloa.py::EmendaLoa`.

## Regras acordadas

### Princípio geral

- LOA-FASE-050 [implementado] O servidor aplica toda regra de fase. Controles do JavaScript ou da tela
  só orientam o usuário, e uma requisição que tente contorná-los é negada. As transições manuais passam
  por `EmendaLoa.transicao_permitida` e `EmendaLoa.criacao_permitida`
  (`cmj/loa/models/m_emendaloa.py::EmendaLoa`), usadas pela API e pelo formulário.

### Quem muda cada fase

- LOA-FASE-051 [implementado] O autor só cria emenda na fase 10. Evidência: o formulário limita o select
  e valida em `clean()` (`cmj/loa/forms/f_emendaloa.py::EmendaLoaForm.__init__`,
  `cmj/loa/forms/f_emendaloa.py::EmendaLoaForm.clean`), e o POST da API recusa outra fase
  (`cmj/api/loa/views/emendaloa.py::EmendaLoaViewSet.create`).
- LOA-FASE-052 [implementado] O autor pode mudar manualmente de 10 para 12 na edição e voltar de 12 para
  10 enquanto o editor contábil não capturar a emenda (12 → 15). Outras transições do autor são
  recusadas pelo PATCH (`cmj/api/loa/views/emendaloa.py::EmendaLoaViewSet.update`) e pelo
  formulário.
- LOA-FASE-053 [implementado] O editor contábil (`emendaloa_full_editor`, sem ser superusuário) faz as
  transições 12 → 15, 12 → 17, 15 → 17 e 17 → 15. O Operador da LOA segue LOA-FASE-065. Quem é editor
  contábil e operador de autor soma as duas listas. Evidência: `TRANSICOES_EDITOR_CONTABIL`
  (`cmj/loa/models/m_emendaloa.py::EmendaLoa`), aplicada no PATCH e no `clean()` do formulário.
- LOA-FASE-054 [implementado] O sistema muda para 20 ao incorporar a proposição associada à emenda na
  matéria (`sapl/materia/forms.py::ConfirmarProposicaoForm.save`, sem teste: ver P2). Manualmente,
  só superusuário e Operador da LOA podem escolher essa fase: nenhuma lista de transições de autor
  ou editor chega a 20.
- LOA-FASE-055 [implementado] Emenda já na fase 20 ou superior só é movimentada por superusuário ou
  Operador da LOA. A tela bloqueia os demais ao abrir a edição acima de 17
  (`cmj/loa/views/v_emendaloa.py::EmendaLoaCrud.UpdateView.get`), e o PATCH e o formulário recusam a
  transição.
- LOA-FASE-073 [implementado] O editor contábil não altera a emenda na fase 20 ou acima (D16 e
  D17 de `docs/specs/loa/edicao-agrupamento.md`). Editor contábil, aqui, é quem tem
  `emendaloa_full_editor` sem as permissões do Operador da LOA; o Operador da LOA e o
  superusuário seguem LOA-FASE-065. A regra fica em `EmendaLoaService.travada_na_tramitacao` e
  vale em:
  - a tela de edição, no GET e no POST, que voltam ao detalhe com o aviso "A Emenda está na fase
    "<fase>". Só o Operador da LOA a altera.";
  - o PATCH da API e suas actions (LOA-EMD-005), com ou sem matéria vinculada, que respondem 403
    pela permissão de `EmendaLoaService.pode_editar`;
  - a inclusão, a alteração e a exclusão de registros contábeis da emenda, que respondem 400 com
    o aviso, pelo serviço do registro (`EmendaLoaRegistroContabilService`, que adere ao contrato
    de `docs/specs/servico/contrato.md`). Exceção a LOA-FASE-068.
  - Evidência: `cmj/loa/services/s_emendaloa.py::EmendaLoaService.pode_editar`,
    `cmj/loa/services/s_emendaloa.py::EmendaLoaService`,
    `cmj/loa/services/s_emendaloaregistrocontabil.py::EmendaLoaRegistroContabilService`,
    `cmj/loa/views/v_emendaloa.py::EmendaLoaCrud.UpdateView`,
    `cmj/loa/views/v_emendaloa.py::EmendaLoaCrud.UpdateView.get`,
    `cmj/api/loa/views/emendaloaregistrocontabil.py::EmendaLoaRegistroContabilViewSet.perform_destroy`.
- LOA-FASE-062 [implementado] O superusuário usa a mesma tela de edição do autor, sem limitação das fases
  no select. Evidência: `cmj/loa/forms/f_emendaloa.py::EmendaLoaForm.__init__`,
  `cmj/loa/views/v_emendaloa.py::EmendaLoaCrud.UpdateView`.
- LOA-FASE-063 [implementado] O editor contábil pode devolver para a fase 10, pelo botão "Devolver para
  correção", emendas nas fases 15 ou 17, exceto a coletiva (LOA-FASE-072). A emenda devolvida sai do
  agrupamento em que estiver (LOA-AGR-100 de `docs/specs/loa/edicao-agrupamento.md`). Evidência:
  `cmj/loa/views/v_emendaloa.py::EmendaLoaCrud.UpdateView.form_valid`.
- LOA-FASE-069 [implementado] Os botões "Concluir edição contábil" (→ 17) e "Devolver para correção"
  (→ 10) só agem sobre emendas nas fases 15 e 17, para qualquer usuário, inclusive o Operador da LOA e
  o superusuário. Em outra fase, o servidor recusa a ação com erro no formulário e mantém a fase.
  Evidência: `FASES_DOS_BOTOES_CONTABEIS` (`cmj/loa/models/m_emendaloa.py::EmendaLoa`),
  `cmj/loa/views/v_emendaloa.py::EmendaLoaCrud.UpdateView.form_valid`. Decidido em D13.
- LOA-FASE-065 [implementado] O Operador da LOA acessa e edita a emenda em qualquer fase, vê todas as
  fases no select e pode fazer as transições disponíveis nele. O acesso é identificado pelas permissões
  `add_emendaloa`, `change_emendaloa` e `emendaloa_full_editor` (`EmendaLoa.edita_em_qualquer_fase`).
  A fase -10 continua oculta pelo manager padrão (LOA-FASE-002). Evidência:
  `cmj/loa/models/m_emendaloa.py::EmendaLoa.edita_em_qualquer_fase`,
  `cmj/loa/forms/f_emendaloa.py::EmendaLoaForm.__init__`, `cmj/globalrules/map_rules.py:249-258`.
- LOA-FASE-066 [implementado] A captura automática de 12 para 15 ao abrir a edição vale só para o editor
  contábil. O superusuário abre a emenda sem mudar a fase e só a altera manualmente no formulário.
  Evidência: `cmj/loa/views/v_emendaloa.py::EmendaLoaCrud.UpdateView.get`.

### Emenda coletiva

- LOA-FASE-056 [implementado] Ao gerar a coletiva, a emenda de origem passa para -10. Ao cancelar, volta
  para 15. Evidência: `cmj/loa/models/m_agrupamento.py::Agrupamento.cancelar_emendas_coletivas`,
  `cmj/loa/models/m_agrupamento.py::Agrupamento.gerar_emendas_coletivas`.
- LOA-FASE-057 [implementado] O cancelamento das coletivas também devolve para 15 as emendas do
  agrupamento na fase 17. As demais fases, exceto -10 (LOA-FASE-056), não mudam. Substitui a versão
  anterior, que preservava a fase 17. Decidido em 2026-11-20 (LOA-AGR-072 de
  `docs/specs/loa/edicao-agrupamento.md`). Evidência:
  `cmj/loa/models/m_agrupamento.py::Agrupamento.cancelar_emendas_coletivas`.
- LOA-FASE-064 [retirada] A emenda coletiva recebia como dono o `owner` da primeira emenda do
  conjunto. Substituída por LOA-FASE-071.
- LOA-FASE-071 [implementado] A emenda coletiva recebe como dono o responsável pelas Emendas
  Coletivas definido na LOA (LOA-CRUD-072 de `docs/specs/loa/crud-loa.md`), qualquer que seja o
  dono das emendas do conjunto.
  - Sem responsável, ou com um que deixou de ser elegível (perdeu as permissões do Operador da LOA,
    foi desativado ou passou a operar um autor), "Gerar Emendas Coletivas" é recusado com 400 e
    mensagem que manda definir o responsável no cadastro da LOA.
  - A recusa vem antes da I.A. e de qualquer gravação: nenhuma coletiva é criada e nenhuma emenda
    muda de fase. Vale mesmo quando nenhuma coletiva seria criada.
  - Como o responsável não opera autor, a coletiva não vira proposição (LOA-FASE-070).
  - Evidência: `cmj/loa/models/m_agrupamento.py::Agrupamento.gerar_emendas_coletivas`,
    `LoaService.responsavel_coletivas`
    (`cmj/loa/services/s_loa.py::LoaService.responsavel_coletivas`).

  Decidido em 2026-11-26.
- LOA-FASE-072 [implementado] A emenda coletiva não volta para a fase 10, porque não tem autor para
  corrigi-la (LOA-FASE-071). Vale para todos os perfis, inclusive o Operador da LOA e o
  superusuário:
  - a edição da coletiva não mostra o botão "Devolver para correção", e o servidor recusa o botão
    com erro no formulário;
  - o PATCH e o formulário recusam a fase 10 com mensagem, e o select da coletiva não a oferece;
  - a fase não muda.
  - A correção é feita na própria edição contábil, nas fases 15 e 17. Se o problema está numa
    emenda de origem, o editor cancela as coletivas (LOA-AGR-072) e devolve essa emenda ao autor.
  - A coletiva que já está na fase 10 continua nela até o Operador da LOA movê-la.
  - Evidência: `EmendaLoaService.validar_fase_da_coletiva`
    (`cmj/loa/services/s_emendaloa.py::EmendaLoaService.validar_fase_da_coletiva`),
    `cmj/loa/views/v_emendaloa.py::EmendaLoaCrud.UpdateView.form_valid`,
    `cmj/api/loa/views/emendaloa.py::EmendaLoaViewSet.update`,
    `cmj/loa/forms/f_emendaloa.py::EmendaLoaForm.__init__`,
    `cmj/loa/forms/f_emendaloa.py::EmendaLoaForm.clean`.

  Decidido em 2026-11-26.

### Inclusão em agrupamento

- LOA-FASE-058 [implementado] O servidor nega a inclusão de emenda na fase 10. Evidência:
  `cmj/api/loa/views/agrupamentoemendaloa.py::AgrupamentoEmendaLoaViewSet`.
- LOA-FASE-059 [implementado] O servidor aceita apenas emendas que a tela permite incluir: fase 12 ou 15
  e mesmo ano da LOA do agrupamento. Evidência:
  `cmj/api/loa/views/agrupamentoemendaloa.py::AgrupamentoEmendaLoaViewSet`.
- LOA-FASE-060 [implementado] O servidor define a fase resultante da inclusão (15) e ignora
  `emendaloa__fase` enviado pelo cliente. Evidência:
  `cmj/api/loa/views/agrupamentoemendaloa.py::AgrupamentoEmendaLoaViewSet.create`.

### Histórico

- LOA-FASE-067 [implementado] `EmendaLoaHistoricoFase.usuario` registra quem mudou a fase. A FK aceita
  vazio, usado nos registros antigos e nas mudanças sem usuário (tasks, shell). Quem muda a fase
  informa o usuário em `EmendaLoa._usuario_fase` antes do `save()`, e o signal consome o atributo para
  que ele não valha no `save()` seguinte. Na criação pela API, o histórico inicial recebe o usuário logo
  após o `save()`. O detalhe da emenda mostra o usuário ao superusuário. Evidência:
  `cmj/loa/models/m_emendaloa.py::EmendaLoaHistoricoFase`,
  `cmj/loa/signals.py::signal_postsave_emendaloa`,
  `cmj/api/loa/views/emendaloa.py::EmendaLoaViewSet`,
  `cmj/loa/forms/f_emendaloa.py::EmendaLoaForm.save`,
  `cmj/loa/views/v_emendaloa.py::EmendaLoaCrud.UpdateView.get`,
  `cmj/loa/models/m_agrupamento.py::Agrupamento`,
  `cmj/api/loa/views/agrupamentoemendaloa.py::AgrupamentoEmendaLoaViewSet.create`,
  `cmj/loa/forms/f_agrupamento.py::AgrupamentoForm.save`,
  `sapl/materia/forms.py::ConfirmarProposicaoForm.save`.

### Registros contábeis

- LOA-FASE-068 [implementado] Quem tem permissão para alterar registros contábeis da emenda
  (`emendaloa_full_editor`) pode criar, alterar e excluir esses registros em qualquer fase, salvo o
  editor contábil na fase 20 ou acima (LOA-FASE-073). Evidência:
  `cmj/api/loa/views/emendaloaregistrocontabil.py::EmendaLoaRegistroContabilViewSet`. Substitui
  LOA-FASE-040. Decidido em D14. Exceção: emenda que está num agrupamento só muda registros pelo
  agrupamento (LOA-AGR-045 de `docs/specs/loa/edicao-agrupamento.md`).

### Proposição

- LOA-FASE-070 [implementado] Só vira proposição a emenda cujo dono (`owner`) é operador de autor,
  porque a proposição é desse autor (LOA-FASE-041). A emenda de dono sem autor, como a coletiva
  cujo dono é o responsável da LOA (LOA-FASE-071), não vira proposição:
  - o registro em lote da listagem não a inclui, nem para os operadores dos parlamentares que
    participam dela;
  - `registrar_proposicao` a recusa com mensagem antes de gerar o PDF, e a emenda fica sem
    proposição e na mesma fase. Antes, a chamada quebrava ao ler o autor do dono;
  - ela segue para a matéria pelo Operador da LOA, que vincula a matéria na edição (LOA-EMD-025) e
    escolhe a fase 20 (LOA-FASE-054).
  - Evidência: `EmendaLoaService.vira_proposicao`
    (`cmj/loa/services/s_emendaloa.py::EmendaLoaService.vira_proposicao`),
    `cmj/loa/models/m_emendaloa.py::EmendaLoa.registrar_proposicao`,
    `cmj/loa/services/s_registro_proposicoes.py::SelecaoDoLote`.

  Decidido em 2026-11-26.

### Valor

- LOA-FASE-061 [implementado] Emenda com ajuste tem valor computado zero, porque o ajuste assume o papel
  da emenda. Evidência: `cmj/loa/models/m_emendaloa.py::EmendaLoa`.

## Regras observadas

### Estado e histórico

- LOA-FASE-001 [observado] Emenda nova tem fase 10 por padrão. Evidência:
  `cmj/loa/models/m_emendaloa.py::EmendaLoa`.
- LOA-FASE-002 [observado] `EmendaLoa.objects` e as relações que usam o manager padrão ocultam fases
  menores ou iguais a 0; `all_objects` mostra todas. Evidência:
  `cmj/loa/models/m_emendaloa.py:35-60`, confirmado pelo SQL de `Agrupamento.emendas`.
- LOA-FASE-003 [observado] Cada `save()` cuja fase difere do último histórico cria um registro em
  `EmendaLoaHistoricoFase`, com fase, horário e, quando informado, o usuário (LOA-FASE-067).
  Evidência: `cmj/loa/signals.py::signal_postsave_emendaloa`,
  `cmj/loa/models/m_emendaloa.py:1012-1044`.

### Transições

| ID | De | Para | Gatilho | Quem | Evidência |
| --- | --- | --- | --- | --- | --- |
| LOA-FASE-010 [observado] | 10, 12 | 10, 12 | Campo `fase` no formulário, com autosave por PATCH | Quem não tem `add_emendaloa` nem é editor contábil | `cmj/loa/forms/f_emendaloa.py::EmendaLoaForm.__init__`, `_frontend/v2018/src/__apps/loa/emenda/EmendaLoaUpdate.js:480-491` |
| LOA-FASE-011 [implementado] | 12 | 15 | Abrir a tela de edição (GET) | Editor contábil (ver LOA-FASE-066) | `cmj/loa/views/v_emendaloa.py::EmendaLoaCrud.UpdateView.get` |
| LOA-FASE-012 [observado] | Qualquer | 15, 17 | Campo `fase` no formulário | Editor contábil sem `add_emendaloa` e não superusuário | `cmj/loa/forms/f_emendaloa.py::EmendaLoaForm.__init__` |
| LOA-FASE-013 [observado] | 15, 17 (LOA-FASE-069) | 17 | Botão "Concluir edição contábil" | `emendaloa_full_editor` | `cmj/loa/views/v_emendaloa.py::EmendaLoaCrud.UpdateView.form_valid` |
| LOA-FASE-014 [observado] | 15, 17 (LOA-FASE-069), exceto coletiva (LOA-FASE-072) | 10 | Botão "Devolver para correção" | `emendaloa_full_editor` | `cmj/loa/views/v_emendaloa.py::EmendaLoaCrud.UpdateView.form_valid` |
| LOA-FASE-015 [observado] | Busca: menor que 17; o servidor aceita 12 e 15 (LOA-FASE-059) | 15 | Adicionar ao agrupamento; o servidor define a fase e ignora o `emendaloa__fase` que a tela ainda envia (LOA-FASE-060) | `emendaloa_full_editor` | `cmj/api/loa/views/emendaloa.py::EmendaLoaViewSet.search.filter_queryset`, `cmj/api/loa/views/agrupamentoemendaloa.py::AgrupamentoEmendaLoaViewSet.AgrupamentoEmendaLoaPermission.has_permission_post`, `cmj/api/loa/views/agrupamentoemendaloa.py::AgrupamentoEmendaLoaViewSet.create`, `_frontend/v2018/src/__apps/loa/agrupamento/AgrupamentoUpdate.js:492-501` |
| LOA-FASE-016 [observado] | Entre 1 e 16, recusado se alguma estiver na 10 (LOA-AGR-082) | 17 | "Liberar para Protocolo" (salvar o formulário do agrupamento), incluindo as coletivas geradas | Formulário de agrupamento | `cmj/loa/forms/f_agrupamento.py::AgrupamentoForm.save` |
| LOA-FASE-017 [observado] | Emenda de origem | -10 | Gerar emenda coletiva | `emendaloa_full_editor` | `cmj/loa/models/m_agrupamento.py::Agrupamento.gerar_emendas_coletivas`, `cmj/api/loa/views/agrupamento.py::AgrupamentoViewSet.AgrupamentoPermission`, `cmj/api/loa/views/agrupamento.py::AgrupamentoViewSet.gerar_emenda_coletiva` |
| LOA-FASE-018 [observado] | Nova coletiva | 15 | Gerar emenda coletiva | `emendaloa_full_editor` | `cmj/loa/models/m_agrupamento.py::Agrupamento.gerar_emendas_coletivas` |
| LOA-FASE-019 [observado] | -10 e 17 (LOA-FASE-057) | 15 | Cancelar coletivas; as coletivas geradas são excluídas | `emendaloa_full_editor` | `cmj/loa/models/m_agrupamento.py::Agrupamento.cancelar_emendas_coletivas`, `cmj/api/loa/views/agrupamento.py::AgrupamentoViewSet.cancelar_emendas_coletivas` |
| LOA-FASE-020 [observado] | 17 | 20 | Incorporar proposição como matéria, vinculando a emenda | Fluxo de `ConfirmarProposicaoForm` | `sapl/materia/forms.py::ConfirmarProposicaoForm.__init__`, `sapl/materia/forms.py::ConfirmarProposicaoForm.save` |

- LOA-FASE-021 [observado] Só entram na coletiva as emendas com `permite_juncao_coletiva` e sem
  matéria, e só é gerada coletiva para conjuntos de mesma unidade e entidade com mais de uma emenda.
  Evidência: `cmj/loa/models/m_agrupamento.py::Agrupamento.preparar_dados_para_coletiva`,
  `cmj/loa/models/m_agrupamento.py::Agrupamento.gerar_emendas_coletivas`.
- LOA-FASE-022 [observado] Quem tem `add_emendaloa`, incluindo superusuário e o grupo Operador da LOA,
  vê todas as fases no select, porque as limitações do campo só valem sem essa permissão. Evidência:
  `cmj/loa/forms/f_emendaloa.py::EmendaLoaForm.__init__`, `cmj/globalrules/map_rules.py:249-258`.

### Edição

- LOA-FASE-030 [observado] Na tela, operador de autor sem as permissões de LOA-FASE-065 não envia POST quando a fase é
  maior que 12 e diferente de 17. Evidência:
  `cmj/loa/views/v_emendaloa.py::EmendaLoaCrud.UpdateView.post`.
- LOA-FASE-031 [observado] Fora do caso do editor contábil nas fases 12 a 17 e de quem tem as
  permissões de LOA-FASE-065, o GET da edição bloqueia não superusuários em fase maior que 17, usuários de outro autor e a fase 15. Evidência:
  `cmj/loa/views/v_emendaloa.py::EmendaLoaCrud.UpdateView.get`.
- LOA-FASE-032 [observado] Para quem não tem `add_emendaloa` nem é editor contábil, fase maior que 12
  limita ao valor atual no formulário `tipo`, `fase`, `unidade`, `entidade`, `permite_juncao_coletiva`
  e `bairro`, e deixa somente leitura `prefixo_indicacao` e `prefixo_finalidade` (LOA-EMD-080).
  Evidência:
  `cmj/loa/forms/f_emendaloa.py::EmendaLoaForm.__init__`.
- LOA-FASE-033 [observado] A permissão do PATCH da API vem de `EmendaLoaService.pode_editar`. Com
  `change_emendaloa`, é concedida antes das demais verificações. Sem ela, exige emenda sem matéria e,
  ou `emendaloa_full_editor`, ou ser operador do autor do dono com fase até 12 ou igual a 17
  (LOA-EMD-076 de `docs/specs/loa/edicao-emenda.md`). Evidência:
  `cmj/api/loa/views/emendaloa.py::EmendaLoaViewSet.EmendaLoaPermission.has_permission`,
  `cmj/loa/services/s_emendaloa.py::EmendaLoaService.pode_editar`.

### Efeitos em outros fluxos

- LOA-FASE-040 [retirada] Registro contábil da emenda só pode ser alterado na fase 15, por
  `emendaloa_full_editor`. Evidência:
  `cmj/api/loa/views/emendaloaregistrocontabil.py::EmendaLoaRegistroContabilViewSet.EmendaLoaRegistroContabilPermission`.
  Substituída por LOA-FASE-068.
- LOA-FASE-041 [observado] A proposição só é gerada pelo registro em lote da listagem, que processa
  as emendas na fase 17 criadas por operadores do mesmo autor. O registro individual pelo detalhe foi
  removido em 2026-11-20 (LOA-EMD-086 de `docs/specs/loa/edicao-emenda.md`). Emenda de dono sem
  autor não vira proposição (LOA-FASE-070). Evidência:
  `cmj/loa/services/s_registro_proposicoes.py::SelecaoDoLote.emendas`.
- LOA-FASE-042 [observado] Emenda na fase -10 não pode ser removida do agrupamento. Evidência:
  `cmj/api/loa/views/agrupamentoemendaloa.py::AgrupamentoEmendaLoaViewSet.delete`.
- LOA-FASE-043 [retirada] O total de impedimentos do parlamentar considerava emendas que já
  passaram pelas fases 40 ou 50, com base no histórico. Substituída por LOA-CRUD-043
  (`docs/specs/loa/crud-loa.md`).
- LOA-FASE-044 [observado] Emenda em impedimento técnico, mesmo sem ajuste, também tem valor computado
  zero. Evidência: `cmj/loa/models/m_emendaloa.py::EmendaLoa`.

## Dúvidas

Nenhuma pendente. D13 virou LOA-FASE-069 e D14 virou LOA-FASE-068, ambas decididas em 2026-11-19.

## Pendências encontradas

Problemas vistos ao escrever os testes, fora das regras desta spec. Não bloqueiam a implementação.

- P1. **`RegistroAjusteLoa` novo não salva com `save()` padrão.** `CmjSearchMixin.save()` chama
  `hook_emendaloa__search`, que lê o M2M `emendaloa` antes de existir `pk` e lança `ValueError`
  (`cmj/mixins.py::CmjSearchMixin`,
  `cmj/loa/models/m_ajusteloa.py::RegistroAjusteLoa.hook_emendaloa__search`). O teste de
  LOA-FASE-061 contorna com `save(auto_update_search=False)`. Falta verificar se a tela de cadastro
  passa pelo mesmo erro.
- P2. **A incorporação que leva a fase a 20 (LOA-FASE-054) não tem teste.** O fluxo de
  `ConfirmarProposicaoForm` exige proposição e protocolo completos. Pelo mesmo motivo, o registro do
  usuário nessa transição (LOA-FASE-067) também não tem teste.

## Fora do escopo

Cálculo de valores por parlamentar, registros contábeis, ajustes, empenhos e assinatura de documentos,
exceto quando dependem diretamente da fase.
