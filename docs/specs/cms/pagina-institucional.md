# CMS: página institucional

Status: implementado; a tela foi aprovada pelo responsável em 2026-11-29
Última verificação: 2026-11-29 (commit `672d39178`)
Código principal: `cmj/cms/models/`, `cmj/cms/services/`, `cmj/cms/migrador/`, `cmj/cms/views/`,
`cmj/cms/conferencia/`, `_templates/v8/v8/cms/pagina.html`
Testes: `cmj/cms/tests/test_pagina_institucional.py`
Quando ler: Antes de mexer na página institucional no v8 ou na cópia das seções e das páginas
institucionais.

Esta é a mini-spec da parte C3 do `roteiro.md`: a primeira fatia de ponta a ponta. Ela cria os
primeiros registros do `cms`, copia do sigad as seções e as páginas institucionais, e mostra a
página no v8, no mesmo endereço, para quem tem o cookie da troca de portal. É a parte que prova
que as peças das specs funcionam juntas: registros, migrador, serviço de leitura, despachante e
tela.

As seis dúvidas foram decididas pelo responsável em 2026-11-29, e todas as regras estão
implementadas, com teste. Os números vêm de medição feita em 2026-11-29 no banco de
desenvolvimento, com a sessão em somente leitura.

## O que os dados mostram

O sigad tem 35 documentos do tipo página. Eles não são todos iguais:

| Grupo | Páginas |
| --- | --- |
| Só texto e imagem, fora de subsite e sem ligação com matéria | 29 |
| Com galeria ou vídeo no conteúdo | 4 |
| Capa de subsite só com texto e imagem | 1 |
| Ligada a matéria legislativa | 1 |

Das 29 copiadas, 24 são públicas em seção pública, 3 são restritas, 1 é privada e 1 é pública em
seção restrita. Oito ficam na seção `popup`. Cinco são capa da seção delas: o endereço da seção
mostra a página, e o endereço da própria página redireciona para o da seção. Outras 11 são
citadas como capa por classes de redirecionamento, que nunca as mostram; elas abrem só no
endereço delas. Nenhuma tem endereço do portal anterior.

## Escopo

- App que recebe o código: `cmj.cms`. Models em `models/`, um módulo por conceito; migrador num
  pacote próprio; tela em `views/`, com template em `_templates/v8/v8/cms/`.
- Pontos de entrada planejados: o endereço da página e o endereço da seção que tem capa, pelo
  despachante, só com a troca de portal ligada; e o command `cms_migrar`.
- Legado tocado: `sapl/sanitize.py` (campos de HTML do `cms` no saneamento global) e
  `_frontend/v8/src/css/temas/oficial/elementos.css` (figura com alinhamento, que pede o rebuild
  do v8 para valer fora do modo de desenvolvimento). O sigad é só lido.
- Fica para as partes seguintes: a task, a trava e os registros de execução e de divergência
  (C4); a API e os grupos (C5); a navegação e o orquestrador de trilhas (C6); as páginas com
  galeria, vídeo, áudio e arquivo (D2 a D4); a listagem de seção (D5); o subsite (D6); a entrega
  de imagem pelo `cms` (D23).

## Regras

### Registros

- CMS-PIN-001 [implementado] A parte cria `Secao`, `Caminho`, `Pagina`, `Bloco`, `Midia` e
  `VersaoDeMidia`, com os campos de `modelo.md` e as garantias do banco de CMS-MOD-016, 020, 021,
  034 e 041.
  Evidência: `cmj/cms/models/m_caminho.py::Caminho.Meta`, `cmj/cms/models/m_pagina.py::Bloco.Meta`,
  `cmj/cms/models/m_secao.py::Secao.Meta`.
- CMS-PIN-002 [implementado] O campo que aponta para um registro que ainda não existe entra na parte
  que cria esse registro: o álbum da mídia e o item de navegação do caminho. Os demais campos
  de `modelo.md` já nascem, inclusive a relação da página com parlamentares, matérias e o vídeo
  do canal.
  Evidência: `cmj/cms/models/m_pagina.py::Pagina`, `cmj/cms/models/m_midia.py::Midia`.
- CMS-PIN-003 [implementado] Os tipos de página e de bloco já nascem com todos os valores de
  `modelo.md`, mesmo os que esta parte ainda não copia nem exibe.
  Evidência: `cmj/cms/models/m_pagina.py::Pagina.Tipo`, `cmj/cms/models/m_base.py::Visibilidade`.
- CMS-PIN-004 [implementado] A versão de mídia guarda o caminho do arquivo como texto, e não como
  campo de arquivo: gravar o registro não abre, não move nem lê arquivo.
  Evidência: `cmj/cms/models/m_midia.py::VersaoDeMidia`.
- CMS-PIN-005 [implementado] Os campos de HTML dos models novos estão declarados no registro de
  campos de texto do `cms` e no saneamento global do projeto (`fundacao.md`, CMS-FUN-044).
  Evidência: `cmj/cms/services/s_html.py::CAMPOS_DE_TEXTO`, `sapl/sanitize.py::RICH_TEXT_FIELDS`.

### Cópia

- CMS-PIN-010 [implementado] Todas as seções são copiadas, com pai, ordem, visibilidade, visibilidade
  efetiva, apresentação, capa e os acertos de `migrador.md`, CMS-MIG-053. A árvore inteira é
  necessária para a visibilidade efetiva e para a trilha.
  Evidência: `cmj/cms/migrador/transformacao.py:152`,
  `cmj/cms/migrador/gravacao.py::GravadorDoDestino`, `cmj/cms/migrador/transformacao.py::Acertos`.
- CMS-PIN-011 [implementado] É copiada a página do tipo página cujo conteúdo é só texto e imagem e
  que não é de subsite. A que tem galeria, vídeo, áudio ou arquivo, e a de subsite, não são
  copiadas nesta parte: continuam só no portal atual.
  Evidência: `cmj/cms/migrador/origem.py::LeitorDaOrigem.capas`.
- CMS-PIN-012 [implementado] De cada página copiada vêm os blocos de texto e de imagem, as mídias das
  imagens, as versões delas e os caminhos: o canônico da página e o de cada mídia.
  Evidência: `cmj/cms/migrador/transformacao.py::TransformadorDePagina`,
  `cmj/cms/migrador/gravacao.py::GravadorDoDestino`.
- CMS-PIN-013 [implementado] A cópia segue `migrador.md` no que esta parte alcança: agregado gravado
  inteiro, identidade pela origem, impressão digital em dois níveis, exclusão por ausência,
  gravação em lote, HTML pela política do `cms`, texto do documento como primeiro bloco e título
  do contêiner no primeiro bloco sem título ou num bloco só de título.
  Evidência: `cmj/cms/migrador/origem.py::LeitorDaOrigem.ids_de_album`,
  `cmj/cms/migrador/gravacao.py::GravadorDoDestino`,
  `cmj/cms/migrador/transformacao.py::TransformadorDePagina`.
- CMS-PIN-014 [implementado] O command `cms_migrar` roda a cópia completa e tem o modo que só relata.
  Nesta parte ele escreve as contagens e as divergências na saída; a task, a trava e os
  registros no banco vêm na C4.
  Evidência: `cmj/cms/management/commands/cms_migrar.py::Command`.
- CMS-PIN-015 [implementado] Rodar o command de novo sem mudança no sigad não grava nada.
  Evidência: `cmj/cms/migrador/gravacao.py::GravadorDoDestino.pagina`.
- CMS-PIN-016 [implementado] O command recusa rodar com o `cms` fora do estado de somente leitura.
  Evidência: `cmj/cms/migrador/migrador.py::MigradorDoSigad`.
- CMS-PIN-017 [implementado] O texto é convertido como a tela do portal atual o exibe: o que traz a
  palavra `markdown` passa pela mesma conversão de markdown, e nos demais o endereço escrito por
  extenso vira link. Depois vale a política de HTML do `cms`.
  Evidência: `cmj/cms/migrador/transformacao.py::TransformadorDePagina`.
- CMS-PIN-018 [implementado] A data de alteração da página só anda quando a origem muda. A regravação
  provocada por mudança de versão do transformador não a altera.
  Evidência: `cmj/cms/migrador/gravacao.py::GravadorDoDestino._gravar_pagina`,
  `cmj/cms/migrador/projecao.py::SeloDaVersao`.
- CMS-PIN-019 [retirada] Substituída por CMS-NOT-004.

### Leitura

- CMS-PIN-020 [implementado] O serviço da página devolve, para um usuário, as páginas que ele lê,
  pelas regras de `servicos.md`, CMS-SRV-010 a 013, 022 e 030 a 034. Nesta parte a permissão
  geral de ler restritos ainda não existe: restrito é lido só pelo superusuário, e privado, pelo
  dono e pelo superusuário.
  Evidência: `cmj/cms/services/s_leitura.py:56`, `cmj/cms/services/s_leitura.py:36`.
- CMS-PIN-021 [implementado] O serviço da seção, o do bloco, o da mídia e o do caminho seguem
  `servicos.md`, CMS-SRV-023, 033, 036 e 040.
  Evidência: `cmj/cms/services/s_leitura.py:133`, `cmj/cms/services/s_leitura.py:140`,
  `cmj/cms/services/s_leitura.py:203`.
- CMS-PIN-022 [implementado] A peça que resolve endereços para o despachante lê os caminhos: acha o
  alvo de um endereço sem conferir a leitura, que é da tela.
  Evidência: `cmj/cms/services/s_caminhos.py::ResolvedorDeCaminhos`.

### Endereços

- CMS-PIN-030 [implementado] O endereço canônico de uma página copiada abre a página no v8. O tipo
  ligado no despachante é a página do tipo página.
  Evidência: `cmj/cms/views/v_ligados.py::DespachoDoCms`,
  `cmj/cms/views/v_pagina.py::PaginaDoCmsView`.
- CMS-PIN-031 [implementado] O endereço de uma seção que tem capa abre a página de capa, quando a
  capa é uma página copiada. O endereço da seção sem capa, ou com capa que não foi copiada,
  continua no portal atual.
  Evidência: `cmj/cms/services/s_caminhos.py::ResolvedorDeCaminhos._resolver`,
  `cmj/cms/services/s_pagina_tela.py::LocalizadorDePagina.pagina_de`.
- CMS-PIN-032 [implementado] O endereço da página que é capa da seção dela redireciona para o
  endereço da seção, como hoje.
  Evidência: `cmj/cms/views/v_pagina.py::PaginaDoCmsView.get`,
  `cmj/cms/services/s_pagina_tela.py::LocalizadorDePagina.endereco_de_exibicao`.
- CMS-PIN-033 [implementado] A página que o usuário não lê responde como endereço inexistente, pelo
  v8, e a requisição não vai ao portal atual.
  Evidência: `cmj/cms/views/v_pagina.py::PaginaDoCmsView.get`.
- CMS-PIN-034 [implementado] O tipo só é ligado no despachante depois da aprovação visual do
  responsável. A página do tipo página foi aprovada em 2026-11-29 e está ligada. Antes da
  aprovação, a tela de um tipo é exercitada pelos testes e pela conferência, que o liga pela
  configuração `CMS_TIPOS_EM_CONFERENCIA`, válida só em modo de desenvolvimento.
  Evidência: `cmj/cms/views/v_ligados.py::DespachoDoCms`,
  `cmj/settings/cms.py::CMS_TIPOS_EM_CONFERENCIA`.

### Tela

- CMS-PIN-040 [implementado] A página usa o layout `app_topbar` do v8, com o título, a descrição, a
  data de publicação e os blocos na ordem.
  Evidência: `_templates/v8/v8/cms/pagina.html:1`.
- CMS-PIN-041 [implementado] O bloco de texto mostra o título, quando há, e o HTML pela tag de
  conteúdo do `cms`.
  Evidência: `_templates/v8/v8/partials/cms/blocos.html:5`.
- CMS-PIN-042 [implementado] O bloco de imagem mostra a imagem, com o alinhamento do bloco, e a
  descrição como legenda. O endereço da imagem é o caminho da mídia, com a largura pedida, que o
  portal atual continua entregando.
  Evidência: `_templates/v8/v8/partials/cms/blocos.html:8`,
  `cmj/cms/services/s_pagina_tela.py::MontadorDaPagina._bloco`.
- CMS-PIN-043 [implementado] A trilha é o Início, as seções acima e a página. Nesta parte a tela a
  informa ao shell como as demais páginas do v8 fazem hoje; o orquestrador assume na C6.
  Evidência: `cmj/cms/services/s_pagina_tela.py::TrilhaDasSecoes`.
- CMS-PIN-044 [implementado] A página tem título de aba e descrição nas metatags, e não tem Vue: é
  HTML do Django. O endereço canônico e o Open Graph vêm do parcial de metadados da D25, com o
  endereço base lido da configuração (`apelidos-erros.md`, CMS-APE-020 a 022).
  Evidência: `_templates/v8/v8/cms/pagina.html:4`.

## Requisitos de segurança

Modelagem feita em 2026-11-29 sobre o endereço de página, o endereço de seção com capa e o
command, pelos sete itens da varredura de `docs/specs/README.md`.

- CMS-PIN-050 [implementado] Anônimo e conta sem vínculo só abrem a página publicada de visibilidade
  efetiva pública. A restrita, a privada, a pública fora do período e a pública sob seção
  restrita respondem como endereço inexistente. Item da varredura: 1.
  Evidência: `cmj/cms/services/s_leitura.py::LeituraDePaginas`.
- CMS-PIN-051 [implementado] A tela busca a página pelo serviço. O redirecionamento da capa só
  acontece para quem lê a página: quem não lê recebe a resposta de endereço inexistente, sem o
  endereço da seção. Item da varredura: 1.
  Evidência: `cmj/cms/services/s_pagina_tela.py::LocalizadorDePagina.pagina_de`,
  `cmj/cms/views/v_pagina.py::PaginaDoCmsView.get`.
- CMS-PIN-052 [implementado] A tela só responde a `GET` e `HEAD` e não grava nada. A resposta de
  página que não é pública leva cache privado. Item da varredura: 1.
  Evidência: `cmj/cms/views/v_pagina.py:21`, `cmj/cms/views/v_pagina.py::PaginaDoCmsView.get`.
- CMS-PIN-053 [implementado] Título, descrição e legenda saem com escape, e o HTML dos blocos sai só
  pela tag de conteúdo. O template não usa `|safe`. Item da varredura: 4.
  Evidência: `_templates/v8/v8/cms/pagina.html:8`.
- CMS-PIN-054 [implementado] O endereço da imagem é montado do caminho gravado e de uma largura de
  lista fechada, nunca de valor da requisição. Item da varredura: 3.
  Evidência: `cmj/cms/services/s_pagina_tela.py::MontadorDaPagina`.
- CMS-PIN-055 [implementado] A tela faz um número fixo de consultas, que não cresce com o número de
  blocos da página nem com a profundidade da seção. Item da varredura: 7.
  Evidência: `cmj/cms/services/s_pagina_tela.py::MontadorDaPagina.montar`.
- CMS-PIN-056 [implementado] O command vale-se dos requisitos de `migrador.md`, CMS-MIG-120 a 130,
  no que esta parte alcança: grava só em tabelas do `cms`, não toca arquivo, não copia o
  `metadata` da versão e tira primeiro do público o que deixou de ser público.
  Item da varredura: 1.
  Evidência: `cmj/cms/migrador/gravacao.py::GravadorDoDestino`,
  `cmj/cms/migrador/gravacao.py::GravadorDoDestino._gravar_regra`.
- CMS-PIN-060 [implementado] O command `cms_conferir` compara as páginas copiadas com o portal atual:
  os dados, o conteúdo e o acesso. Ele só roda em modo de desenvolvimento, só pede ao servidor
  local e abre a própria transação em somente leitura (`conferencia.md`, CMS-CNF-014 e 070).
  Item da varredura: 6.
  Evidência: `cmj/cms/conferencia/conferencia.py:412`,
  `cmj/cms/management/commands/cms_conferir.py::Command.handle`.

## Desenho

| Peça | Onde | Padrão | Papel |
| --- | --- | --- | --- |
| Models por conceito | `models/` | | `m_secao`, `m_caminho`, `m_pagina`, `m_midia` |
| Base de origem | `models/` | mixin abstrato | Model e id de origem e impressão digital (CMS-MOD-002) |
| Regra de publicada | serviços | Specification | Uma definição, sobre o registro e como filtro |
| Mapa de acesso | serviços | Value Object | As seções que o usuário lê |
| Serviço de cada model | serviços, em `Model.service` | Contrato do serviço do model | `visiveis` e `pode` |
| Resolvedor de caminhos | serviços | Implementação da porta do despachante | Endereço para alvo |
| Peças do migrador | pacote do migrador | As de `migrador.md` | Leitor, transformadores, projeções, plano e gravador |
| Tela da página | `views/` | View sobre a base de página do v8 | Busca pelo serviço e monta os dados do layout |
| Apresentador da página | serviços | Value Object | O que o template recebe: título, datas, blocos, trilha, metatags |

## Riscos de segurança

Nenhum: a parte só lê o legado (2026-11-29).

## Dúvidas

- D1. Quais páginas esta parte copia e exibe (CMS-PIN-011 e 019). Opções: (a) as 30 de texto e imagem
  fora de subsite, inclusive as 9 da seção `popup`; as 4 com galeria ou vídeo e a de subsite
  esperam as partes delas; (b) as 35, com os blocos que ainda não existem deixados de fora, o
  que mostraria página incompleta no v8. Recomendação: (a). Decisão (2026-11-29): (a).
- D2. Capa de seção (CMS-PIN-031 e 032). Dezoito das 35 páginas são capa. Opções: (a) a parte já
  trata a capa: o endereço da seção abre a página, e o da página redireciona para o da seção,
  como hoje; (b) a capa fica para a parte da listagem de seção, e nesta só as 12 páginas que
  não são capa aparecem no v8. Recomendação: (a): sem a capa, a fatia deixa de fora as páginas
  mais vistas, como Fale Conosco, Acessibilidade e Política de Privacidade. Decisão (2026-11-29): (a).
- D3. Layout da página (CMS-PIN-040). Opções: (a) `app_topbar`: menu no cabeçalho, trilha e
  conteúdo centralizado, em largura de leitura; (b) `landing`: faixa de destaque de largura
  total e sem trilha; (c) `app_sidebar`, com menu lateral da seção. Recomendação: (a): a página
  institucional é texto corrido e precisa da trilha; a escolha é conferida nos prints.
  Decisão (2026-11-29): (a).
- D4. Campos dos registros (CMS-PIN-001 a 003). Opções: (a) os seis registros nascem com todos
  os campos de `modelo.md` que não dependem de registro ainda inexistente; (b) só os campos que
  esta parte usa, e cada parte acrescenta os dela. Com (b) há uma migration a mais por parte, e
  a produção roda `migrate` a cada deploy. Recomendação: (a). Decisão (2026-11-29): (a).
- D5. Como a cópia roda nesta parte (CMS-PIN-014). Opções: (a) um command simples, chamado à
  mão, que escreve o resultado na saída; a task de um minuto, a trava e os registros de
  execução e de divergência entram na C4; (b) juntar a C4 nesta parte. Recomendação: (a): a
  parte já é a maior do roteiro, e a conferência dela não depende da task. Decisão (2026-11-29): (a).
- D6. Leitura de restrito antes dos grupos (CMS-PIN-020). O grupo que lê restritos entra na C5.
  Opções: (a) até lá, no v8, página restrita só abre para superusuário; (b) antecipar para esta
  parte a permissão e o grupo. Com (a), as 3 páginas restritas respondem como inexistentes, no
  v8, às 17 pessoas do grupo, mas só quem tem o cookie vê o v8, e hoje só o superusuário o
  emite. Recomendação: (a). Decisão (2026-11-29): (a).

## Fora do escopo

- Listagem de seção, menu do site e mapa do site.
- Entrega do arquivo de imagem e miniaturas pelo `cms`.
- Edição: o `cms` está em somente leitura.
- Índice de busca e rede social.
