# CMS: apelidos e erros

Status: implementado; aprovado pelo responsável em 2026-12-05
Última verificação: 2026-12-05 (commit `b2ac1deb0`)
Código principal: `cmj/cms/services/s_apelidos.py`, `cmj/cms/services/s_metadados.py`,
`cmj/cms/services/s_endereco_curto.py`, `cmj/v8/views.py` (`RespostaDeErro`, `ErrosDoPortal`),
`cmj/cms/conferencia/apelidos.py`
Testes: `cmj/cms/tests/test_apelidos_erros.py`
Quando ler: Antes de mexer nas páginas 404 e 403 do v8, em apelidos, redirecionamentos, metatags ou
endereço curto.

Esta é a mini-spec da parte D25 do `roteiro.md`. As oito dúvidas foram decididas pelo responsável em
2026-12-04, todas na recomendação: a parte é entregue em três fatias, D25a (erros), D25b
(apelidos e redirecionamentos) e D25c (metatags e endereço curto). Ela fecha o que as telas do `cms` deixaram de
fora:
- os endereços que não são o canônico de nada, que são os apelidos do portal anterior, o prefixo
  `portal` e os caminhos de redirecionamento;
- as páginas de erro 404 e 403 do v8, que hoje variam conforme quem atende;
- as metatags e o Open Graph das telas do `cms`;
- o endereço curto na página, que a D1 deixou para cá (`noticia.md`, D4).

As regras gerais estão em outras specs:
- os caminhos e os apelidos: `modelo.md`, CMS-MOD-020 a 026;
- o despacho: `despachante.md` e `roteiro.md`, CMS-ROT-003 a 005;
- a decisão de deixar os endereços curtos fora do `cms`: `modelo.md`, D11.

O comportamento de hoje vem do levantamento de legado dos caminhos (`sigad/caminhos.md`, no
branch `sigad-riscos`) e da leitura do código. Os números foram medidos em 2026-12-04 no banco de
desenvolvimento, com a sessão em somente leitura. As respostas foram pedidas como anônimo, com e
sem o cookie da troca de portal, por um cliente de teste em memória.

## O que os dados mostram

### Caminhos e apelidos

| Caminhos | Quantos | Observação |
| --- | --- | --- |
| Total | 104.164 | |
| Canônicos | 81.441 | 142 deles são caminhos de redirecionamento: 82 com destino no portal e 60 com destino externo |
| Não canônicos de página | 7.420 | Todos de notícia, todos do `old_path`, todos começando por `portal/` |
| Não canônicos de mídia | 15.303 | Os endereços de citação, que entregam a mesma mídia sem redirecionar (`midia.md`, CMS-MID-004) |
| Não canônicos de seção ou de álbum | 0 | |
| Apelido cujo alvo não tem canônico | 0 | |
| Com a marca de redirecionamento permanente | 0 | |

No sigad, 41.497 documentos têm `old_path`, 7.840 deles raízes. Desses:
- 7.421 começam por `/portal/`, e 7.420 viraram apelido de notícia no `cms`;
- os 34.076 restantes são partes, com endereços de imagem do site anterior, como
  `/fotografia/midia.do?action=midia_view&...`, que não viraram caminho.

### O endereço antigo, hoje

O "portal" do plano é uma regra do portal atual (`sigad/caminhos.md`, no branch `sigad-riscos`). Todo
endereço que começa por `portal` é redirecionado, de forma permanente, para o mesmo endereço sem a
palavra `portal`. A troca tira todas as ocorrências da palavra, e não só a primeira. A regra vem
antes da busca pelo `old_path`, e todos os `old_path` de página começam por `/portal/`. Por isso,
sem o cookie, o endereço anterior de uma notícia não chega nunca ao `old_path`:

| Pedido | Sem o cookie | Com o cookie |
| --- | --- | --- |
| `/portal/a-camara/.../noticias/abimael-pede-asfalto-...` | 301 para `/a-camara/.../noticias/abimael-pede-asfalto-...`, que responde 404 | 302, privado, para o canônico `/noticias/abimael-pede-asfalto-...` |
| `/portal/noticias`, que não é caminho do `cms` | 301 para `/noticias` | O mesmo: o despachante entrega ao portal atual |

Com o cookie, o apelido de página já funciona: o resolvedor acha qualquer caminho, canônico ou não,
e a tela da página redireciona para o endereço de exibição com um 302 privado. A tela de seção faz o
mesmo. O caminho de redirecionamento tem o tipo `redirecionamento`, que não está ligado: com o
cookie, o portal atual o atende, com o redirecionamento temporário da classe.

### Erros

| Situação, com o cookie | Quem responde | Resposta |
| --- | --- | --- |
| Página ou seção do `cms` que o usuário não lê | A tela do `cms` | 404 com `v8/erros/404.html`, layout `minimal`, cache privado, cerca de 1,4 KB |
| Endereço que o `cms` não conhece e o portal atual também não | O portal atual | 404 com o `404.html` do v2018, a moldura inteira do portal atual |
| Rota do v8 sem permissão | O `AcessoV8Mixin` | 403 com `v8/erros/403.html`, layout `minimal` |
| View do portal atual que nega acesso | O `handler403` de `cmj.urls`, que a troca de portal reaproveita (`docs/specs/v8/portal.md`, V8-PORTAL-009) | 403 com o texto puro "Forbidden"; 429 no limite de tentativas |

Assim, com o cookie, o corpo da resposta mostra se o endereço existe no `cms`. Quem não lê o
registro recebe a página de erro do v8, e quem pede um endereço que não existe recebe a do portal
atual. A `midia.md` deixou esse ponto para esta parte, nos Riscos de segurança.

Em desenvolvimento, com `DEBUG`, o Django mostra a página técnica de 404 no lugar do handler. A
diferença só aparece com `DEBUG` desligado.

### Metatags

O portal atual emite, no `base_meta_tags.html`:
- `link rel="canonical"` com o caminho e a consulta pedidos;
- `og:locale`, `og:site_name`, `og:url`, `og:type` (sempre `website`), `og:title` e
  `og:description`. A descrição é a da raiz do documento, sem marcação, com `|safe`;
- `og:image` com a imagem representativa na largura 768 e as dimensões dela;
- `twitter:card` (`summary_large_image`), `twitter:site`, `twitter:creator`, `twitter:title`,
  `twitter:description` e `twitter:image`;
- `fb:app_id` e `fb:admins`;
- no `base.html`, `meta name="description"`.

Sem objeto, a página recebe os valores fixos do portal e a imagem `logo_cmj_redesocial.jpg`. Não
emite `robots`.

O v8 emite, no `base_v8.html`, o título e um block `meta`. Quatro telas do `cms` preenchem esse
block com a `description`: página, notícia, vídeo e subsite. Nenhuma emite `canonical`, Open
Graph nem `robots`.

### Endereço curto

O sigad guarda 46.067 endereços curtos: 46.051 criados automaticamente e 16 com link absoluto.
Já têm endereço curto:
- 13.811 das 15.085 páginas canônicas do `cms`, entre elas 10.722 das 11.841 notícias;
- 225 das 270 seções.

A página de documento e a capa de subsite do portal atual mostram `ShortLink:` com o endereço
curto. Se o documento ainda não tem um, a leitura da página o cria, como o levantamento dos caminhos registra. O código de
barras está num comentário do template e não aparece. O endereço curto e o código de barras
continuam com o portal atual: todo endereço que começa por `j` vai a ele (CMS-ROT-003). Nenhum
caminho do `cms` começa por `j`.

## Escopo

- Apps que recebem o código:
  - `cmj.cms`: a decisão de redirecionamento, os metadados das telas e a leitura do endereço
    curto, em serviços; as telas, em `views/`;
  - `cmj.v8`: as páginas de erro e os handlers 404 e 403 das rotas da troca de portal.
- Pontos de entrada planejados:
  - os endereços de conteúdo, pelo despachante: apelidos, prefixo `portal` e caminhos de
    redirecionamento;
  - os handlers 404 e 403 de `cmj/v8/urls_raiz.py`, só com o cookie;
  - a camada `apelidos` do `cms_conferir`.
- Legado tocado:
  - `cmj/v8/urls_raiz.py` (os dois handlers);
  - `cmj/v8/views.py` (as respostas de erro do `AcessoV8Mixin` passam a ser as mesmas dos
    handlers);
  - `_templates/v8/v8/erros/` (layout e conteúdo das duas páginas);
  - os templates das telas do `cms`, no block `meta`;
  - com a D6 em (a), uma imagem padrão nos assets do v8, o que pede rebuild.

  O sigad é só lido, inclusive o encurtador.
- Ligado no despachante: o tipo `redirecionamento`, se a D3 for (a).
- Fica para depois:
  - os sufixos antigos de mídia (`.768.jpg`, `.midia`, `.page`), que dependem da mídia ligada
    (D23);
  - a página 500;
  - o compartilhamento e a cópia de link (F7);
  - a criação de endereço curto pelo `cms`, só na virada de escrita (F6).

## Regras

### Apelidos e redirecionamentos

- CMS-APE-001 [implementado] O caminho não canônico de uma página ou de uma seção, o apelido, leva ao
  endereço canônico do alvo com redirecionamento permanente (301), quando o usuário lê o alvo
  (D1). Quem não lê o alvo recebe a resposta de endereço inexistente (CMS-APE-010), igual à de um
  endereço que não existe. O caminho de mídia continua entregando a mídia sem redirecionar
  (`midia.md`, CMS-MID-004). Evidência: `cmj/cms/services/s_apelidos.py::DestinoDoCaminho.da_pagina`, `cmj/cms/views/v_pagina.py::PaginaDoCmsView.get`, `cmj/cms/views/v_listagem.py::SecaoDoCmsView.get`.
- CMS-APE-002 [implementado] A decisão de redirecionar, o destino e o código de status ficam numa peça
  só, no serviço. As telas de página, de seção e de notícia sob a página do parlamentar a
  consultam, e deixam de decidir cada uma a sua. Evidência:
  `cmj/cms/services/s_apelidos.py::DestinoDoCaminho`,
  `cmj/cms/views/v_parlamentar.py::NoticiaSobParlamentarView.get`.
- CMS-APE-003 [implementado] O endereço que começa pelo segmento `portal/` e não é caminho do `cms` é
  procurado sem esse primeiro segmento. Se o resto leva a um alvo de tipo ligado, a resposta é um
  301 para o endereço canônico desse alvo. Se não leva, o pedido segue para o portal atual, como
  hoje. Só o primeiro segmento sai: a palavra `portal` no meio do endereço fica (D2).
  Evidência: `cmj/cms/services/s_apelidos.py::PrefixoDoPortalAnterior`,
  `cmj/cms/services/s_caminhos.py::ResolvedorDeCaminhos.resolver`,
  `cmj/cms/views/v_ligados.py::DespachoDoCms.tipos`.
- CMS-APE-004 [implementado] O caminho de redirecionamento, deixado pela classe de redirecionamento
  por endereço (`navegacao.md`, CMS-NAV-013), passa a ser atendido pelo `cms`. Ele leva ao destino
  guardado: permanente (301) quando o caminho tem a marca de permanente, e temporário (302) nos
  demais casos, como hoje (D3). Evidência: `cmj/cms/services/s_apelidos.py::DestinoDoCaminho.do_caminho_de_redirecionamento`, `cmj/cms/views/v_redirecionamento.py::RedirecionamentoDoCmsView`, `cmj/cms/views/v_ligados.py::DespachoDoCms`.
- CMS-APE-005 [implementado] O endereço que o `cms` não conhece continua indo ao portal atual
  (CMS-ROT-003). A D25 não apaga nenhuma resposta que o portal atual dá hoje.
  Evidência: `cmj/cms/services/s_caminhos.py::ResolvedorDeCaminhos.resolver`.

### Páginas de erro

- CMS-APE-010 [implementado] Com o cookie da troca de portal, toda resposta 404 a uma navegação é a
  página "Página não encontrada" do v8. Isso vale quando quem a pede é:
  - a tela do `cms`;
  - uma view do portal atual;
  - a resolução de rotas.

  Para o mesmo usuário, a página e os cabeçalhos são iguais quando o registro existe e ele não o
  lê, e quando o endereço não existe (D4). Evidência: `cmj/v8/views.py::PaginaNaoEncontrada`,
  `cmj/v8/urls_raiz.py::_erros`, `cmj/v8/views.py::AcessoV8Mixin.responder_nao_encontrado`.
- CMS-APE-011 [implementado] Com o cookie, toda resposta 403 a uma navegação é a página "Acesso
  negado" do v8. Exceção: o limite de tentativas continua respondendo 429, com o mesmo texto e o
  mesmo `Retry-After` de hoje (muda V8-PORTAL-009). Evidência: `cmj/v8/views.py::AcessoNegado`,
  `cmj/v8/views.py::ErrosDoPortal`, `cmj/v8/urls_raiz.py::handler404`.
- CMS-APE-012 [implementado] As duas páginas usam o layout `app_topbar`, com o cabeçalho, o menu, o
  painel de Acesso à Informação e o rodapé, para que a pessoa siga navegando. A trilha tem só o
  Início. O conteúdo traz:
  - um título de primeiro nível;
  - uma frase;
  - os links para o Início, para o mapa do site e para a pesquisa.

  Muda V8-TPL-053 (D5). Evidência: `_templates/v8/v8/erros/404.html:1`, `_templates/v8/v8/partials/erros/caminhos.html:2`, `cmj/v8/views.py::RespostaDeErro`.
- CMS-APE-013 [implementado] O conteúdo das páginas de erro não reproduz nada do pedido: nem o
  caminho, nem a consulta, nem a mensagem da exceção. Só os links de entrar e de voltar ao portal
  antigo, do cabeçalho comum a todas as páginas, levam de volta ao endereço pedido, escapado, como
  em qualquer página: quem entra cai no endereço que pediu, e o link não muda entre o registro
  que existe e o que não existe. Decisão de 2026-12-04, na implementação. Evidência: `_templates/v8/v8/erros/404.html:5`.
- CMS-APE-014 [implementado] O pedido do cliente HTTP do frontend recebe o corpo JSON de erro do v8
  (`docs/specs/v8/http.md`), como o `AcessoV8Mixin` já responde. Evidência:
  `cmj/v8/views.py::RespostaDeErro`.
- CMS-APE-015 [implementado] Se montar a página de erro falhar, a resposta é um texto simples com o
  mesmo código de status, e o erro fica só com o nome da classe no registro. A página de erro
  nunca vira um 500. Evidência: `cmj/v8/views.py::RespostaDeErro.responder`.
- CMS-APE-016 [implementado] Sem o cookie, nada muda: o portal atual responde os erros dele.
  Evidência: `cmj/v8/urls_raiz.py::_erros`.

### Metadados das telas

- CMS-APE-020 [implementado] Toda tela do `cms` emite, além do título:
  - `meta name="description"`;
  - `link rel="canonical"`;
  - `og:site_name`, `og:locale`, `og:type`, `og:title`, `og:description` e `og:url`;
  - `twitter:card`, com o mesmo título e a mesma descrição;
  - `og:image` e `twitter:image`, quando há imagem.

  O tipo é `article` na notícia, no vídeo e no áudio, e `website` nas demais telas.
  Evidência: `_templates/v8/v8/partials/cms/metadados.html:4`.
- CMS-APE-021 [implementado] De onde vem cada valor:
  - o título é o da tela;
  - a descrição é o resumo da página, ou a descrição da seção, em texto puro, cortada no
    tamanho do resumo;
  - a imagem é a mesma que representa a página na lista (`noticia.md`, `PrimeiraImagem`), na
    largura 1024, da lista fechada de miniaturas;
  - sem imagem própria, vale a imagem padrão do portal (D6).

  Evidência: `cmj/cms/services/s_metadados.py::MontadorDeMetadados.__init__`,
  `cmj/cms/services/s_metadados.py::MontadorDeMetadados.da_pagina`.
- CMS-APE-022 [implementado] O endereço canônico e o `og:url` são o endereço base do portal seguido do
  caminho canônico do alvo, sem consulta. A exceção é a página da lista com número maior que 1, que
  leva o parâmetro `page`. A busca da Transparência e qualquer outro parâmetro ficam fora do
  canônico. Evidência: `cmj/cms/services/s_metadados.py::EnderecoBase`,
  `cmj/cms/services/s_metadados.py::MontadorDeMetadados.da_pagina`.
- CMS-APE-023 [implementado] A tela cujo registro não é público emite `meta name="robots"` com
  `noindex, nofollow` e o cabeçalho `X-Robots-Tag` igual, e não emite Open Graph nem imagem.
  Evidência: `cmj/cms/services/s_metadados.py::MetadadosDaTela`, `cmj/cms/views/v_redirecionamento.py::CabecalhoDeRobots`, `_templates/v8/v8/partials/cms/metadados.html:19`.
- CMS-APE-024 [implementado] Os metadados são montados por uma peça só, no serviço. A tela recebe
  apenas o valor pronto e o entrega a um parcial único, no block `meta`. Os valores fixos do
  portal, como o nome do site e a conta da rede social, ficam num registro só.
  Evidência: `cmj/cms/services/s_metadados.py::ValoresDoPortal`,
  `cmj/cms/services/s_metadados.py::MetadadosDaTela`,
  `_templates/v8/v8/partials/cms/metadados.html:4`.

### Endereço curto

- CMS-APE-030 [implementado] A página e a capa de subsite mostram o endereço curto que já existe para
  o endereço canônico delas, como link, no fim do conteúdo, como hoje. A página sem endereço curto
  não mostra nada (D7). Evidência: `_templates/v8/v8/partials/cms/endereco_curto.html:2`, `cmj/cms/views/v_pagina.py::PaginaDoCmsView.get`, `cmj/cms/views/v_listagem.py::SecaoDoCmsView.get`.
- CMS-APE-031 [implementado] O `cms` só lê o encurtador do portal atual, por uma peça trocável. Ele não
  cria endereço curto, nem na leitura nem em momento nenhum (`modelo.md`, D11; `noticia.md`, D4).
  Sem a peça, ou na falha dela, a página sai sem o endereço curto e sem erro.
  Evidência: `cmj/cms/services/s_endereco_curto.py::EnderecoCurtoDoPortal`,
  `cmj/cms/services/s_endereco_curto.py::EnderecoCurtoDoPortal.de`.
- CMS-APE-032 [implementado] O código de barras não aparece, como hoje. O endereço curto e o código de
  barras continuam atendidos pelo portal atual. Evidência: `_templates/v8/v8/partials/cms/endereco_curto.html:2`.

### Conferência

- CMS-APE-040 [implementado] O command `cms_conferir` ganha a camada `apelidos`. Para o anônimo, ela
  confere:
  - numa amostra de apelidos de página, que cada um leva ao canônico do alvo com 301;
  - em todos os caminhos de redirecionamento, que o v8 leva ao mesmo destino do portal atual,
    com o mesmo código.

  Evidência: `cmj/cms/conferencia/apelidos.py::ConferidorDeApelidos._apelidos`,
  `cmj/cms/conferencia/apelidos.py::ConferidorDeApelidos._redirecionamentos`.
- CMS-APE-041 [implementado] A camada confere, numa amostra de páginas restritas e de endereços que não
  existem, que o v8 responde 404 com o mesmo título e o mesmo layout nos dois casos.
  Evidência: `cmj/cms/conferencia/apelidos.py::ConferidorDeApelidos._erros`.
- CMS-APE-042 [implementado] As diferenças esperadas desta spec ficam declaradas na lista da
  conferência (`conferencia.md`, CMS-CNF-013). Evidência:
  `cmj/cms/conferencia/apelidos.py::ConferidorDeApelidos._sob_o_parlamentar`,
  `cmj/cms/conferencia/conferencia.py::Conferencia.executar`.

## Requisitos de segurança

Modelagem feita em 2026-12-04, pelos sete itens da varredura de `docs/specs/README.md`, sobre:
os redirecionamentos, os dois handlers de erro, os metadados, a leitura do encurtador e a camada
de conferência.

- CMS-APE-050 [implementado] O redirecionamento só leva a um caminho registrado no `cms` ou ao destino
  guardado de um caminho de redirecionamento, conferido na cópia: caminho relativo do portal ou
  endereço `http` ou `https` (`navegacao.md`, CMS-NAV-073). Nenhum valor da requisição entra no
  `Location`. O endereço sem o segmento `portal/` só serve para procurar um caminho, e nunca vira
  destino. Itens da varredura: 3 e 4. Evidência:
  `cmj/cms/services/s_apelidos.py::DestinoDoCaminho.do_caminho_de_redirecionamento`,
  `cmj/cms/services/s_apelidos.py::PrefixoDoPortalAnterior`.
- CMS-APE-051 [implementado] O registro que o usuário não lê não se distingue do que não existe: nem
  pelo código, nem pelo corpo, nem pelos cabeçalhos, nem pela existência de um redirecionamento.
  Item da varredura: 1. Evidência: `cmj/v8/views.py::PaginaNaoEncontrada`,
  `cmj/v8/views.py::RespostaDeErro`.
- CMS-APE-052 [implementado] O redirecionamento para um alvo que não é público, e as páginas de erro,
  levam cache privado. O 301 de um apelido de alvo público pode ser guardado por cache
  compartilhado, porque não revela nada que a página canônica não revele.
  Item da varredura: 5. Evidência:
  `cmj/cms/views/v_redirecionamento.py::RespostaDeRedirecionamento.de`,
  `cmj/cms/services/s_apelidos.py::LeituraPublica`.
- CMS-APE-053 [implementado] Os metadados saem com o escape do template, sem `|safe`, e a descrição
  passa pela política de HTML do `cms` como texto puro. O endereço base vem da configuração, lida
  num lugar só, e nunca do cabeçalho `Host` da requisição. Itens da varredura: 4 e 6.
  Evidência: `_templates/v8/v8/partials/cms/metadados.html:4`, `cmj/cms/services/s_metadados.py:43`.
- CMS-APE-054 [implementado] A leitura de uma página não grava nada: nem endereço curto, nem registro
  de acesso. O endereço curto só aparece para quem lê a página. Itens da varredura: 1 e 7.
  Evidência: `cmj/cms/services/s_endereco_curto.py::EnderecoCurtoDoPortal.de`.
- CMS-APE-055 [implementado] As páginas de erro custam um número fixo de consultas, as do shell, e
  não fazem nenhuma consulta que dependa do caminho pedido. A tela com metadados e endereço curto
  continua com um número fixo de consultas. Item da varredura: 7. Evidência:
  `cmj/v8/views.py::RespostaDeErro`,
  `cmj/cms/services/s_metadados.py::MontadorDeMetadados.__init__`.
- CMS-APE-056 [implementado] A parte não cria rota na API. Item da varredura: 2. Evidência: `cmj/api/views_cms.py:11`.

## Desenho

| Peça | Onde | Padrão | Papel |
| --- | --- | --- | --- |
| `DestinoDoCaminho` | serviços do `cms` | Strategy | Decide, de um caminho e do usuário: exibir, redirecionar (destino, código e cache) ou responder inexistente. As telas de página, de seção e de notícia sob o parlamentar o consultam |
| `PrefixoDoPortalAnterior` | serviços do `cms` | Specification | Diz se o endereço começa pelo segmento `portal/` e devolve o resto, para o resolvedor procurar |
| `ResolvedorDeCaminhos` | serviços do `cms` | | Ganha o tipo do endereço com prefixo `portal` |
| `RedirecionamentoDoCmsView` | views do `cms` | | Atende os tipos `redirecionamento` e o do prefixo `portal`, pelo `DestinoDoCaminho` |
| `RespostaDeErro` | `cmj.v8` | Template Method | Monta a página de erro, ou o JSON para o cliente, ou o texto simples na falha. O `AcessoV8Mixin` e os handlers a usam |
| `ErroDoPortalView` | `cmj.v8` | | Os handlers 404 e 403 de `urls_raiz`, com o 429 do limite de tentativas preservado |
| `EnderecoBase` | serviços do `cms` | Value Object | O endereço base do portal, lido da configuração por um `from_settings()` |
| `MetadadosDaTela` | serviços do `cms` | Value Object | Título, descrição, canônico, tipo, imagem e robots, prontos |
| `MontadorDeMetadados` | serviços do `cms` | Builder | Monta os metadados de cada tela a partir do que a tela já montou, sem consulta a mais |
| `ValoresDoPortal` | serviços do `cms` | Registry | Nome do site, idioma, conta da rede social e imagem padrão |
| `EnderecoCurtoDoPortal` | serviços do `cms` | Adapter | Lê, sem criar, o endereço curto de um endereço canônico no encurtador do portal atual |
| `SemEnderecoCurto` | serviços do `cms` | Null Object | Usado na falha e nos testes |
| Parcial `v8/partials/cms/metadados.html` | templates | | Escreve os metadados no block `meta` |
| `ConferidorDeApelidos` | conferência | Strategy | Camada `apelidos` do `cms_conferir` |

As páginas de erro continuam em `_templates/v8/v8/erros/` e passam a estender `app_topbar`.
Nenhum arquivo `404.html` ou `403.html` vai para a raiz de `_templates/v8`, que encobriria o do
portal atual (`.claude/rules/frontend.md`, "Armadilhas do legado").

## Diferenças esperadas na conferência

- O endereço anterior de notícia leva ao canônico no v8, com 301. Hoje, sem o cookie, ele vai
  para outro endereço, que responde 404 (CMS-APE-001 e 003).
- O endereço que começa por `portal/` e cujo resto é caminho do `cms` vai direto ao canônico.
  Hoje o portal atual tira todas as ocorrências da palavra e redireciona para o que sobrar
  (CMS-APE-003).
- A página de erro, com o cookie, é a do v8 também para o endereço que não existe; hoje é a do
  portal atual (CMS-APE-010).
- O 403 de uma view do portal atual, com o cookie, é uma página, e não o texto "Forbidden"
  (CMS-APE-011).
- O canônico não leva a consulta do pedido, a imagem do Open Graph sai na largura 1024, e não 768,
  e não há `fb:app_id` nem `fb:admins` (CMS-APE-020 a 022).
- A página sem endereço curto não o ganha na leitura (CMS-APE-031).
- A página de capa e o apelido levam ao canônico com 301, e o portal atual, com 302
  (CMS-APE-001): a camada de conteúdo aceita a troca e continua conferindo o destino.
- Dois caminhos de redirecionamento sob a página de um parlamentar
  (`parlamentar/patrick/inicio` e `parlamentar/patrick/materias-do-parlamentar`): a rota de
  parlamentar do portal atual mostra a página do parlamentar, e o `cms` leva ao destino da
  classe (CMS-APE-004). Decisão de 2026-12-05, na implementação.
- Em desenvolvimento, com `DEBUG`, o endereço que não existe mostra a página técnica do Django,
  e não a do v8: a conferência os conta à parte.

Decisões tomadas na implementação, em 2026-12-05, sem o responsável, pela opção que seria a
recomendada:
- O endereço com outras maiúsculas continua valendo como o próprio canônico, sem
  redirecionamento, como antes da D25; o canônico das metatags resolve a duplicidade.
- O 404 e o 403 dentro de `/v8/` também passam ao layout `app_topbar` (muda V8-ARQ-012), e a
  trilha da página de erro é fixa, só com o Início, para não depender do endereço pedido.
- Os links de entrar e de voltar ao portal antigo, do cabeçalho comum, continuam levando ao
  endereço pedido (CMS-APE-013).
- A página do parlamentar, que usa a moldura do subsite, não mostra o endereço curto; a capa de
  subsite mostra.
- O álbum do acervo, tela interna, sai com `noindex`.
- O leitor do encurtador acha o model pelo registro de apps, porque o `cms` não importa o sigad
  fora do migrador e da conferência (CMS-ROT-012).


## Riscos de segurança

Nenhum: a parte só lê o legado (2026-12-04).

## Dúvidas

- D1. Código do redirecionamento do apelido (CMS-APE-001). Hoje o `cms` responde 302 privado, e
  o portal atual, 302 no `old_path` e 301 no prefixo `portal`. Opções:
  - (a) 301, com cache privado quando o alvo não é público;
  - (b) 302, como hoje no `cms`;
  - (c) 301 para todos, sempre com cache privado.

  Recomendação: (a). O apelido não volta a ser o endereço de nada, e o 301 diz isso a quem
  indexa. Decisão (2026-12-04): (a).
- D2. O prefixo `portal` (CMS-APE-003). **Consequência prática:** muda o destino de endereços que
  hoje o portal atual redireciona. Opções:
  - (a) o `cms` tira só o primeiro segmento e leva ao canônico; quando o resto não é caminho do
    `cms`, o portal atual segue com a regra dele;
  - (b) o `cms` não trata o prefixo; só os 7.420 apelidos, que já são caminhos, funcionam;
  - (c) o `cms` reproduz a regra de hoje, tirando todas as ocorrências.

  Recomendação: (a). A regra de hoje estraga endereços que têm a palavra no meio. Decisão (2026-12-04): (a).
- D3. Os 142 caminhos de redirecionamento (CMS-APE-004). Opções:
  - (a) o tipo `redirecionamento` é ligado nesta parte, com o código que a marca de permanente
    pede: hoje, todos 302, como no portal atual;
  - (b) continuam com o portal atual até a virada de escrita.

  Recomendação: (a). O destino já foi conferido na cópia, e a navegação já leva a ele direto. Decisão (2026-12-04): (a).
- D4. Erro igual para o registro que não é lido e para o endereço que não existe (CMS-APE-010).
  **Consequência prática:** com o cookie, todo 404 do portal atual passa a ser a página do v8.
  Opções:
  - (a) handler 404 nas rotas da troca de portal, com a página do v8 para todos;
  - (b) a tela do `cms` passa a devolver a página 404 do portal atual;
  - (c) fica como está até a virada de leitura.

  Recomendação: (a). Fecha o oráculo que a `midia.md` registrou, e a página fica com a cara do
  v8. Decisão (2026-12-04): (a).
- D5. Layout das páginas de erro (CMS-APE-012). Opções:
  - (a) `app_topbar`, com o menu, o painel e o rodapé;
  - (b) `minimal`, como hoje.

  Recomendação: (a). Quem chega a um 404 precisa de caminho para seguir, e o portal atual também
  mostra a moldura inteira. Muda V8-TPL-053. Decisão (2026-12-04): (a).
- D6. Imagem padrão do Open Graph (CMS-APE-021). Opções:
  - (a) a imagem de rede social do portal atual, copiada para os assets do v8 e servida pelo
    endereço público, o que pede rebuild;
  - (b) nenhuma: a tela sem imagem própria não emite `og:image`;
  - (c) o brasão da casa, que o v8 já lê do cadastro.

  Recomendação: (a). Decisão (2026-12-04): (a).
- D7. Endereço curto na página (CMS-APE-030 e 031). Opções:
  - (a) mostra o que já existe, lido do encurtador sem criar, e a página sem endereço curto não
    mostra nada (são 1.274 das 15.085);
  - (b) não mostra até a virada de escrita, quando o `cms` passa a criá-lo ao gravar;
  - (c) o migrador cria o que falta, o que contraria a D11 de `modelo.md`.

  Recomendação: (a). Decisão (2026-12-04): (a).
- D8. Recorte da parte. Opções:
  - (a) três fatias, cada uma com aprovação e commit: D25a, os erros (CMS-APE-010 a 016),
    primeiro, porque fecha o oráculo; D25b, os apelidos e redirecionamentos (CMS-APE-001 a 005);
    D25c, os metadados e o endereço curto (CMS-APE-020 a 032). A conferência entra em cada uma;
  - (b) uma entrega só.

  Recomendação: (a). São três frentes sem dependência entre si, e a primeira mexe nas rotas da
  troca de portal, no v8 inteiro. Decisão (2026-12-04): (a).

## Fora do escopo

- Os sufixos antigos de mídia (`.768.jpg`, `.midia`, `.page`) e os 34.076 endereços de imagem do
  site anterior, que esperam a mídia ligada (D23).
- A página 500 e a página de falha de CSRF.
- O compartilhamento, a cópia de link e o aviso da LGPD (F7).
- A criação de endereço curto e o registro de acessos (F6 e `modelo.md`, D11).
- O mapa do site para buscadores (`sitemap.xml`) e o `robots.txt`.
