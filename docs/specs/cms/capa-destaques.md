# CMS: capa, destaques

Status: desejado
Última verificação: 2026-11-30 (commit `cffd3833e`)
Código principal: a criar
Testes: a criar

Esta é a mini-spec da parte E1 do `roteiro.md`. No portal atual, a capa abre com um carrossel
de notícias principais e, mais abaixo, tem o quadro "Notícias Institucionais". As duas listas
são escolhidas à mão pela redação, em caixas de publicação. No `cms` a caixa vira destaque: uma
lista nomeada e ordenada de páginas (`modelo.md`, CMS-MOD-080 e 081). Esta parte cria o
destaque, copia as caixas que alguma tela lê e mostra, na raiz do v8, a capa com os dois blocos
de destaque. Os demais blocos da capa entram nas partes deles: Acesso Rápido (D17), notícias
dos parlamentares (E2), vídeos (E3), sessões (E4) e popups (E5).

As regras gerais estão em `modelo.md`, CMS-MOD-080 e 081, em `servicos.md`, CMS-SRV-039, 059 e
060, e em `migrador.md`, CMS-MIG-100. As do cartão de notícia estão em `listagem.md`. Os
números vêm de medição feita em 2026-11-30 no banco de desenvolvimento, com a sessão em somente
leitura.

## O que os dados mostram

O sigad tem 9 caixas de publicação e 16 relações com documentos:

| Chave | Caixas | Documentos | Quem lê |
| --- | --- | --- | --- |
| `noticias_destaque` | 1 | 5 | O carrossel da capa |
| `noticias_secundarias` | 1 | 8 | "Notícias Institucionais", na capa |
| `popup_destaque` | 1, da classe `popup` | 0 | O popup, em toda página |
| `video_destaque` | 5, uma por classe sob `old` | 0 | O carrossel da galeria de vídeos |
| `folder_noticias` | 1, da classe `noticias` | 3 | Nenhuma tela |

Os 13 documentos das duas caixas da capa são notícias públicas, com data de publicação e com
imagem, e todos já estão no `cms` como páginas que o anônimo lê. Nenhum está nas duas caixas. A
ordem é guardada de mil em mil.

A capa de hoje mostra, de cada destaque principal, a primeira imagem da notícia em largura
grande, o crédito da imagem, o título, que é o link, e a descrição. Nas notícias institucionais
mostra a imagem, o crédito, o título, a descrição e os botões de compartilhar. A caixa não
confere visibilidade, data nem a marca de listagem: mostra o que a redação pôs nela.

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
- Fica para depois: os demais blocos da capa (D17, E2 a E5); a tela do popup (E5); a edição
  dos destaques pela redação (F3); o compartilhamento (F7); o cache da capa para a virada de
  leitura (F2); o destaque de vídeos por seção, que hoje está vazio.

## Regras

### Model

- CMS-CAP-001 [desejado] O destaque tem uma chave textual única, pela qual o código o acha, e um
  título. O item de destaque aponta um destaque e uma página e tem a ordem dele.
  Evidência: a criar.
- CMS-CAP-002 [desejado] O banco garante que a mesma página não entra duas vezes no mesmo
  destaque e que a ordem é única dentro dele (`modelo.md`, CMS-MOD-081). Evidência: a criar.
- CMS-CAP-003 [desejado] Apagar a página apaga os itens de destaque dela; apagar o destaque
  apaga os itens dele e nenhuma página (`servicos.md`, CMS-SRV-060). Evidência: a criar.

### Cópia

- CMS-CAP-010 [desejado] A caixa de publicação cuja chave está numa lista fechada, a das chaves
  que alguma tela do `cms` lê, vira destaque com a mesma chave e o nome da caixa como título.
  A lista tem `noticias_destaque`, `noticias_secundarias` e `popup_destaque`. As demais caixas
  não migram (`migrador.md`, CMS-MIG-100). Evidência: a criar.
- CMS-CAP-011 [desejado] Cada documento da caixa vira item do destaque, apontando a página dele,
  na ordem da caixa, renumerada de um em um. O documento que não é página do `cms` não vira
  item e sai como divergência. Evidência: a criar.
- CMS-CAP-012 [desejado] O documento da caixa que não é público vira item do mesmo jeito: quem
  decide se ele aparece é a leitura da página (CMS-CAP-020). Evidência: a criar.
- CMS-CAP-013 [desejado] Os destaques são copiados numa segunda passada, depois das páginas, e
  todos são examinados a cada execução sem recorte. O item que saiu da caixa é apagado; o
  destaque cuja caixa sumiu fica, vazio, e sai como divergência. Com a exclusão por ausência
  retida, nada deles é apagado. Evidência: a criar.
- CMS-CAP-014 [desejado] A segunda execução sem mudança na origem não grava nada dos destaques.
  Evidência: a criar.

### Leitura

- CMS-CAP-020 [desejado] O destaque entrega só os itens de página que o usuário lê e que tem
  endereço, na ordem dele (`servicos.md`, CMS-SRV-039). A página sem a marca de aparecer nas
  listagens entra: o destaque é escolha da redação. Evidência: a criar.
- CMS-CAP-021 [desejado] A tela pede no máximo 12 itens de cada destaque. O destaque que não
  existe, ou sem item que o usuário leia, é tratado como vazio, sem erro. Evidência: a criar.

### Tela da capa

- CMS-CAP-030 [desejado] Com a troca de portal ligada e o tipo da capa ligado, a raiz do portal
  abre a capa do `cms` no v8. Com o tipo desligado, ou se a capa falhar, responde a página
  "Início" de hoje. A rota e o nome dela não mudam, e a raiz sem a troca de portal continua
  sendo a capa do portal atual. Evidência: a criar.
- CMS-CAP-031 [desejado] O primeiro bloco da capa é o dos destaques principais, do destaque
  `noticias_destaque`: de cada um, a primeira imagem da página, o crédito dela, o título, que é
  o link para a página, e a descrição, sem marcação. O bloco sem item não aparece.
  Evidência: a criar.
- CMS-CAP-032 [desejado] O bloco "Notícias Institucionais" vem do destaque
  `noticias_secundarias`, com o cartão da listagem de seção: imagem, título, que é o link, e
  descrição sem marcação (`listagem.md`, CMS-LIS-021). Não mostra data nem parlamentares, como
  hoje. O bloco sem item não aparece. Evidência: a criar.
- CMS-CAP-033 [desejado] A página destacada que não tem imagem aparece só com o texto.
  Evidência: a criar.
- CMS-CAP-034 [desejado] A capa só tem os blocos que já existem no `cms`. O bloco de uma parte
  ainda não feita não aparece, nem como espaço vazio; cada parte seguinte acrescenta o dela à
  moldura, na ordem da capa de hoje: destaques principais e sessões, Acesso Rápido, transmissão
  ao vivo, vídeos, notícias institucionais e notícias dos parlamentares. Evidência: a criar.
- CMS-CAP-035 [desejado] A capa tem um título de primeiro nível, o nome da casa, e cada bloco,
  um título de segundo nível. A trilha tem só o Início, sem link. Evidência: a criar.

## Requisitos de segurança

Modelagem feita em 2026-11-30 sobre a raiz, a cópia e a API, pelos sete itens da varredura de
`docs/specs/README.md`.

- CMS-CAP-040 [desejado] As páginas dos destaques são buscadas pelo serviço da página, com o
  usuário da requisição. A página que deixou de ser pública, ou que saiu do prazo de
  publicação, some da capa de quem não a lê, sem depender de nova cópia nem de a redação tirá-la
  do destaque. Item da varredura: 1. Evidência: a criar.
- CMS-CAP-041 [desejado] Na API, o destaque e o item não são públicos: seguem a regra dos
  demais registros do `cms`, e o item só sai para quem lê a página dele (`api-acesso.md`).
  Item da varredura: 1. Evidência: a criar.
- CMS-CAP-042 [desejado] A capa não mostra quem criou ou alterou a página nem o destaque, nem o
  caminho do arquivo da imagem. Do destaque não sai a chave. Item da varredura: 2.
  Evidência: a criar.
- CMS-CAP-043 [desejado] A tela da capa não lê parâmetro nenhum da requisição: qualquer query
  é ignorada. O endereço da imagem e o do link são montados dos caminhos gravados.
  Item da varredura: 3. Evidência: a criar.
- CMS-CAP-044 [desejado] Título e crédito saem com escape, e a descrição, como texto sem
  marcação. Nenhum HTML de conteúdo é montado por script. Item da varredura: 4.
  Evidência: a criar.
- CMS-CAP-045 [desejado] A resposta da capa para o anônimo não leva nada de um usuário, e a de
  quem entrou é privada. Item da varredura: 5. Evidência: a criar.
- CMS-CAP-046 [desejado] A capa faz um número fixo de consultas, qualquer que seja o número de
  itens dos destaques, nunca lê mais de 12 itens por destaque e não faz requisição a outra
  origem. A imagem continua sendo entregue pelo portal atual até a D23. Itens da varredura: 6
  e 7. Evidência: a criar.

## Desenho

| Peça | Onde | Padrão | Papel |
| --- | --- | --- | --- |
| `Destaque`, `ItemDeDestaque` | models | | A lista nomeada e os itens, com as restrições no banco (migration) |
| `ServicoDoDestaque`, `ServicoDoItemDeDestaque` | serviços | Template Method | O contrato de leitura: o destaque é lido por qualquer pessoa; o item, pela página |
| `ChavesDeDestaque` | migrador | Specification | A lista fechada das chaves que migram |
| `TransformadorDeDestaques` | migrador | Strategy | Das caixas e relações para as projeções de destaque e de item |
| `ProjecaoDeDestaque`, `ProjecaoDeItemDeDestaque` | migrador | Value Object | O que seria gravado, com digital |
| Destaques no `GravadorDoDestino` e no `MigradorDoSigad` | migrador | | Segunda passada, com a mesma regra de exclusão das navegações |
| `ItensDoDestaque` | serviços | Query Object | Os itens de um destaque cujas páginas o usuário lê, na ordem, com teto |
| `CartaoDeDestaque`, `CapaPronta` | serviços | Value Object | Os dados prontos para o template |
| `BlocoDaCapa` | serviços | Strategy | O contrato de um bloco: nome, ordem e os dados dele para o usuário; D17 e E2 a E5 acrescentam os seus |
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

## Riscos de segurança

Nenhum: a parte só lê o legado (2026-11-30).

## Dúvidas

- D1. Quando a raiz do v8 passa a mostrar a capa (CMS-CAP-030 e 034). Opções: (a) logo depois
  da aprovação desta parte, só com os dois blocos de destaque, e cada parte seguinte acrescenta
  o bloco dela; (b) só quando D17 e E2 a E5 estiverem prontas, e até lá a raiz continua na
  página "Início". Recomendação: (a): o v8 só aparece com o cookie, e ver a capa crescer ajuda a
  aprovar cada bloco.
- D2. Blocos que ainda não existem (CMS-CAP-034). Opções: (a) não aparecem; (b) aparecem como
  um quadro com o título e um link para a tela do portal atual. Recomendação: (a).
- D3. Carrossel dos destaques principais (CMS-CAP-031). Hoje troca sozinho a cada 7 segundos.
  Opções: (a) sem script: uma faixa que rola de lado, com encaixe por item, o primeiro destaque
  à vista e os demais ao alcance do dedo, do teclado e da barra de rolagem; (b) uma ilha Vue com
  troca automática, pausa e indicadores, recebendo os dados do Django; (c) o primeiro destaque
  grande e os outros numa lista ao lado, sem carrossel. Recomendação: (a) agora, com a ilha
  deixada para o trabalho de frontend do v8, como o visualizador de imagens.
- D4. Cache da capa. Hoje a capa fica 7 dias em cache, derrubado a cada gravação de documento.
  Opções: (a) sem cache nesta parte: a capa do `cms` faz um número fixo e pequeno de consultas,
  e o cache com a geração do conteúdo na chave entra na preparação da virada de leitura (F2);
  (b) já com cache por geração do conteúdo, separado para anônimo e para quem entrou.
  Recomendação: (a).
- D5. Quantos itens a capa mostra (CMS-CAP-021). Hoje mostra todos os da caixa, 5 e 8. Opções:
  (a) todos, até um teto de 12 por destaque; (b) números fixos, 5 principais e 8
  institucionais; (c) sem teto. Recomendação: (a).
- D6. Página destacada sem a marca de aparecer nas listagens (CMS-CAP-020). Opções: (a) entra:
  o destaque é escolha da redação, e só a leitura da página decide; (b) fica de fora, como nas
  listagens. Recomendação: (a).
- D7. A caixa `popup_destaque`, vazia hoje (CMS-CAP-010). Opções: (a) já é copiada como
  destaque nesta parte, e a E5 faz só a tela; (b) entra na lista de chaves na E5.
  Recomendação: (a): o model e a cópia são os mesmos.
- D8. O quadro "Soluções de Terceiros", com três links fixos para serviços de fora, que não tem
  parte no roteiro. Opções: (a) fica fora da capa do `cms` até virar conteúdo que a redação
  mantenha, como uma navegação de atalhos; (b) é copiado como HTML fixo no template da capa;
  (c) deixa de existir. Recomendação: (a), a decidir com o responsável junto com a D17.
  Decisão (2026-12-04, com a D8 de `acesso-rapido.md`): (a).
- D9. As caixas que não migram: as cinco `video_destaque`, vazias, e a `folder_noticias`, que
  nenhuma tela lê (`dados.md`, D8). Opções: (a) ficam para trás, como `migrador.md` já diz;
  (b) a `video_destaque` migra, para um futuro destaque de vídeos por seção.
  Recomendação: (a).
- D10. Crédito da imagem no destaque principal (CMS-CAP-031). Hoje aparece sobre a imagem.
  Opções: (a) aparece, discreto, junto do título; (b) não aparece na capa, só na notícia.
  Recomendação: (a).

## Fora do escopo

- Notícias dos parlamentares, vídeos, transmissão ao vivo, sessões, Acesso Rápido e popups.
- Edição dos destaques e escolha de páginas pela redação.
- Compartilhamento e endereço curto.
- Cache da capa e teste de carga.
- Destaque de vídeos por seção.
