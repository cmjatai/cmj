# CMS: popups

Status: fora do escopo do `cms` desde 2026-12-05, por decisão do responsável: o popup não será
migrado, e esta parte (E5) não é implementada. As regras abaixo ficam como referência do
levantamento e das decisões tomadas antes da retirada
Última verificação: 2026-12-05 (commit `18915f082`)
Código principal: a criar
Testes: a criar
Quando ler: Antes de retomar o popup, que não será migrado; esta spec guarda o levantamento como
referência.

Esta é a mini-spec da parte E5 do `roteiro.md`. No portal atual, a redação põe documentos da
classe `popup` numa caixa de publicação, e eles aparecem numa janela por cima de toda página do
portal, até o visitante fechá-la. A E1 já copia essa caixa como o destaque `popup_destaque`
(`capa-destaques.md`, CMS-CAP-010 e D7), e os documentos da classe `popup` já são páginas
da seção `popup` do `cms`. Esta parte faz a leitura e a exibição: o destaque vira o bloco
"Avisos", o primeiro da capa do `cms`, sem janela, sem script e sem cookie. Para quem tem a troca
de portal ligada, a janela de hoje sai também das telas que continuam no portal atual (D8). Não
há cópia nova, model novo nem migration.

As regras da moldura da capa e dos blocos de destaque estão em `capa-destaques.md`, que esta
parte altera na posição do primeiro bloco (CMS-POP-010); as da leitura das páginas, em
`servicos.md`. Os números vêm de medição feita em 2026-12-05 no banco de desenvolvimento, com a
sessão em somente leitura, e o comportamento de hoje, da leitura do código do portal atual.

## Como é hoje

O popup não é da capa. A base do portal atual o inclui em toda página que a estende, antes do
cabeçalho (`_templates/v2018/base.html:29`), para qualquer visitante, com ou sem conta,
inclusive nas telas de operador. Com a troca de portal ligada, as telas que não são do `cms`
continuam com a view e o template do portal atual (`docs/specs/v8/portal.md`, V8-PORTAL-002), e
o `popups.html` não confere a troca: a janela aparece nelas do mesmo jeito.

O que entra é decidido pelo filtro `caixa_publicacao_popup`
(`cmj/sigad/templatetags/sigad_filters.py::caixa_publicacao_popup`):

- com o cookie `popup_closed`, ou com o parâmetro `popup` no endereço, não mostra nada
  (linha 109);
- acha a caixa de chave `popup_destaque` da classe de endereço `popup` (linha 118) e lista os
  documentos dela na ordem em que as relações com a caixa foram criadas (linha 129), deixando
  de fora os que estão nos cookies `popup_viewed_<n>` (linhas 112 a 115). O formulário da caixa
  apaga as relações e as recria a cada gravação, na ordem da data de publicação dos documentos,
  da mais antiga para a mais nova (`cmj/sigad/forms.py:401` e 453,
  `cmj/sigad/models.py::Documento.Meta`). A ordem da caixa, que a tela de detalhe ajusta
  (`cmj/sigad/views.py::CaixaPublicacaoCrud.DetailView.get`), não conta: logo depois da gravação,
  ela vai do documento de número mais alto para o mais baixo
  (`cmj/sigad/models.py::CaixaPublicacaoRelationship.Meta`), quase a inversa da do popup;
- de cada documento busca a primeira imagem, numa consulta por documento (linha 144);
- não confere visibilidade, data de início, data de fim nem a marca de listagem: um aviso com
  início marcado para depois aparece na hora. Qualquer erro vira "nada a mostrar" (linha 155),
  inclusive a caixa que não existe, porque o filtro lê a classe dela antes de conferir se ela
  existe (linha 122).

O desenho está em `_templates/v2018/popups.html`, e o comportamento, num script do v2018
(`_frontend/v2018/src/__globals/js/modules/Popup.js`):

- a janela cobre a tela inteira, com fundo escuro, e nasce escondida pelo CSS
  (`_frontend/v2018/src/__globals/2018/scss/layouts/__layout_popup.scss:1`); o script a mostra
  meio segundo depois de a página carregar (`Popup.js`, linha 3). Sem JavaScript, o popup não
  aparece;
- os documentos passam num carrossel do Bootstrap 4 que troca sozinho a cada 3 segundos
  (`popups.html`, linha 8). Ele só para com o ponteiro do mouse em cima e, por alguns segundos,
  depois de um toque; não há controle para pausar, nem pelo teclado;
- de cada documento aparece só a imagem original, sem miniatura, numa área de até 80% da
  largura e da altura da tela (`__layout_popup.scss`, linhas 17 e 18), com o título como texto
  alternativo; título e descrição não aparecem como texto (`popups.html`, linhas 25 e 26);
- o aviso é um `div`, e não um link: não recebe foco, e o teclado não o segue (`popups.html`,
  linha 25). O clique leva, meio segundo depois, ao endereço de destino que a redação guarda no
  texto do documento, com `?popup=1` acrescentado, inclusive nos sites de fora (`Popup.js`,
  linhas 9 e 15). Nos 3 avisos sem destino, leva a um endereço que não existe. O clique grava
  dois cookies: um esconde todos os popups por 10 minutos, e o outro esconde aquele aviso por
  26,4 horas (`Popup.js`, linhas 11 e 12);
- o fechar é um ícone num elemento sem nome e que não recebe foco: o teclado não o alcança
  (`popups.html`, linha 9). O clique nele grava o cookie que esconde os popups por 26,4 horas
  (`Popup.js`, linha 20). Não há tecla Esc, o foco não entra na janela, e ela não se anuncia
  como diálogo;
- o cookie de aviso visto guarda o número da relação com a caixa (`popups.html`, linha 25;
  filtro, linha 147). Como o formulário recria as relações a cada gravação, qualquer edição da
  caixa faz os avisos já vistos voltarem para todos;
- quem pode alterar documentos vê o link para editar a caixa (`popups.html`, linha 15).

Com a caixa vazia, o filtro faz 2 consultas em toda página do portal; com o cookie de fechado,
nenhuma; com avisos, 3 e mais uma por aviso (filtro, linhas 118, 133, 136 e 144).

## O que os dados mostram

| Medida | Quantidade |
| --- | --- |
| Caixa `popup_destaque` | 1, da classe `popup`, vazia |
| Destaque `popup_destaque` no `cms` | copiado na E1, sem item |
| Documentos da classe `popup` | 24, todos públicos e sem fim de publicação: 15 notícias, 5 delas sem a marca de listagem, e 9 páginas |
| Publicados por ano | 2 em 2020, 7 em 2021, 3 em 2022, 8 em 2023, 1 em 2024, 2 em 2025 e 1 em 2026, em maio |
| Com início depois de hoje | nenhum |
| Maior grupo publicado no mesmo dia | 7, em 2023-09-28, do mesmo evento |
| Com imagem | 24; em 23, a imagem é todo o conteúdo, além do destino |
| Com endereço de destino no texto | 21: 13 do próprio portal e 8 de fora |
| Sem destino | 3 |
| Com descrição | 15 |
| Imagens com descrição, que dariam texto alternativo | 6 de 25 |

Os 24 documentos já são páginas da seção `popup` do `cms`, pública e de apresentação em lista,
todas com endereço e com bloco de imagem. O endereço de destino virou um bloco de texto com o
link, em geral antes da imagem: 22 dos 23 blocos de texto dessas páginas têm um link só, e o
texto dele é o próprio endereço, com até 102 caracteres. Três páginas têm só a imagem.

A caixa não tem histórico: a auditoria do banco de desenvolvimento só guarda os últimos dias, e
nenhum registro da caixa. As datas dos documentos da classe dão a ideia do uso: 24 avisos em seis
anos, às vezes vários ao mesmo tempo.

O bloco do `cms`, medido com as páginas da seção `popup` no lugar dos itens, faz 1 consulta com o
destaque vazio e 3 com 1, 7 ou 12 avisos, todos com imagem. Pela leitura do código, a marca da D7
e a largura da D9 não acrescentam consulta: a marca usa campos que vêm com a página, e a largura
só muda o fim do endereço da imagem.

## Escopo

- App que recebe o código: `cmj.cms`. O bloco fica no serviço da capa; o desenho, num parcial da
  pasta da capa, em `_templates/v8/v8/partials/cms/capa/`; a leitura do popup do portal atual,
  no pacote da conferência.
- Pontos de entrada: nenhum novo. O bloco aparece na raiz do portal com a troca de portal
  ligada, pela tela da capa da E1.
- Legado tocado: `_frontend/v8/src/css/temas/oficial/elementos.css` (a faixa dos avisos, a
  imagem sem recorte e a marca), que pede rebuild do v8; `_templates/v2018/popups.html` (uma
  condição: com a troca de portal ligada, a janela não é montada, D8). O filtro e o script do
  v2018 não mudam, e o sigad é só lido, pela conferência.
- Specs e código da E1 tocados: `capa-destaques.md` (CMS-CAP-031 e 034, pela posição dos
  avisos), o teste da ordem do registro em `cmj/cms/tests/test_capa.py` e as docstrings de
  `s_capa.py` que repetem essa ordem; o `CartaoDeDestaque` e o `BlocoDeDestaque` da E1 ganham a
  marca, vazia nos blocos da E1 (D7).
- O migrador não muda, e não há migration: a caixa já é copiada (CMS-CAP-010).
- Fica para depois: a edição dos avisos pela redação (F3); o cache da capa (F2); a janela que
  abre sozinha, se o responsável a pedir (D2).

## Regras

### Leitura

- CMS-POP-001 [acordado] O bloco lê o destaque `popup_destaque` pelos itens do destaque da E1
  (`capa-destaques.md`, CMS-CAP-020 e 021): as páginas que o usuário lê e que têm endereço, na
  ordem do destaque, que é a da caixa, até 12 (D4). Evidência: a criar.
- CMS-POP-002 [acordado] Sem destaque, sem item ou sem item que o usuário leia, o bloco não
  aparece, nem como espaço vazio (CMS-CAP-034). É o caso de hoje. Evidência: a criar.
- CMS-POP-003 [acordado] O aviso entra na capa só a partir da data de início da página e sai
  dela quando a página deixa de ser pública ou chega ao fim da publicação (`servicos.md`,
  CMS-SRV-010 e 011). A redação pode programar a entrada e a saída do aviso pelas datas da
  página, sem mexer na caixa. Quem ainda lê a página, porque pode editá-la (CMS-SRV-013) ou
  porque lê conteúdo restrito, continua a ver o aviso no bloco, com a marca da CMS-POP-016.
  Evidência: a criar.
- CMS-POP-004 [acordado] Se o aviso aparece depende só do destaque e da leitura do usuário:
  nenhum cookie, parâmetro ou cabeçalho da requisição conta, e o aviso aparece a cada visita à
  capa enquanto estiver no destaque (D2). Evidência: a criar.

### Bloco na capa

- CMS-POP-010 [acordado] O bloco "Avisos" é registrado entre os blocos da capa como o primeiro,
  antes dos destaques principais (D1 e D2), com título de segundo nível visível (D6). Altera
  duas regras de `capa-destaques.md`: a CMS-CAP-031 passa a dizer que o primeiro bloco depois
  dos avisos é o dos destaques principais, e a lista da CMS-CAP-034 passa a começar pelos
  avisos, quando houver. O teste da ordem do registro
  (`test_blocos_na_ordem_da_capa_com_titulos_e_sem_bloco_vazio`) e as docstrings de `s_capa.py`
  que repetem essa ordem mudam junto. Evidência: a criar.
- CMS-POP-011 [acordado] O bloco é parte do conteúdo da capa, como os outros: não abre sozinho,
  não cobre a página, não prende nem move o foco, não troca de aviso sozinho e não precisa ser
  fechado. Sai pronto do Django, sem script e sem ilha, e mostra o mesmo com e sem JavaScript
  (D2; `roteiro.md`, CMS-ROT-014 a 017). Evidência: a criar.
- CMS-POP-012 [acordado] Cada aviso é um cartão com a primeira imagem da página, o título, com
  título de terceiro nível e link para o endereço canônico da página do aviso (D3), a descrição
  sem marcação e, quando houver, a marca da CMS-POP-016. Não mostra data, crédito nem
  parlamentares. Evidência: a criar.
- CMS-POP-013 [acordado] A imagem aparece inteira, sem recorte, na miniatura de 1.024 de largura
  (`midia.md`, CMS-MID-030), porque o aviso costuma ser uma arte com texto (D9). Ela leva à
  mesma página do título e fica fora do leitor de tela e da ordem do Tab, com texto alternativo
  vazio: o título ao lado já nomeia o aviso (D5). A imagem depois da primeira só carrega quando
  chega perto da tela. A página sem imagem aparece só com o texto. Evidência: a criar.
- CMS-POP-014 [acordado] Os avisos ficam numa faixa de uma linha só, que rola de lado, sem
  script e sem consulta de mídia, com encaixe por aviso, o primeiro à vista e o seguinte
  aparecendo na borda, ao alcance do teclado, do dedo e da barra de rolagem, como os destaques
  principais (`capa-destaques.md`, D3; D4). Cada aviso tem 85% da largura da faixa, até 20rem, e
  a imagem tem altura máxima de 16rem, inteira (`object-fit: contain`). Os valores ficam no
  `elementos.css` e são conferidos por um teste do CSS do v8 (vitest). Evidência: a criar.
- CMS-POP-015 [acordado] Com a troca de portal ligada, só a capa do `cms` mostra os avisos: as
  demais telas do v8 e do `cms` não têm aviso (D1), e as telas que continuam no portal atual
  ficam sem a janela de hoje (CMS-POP-030). Sem a troca de portal, o popup do portal atual
  continua como hoje, em toda página. Evidência: a criar.
- CMS-POP-016 [acordado] O aviso cuja página não está publicada para o público (`servicos.md`,
  CMS-SRV-010), e que o usuário ainda lê, aparece com uma marca: "Restrita", quando a página não
  é pública, ou "Fora do prazo", quando é pública e está antes do início ou depois do fim da
  publicação. A condição de publicada é a do serviço de leitura, sem cópia (CMS-SRV-011). O
  anônimo nunca vê a marca, porque só lê as publicadas (D7). Evidência: a criar.

### Conferência

- CMS-POP-020 [acordado] A camada `capa` do `cms_conferir` compara dois conjuntos, pela origem e
  sem contar a ordem (D4): os documentos que o popup do portal atual mostra ao anônimo sem
  cookie e sem parâmetro, restritos aos que são páginas do `cms` que o anônimo lê, com endereço
  canônico, e limitados aos 12 primeiros na ordem da caixa; e as páginas do bloco de avisos para
  o anônimo. A falha da leitura do portal atual sai como divergência, e não como lista vazia.
  Com o tipo da capa ligado no servidor, a camada também confere que a tela mostra os títulos do
  bloco, na ordem do destaque. A comparação da ordem da caixa com a do destaque, feita na E1
  para toda chave copiada, já cobre `popup_destaque`. Evidência: a criar.

### Janela do portal atual

- CMS-POP-030 [acordado] Com a troca de portal ligada, a base do portal atual não monta a janela
  de popups: o `popups.html` confere a troca antes de chamar o filtro, que não roda, e nenhum
  cookie do popup é gravado. Sem a troca, a janela continua como hoje (D8). Evidência: a criar.

## Requisitos de segurança

Modelagem feita em 2026-12-05 sobre o bloco e a condição do `popups.html`, pelos sete itens da
varredura de `docs/specs/README.md`.

- CMS-POP-040 [acordado] As páginas dos avisos são buscadas pelo serviço da página, com o
  usuário da requisição: a página que o usuário não lê não aparece, nem pelo título, sem
  depender de nova cópia nem de a redação tirá-la da caixa. Na API, o destaque e o item
  continuam não públicos (CMS-CAP-041). Item da varredura: 1. Evidência: a criar.
- CMS-POP-041 [acordado] Do aviso saem para o template só o título, a descrição sem marcação, o
  endereço da imagem, o da página e a marca da CMS-POP-016. Não saem a chave nem o título
  interno do destaque, quem criou ou alterou a página, nem o caminho do arquivo da imagem. Item
  da varredura: 2. Evidência: a criar.
- CMS-POP-042 [acordado] O bloco não lê cookie, parâmetro nem cabeçalho da requisição. O
  endereço da página e o da imagem são montados dos caminhos gravados no `cms`, e todo link do
  bloco leva ao próprio portal. Item da varredura: 3. Evidência: a criar.
- CMS-POP-043 [acordado] O título sai com escape, e a descrição, como texto sem marcação. O
  destino do aviso é sempre o endereço canônico da página: nenhum texto do conteúdo vira
  endereço de navegação, e o bloco não tem script. Item da varredura: 4. Evidência: a criar.
- CMS-POP-044 [acordado] A resposta da capa para o anônimo não leva nada de um usuário, e a de
  quem entrou é privada (CMS-CAP-045). O bloco não grava cookie nem nada no navegador e não
  acrescenta à capa nada que dependa do visitante: para o anônimo, ele é o mesmo para todos. A
  marca da CMS-POP-016 só sai para quem lê a página não publicada, e essa resposta é privada.
  Item da varredura: 5. Evidência: a criar.
- CMS-POP-045 [acordado] O bloco faz um número fixo de consultas, qualquer que seja o número de
  avisos, nunca lê mais de 12 itens, não gera miniatura na leitura e não faz requisição a outra
  origem. A imagem é entregue pelo `cms`, pelo endereço da mídia (`midia.md`, D23). Só a capa
  monta o bloco, e não toda página, como hoje. Itens da varredura: 6 e 7. Evidência: a criar.
- CMS-POP-046 [acordado] A condição do `popups.html` (CMS-POP-030) lê só a marca da troca que o
  middleware do v8 põe na requisição depois de conferir a assinatura e a validade do cookie
  (`docs/specs/v8/portal.md`, V8-PORTAL-003): o cookie adulterado conta como ausente, e a
  janela aparece como hoje. A condição não dá acesso a nada. Item da varredura: 1.
  Evidência: a criar.

## Desenho

| Peça | Onde | Padrão | Papel |
| --- | --- | --- | --- |
| `BlocoDeAvisos` | serviços (`s_capa.py`) | Strategy, sobre o Template Method do `BlocoDeDestaque` | Um `BlocoDaCapa`: `NOME` `avisos`, `ORDEM` 5, antes dos destaques principais (10), `CHAVE` `popup_destaque`, `TITULO` "Avisos", imagem na largura de 1.024 (D9), sem crédito; sobrescreve o gancho `marca(pagina)` com a `Publicacao` de `s_leitura.py` (Specification, CMS-SRV-011) e o relógio, recebidos no construtor; `dados(usuario)` devolve o `DestaquePronto` da E1, falso quando vazio |
| `BlocoDeDestaque` | serviços | Template Method da E1 | Ganha o gancho `marca(pagina)`, que devolve vazio: os blocos da E1 não mudam |
| `CartaoDeDestaque` | serviços | Value Object da E1 | Ganha o campo `marca`, vazio por padrão |
| `ItensDoDestaque`, `PrimeiraImagem`, `DestaquePronto` | serviços | Query Object, Repository e Value Object da E1 | Reaproveitados sem mudança, recebidos no construtor do bloco como na E1 |
| `BlocosDaCapa.padrao()` | serviços | Registry | Ganha o bloco novo, o primeiro da ordem; a docstring passa a começar pelos avisos |
| `MontadorDaCapa` | serviços | Builder | Sem mudança: o bloco vazio não aparece, e o que falha fica de fora |
| `partials/cms/capa/avisos.html` | templates | | O desenho do bloco, sem script: a faixa com `tabindex="0"` e o nome do título, como a dos destaques; `loading="lazy"` na imagem depois da primeira; a marca junto do título |
| Faixa dos avisos e marca | `elementos.css` | | Os valores da CMS-POP-014 e a marca com o estilo da marca de restrita; pede rebuild do v8 e um teste do CSS (vitest) |
| `popups.html` | templates do v2018 | | Uma condição sobre a marca da troca (`request.v8_portal`), como já faz `_templates/v2018/base_menu_right.html:58` (CMS-POP-030) |
| `PopupDoPortalAtual` | conferência (`conferencia/capa.py`) | Adapter | Monta uma requisição anônima, sem cookie e sem parâmetro, chama o filtro `caixa_publicacao_popup` e devolve os números dos documentos; o `None` do filtro, que é a falha dele, vira um erro de leitura, e não uma lista vazia |
| `ConferidorDaCapa` | conferência | | Ganha a comparação dos avisos (CMS-POP-020), com o `PopupDoPortalAtual` recebido no construtor, como a leitura do quadro dos parlamentares; o erro de leitura sai como divergência |

Sem componente Vue e sem script: o bloco é HTML do Django (`roteiro.md`, CMS-ROT-015 a 017).

## Diferenças esperadas na conferência

- O aviso não abre por cima da página: é o primeiro bloco da capa, com título e descrição, e
  aparece a cada visita à capa, sem marca de fechado nem de visto (D2).
- Com a troca de portal ligada, só a capa tem avisos: as demais telas do v8 e do `cms` não têm,
  e as telas que continuam no portal atual deixam de mostrar a janela (D1 e D8). Hoje o popup
  aparece em toda página, até ser fechado.
- O aviso leva à página dele no `cms`, onde o destino aparece como o próprio endereço, junto da
  imagem, e não direto ao destino: um clique a mais (D3). Em troca, o bloco sempre leva a uma
  página que existe, e o destino não ganha `?popup=1`; hoje, os 3 avisos sem destino levam a um
  endereço inexistente.
- Na página do aviso, o texto do link de destino é o próprio endereço, como veio do documento
  (F4).
- Os avisos ficam numa faixa, na ordem da caixa, e não um a cada 3 segundos, na ordem da data de
  publicação contada na última gravação da caixa (D4). Com mais de 12 avisos na caixa,
  aparecem os 12 primeiros na ordem da caixa; hoje todos passam no carrossel.
- A arte aparece num cartão, na miniatura de 1.024 de largura e com altura limitada, e não no
  tamanho original, em até 80% da tela (D9). A imagem inteira continua na página do aviso.
- A página com início futuro só aparece a partir dele; hoje o aviso aparece logo. A página que
  deixou de ser pública, ou que chegou ao fim da publicação, sai do bloco; no portal atual
  continua no popup (CMS-POP-003). Hoje não há caso.
- Quem ainda lê a página restrita ou fora do período vê o aviso com a marca (CMS-POP-016); hoje
  o popup não distingue.
- O documento da caixa que não virou página do `cms`, ou que não tem endereço, não aparece
  (CMS-POP-001); hoje aparece. Hoje não há caso: os 24 têm página e endereço.
- Não há o link para editar a caixa (F3).

## Riscos de segurança

Nenhum risco encontrado nos itens 1 a 7 no bloco do `cms` (2026-12-05). Os achados do portal
atual, fora do recorte, ficam registrados fora do repositório.

## Dúvidas

- D1. Onde o aviso aparece (CMS-POP-010 e 015). Hoje o popup está em toda página do portal
  atual. Fechado, some por 26,4 horas; clicado, some por 10 minutos, e só o aviso clicado fica
  escondido por 26,4 horas; e cada gravação da caixa recria as relações, o que faz os avisos
  vistos voltarem. Na prática, aparece na primeira página da visita e volta depois de cada
  gravação da caixa. Opções: (a) só na capa do `cms`, como um bloco; (b) em toda tela do v8,
  pelo shell, o que pede uma porta do v8 com um adaptador do `cms` (`roteiro.md`,
  CMS-ROT-011), consultas em toda página e o aviso também nas telas de operador; (c) em toda
  tela do `cms`, acima do conteúdo de cada página. Em (a), quem chega por um link direto a uma
  notícia não vê o aviso. Recomendação: (a): a capa é onde a casa dá os avisos dela, o custo
  fica numa tela só, e nenhuma tela de trabalho é interrompida.
  Decisão (2026-12-05, por delegação do responsável, na recomendação): (a).
- D2. Como o aviso se apresenta (CMS-POP-004, 010 e 011). O popup de hoje abre sem o visitante
  pedir, o que vai contra o espírito da recomendação 1.9 do e-MAG (não abrir novas instâncias
  sem a solicitação do usuário); troca sozinho e só para com o ponteiro do mouse em cima, sem
  controle para pausar ao teclado ou ao toque (e-MAG 2.7; WCAG 2.2.2); nem o aviso nem o fechar
  recebem foco, e o teclado não segue o aviso nem fecha a janela (e-MAG 2.1; WCAG 2.1.1); e o
  fechar não tem nome, e o aviso não é um link (WCAG 4.1.2). Opções: (a) bloco da capa, sem
  script: parte do conteúdo, legível sem JavaScript, que não abre sozinho, não cobre a página e
  não precisa ser fechado; (b) o mesmo bloco e, com JavaScript, uma ilha que o abre sozinho uma
  vez como modal do v8, de `~@/overlays/`, com foco preso, Esc e foco devolvido
  (`docs/specs/v8/overlays.md`, V8-OVL-021 a 023), e a marca de visto guardada no navegador;
  (c) janela por cima da página, como hoje. O modal de (b) é acessível, mas ainda tira o foco e
  esconde a página do leitor de tela (V8-OVL-022) sem o visitante pedir, e põe numa tela pública
  uma ilha que só serve para interromper. Recomendação: (a): atende ao e-MAG e à WCAG sem
  esforço, segue o mínimo de Vue (CMS-ROT-014 a 016), não grava cookie, o que não deixa nada a
  declarar no aviso da LGPD (F7), e o bloco não muda de um anônimo para outro, o que serve ao
  cache da F2. O bloco de (a) é a base sem script de (b), que pode vir depois, se o
  responsável, vendo a capa, quiser o efeito de chamada.
  Decisão (2026-12-05, por delegação do responsável, na recomendação): (a).
- D3. Para onde leva o aviso (CMS-POP-012 e 043). Hoje o clique vai direto ao destino guardado
  no texto do documento, com `?popup=1` acrescentado: 13 do próprio portal e 8 de fora; nos 3
  avisos sem destino, a um endereço que não existe. No `cms`, esse texto virou um bloco de texto
  da página, com o link, cujo texto é o próprio endereço. Opções: (a) para a página do aviso no
  `cms`, pelo endereço canônico, onde estão a imagem e o link de destino; (b) direto ao destino,
  o que pede campo novo na página, cópia nova no migrador e validação do endereço.
  Recomendação: (a): o escopo fica enxuto, sem model nem migrador; o destino continua a um
  clique, na página do aviso, onde aparece como o próprio endereço, junto da imagem; e o bloco
  sempre leva a uma página que existe. O destino como campo próprio e o texto que descreve o
  link cabem no editor de páginas (F4).
  Decisão (2026-12-05, por delegação do responsável, na recomendação): (a).
- D4. Quantos avisos, em que ordem e como dispostos (CMS-POP-001, 014 e 020). Hoje são todos, um
  a cada 3 segundos, na ordem da data de publicação contada na última gravação da caixa, e já
  houve 7 ao mesmo tempo. Opções: (a) todos, até o teto de 12 dos destaques (CMS-CAP-021), numa
  faixa de uma linha que rola de lado, na ordem da caixa, que é a que a redação ajusta na tela
  da caixa; (b) só o primeiro; (c) todos, na ordem da data de publicação, como hoje.
  Recomendação: (a): o teto, a ordem e a faixa são os dos destaques principais da capa. Revista
  em 2026-12-05, na revisão da spec: a primeira redação de (a) punha os avisos lado a lado e um
  sob o outro em tela estreita. Avaliada com 7 avisos em 390 px de largura e a imagem limitada a
  16rem, a pilha passaria de três telas de celular antes dos destaques. A faixa de uma linha
  mantém o bloco com a altura de um aviso.
  Decisão (2026-12-05, por delegação do responsável, na recomendação): (a).
- D5. Texto alternativo da imagem (CMS-POP-013). O aviso costuma ser uma arte com texto. Só 6
  das 25 imagens têm descrição, e 15 dos 24 avisos têm descrição da página. Opções: (a) imagem
  com texto alternativo vazio e fora da ordem do Tab, com o título e a descrição em texto ao
  lado, como nos outros blocos da capa; (b) a descrição da imagem como texto alternativo, quando
  há, e o título nos demais casos, como hoje. Recomendação: (a): o título ao lado já nomeia o
  aviso, repeti-lo no texto alternativo faria o leitor de tela lê-lo duas vezes, e a descrição
  da imagem continua na página do aviso. Pedir a descrição da arte é regra do editor de páginas
  (F4).
  Decisão (2026-12-05, por delegação do responsável, na recomendação): (a).
- D6. Título do bloco (CMS-POP-010). Hoje o popup não tem título. Opções: (a) "Avisos",
  visível; (b) só para o leitor de tela, como o dos destaques principais. Recomendação: (a): o
  título diz ao visitante que o bloco é um aviso da casa, e não uma notícia. O título interno da
  caixa, "Popups de destaques", não aparece (CMS-CAP-042).
  Decisão (2026-12-05, por delegação do responsável, na recomendação): (a).
- D7. Marca do aviso que o público não vê (CMS-POP-003 e 016). Quem pode editar a página lê a
  pública fora do período (CMS-SRV-013), e quem lê conteúdo restrito lê a restrita. Sem marca, o
  aviso que a redação tirou do ar pela data de fim continua na capa dela como se estivesse no
  ar. A E2 e a listagem marcam a restrita (CMS-CPL-012; `listagem.md`, CMS-LIS-022); o cartão dos
  destaques da E1 não tem marca. Opções: (a) o cartão ganha a marca, "Restrita" ou "Fora do
  prazo", só para quem lê a página não publicada; (b) sem marca, com a falta registrada nas
  diferenças esperadas. Recomendação: (a): a redação confere na própria capa se o aviso saiu do
  ar para o público, a marca segue a das notícias, usa a definição única de publicada
  (CMS-SRV-011) e não custa consulta, porque os campos vêm com a página. O campo novo do cartão
  da E1 fica vazio nos blocos dela.
  Decisão (2026-12-05, por delegação do responsável, na recomendação): (a).
- D8. A janela de hoje para quem tem a troca de portal ligada (CMS-POP-015 e 030). Com a troca
  ligada, as telas que não são do `cms` continuam com o template do portal atual, e a base dele
  inclui a janela sem condição: o visitante veria o bloco na capa e a janela nas outras telas,
  inclusive nas de operador, com os cookies de hoje. Nenhuma parte do roteiro a retira. Opções:
  (a) nesta parte, uma condição no `popups.html` sobre a troca de portal, como o menu do v2018
  já faz (`_templates/v2018/base_menu_right.html:58`); (b) na parte da virada de leitura (F2),
  registrada no roteiro. Recomendação: (a): é uma condição só, num template, que torna a D1
  verdadeira para quem já usa o v8 e tira dele as consultas e os cookies do popup. Sem a troca,
  nada muda. A F2 só precisa conferir que a marca da troca continua valendo depois da virada.
  Decisão (2026-12-05, por delegação do responsável, na recomendação): (a).
- D9. Largura da imagem do aviso (CMS-POP-013). Hoje o popup mostra o original, em até 80% da
  tela. O aviso costuma ser uma arte com texto: em 23 dos 24, a imagem é todo o conteúdo.
  Opções: (a) a miniatura de 1.024, a dos destaques principais; (b) a de 512, a dos cartões;
  (c) o original. Recomendação: (a): no cartão de até 20rem, num celular de tela densa, a de 512
  seria ampliada e o texto da arte perderia nitidez; a de 1.024 é aceita pela CMS-MID-030, e o
  original não tem tamanho controlado. O peso a mais fica contido: só a primeira imagem carrega
  com a página.
  Decisão (2026-12-05, por delegação do responsável, na recomendação): (a).

## Fora do escopo

- Vídeos, transmissão ao vivo e sessões (E3 e E4).
- A janela que abre sozinha (D2, opção b), que pode vir depois, a pedido do responsável.
- Aviso nas demais telas do v8 e do `cms` (D1).
- O destino do aviso como campo próprio da página, o texto que descreve o link de destino e a
  descrição pedida para a arte, no editor de páginas (F4).
- A edição dos avisos pela redação e o link para editar a caixa (F3).
- O popup do portal atual para quem não tem a troca de portal, que fica como está: o filtro, o
  script e o desenho da janela não mudam, e o sigad não é refatorado.
- Cache da capa e teste de carga (F2).
