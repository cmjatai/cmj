# CMS: navegação e atalhos

Status: implementado; aprovado pelo responsável em 2026-11-29
Última verificação: 2026-11-29 (commit `5be41569f`)
Código principal: `cmj/cms/models/m_navegacao.py`, `cmj/cms/services/s_navegacao.py`,
`cmj/cms/migrador/navegacao.py`, `cmj/cms/migrador/gravacao.py`,
`cmj/cms/conferencia/navegacao.py`
Testes: `cmj/cms/tests/test_navegacao.py`
Quando ler: Antes de mexer em navegação, item e atalho, na cópia dos menus ou na leitura das árvores
por usuário.

Esta é a mini-spec da primeira etapa da parte C6 do `roteiro.md`: os registros de navegação e a
cópia deles. No portal atual, o menu geral, a Transparência, o Acesso Rápido e os Serviços não
têm registro próprio: saem de marcações e de convenções postas nas classes do CMS (`dados.md`,
SIGAD-DAD-010 a 047). Aqui eles viram três registros, `Navegacao`, `ItemDeNavegacao` e `Atalho`,
copiados pelo migrador a cada execução. A segunda etapa, o orquestrador de trilhas, usa os itens
daqui como âncora e segue `trilhas.md`, que já está acordada.

As sete dúvidas foram decididas pelo responsável em 2026-11-29, todas na opção recomendada, e
todas as regras estão implementadas, com teste. As regras gerais estão em `modelo.md`, CMS-MOD-060 a 068,
em `servicos.md`, CMS-SRV-038, e em `migrador.md`, CMS-MIG-031, 051, 054 e 055. Os números vêm
de medição feita em 2026-11-29 no banco de desenvolvimento, com a sessão em somente leitura.

## O que os dados mostram

| Navegação | De onde vem | Tamanho hoje |
| --- | --- | --- |
| Menu geral | Classes marcadas para o menu, a partir das raízes | 67 classes marcadas, 9 raízes |
| Transparência | Árvore PNTP da classe `transparencia` | 105 itens |
| Acesso Rápido | Árvore PNTP da classe `acesso-rapido`, quase toda por relação entre classes | 49 relações |
| Serviços | Árvore PNTP da classe `servicos` | 15 itens, 6 por relação |
| Institucional | Árvore PNTP da classe `institucional`, a quarta raiz PNTP | 10 itens |

São 147 classes de redirecionamento por endereço e 5 por nome de rota; 7 delas não são públicas.
Outras 11 classes viram seção e também têm destino de redirecionamento.

## Escopo

- App que recebe o código: `cmj.cms`. Models em `models/m_navegacao.py`; serviço de leitura nos
  serviços; cópia no pacote do migrador.
- Pontos de entrada planejados: o command e a task do migrador, que já existem, e as rotas
  geradas `/api/cms/<model>/` dos três registros, que entram com o app, sem model público.
  Nenhuma tela nesta etapa.
- Legado tocado: `sapl/sanitize.py` (campo de HTML do atalho no saneamento global). O sigad é
  só lido.
- Fica para depois: o menu do site e a página da Transparência no v8 (partes D); o mapa do
  site, derivado das navegações; a trilha (segunda etapa desta parte).

## Regras

### Registros

- CMS-NAV-001 [implementado] A etapa cria `Navegacao`, `ItemDeNavegacao` e `Atalho`, com os campos
  de `modelo.md`, CMS-MOD-060 a 066 e 068.
  Evidência: `cmj/cms/models/m_navegacao.py::Navegacao`, `cmj/cms/models/m_navegacao.py::Atalho`,
  `cmj/cms/models/m_navegacao.py::ItemDeNavegacao`.
- CMS-NAV-002 [implementado] A navegação tem chave textual única e título. As chaves são `menu`,
  `transparencia`, `acesso-rapido`, `servicos`, `institucional` e `acesso-a-informacao`, a do
  painel do cabeçalho (`acesso-informacao.md`). A de uma árvore PNTP só existe quando a classe
  raiz existe e está marcada como PNTP.
  Evidência: `cmj/cms/models/m_navegacao.py::Navegacao`,
  `cmj/cms/migrador/navegacao.py::TransformadorDeNavegacoes`.
- CMS-NAV-003 [implementado] O banco garante: o atalho tem um alvo só (seção, página, caminho do
  portal ou endereço externo); só o item do tipo atalho aponta um atalho, e ele sempre aponta.
  O registro recusa item cujo pai é de outra navegação.
  Evidência: `cmj/cms/models/m_navegacao.py::Atalho.Meta`,
  `cmj/cms/models/m_navegacao.py::ItemDeNavegacao.Meta`,
  `cmj/cms/models/m_navegacao.py::ItemDeNavegacao.clean`.
- CMS-NAV-004 [implementado] O item de grupo e o de cabeçalho têm rótulo próprio. O de atalho usa o
  rótulo do atalho, e o separador não tem rótulo.
  Evidência: `cmj/cms/migrador/navegacao.py::TransformadorDeNavegacoes._rotulo`,
  `cmj/cms/services/s_navegacao.py::MontadorDeNavegacao._item`.
- CMS-NAV-005 [implementado] O caminho do portal guardado no atalho é relativo: começa por uma
  barra só, sem esquema nem host, e pode levar parâmetros. O endereço externo só aceita `http`
  e `https`.
  Evidência: `cmj/cms/services/s_navegacao.py::AlvosDeAtalho.classificar`,
  `cmj/cms/models/m_navegacao.py::Atalho.Meta`.
- CMS-NAV-006 [implementado] O subtítulo e a descrição do atalho são HTML, declarados no registro
  de campos de texto do `cms` e no saneamento global; o subtítulo não tem limite de tamanho
  (`transparencia.md`, D6). Rótulo, ícone e código de transparência são texto puro.
  Evidência: `cmj/cms/services/s_html.py::CAMPOS_DE_TEXTO`, `sapl/sanitize.py::RICH_TEXT_FIELDS`,
  `cmj/cms/migrador/navegacao.py::TransformadorDeNavegacoes._atalho`.

### Atalhos copiados

- CMS-NAV-010 [implementado] Cada classe que aparece em alguma navegação dá origem a um atalho só,
  achado pelo id da classe, com o rótulo (o apelido ou, sem ele, o título), o subtítulo, a
  descrição, o ícone e o código de transparência dela. O documento marcado como PNTP dá origem
  ao atalho da página dele (`transparencia.md`, CMS-TRA-040).
  Evidência: `cmj/cms/migrador/navegacao.py::TransformadorDeNavegacoes._atalho`,
  `cmj/cms/migrador/gravacao.py::GravadorDoDestino`.
- CMS-NAV-011 [implementado] O atalho da classe que virou seção aponta a seção.
  Evidência: `cmj/cms/migrador/navegacao.py::TransformadorDeNavegacoes._atalho`.
- CMS-NAV-012 [implementado] O atalho da classe de redirecionamento por endereço aponta o destino:
  caminho do portal, quando o destino é relativo ou é o endereço completo do portal em
  produção, e endereço externo nos demais casos (`migrador.md`, CMS-MIG-055).
  Evidência: `cmj/cms/migrador/navegacao.py::TransformadorDeNavegacoes._atalho`,
  `cmj/cms/services/s_navegacao.py::AlvosDeAtalho.classificar`.
- CMS-NAV-013 [implementado] A classe de redirecionamento por endereço deixa, no endereço dela, um
  caminho de redirecionamento para o destino (`migrador.md`, CMS-MIG-051). A classe que não é
  pública não deixa caminho. O caminho que colide com outro não é gravado e sai como
  divergência.
  Evidência: `cmj/cms/migrador/navegacao.py::TransformadorDeNavegacoes._redirecionamentos`,
  `cmj/cms/migrador/gravacao.py::GravadorDoDestino`.
- CMS-NAV-014 [implementado] A classe de redirecionamento por nome de rota não vira atalho nem
  item: dá origem a registro de trilha, na carga inicial da segunda etapa. Marcada em alguma
  navegação, sai como divergência.
  Evidência: `cmj/cms/migrador/navegacao.py::TransformadorDeNavegacoes._atalho`.
- CMS-NAV-015 [implementado] A seção que tem destino de redirecionamento continua com o atalho
  apontando a seção, e o caso sai como divergência.
  Evidência: `cmj/cms/migrador/navegacao.py::TransformadorDeNavegacoes._atalho`.
- CMS-NAV-016 [implementado] O destino que não é caminho válido do portal nem endereço `http` ou
  `https` não vira alvo: o atalho não é gravado, os itens dele também não, e o caso sai como
  divergência.
  Evidência: `cmj/cms/migrador/navegacao.py::TransformadorDeNavegacoes._recusar`,
  `cmj/cms/services/s_navegacao.py::AlvosDeAtalho.classificar`.

### Menu geral

- CMS-NAV-020 [implementado] O menu geral é a árvore das classes marcadas para o menu, a partir
  das raízes marcadas; a filha entra quando também está marcada. A ordem entre irmãos é a do
  código da classe.
  Evidência: `cmj/cms/migrador/navegacao.py::ArvoreDoMenu`.
- CMS-NAV-021 [implementado] A classe de título `__` vira separador. A de destino `__` vira grupo,
  quando tem filha no menu, ou cabeçalho, quando não tem, com o rótulo da classe. As demais
  viram item de atalho.
  Evidência: `cmj/cms/migrador/navegacao.py::TransformadorDeNavegacoes._tipo`.
- CMS-NAV-022 [implementado] A classe marcada que não é pública vira item inativo
  (`migrador.md`, CMS-MIG-054).
  Evidência: `cmj/cms/migrador/navegacao.py::TransformadorDeNavegacoes._galhos`.
- CMS-NAV-023 [implementado] A classe marcada cujo pai não está no menu não vira item, como hoje
  não aparece, e sai como divergência.
  Evidência: `cmj/cms/migrador/navegacao.py::TransformadorDeNavegacoes._fora_da_arvore`.

### Transparência, Acesso Rápido, Serviços e Institucional

- CMS-NAV-030 [implementado] Cada uma dessas navegações é a árvore PNTP da classe raiz dela,
  montada como a página atual a monta: sob cada classe, primeiro as classes ligadas a ela por
  relação, na ordem da relação, depois as filhas marcadas como PNTP, na ordem do código, todas
  do mesmo ramo, de serviço ou não, da raiz. No Acesso Rápido o ramo não filtra: a capa atual
  o lê pelo endereço, sem esse filtro.
  Evidência: `cmj/cms/migrador/navegacao.py::ArvorePntp`,
  `cmj/cms/migrador/navegacao.py::TransformadorDeNavegacoes`.
- CMS-NAV-031 [implementado] O item que vem de uma relação entre classes aponta o atalho da classe
  referenciada: o mesmo atalho serve a todos os itens que o citam.
  Evidência: `cmj/cms/migrador/navegacao.py::ArvorePntp.sob`,
  `cmj/cms/migrador/gravacao.py::GravadorDoDestino`.
- CMS-NAV-032 [implementado] A classe que não é pública vira item inativo.
  Evidência: `cmj/cms/migrador/navegacao.py::TransformadorDeNavegacoes._galhos`.
- CMS-NAV-033 [implementado] Os itens das árvores PNTP não guardam coluna: a coluna do Acesso à
  Informação fica só nos itens de primeiro nível da navegação do painel (`modelo.md`,
  CMS-MOD-065; `acesso-informacao.md`, CMS-AIN-003).
  Evidência: `cmj/cms/migrador/navegacao.py::ArvorePntp.coluna`.
- CMS-NAV-034 [implementado] A classe que apareceria duas vezes na mesma linha de ascendentes não é
  repetida: a árvore não tem ciclo.
  Evidência: `cmj/cms/migrador/navegacao.py::TransformadorDeNavegacoes._galhos`.
- CMS-NAV-035 [implementado] A navegação de uma árvore PNTP tem como atalho de raiz o da classe
  raiz dela: é para onde a própria navegação leva, e o primeiro nível, depois do Início, da
  trilha das telas penduradas nela (`trilhas.md`, CMS-TRI-012). O menu geral não tem raiz. A
  raiz que o usuário não lê não é entregue, e o atalho de raiz que é apagado deixa a navegação
  sem raiz. Decisão do responsável em 2026-11-29, na conferência das trilhas.
  Evidência: `cmj/cms/models/m_navegacao.py::Navegacao`,
  `cmj/cms/migrador/navegacao.py::TransformadorDeNavegacoes._raiz`,
  `cmj/cms/services/s_navegacao.py::MontadorDeNavegacao._do_atalho`.

### Cópia

- CMS-NAV-040 [implementado] As navegações são copiadas na segunda passada, depois das seções e das
  páginas, em toda execução sem recorte. Todas são examinadas a cada execução: a divergência
  de um item se mantém enquanto o caso existir.
  Evidência: `cmj/cms/migrador/migrador.py::MigradorDoSigad._copiar`.
- CMS-NAV-041 [implementado] Navegação, item e atalho são achados pela origem. O item é achado
  pela navegação e pela classe ou pela relação de que veio. Rodar de novo sem mudança no sigad
  não grava nada.
  Evidência: `cmj/cms/migrador/gravacao.py::GravadorDoDestino`.
- CMS-NAV-042 [implementado] O item e o atalho cuja origem não existe mais, ou deixou de estar na
  navegação, são apagados, o filho antes do pai. Com a exclusão de páginas ou de seções retida
  pelo limite, nenhum item, atalho ou caminho de redirecionamento é apagado.
  Evidência: `cmj/cms/migrador/gravacao.py::GravadorDoDestino`,
  `cmj/cms/migrador/migrador.py::MigradorDoSigad._copiar`,
  `cmj/cms/migrador/migrador.py::MigradorDoSigad`.
- CMS-NAV-043 [implementado] A seção ou a página que o migrador exclui leva junto os atalhos que a
  apontam e os itens deles.
  Evidência: `cmj/cms/migrador/gravacao.py::GravadorDoDestino`,
  `cmj/cms/migrador/gravacao.py::GravadorDoDestino.excluir_secoes`.
- CMS-NAV-044 [implementado] Gravar ou apagar navegação, item, atalho ou caminho de
  redirecionamento conta como gravação de conteúdo e avança a geração.
  Evidência: `cmj/cms/migrador/migrador.py::Resultado`.

### Leitura

- CMS-NAV-050 [implementado] Uma peça só entrega a navegação pronta para um usuário: a árvore dos
  itens ativos, com os de cima ativos, e cujo atalho, quando aponta seção ou página, o usuário
  lê (`servicos.md`, CMS-SRV-038).
  Evidência: `cmj/cms/services/s_navegacao.py::MontadorDeNavegacao`.
- CMS-NAV-051 [implementado] O grupo que fica sem nenhum item abaixo para o usuário não é
  entregue. O cabeçalho que não encabeça item nenhum e o separador repetido ou na ponta
  também não.
  Evidência: `cmj/cms/services/s_navegacao.py::PodaDeNavegacao`.
- CMS-NAV-052 [implementado] O serviço de cada um dos três registros lê pela mesma peça: o item e o
  atalho que ela não entrega ao usuário não existem para ele, em nenhuma interface.
  Evidência: `cmj/cms/services/s_navegacao.py::ServicoDoItemDeNavegacao`,
  `cmj/cms/services/s_navegacao.py::ServicoDoAtalho`.
- CMS-NAV-053 [implementado] A navegação inteira, com os inativos, é lida só pelo superusuário e
  por quem tem a permissão de listar os itens, que o grupo de estrutura recebe.
  Evidência: `cmj/cms/services/s_navegacao.py::MontadorDeNavegacao.inteira`.

### Conferência

- CMS-NAV-060 [implementado] O command `cms_conferir` compara, para anônimo, cada navegação do
  `cms` com a árvore que o portal atual monta, com os documentos marcados como PNTP abaixo das
  classes: rótulos, ordem, níveis e endereço de cada item, e, no painel de Acesso à Informação,
  a coluna de cada categoria.
  Evidência: `cmj/cms/conferencia/navegacao.py::ConferidorDeNavegacao`,
  `cmj/cms/management/commands/cms_conferir.py::Command.add_arguments`.

## Requisitos de segurança

Modelagem feita em 2026-11-29 sobre a cópia, o serviço de leitura e as rotas geradas, pelos sete
itens da varredura de `docs/specs/README.md`.

- CMS-NAV-070 [implementado] O item cujo alvo o usuário não lê não é entregue: nem o rótulo, nem o
  endereço. Vale para anônimo, para conta sem vínculo e para o leitor por regra, fora do
  alcance da regra. Item da varredura: 1.
  Evidência: `cmj/cms/services/s_navegacao.py::MontadorDeNavegacao._item`.
- CMS-NAV-071 [implementado] O item inativo e os que estão abaixo dele só são lidos pelo
  superusuário. Item da varredura: 1.
  Evidência: `cmj/cms/services/s_navegacao.py::MontadorDeNavegacao._montar`.
- CMS-NAV-072 [implementado] Nenhum dos três registros é público na API, e os campos de origem
  seguem reservados ao superusuário. Item da varredura: 2.
  Evidência: `cmj/cms/services/s_navegacao.py::ServicoDeNavegacao`, `cmj/api/views_cms.py:11`.
- CMS-NAV-073 [implementado] O destino copiado nunca vira `javascript:`, `data:` nem endereço sem
  esquema conhecido: o alvo é caminho relativo validado ou endereço `http` ou `https`.
  Item da varredura: 4.
  Evidência: `cmj/cms/services/s_navegacao.py::AlvosDeAtalho.classificar`.
- CMS-NAV-074 [implementado] Rótulo, ícone e código de transparência são gravados como texto puro,
  sem marcação, e o subtítulo e a descrição passam pela política de HTML do `cms`. Item da varredura: 4.
  Evidência: `cmj/cms/migrador/navegacao.py::TransformadorDeNavegacoes._atalho`.
- CMS-NAV-075 [implementado] A navegação pronta de um usuário custa um número fixo de consultas,
  que não cresce com o número de itens. Item da varredura: 7.
  Evidência: `cmj/cms/services/s_navegacao.py::MontadorDeNavegacao._montar`.
- CMS-NAV-076 [implementado] A cópia das navegações grava só em tabelas do `cms`.
  Item da varredura: 1.
  Evidência: `cmj/cms/migrador/gravacao.py::GravadorDoDestino`.

## Desenho

| Peça | Onde | Padrão | Papel |
| --- | --- | --- | --- |
| `Navegacao`, `ItemDeNavegacao`, `Atalho` | models | Composite e Flyweight | A árvore e o destino compartilhado |
| `AlvoDeAtalho` | serviços | Value Object | Decide de um destino se é caminho do portal, endereço externo ou inválido |
| `NavegacaoPronta` e `ItemPronto` | serviços | Value Object | A árvore que uma tela recebe |
| `MontadorDeNavegacao` | serviços | Builder | Monta a navegação pronta de um usuário, com consultas fixas |
| Serviço dos três registros | serviços | Contrato do serviço do model | `visiveis` e `pode`, pela peça de leitura |
| `ArvoreDoMenu`, `ArvorePntp` | migrador | Strategy | Como cada navegação é lida das classes do sigad |
| `TransformadorDeNavegacoes` | migrador | Builder | Gera as projeções de navegação, item e atalho |
| Gravação das navegações | migrador | Repository | Acha pela origem, grava em lote e apaga o que sumiu |
| Conferidor de navegação | conferência | Strategy | Compara as árvores do portal atual com as do `cms` |

## Riscos de segurança

Nenhum: a etapa só lê o legado (2026-11-29).

## Dúvidas

- D1. Recorte da parte C6. Ela junta os registros de navegação com a cópia deles e o
  orquestrador de trilhas, com a porta no v8, a tela administrativa, a tela de conferência, o
  grupo de estrutura e a carga inicial. Opções: (a) duas etapas, cada uma com aprovação e
  commit: primeiro a navegação, desta spec; depois as trilhas, pelas regras de `trilhas.md`;
  (b) tudo numa entrega só. Recomendação: (a): a segunda depende dos itens da primeira, e a
  primeira se confere sozinha, contra o menu e a Transparência de hoje. Decisão (2026-11-29): (a).
- D2. Quais navegações (CMS-NAV-002). `modelo.md` cita quatro. Os dados têm uma quinta raiz
  PNTP, `institucional`, com 10 itens. Opções: (a) cinco navegações, uma por raiz PNTP mais o
  menu; (b) quatro, e a de `institucional` não é copiada. Recomendação: (a): nada se perde, e
  a navegação que nenhuma tela usar não custa nada. Decisão (2026-11-29): (a).
- D3. Classe marcada para o menu com pai fora do menu (CMS-NAV-023). São 2, e hoje não
  aparecem. Opções: (a) não viram item e saem como divergência; (b) viram item inativo na raiz
  do menu. Recomendação: (a). Decisão (2026-11-29): (a).
- D4. Seção com destino de redirecionamento (CMS-NAV-015). São 11 classes que viram seção e
  hoje também redirecionam. Opções: (a) o atalho aponta a seção, como o item de hoje aponta o
  endereço da classe, e o caso sai como divergência; o redirecionamento da seção é decidido na
  parte da listagem de seção; (b) o atalho aponta direto o destino. Recomendação: (a).
  Decisão (2026-11-29): (a).
- D5. Documentos marcados como PNTP. São 7, e a página atual da Transparência os lista dentro
  das classes. Opções: (a) ficam para a parte da página da Transparência no v8, quando as
  páginas deles já forem copiadas; (b) viram itens agora, apontando páginas que ainda não
  existem no `cms`, o que só geraria divergência. Recomendação: (a). Decisão (2026-11-29): (a).
- D6. Conferência da navegação (CMS-NAV-060). Opções: (a) o `cms_conferir` compara as árvores
  para anônimo, direto no banco, sem HTTP; (b) só os testes. Recomendação: (a): é a prova de
  que as convenções do sigad foram lidas direito. Decisão (2026-11-29): (a).
- D7. Grupo de estrutura, da segunda etapa (`trilhas.md`, CMS-TRI-042). Opções: (a) grupo novo
  `CMS - Estrutura`, vazio, que o responsável preenche; recebe as permissões da trilha de rota
  e a leitura dos registros de estrutura (regra de acesso, execução, divergência e navegação
  inteira); (b) usar um grupo que já existe. Recomendação: (a). Decisão (2026-11-29): (a).

## Fora do escopo

- O menu do site, a página da Transparência, o Acesso Rápido da capa e o mapa do site no v8.
- O painel de Acesso à Informação: aqui só o valor de coluna é guardado.
- Ligar o redirecionamento no despachante: o endereço de uma classe de redirecionamento
  continua atendido pelo portal atual.
- Gravação pelas telas: o `cms` está em somente leitura.
