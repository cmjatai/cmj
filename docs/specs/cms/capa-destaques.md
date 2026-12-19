# CMS: capa, destaques

Status: implementado; aprovado pelo responsável em 2026-12-05. As dúvidas foram decididas no
mesmo dia, todas na recomendação
Última verificação: 2026-12-12 (branch `v8-capa-recorte`, sobre o commit `dee41b8e3`)
Código principal: `cmj/cms/models/m_destaque.py`, `cmj/cms/migrador/destaques.py`,
`cmj/cms/services/s_capa.py`, `cmj/cms/views/v_capa.py`, `cmj/cms/conferencia/capa.py`
Testes: `cmj/cms/tests/test_capa.py`, `cmj/cms/tests/test_capa_videos.py` (a exceção das
miniaturas na CMS-CAP-046), `_frontend/v8/tests/css/temas.spec.js` (o contraste na CMS-CAP-031)
Quando ler: Antes de mexer nos destaques da capa do v8 ou na cópia das caixas de publicação.

Esta é a mini-spec da parte E1 do `roteiro.md`. No portal atual, a capa abre com um carrossel
de notícias principais e, mais abaixo, tem o quadro "Notícias Institucionais". As duas listas
são escolhidas à mão pela redação, em caixas de publicação. No `cms` a caixa vira destaque: uma
lista nomeada e ordenada de páginas (`modelo.md`, CMS-MOD-080 e 081). Esta parte cria o
destaque, copia as caixas que alguma tela lê e mostra, na raiz do v8, a capa com os dois blocos
de destaque. O bloco de Acesso Rápido, pronto desde a D17 para a capa registrá-lo
(`acesso-rapido.md`, CMS-ARS-021), entra nesta parte. Os demais blocos entram nas partes
deles: notícias dos parlamentares (E2), vídeos (E3) e sessões (E4). O popup não será migrado
(D7).

As regras gerais estão em `modelo.md`, CMS-MOD-080 e 081, em `servicos.md`, CMS-SRV-039, 059 e
060, e em `migrador.md`, CMS-MIG-100. As do cartão de notícia estão em `listagem.md`; as dos
metadados, em `apelidos-erros.md`. Os números vêm de medição feita em 2026-11-30 no banco de
desenvolvimento, refeita em 2026-12-05, com a sessão em somente leitura.

## O que os dados mostram

O sigad tem 9 caixas de publicação e 15 relações com documentos:

| Chave | Caixas | Documentos | Quem lê |
| --- | --- | --- | --- |
| `noticias_destaque` | 1 | 4 | O carrossel da capa |
| `noticias_secundarias` | 1 | 8 | "Notícias Institucionais", na capa |
| `popup_destaque` | 1, da classe `popup` | 0 | O popup, em toda página |
| `video_destaque` | 5, uma por classe sob `old` | 0 | O carrossel da galeria de vídeos |
| `folder_noticias` | 1, da classe `noticias` | 3 | Nenhuma tela |

Os 12 documentos das duas caixas da capa são notícias públicas, com data de publicação e com
imagem, e todos já estão no `cms` como páginas que o anônimo lê. Nenhum está nas duas caixas. A
ordem é guardada de mil em mil.

A capa de hoje mostra, de cada destaque principal, a primeira imagem da notícia em largura
grande, o crédito da imagem, o título, que é o link, e a descrição. Nas notícias institucionais
mostra a imagem, o crédito, o título, a descrição e os botões de compartilhar. A caixa não
confere visibilidade, data nem a marca de listagem: mostra o que a redação pôs nela.

Nas metatags, a capa de hoje publica o título "Portal CMJ - Câmara Municipal de Jataí", uma
descrição fixa ("Portal CMJ - Fonte de informações a respeito dos atos do poder legislativo do
município de Jataí, na microrregião Sudoeste do Estado de Goiás."), o tipo `website` e a imagem
de rede social do portal, que o v8 já tem desde a D25.

Com o cookie da troca de portal, a raiz não é a capa do portal atual: é uma página do v8 quase
vazia, a "Início". A capa do portal atual, sem os fragmentos em cache, faz 539 consultas e
devolve 177 KB.

O `cms` não tem model de destaque ainda.

## Escopo

- App que recebe o código: `cmj.cms`. O model fica em `models/`; a cópia, no pacote do migrador;
  a leitura dos destaques e a montagem da capa, em serviços; a tela, em `views/`, com templates
  em `_templates/v8/v8/cms/`.
- Pontos de entrada planejados: a raiz do portal com a troca de portal ligada; o command e a
  task do migrador; as rotas geradas `/api/cms/destaque/` e `/api/cms/itemdedestaque/`.
- Legado tocado: `cmj/v8/urls_raiz.py` (a rota da raiz passa pela tela da capa, com a página
  "Início" de hoje como reserva) e `_frontend/v8/src/css/temas/oficial/elementos.css` (carrossel
  e blocos da capa). O sigad é só lido.
- Fica para depois: os demais blocos da capa (E2 a E4); a edição
  dos destaques pela redação (F3); o compartilhamento (F7); o cache da capa para a virada de
  leitura (F2); o destaque de vídeos por seção, que hoje está vazio.

## Regras

### Model

- CMS-CAP-001 [implementado] O destaque tem uma chave textual única, pela qual o código o acha, e um
  título. O item de destaque aponta um destaque e uma página e tem a ordem dele.
  Evidência: `cmj/cms/models/m_destaque.py::Destaque`,
  `cmj/cms/models/m_destaque.py::ItemDeDestaque`.
- CMS-CAP-002 [implementado] O banco garante que a mesma página não entra duas vezes no mesmo
  destaque e que a ordem é única dentro dele (`modelo.md`, CMS-MOD-081). Evidência:
  `cmj/cms/models/m_destaque.py::ItemDeDestaque.Meta`.
- CMS-CAP-003 [implementado] Apagar a página apaga os itens de destaque dela; apagar o destaque
  apaga os itens dele e nenhuma página (`servicos.md`, CMS-SRV-060). Evidência:
  `cmj/cms/models/m_destaque.py::ItemDeDestaque`.

### Cópia

- CMS-CAP-010 [implementado] A caixa de publicação cuja chave está numa lista fechada, a das chaves
  que alguma tela do `cms` lê, vira destaque com a mesma chave e o nome da caixa como título.
  A lista tem `noticias_destaque` e `noticias_secundarias`. A `popup_destaque` saiu da lista em
  2026-12-05, porque o popup não será migrado (D7). As demais caixas não migram (`migrador.md`, CMS-MIG-100). Evidência: `cmj/cms/migrador/destaques.py::ChavesDeDestaque`, `cmj/cms/migrador/origem.py::LeitorDaOrigem.caixas`.
- CMS-CAP-011 [implementado] Cada documento da caixa vira item do destaque, apontando a página dele,
  na ordem da caixa, renumerada de um em um. O documento que não é página do `cms` não vira
  item e sai como divergência. Evidência:
  `cmj/cms/migrador/destaques.py::GravadorDeDestaques._desejados`.
- CMS-CAP-012 [implementado] O documento da caixa que não é público vira item do mesmo jeito: quem
  decide se ele aparece é a leitura da página (CMS-CAP-020). Evidência: `cmj/cms/migrador/destaques.py::GravadorDeDestaques._desejados`, `cmj/cms/services/s_leitura.py::ServicoDoItemDeDestaque`.
- CMS-CAP-013 [implementado] Os destaques são copiados numa segunda passada, depois das páginas, e
  todos são examinados a cada execução sem recorte. O item que saiu da caixa é apagado; o
  destaque cuja caixa sumiu fica, vazio, e sai como divergência. Com a exclusão por ausência
  retida, nada deles é apagado. Evidência:
  `cmj/cms/migrador/destaques.py::GravadorDeDestaques.gravar`,
  `cmj/cms/migrador/migrador.py::MigradorDoSigad._destaques`.
- CMS-CAP-014 [implementado] A segunda execução sem mudança na origem não grava nada dos destaques.
  Evidência: `cmj/cms/migrador/destaques.py::GravadorDeDestaques._itens`.
- CMS-CAP-015 [implementado] O destaque copiado de uma chave que saiu da lista é apagado, com os
  itens, na execução seguinte, sem divergência; simulando, só é contado. O destaque criado no
  `cms`, sem origem no sigad, não é tocado. Evidência:
  `cmj/cms/migrador/destaques.py::GravadorDeDestaques.gravar`,
  `cmj/cms/migrador/destaques.py::GravadorDeDestaques._excluir`.

### Leitura

- CMS-CAP-020 [implementado] O destaque entrega só os itens de página que o usuário lê e que tem
  endereço, na ordem dele (`servicos.md`, CMS-SRV-039). A página sem a marca de aparecer nas
  listagens entra: o destaque é escolha da redação. Evidência:
  `cmj/cms/services/s_capa.py::ItensDoDestaque`,
  `cmj/cms/services/s_leitura.py::ServicoDoItemDeDestaque`.
- CMS-CAP-021 [implementado] A tela pede no máximo 12 itens de cada destaque. O destaque que não
  existe, ou sem item que o usuário leia, é tratado como vazio, sem erro. Evidência:
  `cmj/cms/services/s_capa.py::ItensDoDestaque`.

### Tela da capa

- CMS-CAP-030 [implementado] Com a troca de portal ligada e o tipo da capa ligado, a raiz do portal
  abre a capa do `cms` no v8. Com o tipo desligado, ou se a capa falhar, responde a página
  "Início" de hoje. A rota e o nome dela não mudam, e a raiz sem a troca de portal continua
  sendo a capa do portal atual. Evidência: `cmj/cms/views/v_capa.py::CapaDoCmsView`,
  `cmj/v8/urls_raiz.py::urlpatterns`.
- CMS-CAP-031 [implementado] O bloco dos destaques principais vem do destaque `noticias_destaque`: de
  cada um, a primeira imagem da página, a data da publicação, o título, que é o link para a página, o
  crédito da imagem e a descrição, sem marcação. Em tela larga, o primeiro ocupa a largura toda, e os demais ficam numa
  fileira embaixo (D15); em tela estreita, o primeiro grande e os outros embaixo, com a imagem
  pequena ao lado do texto. Nada se move sozinho nem rola de lado (D3, revista pela D11). O bloco
  sem item não aparece.
  O bloco fica na zona azul da capa, com fundo na cor profunda (`--cor-zona`) e letra clara
  (`--cor-sobre-zona`), de ponta a ponta do `v8-main`, e o conteúdo se alinha ao resto da capa. Com
  transmissão ao vivo (`capa-videos.md`, CMS-CVI-020), ela abre a zona, e os dois blocos ficam numa
  faixa só, sem espaço entre eles (D14). Em tela larga (D15):
  - na notícia principal, o texto fica à esquerda, centralizado na altura da foto, e a foto à direita, com cinco e sete
    partes da largura; a foto é duas vezes mais larga que alta. Sem foto, o texto ocupa a largura
    toda;
  - a fileira de baixo tem colunas iguais, com a foto sobre o texto, e ocupa a largura toda com
    três, quatro ou cinco notícias, que é o que a redação costuma pôr. Com menos de três, as colunas
    ficam na largura de três; da sexta em diante, abre-se outra fileira;
  - o espaço entre as colunas é o mesmo que entre as fileiras;
  - de 64rem a 80rem, o espaço e a letra da fileira são um pouco menores.

  Na linha do título, à direita, o link "Veja mais notícias" leva a `/noticias` (D18). Em toda
  largura, o texto da principal é 20% maior que o tamanho de base (D16). Em tela estreita, um
  fio a separa das demais.

  Evidência: `cmj/cms/services/s_capa.py::BlocoDeDestaquesPrincipais`, `_templates/v8/v8/partials/cms/capa/destaques-principais.html:2`, `_frontend/v8/src/css/temas/oficial/capa.css:333`, `_frontend/v8/src/css/temas/oficial/capa.css:361`, `_frontend/v8/src/css/temas/oficial/capa.css:646`, `_frontend/v8/src/css/temas/oficial/capa.css:683`, `_frontend/v8/src/css/temas/oficial/capa.css:683`.
- CMS-CAP-032 [implementado] O bloco "Notícias Institucionais" vem do destaque
  `noticias_secundarias`, com o cartão da listagem de seção: imagem, título, que é o link, e
  descrição sem marcação (`listagem.md`, CMS-LIS-021). Não mostra data nem parlamentares, como
  hoje. O bloco sem item não aparece. Está desativado na capa desde
  2026-12-12 (D17), e continua inteiro. Evidência: `cmj/cms/services/s_capa.py::BlocoDeNoticiasInstitucionais`, `_templates/v8/v8/partials/cms/capa/noticias-institucionais.html:1`.
- CMS-CAP-033 [implementado] A página destacada que não tem imagem aparece só com o texto.
  Evidência: `cmj/cms/services/s_capa.py::BlocoDeDestaque.cartoes`.
- CMS-CAP-034 [implementado] A capa só tem os blocos que já existem no `cms`. O bloco de uma parte
  ainda não feita não aparece, nem como espaço vazio; cada parte seguinte acrescenta o dela à
  moldura, na ordem da capa (D11 e D14): Acesso Rápido, transmissão ao vivo, quando há, destaques
  principais, sessões, vídeos, notícias dos parlamentares, notícias institucionais, soluções da
  Câmara e soluções de terceiros (`capa-solucoes.md`, CMS-CSO-010 e 011). O bloco com `ATIVO`
  falso fica fora da capa e não faz consulta, sem sair do registro (D17). Evidência: `cmj/cms/services/s_capa.py::BlocosDaCapa`, `cmj/cms/services/s_capa.py::MontadorDaCapa`.
- CMS-CAP-035 [implementado] A capa tem um título de primeiro nível, o da abertura (CMS-CAP-038), e
  cada bloco, um título de segundo nível, à vista, de 2rem. Embaixo dele corre um fio de 1px, claro na
  zona azul e, nos outros blocos, numa cor da foto para cada um; o Acesso Rápido, com os botões na linha do título, não tem fio, e o
  aviso de ao vivo fica dentro da tarja dele (D16). A capa usa o layout de capa do v8 (`landing`),
  que não tem trilha. O nome da casa está na faixa da marca e no título da página (CMS-CAP-037).
  Evidência: `_templates/v8/v8/cms/capa.html:5`, `_templates/v8/v8/partials/cms/capa/abertura.html:6`.
- CMS-CAP-048 [implementado] O desenho dos blocos responde à largura da tela e também à letra
  aumentada (`docs/specs/v8/barra-acessibilidade.md`, V8-ACE-020): com a letra grande, a capa usa
  menos colunas, como se a tela fosse menor, e nenhum texto sai da caixa nem da tela, de 320 px para
  cima e com a letra em até 150%. Com a letra normal, só a largura da tela decide (D19).
  Evidência: `_frontend/v8/src/css/temas/oficial/capa.css:239`.
- CMS-CAP-036 [implementado] A capa registra o bloco de Acesso Rápido da D17 (`acesso-rapido.md`,
  CMS-ARS-021), na ordem dele, antes dos destaques principais (D11): o mesmo bloco, em abas, da
  página do Acesso Rápido. Em tela estreita, os atalhos ficam em duas colunas. Evidência: `cmj/cms/services/s_capa.py::BlocosDaCapa.todos`, `_templates/v8/v8/partials/cms/capa/acesso-rapido.html:1`.
- CMS-CAP-037 [implementado] A capa emite os metadados das telas do `cms` (`apelidos-erros.md`,
  CMS-APE-020 a 024) com os valores da capa de hoje: o título "Portal CMJ - Câmara Municipal de
  Jataí", a descrição fixa, o tipo `website`, o canônico no endereço base do portal e a imagem
  padrão do portal. Os valores fixos ficam no registro dos valores do portal.
  Evidência: `cmj/cms/services/s_metadados.py::MontadorDeMetadados.da_capa`.
- CMS-CAP-038 [implementado] A capa abre com o título "Acompanhe o que a Câmara decide por
  <município>", sem o município quando a casa não tem cadastro, e com a pesquisa: um formulário
  comum, por `GET`, que leva à pesquisa do portal, `/pesquisar/`, e funciona sem JavaScript. O
  contorno do campo e o botão são na cor de acento, a única exceção da regra dela (`temas.md`,
  V8-TEMA-019). A
  abertura fica no `hero` do layout, na largura da página, antes dos blocos, e aparece mesmo sem
  bloco nenhum (D11). Evidência: `_templates/v8/v8/partials/cms/capa/abertura.html:3`, `_templates/v8/v8/partials/cms/capa/abertura.html:7`.
- CMS-CAP-039 [implementado] Ao lado do título, em tela larga, ou acima dele, em tela estreita, a
  abertura mostra a foto da fachada da Câmara, vista entre as aletas brancas do prédio. Ao carregar
  a página, as lâminas laranja do brise, fechadas sobre a foto, se abrem uma vez, em menos de um
  segundo, só com CSS; com `prefers-reduced-motion`, a foto já chega aberta. A foto é fixa, dos
  assets do v8, com texto alternativo, em três tamanhos, e o navegador escolhe o que pede
  (V8-TPL-035). A base dos três é `_frontend/v8/fotos/foto_chao_camara_paisagem_sem_carros.jpg`, a
  foto original sem os dois carros que apareciam na entrada, retirados por retoque, e recortada num
  panorama de 1280 por 563 (D12). O quadro tem a proporção do panorama, que aparece inteiro, e três
  aletas o dividem em quatro vãos, com o letreiro da Câmara inteiro num deles. Só quando o texto ao
  lado é mais alto, com a letra aumentada, o quadro o acompanha e a foto perde as bordas. Evidência: `_templates/v8/v8/partials/cms/capa/abertura.html:15`, `_frontend/v8/src/css/temas/oficial/capa.css:175`, `_frontend/v8/src/css/temas/oficial/tokens.css:153`.
- CMS-CAP-049 [implementado] Em tela larga, de 64rem (1024px) para cima, a foto termina na borda
  direita do conteúdo, alinhada ao Acesso Rápido. Os dois lados dela se dissolvem, em 10rem, numa
  continuação espelhada e fora de foco, que vai até as bordas da janela. Por cima da continuação há um
  véu da cor da superfície, de 50%, e de 65% atrás do texto, onde o rótulo da pesquisa usa a cor do
  texto para manter o contraste de 4,5 para 1 (D20). A continuação é uma imagem de fundo, de poucos
  KB, já desfocada, com o espelho da foto e a foto lado a lado: repetida, não tem emenda. No tema de
  alto contraste, e para quem pediu ao sistema mais contraste ou menos transparência, o fundo é liso.
  Em tela estreita, a foto fica inteira e nítida, acima do texto.
  Evidência: `_frontend/v8/src/css/temas/oficial/capa.css:202`, `_frontend/v8/src/css/temas/oficial/capa.css:218`, `_templates/v8/v8/partials/cms/capa/abertura.html:4`.

## Requisitos de segurança

Modelagem feita em 2026-11-30 sobre a raiz, a cópia e a API, pelos sete itens da varredura de
`docs/specs/README.md`.

- CMS-CAP-040 [implementado] As páginas dos destaques são buscadas pelo serviço da página, com o
  usuário da requisição. A página que deixou de ser pública, ou que saiu do prazo de
  publicação, some da capa de quem não a lê, sem depender de nova cópia nem de a redação tirá-la
  do destaque. Item da varredura: 1. Evidência:
  `cmj/cms/services/s_leitura.py::ServicoDoItemDeDestaque`,
  `cmj/cms/services/s_capa.py::ItensDoDestaque.de`.
- CMS-CAP-041 [implementado] Na API, o destaque e o item não são públicos: seguem a regra dos
  demais registros do `cms`, e o item só sai para quem lê a página dele (`api-acesso.md`).
  Item da varredura: 1. Evidência: `cmj/cms/services/s_leitura.py::ServicoDoDestaque`,
  `cmj/globalrules/map_rules.py::rules_cms_estrutura`.
- CMS-CAP-042 [implementado] A capa não mostra quem criou ou alterou a página nem o destaque, nem o
  caminho do arquivo da imagem. Do destaque não sai a chave. Item da varredura: 2.
  Evidência: `cmj/cms/services/s_capa.py::CartaoDeDestaque`.
- CMS-CAP-043 [implementado] A tela da capa não lê parâmetro nenhum da requisição: qualquer query
  é ignorada. O endereço da imagem e o do link são montados dos caminhos gravados.
  Item da varredura: 3. Evidência: `cmj/cms/views/v_capa.py::CapaDoCmsView`.
- CMS-CAP-044 [implementado] Título e crédito saem com escape, e a descrição, como texto sem
  marcação. Nenhum HTML de conteúdo é montado por script. Item da varredura: 4.
  Evidência: `cmj/cms/services/s_capa.py::BlocoDeDestaque`.
- CMS-CAP-045 [implementado] A resposta da capa para o anônimo não leva nada de um usuário, e a de
  quem entrou é privada. Item da varredura: 5. Evidência: `cmj/cms/views/v_capa.py::CapaDoCmsView`.
- CMS-CAP-046 [implementado] A capa faz um número fixo de consultas, qualquer que seja o número de
  itens dos destaques, nunca lê mais de 12 itens por destaque e não faz requisição a outra
  origem. A imagem é entregue pelo `cms`, pelo endereço da mídia (`midia.md`, D23). A única
  exceção são as miniaturas dos vídeos dos blocos da E3 (`capa-videos.md`, CMS-CVI-044, D8),
  parecida com a do bloco de incorporação (`incorporacao.md`, CMS-INC-012): até cinco imagens,
  sem script, de host da lista fechada (`videos.md`, CMS-VID-032), que o navegador pede sem o
  endereço da página e com carregamento adiado; o servidor não pede nada a outra origem. Itens da
  varredura: 6 e 7. Evidência: `cmj/cms/services/s_capa.py::ItensDoDestaque`,
  `cmj/cms/services/s_capa.py::BlocoDeDestaque.cartoes`,
  `_templates/v8/v8/partials/cms/capa/transmissao-ao-vivo.html:4`,
  `_templates/v8/v8/partials/cms/cartao_de_video.html:4`.

## Desenho

| Peça | Onde | Padrão | Papel |
| --- | --- | --- | --- |
| `Destaque`, `ItemDeDestaque` | models | | A lista nomeada e os itens, com as restrições no banco (migration) |
| `ServicoDoDestaque`, `ServicoDoItemDeDestaque` | serviços | Template Method | O contrato de leitura: o destaque é lido por qualquer pessoa; o item, pela página |
| `ChavesDeDestaque` | migrador | Specification | A lista fechada das chaves que migram |
| `TransformadorDeDestaques` | migrador | Strategy | Das caixas e relações para as projeções de destaque e de item |
| `ProjecaoDeDestaque`, `ProjecaoDeItemDeDestaque` | migrador | Value Object | O que seria gravado, com digital |
| `GravadorDeDestaques` | migrador | Repository | Segunda passada, chamada pelo `GravadorDoDestino` e pelo `MigradorDoSigad`; regrava a lista de itens de um destaque quando ela muda |
| `ItensDoDestaque` | serviços | Query Object | Os itens de um destaque cujas páginas o usuário lê, na ordem, com teto |
| `CartaoDeDestaque`, `CapaPronta` | serviços | Value Object | Os dados prontos para o template |
| `BlocoDaCapa` | serviços | Strategy | O contrato de um bloco: nome, ordem e os dados dele para o usuário; o de Acesso Rápido (`BlocoDeAcessoRapido`, D17) já existe, e E2 a E5 acrescentam os seus |
| Metadados da capa | serviços | | Um método da capa no `MontadorDeMetadados`, com os valores fixos em `ValoresDoPortal` |
| `BlocosDaCapa` | serviços | Registry | Os blocos registrados, na ordem da capa |
| `MontadorDaCapa` | serviços | Builder | Junta os blocos registrados; o bloco que falha fica de fora e não derruba a capa |
| `CapaDoCmsView` | views | | Recebe a view de reserva na montagem da rota; responde a capa ou a reserva |
| `ConferidorDaCapa` | conferência | | Camada `capa` do `cms_conferir`: os destaques, na mesma ordem nos dois portais |

A imagem e o endereço de cada página saem das peças que a listagem já usa (`PrimeiraImagem` e
o caminho canônico), em consultas fixas. Sem componente Vue nesta parte, salvo decisão em
contrário na D3.

## Diferenças esperadas na conferência

- A notícia destacada que deixou de ser pública aparece na capa do portal atual e não na do
  `cms` (CMS-CAP-040). Hoje não há caso.
- Os botões de compartilhar das notícias institucionais não existem no `cms` (F7).
- A capa do `cms` tem só os blocos de destaque; os demais blocos da capa atual não têm par até
  as partes deles (CMS-CAP-034).

Conferência em desenvolvimento, em 2026-12-05 (`cms_conferir --camada capa`): os 3 destaques
copiados (4, 8 e 0 itens) na mesma ordem das caixas, e a tela, com o tipo da capa em
conferência num servidor local, com os 4 destaques principais que o anônimo lê; nenhuma
diferença. Prints em 1280 e 390 de largura.

Decisões tomadas na implementação, em 2026-12-05, pela opção que seria a recomendada:
- A capa usa o layout `landing`, o de capa do v8, sem trilha (CMS-CAP-035).
- Os títulos dos blocos são fixos nos blocos ("Destaques" e "Notícias Institucionais"). O título
  do destaque, copiado do nome da caixa ("Caixa Principal de Notícias"), é interno e não aparece
  na capa (CMS-CAP-042).
- A chave com mais de uma caixa usa a de menor número entre as que têm documento; as outras
  saem como divergência `caixa_repetida` (`migrador.md`, CMS-MIG-100).
- Com a exclusão retida pelo limite, a passada dos destaques não grava nada (CMS-CAP-013).
- A primeira imagem de uma página passou a entregar também o crédito, nas mesmas consultas
  (`PrimeiraImagem.com_credito`).
- O tipo da capa (`capa`) liga como os outros: ficou em conferência até a aprovação e entrou em
  `DespachoDoCms.APROVADOS` com ela, em 2026-12-05 (D1).

## Riscos de segurança

Nenhum: a parte só lê o legado (2026-11-30).

## Dúvidas

- D1. Quando a raiz do v8 passa a mostrar a capa (CMS-CAP-030 e 034). Opções: (a) logo depois
  da aprovação desta parte, com os dois blocos de destaque e o de Acesso Rápido, e cada parte
  seguinte acrescenta o bloco dela; (b) só quando E2 a E5 estiverem prontas, e até lá a raiz
  continua na página "Início". Recomendação: (a): o v8 só aparece com o cookie, e ver a capa crescer ajuda a
  aprovar cada bloco.
  Decisão (2026-12-05, todas na recomendação): (a).
- D2. Blocos que ainda não existem (CMS-CAP-034). Opções: (a) não aparecem; (b) aparecem como
  um quadro com o título e um link para a tela do portal atual. Recomendação: (a).
  Decisão (2026-12-05, todas na recomendação): (a).
- D3. Carrossel dos destaques principais (CMS-CAP-031). Hoje troca sozinho a cada 7 segundos.
  Opções: (a) sem script: uma faixa que rola de lado, com encaixe por item, o primeiro destaque
  à vista e os demais ao alcance do dedo, do teclado e da barra de rolagem; (b) uma ilha Vue com
  troca automática, pausa e indicadores, recebendo os dados do Django; (c) o primeiro destaque
  grande e os outros numa lista ao lado, sem carrossel. A troca automática pede controle para
  pausar e parar, pelo e-MAG e pela WCAG (conteúdo que se move sozinho), e a capa é tela pública,
  de mínimo de Vue. Recomendação: (a) agora, com a ilha deixada para o trabalho de frontend do
  v8, como o visualizador de imagens.
  Decisão (2026-12-05, todas na recomendação): (a).
- D4. Cache da capa. Hoje a capa fica 7 dias em cache, derrubado a cada gravação de documento.
  Opções: (a) sem cache nesta parte: a capa do `cms` faz um número fixo e pequeno de consultas,
  e o cache com a geração do conteúdo na chave entra na preparação da virada de leitura (F2);
  (b) já com cache por geração do conteúdo, separado para anônimo e para quem entrou.
  Recomendação: (a).
  Decisão (2026-12-05, todas na recomendação): (a).
- D5. Quantos itens a capa mostra (CMS-CAP-021). Hoje mostra todos os da caixa, 5 e 8. Opções:
  (a) todos, até um teto de 12 por destaque; (b) números fixos, 5 principais e 8
  institucionais; (c) sem teto. Recomendação: (a).
  Decisão (2026-12-05, todas na recomendação): (a).
- D6. Página destacada sem a marca de aparecer nas listagens (CMS-CAP-020). Opções: (a) entra:
  o destaque é escolha da redação, e só a leitura da página decide; (b) fica de fora, como nas
  listagens. Recomendação: (a).
  Decisão (2026-12-05, todas na recomendação): (a).
- D7. A caixa `popup_destaque`, vazia hoje (CMS-CAP-010). Opções: (a) já é copiada como
  destaque nesta parte, e a E5 faz só a tela; (b) entra na lista de chaves na E5.
  Recomendação: (a): o model e a cópia são os mesmos.
  Decisão (2026-12-05, todas na recomendação): (a). Revista no mesmo dia: o responsável decidiu
  que o popup não será migrado e tirou a E5 do escopo. A chave saiu da lista, e o destaque já
  copiado dela é apagado (CMS-CAP-015).
- D8. O quadro "Soluções de Terceiros", com três links fixos para serviços de fora, que não tem
  parte no roteiro. Opções: (a) fica fora da capa do `cms` até virar conteúdo que a redação
  mantenha, como uma navegação de atalhos; (b) é copiado como HTML fixo no template da capa;
  (c) deixa de existir. Recomendação: (a), a decidir com o responsável junto com a D17.
  Decisão (2026-12-04, com a D8 de `acesso-rapido.md`): (a). Revista pelo responsável
  (2026-12-12), que pediu o quadro na capa do v8: ele entra como o último bloco, com o conteúdo
  fixo no código (`capa-solucoes.md`, D1).
- D9. As caixas que não migram: as cinco `video_destaque`, vazias, e a `folder_noticias`, que
  nenhuma tela lê (`dados.md`, D8). Opções: (a) ficam para trás, como `migrador.md` já diz;
  (b) a `video_destaque` migra, para um futuro destaque de vídeos por seção.
  Recomendação: (a).
  Decisão (2026-12-05, todas na recomendação): (a).
- D10. Crédito da imagem no destaque principal (CMS-CAP-031). Hoje aparece sobre a imagem.
  Opções: (a) aparece, discreto, junto do título; (b) não aparece na capa, só na notícia.
  Recomendação: (a).
  Decisão (2026-12-05, todas na recomendação): (a).

- D11. A capa repensada. Pedido do responsável (2026-12-11): uma capa que cative, limpa e serena,
  com critérios de design de uma câmara municipal, com a foto da fachada como inspiração. Opções
  para a abertura: (a) a casa e a pesquisa: a foto e o campo de pesquisa abrem, depois o Acesso
  Rápido e os destaques, o primeiro grande e os outros em lista; a transmissão ao vivo sobe para o
  começo quando há; (b) a notícia principal abre, e a foto vai para o fim, com endereço e horário.
  Recomendação: (a): a abertura não depende da foto do dia, e quem vem com uma tarefa a resolve na
  primeira tela. Decisão (2026-12-11): (a). Revê a D3, que tinha escolhido a faixa que rola de lado.

- D12. O recorte da foto. Pedido do responsável (2026-12-11): usar a foto recortada em panorama, sem a
  maior parte do piso, e reprojetar o que a usa. Na implementação, a foto ocupa dois terços da
  abertura, em vez de três quintos, com a altura que a proporção dela pede, e o Acesso Rápido sobe;
  as aletas passaram de quatro para três, para nenhuma cortar o letreiro; e a paleta da vitrine
  mostra o panorama inteiro.
- D13. O encaixe do destaque grande (CMS-CAP-031). Pedido do responsável (2026-12-12): a notícia
  principal sempre enquadrada no espaço da lista ao lado, com o mesmo espaço nos dois sentidos. Em
  vez de medir por script, quem cede é a foto, que preenche a sobra. O preço é a foto da principal
  mudar de proporção conforme os textos da lista. Revista pela D15.
- D14. A zona azul da capa (CMS-CAP-031 e 034). Pedido do responsável (2026-12-12): um fundo
  diferente para a área dos destaques. Formas testadas: uma caixa na largura do conteúdo e uma faixa
  até as bordas do `v8-main`. Decisão: a faixa, porque na caixa o título e as fotos saíam do
  alinhamento das outras seções. Cores testadas na tela: branco, três tons de areia, azuis, verde e a
  cor profunda. Decisão: a cor profunda, com a letra branca. A recomendação era outra, uma areia mais
  clara, porque o azul competiria com a tarja do ao vivo, que abria a capa; o responsável resolveu a
  disputa juntando os dois: a transmissão desce para depois do Acesso Rápido (revê a D11) e, quando
  aparece, forma com os destaques uma zona só.
- D15. A grade dos destaques (CMS-CAP-031). Pedido do responsável (2026-12-12), com a captura da
  capa de outra câmara como exemplo só da grade: a principal na largura toda, texto à esquerda e foto
  à direita, e as demais numa fileira embaixo. A cor e as fontes não mudam. O número de notícias da
  fileira varia de três a cinco, e ela sempre ocupa a largura toda: o número de colunas sai da
  contagem dos itens, só com CSS. Revê a D13: a foto da principal volta a ter proporção fixa, e fica
  da D13 o espaço igual nos dois sentidos. O crédito e a descrição, que o exemplo não mostra na
  fileira, continuam. O link para todas as notícias, que o exemplo tem, não entrou.
- D16. Títulos, data e letra da capa (CMS-CAP-031 e 035). Pedidos do responsável (2026-12-12), vendo a
  tela: os títulos dos blocos em 2rem, com um fio adequado a cada bloco, menos o do Acesso Rápido; a
  data antes do título da notícia, como no exemplo da D15; na principal, o texto centralizado na
  altura da foto e 20% maior; e, quando a grade vira uma coluna, um fio entre a principal e as demais.
- D17. As Notícias Institucionais fora da capa (CMS-CAP-032 e 034). Pedido do responsável
  (2026-12-12): tirar o bloco da capa sem excluir a funcionalidade. O bloco ganha a marca `ATIVO`,
  no código; o destaque continua copiado, e a vitrine continua a mostrar o bloco.
- D18. O link para todas as notícias (CMS-CAP-031). Pedido do responsável (2026-12-12): o mesmo da TV
  Câmara, na linha do título. O endereço é fixo, o mesmo nos dois portais. Revê o fim da D15.
- D19. A letra aumentada na capa (CMS-CAP-048). Na checagem geral (2026-12-12), com a letra em 150%, as
  grades continuavam com as colunas da tela larga, e os textos estouravam: o `rem` da consulta de
  mídia não cresce com a letra. A capa virou um contêiner, cuja consulta cresce, e as duas valem
  juntas.
- D20. A abertura em monitor grande (CMS-CAP-049). Pedido do responsável (2026-12-13): com a janela
  maior que o site, o texto ficava na margem do conteúdo e a foto, na borda da janela, e a abertura
  parecia torta. Formas testadas na tela: a foto contida, com a sobra em branco, na cor do fundo, em
  areia ou em azul; contida, com a própria foto desfocada ao fundo; contida, dissolvida no branco; e de
  ponta a ponta, com o texto num vidro fosco. Decisão: a mistura da desfocada com a dissolvida, com
  desfoque de 15px, véu de 50% e de 65% atrás do texto e borda de 10rem, valores escolhidos por ele na
  prévia. O efeito nasceu para a janela maior que o site e, a pedido dele, vale em toda tela larga.

## Fora do escopo

- Notícias dos parlamentares, vídeos, transmissão ao vivo e sessões, que vêm nas partes
  seguintes.
- O popup, que não será migrado (D7).
- Edição dos destaques e escolha de páginas pela redação.
- Compartilhamento e endereço curto.
- Cache da capa e teste de carga.
- Destaque de vídeos por seção.
