# CMS: serviços, leitura e gravação

Status: acordado (confirmado pelo responsável em 2026-11-29; nada implementado)
Última verificação: 2026-11-29 (commit `4183a37d9`)
Código principal: a criar, no app novo cmj/cms
Testes: `cmj/cms/tests/test_capa.py`
Quando ler: Antes de mexer na publicação, na visibilidade ou em quem lê e grava os registros do
`cms`.

Esta spec diz quem lê e quem grava cada registro do `cms` e onde essa regra mora. Os registros
estão em `modelo.md`. Cada model tem um serviço no contrato do serviço do model
(`docs/specs/servico/contrato.md`), e é por ele que as telas do v8, a API gerada, as tasks e os
commands leem e gravam. Três coisas têm definição única aqui: quando uma página está publicada,
qual é a visibilidade que vale para um registro dentro da árvore, e quem pode ler e gravar.

Todas as regras são `[acordado]`, confirmadas pelo responsável em 2026-11-29, e nenhuma existe no
código. As treze dúvidas foram decididas pelo responsável em 2026-11-29, e as regras estão na opção
escolhida. Os números vêm de `dados.md` e de medições feitas em 2026-11-29 no banco de
desenvolvimento, com a sessão em somente leitura.

## Escopo

- App que recebe os serviços: `cmj.cms`, em `services/`, um módulo por conceito.
- Pontos de entrada planejados, cada um na mini-spec da sua parte do roteiro: as telas públicas
  do v8 que resolvem um endereço do CMS, as listagens, a entrega de arquivo de mídia, a API
  gerada (`/api/cms/<model>/`), o CRUD gerado das telas de operador, o editor de páginas, o
  migrador (command e task) e, depois da virada de escrita, o serviço que garante a página de
  cada vídeo do canal.
- Legado tocado: `cmj/globalrules/map_rules.py`, que recebe os grupos e as permissões do `cms`.
  O sigad não muda.
- Decisões já tomadas pelo responsável (2026-11-28 e 29): o `cms` é somente leitura até a virada
  de escrita, e só o migrador grava nele; a API do `cms` é só a gerada, com a regra no serviço do
  model; o Banco de Imagens é interno, e a imagem só chega ao público quando uma página a cita.

## Conceitos

| Conceito | O que é |
| --- | --- |
| Publicada | Página pública, dentro do período de publicação |
| Visibilidade efetiva | A visibilidade que vale para o registro, contada a árvore acima dele |
| Leitor de restritos | Quem tem a permissão geral de ler conteúdo restrito, ou regra de acesso que alcance o registro |
| Redação geral | Quem tem a permissão de editar páginas de qualquer seção |
| Redação de seção | Quem tem a permissão de editar páginas e regra de acesso de editor que alcance a seção |
| Estrutura | Quem tem as permissões de manter seções, navegações, atalhos, endereços e regras de acesso |
| Acervo | Os álbuns e as mídias deles, internos |

## Regras

### Comum a todos os serviços

- CMS-SRV-001 [acordado] Cada model do `cms` tem um serviço próprio em `Model.service`, que adere
  ao contrato do serviço do model. Telas, API gerada, tasks e commands leem pelo `visiveis` e
  gravam pelo `salvar` e pelo `excluir` desse serviço. Evidência: a criar.
- CMS-SRV-002 [acordado] Enquanto o sigad é a fonte, o `cms` é somente leitura: o `pode` de todo
  serviço recusa criação, alteração e exclusão a qualquer usuário, e o `validar` recusa a
  gravação de quem chama o serviço fora das telas. A exceção é o registro que não vem do sigad:
  a trilha de rota, gravada pela tela administrativa desde o início (`trilhas.md`, CMS-TRI-004).
  Evidência: a criar.
- CMS-SRV-003 [acordado] O estado de somente leitura vem de uma configuração só, lida num ponto
  só, e o padrão é ligado. Evidência: a criar.
- CMS-SRV-004 [acordado] O migrador é o único que grava fora do `salvar`. Para decidir o que é
  publicado, a visibilidade efetiva, o HTML saneado e o endereço válido, ele usa as mesmas
  classes de regra dos serviços, e não uma cópia delas. Evidência: a criar.

### Publicada

- CMS-SRV-010 [acordado] Uma página está publicada quando as três condições valem juntas: a
  visibilidade é pública, a data de início existe e já passou, e a data de fim não existe ou
  ainda não chegou. Evidência: a criar.
- CMS-SRV-011 [acordado] A regra de publicada tem uma definição só, que responde de duas formas:
  sobre um registro e como filtro de consulta. Nenhuma tela, serviço ou integração escreve a
  condição de novo. Evidência: a criar.
- CMS-SRV-012 [acordado] A página que passa a pública sem data de início recebe o instante da
  gravação. A data de fim, quando existe, é posterior à de início. Evidência: a criar.
- CMS-SRV-013 [acordado] A página pública fora do período de publicação é lida só por quem pode
  editá-la. Evidência: a criar.

### Visibilidade efetiva

- CMS-SRV-020 [acordado] A página é pública, restrita ou privada, e nasce privada. A seção é
  pública ou restrita. Evidência: a criar.
- CMS-SRV-021 [acordado] A visibilidade efetiva de uma seção é a mais restritiva entre a dela e a
  de todas as seções acima. Evidência: a criar.
- CMS-SRV-022 [acordado] A visibilidade efetiva de uma página é a mais restritiva entre a dela e
  a efetiva da seção. Evidência: a criar.
- CMS-SRV-023 [acordado] Bloco e item de galeria não têm visibilidade própria: seguem a página.
  Evidência: a criar.
- CMS-SRV-024 [acordado] A visibilidade efetiva da seção fica gravada no registro e é refeita
  pelo serviço, na seção e em todas as que estão abaixo, quando a visibilidade ou o pai de uma
  seção muda. Ninguém a informa. Evidência: a criar.

### Quem lê

- CMS-SRV-030 [acordado] A página publicada, de visibilidade efetiva pública, é lida por qualquer
  pessoa. Evidência: a criar.
- CMS-SRV-031 [acordado] A página de visibilidade efetiva restrita é lida por quem tem a
  permissão de ler conteúdo restrito, por quem tem regra de acesso nela, na seção dela ou em
  seção acima, e por quem pode editá-la. Evidência: a criar.
- CMS-SRV-032 [acordado] A página privada é lida pelo dono e pelo superusuário.
  Evidência: a criar.
- CMS-SRV-033 [acordado] A seção de visibilidade efetiva pública é lida por qualquer pessoa; a
  restrita, pelos mesmos que leem uma página restrita dela. Evidência: a criar.
- CMS-SRV-034 [acordado] A regra de acesso posta numa seção vale para ela, para as seções abaixo
  e para as páginas de todas elas. Ela soma leitores e nunca tira quem já lê pela permissão
  geral. O alcance é o mesmo no endereço, na listagem, na API e na edição. Evidência: a criar.
- CMS-SRV-035 [acordado] A listagem pública (lista de seção, capa, relacionadas, anterior e
  próxima) mostra as páginas que o usuário lê e que têm a marca de aparecer nas listagens. A
  página sem a marca fica fora dessas listas para qualquer usuário, abre pelo endereço e aparece
  nas telas de operador. Evidência: a criar.
- CMS-SRV-036 [acordado] A mídia é lida por quem lê alguma página que a cita, num bloco ou num
  item de galeria. A mídia de álbum é lida também por quem tem a permissão de consultar o
  acervo. Evidência: a criar.
- CMS-SRV-037 [acordado] O álbum é lido só por quem tem a permissão de consultar o acervo.
  Evidência: a criar.
- CMS-SRV-038 [acordado] O item de navegação é entregue quando está ativo, os itens acima dele
  estão ativos e, se o atalho aponta uma seção ou uma página, o usuário a lê. A regra é a mesma
  em todos os níveis e em todas as navegações. Evidência: a criar.
- CMS-SRV-039 [implementado] O destaque entrega só as páginas que o usuário lê. Evidência: `cmj/cms/services/s_leitura.py::ServicoDoItemDeDestaque`.
- CMS-SRV-040 [acordado] Um endereço só é resolvido quando o usuário lê o alvo dele, e o apelido
  só redireciona nessa mesma condição. Evidência: a criar.
- CMS-SRV-041 [acordado] Quem não lê um registro recebe a resposta de registro inexistente, em
  qualquer interface, esteja autenticado ou não. Evidência: a criar.
- CMS-SRV-042 [acordado] A página pública mostra a data de publicação e a da última alteração, e
  não mostra quem editou. O histórico por usuário fica nas telas de operador. Evidência: a criar.

### Quem grava, depois da virada de escrita

- CMS-SRV-050 [acordado] Toda gravação exige a permissão do model na rota e o `pode` do serviço.
  O serviço só restringe: ninguém grava sem a permissão do model. Evidência: a criar.
- CMS-SRV-051 [acordado] Ninguém altera nem exclui um registro que não lê. Evidência: a criar.
- CMS-SRV-052 [acordado] Cria, altera e exclui uma página quem é da redação geral, ou quem é da
  redação de seção e tem regra de acesso de editor na página, na seção dela ou em seção acima.
  Evidência: a criar.
- CMS-SRV-053 [acordado] A página privada só é alterada e excluída pelo dono e pelo superusuário.
  Evidência: a criar.
- CMS-SRV-054 [acordado] Criar uma página numa seção exige poder editar nessa seção. Mudar a
  página de seção exige poder editar na de origem e na de destino. Evidência: a criar.
- CMS-SRV-055 [acordado] Quem edita a página decide a visibilidade e as datas de publicação dela.
  Evidência: a criar.
- CMS-SRV-056 [acordado] Bloco e item de galeria são gravados por quem pode editar a página
  deles. Na criação e na troca de página, a conferência é feita sobre a página de destino.
  Evidência: a criar.
- CMS-SRV-057 [acordado] Citar uma mídia numa página exige ler a mídia: a de álbum, pela
  permissão de consultar o acervo. Evidência: a criar.
- CMS-SRV-058 [acordado] Trocar o endereço canônico de uma página é ato de quem a edita, feito
  pelo serviço da página, que deixa o endereço antigo como apelido. Evidência: a criar.
- CMS-SRV-059 [acordado] Seção, navegação, item de navegação, atalho, trilha de rota, destaque,
  caminho e regra de acesso são gravados por quem tem a permissão do model, que só o grupo da
  estrutura recebe. Evidência: a criar.
- CMS-SRV-060 [acordado] Os itens de um destaque, o álbum e a mídia são gravados pela redação
  geral. Evidência: a criar.
- CMS-SRV-061 [acordado] O registro que tem chave textual não é excluído nem tem a chave trocada
  pelas telas nem pela API. Evidência: a criar.
- CMS-SRV-062 [acordado] A seção que tem página ou seção filha não é excluída.
  Evidência: a criar.
- CMS-SRV-063 [acordado] Excluir uma página exclui os blocos, os itens de galeria, os caminhos e
  os itens de destaque dela. O registro e o arquivo das mídias ficam. Evidência: a criar.
- CMS-SRV-064 [acordado] A ordem de blocos, itens e seções é mudada pelo serviço, numa transação,
  e conta como gravação. Evidência: a criar.

### Validação

- CMS-SRV-070 [acordado] O serviço da seção recusa ciclo na árvore e capa que não seja página da
  própria seção. Evidência: a criar.
- CMS-SRV-071 [acordado] O serviço do caminho recusa endereço de prefixo reservado e a retirada
  do caminho canônico de um alvo que continua existindo. Evidência: a criar.
- CMS-SRV-072 [acordado] O serviço do bloco aplica o que o tipo do bloco exige, e o HTML do bloco
  de texto e das descrições é saneado pelo serviço, pela política de HTML do `cms`, sem depender
  de sinal global. Evidência: a criar.
- CMS-SRV-073 [acordado] O envio de mídia confere o tipo pelo conteúdo do arquivo, contra a lista
  fechada do tipo de bloco, e o tamanho contra o limite do tipo. O arquivo é lido em partes, e o
  nome no armazenamento é gerado pelo servidor. Evidência: a criar.
- CMS-SRV-074 [acordado] O serviço da trilha de rota recusa nome de rota que não existe.
  Evidência: a criar.

### Tasks, commands e integrações

- CMS-SRV-080 [acordado] Task e command recebem ids e chamam o mesmo serviço das telas. Nenhum
  tem regra própria. Evidência: a criar.
- CMS-SRV-081 [acordado] Índice de busca, base do chat, rede social e qualquer outra saída para
  fora do portal recebem só a página publicada de visibilidade efetiva pública, pela definição
  única de CMS-SRV-011. A página que deixa de estar nessa condição é retirada.
  Evidência: a criar.

### Grupos e permissões

- CMS-SRV-090 [acordado] As permissões do `cms` são dadas por grupo, em
  `cmj/globalrules/map_rules.py`, e não a usuário avulso. São quatro conjuntos: leitura de
  conteúdo restrito; consulta ao acervo, num grupo próprio (`acervo.md`, D3); redação (páginas, blocos, itens de galeria, itens de destaque, álbuns e
  mídias, mais a leitura de restritos); e estrutura. Evidência: a criar.
- CMS-SRV-091 [acordado] A redação geral e a redação de seção têm as mesmas permissões de model;
  a geral tem a mais a permissão de editar em qualquer seção. Evidência: a criar.

## Quem lê e quem grava cada registro

| Registro | Leitura | Gravação |
| --- | --- | --- |
| `Secao` | CMS-SRV-033 | Estrutura |
| `Caminho` | Pelo alvo (CMS-SRV-040) | Estrutura; a troca de endereço de página, por quem a edita (CMS-SRV-058) |
| `Pagina` | CMS-SRV-030 a 032 | Redação (CMS-SRV-052 a 055) |
| `Bloco`, `ItemDeGaleria` | Pela página (CMS-SRV-023) | Quem edita a página (CMS-SRV-056) |
| `Album` | Acervo (CMS-SRV-037) | Redação geral |
| `Midia`, `VersaoDeMidia` | Por citação ou pelo acervo (CMS-SRV-036) | Redação geral |
| `Navegacao`, `ItemDeNavegacao`, `Atalho` | Itens ativos de alvo lido (CMS-SRV-038) | Estrutura |
| `TrilhaDeRota` | Estrutura; a trilha pronta, qualquer pessoa (`trilhas.md`) | Estrutura, mesmo em somente leitura |
| `Destaque` | Qualquer pessoa | Estrutura |
| `ItemDeDestaque` | Pela página (CMS-SRV-039) | Redação geral |
| `RegraDeAcesso` | Estrutura | Estrutura |
| `ExecucaoDoMigrador`, `Divergencia` | Estrutura | Só o migrador |

## Requisitos de segurança

Modelagem feita em 2026-11-29 sobre os pontos de entrada planejados, pelos sete itens da
varredura de `docs/specs/README.md`.

- CMS-SRV-100 [acordado] Anônimo e usuário autenticado sem permissão nem regra de acesso leem a
  mesma coisa: só a página publicada de visibilidade efetiva pública e o que ela cita. Vale por
  endereço, listagem, API, `expand`, arquivo de mídia e canal de sincronização. Item da
  varredura: 1. Evidência: a criar.
- CMS-SRV-101 [acordado] Nenhuma rota do `cms` altera dado em `GET`, `HEAD` ou `OPTIONS`. Abrir
  uma página, uma listagem ou um arquivo não grava registro nenhum. Item da varredura: 1.
  Evidência: a criar.
- CMS-SRV-102 [acordado] Nenhuma view, action ou task do `cms` consulta ou grava um model sem
  passar pelo serviço dele. A action própria de um viewset pergunta o `pode` do serviço para o
  registro. Um teste de arquitetura reprova o acesso direto ao model fora dos serviços e do
  migrador. Item da varredura: 1. Evidência: a criar.
- CMS-SRV-103 [acordado] A permissão sobre o registro pai é conferida no servidor na criação e na
  mudança de pai: página de destino do bloco, seção de destino da página, mídia citada. Valor de
  relação fora das escolhas do serviço é recusado, e não só escondido da tela. Item da
  varredura: 1. Evidência: a criar.
- CMS-SRV-104 [acordado] Dono, último editor, campos de origem, visibilidade efetiva e estado de
  envio à rede social são preenchidos pelo servidor; o valor que vier do cliente não vale. Item
  da varredura: 1. Evidência: a criar.
- CMS-SRV-105 [acordado] A resposta a quem não lê é a mesma de registro inexistente e não mostra
  título, endereço canônico nem redirecionamento. Item da varredura: 1. Evidência: a criar.
- CMS-SRV-106 [acordado] Nenhum model do `cms` é público na API ao ser registrado. Cada um entra
  no mapa público na parte do roteiro cuja tela pública precisa dele, já com o teste de acesso
  por perfil. A regra de acesso nunca é pública. Item da varredura: 2. Evidência: a criar.
- CMS-SRV-107 [acordado] Pela API, os campos de origem só saem para superusuário; o caminho do
  arquivo no armazenamento não sai para ninguém; o estado de envio à rede social e as relações
  com usuário só saem para quem tem a permissão de listar o model. Filtro e ordenação só existem
  para campo que o usuário recebe. Item da varredura: 2. Evidência: a criar.
- CMS-SRV-108 [acordado] O arquivo de mídia só é entregue pela rota que confere a leitura da
  mídia (CMS-SRV-036). A resposta de conteúdo que não é público leva cache privado, e nenhum
  cabeçalho mostra o caminho do armazenamento. Item da varredura: 3. Evidência: a criar.
- CMS-SRV-109 [acordado] O envio de arquivo exige a permissão de gravar mídia, e tipo e tamanho
  são conferidos antes de qualquer gravação no armazenamento (CMS-SRV-073). Item da varredura: 3.
  Evidência: a criar.
- CMS-SRV-110 [acordado] Nenhum texto do usuário é interpretado como template, comando ou
  consulta. O HTML passa pela política única, e a incorporação é um endereço `http` ou `https`,
  nunca marcação. Item da varredura: 4. Evidência: a criar.
- CMS-SRV-111 [acordado] O cache compartilhado guarda só a visão anônima. O que depende do
  usuário não entra em cache compartilhado, ou leva o usuário na chave. Item da varredura: 5.
  Evidência: a criar.
- CMS-SRV-112 [acordado] O aviso de sincronização por WebSocket dos models do `cms` segue sem o
  conteúdo do registro, como em todo model cujo serviço restringe a leitura. Item da varredura: 5.
  Evidência: a criar.
- CMS-SRV-113 [acordado] As configurações do `cms` (somente leitura, limites de envio) têm padrão
  seguro: sem configuração, o `cms` não aceita gravação pelas telas e o limite é o menor. Item da
  varredura: 6. Evidência: a criar.
- CMS-SRV-114 [acordado] Toda listagem é paginada, com teto de itens por página. Nenhuma
  requisição anônima dispara trabalho proporcional ao tamanho de uma seção ou de uma galeria,
  como montar pacote de arquivos ou gerar imagem em largura fora de uma lista fechada. Item da
  varredura: 7. Evidência: a criar.

## Desenho

| Peça | Onde | Padrão | Papel |
| --- | --- | --- | --- |
| Regra de publicada | serviços | Specification | Uma definição, usada sobre o registro e como filtro (CMS-SRV-010 e 011) |
| Política de visibilidade | serviços | Strategy, uma por estado | Quem lê e quem edita o público, o restrito e o privado |
| Mapa de acesso | serviços | Value Object | Para um usuário, as seções que ele lê e as em que edita, montado da árvore e das regras de acesso |
| Repositório de acesso | serviços | Repository | Lê a árvore de seções e as regras de acesso; é a única peça que consulta o banco para o mapa |
| Estado da virada | serviços | Value Object, com `from_settings()` | Diz se o `cms` aceita gravação (CMS-SRV-002 e 003) |
| Base dos serviços do `cms` | serviços | Template Method sobre a camada do projeto | Aplica o estado da virada e a regra "não grava o que não lê" antes da regra de cada model |
| Serviço de registro dependente | serviços | Template Method | Leitura e gravação pelo registro pai: bloco, item de galeria, item de destaque |
| Serviço de cada model | serviços, ligado em `Model.service` | Contrato do serviço do model | `visiveis`, `pode`, `opcoes`, `validar`, `salvar` e `excluir` do model |
| Limites de envio | serviços | Value Object, com `from_settings()` | Tipos aceitos e tamanho por tipo de bloco (CMS-SRV-073) |
| Política de HTML | serviços | Facade sobre o saneamento do projeto | Ponto único que saneia e marca o HTML como seguro (CMS-SRV-072) |

Cada peça recebe as colaboradoras no construtor. Quem lê settings ou banco é peça própria e
trocável nos testes.

## Riscos de segurança

Nenhum: esta spec não alcança código existente além do registro de grupos (2026-11-29).

## Dúvidas

- D1. Período de publicação (CMS-SRV-010 a 013). Opções: (a) a página só é pública com data de
  início passada e sem data de fim vencida, e isso vale em toda leitura: endereço, listagem, API,
  busca e rede social; (b) as datas valem só nas listagens, e o endereço abre a página pública
  fora do período. Nenhuma página usa data de fim, e nenhuma página pública tem data de início
  vazia ou futura (SIGAD-DAD-102), então a cópia não muda o que é público hoje. Recomendação:
  (a). Decisão (2026-11-29): (a).
- D2. Visibilidade pela árvore (CMS-SRV-021 e 022). Opções: (a) vale a mais restritiva da cadeia:
  restringir uma seção esconde tudo o que está abaixo; (b) cada registro vale sozinho: a página
  pública é pública em qualquer seção. Hoje 3.211 páginas públicas estão sob seção que não é
  pública: 2.877 sob `galerias`, que é privada (2.590 vídeos, 242 galerias, 45 áudios); 325
  vídeos sob `old`, que é restrita; 8 em três seções restritas de `institucional`; e 1 em
  `radio-cmj`. Com (a), o migrador precisa de um acerto decidido para elas. Recomendação: (a),
  com este acerto: `galerias`, `old`, `old/sessoes` e `old/sessoes/sessoes-plenarias` migram
  como seções públicas, porque só agrupam, e as páginas restritas delas continuam restritas por
  si; as 30 páginas públicas cuja seção imediata é restrita (21 em `old`, 8 em `institucional`,
  1 em `radio-cmj`) deixam de ser lidas pelo público e saem no relatório do migrador, para o
  responsável confirmar ou reabrir a seção. O acerto é regra de `migrador.md`.
  Decisão (2026-11-29): (a). Ajuste do mesmo dia, pela D5 de `migrador.md`: essas 30 páginas
  guardam a visibilidade da origem, e é a seção restrita que as esconde.
- D3. Estados da seção (CMS-SRV-020). Opções: (a) a seção é pública ou restrita; privado é só de
  página, que tem dono; (b) três estados também na seção. Há 3 classes privadas: `galerias` (D2)
  e duas de redirecionamento da Transparência, que viram itens de navegação inativos (D8).
  Recomendação: (a). Decisão (2026-11-29): (a).
- D4. Página privada (CMS-SRV-032 e 053). Opções: (a) dono e superusuário leem e editam; (b) só
  o dono, e nem o superusuário alcança. São 9 páginas privadas, de 4 donos. Recomendação: (a),
  para a página não ficar inalcançável se o dono sair. Decisão (2026-11-29): (a).
- D5. Regra de acesso de leitor (CMS-SRV-031 e 034). Opções: (a) aditiva e herdada: o restrito é
  lido por quem tem a permissão geral, e a regra acrescenta pessoas, valendo da seção para
  baixo; (b) exclusiva: a seção ou a página que tem regra é lida só por quem está nela, e a
  permissão geral vale só onde não há regra. Hoje são 6 regras de seção com usuário, de 3
  pessoas, em 5 seções, e a permissão geral está com 17 pessoas. Com (a), 2 páginas restritas
  (1 em `noticias`, 1 em `institucional`) passam a ser lidas pelas 17. Recomendação: (a): é uma
  regra só para endereço, listagem, API e edição, e o que precisa ser de uma pessoa só é a
  página privada. Decisão (2026-11-29): (a).
- D6. Regra de acesso de editor (CMS-SRV-052 e 091). Opções: (a) ela delimita: quem tem a
  permissão de editar páginas, mas não a de redação geral, edita só onde tem regra de editor;
  (b) o papel de editor sai do modelo: quem tem a permissão de editar edita toda página que lê.
  Hoje 5 pessoas editam, todas em qualquer seção; com (a) elas ficam na redação geral e ninguém
  começa na redação de seção. Recomendação: (a): custa uma permissão e uma conferência, e
  permite depois entregar uma seção, como a página de um parlamentar, a quem cuida só dela.
  Decisão (2026-11-29): (a).
- D7. Marca de aparecer nas listagens (CMS-SRV-035). Opções: (a) a página sem a marca fica fora
  das listagens públicas para qualquer usuário, abre pelo endereço, continua na busca e aparece
  nas telas de operador; (b) fica fora só para anônimo. São 11 páginas públicas sem a marca.
  Recomendação: (a). Decisão (2026-11-29): (a).
- D8. Item de navegação que não deve aparecer (CMS-SRV-038). Opções: (a) o item tem um estado
  ativo ou inativo; a classe não pública que hoje está marcada para o menu, o mapa ou a
  Transparência migra como item inativo; (b) o item não tem estado, e essas classes não migram
  como item. São 3 classes não públicas marcadas para o menu, 9 para o mapa do site, 5 para a
  Transparência e 2 para o Acesso à Informação; contando as que estão sob elas, 22 no mapa e 18
  na Transparência. Recomendação: (a): nada se perde na cópia e a redação pode preparar um item
  antes de mostrá-lo. Decisão (2026-11-29): (a).
- D9. Resposta a quem não lê (CMS-SRV-041 e 105). Opções: (a) sempre a de registro inexistente,
  para anônimo e para autenticado; (b) anônimo é levado ao login e autenticado recebe acesso
  negado. Recomendação: (a): a (b) confirma que o endereço existe. Decisão (2026-11-29): (a).
- D10. Grupos (CMS-SRV-090 e 091). Opções: (a) a leitura de restritos e do acervo entra no grupo
  `Sigad - Visualização de itens com Status de Restrito`, que já tem as 17 pessoas, e a escrita
  ganha dois grupos novos, de redação e de estrutura, preenchidos pelo responsável na virada de
  escrita; (b) três grupos novos, todos preenchidos à mão. Hoje nenhuma permissão de escrita do
  CMS está em grupo: 5 pessoas editam documentos e 1 mantém classes, por permissão dada ao
  usuário. Recomendação: (a). Decisão (2026-11-29): (a). Ajuste (2026-11-29, `acervo.md`, D3): a
  consulta ao acervo sai do grupo de restritos e vai para um grupo próprio, `CMS - Acervo`,
  preenchido à mão; a leitura de restritos continua no grupo de sempre.
- D11. Leitura anônima pela API (CMS-SRV-106). Opções: (a) nenhum model do `cms` nasce público na
  API; cada um entra quando uma tela pública precisar dele; (b) páginas, blocos, seções,
  navegações e destaques já nascem públicos na API, filtrados pelo `visiveis`. Recomendação: (a):
  as páginas públicas são montadas pelo Django, e cada model aberto é mais um ponto a conferir
  no `expand`, nos filtros e no canal de sincronização. Decisão (2026-11-29): (a).
- D12. Histórico de revisões na página pública (CMS-SRV-042). Opções: (a) a página pública mostra
  as datas de publicação e de última alteração, sem nome; o histórico por usuário fica nas telas
  de operador; (b) a página pública mostra o histórico com o nome de quem editou. Recomendação:
  (a). Decisão (2026-11-29): (a).
- D13. Mídia de página excluída (CMS-SRV-063). Opções: (a) o registro e o arquivo ficam; sem
  citação, ninguém do público os lê, e a limpeza é um ato à parte, de operador; (b) excluir a
  página exclui o registro e o arquivo das mídias que só ela usava. Recomendação: (a): o
  armazenamento é remoto, e nada nele é apagado por efeito de outra ação.
  Decisão (2026-11-29): (a).

## Fora do escopo

- Os campos e o que o banco garante: `modelo.md`.
- Como o migrador grava em lote, a trava e o relatório de divergências: `migrador.md`.
- Rotas, templates, cabeçalhos de cache e paginação de cada tela: a mini-spec de cada parte do
  `roteiro.md`.
- Quando as miniaturas são geradas e em que larguras: a parte de mídia do roteiro.
- O serviço que garante a página de cada vídeo do canal e a troca das tasks do app de vídeos: a
  parte de escritores externos do roteiro.
- Os valores dos limites de envio e os tipos aceitos por tipo de bloco: a parte que constrói o
  envio.
