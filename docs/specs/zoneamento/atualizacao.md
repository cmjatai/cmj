# Zoneamento: atualização por arquivo

Status: etapa A implementada em 2026-12-12; etapa B (ZON-ATU-050 a 054) acordada, a fazer; dúvidas D1 a D9 decididas pelo responsável em 2026-12-12
Última verificação: 2026-12-12 (branch `zoneamento-arquivo`, sobre o commit `e2bce9e3d`)
Código principal: `cmj/zoneamento/services/s_arquivo.py`, `cmj/zoneamento/services/s_mudanca.py`,
`cmj/zoneamento/services/s_publicacao.py`, `cmj/zoneamento/services/s_revisao.py`,
`cmj/zoneamento/importacao/`, `cmj/zoneamento/tasks/t_arquivos.py`,
`cmj/zoneamento/views/v_arquivos.py`, `_frontend/v8/src/modules/zoneamento/ilhas/RevisaoDoArquivo.vue`
Testes: `cmj/zoneamento/tests/test_arquivos.py`, `cmj/zoneamento/tests/test_comparacao.py`,
`cmj/zoneamento/tests/test_telas_arquivos.py`, `cmj/zoneamento/tests/test_importacao.py`,
`cmj/zoneamento/tests/test_telas.py`, `_frontend/v8/tests/zoneamento/revisao.spec.js`

Esta é a mini-spec da parte 3 do `roteiro.md`. Uma pessoa envia pela Administração o arquivo novo da
Prefeitura, o sistema mostra o que mudou em relação ao arquivo anterior, a pessoa decide área por área, e
um botão publica no mapa. Nada disso passa por programador nem por deploy, e a publicação tem volta.

## Escopo

- App que recebe o código: `cmj.zoneamento`. Regras em `services/s_arquivo.py`, `s_mudanca.py` e
  `s_publicacao.py`; leitura, comparação e aplicação em `importacao/`; tasks em `tasks/`; telas em
  `views/v_arquivos.py` (a da conferência é da etapa B); ilha em `_frontend/v8/src/modules/zoneamento/`.
- Pontos de entrada, todos só no conjunto da troca de portal: as páginas e ações sob
  `/admin/zoneamento/`, o JSON da revisão em `/v8/zoneamento/arquivos/<id>/` e quatro tasks: a leitura, a
  publicação, a volta e a que avisa o arquivo quando uma delas é morta à força.
- Duas etapas: (A) enviar, comparar, decidir, publicar e voltar; (B) conferência das zonas, pendências e
  cadastro de tipos e zonas (D7).
- Legado tocado: `cmj/v8/urls_raiz.py`, `cmj/v8/services/s_menu_administracao.py` (subgrupo
  "Zoneamento"), `cmj/globalrules/map_rules.py` (grupo novo), `docker/Dockerfile.Pre` e
  `docker/Dockerfile.Pre.0010` (conversor, D6).

## Conceitos

| Conceito | O que é |
| --- | --- |
| Arquivo | Um envio, em DWG, DXF ou GeoJSON, com o que foi lido dele |
| Arquivo completo | DWG ou DXF: traz a cidade inteira |
| Arquivo parcial | GeoJSON: só vale dentro das áreas que traz |
| Anterior | O último arquivo completo lido e não descartado, com que o novo é comparado |
| Referência | O primeiro arquivo completo, que não é comparado com nada nem publica (D1) |
| Combinação | O padrão e a cor de uma hachura, que no desenho dizem o tipo da zona |
| Mudança | Uma área contínua que tem um tipo no arquivo novo e outro no anterior |
| Destino | A zona que recebe a área da mudança aceita |
| Zona recortável | A que reparte a cidade com as outras, sem se sobrepor: a do mosaico (`dados.md`) ou a que veio do desenho em CAD. As demais são desenhadas por cima |
| Zona desenhada por cima | A que se sobrepõe às outras. Onde a redação dela é a mais nova, ela aparece pintada; onde não é, só aparece o contorno dela |
| Publicação | As mudanças aceitas aplicadas ao mapa de uma vez, por uma pessoa, e que podem ser desfeitas |

## Por que comparar arquivo com arquivo

Levantamento de 2026-12-12, com o desenho em CAD que a base usa e o mapa publicado:

| Comparação | Áreas apontadas |
| --- | --- |
| O arquivo com ele mesmo | 0 |
| O arquivo com uma cópia dele, com uma faixa trocada de tipo e um loteamento novo | 2, as simuladas |
| O arquivo com o mapa publicado | 35, somando 224 ha |

As 35 não são novidade: são as leis posteriores, que o mapa já tem e o arquivo não. Comparar com o mapa
publicado as traria de volta em todo envio. A comparação é de áreas, e não de polígonos, porque uma zona
publicada pode juntar até dez polígonos do arquivo e perder pedaços para as faixas.

## Regras

### Envio

- ZON-ATU-001 [implementado] A página dos arquivos lista os envios, do mais novo para o mais antigo, com a
  data do arquivo, quem enviou, a situação e quantas mudanças estão sem decisão, e traz o formulário de
  envio: o arquivo, o título e a data a que ele se refere. Evidência: `_templates/v8/v8/zoneamento/arquivos.html:9`, `cmj/zoneamento/services/s_revisao.py:120`.
- ZON-ATU-002 [implementado] São aceitos DWG, DXF e GeoJSON. O formato vem do conteúdo, e não da extensão.
  Evidência: `cmj/zoneamento/services/s_arquivo.py:34`.
- ZON-ATU-003 [implementado] O arquivo original fica guardado, com o nome recebido e o resumo criptográfico, e
  pode ser baixado por quem opera. O mesmo conteúdo enviado de novo é recusado, com o link para o envio
  que já existe, que pode ser lido de novo (ZON-ATU-006). Evidência: `cmj/zoneamento/services/s_arquivo.py:254`, `cmj/zoneamento/services/s_arquivo.py:26`, `cmj/zoneamento/views/v_arquivos.py:199`.
- ZON-ATU-004 [implementado] A situação do arquivo é uma destas: recebido, lendo, a completar, em revisão,
  publicando, publicado, sem mudanças, referência, descartado ou com falha. Só o serviço a muda, e cada
  ação só vale nas situações previstas. O arquivo com mudança sem decisão continua em revisão depois de
  publicar. Evidência: `cmj/zoneamento/models/m_arquivo.py:25`, `cmj/zoneamento/services/s_arquivo.py:240`, `cmj/zoneamento/importacao/publicacao.py:573`.
- ZON-ATU-005 [implementado] Descartar encerra a revisão sem mudar o mapa. O registro e o arquivo ficam, e a
  zona criada nele que nunca teve desenho é apagada. Evidência: `cmj/zoneamento/services/s_arquivo.py:437`, `cmj/zoneamento/services/s_arquivo.py:451`.
- ZON-ATU-006 [implementado] "Ler de novo" refaz a leitura e as mudanças, com as camadas e os tipos já
  escolhidos, que a página deixa trocar antes. Vale para o arquivo com falha, descartado, a completar, sem
  mudanças ou em revisão sem publicação em vigor, e para o que está parado em recebido, lendo ou
  publicando há mais tempo que o limite da tarefa. Nenhum arquivo fica preso à espera de programador.
  Evidência: `cmj/zoneamento/services/s_arquivo.py:386`, `cmj/zoneamento/services/s_arquivo.py:198`, `_frontend/v8/src/modules/zoneamento/componentes/TrocaDeEscolhas.vue:7`.
- ZON-ATU-007 [implementado] Sem nenhum arquivo completo, a página diz que o primeiro tem de ser o desenho de
  2018, da base. Outro no lugar dele só entra com a confirmação de que as diferenças dele não serão
  mostradas. Arquivo completo com data anterior à do último é recusado, mesmo que esse ainda não tenha
  sido comparado, e data futura também. A ordem das datas é conferida de novo na hora de ler.
  Evidência: `cmj/zoneamento/services/s_arquivo.py:311`, `cmj/zoneamento/importacao/execucao.py:233`.
- ZON-ATU-008 [implementado] O título e a data digitados no envio podem ser corrigidos enquanto nada do arquivo
  estiver no mapa e não houver outro mais novo. Evidência: `cmj/zoneamento/services/s_arquivo.py:341`, `cmj/zoneamento/services/s_arquivo.py:224`.

### Leitura

- ZON-ATU-010 [implementado] A leitura roda em segundo plano, e a página acompanha sem ser recarregada. A falha
  aparece com uma explicação e o que fazer, como reenviar em DXF quando o conversor não lê o DWG. O
  acompanhamento para sozinho quando a leitura termina, depois de um número de conferências ou na
  primeira recusa de acesso. Evidência: `_frontend/v8/src/modules/zoneamento/componentes/EsperaDaTarefa.vue:72`, `cmj/zoneamento/importacao/execucao.py:386`.
- ZON-ATU-011 [implementado] As camadas do zoneamento são as do arquivo anterior, pelo nome, e podem ser mais de
  uma. Se nenhuma existe no novo, a situação vira "a completar", e a página oferece as camadas que têm
  hachura. Evidência: `cmj/zoneamento/importacao/leitura.py:193`, `cmj/zoneamento/importacao/execucao.py:249`.
- ZON-ATU-012 [implementado] O tipo de cada combinação vem, nesta ordem, da escolha da pessoa neste arquivo, da
  legenda do próprio desenho e do arquivo anterior. A legenda é achada pelos nomes dos tipos escritos
  ao lado das amostras, em qualquer posição do desenho. Sem legenda nenhuma, a pessoa confirma os tipos
  herdados antes da comparação. Duas cores que caem no mesmo índice da paleta são combinações diferentes, e
  a combinação que a legenda usa para dois tipos fica para a pessoa dizer. Evidência: `cmj/zoneamento/importacao/legenda.py:42`, `cmj/zoneamento/importacao/execucao.py:268`, `cmj/zoneamento/importacao/leitura.py:243`.
- ZON-ATU-013 [implementado] Combinação sem tipo não é adivinhada: a página mostra as áreas dela no mapa, com o
  tipo que predomina ali hoje como sugestão, e a pessoa escolhe ou marca para ignorar. A escolha vale para
  os próximos arquivos. Evidência: `cmj/zoneamento/importacao/execucao.py:290`, `_frontend/v8/src/modules/zoneamento/componentes/EscolhasDoArquivo.vue:156`.
- ZON-ATU-014 [implementado] Arquivo cujas áreas caem fora do município, ou sem nenhuma hachura, falha com a
  explicação: o desenho tem de estar em UTM, fuso 22 sul. Evidência: `cmj/zoneamento/importacao/execucao.py:257`.
- ZON-ATU-015 [implementado] No GeoJSON, cada área diz o tipo pela sigla (`tipo`) ou a zona pelo endereço curto
  (`zona`). As outras propriedades são ignoradas, e as partes sobrepostas de uma mesma área se somam.
  Evidência: `cmj/zoneamento/importacao/leitura.py:281`.
- ZON-ATU-016 [implementado] Arquivo completo deslocado em relação ao anterior falha, com a distância e a causa
  provável, outro sistema de coordenadas. O deslocamento é medido pelas hachuras que não mudaram de
  forma. Sem isso, um desenho dez metros fora do lugar não acusaria nada. Evidência: `cmj/zoneamento/importacao/comparacao.py:337`.
- ZON-ATU-017 [implementado] O contorno da hachura é lido em linhas, arcos, elipses e curvas. Hachura com
  contorno que o leitor não entende faz o arquivo falhar, com a quantidade delas, e o desenho cortado no
  meio, na conversão ou no envio, também falha: sem isso, a área não lida apareceria como retirada do
  desenho. Evidência: `cmj/zoneamento/importacao/cad.py:262`, `cmj/zoneamento/importacao/leitura.py:215`, `cmj/zoneamento/importacao/cad.py:255`.
- ZON-ATU-018 [implementado] A página do arquivo mostra o resumo da leitura em qualquer situação: as camadas
  usadas e as outras que têm hachura, as áreas e os hectares de cada tipo, de onde veio o tipo, e um aviso
  quando um tipo inteiro do anterior sumiu. Evidência: `cmj/zoneamento/importacao/execucao.py:98`, `cmj/zoneamento/importacao/leitura.py:73`, `_templates/v8/v8/zoneamento/arquivo.html:33`.
- ZON-ATU-019 [implementado] Só conta o que está no desenho em si: a hachura da folha de impressão e a da
  definição de bloco que ninguém inseriu são ignoradas, porque as coordenadas delas são outras.
  Zoneamento dentro de bloco inserido faz o arquivo falhar, com o pedido de explodir o bloco.
  Evidência: `cmj/zoneamento/importacao/cad.py:175`, `cmj/zoneamento/importacao/leitura.py:82`.

### Mudanças

- ZON-ATU-020 [implementado] O arquivo completo é comparado com o anterior, por área: cada trecho que entrou num
  tipo, ou que ficou sem tipo, é uma mudança, com o tipo de antes, o de agora e a área em hectares (D1).
  Onde duas áreas do mesmo arquivo se sobrepõem, vale a menor, como na base (ZON-DAD-035).
  Evidência: `cmj/zoneamento/importacao/comparacao.py:76`, `cmj/zoneamento/importacao/comparacao.py:202`.
- ZON-ATU-021 [implementado] O primeiro arquivo completo vira referência: é lido, mostra o resumo da leitura e
  não gera mudança (D1). Evidência: `cmj/zoneamento/importacao/execucao.py:315`.
- ZON-ATU-022 [implementado] O arquivo parcial é comparado com o mapa publicado, só dentro das áreas que traz. A
  área que diz a zona é comparada com o desenho dessa zona, que já vem como destino: é assim que se muda a
  divisa entre duas zonas do mesmo tipo. O destino indicado pelo arquivo volta quando a mudança volta a ficar
  sem decisão. Também aqui, onde duas áreas se sobrepõem, vale a menor. Evidência: `cmj/zoneamento/importacao/comparacao.py:225`, `cmj/zoneamento/importacao/comparacao.py:239`.
- ZON-ATU-023 [implementado] Diferença de traço não é mudança: trecho com menos de 12 metros de largura ou de
  1.000 m² é descartado, e a página diz quantos foram. A área aplicada ao mapa é a exata do arquivo.
  Evidência: `cmj/zoneamento/importacao/comparacao.py:42`.
- ZON-ATU-024 [implementado] A mudança cujo tipo novo já é o do mapa publicado sai como "já está no mapa", sem
  pedir decisão. O que o mapa tem de um tipo são as zonas recortáveis dele, mais as desenhadas por cima:
  inteiras, quando o tipo só existe por cima, e senão só o que pintam. Enquanto uma zona desenhada por cima
  mostrar ali o tipo que o desenho anterior tinha, a área ainda não está no mapa. Evidência: `cmj/zoneamento/importacao/comparacao.py:134`, `cmj/zoneamento/importacao/comparacao.py:175`.
- ZON-ATU-025 [implementado] Cada mudança traz todas as zonas publicadas que perdem área, com os hectares e o
  texto vigente. As zonas do tipo novo que encostam na área aparecem como opção de destino, ao lado da de
  criar uma zona, e nenhuma vem escolhida: a faixa criada por uma lei costuma encostar em outra do mesmo
  tipo, que é de outro parágrafo. A ficha diz também que zonas desenhadas por cima há ali e o que se verá
  delas depois. Evidência: `cmj/zoneamento/importacao/mapa.py:43`, `cmj/zoneamento/importacao/mapa.py:74`, `_frontend/v8/src/modules/zoneamento/componentes/CampoDestino.vue:14`.
- ZON-ATU-026 [implementado] Onde o mapa publicado já diferia do arquivo anterior, por uma lei posterior, a
  mudança sai à parte, com esse aviso. Conta também a zona desenhada por cima que mostra outro tipo ali,
  menos onde o desenho anterior não tinha tipo nenhum: aí ela só é citada na ficha. A que sai à parte não
  entra no aceite em grupo. Evidência: `cmj/zoneamento/importacao/comparacao.py:268`, `cmj/zoneamento/importacao/comparacao.py:161`, `cmj/zoneamento/services/s_mudanca.py:81`.
- ZON-ATU-027 [implementado] Quando um arquivo completo mais novo é comparado, as mudanças do anterior que
  ficaram sem publicar voltam a aparecer nele, e as recusadas não. Só o completo mais novo aceita decisão e
  publica: o anterior fica para leitura, com o link para o novo. Assim, um desenho velho não grava por cima
  de um novo. Evidência: `cmj/zoneamento/importacao/execucao.py:332`, `cmj/zoneamento/services/s_arquivo.py:160`.

### Revisão

- ZON-ATU-030 [implementado] A página da revisão mostra o mapa e a lista das mudanças, da maior para a menor,
  agrupadas por tipo de antes e de agora. Escolher uma na lista ou no mapa a enquadra e mostra o antes, o
  depois e os textos. Evidência: `_frontend/v8/src/modules/zoneamento/ilhas/RevisaoDoArquivo.vue:77`, `_frontend/v8/src/modules/zoneamento/revisao.js:42`.
- ZON-ATU-031 [implementado] Nada vem aceito. A pessoa aceita ou recusa cada mudança, ou um grupo inteiro de uma
  vez, e pode voltar atrás até publicar (D3). No aceite em grupo, ela escolhe o destino do grupo na
  própria ação, e ele só alcança as mudanças ainda sem decisão. A que o arquivo já diz de que zona é vai
  para a dela, e não para o destino do grupo. Evidência: `cmj/zoneamento/services/s_mudanca.py:67`, `_frontend/v8/src/modules/zoneamento/componentes/ListaDeMudancas.vue:59`.
- ZON-ATU-032 [implementado] Aceitar exige o destino, do mesmo tipo da mudança, e pergunta a lei que ampara a
  mudança. Sem lei indicada, a zona que recebe a área passa a "divergente", com a observação de que o
  arquivo da Prefeitura mudou sem lei apontada (D4). A área que ficou sem tipo no arquivo é aceita sem
  destino: ela sai do mapa. Evidência: `cmj/zoneamento/services/s_mudanca.py:106`, `cmj/zoneamento/importacao/publicacao.py:294`.
- ZON-ATU-033 [implementado] A zona criada na revisão pede o nome, o dispositivo da lei, escolhido entre os
  vigentes do Art. 5º e da Lei 4.149, e, se for faixa, a via citada. O tipo é o da mudança. Ela só aparece
  no mapa público quando a publicação sair. Evidência: `cmj/zoneamento/services/s_mudanca.py:143`, `cmj/zoneamento/services/s_mudanca.py:187`.
- ZON-ATU-034 [implementado] Cada decisão é gravada na hora, com quem decidiu e quando. Fechar a página não perde
  nada. Evidência: `cmj/zoneamento/services/s_mudanca.py:121`.
- ZON-ATU-035 [implementado] Uma prévia pinta as mudanças aceitas sobre o mapa publicado, antes de publicar.
  Evidência: `_frontend/v8/src/modules/zoneamento/revisao.js:86`, `_frontend/v8/src/componentes/mapas/estilo.js:65`.

### Publicação

- ZON-ATU-039 [implementado] Na área aceita, o mapa passa a pintar o destino, mesmo onde outro parágrafo da lei,
  de redação mais nova, a descreve por baixo: esse continua com o contorno e com o texto (D9). A área conta
  pela data da publicação, e uma lei posterior a ela volta a valer pela ordem das redações. A zona desenhada
  por cima que já aparecia ali com outro tipo continua por cima, mesmo que a redação do destino seja mais
  nova que a dela. Evidência: `cmj/zoneamento/importacao/publicacao.py:134`, `cmj/zoneamento/importacao/pintura.py:28`.
- ZON-ATU-040 [implementado] Publicar aplica todas as mudanças aceitas numa transação: o destino ganha a área, e
  as outras zonas recortáveis a perdem. Destino desenhado por cima ganha a área sem cortar as recortáveis.
  Zona desenhada por cima só perde a área em que aparecia com o tipo de antes. A divisa do destino é fechada em meio metro, para não sobrar fresta
  entre ele e as vizinhas. Evidência: `cmj/zoneamento/importacao/publicacao.py:105`.
- ZON-ATU-041 [implementado] Cada zona que mudou ganha um desenho novo, com origem "arquivo", o título e a data
  do arquivo como fonte, e as leis indicadas somadas às que já tinha. A desenhada por cima que continua
  aparecendo ganha uma cópia do desenho dela, com a mesma conferência, que guarda essa garantia
  (ZON-ATU-039). As outras não são tocadas.
  Evidência: `cmj/zoneamento/importacao/publicacao.py:304`.
- ZON-ATU-042 [implementado] Mudança sem decisão não impede a publicação: o mapa fica como está naquela área, e
  ela continua na lista do arquivo, que pode ser publicado de novo (D2). Evidência: `cmj/zoneamento/importacao/publicacao.py:573`.
- ZON-ATU-043 [implementado] Antes do botão, a página diz quantas zonas mudam, quais, quais deixam de ter desenho
  e quantas mudanças ficam sem decisão. Se as decisões mudaram depois que a página foi aberta, a
  publicação é recusada com o pedido de conferir de novo. O mapa público muda assim que ela termina.
  Evidência: `cmj/zoneamento/services/s_revisao.py:51`, `cmj/zoneamento/services/s_publicacao.py:53`.
- ZON-ATU-044 [implementado] Se o mapa publicado mudou depois da comparação, a publicação confere de novo cada
  área aceita e para, com a lista, quando alguma já não é a que a pessoa viu. Essas voltam para sem decisão,
  com as zonas que perdem área hoje, e saem do aceite em grupo se o mapa passou a mostrar outro tipo ali.
  Evidência: `cmj/zoneamento/importacao/publicacao.py:252`, `cmj/zoneamento/importacao/publicacao.py:551`.
- ZON-ATU-045 [implementado] A última publicação pode ser desfeita: cada zona volta ao desenho que tinha, até a
  que ficou sem nenhum, e os desenhos que ela criou ficam como substituídos. As decisões voltam a valer, e o
  arquivo volta à revisão. O pedido diz qual publicação desfazer: repetido, não desfaz a anterior. Todo
  desenho completo comparado depois dela, e por isso contando com ela, deixa de aceitar decisão até ser lido
  de novo, e nenhum outro é comparado com ele antes disso. A confirmação diz quais são e que as decisões
  deles se perdem. Evidência: `cmj/zoneamento/importacao/publicacao.py:470`, `cmj/zoneamento/services/s_publicacao.py:88`, `cmj/zoneamento/services/s_publicacao.py:37`.
- ZON-ATU-046 [implementado] Leitura, publicação, volta e carga usam a mesma trava do banco: saem uma depois da
  outra, e a trava se solta se o processo morrer. Evidência: `cmj/zoneamento/services/s_trava.py:6`.
- ZON-ATU-047 [implementado] A carga dos dados versionados não desfaz o que foi publicado por arquivo
  (ZON-DAD-062): não dá desenho à zona que o perdeu, nem troca o de zona recortável depois que alguma veio
  de arquivo, para a divisa entre elas não se desencontrar. Ela só avisa. Evidência: `cmj/zoneamento/services/s_carga.py:180`.
- ZON-ATU-048 [implementado] A zona que fica sem área, ou só com restos de divisa, sai do mapa: o desenho dela é
  substituído sem sucessor, e os restos vão para o destino que ficou com a área dela, o de maior divisa ou,
  sem divisa, o mais perto. A falta dela não impede a publicação. Evidência: `cmj/zoneamento/importacao/publicacao.py:200`.
- ZON-ATU-049 [implementado] O desenho novo de uma zona que já tinha um herda a observação e a impressão digital
  do texto, e a divergente continua divergente. Só a conferência de uma pessoa tira esses avisos
  (ZON-DAD-026). A conferida volta para "em conferência". Evidência: `cmj/zoneamento/importacao/publicacao.py:304`, `cmj/zoneamento/importacao/publicacao.py:461`.

### Conferência das zonas e pendências

- ZON-ATU-050 [acordado] Uma página lista as zonas com a situação da conferência, os avisos e a área, e
  filtra as pendentes: em conferência, divergente, sem memorial vigente e desatualizada.
  Evidência: a criar.
- ZON-ATU-051 [acordado] Quem opera marca a zona como conferida ou divergente, com a observação, vendo ao
  lado o desenho e o texto vigente. Divergente exige a observação. O registro diz quem conferiu e quando.
  Evidência: a criar.
- ZON-ATU-052 [acordado] Conferir uma zona desatualizada registra que o desenho vale para o texto de hoje, e
  o aviso some do mapa público. Evidência: a criar.
- ZON-ATU-054 [acordado] Tipos e zonas têm cadastro na Administração, pelo CRUD gerado. Tipo com zona e zona
  com desenho não são excluídos, e o endereço curto da zona não muda depois de criado. A partir daí, a
  carga cria o que falta e só avisa a diferença no que já existe. Evidência: a criar.

### Telas

- ZON-ATU-060 [implementado] As telas ficam num subgrupo "Zoneamento" do menu da Administração, que só aparece
  para quem opera. Evidência: `cmj/v8/services/s_menu_administracao.py:489`.
- ZON-ATU-061 [implementado] Toda tela tem trilha por registro no banco (`docs/specs/cms/trilhas.md`,
  CMS-TRI-010). A carga cria o registro que faltar e não altera o que existe. Evidência: `cmj/zoneamento/services/s_carga.py:217`.
- ZON-ATU-062 [implementado] A revisão usa o componente `Mapa` do design system, e tudo o que se faz no mapa se
  faz também pela lista, com o teclado. Evidência: `_frontend/v8/src/modules/zoneamento/componentes/ListaDeMudancas.vue:114`, `_frontend/v8/src/modules/zoneamento/ilhas/RevisaoDoArquivo.vue:248`.

## Requisitos de segurança

Modelagem feita em 2026-12-12 sobre os pontos de entrada planejados, pelos sete itens da varredura de
`docs/specs/README.md`, e revista no mesmo dia por quatro leituras independentes da spec.

- ZON-ATU-080 [implementado] Ver os arquivos, enviar, decidir, publicar, desfazer e conferir exigem a permissão
  do grupo que opera o zoneamento ou o superusuário (D5). O grupo também liga o v8, abre a Administração e
  lê o mapa, sem precisar de outro grupo. Anônimo vai ao login, e autenticado sem a permissão recebe 403,
  inclusive o grupo "Testadores do V8", que só lê o mapa. Item 1. Evidência: `cmj/zoneamento/views/v_arquivos.py:44`, `cmj/globalrules/map_rules.py:449`.
- ZON-ATU-081 [implementado] Toda ação que grava é `POST` com proteção contra requisição forjada, e o serviço
  confere de novo a permissão e a situação do arquivo. Mudança de outro arquivo não é alcançada pelo
  endereço deste. Item 1. Evidência: `cmj/zoneamento/services/s_mudanca.py:27`, `cmj/zoneamento/views/v_arquivos.py:253`.
- ZON-ATU-082 [implementado] A tarefa recebe só a chave do registro e confere a situação no banco antes de agir:
  repetida ou fora de hora, não faz nada. Ocupada a trava, ela tenta de novo mais tarde. Itens 1 e 5.
  Evidência: `cmj/zoneamento/tasks/t_arquivos.py:28`, `cmj/zoneamento/services/s_fila.py:12`.
- ZON-ATU-083 [implementado] O arquivo, o nome dele, quem enviou e as mudanças não aparecem no mapa público, na
  API gerada nem no log. O desenho da Prefeitura traz nomes de projetos particulares. Itens 2 e 5.
  Evidência: `cmj/zoneamento/importacao/execucao.py:423`, `cmj/zoneamento/services/s_revisao.py:209`.
- ZON-ATU-084 [implementado] O arquivo fica no armazenamento protegido, com nome gerado pelo servidor, e só sai
  por download com conferência de permissão. O nome recebido só é mostrado, com escape. Item 3.
  Evidência: `cmj/zoneamento/services/s_arquivo.py:81`, `cmj/zoneamento/views/v_arquivos.py:215`.
- ZON-ATU-085 [implementado] O envio é recusado acima de 60 MB no DWG, 150 MB no DXF e 20 MB no GeoJSON, e
  quando os primeiros bytes não são os do formato. Itens 3 e 7. Evidência: `cmj/zoneamento/services/s_arquivo.py:39`.
- ZON-ATU-086 [implementado] O conversor roda sem shell, em pasta própria apagada no fim, com limite de tempo, de
  memória, de processador e de tamanho da saída. A tarefa inteira também tem limite de tempo. Estourar um
  limite é falha do arquivo, e não da fila: até a tarefa morta à força deixa o arquivo com a explicação.
  Itens 4 e 7. Evidência: `cmj/zoneamento/importacao/cad.py:24`, `cmj/zoneamento/tasks/t_arquivos.py:15`, `cmj/zoneamento/services/s_arquivo.py:413`.
- ZON-ATU-087 [implementado] O conteúdo é dado não confiável: camada, texto e propriedade só são mostrados, com
  escape, e nunca viram caminho, consulta nem endereço buscado. O teto de áreas, de anéis e de vértices é
  conferido antes de montar a geometria. Conteúdo fora do esperado é falha com explicação, e não erro do
  sistema. Itens 4 e 7. Evidência: `cmj/zoneamento/importacao/leitura.py:34`, `cmj/zoneamento/importacao/leitura.py:260`.
- ZON-ATU-088 [implementado] Uma leitura por vez, numa fila que já existe (`cq_core`), e a geometria não é
  carregada nos processos que atendem o site. Itens 6 e 7. Evidência: `cmj/zoneamento/tasks/t_arquivos.py:20`.

## Riscos de segurança

Nenhum risco encontrado nos itens 1 a 7 no legado alcançado (2026-12-12, por leitura do código): o menu da
Administração, as regras de permissão, o armazenamento protegido e a fila já são usados por outros apps.

## Dúvidas

- D1. Com o que comparar o arquivo novo. Opções: (a) com o arquivo anterior, e o primeiro envio é o desenho
  de 2018 que a base usa, só como referência; (b) com o mapa publicado. Recomendação: (a): a (b) repete em
  todo envio as 35 áreas das leis que o mapa já tem. Decisão: a recomendação (2026-12-12).
- D2. Mudança sem decisão na hora de publicar. Opções: (a) não impede: o mapa fica como está naquela área,
  e ela continua na lista; (b) só publica com tudo decidido. Recomendação: (a): um arquivo com anos de
  mudanças pode ter dezenas de áreas, e as certas não precisam esperar as duvidosas. Decisão: a recomendação (2026-12-12).
- D3. O ponto de partida da revisão. Opções: (a) nada aceito, com decisão por área ou por grupo; (b) tudo
  aceito, e a pessoa tira o que não quer. Recomendação: (a): o mapa de 2023 da Prefeitura trazia mudanças
  sem lei encontrada, e na (b) elas iriam para o ar por distração. Decisão: a recomendação (2026-12-12).
- D4. Aceitar sem lei. Opções: (a) pode, e a zona fica marcada como divergente no mapa público; (b) não
  pode. Recomendação: (a): mantém a ZON-ROT-007, porque o mapa diz que falta amparo, e não trava a pessoa
  enquanto procura a lei. Decisão: a recomendação (2026-12-12).
- D5. Quem opera. Opções: (a) um grupo novo, "Zoneamento - Gestão", que nasce vazio e faz tudo, além do
  superusuário; (b) dois grupos, um que envia e revisa e outro que publica. Recomendação: (a).
  Decisão: a recomendação (2026-12-12).
- D6. DWG em produção. O conversor (LibreDWG) não existe pronto para a imagem do servidor. Opções: (a)
  compilá-lo na imagem base, como já se faz com o Ghostscript; (b) aceitar só DXF e GeoJSON, e pedir à
  Prefeitura que exporte em DXF. Recomendação: (a), com uma imagem base nova gerada pelo responsável. Sem
  ela, o envio de DWG é recusado com a orientação de mandar DXF, e o resto funciona. Decisão: a recomendação,
  com a `base.0010` partindo da `base.0009` e somando só essa etapa, para não atualizar os outros pacotes da
  imagem agora; a receita entra também no `Dockerfile.Pre`, para a próxima refeita por inteiro (2026-12-12).
- D7. Entregar em duas etapas. Opções: (a) primeiro a A, do envio à volta, e depois a B, da conferência e dos
  cadastros; (b) tudo junto. Recomendação: (a): o arquivo novo da Prefeitura pode chegar logo.
  Decisão: a recomendação (2026-12-12).
- D8. Até onde se pode voltar. Opções: (a) desfazer a última publicação, e depois dela a anterior, uma de
  cada vez; (b) escolher qualquer versão antiga. Recomendação: (a): na (b), voltar uma publicação do meio
  deixaria buracos onde as seguintes mexeram. Decisão: a recomendação (2026-12-12).
- D9. O que aparece na área aceita quando outro parágrafo da lei a descreve por baixo. O mapa pinta a redação
  mais nova, e mais da metade da ZE, Parte I, tem uma zona dessas escondida: aceita ali uma mudança, era ela
  que aparecia, e não a zona escolhida. Opções: (a) aparece a zona que a pessoa escolheu, e o parágrafo
  continua só com o contorno e o texto; (b) cortar do mapa o parágrafo escondido; (c) só avisar.
  Recomendação: (a): a (b) tira do mapa um parágrafo em vigor, e a (c) deixa a pessoa sem como mostrar o que
  decidiu. Decisão: a recomendação (2026-12-12).

## Fora do escopo

- Ler mapa em PDF pela tela: o PDF não traz coordenadas nem contornos inteiros. Continua só no command.
- Desenhar ou arrastar contorno no mapa: parte 5.
- Avisar por e-mail que a lei mudou: a pendência aparece na página da conferência.
