# CMS: API e acesso

Status: implementado; aprovado pelo responsável em 2026-11-29
Última verificação: 2026-11-29 (commit `38955c01a`)
Código principal: `cmj/cms/services/s_acesso.py`, `cmj/cms/services/s_leitura.py`,
`cmj/cms/services/s_campos.py`, `cmj/cms/models/m_acesso.py`, `cmj/cms/migrador/`,
`cmj/api/views_cms.py`, `cmj/api/serializers_cms.py`
Testes: `cmj/cms/tests/test_api_acesso.py`
Quando ler: Antes de mexer no leitor de restritos, na regra de acesso por usuário ou no `cms` na API
gerada.

Esta é a mini-spec da parte C5 do `roteiro.md`. Até aqui o `cms` tem dois leitores: qualquer
pessoa, que lê a página publicada de seção pública, e o superusuário, que lê tudo. Esta parte
acrescenta quem falta, o leitor de conteúdo restrito, registra o app na API gerada sem abrir
nenhum model ao público, decide que campos a API entrega, e prova, perfil a perfil, que os
serviços, a tela da página e a API respondem a mesma coisa.

As cinco dúvidas foram decididas pelo responsável em 2026-11-29, todas na opção recomendada, e
todas as regras estão implementadas, com teste. As regras gerais estão em `servicos.md`, CMS-SRV-030 a 041,
090 e 100 a 107; aqui viram comportamento. A API gerada já aplica o serviço do model
(`docs/specs/servico/contrato.md`, SRV-CTR-026 a 029): os registros são os do `visiveis`, e o
`pode` é perguntado nas cinco ações.

## Escopo

- App que recebe a regra: `cmj.cms`, nos serviços de leitura. O registro na API fica em
  `cmj/api`, como nos outros apps.
- Pontos de entrada planejados: as rotas `/api/cms/<model>/` dos nove models que existem
  (`secao`, `caminho`, `pagina`, `bloco`, `midia`, `versaodemidia`, `regradeacesso`,
  `execucaodomigrador` e `divergencia`), e a tela da página no v8, que já existe e passa a abrir conteúdo restrito
  para quem o lê.
- Legado tocado: `cmj/globalrules/map_rules.py` (permissão nova no grupo que já lê restritos no
  portal atual) e `cmj/api/views.py` (módulo novo na lista de importação). O sigad é só lido.
- O `cms` continua em somente leitura: nenhuma rota grava.

## Perfis

| Perfil | Quem é |
| --- | --- |
| Anônimo | Sem conta |
| Conta sem vínculo | Autenticado, sem grupo, sem permissão e sem regra de acesso |
| Leitor de restritos | Tem a permissão geral de ler conteúdo restrito |
| Leitor por regra | Tem regra de acesso numa seção ou numa página |
| Dono | Criou a página privada |
| Superusuário | Lê tudo |

## Regras

### Permissão e grupo

- CMS-API-001 [implementado] A permissão geral de ler conteúdo restrito é uma permissão própria do
  `cms`, `cms.ler_conteudo_restrito`, declarada no model da página.
  Evidência: `cmj/cms/models/m_pagina.py::Pagina.Meta`,
  `cmj/cms/services/s_acesso.py::RepositorioDeAcesso`.
- CMS-API-002 [implementado] O grupo `Sigad - Visualização de itens com Status de Restrito` recebe
  essa permissão em `cmj/globalrules/map_rules.py`. Quem já lê restritos no portal atual passa
  a ler no `cms`, sem cadastro novo (`servicos.md`, D10).
  Evidência: `cmj/globalrules/map_rules.py::rules_sigad_view_status_restritos`.
- CMS-API-003 [implementado] Uma peça só responde se um usuário é leitor de restritos. Serviços,
  tela e API perguntam a ela; nenhum confere a permissão por conta própria.
  Evidência: `cmj/cms/services/s_acesso.py::RepositorioDeAcesso.leitor`.

### Quem lê

- CMS-API-010 [implementado] O leitor de restritos lê a página restrita, em seção de qualquer
  visibilidade efetiva, e a página publicada que fica sob seção de visibilidade efetiva
  restrita.
  Evidência: `cmj/cms/services/s_leitura.py::LeituraDePaginas`.
- CMS-API-011 [implementado] O leitor de restritos não lê a página privada de outra pessoa nem a
  página pública fora do período de publicação.
  Evidência: `cmj/cms/services/s_leitura.py::LeituraDePaginas`.
- CMS-API-012 [implementado] O leitor de restritos lê a seção de visibilidade efetiva restrita.
  Evidência: `cmj/cms/services/s_leitura.py::LeituraDePaginas`.
- CMS-API-013 [implementado] Bloco, mídia, versão de mídia e caminho seguem a página ou o alvo: o
  leitor de restritos os lê quando lê a página que os contém, que os cita ou a que levam.
  Evidência: `cmj/cms/services/s_leitura.py:133`, `cmj/cms/services/s_leitura.py:140`, `cmj/cms/services/s_leitura.py:203`.
- CMS-API-014 [implementado] A conta sem vínculo lê exatamente o que o anônimo lê, em todo serviço.
  Evidência: `cmj/cms/services/s_acesso.py::RepositorioDeAcesso.leitor`,
  `cmj/cms/services/s_leitura.py::LeituraDePaginas`.
- CMS-API-015 [implementado] A página privada é lida pelo dono e pelo superusuário, e por mais
  ninguém, tenha a permissão que tiver.
  Evidência: `cmj/cms/services/s_leitura.py::LeituraDePaginas`.
- CMS-API-016 [implementado] Os registros de estrutura que existem, a regra de acesso, a execução
  e a divergência do migrador, são lidos pelo superusuário e por quem tem a permissão de
  listar o registro, que só o grupo de estrutura recebe (`trilhas.md`, CMS-TRI-042). Para os
  demais, a lista da API é recusada.
  Evidência: `cmj/cms/services/s_migrador.py::ServicoDoRegistroDoMigrador`,
  `cmj/cms/services/s_acesso.py::ServicoDaRegraDeAcesso`.

### Regra de acesso

- CMS-API-060 [implementado] A parte cria `RegraDeAcesso`, com os campos de `modelo.md`,
  CMS-MOD-090 e 091. O banco garante que a regra tem um alvo só, seção ou página, e que é
  única por usuário, alvo e papel.
  Evidência: `cmj/cms/models/m_acesso.py::RegraDeAcesso`.
- CMS-API-061 [implementado] Quem tem regra numa seção lê o conteúdo restrito dela, das seções
  abaixo e das páginas de todas elas, e lê essas seções. A regra soma leitores: nunca tira
  quem já lê.
  Evidência: `cmj/cms/services/s_acesso.py::RepositorioDeAcesso.mapa`,
  `cmj/cms/services/s_leitura.py::LeituraDePaginas`.
- CMS-API-062 [implementado] Quem tem regra numa página lê essa página restrita, e só ela.
  Evidência: `cmj/cms/services/s_acesso.py::RepositorioDeAcesso.mapa`.
- CMS-API-063 [implementado] A regra de acesso não dá a página privada de outra pessoa nem a
  pública fora do período de publicação.
  Evidência: `cmj/cms/services/s_leitura.py::LeituraDePaginas`.
- CMS-API-064 [implementado] O migrador copia como regra de leitor a regra de classe e a de
  documento que têm usuário, todas examinadas a cada execução sem recorte. A regra só de
  permissão não migra. A de classe que não virou seção, a de alvo que não está no `cms` e a
  que repete outra não são gravadas e saem como divergência. A que some na origem é apagada,
  e a criada no próprio `cms` nunca é tocada (`migrador.md`, CMS-MIG-004, 032 e 101).
  Evidência: `cmj/cms/migrador/transformacao.py:782`,
  `cmj/cms/migrador/gravacao.py::GravadorDoDestino`,
  `cmj/cms/migrador/origem.py::LeitorDaOrigem.documentos_pntp`.
- CMS-API-065 [implementado] A regra de acesso é lida pelo superusuário e pelo grupo de
  estrutura, e nunca é pública.
  Evidência: `cmj/cms/services/s_acesso.py::ServicoDaRegraDeAcesso`.
- CMS-API-066 [implementado] A página ou a seção que o migrador exclui leva junto as regras de
  acesso dela.
  Evidência: `cmj/cms/migrador/gravacao.py::GravadorDoDestino`.

### Tela

- CMS-API-020 [implementado] A tela da página no v8 abre a página restrita, e a página sob seção
  restrita, para quem as lê, com cache privado. Para os demais, a resposta continua a de
  endereço inexistente.
  Evidência: `cmj/cms/services/s_pagina_tela.py::LocalizadorDePagina.pagina_de`,
  `cmj/v8/views.py::responder_pagina`.

### API

- CMS-API-030 [implementado] O app `cms` é registrado na API gerada, e cada model tem a rota
  `/api/cms/<model>/`. Nenhum tem viewset escrito à mão nem action própria.
  Evidência: `cmj/api/views_cms.py:11`, `cmj/api/views.py:48`.
- CMS-API-031 [implementado] Nenhum model do `cms` está no mapa público: o terceiro elemento das
  regras dele em `map_rules.py` é vazio.
  Evidência: `cmj/globalrules/map_rules.py::rules_sigad_view_status_restritos`.
- CMS-API-032 [implementado] A rota entrega os registros que o serviço do model dá ao usuário. O
  detalhe de um registro que o usuário não lê responde como registro inexistente.
  Evidência: `cmj/api/views_cms.py:11`, `cmj/cms/services/s_leitura.py:128`.
- CMS-API-033 [implementado] Com o `cms` em somente leitura, `POST`, `PUT`, `PATCH` e `DELETE`
  são recusados em todas as rotas, a todo perfil, inclusive superusuário, e nada é gravado.
  Evidência: `cmj/cms/services/s_base.py::ServicoDoCms.pode`.
- CMS-API-034 [implementado] O `expand` de uma relação com model do `cms` entrega o registro
  relacionado só a quem o lê, pelo serviço dele, e com os mesmos campos reservados. A quem não
  o lê, entrega só o id.
  Evidência: `cmj/api/serializers_cms.py::CmsSerializerMixin.get_fields`.

### Campos

- CMS-API-040 [implementado] Os campos de origem (papel, id e as duas impressões digitais) só saem
  para superusuário.
  Evidência: `cmj/cms/services/s_campos.py::CamposReservados.retirar`.
- CMS-API-041 [implementado] O caminho do arquivo da versão de mídia não sai para ninguém, nem no
  campo, nem no texto que identifica o registro.
  Evidência: `cmj/cms/services/s_campos.py::CAMPOS_RESERVADOS`,
  `cmj/cms/models/m_midia.py::VersaoDeMidia.__str__`.
- CMS-API-042 [implementado] O estado de envio à rede social e as relações com usuário só saem
  para quem tem a permissão de listar o model.
  Evidência: `cmj/cms/services/s_campos.py::CAMPOS_RESERVADOS`,
  `cmj/api/serializers_cms.py::CmsSerializerMixin.get_fields`.
- CMS-API-043 [implementado] A lista dos campos reservados de cada model fica num registro só, nos
  serviços do `cms`. O serializer a consulta e retira os campos na classe, de modo que filtro e
  ordenação gerados não existem para campo que o usuário não recebe.
  Evidência: `cmj/cms/services/s_campos.py::CamposReservados`,
  `cmj/api/serializers_cms.py::CmsSerializerMixin`.
- CMS-API-044 [implementado] Um teste reprova o model do `cms` que tenha campo de origem, de
  arquivo ou de envio fora do registro de campos reservados.
  Evidência: `cmj/cms/services/s_campos.py::CamposReservados.pendencias`.

## Requisitos de segurança

Modelagem feita em 2026-11-29 sobre as rotas da API e a tela da página, pelos sete itens da
varredura de `docs/specs/README.md`.

- CMS-API-050 [implementado] Anônimo recebe 401 em toda rota de `/api/cms/`, e a conta sem a
  permissão do model recebe 403, na lista e no detalhe, sem que o corpo da resposta diga se o
  registro existe. Item da varredura: 1.
  Evidência: `cmj/api/views_cms.py:11`.
- CMS-API-051 [implementado] Quem tem a permissão do model recebe pela API o mesmo conjunto de
  registros que o serviço dá a ele: ter a permissão de listar não alarga a leitura. Um teste
  compara, por perfil e por model, a lista da API com o `visiveis`. Item da varredura: 1.
  Evidência: `cmj/cms/services/s_leitura.py::LeituraDePaginas`.
- CMS-API-052 [implementado] O id de um registro que o usuário não lê responde 404 no detalhe, na
  alteração e na exclusão, e não 403: a rota não confirma que o registro existe.
  Item da varredura: 1.
  Evidência: `cmj/cms/services/s_leitura.py:128`.
- CMS-API-053 [implementado] A resposta da API não traz, para quem não é superusuário, o id do
  registro de origem no portal atual nem impressão digital, e não traz para ninguém caminho de
  arquivo no armazenamento. Item da varredura: 2.
  Evidência: `cmj/cms/services/s_campos.py::CamposReservados.retirar`.
- CMS-API-054 [implementado] O filtro por campo reservado é ignorado para quem não recebe o campo:
  não dá para descobrir o valor testando filtros. Item da varredura: 2.
  Evidência: `cmj/api/serializers_cms.py::CmsSerializerMixin.get_fields`.
- CMS-API-055 [implementado] Nenhuma rota do `cms` entrega arquivo: a versão de mídia guarda só
  texto, e a API não tem action de arquivo. Item da varredura: 3.
  Evidência: `cmj/cms/models/m_midia.py::VersaoDeMidia`.
- CMS-API-056 [implementado] O canal de sincronização por WebSocket não avisa gravação de model do
  `cms`: o app fica fora da lista de apps sincronizados. Item da varredura: 5.
  Evidência: `cmj/painelset/signals_sync_refresh.py::regex_applabels_permitidos`.
- CMS-API-057 [implementado] A permissão de ler restritos tem padrão seguro: sem ela, e sem ser
  superusuário, o usuário é tratado como anônimo. Usuário inativo não lê restrito.
  Item da varredura: 6.
  Evidência: `cmj/cms/services/s_acesso.py::RepositorioDeAcesso.leitor`.
- CMS-API-058 [implementado] As listas da API são paginadas, e `get_all` segue o teto da API
  gerada. A decisão de leitura de uma lista custa um número fixo de consultas, que não cresce
  com o número de registros. Item da varredura: 7.
  Evidência: `cmj/cms/services/s_acesso.py::RepositorioDeAcesso.mapa`.

## Desenho

| Peça | Onde | Padrão | Papel |
| --- | --- | --- | --- |
| `Leitor` | serviços | Value Object | O que um usuário é para a leitura: anônimo, autenticado, leitor de restritos, superusuário |
| `MapaDeAcesso` | serviços | Value Object | As seções, com as de baixo, e as páginas que o usuário lê por regra |
| `RepositorioDeAcesso` | serviços | Repository | Única peça que confere a permissão e que lê as regras e a árvore de seções |
| `TransformadorDeRegras` | migrador | Strategy | Das regras do sigad com usuário para regras de leitor |
| `LeituraDePaginas` | serviços | Specification | Passa a montar o filtro pelo `Leitor` e pelo mapa |
| `CamposReservados` | serviços | Registry | Por model: campos só de superusuário, só de quem lista e de ninguém |
| `CmsSerializerMixin` | `cmj/api` | Template Method sobre o serializer do projeto | Retira os campos reservados em `get_fields` |
| Registro na API | `cmj/api/views_cms.py` | | `build_class` do app com o mixin do `cms` |

## Riscos de segurança

Nenhum: a parte só acrescenta leitura ao `cms` e uma permissão a um grupo que já lê restritos
(2026-11-29).

## Dúvidas

- D1. Quem alcança a API (CMS-API-002 e 050). A rota gerada exige as permissões `list_` e
  `detail_` do model. Opções: (a) o grupo de leitores de restritos recebe só a permissão de
  ler restrito, que vale nas telas; nenhuma permissão de model do `cms` vai para grupo agora, e
  a API responde só ao superusuário, até uma tela precisar dela; (b) o grupo recebe também
  `list_` e `detail_` de seção, página, bloco, mídia, versão de mídia e caminho, e as 17
  pessoas passam a consultar o `cms` pela API. Com (a), o acesso por perfil é provado nos testes
  com contas de teste que têm as permissões de model. Recomendação: (a): é a mesma linha da D11
  de `servicos.md`, e nenhuma tela usa a API do `cms` ainda. Decisão (2026-11-29): (a).
- D2. Nome da permissão (CMS-API-001). Opções: (a) `cms.ler_conteudo_restrito`, no model da
  página, valendo para seções e páginas; (b) duas permissões, uma por model. Recomendação: (a).
  Decisão (2026-11-29): (a).
- D3. Regra de acesso por usuário (`modelo.md`, CMS-MOD-090; `servicos.md`, CMS-SRV-031 e 034).
  O roteiro não diz em que parte o registro `RegraDeAcesso` nasce. Hoje são 6 regras de seção
  e 2 de documento com usuário (medição de 2026-11-29 no banco de desenvolvimento, em somente
  leitura). Opções: (a) fica para uma parte própria, a acrescentar ao roteiro depois da C6;
  até lá, no v8, restrito é lido por quem tem a permissão geral; (b) entra nesta parte: o
  registro, a cópia pelo migrador, o mapa de acesso por seção e o perfil "leitor por regra" nos
  testes. Com (a), as 3 pessoas das regras não leem pelo v8 o que leem hoje por regra, mas só
  quem tem o cookie vê o v8. Recomendação: (b): esta é a parte do acesso, e a prova por perfil
  fica incompleta sem a regra; custa um registro, uma migration e uma passada no migrador.
  Decisão (2026-11-29): (b).
- D4. Registros do migrador na API (CMS-API-016 e 030). Opções: (a) execução e divergência
  entram na API com os demais, lidos só pelo superusuário; (b) ficam fora da API até a tela de
  operador da F3. Recomendação: (a): o serviço já recusa tudo a quem não é superusuário, e
  deixar um model do app fora do registro pede exceção no gerador. Decisão (2026-11-29): (a).
- D5. Página restrita com período de publicação (CMS-API-010). A regra de publicada é da página
  pública. Opções: (a) a página restrita é lida pelo leitor de restritos com qualquer data,
  como hoje no portal atual; (b) a restrita também respeita início e fim. Das 3 páginas
  restritas copiadas, nenhuma tem data de início. Recomendação: (a). Decisão (2026-11-29): (a).

## Fora do escopo

- Abrir um model ao público na API: a parte cuja tela pública precisar dele.
- Grupos de redação e de estrutura, e toda regra de gravação: partes C6, F1 e F3.
- Álbum e a permissão de consultar o acervo: a parte da mídia.
- Tela de operador para as regras de acesso: parte F3.
- O papel de editor da regra de acesso: nasce no registro, e passa a valer com a gravação,
  na virada de escrita.
