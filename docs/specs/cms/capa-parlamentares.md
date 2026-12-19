# CMS: capa, notícias dos parlamentares

Status: implementado; aprovado pelo responsável em 2026-12-05. As dúvidas foram decididas no
mesmo dia, todas na recomendação
Última verificação: 2026-12-12 (branch `v8-capa-recorte`, sobre o commit `d7cfec334`)
Código principal: `cmj/cms/services/s_capa.py`, `cmj/cms/conferencia/capa.py`,
`_templates/v8/v8/partials/cms/capa/noticias-parlamentares.html`
Testes: `cmj/cms/tests/test_capa_parlamentares.py`
Quando ler: Antes de mexer no bloco das notícias dos parlamentares na capa.

Esta é a mini-spec da parte E2 do `roteiro.md`. No portal atual, a capa tem, ao lado das
"Notícias Institucionais", o quadro "Notícias Parlamentares": a notícia mais nova de cada
parlamentar em exercício. Ninguém escolhe essas notícias: a lista sai de uma regra sobre as
notícias ligadas aos parlamentares. No `cms` as notícias e as ligações com os parlamentares já
existem (`noticia.md`, D1), e a capa já tem a moldura e o registro de blocos
(`capa-destaques.md`, CMS-CAP-034). Esta parte acrescenta o bloco, sem cópia nova e sem model
novo.

As regras da moldura da capa estão em `capa-destaques.md`; as do cartão de notícia, em
`listagem.md`; as do parlamentar ligado à notícia, em `noticia.md`, CMS-NOT-012; as da página do
parlamentar, em `parlamentar.md`. Os números vêm de medição feita em 2026-12-05 no banco de
desenvolvimento, com a sessão em somente leitura, e o comportamento de hoje, da leitura do
código do portal atual.

## Como é hoje

O quadro é montado por `get_noticias_dos_parlamentares`
(`cmj/sigad/views.py::PaginaInicialView.get_noticias_dos_parlamentares`) e desenhado por
`_templates/v2018/path/pagina_inicial_noticia_parlamentares.html`. A regra:

- a legislatura atual é a que tem o ano corrente entre o ano de início e o de fim;
- entram as notícias públicas, com a marca de aparecer nas listagens, ligadas a um parlamentar
  só, que esteja ativo no cadastro e tenha mandato na legislatura atual, publicadas desde 60
  dias antes do início dela;
- de cada parlamentar, só a mais nova; a lista vai da publicação mais nova para a mais antiga,
  sem teto.

Cada cartão mostra a data de publicação, a fotografia do parlamentar, recortada pela marcação
do cadastro, e o nome dele, os dois com link para a página do parlamentar, o título, com link
para o endereço alternativo da notícia sob a página do parlamentar
(`parlamentar.md`, CMS-PAR-003), e a descrição como HTML. Não mostra a imagem da notícia. Em
tela larga, o quadro fica lado a lado com as "Notícias Institucionais", em duas colunas
(`_templates/v2018/path/pagina_inicial_parte3.html`). Fica no fragmento da capa em cache de
7 dias, e a miniatura recortada é gerada na primeira exibição.

## O que os dados mostram

| Medida | Quantidade |
| --- | --- |
| Legislatura atual | a 21ª, de 2025-01-01 a 2028-12-31; a janela começa em 2024-11-02 |
| Parlamentares ativos, todos com mandato na legislatura atual | 10 |
| Desses, com fotografia e com página que o anônimo lê | 10 e 10 |
| Notícias públicas no `cms` ligadas a um parlamentar só | 8.189 |
| Dessas, publicadas dentro da janela | 881 |
| Notícias da janela ligadas a mais de um parlamentar | 34 |
| Cartões no quadro de hoje | 10 |

Nove dos cartões de hoje são de notícias publicadas entre 2026-11-17 e 2026-12-04; o décimo,
de 2026-02-13. A mesma regra aplicada às páginas do `cms` dá as mesmas 10 notícias, na mesma
ordem, e todas têm a marca de aparecer nas listagens. Se entrassem também as notícias de mais de
um parlamentar, 2 dos 10 cartões mudariam.

## Escopo

- App que recebe o código: `cmj.cms`. A escolha das notícias e o bloco ficam em serviços; o
  desenho, num parcial da pasta da capa, em `_templates/v8/v8/partials/cms/capa/`.
- Pontos de entrada: nenhum novo. O bloco aparece na raiz do portal com a troca de portal
  ligada, pela tela da capa da E1.
- Legado tocado: `_frontend/v8/src/css/temas/oficial/elementos.css` (os blocos da capa uns sob os
  outros, D5) e `_frontend/v8/src/css/temas/oficial/capa.css` (o cartão e as fileiras do bloco,
  D7), que pedem rebuild do v8. O sigad e o cadastro de parlamentares são só lidos.
- O migrador não muda, e não há migration.
- Fica para depois: os demais blocos da capa (E3 a E5); o compartilhamento (F7); o cache da capa
  (F2).

## Regras

### Escolha das notícias

- CMS-CPL-001 [implementado] A legislatura atual é a do cadastro do sistema legislativo cujo período
  contém o dia de hoje. Sem legislatura atual, o bloco não aparece. Evidência:
  `cmj/cms/services/s_capa.py::LegislaturaAtual`.
- CMS-CPL-002 [implementado] Entram os parlamentares ativos no cadastro que têm mandato na
  legislatura atual, lidos a cada requisição: o `cms` não guarda cópia deles.
  Evidência: `cmj/cms/services/s_capa.py::NoticiasDosParlamentares.de`.
- CMS-CPL-003 [implementado] Entram as páginas do tipo notícia, de qualquer seção, ligadas a um
  parlamentar só (D1), que o usuário lê (D4), que têm endereço e a marca de aparecer nas
  listagens, publicadas desde 60 dias antes do início da legislatura atual (D6).
  Evidência: `cmj/cms/services/s_capa.py::NoticiasDosParlamentares.de`.
- CMS-CPL-004 [implementado] De cada parlamentar entra só a notícia mais nova. A lista vai da
  publicação mais nova para a mais antiga, com o número da página como desempate, e tem no
  máximo 24 cartões. Evidência: `cmj/cms/services/s_capa.py::NoticiasDosParlamentares`,
  `cmj/cms/services/s_capa.py::NoticiasDosParlamentares.de`.
- CMS-CPL-005 [implementado] Sem nenhuma notícia para o usuário, o bloco não aparece, nem como
  espaço vazio (`capa-destaques.md`, CMS-CAP-034). Evidência:
  `cmj/cms/services/s_capa.py::DestaquePronto`, `cmj/cms/services/s_capa.py::MontadorDaCapa`.
- CMS-CPL-006 [implementado] A Mesa atual é a composição cadastrada na sessão legislativa ordinária
  cujo período contém o dia de hoje. A ordem é a dos cargos: primeiro o que tem a marca de
  presidente e depois os outros, na ordem do cadastro de cargos; quem ocupa mais de um fica com o
  primeiro. Sem composição cadastrada, ninguém é da Mesa, e todos aparecem juntos: a da sessão
  anterior não vale (D8). Evidência: `cmj/cms/services/s_capa.py::MesaAtual`.

### Bloco na capa

- CMS-CPL-010 [implementado] O bloco "Notícias Parlamentares" é registrado entre os blocos da capa,
  logo antes das "Notícias Institucionais" (`capa-destaques.md`, CMS-CAP-034), com título de
  segundo nível. Evidência: `cmj/cms/services/s_capa.py::BlocoDeNoticiasDosParlamentares`, `cmj/cms/services/s_capa.py::BlocosDaCapa.todos`, `_templates/v8/v8/partials/cms/capa/noticias-parlamentares.html:3`.
- CMS-CPL-011 [implementado] Cada cartão mostra o retrato e o nome parlamentar, com link para a
  página do parlamentar quando o usuário a lê (`noticia.md`, CMS-NOT-012), o cargo na Mesa, quando
  há, o título, com título de terceiro nível e link para o endereço canônico da notícia (D3), a
  descrição sem marcação e a data de publicação. Não mostra a imagem da notícia (D2). O retrato é a
  fotografia com o recorte do cadastro, em 512 px, fora da regra do avatar (D7); o parlamentar sem
  fotografia aparece com as iniciais. Evidência: `cmj/cms/services/s_capa.py::FonteDoRetrato`, `cmj/cms/services/s_capa.py::BlocoDeNoticiasDosParlamentares.cartoes`, `_templates/v8/v8/partials/cms/cartao_do_parlamentar.html:4`, `_templates/v8/v8/partials/cms/cartao_do_parlamentar.html:7`.
- CMS-CPL-012 [implementado] A notícia restrita aparece marcada como restrita para quem a lê
  (`listagem.md`, CMS-LIS-022; D4). Evidência: `_templates/v8/v8/partials/cms/cartao_do_parlamentar.html:3`, `_templates/v8/v8/partials/cms/cartao_do_parlamentar.html:9`.
- CMS-CPL-013 [implementado] O bloco ocupa a largura toda da capa, como os outros (D5).
  Evidência: `_frontend/v8/src/css/temas/oficial/elementos.css:388`.
- CMS-CPL-014 [implementado] Quem está na Mesa atual (CMS-CPL-006) vem na primeira fileira, na ordem
  dela; os demais vêm embaixo, da notícia mais nova para a mais antiga (D7). Os cartões não têm
  borda, e as fileiras são sempre cheias:
  - a partir de 64rem, a Mesa inteira fica na mesma fileira, e o presidente ocupa duas colunas, com o
    retrato ao lado do texto e letra maior. Os demais fecham fileiras de três e de quatro, nunca mais
    de quatro, as de três primeiro: com sete, três e quatro;
  - de 40rem a 64rem, o presidente ocupa a linha toda, e os outros da Mesa, dois a dois; os demais,
    em fileiras de dois e de três, as de dois primeiro;
  - abaixo de 40rem, um cartão por linha, com o retrato do presidente em cima do texto;
  - fora do presidente, o cartão estreito tem o retrato, deitado, em cima do texto, e o largo, ao
    lado, que preenche a altura.

  Evidência: `cmj/cms/services/s_capa.py::BlocoDeNoticiasDosParlamentares.dados`, `_templates/v8/v8/partials/cms/capa/noticias-parlamentares.html:4`, `_frontend/v8/src/css/temas/oficial/capa.css:761`.

### Conferência

- CMS-CPL-020 [implementado] A camada `capa` do `cms_conferir` compara a lista do quadro do portal
  atual com a do bloco do `cms` para o anônimo, na mesma ordem, pela origem das páginas, e,
  com o tipo da capa ligado no servidor, confere que a tela mostra os mesmos títulos, com os da
  Mesa primeiro.
  Evidência: `cmj/cms/conferencia/capa.py::ConferidorDaCapa._parlamentares`,
  `cmj/cms/conferencia/capa.py::ConferidorDaCapa._tela`.

## Requisitos de segurança

Modelagem feita em 2026-12-05 sobre o bloco, pelos sete itens da varredura de
`docs/specs/README.md`.

- CMS-CPL-040 [implementado] As notícias são buscadas pelo serviço da página, com o usuário da
  requisição, e a página do parlamentar, pelo serviço da seção: a notícia que deixou de ser
  lida some do bloco sem cópia nova, e o link do parlamentar só sai para quem lê a página
  dele. Item da varredura: 1. Evidência: `cmj/cms/services/s_capa.py::NoticiasDosParlamentares.de`,
  `cmj/cms/services/s_noticia.py::LigacoesDaPagina.parlamentares_de`.
- CMS-CPL-041 [implementado] Do cadastro saem para o template só o nome parlamentar, a fotografia e
  o cargo na Mesa atual, que é público. A situação, o mandato e a legislatura servem só à escolha e
  não chegam ao template; nenhum outro campo do cadastro é lido. Item da varredura: 2. Evidência: `cmj/cms/services/s_noticia.py::ParlamentarLigado`, `cmj/cms/services/s_noticia.py::LigacoesDaPagina.parlamentares_de`, `cmj/cms/services/s_capa.py::MesaAtual`.
- CMS-CPL-042 [implementado] O bloco não lê parâmetro nenhum da requisição. O endereço da notícia e
  o da página do parlamentar vêm dos caminhos gravados no `cms`. Item da varredura: 3.
  Evidência: `cmj/cms/services/s_capa.py::BlocoDeNoticiasDosParlamentares`,
  `cmj/cms/views/v_capa.py::CapaDoCmsView`.
- CMS-CPL-043 [implementado] Título e nome saem com escape, e a descrição, como texto sem marcação:
  hoje ela sai como HTML. Nenhum HTML de conteúdo é montado por script. Item da varredura: 4.
  Evidência: `cmj/cms/services/s_capa.py::BlocoDeNoticiasDosParlamentares.cartoes`,
  `_templates/v8/v8/partials/cms/cartao_do_parlamentar.html:8`.
- CMS-CPL-044 [implementado] A resposta da capa para o anônimo não leva nada de um usuário, e a de
  quem entrou é privada (`capa-destaques.md`, CMS-CAP-045). Item da varredura: 5.
  Evidência: `cmj/cms/views/v_capa.py::CapaDoCmsView`.
- CMS-CPL-045 [implementado] O bloco faz um número fixo de consultas, qualquer que seja o número de
  parlamentares e de notícias, nunca monta mais de 24 cartões, não gera miniatura ao montar a
  página e não faz requisição a outra origem. A fotografia é a variação recortada de 512 px da API,
  gerada uma vez por parlamentar e guardada (`docs/specs/v8/avatar.md`, V8-AVT-043), e o navegador
  só a pede perto de aparecer. Itens da varredura: 6 e 7. Evidência:
  `cmj/cms/services/s_capa.py::BlocoDeNoticiasDosParlamentares.dados`,
  `cmj/cms/services/s_capa.py::BlocoDeNoticiasDosParlamentares.cartoes`.

## Desenho

| Peça | Onde | Padrão | Papel |
| --- | --- | --- | --- |
| `LegislaturaAtual` | serviços | Repository | Lê do cadastro a legislatura que contém o dia de hoje, com o relógio recebido no construtor |
| `NoticiasDosParlamentares` | serviços | Query Object | A escolha das notícias (CMS-CPL-002 a 004), numa consulta só, com uma por parlamentar e o teto |
| `BlocoDeNoticiasDosParlamentares` | serviços | Strategy | Um `BlocoDaCapa`: nome, ordem logo antes das "Notícias Institucionais" e os cartões, que estendem o `CartaoDeNoticia` da listagem e os parlamentares ligados de `LigacoesDaPagina`; devolve `NoticiasProntas`, falso quando vazio |
| `MesaAtual`, `CargoNaMesa` | serviços | Repository, Value Object | Quem ocupa a Mesa hoje, na ordem dela (CMS-CPL-006), com o relógio recebido no construtor |
| `FonteDoRetrato` | serviços | Strategy | A fotografia recortada no tamanho do cartão, injetada em `LigacoesDaPagina` |
| `NoticiaDoParlamentar`, `NoticiasProntas` | serviços | Value Object | O cartão com o cargo, e os dois grupos, a Mesa e os demais |
| `BlocosDaCapa.padrao()` | serviços | Registry | Ganha o bloco novo |
| `partials/cms/capa/noticias-parlamentares.html`, `partials/cms/cartao_do_parlamentar.html` | templates | | O desenho do bloco e o do cartão |
| `ConferidorDaCapa` | conferência | | Ganha a comparação do bloco (CMS-CPL-020) |

Sem componente Vue: o bloco é HTML do Django (`roteiro.md`, CMS-ROT-015 a 017).

## Diferenças esperadas na conferência

- O link do título é o endereço canônico da notícia, e não o endereço sob a página do
  parlamentar, que no v8 redireciona para ele (D3).
- A descrição sai sem marcação.
- A fotografia é o retrato do cartão: o recorte do cadastro, como hoje, em 512 px, fora da regra do
  avatar do v8 (CMS-CPL-011, D7); o parlamentar sem fotografia aparece com as iniciais.
- Na tela, quem está na Mesa atual vem na primeira fileira (CMS-CPL-014). A comparação das listas
  continua na ordem da publicação (CMS-CPL-020).
- Quem lê restritas pode ver, de um parlamentar, uma notícia restrita mais nova que a pública
  (D4). O anônimo vê a mesma lista de hoje.
- Duas notícias do mesmo instante podem trocar de lugar: hoje a ordem entre elas não é fixa.
  Por isso a conferência ordena os dois lados pela publicação e, no empate, pela origem.

Conferência em desenvolvimento, em 2026-12-05 (`cms_conferir --camada capa`, no servidor do
compose): as 10 notícias do quadro do portal atual são as 10 do bloco do `cms`, e a tela mostra
os mesmos 10 títulos; nenhuma diferença. Prints em 1280 e 390 de largura: em 1280 as duas
colunas ficam lado a lado, com 604 px cada; em 390, uma sob a outra.

Decisões tomadas na implementação, em 2026-12-05, pela opção que seria a recomendada. As duas
primeiras foram revistas pela D7, em 2026-12-12: o bloco devolve `NoticiasProntas`, com a Mesa e
os demais; o cartão tem parcial próprio (`cartao_do_parlamentar.html`); e as fileiras ficam no
`capa.css`, com consultas de mídia e de contêiner (CMS-CPL-014). Da segunda, continua valendo o
espaço entre os blocos no espaçamento da grade.

- O bloco devolve o mesmo valor pronto dos destaques da E1 (`DestaquePronto`, título e
  cartões) e monta cada cartão com o `CartaoDeNoticia` da listagem; o parcial reaproveita o
  cartão (`data-cms="cartao"`) e o parcial dos parlamentares ligados da notícia. O CSS novo é
  só a grade da capa.
- A grade da capa não usa consulta de mídia, como o resto do `elementos.css`: no máximo duas
  colunas, e o espaço entre os blocos passou da margem de cada um para o espaçamento da grade,
  com a mesma medida.
- O portal atual também deixa de fora a notícia sem a marca de aparecer nas listagens: sem
  usuário, a consulta de notícias dele filtra a marca. A primeira versão desta spec dizia o
  contrário e foi corrigida com o teste da conferência.

## Riscos de segurança

Nenhum novo: a parte só lê o legado. Os dois riscos do quadro de hoje, a descrição como HTML e a
miniatura gerada na primeira exibição, já estão no levantamento da capa e não passam para o
`cms` (CMS-CPL-043 e 045).

## Dúvidas

- D1. Quais notícias entram (CMS-CPL-003). Opções: (a) só as ligadas a um parlamentar só, como
  hoje; (b) também as ligadas a mais de um parlamentar, e a mesma notícia pode aparecer em mais
  de um cartão. Hoje 34 notícias da janela têm mais de um parlamentar, e com elas 2 dos 10
  cartões mudariam. Recomendação: (a).
  Decisão (2026-12-05, todas na recomendação): (a).
- D2. O que o cartão mostra (CMS-CPL-011). Opções: (a) como hoje: fotografia e nome do
  parlamentar, data, título e descrição, sem a imagem da notícia; (b) o cartão da listagem
  (`listagem.md`, CMS-LIS-021), com a primeira imagem da notícia, o que põe mais 10 imagens na
  capa. Recomendação: (a).
  Decisão (2026-12-05, todas na recomendação): (a).
- D3. Link do título (CMS-CPL-011). Opções: (a) o endereço canônico da notícia, como na lista da
  página do parlamentar (`parlamentar.md`, D3); (b) o endereço sob a página do parlamentar, como
  hoje, que no v8 redireciona para o canônico. Recomendação: (a).
  Decisão (2026-12-05, todas na recomendação): (a).
- D4. Para quem lê restritas (CMS-CPL-003 e 012). Opções: (a) a escolha usa a leitura do
  usuário, como os destaques e a listagem, e a notícia restrita sai marcada; (b) só notícias
  públicas, para todos, como hoje. Recomendação: (a).
  Decisão (2026-12-05, todas na recomendação): (a).
- D5. Disposição (CMS-CPL-013). Opções: (a) lado a lado com as "Notícias Institucionais" em tela
  larga, como hoje, e um sob o outro em tela estreita; (b) um sob o outro sempre. A opção (a)
  pede rebuild do v8. Recomendação: (a).
  Decisão (2026-12-05, todas na recomendação): (a). Revista pelo responsável (2026-12-12), ao ver a
  capa: (b), com as dos parlamentares primeiro.
- D6. Janela de datas (CMS-CPL-003). Hoje um dos 10 cartões é de uma notícia de fevereiro.
  Opções: (a) como hoje, desde 60 dias antes do início da legislatura, o que mantém no bloco
  todo parlamentar que teve notícia na legislatura; (b) só as notícias dos últimos 90 dias, e o
  parlamentar sem notícia recente fica fora do bloco. Recomendação: (a).
  Decisão (2026-12-05, todas na recomendação): (a).
- D7. O desenho do bloco (CMS-CPL-011 e 014). Pedido do responsável (2026-12-12): a Mesa lado a lado
  na primeira fileira, com o presidente em destaque, e os demais embaixo, até quatro por linha; e
  cartões com o retrato grande, a partir de um exemplo, sem bordas, fora da regra do avatar neste
  lugar. O retrato em pé do exemplo deixava o bloco com cerca de 2.000 px; deitado, o rosto continua
  inteiro, e a notícia aparece mais cedo. O encaixe foi pensado para os dez parlamentares de hoje.
  Fora da Mesa, aparece maior quem tem a notícia mais nova, um critério que se reveza sozinho. Com a
  mudança para 13 a 17 parlamentares, daqui a dois anos, a seção será reavaliada. A escolha das
  notícias não mudou: conferida na tela, a D1 foi mantida pelo responsável.
- D8. A virada do ano (CMS-CPL-006). A composição é cadastrada por sessão legislativa: até a nova ser
  cadastrada, a fileira da Mesa não aparece. Alternativa: manter a anterior, que mostraria como atual
  uma Mesa que já não é.

## Fora do escopo

- Vídeos, transmissão ao vivo, sessões e popups (E3 a E5).
- Compartilhamento e endereço curto (F7).
- Cache da capa e teste de carga (F2).
- A lista de parlamentares (era a D14, fora do escopo do `cms`).
