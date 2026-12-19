# CMS: despachante do endereço de conteúdo

Status: implementado
Última verificação: 2026-11-29 (commit `ac37497f5`)
Código principal: `cmj/cms/services/s_despacho.py`, `cmj/cms/views/v_despachante.py`,
`cmj/v8/urls_raiz.py`, `cmj/urls.py`
Testes: `cmj/cms/tests/test_despachante.py`
Quando ler: Antes de mexer no ponto das rotas da troca de portal que decide se atende o `cms` ou o
portal atual.

Esta é a mini-spec da parte C2 do `roteiro.md`. O endereço de conteúdo do portal é o que sobra
depois de todas as outras rotas: hoje ele vai sempre para as telas do CMS atual (`cmj/sigad`). O
despachante é o ponto, nas rotas da troca de portal, que decide a cada requisição se quem
atende é o `cms` ou o portal atual. Nesta parte a lista do que o `cms` atende nasce vazia: o
despachante existe, conta o que passa por ele e entrega tudo ao portal atual. Nada muda em tela
nenhuma, com ou sem o cookie.

As três dúvidas foram decididas pelo responsável em 2026-11-29, e todas as regras estão
implementadas, com teste. As regras gerais da convivência estão em `roteiro.md`, CMS-ROT-001 a
008, e aqui viram comportamento do despachante.

## Escopo

- App que recebe o serviço: `cmj.cms`. A montagem das rotas fica em `cmj/v8/urls_raiz.py`, que é
  o módulo das rotas da troca de portal.
- Pontos de entrada planejados: as duas rotas de conteúdo, a geral e a de `/parlamentar/`, só
  no conjunto de rotas da troca de portal.
- Legado tocado: `cmj/urls.py`, que passa a expor também a lista de rotas sem o CMS, sem mudar a
  lista completa; `cmj/v8/urls_raiz.py`; e o teste da V8-PORTAL-002. O sigad não muda.
- Spec que muda: `docs/specs/v8/portal.md`, no texto da V8-PORTAL-002.

## Regras

### Montagem das rotas

- CMS-DSP-001 [implementado] `cmj/urls.py` expõe duas listas: a de todas as rotas do portal menos as
  do CMS, e a completa, que é a primeira seguida das rotas do CMS. A lista completa continua
  igual à de hoje, na mesma ordem.
  Evidência: `cmj/urls.py:139-140`.
- CMS-DSP-002 [implementado] As rotas da troca de portal usam a lista sem o CMS e, depois dela, as
  rotas do CMS com as duas de conteúdo trocadas: cada uma mantém o padrão, lido da rota
  original e não redigitado, e o nome, e aponta para o despachante. As demais rotas do CMS
  passam sem mudança.
  Evidência: `cmj/v8/urls_raiz.py::autocrud`,
  `cmj/cms/services/s_despacho.py::RotasComDespachante.rotas`.
- CMS-DSP-003 [implementado] O `reverse` de todo nome de rota dá o mesmo caminho nos dois conjuntos
  de rotas, e todo caminho resolve para o mesmo nome de rota nos dois.
  Evidência: `cmj/v8/urls_raiz.py::urlpatterns`.
- CMS-DSP-004 [implementado] Sem o cookie da troca de portal, as rotas de conteúdo resolvem para as
  mesmas views de hoje: o despachante não está no caminho.
  Evidência: `cmj/urls.py::urlpatterns_sem_cms`.
- CMS-DSP-005 [implementado] O `cms` não importa o sigad para montar as rotas: quem monta recebe a
  lista de rotas e as views a trocar, e é o módulo das rotas da troca de portal que as informa.
  Evidência: `cmj/cms/services/s_despacho.py::RotasComDespachante`, `cmj/v8/urls_raiz.py::autocrud`.

### Decisão

- CMS-DSP-010 [implementado] O despachante entrega a requisição ao portal atual, com os mesmos
  argumentos da rota, quando qualquer destas vale, nesta ordem: o método não é `GET` nem `HEAD`;
  o caminho tem ponto, menos o pedido de miniatura da mídia e o do pacote de fotos, cada um com
  o tipo dele ligado (`midia.md`, CMS-MID-002; `pacote-galeria.md`, CMS-PAC-020); o caminho
  começa por `j`; nenhum tipo está ligado; o endereço não leva,
  no `cms`, a um registro de tipo e seção ligados.
  Evidência: `cmj/cms/services/s_despacho.py::Despacho.decidir`.
- CMS-DSP-011 [implementado] A lista de tipos ligados fica num registro só, no código, e nasce
  vazia. Com ela vazia, o despachante não consulta o banco.
  Evidência: `cmj/cms/services/s_despacho.py::TIPOS_LIGADOS`,
  `cmj/cms/services/s_despacho.py::Despacho.decidir`.
- CMS-DSP-012 [implementado] Quem resolve um endereço no `cms` é uma peça trocável. Nesta parte ela
  não acha nada; a C3 põe no lugar a que lê os caminhos.
  Evidência: `cmj/cms/services/s_despacho.py::ResolvedorDeEndereco`,
  `cmj/cms/services/s_despacho.py::Despacho.from_settings`.
- CMS-DSP-013 [implementado] Quando o `cms` atende, a resposta é a da tela do `cms` ligada ao tipo.
  A recusa dela, por registro que o usuário não lê, é a resposta de endereço inexistente do v8,
  e a requisição não volta ao portal atual (`roteiro.md`, CMS-ROT-005).
  Evidência: `cmj/cms/views/v_despachante.py::DespachanteDoPortal.dispatch`,
  `cmj/cms/views/v_despachante.py::DespachanteDoPortal`.
- CMS-DSP-014 [implementado] A falha inesperada da tela do `cms` é registrada no log, com o caminho
  e o tipo do erro, e a requisição é atendida pelo portal atual. Resposta de endereço
  inexistente e de acesso negado não são falha.
  Evidência: `cmj/cms/views/v_despachante.py::DespachanteDoPortal.dispatch`.
- CMS-DSP-015 [implementado] A decisão fica num serviço que recebe o método, o caminho e o usuário,
  nunca a requisição. A view só chama o serviço e entrega a resposta de quem ele indicar.
  Evidência: `cmj/cms/services/s_despacho.py::Despacho`,
  `cmj/cms/views/v_despachante.py::DespachanteDoPortal`.

### Medição

- CMS-DSP-020 [implementado] Cada decisão soma um a um contador do portal, com dois rótulos: quem
  atendeu (`cms` ou `legado`) e o motivo, numa lista fechada: método, ponto, endereço curto,
  nada ligado, não encontrado, tipo não ligado, atendido e falha.
  Evidência: `cmj/cms/services/s_despacho.py::MedidorDeDespacho`,
  `cmj/cms/services/s_despacho.py::Decisao`.
- CMS-DSP-021 [implementado] Os rótulos do contador nunca levam o caminho, o usuário nem outro valor
  vindo da requisição.
  Evidência: `cmj/cms/services/s_despacho.py::MedidorDeDespacho.contar`.

## Requisitos de segurança

Modelagem feita em 2026-11-29 sobre as duas rotas de conteúdo, pelos sete itens da varredura de
`docs/specs/README.md`.

- CMS-DSP-030 [implementado] O despachante não dá acesso. Ele decide só pelo método, pelo caminho e
  pelo tipo do registro achado; a leitura é conferida pelo serviço do registro, na tela do
  `cms`, e pelo portal atual, na tela dele. Item da varredura: 1.
  Evidência: `cmj/cms/services/s_despacho.py::Despacho`.
- CMS-DSP-031 [implementado] Toda requisição que não é `GET` nem `HEAD` vai ao portal atual, com as
  conferências dele. Nenhuma rota do `cms` nesta parte altera dado. Item da varredura: 1.
  Evidência: `cmj/cms/services/s_despacho.py::Despacho.decidir`.
- CMS-DSP-032 [implementado] A requisição entregue ao portal atual, inclusive depois de falha do
  `cms`, passa pelas mesmas conferências de acesso de uma requisição sem o cookie.
  Item da varredura: 1.
  Evidência: `cmj/cms/views/v_despachante.py::DespachanteDoPortal.despacho_padrao`,
  `cmj/cms/views/v_despachante.py::DespachanteDoPortal.dispatch`.
- CMS-DSP-033 [implementado] O log de falha leva o caminho pedido e o tipo do erro, e não leva
  parâmetros da requisição, cabeçalhos, cookies nem dado do usuário. Item da varredura: 5.
  Evidência: `cmj/cms/views/v_despachante.py::DespachanteDoPortal.dispatch`.
- CMS-DSP-034 [implementado] O contador tem número fixo de séries: os rótulos saem de listas
  fechadas (CMS-DSP-020 e 021). Item da varredura: 7.
  Evidência: `cmj/cms/services/s_despacho.py::MedidorDeDespacho.contar`.
- CMS-DSP-035 [implementado] Com a lista de tipos vazia, o despachante não acrescenta consulta ao
  banco nem trabalho que cresça com o caminho pedido. Item da varredura: 7.
  Evidência: `cmj/cms/services/s_despacho.py::Despacho.decidir`.

Itens 2, 3, 4 e 6: a parte não serializa dado, não toca arquivo, não executa conteúdo e não lê
configuração.

## Desenho

| Peça | Onde | Padrão | Papel |
| --- | --- | --- | --- |
| `RotasComDespachante` | serviços do `cms` | Builder | Recebe uma lista de rotas e as views a trocar e devolve a lista com o despachante no lugar delas (CMS-DSP-002 e 005) |
| `TiposLigados` | serviços do `cms` | Registry | O que o `cms` atende, e a tela de cada tipo; nasce vazio (CMS-DSP-011) |
| `ResolvedorDeEndereco` | serviços do `cms` | Porta, com um Null Object | Acha o registro de um endereço no `cms` (CMS-DSP-012) |
| `Decisao` | serviços do `cms` | Value Object | Quem atende e por qual motivo |
| `Despacho` | serviços do `cms` | Service | Aplica as condições na ordem e devolve a decisão (CMS-DSP-010 e 015) |
| `MedidorDeDespacho` | serviços do `cms` | Gateway sobre o contador do portal | Soma a decisão, com rótulos de lista fechada (CMS-DSP-020) |
| `DespachanteDoPortal` | views do `cms` | Front Controller | Chama o serviço, chama a tela indicada e trata a falha (CMS-DSP-013 e 014) |

Cada peça recebe as colaboradoras no construtor. A view recebe a view do portal atual como
argumento, na montagem das rotas.

## Riscos de segurança

Nenhum: a parte não muda o comportamento de nenhuma tela existente (2026-11-29).

## Dúvidas

- D1. Rota de `/parlamentar/`. O CMS atual tem duas rotas de conteúdo: a geral e a dos endereços
  sob `/parlamentar/`, que é outra view. Opções: (a) as duas passam pelo despachante desde já,
  com a lista vazia; (b) só a geral agora, e a de `/parlamentar/` quando a página do parlamentar
  for migrada. Recomendação: (a): a integração nas rotas, que é a parte arriscada, é feita e
  conferida uma vez só. Decisão (2026-11-29): (a).
- D2. Medição (CMS-DSP-020). O portal ainda não tem métrica própria; tem as do
  `django_prometheus`, coletadas pelo Prometheus. Opções: (a) um contador do Prometheus, com os
  dois rótulos, que aparece no `/metrics` junto das demais e pode ir a um painel do Grafana;
  (b) só linha de log por decisão; (c) sem medição nesta parte. Recomendação: (a): com a lista
  vazia ele já mostra o volume de requisições de conteúdo, e depois mostra quanto o `cms`
  atende e quantas falhas houve. Decisão (2026-11-29): (a).
- D3. O que conta como falha do `cms` (CMS-DSP-014). Opções: (a) qualquer erro que não seja
  endereço inexistente nem acesso negado; a requisição vai ao portal atual; (b) só erros de uma
  lista, e os outros viram a página de erro. Recomendação: (a): é o que a D2 de `roteiro.md`
  decidiu, e a lista de (b) sempre deixaria um caso de fora. Decisão (2026-11-29): (a).

## Fora do escopo

- A peça que resolve o endereço nos caminhos do `cms` e a primeira tela ligada: a parte C3.
- A capa do portal, que já tem rota própria na troca de portal.
- O endereço curto, que continua na rota dele, antes das rotas de conteúdo.
- O painel do Grafana para o contador: fica para quando houver o que mostrar.
