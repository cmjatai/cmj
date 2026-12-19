# LOA: edição do agrupamento

Status: observado; D1 a D7 implementadas (LOA-AGR-003, 012, 045 a 047, 053, 063, 064, 082, 083 e
090); LOA-AGR-072 refeita e implementada; LOA-AGR-091 a 096 implementadas (devolução pela tela);
LOA-AGR-034 implementada (dedução padrão só com percentual negativo); LOA-AGR-097 implementada
(chaves da finalidade na prévia); LOA-AGR-098 e 099 implementadas (finalidade global nas emendas);
LOA-AGR-100 implementada (emenda na fase 10 sai do agrupamento); LOA-AGR-101 implementada
(percentual com 7 casas); LOA-AGR-102 a 104 implementadas (agrupamento em tramitação)
Última verificação: 2026-12-07 (commit `9b6b2a81d`)
Código principal: `cmj/loa/views/v_agrupamento.py`, `cmj/loa/forms/f_agrupamento.py`,
`cmj/loa/models/m_agrupamento.py`, `cmj/loa/services/s_agrupamento.py`,
`cmj/loa/services/s_agrupamentoregistrocontabil.py`, `cmj/loa/services/s_agrupamentoemendaloa.py`,
`cmj/loa/signals.py`, `cmj/api/loa/views/agrupamento.py`,
`cmj/api/loa/views/agrupamentoemendaloa.py`, `cmj/api/loa/views/agrupamentoregistrocontabil.py`,
`_frontend/v2018/src/__apps/loa/agrupamento/AgrupamentoUpdate.js`,
`_frontend/v2018/src/__apps/loa/agrupamento/MascaraPercentual.js`
Testes: `cmj/loa/tests/test_edicao_agrupamento.py` (regras acordadas e LOA-AGR-081),
`_frontend/v2018/tests/apps/loa/agrupamento-devolver.spec.js` (LOA-AGR-091, 093 e 096 na tela),
`_frontend/v2018/tests/apps/loa/agrupamento-finalidade-global.spec.js` (LOA-AGR-098 e 099 na tela),
`_frontend/v2018/tests/apps/loa/agrupamento-percentual.spec.js` (LOA-AGR-101 na tela),
`cmj/loa/tests/test_edicao_emenda.py` (LOA-AGR-100). As
regras de fase citadas têm testes em `cmj/loa/tests/test_fases_emenda.py`.
Quando ler: Antes de mexer no agrupamento, nos registros contábeis, nas emendas coletivas ou no
autosave deles.

As regras `[observado]` foram obtidas por leitura do código, sem executar os fluxos. As decisões
tomadas sobre as dúvidas estão em "Regras acordadas": `[desejado]` indica que o código ainda precisa
mudar e `[implementado]` indica uma regra `[desejado]` já corrigida e coberta por teste. Quando uma
regra `[observado]` conflitar com uma delas, vale a regra acordada.

## Escopo

A criação e a tela de edição de `Agrupamento` (`/loa/agrupamento/<pk>/edit`) e o que acontece por
trás delas:
- a view e o formulário;
- os endpoints chamados pela tela;
- a sincronização dos registros contábeis entre o agrupamento e suas emendas;
- o comportamento observável do frontend v2018, com o autosave em detalhe.

Outras specs são donas de parte do fluxo, e esta só cita os IDs:
- `docs/specs/loa/fases-emenda.md`: fases, inclusão em agrupamento (LOA-FASE-058 a 060), coletiva
  (LOA-FASE-056, 057, 071 e 017 a 019) e liberação ao salvar (LOA-FASE-016).
- `docs/specs/genia/ementa-emenda-coletiva.md`: a geração da finalidade por I.A. (`GENIA-LOA`).

O agrupamento reúne emendas que recebem os mesmos registros contábeis, definidos em percentual do valor
de cada emenda. Dele podem sair emendas coletivas, uma por conjunto de unidade e entidade.

## Regras acordadas

### Dedução padrão só com percentual negativo (pedido de 2026-12-01)

A LOA define uma despesa de dedução padrão para Saúde, Educação e Diversos
(`despesa_default_deducao_saude`, `_educacao` e `_diversos`). O percentual da tela começa em 100,00
(LOA-AGR-021), e uma delas incluída sem trocar o sinal virava inserção.

- LOA-AGR-034 [implementado] Se a despesa de um registro contábil do agrupamento é uma das
  deduções padrão da LOA do agrupamento, o percentual tem de ser negativo. Com percentual positivo,
  a gravação é recusada com 400, nada é gravado, e o erro vem no campo `percentual`: "Esta despesa é
  a dedução padrão de <área> da LOA: o percentual deve ser negativo, para lançá-la como dedução no
  Art. 1º.". As demais despesas continuam aceitando os dois sinais.
  - A regra é o `validar` do serviço do model, `AgrupamentoRegistroContabil.service`, que adere ao
    contrato (`docs/specs/servico/contrato.md`). Ela vale em qualquer gravação que passe por ele:
    - a inclusão pela tela (LOA-AGR-030), com a despesa escolhida na busca ou com dados digitados
      que correspondem a uma dedução padrão; a tela mostra o erro como os demais da inclusão;
    - o POST, o PUT e o PATCH da API gerada em `/api/loa/agrupamentoregistrocontabil/`;
    - o `salvar` do serviço, para task, command ou outra tela.
  - A despesa escolhida é conferida antes da troca pela fonte detalhada (LOA-AGR-030).
  - As deduções padrão vêm de `LoaService.despesas_de_deducao_padrao`.
  - Não passam pelo serviço a cópia do agrupamento (LOA-AGR-011), que repete os registros já
    gravados, e a gravação direta pelo ORM.
  - Evidência:
    `cmj/loa/services/s_agrupamentoregistrocontabil.py::AgrupamentoRegistroContabilService`,
    `cmj/loa/models/m_agrupamento.py::AgrupamentoRegistroContabil`,
    `cmj/loa/services/s_loa.py::LoaService.despesas_de_deducao_padrao`,
    `cmj/api/loa/views/agrupamentoregistrocontabil.py::AgrupamentoRegistroContabilSerializer.create`.

### Agrupamento com emenda em tramitação (pedido de 2026-12-07)

Com uma emenda já protocolada, o agrupamento deixa de ser da edição contábil. O `sync()`
(LOA-AGR-033) reescreveria os registros de emendas em tramitação, e uma coletiva gerada depois não
poderia ser cancelada (LOA-AGR-072).

- LOA-AGR-102 [implementado] O agrupamento está em tramitação quando alguma emenda dele ou alguma
  coletiva gerada por ele está na fase 20 ou acima (D16 e D18). As emendas da fase -10 contam pela
  coletiva em que se transformaram. Emendas e coletivas de outro agrupamento não contam.
  Evidência: `AgrupamentoService.em_tramitacao`
  (`cmj/loa/services/s_agrupamento.py::AgrupamentoService.em_tramitacao`).
- LOA-AGR-103 [implementado] O editor contábil não altera o agrupamento em tramitação. Editor
  contábil, aqui, é quem tem `emendaloa_full_editor` sem as permissões do Operador da LOA
  (`EmendaLoa.edita_em_qualquer_fase`). O Operador da LOA e o superusuário continuam alterando
  (D17). A recusa não grava nada e traz a mensagem "O agrupamento tem emenda em tramitação (fase 20
  ou acima): só o Operador da LOA pode alterá-lo.". Vale em todos os pontos de entrada (D19):
  - a tela de edição, no GET e no POST ("Liberar para Protocolo"), que voltam ao detalhe com a
    mensagem como aviso; o detalhe não mostra os links de editar e excluir;
  - a exclusão do agrupamento, pela tela (POST e DELETE) e pela API;
  - o autosave (PATCH de `/api/loa/agrupamento/<pk>/`) e as actions `devolver_emenda`,
    `forcar_finalidade_nas_emendas`, `generate_finalidade_global`, `gerar_emenda_coletiva` e
    `cancelar_emendas_coletivas`;
  - a inclusão e a remoção de emendas (`/api/loa/agrupamentoemendaloa/`, com a action `delete` e
    as rotas geradas), inclusive a troca de agrupamento do vínculo, que confere o agrupamento de
    destino e o gravado;
  - a inclusão, a alteração e a exclusão de registros contábeis
    (`/api/loa/agrupamentoregistrocontabil/`, com a action `create_for_agrupamento_update`).
  - Continuam liberadas a listagem, o detalhe, a prévia (LOA-AGR-070) e a cópia (LOA-AGR-011),
    que cria outro agrupamento sem alterar este.
  - Consequência: as demais emendas do agrupamento em tramitação, nas fases 15 e 17, não são
    liberadas nem devolvidas por esta tela. O editor ainda conclui ou devolve cada uma pela edição
    da emenda (LOA-FASE-063 e 069), e o Operador da LOA continua podendo fazê-lo pelo agrupamento.
  - A regra fica em `AgrupamentoService.pode_alterar`, que adere ao contrato do serviço do model
    (`docs/specs/servico/contrato.md`) com `validar` e `excluir`. Os serviços do registro contábil
    e do vínculo da emenda (`AgrupamentoRegistroContabilService` e
    `AgrupamentoEmendaLoaService`) consultam o do agrupamento.
  - Evidência: `cmj/loa/services/s_agrupamento.py::AgrupamentoService`,
    `cmj/loa/services/s_agrupamento.py::AgrupamentoService.forcar_finalidade_nas_emendas`,
    `cmj/loa/services/s_agrupamento.py::AgrupamentoService.validar_devolucao`,
    `cmj/loa/services/s_agrupamentoregistrocontabil.py::AgrupamentoRegistroContabilService`,
    `cmj/loa/services/s_agrupamentoemendaloa.py::AgrupamentoEmendaLoaService`,
    `cmj/loa/views/v_agrupamento.py::AgrupamentoCrud`,
    `cmj/api/loa/views/agrupamento.py::AgrupamentoViewSet`,
    `cmj/api/loa/views/agrupamento.py::AgrupamentoViewSet.generate_finalidade_global`,
    `cmj/api/loa/views/agrupamento.py::AgrupamentoViewSet.gerar_emenda_coletiva`,
    `cmj/api/loa/views/agrupamento.py::AgrupamentoViewSet.cancelar_emendas_coletivas`,
    `cmj/api/loa/views/agrupamentoemendaloa.py::AgrupamentoEmendaLoaViewSet.delete`,
    `cmj/api/loa/views/agrupamentoemendaloa.py::AgrupamentoEmendaLoaViewSet`,
    `cmj/api/loa/views/agrupamentoemendaloa.py::AgrupamentoEmendaLoaViewSet.validar_inclusao`,
    `cmj/api/loa/views/agrupamentoregistrocontabil.py::AgrupamentoRegistroContabilViewSet.perform_destroy`.

Requisitos de segurança (varredura de `docs/specs/README.md`):

- LOA-AGR-104 [implementado] Em cada ponto de entrada de LOA-AGR-103, anônimo e autor continuam
  recusados pela permissão da rota (LOA-AGR-001 e 002). O editor contábil é recusado no
  agrupamento em tramitação com 400 e a mensagem, sem que nada seja gravado. O Operador da LOA e
  o superusuário passam. O usuário conferido é sempre o da requisição (item 1). A regra não
  serializa campo novo, não toca arquivos, não executa comandos, não usa cache e custa até duas
  consultas de existência por gravação (itens 2 a 7). Evidência:
  `cmj/loa/services/s_agrupamento.py::AgrupamentoService`,
  `cmj/api/loa/views/agrupamento.py::AgrupamentoViewSet.recusa_em_tramitacao`.

### Criação reaproveita o agrupamento vazio (D7, decidida em 2026-11-20)

- LOA-AGR-012 [implementado] A criação continua pelo GET, sem formulário (LOA-AGR-010), mas não deixa
  agrupamentos vazios para trás. Antes de criar, o GET olha o último agrupamento da LOA (por `id`) com
  o prefixo "Novo Agrupamento". Se ele ainda tem o nome padrão ("Novo Agrupamento" ou "Novo
  Agrupamento N") e está vazio, a tela abre a edição dele em vez de criar outro. Vazio é não ter
  emendas, registros contábeis, coletivas geradas nem finalidade (`Agrupamento.esta_vazio()`). Nome
  alterado ou qualquer conteúdo fazem a criação seguir como antes.
  Evidência: `cmj/loa/views/v_agrupamento.py::AgrupamentoCrud.CreateView.get`,
  `cmj/loa/models/m_agrupamento.py::Agrupamento.esta_vazio`.

  Consequência aceita: o GET continua tendo efeito colateral, e dois editores que abrem a criação
  ao mesmo tempo recebem o mesmo agrupamento vazio.

### Pré-visualização exige permissão de edição (D5, decidida em 2026-11-20)

- LOA-AGR-003 [implementado] O GET de `/api/loa/agrupamento/<pk>/view/` exige `emendaloa_full_editor`,
  a mesma permissão da tela de edição, a única que tem link para a prévia. Anônimo e usuário sem a
  permissão são recusados antes de montar o PDF, então a I.A. não é chamada (LOA-AGR-070). Listagem e
  detalhe da API continuam públicos (LOA-AGR-002). As coletivas já geradas são emendas e seguem o
  `/view/` da emenda (LOA-EMD-085). Evidência:
  `cmj/api/loa/views/agrupamento.py::AgrupamentoViewSet.AgrupamentoEditorPermission`,
  `cmj/api/loa/views/agrupamento.py::AgrupamentoViewSet.view`.

### Emenda devolvida bloqueia a liberação (D1, decidida em 2026-11-20)

- LOA-AGR-082 [implementado] "Liberar para Protocolo" é recusado quando alguma emenda do agrupamento
  ou alguma coletiva gerada por ele está na fase 10, devolvida ao autor para correção (LOA-FASE-063).
  - A recusa vem do `clean()` do formulário, depois das validações de LOA-AGR-080, e nenhuma emenda
    muda de fase.
  - A mensagem diz que não é possível liberar com emendas devolvidas para correção e lista as
    emendas, uma por linha.
  - Para liberar, o editor remove as devolvidas do agrupamento (LOA-AGR-043) ou espera o autor
    devolvê-las à fase 12.
  - Desde LOA-AGR-100, a emenda que passa para a fase 10 sai do agrupamento. A recusa fica para a
    coletiva que já estava na fase 10 e para o vínculo gravado sem passar pelo `save()` da emenda.
  - As emendas na fase -10, já transformadas em coletiva, não contam.
  - A coletiva não é mais levada à fase 10 (LOA-FASE-072); ela só conta aqui se já estava nessa
    fase.
  - Evidência: `cmj/loa/forms/f_agrupamento.py::AgrupamentoForm.clean`.

### Liberação sem gerar as coletivas (D2, decidida em 2026-11-20)

- LOA-AGR-083 [implementado] Gerar as coletivas antes de liberar é opcional: é uma decisão técnica do
  editor contábil, que pode liberar individualmente emendas que permitem junção.
  - A liberação não bloqueia nem pede confirmação.
  - Se alguma emenda liberada agora (fase entre 1 e 16) formaria coletiva, o detalhe do agrupamento
    mostra a mensagem informativa (`alert-info`) "N emenda(s) que permitem junção em emenda coletiva
    foram liberadas individualmente, sem junção.". A mensagem não as chama de pendência.
  - "Formaria coletiva" segue o critério de LOA-AGR-071, sem chamar a I.A.: permite junção, não tem
    matéria, não está na fase -10 e está num conjunto de unidade e entidade com mais de uma emenda.
  - Sem emendas nessa situação, não há mensagem.
  - Evidência: `cmj/loa/models/m_agrupamento.py::Agrupamento.emendas_sem_juncao`,
    `cmj/loa/forms/f_agrupamento.py::AgrupamentoForm.save`,
    `cmj/loa/views/v_agrupamento.py::AgrupamentoCrud.UpdateView.form_valid`.

### Autosave: só campos do model e erro na tela (D4, decidida em 2026-11-20)

- LOA-AGR-063 [acordado] O autosave só envia nome, tipo e finalidade. As buscas, os campos
  `despesa_*` e `perc_despesa` não geram requisição. Substitui LOA-AGR-061. Evidência:
  `_frontend/v2018/src/__apps/loa/agrupamento/AgrupamentoUpdate.js:11-17`,
  `_frontend/v2018/src/__apps/loa/agrupamento/AgrupamentoUpdate.js:660-667`. Sem teste automatizado:
  o v2018 não tem testes.
- LOA-AGR-064 [implementado] Quando o PATCH do autosave falha, a tela:
  - mostra a mensagem do servidor como erro suspenso (LOA-AGR-090), com o título "Alteração não
    gravada (<rótulo do campo>).". O texto segue LOA-EMD-084: `detail`, lista de erros ou erros por
    campo, página HTML de erro como "O servidor respondeu com erro <status>." e falha de rede como
    aviso de comunicação;
  - devolve só o campo alterado ao valor gravado, lido de novo do servidor, sem recarregar a página.
    O que o editor fez nos outros campos fica. Por exemplo, apagar o nome devolve 400 e o nome
    gravado volta ao campo.
  - Evidência: `_frontend/v2018/src/__apps/loa/agrupamento/AgrupamentoUpdate.js:671-697`,
    `_frontend/v2018/src/__apps/loa/mensagens.js:4-30`.

  A função que monta o texto do erro passou a ser comum à emenda e ao agrupamento.

### Registros contábeis da emenda agrupada (D6, decidida em 2026-11-20)

Enquanto está no agrupamento, a emenda recebe os registros contábeis dele (LOA-AGR-033 e 042): a
inclusão continua substituindo os registros que ela tinha.

- LOA-AGR-045 [implementado] Os registros da emenda agrupada só mudam pelo agrupamento. A API de
  registro da emenda (`/api/loa/emendaloaregistrocontabil/`) recusa incluir, alterar e excluir
  registro de emenda que está num agrupamento, com 400 e a mensagem "Os registros contábeis desta
  emenda vêm do agrupamento "<nome>". Altere-os no agrupamento.". A recusa vem antes da validação
  dos campos, e a tela da emenda mostra a mensagem (LOA-EMD-061 e LOA-EMD-084). Antes, a inclusão
  e a alteração eram desfeitas no próximo `sync()`, e a exclusão tirava a emenda do agrupamento
  (LOA-AGR-047).
  Evidência: `cmj/api/loa/views/emendaloaregistrocontabil.py::EmendaLoaRegistroContabilViewSet`,
  `cmj/api/loa/views/emendaloaregistrocontabil.py::EmendaLoaRegistroContabilViewSet.create_for_emendaloa_update`.
- LOA-AGR-046 [implementado] Ao sair do agrupamento, a emenda mantém os registros que tinha por ele,
  já sincronizados com o valor dela no momento da remoção, e o editor os ajusta na tela da emenda.
  Não há mais signal que os apague. Substitui o trecho de LOA-AGR-043 que apagava todos os
  registros. Evidência:
  `cmj/api/loa/views/agrupamentoemendaloa.py::AgrupamentoEmendaLoaViewSet.delete`,
  `cmj/loa/signals.py:72-73`.
- LOA-AGR-047 [implementado] Excluir um registro contábil da emenda não mexe no agrupamento. Antes,
  `EmendaLoaRegistroContabil.delete()` apagava por SQL direto o vínculo da emenda com o agrupamento,
  sem signals, para que excluir um registro pela tela da emenda a tirasse do agrupamento. Esse papel
  passou para o botão de remover do agrupamento (LOA-AGR-043), e o `delete()` voltou ao padrão do
  Django. Evidência: `cmj/loa/models/m_registrocontabil.py::EmendaLoaRegistroContabil`, sem
  `delete()` próprio.

### Finalidade digitada é preservada (D3, decidida em 2026-11-20)

- LOA-AGR-053 [implementado] O agrupamento guarda se a finalidade foi digitada
  (`Agrupamento.finalidade_manual`).
  - **Autosave:** o PATCH com `finalidade` marca a finalidade como digitada. Texto vazio ou só com
    espaços volta ao modo automático. PATCH de outro campo não muda a marcação.
  - **Inclusão e remoção de emenda:** a finalidade digitada é mantida, e a I.A. não é chamada.
  - **Unidades ou entidades diferentes:** a finalidade é apagada e volta ao modo automático, como
    antes. Se ela era digitada, a resposta traz o aviso "A finalidade digitada foi apagada porque as
    emendas do agrupamento não têm mais a mesma unidade e entidade...", que a tela mostra
    (LOA-AGR-090). Sem finalidade digitada, não há aviso.
  - **Ctrl+clique (LOA-AGR-051):** gera de novo por I.A. e substitui também a digitada, que volta ao
    modo automático. Se a I.A. falha, a finalidade digitada é mantida. A gerada antes é apagada, como
    antes.
  - O texto de ajuda do campo descreve essas regras.
  - Agrupamentos já existentes começam no modo automático. A coluna tem default no banco, então a
    versão anterior em execução continua criando agrupamentos.
  - Evidência: `cmj/loa/models/m_agrupamento.py::Agrupamento`,
    `cmj/loa/models/m_agrupamento.py::Agrupamento.update_finalidade_com_ia`,
    `cmj/api/loa/views/agrupamento.py::AgrupamentoViewSet.perform_update`,
    `cmj/api/loa/views/agrupamentoemendaloa.py::AgrupamentoEmendaLoaViewSet.atualizar_finalidade`,
    `cmj/loa/forms/f_agrupamento.py::AgrupamentoForm`.

  Substitui, para a finalidade digitada, o "em todos os casos" de LOA-AGR-050.

### Mensagens da tela (D1, decidida em 2026-11-20)

- LOA-AGR-090 [acordado] A tela de edição não usa `alert()`. As mensagens aparecem suspensas no
  canto superior direito, fecham pelo "×" e não se repetem quando iguais.
  - Erros (vermelho) e avisos (amarelo) ficam até serem fechados. Sucesso (verde) some sozinho
    depois de 8 segundos.
  - Os erros do `clean()` do formulário (LOA-AGR-080 e LOA-AGR-082) saem do topo do formulário e
    aparecem como mensagem com o título "Não foi possível liberar para protocolo.".
  - Gerar coletivas (LOA-AGR-071): "Nenhuma emenda coletiva foi criada." é um aviso. Com coletivas
    criadas, a mensagem de sucesso fica 3 segundos na tela antes de ir para o detalhe.
  - Cancelar coletivas (LOA-AGR-072): a mensagem de sucesso aparece depois do recarregamento.
  - Os avisos da finalidade, falha da I.A. (LOA-AGR-050) e finalidade digitada apagada
    (LOA-AGR-053), têm o título "Finalidade do agrupamento.". O erro do Ctrl+clique (LOA-AGR-051) tem
    o título "Erro ao gerar a finalidade com I.A.".
  - Os erros de gerar e cancelar coletivas são mensagens de erro.
  - Os erros de inclusão e remoção de emenda continuam na própria lista (LOA-AGR-044), e a
    confirmação do cancelamento de coletivas continua em `confirm()`.
  - Sem teste automatizado: o v2018 não tem testes.
  - Evidência: `_frontend/v2018/src/__apps/loa/agrupamento/AgrupamentoUpdate.js:42-104`,
    `_frontend/v2018/src/__apps/loa/scss/loa.scss:615-628`.

  Substitui os `alert()` de LOA-AGR-050, 071 e 072.

### Chaves da finalidade na prévia (pedido de 2026-12-01)

A finalidade da emenda aceita as chaves `{bairro}`, `{entidade}` e `{entidade__nome_fantasia}`
(LOA-LST-081), que a coletiva gerada troca pelo `finalidade_format`. A prévia do agrupamento
(LOA-AGR-070) mostrava as chaves sem trocar.

- LOA-AGR-097 [implementado] Na prévia, as chaves da finalidade digitada
  (`finalidade_customizada`) e da gerada por I.A. (`finalidade_automatica`) são trocadas pelos
  valores de cada coletiva (entidade e bairro), em maiúsculas, com a mesma regra da emenda
  (`EmendaLoaService.substituir_marcadores`). Chave fora da lista sai vazia.
  - Quando a finalidade cita a entidade por chave, a ementa e o Art. 1º não repetem "em benefício
    de <entidade>". No modelo 3, que tira a finalidade do Art. 1º, o Art. 1º continua com ela.
  - Quando a finalidade cita o bairro por chave, a "(Localidade beneficiada: <bairro>)" não é
    acrescentada.
  - Sem chave, a prévia continua como antes.
  - A troca é só para exibir: o texto gravado no agrupamento e o que vai para a coletiva gerada
    continuam com as chaves (LOA-AGR-071).
  - A regra fica em `AgrupamentoService.finalidades_da_previa`, que monta uma emenda não gravada
    com a LOA, a unidade, a entidade e o bairro da coletiva, e a view da prévia só a chama.
  - Evidência: `cmj/loa/services/s_agrupamento.py::AgrupamentoService`,
    `cmj/loa/services/s_emendaloa.py::EmendaLoaService`,
    `cmj/api/loa/views/agrupamento.py::AgrupamentoViewSet.view`,
    `_templates/v2018/loa/pdf/agrupamento_preview.html:87-90`,
    `_templates/v2018/loa/pdf/agrupamento_preview.html:103-106`.

### Finalidade global nas emendas (pedido de 2026-12-01)

O editor contábil leva a finalidade global do agrupamento para as emendas dele, sem editar uma
a uma.

- LOA-AGR-098 [implementado] Entre os botões de controle, um botão amarelo, só com ícone como os
  demais, tem o título "Forçar finalidade global em todas as emendas". O clique pede confirmação
  (como D10) e, confirmado, copia a finalidade global gravada no agrupamento, digitada ou gerada
  por I.A., para o campo finalidade de cada emenda do agrupamento na fase 15 (D11). Sem a
  confirmação, nada é enviado.
  - Nas emendas que recebem a finalidade, o prefixo da finalidade (`prefixo_finalidade`) é limpo,
    porque a finalidade global já é o texto inteiro.
  - As emendas nas fases 17 e -10 não mudam.
  - A finalidade vai como está gravada, com as chaves `{marcador}`, que cada emenda troca pelos
    próprios valores (LOA-LST-081).
  - A gravação é a da emenda, pelo `save()`, com a mesma regra de quem altera a finalidade na
    edição da emenda (LOA-EMD-070).
  - A resposta diz quantas emendas receberam a finalidade e quantas ficaram de fora por estarem
    em outra fase. A tela mostra a mensagem de sucesso (LOA-AGR-090) e recarrega a lista das
    selecionadas, com as finalidades novas.
  - A regra fica em `AgrupamentoService.forcar_finalidade_nas_emendas`, chamado por
    `POST /api/loa/agrupamento/<pk>/forcar_finalidade_nas_emendas/`.
  - Evidência: `cmj/loa/services/s_agrupamento.py::AgrupamentoService`,
    `cmj/api/loa/views/agrupamento.py::AgrupamentoViewSet.forcar_finalidade_nas_emendas`,
    `cmj/loa/forms/f_agrupamento.py::AgrupamentoForm.__init__`,
    `_frontend/v2018/src/__apps/loa/agrupamento/AgrupamentoUpdate.js:158`,
    `_frontend/v2018/src/__apps/loa/agrupamento/AgrupamentoUpdate.js:193-196`.

Requisitos de segurança (varredura de `docs/specs/README.md`):

- LOA-AGR-099 [implementado] Só quem tem `emendaloa_full_editor` força a finalidade: anônimo e
  autor são recusados pela permissão da rota, e o serviço confere a permissão de novo. Agrupamento
  sem finalidade global (vazia ou só com espaços) ou sem emendas é recusado com 400, e nada muda
  (item 1). A resposta traz só a mensagem e as contagens (item 2). A rota não toca arquivos, não
  executa comandos, não usa cache por usuário e não chama a I.A.; o custo é uma gravação por
  emenda na fase 15, como salvar cada uma na edição dela (itens 3 a 7). Evidência:
  `cmj/loa/services/s_agrupamento.py::AgrupamentoService.forcar_finalidade_nas_emendas`,
  `cmj/api/loa/views/agrupamento.py::AgrupamentoViewSet.forcar_finalidade_nas_emendas`.

### Devolução para correção pela tela do agrupamento (pedido de 2026-11-26)

O editor contábil devolve a emenda ao autor sem sair da tela do agrupamento, nas duas listas de
emendas.

- LOA-AGR-091 [implementado] Cada emenda da busca e das selecionadas tem, abaixo da seta de
  incluir e da lixeira, o botão "Devolver para correção". O clique leva a emenda direto para a fase
  10 (LOA-FASE-063), com o usuário no histórico (LOA-FASE-067). O botão aparece e age nas fases
  12, 15 e 17 (D8); a fase 12 vale só por esta tela. A coletiva (LOA-FASE-072) e a emenda na fase
  -10 nunca são devolvidas.
  Evidência: `AgrupamentoService.fases_devolviveis`
  (`cmj/loa/services/s_agrupamento.py::AgrupamentoService.fases_devolviveis`),
  `cmj/loa/services/s_agrupamento.py::AgrupamentoService.devolver_emenda`,
  `_frontend/v2018/src/__apps/loa/agrupamento/AgrupamentoUpdate.js:525-531`,
  `_frontend/v2018/src/__apps/loa/scss/loa.scss:380-387`.
- LOA-AGR-092 [implementado] A emenda devolvida que está num agrupamento sai dele como na lixeira
  (LOA-AGR-043): mantém os registros contábeis (LOA-AGR-046) e a finalidade do agrupamento é
  gerada de novo (LOA-AGR-050 e 053). Assim ela não bloqueia a liberação (LOA-AGR-082). A emenda
  que está em outro agrupamento não é devolvida por esta tela: o servidor recusa com "A Emenda
  está no agrupamento "<nome>". Devolva-a por lá." (D9). Evidência:
  `cmj/loa/services/s_agrupamento.py::AgrupamentoService.validar_devolucao`,
  `cmj/loa/services/s_agrupamento.py::AgrupamentoService.devolver_emenda`,
  `cmj/api/loa/views/agrupamento.py::AgrupamentoViewSet.devolver_emenda`,
  `_frontend/v2018/src/__apps/loa/agrupamento/AgrupamentoUpdate.js:423-427`.
- LOA-AGR-093 [implementado] Com a devolução feita, a emenda sai da lista em que estava e aparece a
  mensagem de sucesso, verde, no canto superior direito (LOA-AGR-090): "Emenda devolvida para
  correção com sucesso.". Antes, a tela pede confirmação (D10); sem ela, nada é enviado. A recusa
  do servidor aparece como mensagem de erro. Evidência:
  `_frontend/v2018/src/__apps/loa/agrupamento/AgrupamentoUpdate.js:519-520`,
  `_frontend/v2018/src/__apps/loa/agrupamento/AgrupamentoUpdate.js:533-546`.
- LOA-AGR-096 [implementado] Na busca, a emenda que está em outro agrupamento vem sempre no fim
  da lista, com "No agrupamento <nome>" e link para o detalhe dele, e sem a seta de incluir e sem
  o botão de devolver (D9). A busca passa a trazer o agrupamento de cada emenda, cujo nome e
  detalhe já são públicos (LOA-AGR-001). Substitui o "aparecem" de LOA-AGR-041. Evidência:
  `cmj/api/loa/views/emendaloa.py::EmendaLoaViewSet.search.filter_queryset`,
  `cmj/api/loa/serializers/__init__.py::EmendaLoaSearchSerializer.get_agrupamento`,
  `_frontend/v2018/src/__apps/loa/agrupamento/AgrupamentoUpdate.js:483-490`.
- LOA-AGR-094 [implementado] As regras de LOA-AGR-091 e 092 ficam em `AgrupamentoService`,
  chamado por um único ponto de entrada: `POST /api/loa/agrupamento/<pk>/devolver_emenda/`, com a
  emenda no corpo. A resposta traz a mensagem de sucesso e, quando a emenda saiu do agrupamento,
  a finalidade nova e o aviso dela. Evidência:
  `cmj/loa/services/s_agrupamento.py::AgrupamentoService.devolver_emenda`,
  `cmj/api/loa/views/agrupamento.py::AgrupamentoViewSet.devolver_emenda`.

Requisitos de segurança (varredura de `docs/specs/README.md`):

- LOA-AGR-095 [implementado] Só quem tem `emendaloa_full_editor` devolve: anônimo, conta comum e
  operador de autor são recusados pela permissão da rota, e o serviço confere a permissão de novo.
  A emenda precisa ser da mesma LOA do agrupamento. Uma emenda de outra LOA, inexistente, ou
  numa fase que não pode ser devolvida, é recusada com 400 e nada muda (item 1). A resposta não
  traz campos internos da emenda (item 2). A rota não toca arquivos, não executa comandos e não
  usa cache por usuário (itens 3 a 6). O único custo é a I.A. da finalidade quando a emenda sai
  de um agrupamento, o mesmo da lixeira, e só para usuário autenticado com a permissão (item 7).
  Evidência: `cmj/api/loa/views/agrupamento.py::AgrupamentoViewSet.devolver_emenda`,
  `cmj/loa/services/s_agrupamento.py::AgrupamentoService.validar_devolucao`.

### Emenda na fase 10 sai do agrupamento (D12 e D14, decididas em 2026-12-02)

- LOA-AGR-100 [implementado] A emenda que passa para a fase 10 sai do agrupamento em que está e
  fica livre para a edição normal do autor. Vale para todo caminho que grava pelo `save()` da
  emenda: o botão "Devolver para correção" da edição (LOA-FASE-063), o select de fase do Operador
  da LOA e do superusuário, o PATCH da API e a devolução por esta tela (LOA-AGR-092), que já
  desfazia o vínculo antes.
  - A emenda mantém os registros contábeis que tinha pelo agrupamento, sincronizados com o valor
    dela no mesmo `save()` (LOA-AGR-046). Daí em diante o agrupamento não mexe mais neles, e a
    edição segue LOA-EMD-087 de `docs/specs/loa/edicao-emenda.md`.
  - A finalidade do agrupamento não é gerada de novo (D14): o editor a gera pelo Ctrl+clique
    (LOA-AGR-051). A devolução por esta tela continua gerando (LOA-AGR-092).
  - A emenda deixa de bloquear a liberação do agrupamento (LOA-AGR-082).
  - A regra fica em `EmendaLoaService.sair_do_agrupamento_na_proposta`, chamado no fim do `save()`
    da emenda. `QuerySet.update()` não passa por ele.
  - Sem rota nova: quem leva a emenda à fase 10 continua sujeito às permissões de LOA-FASE-052,
    063 e 065 de `docs/specs/loa/fases-emenda.md`. O vínculo é apagado sem ler dados do cliente.
  - Evidência: `cmj/loa/services/s_emendaloa.py::EmendaLoaService.sair_do_agrupamento_na_proposta`,
    `cmj/loa/models/m_emendaloa.py::EmendaLoa.save`.

### Percentual com 7 casas decimais (pedidos de 2026-12-03 e 2026-12-04, D15)

O editor contábil precisava lançar percentuais como 123,1234567 e -123,1234567. O percentual tinha
2 casas no banco, no campo da tela e na máscara global do v2018, que não deixava digitar a
terceira. O primeiro pedido foi de 5 casas; o segundo, no mesmo dia, de 7. Em 2026-12-04, a máscara
de 7 casas, reversa como a global, passou a aceitar a vírgula: ela não deixava digitá-la, e chegar
a um número inteiro exigia digitar as 7 casas.

- LOA-AGR-101 [implementado] O percentual dos registros contábeis do agrupamento tem até 7 casas
  decimais.
  - O banco guarda até 4 dígitos inteiros e 7 casas (`numeric(11,7)`; era `numeric(6,2)`, e
    `numeric(9,5)` no primeiro pedido). As migrations só alargam a coluna: os valores gravados não
    mudam, e a versão anterior continua lendo e gravando durante o deploy blue/green.
  - Na tela, o número é digitado da esquerda para a direita, com a vírgula. Ficam o sinal de
    menos no início, até 4 dígitos inteiros, uma vírgula e até 7 casas; o que passa disso é
    descartado, e o cursor fica onde estava. Sem vírgula no texto, o ponto vale como vírgula
    (teclado numérico); com ela, os pontos de milhar saem. Ao sair do campo, o número fica sem
    zeros à esquerda e é completado com as 7 casas (12,5 vira 12,5000000); só o sinal, sem
    dígito, deixa o campo vazio. O widget `PercentualInput` dá ao campo outra classe CSS, para a
    máscara global de 2 casas (`.decimalinput`) não o alcançar, e a tela aplica a sua. O campo
    começa em 100,0000000 e volta a esse valor depois de incluir um registro (LOA-AGR-021).
  - A inclusão pela tela (LOA-AGR-030) grava o percentual com as 7 casas. Uma oitava casa, que a
    máscara não deixa digitar, é arredondada pelo banco.
  - A lista e o detalhe do agrupamento e a lista de registros da tela mostram o percentual com 2 a
    7 casas: saem os zeros à direita da segunda casa (100,00%, 12,50%, 33,33333%, 12,3456789%),
    conforme D15.
  - O valor de cada registro na emenda continua em centavos, com o cálculo de LOA-AGR-033 sobre as
    7 casas do percentual.
  - Evidência: `cmj/loa/models/m_agrupamento.py::AgrupamentoRegistroContabil`,
    `cmj/loa/models/m_agrupamento.py::AgrupamentoRegistroContabil.str_percentual`,
    `cmj/loa/forms/f_agrupamento.py::PercentualInput`,
    `cmj/loa/forms/f_agrupamento.py::AgrupamentoForm`,
    `cmj/loa/forms/f_agrupamento.py::AgrupamentoForm.__init__`,
    `_frontend/v2018/src/__apps/loa/agrupamento/AgrupamentoUpdate.js:7-9`,
    `_frontend/v2018/src/__apps/loa/agrupamento/AgrupamentoUpdate.js:193-196`,
    `_frontend/v2018/src/__apps/loa/agrupamento/MascaraPercentual.js:10-77`,
    `cmj/loa/migrations/0033_alter_agrupamentoregistrocontabil_percentual.py::Migration`,
    `cmj/loa/migrations/0034_alter_agrupamentoregistrocontabil_percentual.py::Migration`.

## Regras observadas

### Acesso

- LOA-AGR-001 [observado] Criar, editar e excluir agrupamento pela interface exige
  `emendaloa_full_editor`, que o editor contábil, o Operador da LOA e o superusuário têm. Listagem e
  detalhe são públicos. Evidência: `cmj/loa/views/v_agrupamento.py::AgrupamentoCrud`,
  `cmj/loa/views/v_agrupamento.py::AgrupamentoCrud.UpdateView`,
  `cmj/globalrules/map_rules.py::rules_loa_group_operador`.
- LOA-AGR-002 [observado] Na API de `agrupamento`, `agrupamentoemendaloa` e
  `agrupamentoregistrocontabil`, todo POST, PATCH e DELETE exige `emendaloa_full_editor`, inclusive
  as actions. Os GET exigem só as permissões públicas de listagem e detalhe, salvo a prévia
  (LOA-AGR-003). Evidência:
  `cmj/api/loa/views/agrupamento.py::AgrupamentoViewSet`,
  `cmj/api/loa/views/agrupamentoemendaloa.py::AgrupamentoEmendaLoaViewSet`,
  `cmj/api/loa/views/agrupamentoregistrocontabil.py::AgrupamentoRegistroContabilViewSet`,
  `sapl/api/permissions.py::SaplModelPermissions`,
  `sapl/api/permissions.py::SaplModelPermissions.has_permission`.

### Criação e cópia

- LOA-AGR-010 [observado] Abrir a tela de criação (GET) já cria o agrupamento, sem formulário, e
  redireciona para a edição, salvo o reaproveitamento de LOA-AGR-012. O nome é "Novo Agrupamento". Se
  já existe um agrupamento da LOA com esse prefixo, o nome recebe o número final do último deles (por
  `id`) mais 1. Evidência:
  `cmj/loa/views/v_agrupamento.py::AgrupamentoCrud.CreateView`.
- LOA-AGR-011 [observado] O botão de cópia (`POST /api/loa/agrupamento/<pk>/create_copia/`) cria um
  agrupamento com o nome "<nome> (Cópia N)" e a mesma LOA. A cópia leva os registros contábeis
  (despesa, percentual e operação), mas não leva as emendas nem a finalidade. Depois, a tela abre a
  edição da cópia. Evidência: `cmj/loa/models/m_agrupamento.py::Agrupamento.create_copia`,
  `cmj/api/loa/views/agrupamento.py::AgrupamentoViewSet.create_copia`,
  `_frontend/v2018/src/__apps/loa/agrupamento/AgrupamentoUpdate.js:122-128`.

### Layout da tela

- LOA-AGR-020 [observado] A tela tem três áreas:
  - **Dados gerais:** nome, área de aplicação (`tipo`, em botões de rádio: não selecionado, Saúde ou
    Áreas Diversas) e finalidade, com os botões de cópia, pré-visualização, cancelar coletivas, gerar
    coletivas, fechar e "Liberar para Protocolo".
  - **Registros contábeis:** "Registrar Deduções e Inserções", com busca de despesa e percentual, e
    "Registros das Despesas Orçamentárias".
  - **Emendas:** "Busca por Emendas" e "Emendas Selecionadas".
  - Evidência: `cmj/loa/forms/f_agrupamento.py::AgrupamentoForm.__init__`,
    `cmj/loa/models/m_agrupamento.py::Agrupamento`.

  O layout é o mesmo para todos os perfis que acessam a tela.
- LOA-AGR-021 [observado] O percentual da despesa começa em 100,0000000. Depois de incluir um
  registro, a tela volta o campo para 100,0000000. Até LOA-AGR-101, era 100,00. Evidência:
  `cmj/loa/forms/f_agrupamento.py::AgrupamentoForm.__init__`,
  `_frontend/v2018/src/__apps/loa/agrupamento/AgrupamentoUpdate.js:293`.

### Registros contábeis do agrupamento

- LOA-AGR-030 [observado] Incluir um registro envia
  `POST /api/loa/agrupamentoregistrocontabil/create_for_agrupamento_update/` com a despesa escolhida
  na busca ou com os dados digitados, e o percentual.
  - O percentual não pode ser zero. Pela mensagem do serializer, valores negativos são deduções
    (Art. 1º) e positivos são inserções (Art. 2º). As deduções padrão da LOA só aceitam percentual
    negativo (LOA-AGR-034).
  - Sem despesa escolhida, o servidor exige que órgão, unidade, função, subfunção e fonte existam nos
    anexos da LOA, e cria a despesa e, se preciso, programa, ação e natureza.
  - Com `loa.forcar_detalhamento_de_fonte`, uma despesa com fonte terminada em `.000` é trocada por
    outra com a fonte detalhada.
  - Uma mesma despesa não entra duas vezes no agrupamento.
  - Evidência:
    `cmj/api/loa/views/agrupamentoregistrocontabil.py::AgrupamentoRegistroContabilSerializer`,
    `cmj/api/loa/views/agrupamentoregistrocontabil.py::AgrupamentoRegistroContabilViewSet.create_for_agrupamento_update`.

- LOA-AGR-031 [observado] Gravar um registro contábil do agrupamento dispara `Agrupamento.sync()`
  (LOA-AGR-033). Excluir um registro apaga, nas emendas do agrupamento, os registros com a mesma
  despesa. Evidência: `cmj/loa/signals.py:41-70`.
- LOA-AGR-032 [observado] A busca e a exclusão de registros funcionam como na edição da emenda
  (LOA-EMD-060 e LOA-EMD-062), com duas diferenças:
  - destaca qualquer termo da busca, sem o mínimo de 3 letras;
  - não avisa quando há mais de 10 resultados.
  - Evidência: `_frontend/v2018/src/__apps/loa/agrupamento/AgrupamentoUpdate.js:325-352`,
    `_frontend/v2018/src/__apps/loa/agrupamento/AgrupamentoUpdate.js:198-246`.

  O rodapé de totais não é preenchido.
- LOA-AGR-033 [observado] `Agrupamento.sync()` refaz os registros contábeis de cada emenda do
  agrupamento, exceto as da fase -10, que o manager padrão oculta:
  - apaga os registros da emenda;
  - cria um registro por registro do agrupamento, no valor de valor da emenda × percentual ÷ 100;
  - quando os percentuais somam zero, joga a diferença de arredondamento na última dedução e na
    última inserção, para que cada lado feche com o valor da emenda.
  - Evidência: `cmj/loa/models/m_agrupamento.py::Agrupamento.sync`.

### Emendas do agrupamento

- LOA-AGR-040 [observado] "Emendas Selecionadas" lista todas as emendas do agrupamento, inclusive as da
  fase -10 (`GET /api/loa/agrupamento/<pk>/emendas/`). Cada item mostra:
  - tipo e se a emenda permite junção em coletiva;
  - valor, indicação e finalidade, com link para a edição da emenda;
  - parlamentares;
  - fase: vermelha na 10, amarela na 12 e verde nas demais.
  - Evidência: `cmj/api/loa/views/agrupamento.py::AgrupamentoViewSet.emendas`,
    `cmj/api/loa/views/agrupamento.py::AgrupamentoViewSet.get_emendas`,
    `_frontend/v2018/src/__apps/loa/agrupamento/AgrupamentoUpdate.js:385-430`,
    `_frontend/v2018/src/__apps/loa/agrupamento/AgrupamentoUpdate.js:583-614`.

- LOA-AGR-041 [observado] A busca de emendas exige ao menos 3 letras e consulta
  `/api/loa/emendaloa/search/`.
  - O resultado traz emendas do ano da LOA com fase menor que 17, filtradas pelo tipo do agrupamento
    quando ele não é "Não selecionado".
  - Ficam de fora as que já estão na lista de selecionadas. As que estão em outro agrupamento
    aparecem no fim, só como informação (LOA-AGR-096).
  - Emendas na fase 10 aparecem sem o botão de incluir.
  - Evidência: `_frontend/v2018/src/__apps/loa/agrupamento/AgrupamentoUpdate.js:432-546`,
    `cmj/api/loa/views/emendaloa.py::EmendaLoaViewSet.search`.

- LOA-AGR-042 [observado] Incluir uma emenda envia `POST /api/loa/agrupamentoemendaloa/`. Fases aceitas,
  ano e fase resultante seguem LOA-FASE-058 a LOA-FASE-060.
  - Uma emenda só pertence a um agrupamento; a tentativa de incluí-la em outro dá erro.
  - Gravar o vínculo dispara `Agrupamento.sync()`, que **substitui** os registros contábeis da emenda
    pelos do agrupamento.
  - Por fim, a finalidade é gerada por I.A. (LOA-AGR-050).
  - Evidência: `cmj/api/loa/views/agrupamentoemendaloa.py::AgrupamentoEmendaLoaViewSet`,
    `cmj/loa/signals.py::signal_post_agrupamentoemendaloa`,
    `cmj/loa/models/m_agrupamento.py::AgrupamentoEmendaLoa`.

- LOA-AGR-043 [observado] Remover uma emenda envia `POST /api/loa/agrupamentoemendaloa/delete/`. A
  emenda da fase -10 não pode ser removida (LOA-FASE-042). Antes de desfazer o vínculo, o servidor
  sincroniza o agrupamento e a emenda, e ignora erros nesses passos (só os registra no log). A emenda
  sai do agrupamento com os registros que tinha por ele (LOA-AGR-046) e na mesma fase. Depois, a
  finalidade é gerada de novo (LOA-AGR-050 e 053). Evidência:
  `cmj/api/loa/views/agrupamentoemendaloa.py::AgrupamentoEmendaLoaViewSet.delete`.
- LOA-AGR-044 [observado] Os erros de inclusão e de remoção aparecem em um alerta na própria lista.
  Evidência: `_frontend/v2018/src/__apps/loa/agrupamento/AgrupamentoUpdate.js:417-420`,
  `_frontend/v2018/src/__apps/loa/agrupamento/AgrupamentoUpdate.js:512-516`.

### Finalidade

- LOA-AGR-050 [observado] Depois de cada inclusão ou remoção de emenda, o servidor tenta gerar a
  finalidade por I.A.:
  - **Unidade e entidade iguais em todas as emendas:** grava a finalidade gerada.
  - **Unidades ou entidades diferentes:** apaga a finalidade, sem aviso na tela.
  - **Falha da I.A.:** apaga a finalidade e devolve o aviso, que a tela mostra (LOA-AGR-090).
  - Evidência: `cmj/loa/models/m_agrupamento.py::Agrupamento.update_finalidade_com_ia`,
    `cmj/api/loa/views/agrupamentoemendaloa.py::AgrupamentoEmendaLoaViewSet.atualizar_finalidade`.

  A finalidade digitada é mantida, salvo com unidades ou entidades diferentes (LOA-AGR-053). Ver
  GENIA-LOA-004 e GENIA-LOA-006.
- LOA-AGR-051 [observado] Ctrl+clique na finalidade pede a geração por I.A.
  (`PATCH /api/loa/agrupamento/<pk>/generate_finalidade_global/`). Enquanto espera, o campo fica
  somente leitura com "Atualizando com I.A...". Se a geração falha, o erro aparece como mensagem
  (LOA-AGR-090) e o campo volta ao texto gravado no servidor, editável. Substitui a digitada
  (LOA-AGR-053). Evidência:
  `cmj/api/loa/views/agrupamento.py::AgrupamentoViewSet.generate_finalidade_global`,
  `_frontend/v2018/src/__apps/loa/agrupamento/AgrupamentoUpdate.js:634-657`.
- LOA-AGR-052 [observado] Ao abrir a tela e depois de cada inclusão ou remoção, o campo de finalidade
  mostra "Atualizando..." até receber o valor do servidor. Evidência:
  `_frontend/v2018/src/__apps/loa/agrupamento/AgrupamentoUpdate.js:389`,
  `_frontend/v2018/src/__apps/loa/agrupamento/AgrupamentoUpdate.js:569-574`,
  `_frontend/v2018/src/__apps/loa/agrupamento/AgrupamentoUpdate.js:503`.

### Autosave

- LOA-AGR-060 [observado] O autosave reage ao evento `change` dos campos do formulário. Cada mudança
  envia `PATCH /api/loa/agrupamento/<pk>/` com `{campo: valor}`. É assim que nome, tipo e finalidade
  são gravados. Se dá certo, a tela recarrega os registros contábeis. Só os campos do model geram
  PATCH (LOA-AGR-063), e a falha aparece na tela (LOA-AGR-064). Evidência:
  `_frontend/v2018/src/__apps/loa/agrupamento/AgrupamentoUpdate.js:657-680`.
- LOA-AGR-061 [retirada] Campos que não são do model também geravam PATCH: as buscas, os campos
  `despesa_*` e `perc_despesa`. O serializer os ignorava. Substituída por LOA-AGR-063.
- LOA-AGR-062 [observado] Enter não envia o formulário. No campo de busca de despesa, Enter seleciona o
  resultado quando há só um. Evidência:
  `_frontend/v2018/src/__apps/loa/agrupamento/AgrupamentoUpdate.js:620-632`.

### Emendas coletivas

- LOA-AGR-070 [observado] O botão de pré-visualização abre
  `GET /api/loa/agrupamento/<pk>/view/?model=1` em nova aba.
  - O PDF tem uma emenda coletiva por conjunto de unidade e entidade, montada pelas regras de
    LOA-FASE-021. A prévia inclui as emendas da fase -10.
  - Sem coletiva possível, o PDF tem uma página "Nenhuma Emenda gerada", com o total de emendas e de
    conjuntos.
  - Se o agrupamento não tem finalidade, a prévia pede a finalidade automática à I.A. (GENIA-LOA-005).
  - Só quem edita o agrupamento abre a prévia (LOA-AGR-003).
  - Evidência: `cmj/api/loa/views/agrupamento.py::AgrupamentoViewSet.view`,
    `cmj/loa/models/m_agrupamento.py::Agrupamento.preparar_dados_para_coletiva`,
    `cmj/loa/forms/f_agrupamento.py::AgrupamentoForm.__init__`.

- LOA-AGR-071 [observado] "Gerar Emendas Coletivas"
  (`POST /api/loa/agrupamento/<pk>/gerar_emenda_coletiva/`) cria uma coletiva por conjunto com mais
  de uma emenda. Cada coletiva recebe:
  - como valor, a soma dos valores por parlamentar;
  - os parlamentares com os valores somados;
  - as inserções e deduções somadas por despesa;
  - a finalidade do agrupamento ou, sem ela, a automática.
  - Evidência: `cmj/loa/models/m_agrupamento.py::Agrupamento.gerar_emendas_coletivas`,
    `_frontend/v2018/src/__apps/loa/agrupamento/AgrupamentoUpdate.js:129-157`.

  Fases e dono seguem LOA-FASE-017, LOA-FASE-018 e LOA-FASE-071: sem responsável pelas Emendas
  Coletivas na LOA, a geração é recusada com mensagem de erro. A tela mostra quantas coletivas
  foram criadas e vai para o detalhe do agrupamento, ou avisa que nenhuma foi (LOA-AGR-090).
- LOA-AGR-072 [implementado] "Cancelar Emendas Coletivas" devolve o agrupamento à edição contábil. A
  tela pede confirmação e chama `POST /api/loa/agrupamento/<pk>/cancelar_emendas_coletivas/`, e o
  servidor, numa transação:
  - exclui as coletivas geradas pelo agrupamento, se houver;
  - devolve para a fase 15 as emendas do agrupamento nas fases -10 (LOA-FASE-056) e 17
    (LOA-FASE-057), desfazendo o vínculo com a coletiva. As demais fases não mudam;
  - registra o usuário no histórico de fase (LOA-FASE-067).
  - Evidência: `cmj/loa/models/m_agrupamento.py::Agrupamento.cancelar_emendas_coletivas`,
    `cmj/api/loa/views/agrupamento.py::AgrupamentoViewSet.cancelar_emendas_coletivas`,
    `_frontend/v2018/src/__apps/loa/agrupamento/AgrupamentoUpdate.js:159-190`.

  Sem coletivas, o botão só devolve as emendas da fase 17. Se alguma coletiva gerada já está na fase
  20 ou acima, em tramitação, o cancelamento é recusado com mensagem e nada muda. A resposta informa
  quantas coletivas foram excluídas e quantas emendas voltaram à 15, e a tela recarrega e mostra esse
  resultado (LOA-AGR-090). Decidido em 2026-11-20.

### Liberar para protocolo

- LOA-AGR-080 [observado] O botão "Liberar para Protocolo" envia o formulário por POST. Antes de
  qualquer outra coisa, o `clean()` exige:
  - ao menos um registro contábil no agrupamento;
  - percentuais que somem zero.
  - Evidência: `cmj/loa/forms/f_agrupamento.py::AgrupamentoForm.__init__`,
    `cmj/loa/forms/f_agrupamento.py::AgrupamentoForm.clean`.

- LOA-AGR-081 [observado] Com o formulário válido, as emendas do agrupamento e as coletivas geradas
  passam para a fase 17, conforme LOA-FASE-016, salvo o bloqueio de LOA-AGR-082 e com o aviso de
  LOA-AGR-083. Todas são salvas, mesmo as que já estavam na 17 ou acima. O `save()` do formulário não
  grava os campos do próprio agrupamento, que dependem só do autosave. Depois, a tela vai para o
  detalhe. Evidência: `cmj/loa/forms/f_agrupamento.py::AgrupamentoForm.save`,
  `cmj/loa/views/v_agrupamento.py::AgrupamentoCrud.UpdateView.get_success_url`.

## Dúvidas

- D11. Em que fases a emenda recebe a finalidade global pelo botão de LOA-AGR-098? As
  selecionadas podem estar nas fases 15, 17 e -10. Decisão (2026-12-01): só na fase 15; as das
  fases 17 e -10 ficam como estão, e a mensagem diz quantas ficaram de fora.
- D12. A emenda devolvida pelo botão da edição dela continuava no agrupamento, na fase 10, com
  os registros vindos dele e bloqueando a liberação; a devolvida por esta tela saía dele. O
  agrupamento recusa incluir emenda na fase 10 (LOA-FASE-058). Decisão (2026-12-02): a emenda que
  volta para a fase 10 sai do agrupamento e fica livre para a edição normal, mantendo os registros
  que tinha por ele (LOA-AGR-100).
- D13. Na fase 10, o autor altera tipo, entidade e unidade; dentro do agrupamento, os percentuais
  dele eram reaplicados mesmo com outra unidade, e a mudança para modificativa deixava a emenda
  sem registros. Decisão (2026-12-02): mudar tipo, entidade, unidade ou finalidade na fase 10
  apaga os registros e recria a dedução padrão da LOA, só nessa fase (LOA-EMD-087 de
  `docs/specs/loa/edicao-emenda.md`).
- D14. A saída pela edição da emenda gera de novo a finalidade do agrupamento, como a lixeira?
  Decisão (2026-12-02): não gera; o editor usa o Ctrl+clique quando quiser.
- D15. Com 5 casas, como o percentual aparece nas listas do agrupamento? As opções eram sempre 5
  casas, nenhum zero à direita, ou de 2 a 5 casas. Decisão (2026-12-03): de 2 a 5 casas, sem os
  zeros à direita da segunda (LOA-AGR-101). Com o pedido de 7 casas, no mesmo dia, o critério
  ficou o mesmo, até a sétima casa.
- D16. A trava de LOA-AGR-102, 103 e LOA-FASE-073 vale só para a fase 20 ou para a 20 e as
  seguintes (25, 30, 40, 50, 60 e 99)? No banco de dev, os agrupamentos de 2025 e 2026 têm
  emendas nas fases 30, 60 e 99 e nenhuma na 20: só com a 20, eles continuariam abertos à edição
  contábil, e o `sync()` reescreveria registros de emendas finalizadas. Recomendação: a 20 e as
  seguintes, como LOA-FASE-055 e o cancelamento das coletivas (LOA-AGR-072). Decisão
  (2026-12-07): a 20 e as seguintes.
- D17. Quem a trava alcança: só o editor contábil, ou também o Operador da LOA? Recomendação: só o
  editor contábil; o Operador da LOA e o superusuário editam em qualquer fase (LOA-FASE-065).
  Decisão (2026-12-07): só o editor contábil.
- D18. O que conta como "emenda do agrupamento" para a trava: as emendas incluídas nele, as
  coletivas geradas por ele, ou as duas? No banco de dev, 8 dos 30 agrupamentos de 2027 têm a
  coletiva na fase 20, e 48 dos de 2025 e 2026 têm emendas próprias na fase 20 ou acima.
  Recomendação: as duas. Decisão (2026-12-07): as duas.
- D19. O que acontece na tela do agrupamento em tramitação? Recomendação: a edição volta ao
  detalhe com aviso, e a cópia e a prévia continuam, porque não alteram o agrupamento. A
  alternativa é abrir a tela só para leitura, o que pede mudar o v2018. Decisão (2026-12-07): a
  edição volta ao detalhe; cópia e prévia continuam.

Em 2026-12-07, D16 a D19 viraram LOA-AGR-102 a 104 e LOA-FASE-073 de
`docs/specs/loa/fases-emenda.md`.

- D8. Em que fases a emenda pode ser devolvida por esta tela? Na busca aparecem as fases 10, 12 e
  15; nas selecionadas, 15, 17 e -10. O botão da edição da emenda só age nas fases 15 e 17
  (LOA-FASE-069). O editor contábil não faz hoje a transição 12 → 10 (LOA-FASE-053). Decisão
  (2026-11-26): fases 12, 15 e 17, só por esta tela. A edição da emenda continua com 15 e 17.
- D9. A busca mostra emendas que estão em outro agrupamento, sem dizer qual, e a seta delas só dá
  erro. Devolver uma delas a tira daquele agrupamento, ou a devolução é recusada? Decisão
  (2026-11-26): elas continuam na busca só como informação, sempre no fim da lista, com o
  agrupamento em que estão e sem os botões. O servidor recusa devolvê-las por esta tela
  (LOA-AGR-096).
- D10. O clique devolve direto ou pede confirmação antes? Decisão (2026-11-26): pede confirmação,
  com `confirm()`, como o cancelamento das coletivas.

Em 2026-11-20, D1 virou LOA-AGR-082 e LOA-AGR-090, D2 virou LOA-AGR-083, D3 virou
LOA-AGR-053, D4 virou LOA-AGR-063 e LOA-AGR-064, D5 virou LOA-AGR-003, D6 virou LOA-AGR-045 a
LOA-AGR-047 e D7 virou LOA-AGR-012.

## Fora do escopo

- Regras de fase, inclusão em agrupamento e coletiva: `docs/specs/loa/fases-emenda.md`.
- Prompt, modelo e tratamento de erro da I.A.: `docs/specs/genia/ementa-emenda-coletiva.md`.
- Listagem, detalhe e exclusão do agrupamento.
- Conteúdo dos modelos de PDF da coletiva (`loa/pdf/agrupamento_preview.html`).
- Edição da emenda: `docs/specs/loa/edicao-emenda.md`.
