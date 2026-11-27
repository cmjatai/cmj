# Serviço do model: contrato

Status: implementado na etapa 1 (CRUD gerado); SRV-CTR-013, 018, 026 e 027 acordadas para a
etapa 2 (API gerada)
Última verificação: 2026-11-27 (commit `31f8f427d`)
Código principal: `autobase/`, `autocrud/autocrud.py`, `cmj/core/services/s_model.py`,
`cmj/settings/drf.py`
Testes: `autobase/test_autobase.py`, `autocrud/test_autocrud_servico.py`,
`cmj/core/test_s_model.py`

A regra de negócio de um model fica num só lugar, o serviço do model, e serve a qualquer
interface: o CRUD gerado (`autocrud`), a API gerada (`autoapi`) e o form do legado. Para que os
geradores apliquem a regra sem `@customize` nem `customize_crud`, o serviço segue um contrato:
um conjunto fixo de métodos, com nomes e assinaturas conhecidos.

Hoje cada serviço tem métodos de nomes próprios. A API da emenda, por exemplo, precisa de
`@customize` para chamar `visiveis` e `validar_alteracao`, e converte o erro à mão. Esta spec
nasce das dúvidas D17 a D21 do crud8, encerrado sem merge (commit `96661564c`); a D17 (o serviço
mora no app do model) já estava decidida.

## Escopo

- **Contrato:** a classe base dos serviços, o serviço nulo para model sem serviço e a ligação do
  serviço ao model.
- **Pontos de entrada, em etapas:**
  1. CRUD gerado (`autocrud/autocrud.py`): listagem, detalhe, criação, alteração e exclusão.
     Feita.
  2. API gerada (`autoapi/autoapi.py`): `get_queryset`, `validate` do serializer, gravação,
     exclusão, `expand`, resposta condicional e o WebSocket do painelset, que dependem do
     `restricts_queryset`. Muda comportamento existente e as specs `docs/specs/api/acesso.md` e
     `docs/specs/api/gerador.md`.
  3. Form do legado de cada model, quando o model for migrado (D17).
- **Legado tocado, sem mudança nesta etapa:**
  - os serviços da LOA, que aderem ao contrato quando o model deles for migrado; até lá, os
    geradores os tratam como model sem serviço, porque não herdam da base;
  - o `CmjSerializerMixin`, que hoje preenche `owner` e `modifier` na gravação pela API;
  - o `restricts_queryset` do `autoapi`, tratado na etapa 2.

## Regras

### Forma

- SRV-CTR-001 [implementado] O serviço de um model é o atributo de classe `service` do model,
  instância de uma classe que herda da base do contrato. Toda interface o alcança por
  `Model.service` ou pelo objeto. Um `service` que não herda da base, como os da LOA, não adere
  ao contrato. Evidência: `autobase/services.py:97-105`.
- SRV-CTR-002 [implementado] A base implementa cada método do contrato com o comportamento
  padrão. Um serviço que não sobrescreve nada se comporta como um model sem serviço: todos os
  registros, nenhuma restrição, nenhuma recusa. Evidência: `autobase/services.py:18-68`.
- SRV-CTR-003 [implementado] Para um model sem `service` que adira ao contrato, os geradores
  usam o serviço nulo, ligado ao model: a camada do projeto apontada nas settings
  (SRV-CTR-015) ou, sem essa configuração, a base genérica. Serviço global que não herda da base
  interrompe a montagem. O gerador tem um caminho só, sem `if` para o caso sem serviço.
  Evidência: `autobase/services.py:71-105`, `autocrud/autocrud.py:340-342`.
- SRV-CTR-004 [implementado] O serviço não guarda estado. Cada método recebe o usuário e o
  objeto como argumentos, nunca a requisição, o form ou o serializer. O usuário vem primeiro.
  Evidência: `autobase/services.py:35-68`.
- SRV-CTR-005 [implementado] O serviço conhece o model a que pertence (`service.model`). A
  ligação é feita quando o atributo é declarado na classe do model (`__set_name__`), sem a
  instância única por `__new__` dos serviços da LOA (`cmj/loa/services/s_emendaloa.py:25-28`).
  Evidência: `autobase/services.py:32-33`.

### Métodos

O conjunto, os nomes e as assinaturas foram decididos na D3; o `pode`, na D4; e o `validar` e o
`salvar`, na D5.

- SRV-CTR-006 [implementado] `visiveis(usuario, queryset)` devolve os registros que o usuário
  alcança. Padrão: o queryset inteiro. Evidência: `autobase/services.py:35-37`,
  `autocrud/autocrud.py:177-178`.
- SRV-CTR-007 [implementado] `pode(usuario, acao, obj=None)` diz se o usuário pode fazer a ação
  (`list`, `detail`, `create`, `update`, `delete`) com o registro, ou com o model quando não há
  registro. Ele só restringe: a rota continua exigindo a permissão do model, e o `pode` é
  perguntado depois dela. Padrão: permite. O serviço nunca amplia o acesso; conceder além da
  permissão do model, se um dia for preciso, entra como método novo com padrão "não concede"
  (D4). Evidência: `autobase/services.py:39-43`, `autocrud/autocrud.py:172-184`.
- SRV-CTR-008 [implementado] `opcoes(usuario, campo, queryset)` devolve as escolhas de um campo
  de relação, pelo nome do campo. Padrão: o queryset recebido. Evidência:
  `autobase/services.py:45-47`, `autocrud/autocrud.py:83-86`.
- SRV-CTR-009 [implementado] `iniciais(usuario)` devolve, num dicionário, os valores iniciais de
  um registro novo. Padrão: nenhum. O nome não é `novo` porque o método não cria nada.
  Evidência: `autobase/services.py:49-51`, `autocrud/autocrud.py:270-271`.
- SRV-CTR-010 [implementado] `validar(usuario, obj, relacoes, criando)` recusa a gravação
  levantando `ValidationError`. Padrão: não recusa nada. `obj` é o objeto com os dados já
  aplicados, ainda não salvo; `relacoes` é um dicionário `{campo_muitos_para_muitos:
  [objetos]}`; e `criando` é verdadeiro na criação. Ele roda no form e no serializer, para o erro
  aparecer no campo (SRV-CTR-017 e 018). Evidência: `autobase/services.py:53-55`,
  `autocrud/autocrud.py:96-108`.
- SRV-CTR-011 [implementado] `salvar(usuario, obj, relacoes, criando)` roda o `validar` de novo,
  grava o objeto e as relações muitos-para-muitos numa transação e devolve o objeto. A nova
  validação cobre quem grava fora de form e serializer, como task e command. O CRUD mostra um
  erro levantado no `salvar` como erro de campo, igual ao do `validar`; a API, na etapa 2
  (SRV-CTR-027). Evidência: `autobase/services.py:57-65`, `autocrud/autocrud.py:218-228`.
- SRV-CTR-012 [implementado] `excluir(usuario, obj)` exclui o registro. Padrão: `obj.delete()`.
  Evidência: `autobase/services.py:67-68`, `autocrud/autocrud.py:290-297`.

### Como form e serializer chegam ao serviço

- SRV-CTR-017 [implementado] O form recebe o usuário e o serviço da view, por
  `get_form_kwargs`, e chama o `validar` no `_post_clean`, depois de o Django montar a instância
  com os dados e só se os campos estiverem válidos. O erro em dicionário vai para os campos, e o
  de um campo que o form não tem vai para os erros gerais. O CRUD gerado junta o mixin do
  contrato a qualquer form que use: o padrão, o achado pelo nome ou o declarado em
  `customize_crud`. Evidência: `autocrud/autocrud.py:65-116`, `autocrud/autocrud.py:213-216`,
  `autocrud/autocrud.py:417-421`.
- SRV-CTR-018 [acordado] O serializer pega o usuário da requisição no próprio contexto e chama o
  `validar` no `validate`, com uma cópia da instância com os dados aplicados (uma instância
  nova, na criação). Sem requisição, o usuário é `None` e conta como anônimo. A API gerada junta
  um mixin do contrato a qualquer serializer que use (etapa 2). Evidência:
  `cmj/api/serializers.py:92-94`.

### Recusa

- SRV-CTR-013 [acordado] A recusa é `django.core.exceptions.ValidationError`, com um dicionário
  `{campo: mensagem}` quando o erro é de um campo. O CRUD mostra o erro no campo
  (SRV-CTR-017), e a API o devolve com o campo (etapa 2, D5). Hoje a emenda achata o erro com
  `e.messages` e perde o campo. Evidência: `cmj/api/loa/views/emendaloa.py:119-125`,
  `autocrud/autocrud.py:110-116`.

### Auditoria

- SRV-CTR-014 [implementado] Em model com `owner` e `modifier` apontando para o usuário, o
  `salvar` da camada do projeto preenche `owner` na criação e `modifier` em toda gravação, com o
  usuário recebido. Um `owner` vindo do cliente não vale: na alteração, fica o gravado, como a
  API já faz (`cmj/api/serializers.py:139-145`). Evidência: `cmj/core/services/s_model.py:17-47`.

### Onde mora

- SRV-CTR-015 [implementado] A base genérica fica num pacote novo, compartilhado pelo `autoapi`
  e pelo `autocrud` (`autobase/`), sem importar nada de `sapl` nem de `cmj`. A camada do
  projeto fica em `cmj/core/services/s_model.py`, herda da base genérica e acrescenta o que é do
  projeto, como a auditoria (SRV-CTR-014). Os geradores a recebem pelo caminho em
  `settings.AUTOBASE["GLOBAL_SERVICE"]`. Evidência: `cmj/settings/drf.py:48-52`,
  `autobase/services.py:89-95`.
- SRV-CTR-016 [implementado] Os métodos do contrato têm nomes em português, como os serviços do
  domínio. Evidência: `autobase/services.py:35-68`.

## Requisitos de segurança

Etapa 1, CRUD gerado:

- SRV-CTR-020 [implementado] A listagem mostra só os registros de `visiveis`. Item da
  varredura: 1. Evidência: `autocrud/autocrud.py:177-178`.
- SRV-CTR-021 [implementado] Detalhe, alteração e exclusão de um registro fora de `visiveis`
  respondem 404, como se ele não existisse. Item da varredura: 1. Evidência:
  `autocrud/autocrud.py:177-184`.
- SRV-CTR-022 [implementado] Criação, alteração e exclusão exigem a permissão da rota e o `pode`
  do serviço para a ação e o registro. A recusa do `pode` responde 403 e não grava nada; sem a
  permissão da rota, o `pode` nem é perguntado. Item da varredura: 1. Evidência:
  `autocrud/autocrud.py:172-184`.
- SRV-CTR-023 [implementado] As escolhas de um campo de relação no form vêm de `opcoes`. Um valor
  enviado fora delas é recusado pelo form, e não apenas escondido da tela. Item da varredura: 1.
  Evidência: `autocrud/autocrud.py:83-86`.
- SRV-CTR-024 [implementado] O usuário passado ao serviço é sempre o da requisição, nunca um valor
  vindo dos dados enviados. Item da varredura: 1. Evidência: `autocrud/autocrud.py:172-184`,
  `autocrud/autocrud.py:213-228`.
- SRV-CTR-025 [implementado] A recusa do `validar` devolve o form com os erros, sem gravar nada.
  Item da varredura: 1. Evidência: `autocrud/autocrud.py:96-108`.

Etapa 2, API gerada:

- SRV-CTR-026 [acordado] O `restricts_queryset` reconhece o serviço com `visiveis` próprio. Com
  isso, o `expand`, a resposta condicional e o WebSocket do painelset não entregam o conteúdo de
  registros fora de `visiveis`. Hoje ele olha só o `get_queryset` do viewset. Item da varredura:
  5. Evidência: `autoapi/autoapi.py:319-325`.
- SRV-CTR-027 [acordado] A API aplica `validar` no `validate` do serializer, com resposta 400 e
  os campos, e `pode` em PUT, PATCH e DELETE, com resposta 403. Item da varredura: 1. Evidência:
  `autoapi/autoapi.py:538-541`, `cmj/api/serializers.py:82-90`.

Itens 2, 3, 4, 6 e 7 da varredura: o contrato não serializa campos, não toca arquivos, não executa
comandos e não dispara tarefa cara. A única configuração lida é o caminho do serviço global, e um
caminho inválido interrompe a montagem.

## Riscos de segurança

Nenhum risco encontrado nos itens 1 a 7 (2026-11-27), no código que a etapa 1 toca.

## Dúvidas

- D1. Forma do contrato (D18 do crud8). Opções:
  - (a) classe base com um conjunto fixo de métodos e implementação padrão em cada um; adesão
    por herança; serviço nulo para model sem serviço;
  - (b) base abstrata (`ABC` com `@abstractmethod`), que obriga cada serviço a implementar todos
    os métodos;
  - (c) serviços livres, como hoje, com `@customize` e `customize_crud` em cada interface.

  Recomendação: (a). Na (b), a maioria dos serviços seria feita de métodos vazios, porque a
  maioria dos models não tem regra. Decisão: (a) (responsável, 2026-11-27).
- D2. Onde mora a base e em que língua ficam os nomes dos métodos. Os geradores são genéricos e não
  importam nada de `sapl` nem de `cmj`, mas precisam do serviço nulo. Opções:
  - (a) base genérica num pacote novo, compartilhado pelo `autoapi` e pelo `autocrud` (por exemplo
    `autobase/`, que depois recebe também a base comum dos registros); uma camada do projeto em
    `cmj/core/services/s_model.py` herda dela e acrescenta a auditoria (SRV-CTR-014); nomes em
    português, como os serviços da LOA;
  - (b) a mesma divisão, com os nomes em inglês, como o código dos geradores;
  - (c) tudo em `cmj/core/services/s_model.py`, e os geradores recebem a base por configuração.

  Recomendação: (a). Decisão: (a) (responsável, 2026-11-27).
- D3. Conjunto, nomes e assinaturas dos métodos (SRV-CTR-006 a 012), o serviço sem estado
  (SRV-CTR-004) e a ligação ao model (SRV-CTR-005). Opções: (a) os sete métodos, com `novo`
  renomeado para `iniciais`; (b) só `visiveis`, `pode`, `validar`, `salvar` e `excluir` agora;
  (c) os sete, sem o parâmetro `criando`. Recomendação: (a). Decisão: (a) (responsável,
  2026-11-27). O responsável perguntou como o `clean` do form e o `validate` do serializer
  chegam ao usuário: tratado na D5.
- D4. Como o `pode` se combina com a permissão do model. Hoje a rota do CRUD exige a permissão do
  model (`autocrud/autocrud.py:98-104`), e a API, a do `SaplModelPermissions`. A emenda vai além:
  concede a criação ao operador de autor sem `add_emendaloa`
  (`cmj/api/loa/views/emendaloa.py:43-45`) e restringe a edição por fase. Opções:
  - (a) a rota continua exigindo a permissão do model, e o `pode` só restringe, por ação e por
    registro; padrão: permite. O serviço nunca amplia o acesso. Se um dia for preciso conceder
    além da permissão do model, um método novo com padrão "não concede" estende o contrato sem
    quebrá-lo;
  - (b) o `pode` decide sozinho, com padrão igual à permissão do model; a rota passa a perguntar
    ao serviço. O serviço pode ampliar ou restringir, mas a configuração do que é público
    (`public` do CRUD e regras da API) teria de ir para ele;
  - (c) dois métodos: `concede(usuario, acao)`, que pode liberar a rota sem a permissão do model
    (padrão: não concede), e `pode(usuario, acao, obj)`, que restringe por registro (padrão:
    permite). É o desenho da emenda hoje.

  Recomendação: (a). Decisão: (a) (responsável, 2026-11-27).
- D5. O que o `validar` recebe, quando roda e como o form e o serializer chegam ao usuário.
  Como cada camada recebe o usuário:
  - o serializer tem a requisição no contexto (`cmj/api/serializers.py:92-94`), e o DRF
    converte em 400, com os campos, o `ValidationError` do Django levantado dentro do
    `validate`;
  - o form recebe o usuário da view por `get_form_kwargs`, como os forms da LOA
    (`cmj/loa/forms/f_emendaloa.py:658`), e chama o `validar` no `_post_clean`, depois de o
    Django montar a instância com os dados;
  - os geradores juntam um mixin do contrato a qualquer form ou serializer usado (o padrão, o
    achado pelo nome ou o declarado na customização).

  Opções:
  - (a) o `validar` recebe o objeto com os dados aplicados, ainda não salvo, e as relações à
    parte; roda no form e no serializer, para o erro aparecer no campo; e o `salvar` padrão o
    roda de novo, para cobrir task e command, com os geradores mostrando um erro tardio como
    erro de campo;
  - (b) como (a), mas o `salvar` não revalida: quem grava fora de form e serializer chama o
    `validar` antes;
  - (c) o `validar` roda só dentro do `salvar`: form e serializer não o chamam, e os geradores
    convertem o erro da gravação em erro de campo;
  - (d) o `validar` recebe um dicionário com os dados e o objeto atual (nenhum na criação).

  Recomendação: (a). Decisão: (a) (responsável, 2026-11-27).

## Fora do escopo

- A adesão dos serviços da LOA ao contrato e o fim do `@customize` da emenda: quando o model for
  migrado.
- O conteúdo do form padrão do CRUD (layout do `layouts.yaml`) e os templates.
- A base comum dos registros do `autoapi` e do `autocrud`.
