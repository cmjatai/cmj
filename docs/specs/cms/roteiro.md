# CMS: roteiro de construção

Status: acordado (confirmado pelo responsável em 2026-11-29; nada implementado)
Última verificação: 2026-12-04 (commit `2ad303946`)
Código principal: a criar, no app novo cmj/cms
Testes: a criar
Quando ler: Antes de criar ou mexer em `cmj/cms`, para saber a próxima parte, o ciclo de cada uma e
a convivência com o portal.

Este é o plano de construção do `cms` e o registro de onde ele está. O `cms` é construído em
partes pequenas, cada uma entregue de ponta a ponta: os registros de que precisa, o trecho do
migrador, o serviço, a tela no v8 e a conferência. Enquanto isso o portal atual continua no ar,
com o CMS atual (`cmj/sigad`) como fonte, e o v8 só é visto por quem tem o cookie da troca de
portal. Abrir o v8 ao público é decisão do responsável, tomada ponto a ponto, quando ele julgar
que o conjunto está maduro. Há três passos possíveis: liberar a todos o botão de conferir o
portal novo; a virada de leitura, em que o público passa a ver o v8 sem cookie; e a virada de
escrita, em que a redação passa a editar no `cms`.

O que o `cms` guarda está em `modelo.md`; quem lê e quem grava, em `servicos.md`; a cópia dos
dados, em `migrador.md`; e como cada parte é conferida, em `conferencia.md`. Aqui ficam as regras
que valem para todas as partes, a lista das partes e o estado de cada uma. As regras são
`[acordado]`: foram confirmadas pelo responsável em 2026-11-29, com as cinco dúvidas decididas.

**Ao terminar uma parte, atualize a coluna Estado dela e a linha Última verificação.**

## Escopo

- App que recebe o código: `cmj.cms`. As telas públicas usam as bases de página do v8.
- Legado tocado ao longo do roteiro, cada toque na parte que o faz: `cmj/settings/apps.py`
  (registro do app), `cmj/urls.py` e `cmj/v8/urls_raiz.py` (despachante e rotas),
  `cmj/globalrules/map_rules.py` (grupos), `cmj/api/views.py` e um módulo novo da API do `cms`,
  `sapl/sanitize.py` (campos de HTML do `cms`), `cmj/v8/services/s_menu.py` (fonte do menu),
  `cmj/celery.py` e os scripts de `docker/` (task e fila `cq_cms`) e, nas viradas,
  `cmj/haystack.py`, `cmj/search/search_indexes.py` e `cmj/videos/functions.py`.
- Specs do v8 que mudam: `docs/specs/v8/portal.md` (V8-PORTAL-002), `docs/specs/v8/shell.md`
  (V8-SHELL-001 e 004), `docs/specs/v8/menu-paineis.md` e, com a barra de acessibilidade,
  `docs/specs/v8/templates.md` (V8-TPL-020). Cada mudança é feita na parte que a provoca.
- Decisões já tomadas pelo responsável (2026-11-28 e 29): construção por fatias; a primeira
  fatia é a página institucional; o sigad não é refatorado; mesmos endereços e mesmo conteúdo,
  com o visual do v8; a abertura do v8 ao público é decisão dele, caso a caso, sem condição
  automática; e a trilha de todas as telas passa a vir de um orquestrador com os registros no
  banco e a regra no serviço (`trilhas.md`).

## Ciclo de cada parte

1. Mini-spec da parte em `docs/specs/cms/`, com prefixo próprio, regras `[desejado]` e os
   requisitos de segurança dos pontos de entrada dela (skill `spec-nova`). Se a parte reconstrói
   uma capacidade do portal atual que ainda não foi levantada, o levantamento vem antes (skill
   `spec-legado`).
2. Dúvidas decididas pelo responsável.
3. Testes de acesso por perfil e testes das regras, ligados às regras da mini-spec.
4. Implementação: registros, trecho do migrador, serviço, tela.
5. Conferência, pelo protocolo de `conferencia.md`.
6. Aprovação visual do responsável, que é o critério de pronto.
7. O tipo da parte é ligado no despachante (CMS-ROT-004), e a parte vai para commit.

Uma parte só começa com a anterior aprovada. Rebuild dos frontends, push e docker ficam com o
responsável.

## Regras

### Convivência com o portal atual

- CMS-ROT-001 [acordado] As rotas do portal mantêm o nome e o padrão nos dois conjuntos de rotas,
  o do portal atual e o da troca de portal. O `reverse` de qualquer nome dá o mesmo caminho nos
  dois. Evidência: a criar.
- CMS-ROT-002 [acordado] Sem o cookie da troca de portal nenhuma tela do `cms` responde: o portal
  é o de hoje. Isso só muda na virada de leitura (CMS-ROT-021). Evidência: a criar.
- CMS-ROT-003 [acordado] Com a troca de portal ligada, o endereço de conteúdo chega a um
  despachante. O portal atual é o padrão. O `cms` só atende quando tudo isto vale: o método é
  `GET` ou `HEAD`; o caminho não tem ponto; o caminho não é de endereço curto; e o endereço leva,
  no `cms`, a um registro de tipo e seção já ligados. Evidência: a criar.
- CMS-ROT-004 [acordado] A lista do que está ligado no despachante fica num lugar só, no código,
  e começa vazia. Cada parte acrescenta o tipo dela depois da aprovação visual.
  Evidência: a criar.
- CMS-ROT-005 [acordado] Quando o `cms` atende e o usuário não lê o registro, a resposta é a de
  endereço inexistente, dada pelo `cms`; a requisição não volta ao portal atual.
  Evidência: a criar.
- CMS-ROT-006 [acordado] A falha inesperada do `cms` ao montar uma página é registrada, e a
  requisição é atendida pelo portal atual. Evidência: a criar.
- CMS-ROT-007 [acordado] O despachante conta o que o `cms` atendeu e o que foi ao portal atual,
  por motivo, numa métrica do portal. Evidência: a criar.
- CMS-ROT-008 [acordado] O endereço de conteúdo não termina em barra, como hoje. É exceção
  registrada à regra do v8 sobre a barra final (V8-ARQ-013). Evidência: a criar.

### Organização do código

- CMS-ROT-010 [acordado] As telas públicas do `cms` ficam nas views do próprio app, sobre as
  bases de página do v8. Os templates ficam em `_templates/v8/v8/cms/`, e as parciais, em
  `_templates/v8/v8/partials/cms/`. Evidência: a criar.
- CMS-ROT-011 [acordado] O app do v8 não importa o `cms`. O que o shell do v8 precisa dele, como
  o menu do site e a trilha, chega por uma porta definida no v8 e um adaptador que o `cms`
  registra. A exceção é o módulo que monta as rotas da troca de portal. Evidência: a criar.
- CMS-ROT-012 [acordado] Só o pacote do migrador e o da conferência importam o sigad.
  Evidência: a criar.
- CMS-ROT-013 [acordado] Os templates do `cms` seguem as proibições do v8 (V8-ARQ-062 e
  V8-TPL-063). O HTML de conteúdo sai por uma tag só, que aceita apenas valor produzido pela
  política de HTML do `cms`. Evidência: a criar.
- CMS-ROT-014 [acordado] A tela pública é legível sem JavaScript. O Vue entra em ilha só onde há
  interação, como no visualizador de galeria, no carrossel e na busca da Transparência.
  Evidência: a criar.
- CMS-ROT-015 [acordado] O uso do Vue segue as fases: nenhuma parte da Fase C tem Vue; as fatias
  públicas das Fases D e E têm ilhas pontuais; e só o editor de páginas é uma zona inteira do
  Vue.
  Evidência: a criar.
- CMS-ROT-016 [acordado] A ilha de tela pública recebe os dados do Django, em propriedades
  escritas na própria página, ou pede ao Django um fragmento HTML pronto. Por padrão ela não
  chama a API; a que precisar tem isso decidido na mini-spec da parte (`servicos.md`,
  CMS-SRV-106). Evidência: a criar.
- CMS-ROT-017 [acordado] O HTML de conteúdo nunca é montado pelo Vue: sai sempre do Django, pela
  tag de CMS-ROT-013. Evidência: a criar.

### Abertura ao público e viradas

- CMS-ROT-020 [acordado] Nenhum passo de abertura do v8 ao público acontece por condição
  automática: cada um é decisão do responsável, depois de conferir o que está pronto, e é ligado
  por configuração. Terminar uma parte, ou uma fase, não abre nada. Evidência: a criar.
- CMS-ROT-021 [acordado] Os passos são três, nesta ordem, e o responsável decide se e quando dá
  cada um: o botão de conferir o portal novo liberado a qualquer visitante; a virada de leitura,
  em que o conjunto de rotas com o `cms` passa a valer para todos, sem cookie; e a virada de
  escrita. A virada de leitura pode ser do conteúdo do CMS, com a capa nova, antes de o resto
  do portal estar no v8. Evidência: a criar.
- CMS-ROT-022 [acordado] Hoje só o superusuário liga a troca de portal
  (`docs/specs/v8/portal.md`, V8-PORTAL-004). Quem pode ligá-la passa a ser configuração:
  superusuário, que é o padrão, ou qualquer visitante. Com o botão liberado, vê o v8 quem
  escolhe ver, e pode voltar ao portal atual quando quiser. Evidência: a criar.
- CMS-ROT-023 [acordado] Cada passo é desfeito pela mesma configuração, sem perda de dado, menos
  a virada de escrita, que tem plano de volta próprio. Evidência: a criar.
- CMS-ROT-024 [acordado] Até a virada de escrita, o sigad é a fonte, a redação edita no editor
  atual, o `cms` fica em somente leitura e o migrador continua rodando. Evidência: a criar.
- CMS-ROT-025 [acordado] A virada de escrita vem junto com a de leitura, ou depois dela, nunca
  antes: enquanto alguém do público vê as páginas do portal atual, o que a redação grava precisa
  estar no sigad. Nela, o `cms` deixa o estado de somente leitura, o migrador é desligado
  (`migrador.md`, CMS-MIG-003), o sigad deixa de aceitar gravação, e o editor atual e as telas
  de classe saem do ar. Evidência: a criar.
- CMS-ROT-027 [acordado] O editor de páginas do `cms` é uma zona do v8, sob `/v8/`, aberta pelo
  link de editar das páginas. Evidência: a criar.
- CMS-ROT-028 [acordado] Depois da virada de escrita, o menu e a trilha das telas do portal que
  ainda forem do v2018 leem a navegação do `cms`. Evidência: a criar.

### Trilhas

- CMS-ROT-026 [acordado] Nenhuma tela do v8 escreve a própria posição na navegação: a trilha de
  toda tela vem do orquestrador de trilhas, que lê os registros do banco (`trilhas.md`). Vale
  para as páginas do `cms`, para as telas do CRUD gerado e para cada app migrado depois.
  Evidência: a criar.

## Partes

Estados: não iniciada, em andamento, aguardando aprovação, pronta.

### Fase C: fundação e primeira fatia

| Parte | Entrega | Pronta quando | Estado |
| --- | --- | --- | --- |
| C1 Fundação | App `cmj.cms` registrado, sem tela; política de HTML com ponto único e tag de template; estado da virada; base dos serviços; testes de arquitetura (`fundacao.md`) | `check` e testes passam; nada muda em tela nenhuma | pronta |
| C2 Despachante | Montagem das rotas e despachante com a lista vazia (CMS-ROT-001 a 008, `despachante.md`) | Com e sem o cookie, todo endereço responde como hoje; `reverse` igual nos dois conjuntos | pronta |
| C3 Página institucional | `Secao`, `Caminho`, `Pagina`, `Bloco` de texto e de imagem, `Midia` e `VersaoDeMidia`; migrador desses registros; serviço de leitura; tela no v8. As imagens ainda saem pelo portal atual, no mesmo endereço. São 29 páginas (`pagina-institucional.md`) | Editar, despublicar e excluir no editor atual aparece no v8 no ciclo seguinte; a segunda execução do migrador não grava nada | pronta |
| C4 Operação do migrador | Command, task na fila `cq_cms`, trava, limite de exclusão, registros de execução e de divergência (`operacao-migrador.md`) | A task roda sozinha; duas execuções ao mesmo tempo não se atropelam; as divergências conhecidas aparecem | pronta |
| C5 API e acesso | API gerada do `cms`, sem model público; grupo de leitura de restritos em `map_rules.py`; `RegraDeAcesso`, com a cópia das regras de leitor; testes de acesso por perfil em todos os serviços existentes (`api-acesso.md`) | Anônimo, conta sem vínculo, leitor de restritos e superusuário recebem o que `servicos.md` diz | pronta |
| C6 Navegação e trilhas | `Navegacao`, `ItemDeNavegacao` e `Atalho`, com o migrador deles; `TrilhaDeRota`, o orquestrador de trilhas e a porta dele no v8; tela administrativa de trilhas e tela de conferência das rotas; carga inicial das trilhas (`trilhas.md`) | Toda tela do v8 mostra a trilha que o banco diz; mudar um registro na tela administrativa muda a trilha sem tocar em código | pronta (`navegacao.md` e `trilhas.md`) |

### Fase D: fatias públicas

| Parte | Entrega | Estado |
| --- | --- | --- |
| D1 Notícia | Página de notícia: texto e imagem, parlamentares e matérias, anterior e próxima, relacionadas (`noticia.md`) | pronta |
| D2 Vídeo e áudio no texto | Bloco de incorporação (`incorporacao.md`) | pronta |
| D3 Arquivo | Bloco de arquivo (`arquivo.md`) | pronta |
| D4 Galeria na página | Bloco de galeria, itens e citação de mídia do acervo (`galeria.md`) | pronta |
| D5 Listagem de seção | Lista paginada, com a marca de listagem (`listagem.md`) | pronta |
| D6 Subsite | Seção de subsite, com tema, e a moldura que a D13 reaproveita (`subsite.md`) | pronta |
| D7 Menu do site | Navegação do menu geral como fonte do menu do v8; muda V8-SHELL-001 e 004 e decide a D1 de `menu-paineis.md` (`menu-do-site.md`) | pronta |
| D8 Mapa do site | Mapa do site, derivado das navegações (`mapa-do-site.md`) | pronta |
| D9 Álbuns | Lista de galerias de imagens e página de álbum (`albuns.md`) | pronta |
| D10 Vídeos | Galeria de vídeos e página de vídeo, lendo o registro do vídeo (`videos.md`) | pronta |
| D11 Áudios e rádio | Lista de áudios e página da rádio (`audios.md`) | pronta |
| D12 Acervo | Banco de Imagens como tela interna, para quem consulta o acervo (`acervo.md`) | pronta |
| D13 Página do parlamentar | Seção de página de parlamentar, na moldura do subsite, com a ficha do cadastro, o menu e as notícias ligadas a ele; o endereço da notícia sob a página leva ao canônico (`parlamentar.md`) | pronta |
| D15 Transparência | Tela das seções de Transparência, com busca: Transparência, Serviços, Acesso Rápido, Institucional e categorias (`transparencia.md`) | pronta |
| D16 Acesso à Informação | Painel do cabeçalho, de uma navegação própria (`acesso-informacao.md`) | pronta |
| D17 Acesso Rápido | Bloco de Acesso Rápido, em abas, na página dele e, quando a E1 vier, na capa; os Serviços saem pela tela da D15 (`acesso-rapido.md`) | pronta |
| D23 Mídia pelo `cms` | Arquivo original e miniaturas entregues pelo `cms`, com a conferência de leitura (`midia.md`) | pronta; ligada em 2026-12-05, depois da conferência da entrega pelo nginx na produção simulada |
| D24 Pacote de galeria e contêiner de arquivos | Pacote das fotos da galeria e do álbum do acervo, guardado e gerado por task, com limites; o contêiner de arquivos sai arquivo a arquivo (`pacote-galeria.md`) | pronta (aprovada em 2026-12-05); ligada no mesmo dia, junto da mídia |
| D25 Apelidos e erros | Endereços do portal anterior, páginas 404 e 403 do portal, metatags e endereço curto, em três fatias: D25a erros, D25b apelidos e redirecionamentos, D25c metatags e endereço curto (`apelidos-erros.md`) | pronta (aprovada em 2026-12-05) |
| D26 Barra de acessibilidade | Barra acima da faixa da marca, em todas as telas do v8, com a aparência da barra de acessibilidade do portal atual. O que cada botão faz é repensado na mini-spec: atalhos para o conteúdo, a página inicial, a pesquisa e o mapa do site, VLibras, alto contraste, tamanho da letra, fale conosco e a página de acessibilidade. Muda a V8-TPL-020 (`docs/specs/v8/barra-acessibilidade.md`) | pronta |

A D14, lista de parlamentares, saiu do escopo do `cms` em 2026-12-05 (ver Fora do escopo).

A ordem das partes D2 a D26 pode mudar a pedido do responsável. Três dependências são fixas:
D4 antes de D9; D7 antes de D8, D15, D16 e D17; e D15 antes de D17, cuja página é a tela da
D15. O levantamento dos parlamentares vem antes de
D13, e o dos endereços curtos antes de D25 (feito em 2026-12-04, guardado com as specs de legado que têm risco).

### Fase E: capa

A capa do portal no v8, e só ela. A primeira parte fixa a moldura da capa e os blocos de
destaque; as seguintes acrescentam cada uma o seu bloco. O bloco de Acesso Rápido da capa é da
D17. Em 2026-11-30 o responsável separou a capa numa fase própria: as partes E1 a E5 eram as
D18 a D22, e a fase de abertura e viradas, que era a E, passou a ser a F.

| Parte | Entrega | Estado |
| --- | --- | --- |
| E1 Capa: destaques | Moldura da capa e destaques de notícias e o bloco de Acesso Rápido da D17 (`capa-destaques.md`); dúvidas decididas em 2026-12-05 | pronta (aprovada em 2026-12-05) |
| E2 Capa: parlamentares | Notícias de parlamentares (`capa-parlamentares.md`); dúvidas decididas em 2026-12-05 | pronta (aprovada em 2026-12-05) |
| E3 Capa: vídeos | Vídeos e transmissão ao vivo (`capa-videos.md`); dúvidas decididas em 2026-12-05 por delegação do responsável | pronta (aprovada em 2026-12-05) |
| E4 Capa: sessões | Sessões da quinzena (`capa-sessoes.md`); dúvidas decididas em 2026-12-05 por delegação do responsável | pronta (aprovada em 2026-12-05) |

O levantamento da capa vem antes de E1, e já foi feito. E1 vem antes das demais partes desta
fase. A E5, popups, saiu do escopo do `cms` em 2026-12-05 (ver Fora do escopo).

### Fase F: abertura, viradas e comportamentos gerais

Nenhuma parte desta fase começa sozinha: cada passo de abertura é decisão do responsável
(CMS-ROT-020). As partes F3, F4 e F5 podem ser construídas e conferidas antes, com o cookie e
no ambiente de desenvolvimento, mas só entram em uso na virada de escrita.

| Parte | Entrega | Estado |
| --- | --- | --- |
| F1 Botão liberado ao público | Configuração de quem pode ligar a troca de portal e ver o botão (CMS-ROT-022); muda V8-PORTAL-004 e 007 | não iniciada |
| F2 Virada de leitura | CMS-ROT-021. Antes: cache com a geração do conteúdo na chave, teste de carga da capa, atraso do migrador medido, cabeçalho `Vary: Cookie` conferido no proxy da frente, ensaio na produção simulada | não iniciada |
| F3 Telas de operador | Seções, navegações, atalhos, destaques, regras de acesso e divergências do migrador, pelo CRUD gerado onde couber; grupo de redação em `map_rules.py`. A tela de trilhas e o grupo de estrutura já vêm na C6 | não iniciada |
| F4 Editor de páginas | Zona do v8 sobre a API gerada, em partes: esqueleto, texto, imagem e envio, galeria, vídeo, áudio, arquivo, ordenação, publicação | não iniciada |
| F5 Escritores e leitores externos | Página de cada vídeo do canal criada pelo `cms`; envio à rede social; índice de busca; estatísticas; relatórios do SAPL; menu e trilha do v2018 (CMS-ROT-028). O levantamento das integrações vem antes | não iniciada |
| F6 Virada de escrita | CMS-ROT-025, com plano de volta na mini-spec dela | não iniciada |
| F7 Comportamentos gerais das páginas | Aviso da LGPD, compartilhamento e cópia de link, e medição de acesso, que hoje são do v2018 e ainda não foram discutidos com o responsável | não iniciada |

## Requisitos de segurança

- CMS-ROT-030 [acordado] Nenhuma parte é ligada no despachante sem os testes de acesso por perfil
  da tela dela passando: anônimo, conta sem vínculo, leitor de restritos e superusuário.
  Item da varredura: 1. Evidência: a criar.
- CMS-ROT-031 [acordado] O despachante decide só pelo método, pelo caminho e pelo registro achado.
  Ele não dá acesso: quem confere a leitura é o serviço do registro. Item da varredura: 1.
  Evidência: a criar.
- CMS-ROT-032 [acordado] A resposta do portal atual entregue por falha do `cms` (CMS-ROT-006)
  passa pelas conferências de acesso do portal atual, como qualquer requisição a ele.
  Item da varredura: 1. Evidência: a criar.
- CMS-ROT-033 [acordado] A página do `cms` que não é pública nunca entra em cache compartilhado,
  e a resposta leva cache privado. Item da varredura: 5. Evidência: a criar.
- CMS-ROT-034 [acordado] Antes de liberar o botão ao público e antes da virada de leitura, a
  paridade de acesso é conferida: uma amostra de endereços não públicos responde a anônimo, no
  v8, como endereço inexistente.
  Item da varredura: 1. Evidência: a criar.

## Riscos de segurança

Nenhum: esta spec não descreve código existente (2026-11-29).

## Dúvidas

- D1. Como o despachante entra nas rotas (CMS-ROT-001 e 003). O endereço de conteúdo é a última
  rota do portal e casa com quase tudo. Opções: (a) `cmj/urls.py` passa a expor também a lista
  de rotas sem o CMS, e as rotas da troca de portal a usam e recriam as duas rotas de conteúdo
  com o mesmo padrão e o mesmo nome, apontando para o despachante; (b) um middleware intercepta
  a requisição quando a view resolvida é a de conteúdo, sem mexer em rota. Com (a), o fluxo fica
  escrito nas rotas, e mudam o texto da V8-PORTAL-002 e um teste dela; com (b), nenhum teste
  muda, mas a rota resolvida deixa de dizer quem atendeu. Recomendação: (a).
  Decisão (2026-11-29): (a).
- D2. Falha do `cms` ao montar uma página (CMS-ROT-006). Opções: (a) a falha é registrada e o
  portal atual atende, enquanto ele existir; (b) a resposta é a página de erro do v8.
  Recomendação: (a): um defeito do `cms` não tira página do ar, e a métrica do despachante
  mostra que ele aconteceu. Decisão (2026-11-29): (a).
- D3. Virada de leitura (CMS-ROT-020 e 021). Opções: (a) uma só, com todas as partes públicas
  aprovadas; até lá só quem tem o cookie vê o v8; (b) por tipo: o público passa a ver no v8 cada
  tipo de página assim que ele é aprovado. Com (b) o público navega entre páginas de dois
  visuais durante meses. Recomendação: (a). Decisão (2026-11-29): (a) como ponto de partida, com
  este ajuste do responsável: não há condição automática. Ele decide ponto a ponto, quando
  julgar o conjunto maduro, e pode primeiro liberar o botão de conferir o portal novo a qualquer
  visitante e depois virar o conteúdo do CMS, com a capa nova, antes do resto do portal.
- D4. Onde fica o editor de páginas (CMS-ROT-027). Opções: (a) zona do v8 sob `/v8/`, como as
  regras do v8 pedem hoje; (b) zona no caminho do portal, o que muda a regra do v8 de que zona
  só existe sob `/v8/`. Recomendação: (a). Decisão (2026-11-29): (a).
- D5. Menu e trilha das telas do v2018 depois da virada de escrita (CMS-ROT-028). As telas dos
  outros apps que ainda forem do v2018 montam o menu e a trilha a partir das classes do sigad,
  que estará congelado. Opções: (a) as tags de menu e de trilha do v2018 passam a ler a
  navegação do `cms`, por um adaptador; é um toque no legado, feito na F5; (b) o v2018 continua
  lendo o sigad congelado, e o menu dele deixa de acompanhar as mudanças. Recomendação: (a).
  Decisão (2026-11-29): (a).

- D6. Como o roteiro se relaciona com o Vue. Decisão (2026-11-29), em conversa com o
  responsável: a divisão por fase de CMS-ROT-015 está aceita; a ilha pública recebe os dados do
  Django e não chama a API, como padrão (CMS-ROT-016); e o v8 ganha uma barra acima da faixa da
  marca, parecida na aparência com a barra de acessibilidade do portal atual, com a
  implementação de cada botão livre para ser repensada (parte D26).

## Fora do escopo

- As regras de cada tela: a mini-spec da parte.
- O protocolo de conferência: `conferencia.md`.
- A migração das telas dos outros apps para o v8, que tem roteiro próprio.
- A trilha das telas do v2018 até a virada de escrita: continua como está (`trilhas.md`, D7).
- O destino dos endereços curtos, que ficam onde estão (`modelo.md`, D11).
- A lista de parlamentares por legislatura (`/parlamentar`), que era a parte D14: o responsável a
  adiou em 2026-11-30 e a retirou do escopo do `cms` em 2026-12-05. É tela do sistema
  legislativo e fica para a reformulação de `sapl/parlamentares`, com roteiro próprio; até lá,
  `/parlamentar` continua com o portal atual. A mini-spec `parlamentares.md` fica como
  referência dessa reformulação.
- O popup, que era a parte E5: o responsável decidiu em 2026-12-05 que ele não será migrado. O
  portal atual continua com o dele; a caixa de popups deixou de ser copiada
  (`capa-destaques.md`, CMS-CAP-015), e a mini-spec `popups.md` fica como referência do
  levantamento.
