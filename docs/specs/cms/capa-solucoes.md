# CMS: capa, soluções da Câmara e de terceiros

Status: implementado; as duas seções foram pedidas pelo responsável em 2026-12-12. As dúvidas
foram decididas na recomendação e esperam a conferência dele na tela
Última verificação: 2026-12-12 (branch `zoneamento`, sobre o commit `edf7c4198`)
Código principal: `cmj/cms/services/s_capa_solucoes.py`, `cmj/cms/services/s_capa.py`,
`_templates/v8/v8/partials/cms/solucoes.html`, `_frontend/v8/src/css/temas/oficial/capa.css`
Testes: `cmj/cms/tests/test_capa_solucoes.py`
Quando ler: Antes de mexer nas seções "Soluções da Câmara" e "Soluções de Terceiros" da capa.

A capa do v8 termina, antes do rodapé, com duas seções iguais no desenho:

- "Soluções da Câmara": o que a equipe da Câmara fez e que vai além do portal, mas está nele ou
  conversa com ele. Nasceu com duas, o AssinaLegis e as Transferências Federais, e ganhou o
  Zoneamento de Jataí em 2026-12-12. Não existe no portal atual.
- "Soluções de Terceiros": os dois serviços de fora do quadro "Soluções de Terceiros que colaboram
  com a transparência da Câmara de Jataí", que fecha a capa do portal atual. A capa do v8 o tinha
  deixado de fora até ele virar conteúdo mantido pela redação (`capa-destaques.md`, D8, e
  `acesso-rapido.md`, D8).

As regras gerais dos blocos da capa estão em `capa-destaques.md`, CMS-CAP-034, 035 e 048.

## Como é hoje

- O quadro de terceiros é HTML fixo em `_templates/v2018/path/widget__aplicativos_moveis.html`,
  incluído no fim da capa (`_templates/v2018/path/pagina_inicial_parte3.html:19`), depois das
  notícias.
- Portal do Cidadão, do Tribunal de Contas dos Municípios de Goiás: a placa leva ao portal, já
  com o município de Jataí escolhido.
- SPL Câmara, aplicativo de terceiros que usa a API de Dados Abertos da Câmara: a placa leva ao
  site do aplicativo e tem um segundo link, "Baixe o APP", para a instalação, com os ícones das
  duas lojas.
- Os três links abrem na mesma aba. Os dois logotipos têm o mesmo texto alternativo, "Logo SPL".
  O texto do aplicativo diz "é um solução".
- Em tela larga, a placa fica à esquerda e o texto à direita, um serviço abaixo do outro.
- O AssinaLegis é um aplicativo de computador da Câmara, em Java, publicado em repositório
  próprio. Assina PDF com certificado ICP-Brasil, em arquivo ou em token, de dois modos: busca no
  portal, pela API, as proposições à espera de assinatura e as devolve assinadas; ou assina
  arquivos do próprio computador. O portal não tem link para ele.
- As transferências federais são as telas do app `transferegov`, em `/transferencias-federais`. Só
  existem no v8 e exigem a permissão de leitura da transferência
  (`docs/specs/transferegov/telas.md`, TGV-TEL-002).
- O zoneamento é o mapa do app `zoneamento`, em `/zoneamento`. Também só existe no v8 e exige a
  permissão de leitura da zona (`docs/specs/zoneamento/tela.md`, ZON-TEL-080).

## Escopo

- App que recebe o código: `cmj.cms`. Os catálogos e os blocos ficam em
  `cmj/cms/services/s_capa_solucoes.py`; o desenho, num parcial que os dois blocos usam.
- Pontos de entrada: nenhum novo. As seções aparecem na raiz do portal com a troca de portal
  ligada, pela tela da capa (`capa-destaques.md`, CMS-CAP-030).
- Legado tocado: `cmj/cms/services/s_capa.py` (o registro dos blocos),
  `_frontend/v8/src/css/temas/oficial/capa.css`, a vitrine do design system
  (`cmj/v8/services/s_ds_amostras.py`, `_templates/v8/v8/partials/ds/capa.html`) e os cinco
  logotipos, em `_frontend/v8/src/assets/imgs/solucoes/`. Pede rebuild do v8. O portal atual e o
  os apps `transferegov` e `zoneamento` não mudam.
- Origem dos logotipos: os dois de terceiros são os do v2018; o do AssinaLegis é o símbolo do
  repositório dele, sem o nome e reduzido; o do Transferegov é o do portal do Governo Federal. Dos
  dois últimos saiu a margem transparente. O do zoneamento é um desenho feito para ele, em SVG.
- Não há model, migration, rota nem mudança no migrador.

## Regras

### Catálogos

- CMS-CSO-001 [implementado] As soluções de terceiros são duas, fixas no código, nesta ordem: o
  Portal do Cidadão do TCM-GO e o aplicativo SPL Câmara (D1). Cada uma tem o endereço, o logotipo,
  o nome escrito junto dele, o texto de apresentação e o aviso de responsabilidade da capa atual;
  o aplicativo tem também o link de instalação. Os textos são os de hoje, com "é uma solução"
  corrigido (D4). Evidência: `cmj/cms/services/s_capa_solucoes.py::CatalogoDeTerceiros`,
  `cmj/cms/services/s_capa_solucoes.py::Solucao`.
- CMS-CSO-002 [implementado] Sem nenhuma solução que o usuário alcance, a seção não aparece, nem
  como espaço vazio (`capa-destaques.md`, CMS-CAP-034). Evidência: `cmj/cms/services/s_capa_solucoes.py::SolucoesProntas`, `cmj/cms/services/s_capa_solucoes.py::BlocoDeSolucoes.dados`.
- CMS-CSO-003 [implementado] As soluções da Câmara são três, fixas no código, nesta ordem (D1):
  - o AssinaLegis, com o link para o repositório, o link para o instalador, que leva sempre à
    última versão publicada, e a nota de que é software livre;
  - as Transferências Federais, com o link para a tela delas no portal e a nota da fonte: os dados
    são os abertos do Transferegov, e a consulta oficial é a do Governo Federal (D8);
  - o Zoneamento de Jataí, com o link para o mapa no portal e a nota de que ele é informativo e vale o
    texto da lei (`docs/specs/zoneamento/tela.md`, D2).

  Evidência: `cmj/cms/services/s_capa_solucoes.py::CatalogoDaCamara`.

### Tela

- CMS-CSO-010 [implementado] A seção "Soluções de Terceiros" é a última da capa, antes do rodapé,
  como hoje. O título é de segundo nível, e embaixo dele vem a frase "Colaboram com a
  transparência da Câmara de Jataí." (D2). Evidência: `cmj/cms/services/s_capa_solucoes.py::BlocoDeSolucoesDeTerceiros`, `cmj/cms/services/s_capa.py::BlocosDaCapa.todos`, `_templates/v8/v8/partials/cms/solucoes.html:4`, `_templates/v8/v8/partials/cms/solucoes.html:5`.
- CMS-CSO-011 [implementado] A seção "Soluções da Câmara" vem logo antes dela, com a frase "Feitas
  pela nossa equipe, vão além do PortalCMJ e conversam com ele." (D6). Evidência:
  `cmj/cms/services/s_capa_solucoes.py::BlocoDeSolucoesDaCamara`,
  `cmj/cms/services/s_capa.py::BlocosDaCapa.todos`.
- CMS-CSO-012 [implementado] Cada solução mostra a placa da marca, com o logotipo e o nome, que é
  um título de terceiro nível e o link para ela; o texto de apresentação; e a nota, com o rótulo em
  destaque. O logotipo que diz parte do nome a diz ao leitor de tela ("SPL", "Transferegov"), e os
  outros são decorativos (D4). Evidência: `_templates/v8/v8/partials/cms/solucoes.html:11`, `_templates/v8/v8/partials/cms/solucoes.html:15`, `_templates/v8/v8/partials/cms/solucoes.html:16`.
- CMS-CSO-013 [implementado] O link que sai do portal abre em outra aba e leva a seta com o nome
  "abre em outra aba" para o leitor de tela, como no Acesso Rápido (`acesso-rapido.md`,
  CMS-ARS-016; D3). O que leva a uma tela do portal abre na mesma aba, sem a seta. Evidência:
  `cmj/cms/services/s_capa_solucoes.py::Destino.externo`, `_templates/v8/v8/partials/cms/solucoes.html:11`, `_templates/v8/v8/partials/cms/solucoes.html:12`.
- CMS-CSO-014 [implementado] A placa de um aplicativo tem o link para instalá-lo, com o que fazer,
  onde ele funciona e os ícones das plataformas, decorativos, desenhados do Font Awesome
  (`docs/specs/v8/fontawesome.md`, V8-FA-003). O ícone que o pacote não tem fica de fora, sem
  erro, e o link continua. Evidência: `cmj/cms/services/s_capa_solucoes.py::BlocoDeSolucoes.pronta`,
  `_templates/v8/v8/partials/cms/solucoes.html:12`.
- CMS-CSO-015 [implementado] A placa tem o fundo da zona azul da capa (`--cor-zona`) e a letra
  clara (`--cor-sobre-zona`), nos dois modos, e o link sob o ponteiro usa a cor de fundo escuro
  (`docs/specs/v8/temas.md`, V8-TEMA-030). O desenho é o mesmo nas duas seções (D5):
  - em tela larga, de 72rem para cima, as soluções ficam duas a duas, cada uma com a placa à
    esquerda e o texto à direita: a segunda coluna só se abre quando as duas comportam isso;
  - abaixo disso, uma solução por linha; a placa fica ao lado do texto enquanto o item tem ao menos
    32rem, e em cima dele quando não tem;
  - a solução sozinha na linha, a única ou a última de um número ímpar, ocupa a largura toda;
  - sem largura para o logotipo e o nome na mesma linha, o logotipo fica em cima do nome;
  - as medidas contam em letras, e o desenho responde também à letra aumentada
    (`capa-destaques.md`, CMS-CAP-048).

  Evidência: `_frontend/v8/src/css/temas/oficial/capa.css:997`, `_frontend/v8/src/css/temas/oficial/capa.css:1059`, `_frontend/v8/src/css/temas/oficial/capa.css:1148`, `_frontend/v8/src/css/temas/oficial/capa.css:1028`, `_frontend/v8/src/css/temas/oficial/capa.css:1028`.
- CMS-CSO-016 [implementado] O logotipo feito para fundo branco, como os do AssinaLegis e do
  Transferegov, vai numa plaquinha branca (`--cor-papel`), nos dois modos, como o do Radar no
  rodapé (`acesso-informacao.md`, CMS-AIN-035; D8). Evidência: `cmj/cms/services/s_capa_solucoes.py::Logo`, `_frontend/v8/src/css/temas/oficial/capa.css:1108`.

## Requisitos de segurança

Modelagem feita em 2026-12-12 sobre as duas seções na tela da capa, pelos sete itens da varredura
de `docs/specs/README.md`.

- CMS-CSO-040 [implementado] A solução cuja tela exige permissão só aparece para quem consegue
  abri-la, nem o nome nem o endereço: os cartões das Transferências Federais e do Zoneamento exigem a
  mesma permissão da tela, pela mesma conferência das views do v8 (D7). O cartão não protege nada, só esconde: quem
  protege a tela é a view dela. Item da varredura: 1. Evidência: `cmj/cms/services/s_capa_solucoes.py::BlocoDeSolucoes.dados`, `cmj/cms/services/s_capa_solucoes.py::CatalogoDaCamara`.
- CMS-CSO-041 [implementado] As outras soluções são públicas e iguais para o anônimo e para quem
  entrou. Nenhuma das seções lê parâmetro da requisição, tem model ou rota na API nem mostra dado
  pessoal: só o que está escrito nos catálogos. Itens da varredura: 1 e 2. Evidência:
  `cmj/cms/services/s_capa_solucoes.py::BlocoDeSolucoes.dados`.
- CMS-CSO-042 [implementado] Nome, textos e nota saem com escape, e os parciais não marcam nada
  como seguro. Nenhum HTML de conteúdo é montado por script. Item da varredura: 4. Evidência:
  `_templates/v8/v8/partials/cms/solucoes.html:15`, `_templates/v8/v8/partials/cms/solucoes.html:16`.
- CMS-CSO-043 [implementado] Os logotipos são imagens fixas do v8, e o caminho de cada um está
  escrito no catálogo, sem subir de pasta: nada vem da requisição nem de arquivo apontado por
  valor de fora. Item da varredura: 3. Evidência: `cmj/cms/services/s_capa_solucoes.py::Logo`, `_templates/v8/v8/partials/cms/solucoes.html:11`.
- CMS-CSO-044 [implementado] As seções não põem na capa script, quadro, fonte nem imagem de outra
  origem: os logotipos são servidos pelo portal, com carregamento adiado. O que sai do portal é só
  link, que a pessoa escolhe seguir, sem levar o endereço da capa nem deixar a outra página
  alcançar esta (`rel="noopener noreferrer"`). Item da varredura: 5. Evidência: `_templates/v8/v8/partials/cms/solucoes.html:11`,
  `_templates/v8/v8/partials/cms/solucoes.html:12`.
- CMS-CSO-045 [implementado] Os endereços são fixos no código, um caminho do portal ou um endereço
  por `https`: nada vem de configuração, de variável de ambiente nem do banco. Item da varredura: 6.
  Evidência: `cmj/cms/services/s_capa_solucoes.py::CatalogoDaCamara`,
  `cmj/cms/services/s_capa_solucoes.py::CatalogoDeTerceiros`.
- CMS-CSO-046 [implementado] As seções não fazem consulta ao banco além da leitura das permissões
  de quem entrou, que o Django faz uma vez por pedido, nem requisição a outro servidor, e não geram
  imagem ao montar a página. Item da varredura: 7. Evidência:
  `cmj/cms/services/s_capa_solucoes.py::BlocoDeSolucoes.dados`.

## Desenho

| Peça | Onde | Padrão | Papel |
| --- | --- | --- | --- |
| `Solucao`, `AcaoDaSolucao`, `Logo`, `Nota` | serviços | Value Object | Uma solução, o link de instalação dela, o logotipo e a nota |
| `Destino` | serviços | Mixin | Diz se o endereço sai do portal |
| `CatalogoDaCamara`, `CatalogoDeTerceiros` | serviços | Repository | As soluções de cada seção, fixas no código, na ordem da capa; trocáveis no construtor do bloco |
| `SolucoesProntas` | serviços | Value Object | Título, frase e soluções; falso sem solução, para a seção não aparecer |
| `BlocoDeSolucoes` | serviços | Template Method | Escolhe o que o usuário alcança e apronta os ícones; recebe o catálogo e os ícones no construtor |
| `BlocoDeSolucoesDaCamara`, `BlocoDeSolucoesDeTerceiros` | serviços | Strategy | Os dois `BlocoDaCapa` (ordem 65 e 70), só com nome, título, frase e catálogo |
| `BlocosDaCapa.todos()` | serviços | Registry | Ganha os dois blocos |
| `partials/cms/solucoes.html` | templates | | O desenho das duas seções; os parciais da pasta da capa só dizem qual é |
| Placa e grade das soluções | `capa.css` | | Só com tokens que já existem (CMS-CSO-015 e 016) |
| `AmostrasDaCapa` | vitrine | Object Mother | Ganha as amostras das duas seções, com textos inventados |

Sem componente Vue: as seções são HTML do Django (`roteiro.md`, CMS-ROT-015 a 017).

## Diferenças esperadas na conferência

A camada `capa` do `cms_conferir` não compara estas seções: o conteúdo é fixo no código. O que muda
em relação à capa atual:

- a seção "Soluções da Câmara" é nova;
- na de terceiros, o título é curto, com a frase embaixo (D2); os links abrem em outra aba (D3); o
  texto do aplicativo diz "é uma solução", o nome "SPL Câmara" sai sem negrito, e os logotipos têm
  texto alternativo próprio (D4); e, em tela larga, as duas soluções ficam lado a lado (D5).

## Riscos de segurança

Nenhum risco encontrado nos itens 1 a 7 (2026-12-12): o quadro de hoje é HTML fixo, sem dado do
usuário.

## Dúvidas

Decididas na implementação, em 2026-12-12, pela opção recomendada. Esperam a conferência do
responsável na tela.

- D1. De onde vem o conteúdo (CMS-CSO-001 e 003). O pedido revê a D8 de `capa-destaques.md` e a de
  `acesso-rapido.md`, que deixavam o quadro de terceiros fora da capa até ele virar conteúdo da
  redação. Opções: (a) fixo no código, num catálogo trocável, como o link do Radar
  (`acesso-informacao.md`, D5); (b) uma navegação de atalhos do `cms`, que pede as telas de edição
  da F3, que ainda não existem, e um lugar para o texto e a nota, que o atalho não tem.
  Recomendação: (a): é a que entrega as seções agora, e o catálogo já é a peça a trocar quando
  houver edição. Decisão (2026-12-12): (a).
- D2. O título da seção de terceiros (CMS-CSO-010). Hoje é uma frase só, "Soluções de Terceiros que
  colaboram com a transparência da Câmara de Jataí.", que no tamanho dos títulos da capa do v8
  ocuparia várias linhas no celular. Opções: (a) o título curto, "Soluções de Terceiros", e o resto
  na frase de baixo; (b) a frase inteira como título. Recomendação: (a). Decisão (2026-12-12): (a).
- D3. Como os links abrem (CMS-CSO-013). Opções: (a) os que saem do portal em outra aba, com a
  seta, como todo link para fora no v8; (b) na mesma aba, como hoje. Recomendação: (a). Decisão
  (2026-12-12): (a).
- D4. Os textos de terceiros (CMS-CSO-001 e 012). Opções: (a) os de hoje, com "é um solução"
  corrigido, sem o negrito no meio da frase e com texto alternativo próprio em cada logotipo;
  (b) reescrever. Recomendação: (a). Decisão (2026-12-12): (a).
- D5. O desenho (CMS-CSO-015). Opções: (a) a placa na cor da zona azul, com o texto ao lado, e duas
  soluções lado a lado em tela larga, o que deixa a linha do texto com largura de leitura e a seção
  baixa; (b) uma solução por linha em toda largura, como hoje, com linhas de mais de cem letras em
  tela larga. Recomendação: (a), igual nas duas seções. Decisão (2026-12-12): (a).
- D6. O título da seção nova (CMS-CSO-011). O pedido trouxe "Nossas Soluções que Agregam", com
  liberdade para melhorar. Opções: (a) "Soluções da Câmara", com "Feitas pela nossa equipe, vão além
  do PortalCMJ e conversam com ele." embaixo; (b) o do pedido. Recomendação: (a): faz par com
  "Soluções de Terceiros", logo abaixo, e diz de quem são; o "agregam" vai para a frase, dito pelo
  que elas fazem. Decisão (2026-12-12): (a).
- D7. Quem vê o cartão das Transferências Federais (CMS-CSO-040). A tela exige a permissão de
  leitura da transferência, que hoje têm o superusuário e o grupo "Testadores do V8", os mesmos que
  ligam o v8. Opções: (a) o cartão só para quem abre a tela; (b) para todos, com o anônimo indo para
  o login e o usuário comum para a página 403. Recomendação: (a): quando o v8 abrir ao público
  antes do transferegov, a capa não leva ninguém a uma porta fechada. Aberta a tela
  (TGV-TEL-004), o teste desta regra cobra a mesma mudança no catálogo. Decisão (2026-12-12): (a).
- D8. O logotipo do Transferegov (CMS-CSO-003 e 016). O responsável perguntou se o do portal do
  Governo Federal serve. Serve: tem fundo transparente e tamanho de sobra. Dois cuidados: o nome
  dele é azul-escuro e some sobre a placa, por isso a plaquinha branca; e a marca é do Governo
  Federal, não da Câmara, por isso o nome escrito ao lado é o da solução, "Transferências Federais",
  e a nota diz de onde vêm os dados e que a consulta oficial é a do próprio Transferegov. Decisão
  (2026-12-12): usado, com os dois cuidados.

## Fora do escopo

- A edição das soluções pela redação (F3).
- O quadro do portal atual, que não muda, e levar a seção nova para ele.
- Abrir as telas do transferegov ao público (TGV-TEL-004).
