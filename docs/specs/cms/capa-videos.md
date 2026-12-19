# CMS: capa, vídeos e transmissão ao vivo

Status: implementado; aprovado pelo responsável em 2026-12-05. As dúvidas foram decididas no
mesmo dia por delegação do responsável, todas na recomendação
Última verificação: 2026-12-12 (branch `v8-capa-recorte`, sobre o commit `901eb9425`)
Código principal: `cmj/cms/services/s_capa_videos.py`, `cmj/cms/services/s_capa.py`,
`cmj/cms/conferencia/capa.py`, `_templates/v8/v8/partials/cms/capa/transmissao-ao-vivo.html`,
`_templates/v8/v8/partials/cms/capa/tv-camara.html`,
`_templates/v8/v8/partials/cms/cartao_de_video.html`
Testes: `cmj/cms/tests/test_capa_videos.py`
Quando ler: Antes de mexer nos blocos da transmissão ao vivo e da "TV Câmara" na capa.

Esta é a mini-spec da parte E3 do `roteiro.md`. No portal atual, a capa tem dois quadros de
vídeo: a transmissão ao vivo, quando há uma, logo depois do Acesso Rápido, e o "TV Câmara", com
quatro vídeos do canal, antes das "Notícias Institucionais". Ninguém escolhe esses vídeos: eles
saem de uma regra sobre os dados que o app de vídeos coleta do canal. No `cms` as páginas de
vídeo já existem e apontam o registro do vídeo, de onde a tela lê o estado de transmissão, a
duração e as contagens (`videos.md`, D10), e a capa já tem a moldura e o registro de blocos
(`capa-destaques.md`, CMS-CAP-034). Esta parte acrescenta os dois blocos, sem cópia nova e sem
model novo.

As regras da moldura da capa estão em `capa-destaques.md`; as do cartão de vídeo e da leitura do
registro do vídeo, em `videos.md`; as do player, em `incorporacao.md`. Os números vêm de medição
feita em 2026-12-05 no banco de desenvolvimento, com a sessão em somente leitura, e o
comportamento de hoje, da leitura do código do portal atual.

## Como é hoje

Os dois quadros ficam em `_templates/v2018/path/pagina_inicial.html`.

A transmissão ao vivo (`_templates/v2018/path/pagina_inicial_video_aovivo.html`) fica num
fragmento em cache de 60 segundos (`pagina_inicial.html:24`). Ela aparece quando algum registro
do app de vídeos está em transmissão. O registro é lido direto, sem passar pelo documento
(`transmissao_ao_vivo`, `cmj/core/templatetags/common_cmj_tags.py::transmissao_ao_vivo`), e, com
mais de um, vale o criado por último (`cmj/videos/models.py::Video.Meta`). A data de criação do
registro é a de publicação que a busca do canal devolve quando o acha, em geral o momento do
agendamento, e não muda mais (`cmj/videos/functions.py::pull_youtube`). O título do quadro é "TV
Câmara - Ao Vivo". O player é um `iframe` do YouTube (`youtube.com/embed`), sem isolamento,
carregado ao abrir a capa, com reprodução automática permitida.

O "TV Câmara" (`_templates/v2018/path/pagina_inicial_ultimos_videos.html`) abre o fragmento em
cache de 7 dias (`pagina_inicial.html:31`, `pagina_inicial_parte3.html:2`) e termina com o link
"VEJA MAIS VÍDEOS", para `/galerias/videos`. Os vídeos são escolhidos por `get_ultimos_videos`
(`cmj/sigad/views.py::PaginaInicialView.get_ultimos_videos`), sobre os dados do vídeo copiados no
documento:

- olha os 100 documentos de vídeo mais novos que o anônimo vê, de qualquer classe, com a marca
  de aparecer nas listagens; o template chama a regra sem usuário;
- primeiro pega os agendados, até quatro, sem olhar a data de estreia;
- se faltar, completa com os demais, pulando os que estão ao vivo ou agendados, e de cada
  programa diário deixa entrar só o primeiro. O programa diário é reconhecido por quatro nomes
  fixos no código, procurados no título em minúsculas
  (`cmj/sigad/views.py::PaginaInicialView.get_ultimos_videos`): "manhã cmj", "doação de corpos",
  "nada se perde" e "sessão ordinária";
- os escolhidos vão da publicação mais nova para a mais antiga e, no empate, da criação mais
  nova para a mais antiga (`cmj/sigad/views.py::PaginaInicialView.get_ultimos_videos`).

Cada cartão (`_templates/v2018/path/path_galeria_video_item.html`) tem a miniatura, do YouTube,
como fundo de CSS, pedida ao abrir a capa (`path_galeria_video_item.html:7`), a duração, o
título, que sai como HTML, as visualizações, as curtidas e há quanto tempo o vídeo foi
publicado. O agendado mostra "ESTREIA PROGRAMADA" e a data, sem duração nem contagens.

O estado do vídeo (gravado, ao vivo ou agendado) é o que o YouTube devolveu na última coleta do
app de vídeos. A coleta roda em tasks da fila `cq_videos`: acha os vídeos novos do canal, cria o
registro e, na mesma execução, o documento da galeria (`cmj/videos/tasks.py:151` a `153`);
depois revisita os que estão ao vivo a cada 5 minutos e os agendados na hora da estreia mais
próxima, se ela cair na próxima hora, e, passada a estreia, a cada minuto
(`cmj/videos/tasks.py:70` e `108` a `128`). A cada revisita, a publicação do documento passa a
ser o início real da transmissão, quando há
(`cmj/videos/functions.py::pull_youtube_metadata_video`). O registro guarda o início e o fim reais
da transmissão, mas não quando a coleta mudou o estado. A coleta só regrava o registro quando o
serviço responde com sucesso (`cmj/videos/functions.py:58` a `56`): numa falha, como a cota
esgotada, o registro fica com o estado anterior, e o que estava ao vivo continua a ser revisitado a
cada 5 minutos (`cmj/videos/tasks.py:54` a `72`). Com `DEBUG` ligado a coleta não roda
(`cmj/videos/functions.py::DEBUG_TASKS`).

## O que os dados mostram

| Medida | Quantidade |
| --- | --- |
| Registros de vídeo do canal | 2.593, todos como vídeo gravado; nenhum ao vivo nem agendado |
| Desses, com página no `cms` | 2.593, uma por registro, todas na seção `galerias/videos`, públicas, com endereço e a marca de listagem |
| Páginas de vídeo sem registro, das seções antigas | 326, a mais nova de 2019-11-08; nenhuma entre as 100 mais novas com data de publicação |
| Páginas de vídeo sem data de publicação | 1, a única restrita, com endereço e a marca de listagem: "Sessão ordinária 15/05/2019" (página 8601), de uma seção antiga, sem registro |
| Páginas de vídeo com publicação futura | 0 |
| Instantes de publicação com mais de uma página de vídeo | 59 |
| Registros com dados de transmissão | 1.756 |
| Transmissões em que a publicação da página é o início real | 1.743; nas outras 13, a publicação ficou até 118 horas antes do início real |
| Transmissões nos últimos 90 dias | 33, somando 46 horas; no mesmo período entraram 39 vídeos |
| Atraso do início real sobre o horário agendado | mediana de 6 minutos; 90% até 22 minutos; 99% até 106 minutos |
| Duração das transmissões | mediana de 1,2 hora; 90% até 2,8 horas; 99,9% até 10,6 horas; a mais longa, 13,1 horas |
| Transmissões simultâneas no último ano | 55 pares, em 37 dias, de 170 transmissões; cerca de 69 horas com duas no ar, de 239 horas transmitidas; nunca mais de duas |
| Desses pares, do mesmo evento | 49, somando 68 horas: 15 com o mesmo título, 31 com uma cópia marcada "vertical" no título e 3 com o título mudado. Os outros 6, somando 40 minutos, são a reunião da CCJ no começo ou no fim de uma sessão ordinária |
| Registros com "vertical" no título | 35, de 2026-02-09 a 2026-08-25, todos públicos e com a marca de listagem; 12 entre as 100 páginas de vídeo mais novas |
| Programas diários entre os 100 vídeos mais novos | 37 de "sessão ordinária"; nenhum dos outros três, cujos últimos vídeos são de 2025-06-30 ("manhã cmj"), 2024-10-02 ("nada se perde") e 2022-12-15 ("doação de corpos") |
| Dias do último ano em que a regra dos programas diários muda os quatro vídeos | 246 de 365, sempre por haver duas ou mais sessões ordinárias entre os quatro mais novos |
| Custo das consultas, em 2026-12-05 | candidatos: cerca de 5 ms, sobre as 2.919 páginas de vídeo; transmissão pelo estado: cerca de 2 ms, conferindo os 2.593 registros, sem índice no estado |

A regra de hoje escolhe quatro vídeos, publicados entre 2026-11-25 e 2026-12-03, todos com
página no `cms`. A mesma regra, aplicada às páginas de vídeo do `cms` com o estado lido do
registro que cada uma aponta, dá os mesmos quatro, na mesma ordem.

Nos 55 pares de transmissões simultâneas do último ano, a transmissão que começou por último e o
registro criado por último são diferentes em 20.

O banco de desenvolvimento é uma cópia, e nele a coleta não roda: por isso não há vídeo ao vivo
nem agendado. Também não há agendado que nunca começou: no YouTube ele continua agendado, e a
coleta o mantém assim enquanto o canal não o apaga. As miniaturas são todas de `i.ytimg.com`, e
o endereço de cada uma contém o identificador do vídeo; nenhuma página do espelho do canal tem
imagem própria (`videos.md`).

A política de privacidade do portal, que já está no `cms`, fala dos cookies do próprio portal,
diz que eles não coletam informação pessoal e não cita o YouTube nem outro serviço de fora.

## Escopo

- App que recebe o código: `cmj.cms`. A escolha dos vídeos e os dois blocos ficam num módulo de
  serviços próprio; o desenho, em dois parciais da pasta da capa,
  `_templates/v8/v8/partials/cms/capa/`.
- Pontos de entrada: nenhum novo. Os blocos aparecem na raiz do portal com a troca de portal
  ligada, pela tela da capa da E1.
- Legado tocado: `_frontend/v8/src/css/temas/oficial/elementos.css` (o cartão da transmissão e a
  regra do título do cartão de vídeo, que passa a valer para o nível recebido), que pede rebuild
  do v8; `_templates/v8/v8/partials/cms/cartao_de_video.html` (o nível do título passa a ser
  recebido, com o de hoje como padrão); `cmj/cms/services/s_capa.py` (o registro dos blocos);
  `cmj/cms/conferencia/capa.py`; e a CMS-CAP-046 de `capa-destaques.md`, que ganha a exceção
  das miniaturas (D8). O sigad e o app de vídeos são só lidos, e as tasks do app de vídeos não
  mudam.
- O migrador não muda, e não há migration.
- Fica para depois: as sessões (E4) e os popups (E5); a ilha que toca a transmissão na própria
  capa (trabalho de frontend do v8); o modo sem cookies e o clique para carregar o player nas
  páginas de vídeo e no bloco de incorporação (F7); o cache da capa (F2).

## Regras

### Escolha dos vídeos da TV Câmara

- CMS-CVI-001 [implementado] Os candidatos são as 100 páginas do tipo vídeo mais novas, de qualquer
  seção, que o usuário lê (D6) e que têm endereço, a marca de aparecer nas listagens e data de
  publicação já chegada no momento do pedido, da publicação mais nova para a mais antiga, depois
  pela criação mais nova e pelo número da página, como na lista de vídeos (`videos.md`,
  CMS-VID-020). A página sem data de publicação, ou com publicação futura, não é candidata,
  qualquer que seja a leitura do usuário. O estado de transmissão e a data de estreia de cada
  uma são lidos do registro do vídeo que ela aponta (D2); a página sem registro conta como vídeo
  gravado. Evidência: `cmj/cms/services/s_capa_videos.py::PaginasDeVideoDaCapa`,
  `cmj/cms/services/s_capa_videos.py::CandidatosDaTvCamara`.
- CMS-CVI-002 [implementado] Primeiro entram os agendados, na ordem dos candidatos, até quatro. Só
  entra o agendado que tem data de estreia e cuja estreia foi há menos de 24 horas, ou ainda não
  chegou (D3). Evidência: `cmj/cms/services/s_capa_videos.py::EscolhaDaTvCamara.dos`,
  `cmj/cms/services/s_capa_videos.py::JanelaDoRegistro`.
- CMS-CVI-003 [implementado] Se faltar vídeo, a lista é completada com os gravados, na ordem dos
  candidatos. O que está ao vivo ou agendado não entra por aqui, nem o agendado que ficou de fora
  pela CMS-CVI-002, nem o registro em transmissão que ficou de fora pela CMS-CVI-012.
  Evidência: `cmj/cms/services/s_capa_videos.py::EscolhaDaTvCamara.dos`.
- CMS-CVI-004 [implementado] Entre os gravados, de cada programa diário entra só o mais novo. O
  programa diário é reconhecido por um nome contido no título, comparado em minúsculas, de uma
  lista fechada, num lugar só, no código, com os quatro nomes de hoje: "manhã cmj", "doação de
  corpos", "nada se perde" e "sessão ordinária" (D4). O título com mais de um nome entra se um
  deles ainda não tem vídeo escolhido, e conta para o primeiro desses, na ordem da lista.
  Evidência: `cmj/cms/services/s_capa_videos.py::ProgramasDiarios`,
  `cmj/cms/services/s_capa_videos.py::EscolhaDaTvCamara.dos`.
- CMS-CVI-005 [implementado] Os escolhidos, no máximo quatro, vão na ordem dos candidatos: da
  publicação mais nova para a mais antiga, depois pela criação mais nova e pelo número da
  página. Evidência: `cmj/cms/services/s_capa_videos.py::PaginasDeVideoDaCapa.linhas`,
  `cmj/cms/services/s_capa_videos.py::EscolhaDaTvCamara.dos`.
- CMS-CVI-006 [implementado] Sem nenhum vídeo para o usuário, o bloco não aparece, nem como espaço
  vazio (`capa-destaques.md`, CMS-CAP-034). Evidência:
  `cmj/cms/services/s_capa_videos.py::VideosDaCapaProntos`,
  `cmj/cms/services/s_capa.py::MontadorDaCapa`.

### Transmissão ao vivo

- CMS-CVI-010 [implementado] A transmissão ao vivo é a página do tipo vídeo que o usuário lê (D6),
  que tem endereço, a marca de aparecer nas listagens e data de publicação já chegada no
  momento do pedido, e cujo registro de vídeo está em transmissão (D2), dentro da janela da
  CMS-CVI-012. A página sem data de publicação, ou com publicação futura, não conta, para
  ninguém. Com mais de uma, vale só a que começou por último, que é a de publicação mais nova,
  depois a de criação mais nova e a de número maior (D5). O registro em transmissão que ainda não
  tem página no `cms` não aparece. Evidência:
  `cmj/cms/services/s_capa_videos.py::TransmissaoAoVivo`,
  `cmj/cms/services/s_capa_videos.py::PaginasDeVideoDaCapa.linhas`.
- CMS-CVI-011 [implementado] O estado é lido do registro a cada pedido: o bloco aparece enquanto o
  registro diz que há transmissão, dentro da janela da CMS-CVI-012, e some quando a coleta muda
  o estado ou quando a janela passa. Sem transmissão, o bloco não aparece. Evidência: `cmj/cms/services/s_capa_videos.py::BlocoDaTransmissaoAoVivo`, `cmj/cms/services/s_capa_videos.py::TransmissaoAoVivo.de`.
- CMS-CVI-012 [implementado] Só conta como transmissão o registro cujo início real, lido do registro,
  ou, sem ele, a publicação da página, foi há menos de 24 horas (D7). O registro em transmissão
  fora dessa janela não aparece em nenhum dos dois blocos: nem como transmissão, nem como vídeo
  gravado. Evidência: `cmj/cms/services/s_capa_videos.py::JanelaDoRegistro`,
  `cmj/cms/services/s_capa_videos.py::TransmissaoAoVivo.de`.

### Blocos na capa

- CMS-CVI-020 [implementado] O bloco da transmissão ao vivo fica entre o Acesso Rápido e os
  destaques principais, emendado a eles (`capa-destaques.md`, CMS-CAP-034 e D14). O título dele, de segundo nível, é
  "Ao vivo agora na TV Câmara", e o da transmissão, de terceiro. A miniatura, o título e o botão
  "Assistir agora" levam à página do vídeo, onde está o player. A capa não tem player (D1).
  Evidência: `cmj/cms/services/s_capa_videos.py::BlocoDaTransmissaoAoVivo`, `_templates/v8/v8/partials/cms/capa/transmissao-ao-vivo.html:4`, `_templates/v8/v8/partials/cms/capa/transmissao-ao-vivo.html:6-8`.
- CMS-CVI-021 [implementado] O bloco "TV Câmara" é registrado depois dos destaques e das sessões e
  antes das notícias, com título de segundo nível. Cada vídeo sai no cartão da
  lista de vídeos (`videos.md`, CMS-VID-021 e 022), com título de terceiro nível: miniatura,
  duração, título, que é o link para a página, data de publicação e contagens; o agendado sai
  marcado como "Estreia programada", com a data. O título do cartão tem o mesmo tamanho e as
  mesmas margens na capa e na lista de vídeos. Evidência: `cmj/cms/services/s_capa.py::BlocosDaCapa.todos`, `_templates/v8/v8/partials/cms/capa/tv-camara.html:7`, `_templates/v8/v8/partials/cms/cartao_de_video.html:6`, `_frontend/v8/src/css/temas/oficial/elementos.css:829`.
- CMS-CVI-022 [implementado] Na linha do título, à direita, o link "Veja mais vídeos" leva à seção do espelho do
  canal, que é a seção das páginas de vídeo que apontam um registro (`videos.md`, CMS-VID-002;
  hoje `galerias/videos`), pelo endereço gravado dela, quando o usuário a lê. A seção é a da
  candidata mais nova que aponta um registro, sem endereço fixo nos serviços (D9); sem ela, ou
  sem leitura da seção, o link não aparece. Evidência: `cmj/cms/services/s_capa_videos.py::SecaoDoCanal`, `_templates/v8/v8/partials/cms/capa/tv-camara.html:4`.
- CMS-CVI-023 [implementado] A página restrita aparece marcada como restrita para quem a lê
  (`videos.md`, CMS-VID-024; D6). Evidência: `_templates/v8/v8/partials/cms/capa/transmissao-ao-vivo.html:3`, `_templates/v8/v8/partials/cms/capa/transmissao-ao-vivo.html:7`, `_templates/v8/v8/partials/cms/cartao_de_video.html:3`.
- CMS-CVI-024 [implementado] Os dois blocos ocupam a largura toda da capa. Os cartões da TV Câmara
  ficam os quatro lado a
  lado em tela larga, dois a dois na média e um sob o outro em tela estreita, para nenhum sobrar
  sozinho na fileira. A transmissão é uma tarja na zona azul da capa (`--cor-zona`),
  de ponta a ponta do `v8-main`, com o conteúdo alinhado ao resto da capa (D10); sem espaço entre
  ela e os destaques, os dois formam uma zona só (`capa-destaques.md`, CMS-CAP-031):
  - a miniatura fica ao lado do texto; em tela estreita, acima dele
    e na largura toda;
  - só o aviso "Ao vivo agora" leva a cor de acento (V8-TEMA-019). O ponto dele pulsa três vezes, em
    menos de cinco segundos, e para; com `prefers-reduced-motion`, não pulsa;
  - o botão é claro, com a letra na cor da tarja.

  A miniatura da transmissão e a de todo cartão de vídeo, na capa e na lista, têm o sinal de tocar no
  canto de baixo, à esquerda, com 70% de opacidade, e opaco com o ponteiro sobre a miniatura (D11).

  Evidência: `_frontend/v8/src/css/temas/oficial/capa.css:371`, `_frontend/v8/src/css/temas/oficial/capa.css:333`, `_frontend/v8/src/css/temas/oficial/capa.css:404-495`, `_frontend/v8/src/css/temas/oficial/elementos.css:802`, `_frontend/v8/src/css/temas/oficial/elementos.css:388`, `_frontend/v8/src/css/temas/oficial/capa.css:625`, `_frontend/v8/src/css/temas/oficial/capa.css:632`.

### Conferência

- CMS-CVI-030 [implementado] A camada `capa` do `cms_conferir` compara, para o anônimo, os quatro
  vídeos do quadro do portal atual com os do bloco do `cms`, na mesma ordem, pela origem das
  páginas. Da transmissão ao vivo, confere que a do `cms`, quando há, está entre os registros que
  o portal atual tem em transmissão; com um só registro em transmissão, os dois lados mostram o
  mesmo, e a transmissão que só o portal atual mostra sai como divergência. Com o tipo da capa
  ligado no servidor, confere que a tela mostra os mesmos títulos no bloco "TV Câmara".
  Evidência: `cmj/cms/conferencia/capa.py::ConferidorDaCapa._tv_camara`,
  `cmj/cms/conferencia/capa.py::ConferidorDaCapa._ao_vivo`,
  `cmj/cms/conferencia/capa.py::ConferidorDaCapa._tela`.

## Requisitos de segurança

Modelagem feita em 2026-12-05 sobre os dois blocos, pelos sete itens da varredura de
`docs/specs/README.md`.

- CMS-CVI-040 [implementado] As páginas são buscadas pelo serviço da página, com o usuário da
  requisição, e a seção do link, pelo serviço da seção. O registro do vídeo só é lido por meio
  de uma página que o usuário lê (`videos.md`, CMS-VID-030): a página que deixou de ser lida
  some dos dois blocos sem cópia nova. Item da varredura: 1. Evidência: `cmj/cms/services/s_capa_videos.py::PaginasDeVideoDaCapa.linhas`, `cmj/cms/services/s_capa_videos.py::SecaoDoCanal.endereco`.
- CMS-CVI-041 [implementado] Do registro do vídeo saem só o estado de transmissão, a data de estreia,
  a duração, as contagens e a miniatura, já conferidos (`videos.md`, CMS-VID-031 e 033). A
  consulta dos candidatos lê do registro só o estado e a data de estreia, e a da transmissão, só
  o estado e o início real; o restante dos dados guardados não é lido nelas. O identificador do
  vídeo só aparece dentro do endereço da miniatura, como na lista de vídeos (`videos.md`,
  CMS-VID-031 e 032); não sai em texto, atributo nem link próprio. Quem criou ou alterou a
  página ou o registro não aparece. Item da varredura: 2. Evidência: `cmj/cms/services/s_capa_videos.py::CandidatoDaTvCamara`, `cmj/cms/services/s_capa_videos.py::CandidatosDaTvCamara`, `cmj/cms/services/s_capa_videos.py::TransmissaoAoVivo`.
- CMS-CVI-042 [implementado] Os blocos não leem parâmetro nenhum da requisição. O endereço dos
  cartões e o do link vêm dos caminhos gravados no `cms`, e o da miniatura só é usado se for
  `https` e de host da lista fechada (`videos.md`, CMS-VID-032). Item da varredura: 3.
  Evidência: `cmj/cms/services/s_capa_videos.py::SecaoDoCanal.endereco`,
  `cmj/cms/services/s_videos.py::MiniaturasAceitas`, `cmj/cms/views/v_capa.py::CapaDoCmsView`.
- CMS-CVI-043 [implementado] Título e marcas saem com escape, sem marcação: hoje o título do cartão
  sai como HTML. Os nomes dos programas diários são comparados como texto, sem expressão montada
  a partir de dado. Nenhum HTML de conteúdo é montado por script. Item da varredura: 4.
  Evidência: `cmj/cms/services/s_capa_videos.py::ProgramasDiarios.contidos`,
  `_templates/v8/v8/partials/cms/capa/transmissao-ao-vivo.html:7`.
- CMS-CVI-044 [implementado] Os dois blocos não põem na capa player, script, quadro nem fonte de
  outra origem (D1). O único pedido deles a outra origem é o das miniaturas: até cinco imagens,
  sem script, de host da lista fechada, pedidas sem o endereço da página e com carregamento
  adiado pelo navegador. É o primeiro pedido da capa a outra origem, numa exceção à
  `capa-destaques.md`, CMS-CAP-046, parecida com a da `incorporacao.md`, CMS-INC-012 (D8). O
  player só carrega na página do vídeo, que o visitante escolhe abrir. Item da varredura: 5.
  Evidência: `_templates/v8/v8/partials/cms/capa/transmissao-ao-vivo.html:4`, `_templates/v8/v8/partials/cms/cartao_de_video.html:4`.
- CMS-CVI-045 [implementado] A resposta da capa para o anônimo não leva nada de um usuário, e a de
  quem entrou é privada (`capa-destaques.md`, CMS-CAP-045). A falha de um bloco fica registrada
  só com o nome da classe do erro, sem título nem endereço. Item da varredura: 5.
  Evidência: `cmj/cms/services/s_capa.py::MontadorDaCapa.montar`,
  `cmj/cms/views/v_capa.py::CapaDoCmsView`.
- CMS-CVI-046 [implementado] Os dois blocos fazem um número fixo de consultas, qualquer que seja o
  número de vídeos. A consulta dos candidatos traz do banco no máximo 100 páginas, com só o
  estado e a data de estreia do registro de cada uma. A busca da transmissão confere o estado de
  todos os registros numa consulta (cerca de 2 ms sobre 2.593 registros, em 2026-12-05) e traz
  no máximo cinco páginas em transmissão, com só o estado e o início real do registro. Os dados
  do cartão (duração, contagens e miniatura) são lidos de no máximo cinco registros: os quatro
  escolhidos e a transmissão. Os blocos não geram miniatura, não disparam task e não fazem
  requisição do servidor a outra origem: os dados do vídeo são os já guardados pelo app de
  vídeos. Itens da varredura: 6 e 7. Evidência: `cmj/cms/services/s_capa_videos.py::PaginasDeVideoDaCapa.linhas`, `cmj/cms/services/s_capa_videos.py::BlocoDaTransmissaoAoVivo.dados`, `cmj/cms/services/s_capa_videos.py::BlocoDaTvCamara.dados`.

## Desenho

| Peça | Onde | Padrão | Papel |
| --- | --- | --- | --- |
| `CandidatoDaTvCamara` | serviços | Value Object | Número da página, seção, publicação, título, visibilidade, registro apontado, estado e data de estreia |
| `CandidatosDaTvCamara` | serviços | Query Object | As até 100 páginas de vídeo mais novas que o usuário lê, com data de publicação já chegada, na ordem da CMS-CVI-001, com o estado e a estreia lidos do registro na mesma consulta; relógio recebido no construtor |
| `ProgramasDiarios` | serviços | Specification | A lista fechada dos nomes e quais deles um título contém (CMS-CVI-004) |
| `JanelaDoRegistro` | serviços | Specification | Se uma data, a estreia do agendado ou o início da transmissão (o real ou, sem ele, a publicação da página), existe e foi há menos de 24 horas, ou ainda não chegou, pelo relógio recebido no construtor (CMS-CVI-002 e 012) |
| `EscolhaDaTvCamara` | serviços | Strategy | A regra de CMS-CVI-002 a 005 sobre os candidatos, sem consulta, com `ProgramasDiarios` e `JanelaDoRegistro` injetados |
| `TransmissaoAoVivo` | serviços | Query Object | Até cinco páginas de vídeo que o usuário lê, com data de publicação já chegada, cujo registro está em transmissão, na ordem da CMS-CVI-010, com o início real lido do registro numa consulta; fica a primeira que a `JanelaDoRegistro` injetada aceita (CMS-CVI-010 e 012); relógio recebido no construtor |
| `PaginasDeVideoDaCapa` | serviços | Template Method | A base das duas consultas acima: os filtros, a ordem e o teto; cada uma diz o filtro próprio e o que lê do registro (decidido na implementação) |
| `SecaoDoCanal` | serviços | Repository | A seção da candidata mais nova que aponta um registro e o endereço gravado dela, pelo serviço da seção, quando o usuário a lê; nenhum endereço fixo (CMS-CVI-022, D9) |
| `VideosDaCapaProntos` | serviços | Value Object | Título, cartões e o endereço de "Veja mais vídeos"; falso sem cartão, para o bloco não aparecer |
| `BlocoDaTransmissaoAoVivo` | serviços | Strategy | Um `BlocoDaCapa` (nome `transmissao-ao-vivo`, ordem 9); monta o cartão com o `MontadorDeVideos.cartoes` da D10 |
| `BlocoDaTvCamara` | serviços | Strategy | Um `BlocoDaCapa` (nome `tv-camara`, ordem 40); junta candidatos, escolha, cartões e link |
| `BlocosDaCapa.padrao()` | serviços | Registry | Ganha os dois blocos |
| `partials/cms/capa/transmissao-ao-vivo.html`, `partials/cms/capa/tv-camara.html` | templates | | O desenho dos dois blocos |
| `partials/cms/cartao_de_video.html` | templates | | Recebe o nível do título, com o de hoje como padrão |
| Cartão da transmissão e título do cartão de vídeo | `capa.css` e `elementos.css` | | A tarja da transmissão (CMS-CVI-024), no `capa.css`; a regra do título do cartão passa a valer para o nível recebido, `[data-cms="cartao-de-video"] :is(h2, h3)` (CMS-CVI-021) |
| `ConferidorDaCapa` | conferência | | Ganha as duas comparações (CMS-CVI-030) |

Os blocos seguem o contrato `BlocoDaCapa` sem herdar dele, como o de Acesso Rápido, num módulo
próprio, `cmj/cms/services/s_capa_videos.py`, que o `s_capa.py` importa para o registro; assim
não há importação circular, e o `s_capa.py` continua sendo a moldura. Os cartões reaproveitam o
`CartaoDeVideo` e o `MontadorDeVideos.cartoes` da D10, que leem os endereços, as imagens
próprias e os registros em consultas fixas.

A transmissão é buscada numa consulta própria, e não como a primeira em transmissão entre as
100 candidatas: cada bloco faria então a consulta das candidatas, a mais cara das duas (cerca de
5 ms contra 2 ms, em 2026-12-05). O teto de cinco páginas em transmissão cobre as duas
simultâneas medidas e o registro preso, que fica atrás da transmissão nova por ter publicação
mais antiga.

Sem componente Vue: os dois blocos são HTML do Django (`roteiro.md`, CMS-ROT-014 a 017).

Casos que os testes cobrem, tirados dos dados: a página restrita sem data de publicação e com
"sessão ordinária" no título, lida por um leitor de restritos e pelo superusuário, que não é
candidata nem tira a sessão mais nova do bloco (CMS-CVI-001 e 004); duas transmissões no ar,
escolhida a de publicação mais nova (CMS-CVI-010); o registro em transmissão com início real há
mais de 24 horas, fora dos dois blocos (CMS-CVI-012); a página sem registro (CMS-CVI-001); a
página sem endereço, que não ocupa vaga na TV Câmara nem tira a transmissão seguinte
(CMS-CVI-001 e 010); e o empate de publicação desfeito pela criação (CMS-CVI-005). O cartão da
capa e o da lista de vídeos são conferidos em captura de tela, a 1280 e a 390 de largura, com o
mesmo título.

## Diferenças esperadas na conferência

- A transmissão ao vivo é um cartão que leva à página do vídeo; o player não está na capa (D1).
- A transmissão cuja página não tem a marca de listagem, ou não é lida pelo anônimo, aparece
  hoje e não no `cms`. A que começou sem página aparece no `cms` depois que o migrador a copia:
  com o intervalo padrão dele (60 s), em geral um minuto depois; o atraso real é medido na F2
  (D2).
- Com duas transmissões no ar, o `cms` mostra a que começou por último, e o portal atual, o
  registro criado por último, que em geral é o agendado por último; nos 55 pares do último ano,
  a escolha seria outra em 20 (D5).
- O registro em transmissão com início real há mais de 24 horas, preso por falha da coleta,
  aparece hoje e não no `cms` (D7). No banco de desenvolvimento não há caso.
- O agendado sem data de estreia, ou com a estreia há mais de 24 horas, entra hoje e não no
  `cms` (D3). No banco de desenvolvimento não há caso.
- Quem lê restritas pode ver um vídeo restrito entre os quatro (D6). A página sem data de
  publicação, ou com publicação futura, não entra para ninguém; o anônimo vê a mesma lista de
  hoje, que só tem o que já foi publicado.
- O cartão mostra a data de publicação no lugar de "há quanto tempo", como a lista de vídeos
  (`videos.md`, D3).
- A miniatura é pedida com carregamento adiado e sem o endereço da página; hoje ela é fundo de
  CSS, pedido ao abrir a capa (D8).
- O estado é o do registro no momento do pedido; hoje a transmissão fica até 60 segundos em
  cache, e os quatro vídeos, até 7 dias, com o cache derrubado a cada gravação de documento.

Conferência em desenvolvimento, em 2026-12-05 (`cms_conferir --camada capa`, no servidor de
desenvolvimento desta árvore, com a sessão do banco em somente leitura): os 4 vídeos do quadro
"TV Câmara" do portal atual são os 4 do bloco do `cms`, na mesma ordem, e a tela mostra os
mesmos 4 títulos; não há registro em transmissão no banco de desenvolvimento (0 conferidos);
nenhuma diferença. Prints em 1280 e 390 de largura, com as miniaturas trocadas por um retângulo
neutro, para o navegador não pedir nada a outra origem: em 1280, os quatro cartões lado a lado,
com 298 px, a mesma largura da lista de vídeos, e o título com o mesmo tamanho, as mesmas
margens, a mesma entrelinha e o mesmo peso nas duas telas (16 px, de segundo nível na lista e
de terceiro na capa); em 390, um sob o outro. O cartão da transmissão, sem caso no banco, foi
conferido com um cartão de exemplo montado na própria página: 827 de 1240 px em 1280, dois
terços, centrado, e a largura toda em 390.

Decisões tomadas na implementação, em 2026-12-05, pela opção que seria a recomendada:

- As duas consultas de páginas de vídeo, a das candidatas e a da transmissão, partem de uma
  base comum, `PaginasDeVideoDaCapa` (Template Method), com os filtros, a ordem e o teto; cada
  uma diz o filtro próprio e o que lê do registro. A peça não estava no desenho.
- O cartão da transmissão é um parcial próprio com a marcação do cartão de vídeo
  (`data-cms="cartao-de-video"`), para herdar a borda, a miniatura e o título, mas só com a
  miniatura, a marca "Ao vivo agora", a marca de restrita, o título e o botão, como a CMS-CVI-020 lista:
  sem data, duração nem contagens. A marca é fixa: o bloco só tem página cujo registro está em
  transmissão.
- O nível do título do cartão de vídeo chega pela variável `nivel_do_titulo`, com 2 como
  padrão; a lista de vídeos não muda.
- A janela de 24 horas é aberta no limite, para a estreia do agendado e para o início da
  transmissão (CMS-CVI-002 e 012), numa só `JanelaDoRegistro`: a data de exatamente 24 horas
  atrás já fica de fora, que é a leitura do "até 24 horas depois dela" da D3 e do "há menos de 24
  horas" da D7; a estreia futura fica dentro. A data guardada sem fuso é lida em UTC, o fuso das
  datas do serviço de vídeo, e o valor que não é data conta como ausente: o agendado sem estreia
  não entra, e a transmissão sem início real usa a publicação da página.
- A conferência conta os registros em transmissão do portal atual
  (`capa_transmissoes_conferidas`) e aponta duas diferenças: a transmissão do `cms` que não está
  entre eles e o portal atual com transmissão sem nenhuma no `cms`.
- O link "Veja mais vídeos" fica à direita, abaixo dos cartões, como hoje.
- A CMS-CAP-046 de `capa-destaques.md` ganhou a exceção das miniaturas (D8), com teste.

## Riscos de segurança

Nenhum novo: a parte só lê o legado. Do quadro de hoje, o título do cartão como HTML
(`_templates/v2018/path/path_galeria_video_item.html:25`), parecido com o já registrado para o
título do documento, e o player sem isolamento carregado ao abrir a capa
(`_templates/v2018/path/pagina_inicial_video_aovivo.html:11`) não passam para o `cms`
(CMS-CVI-043 e 044). O pedido das miniaturas ao serviço de vídeo, que hoje a capa faz ao abrir,
continua, com carregamento adiado e sem o endereço da página (CMS-CVI-044, D8).

## Dúvidas

- D1. O player da transmissão ao vivo na capa (CMS-CVI-020 e 044). O `iframe` do YouTube,
  carregado ao abrir a página, faz o navegador do visitante pedir ao Google o player e os
  scripts dele e receber cookies e armazenamento local do serviço antes de qualquer ação. O modo
  `youtube-nocookie.com` adia os cookies até o visitante tocar o vídeo, mas o player e os
  scripts continuam vindo do Google na abertura. A capa é a página mais aberta do portal; houve
  33 transmissões, com 46 horas no ar, nos últimos 90 dias; e a política de privacidade não cita
  o serviço. A LGPD pede necessidade e transparência (art. 6º, III e VI). Além disso, o `iframe`
  é o único elemento do `cms` que carrega conteúdo de outra origem, além da miniatura do vídeo
  do canal, e só no bloco de incorporação (`incorporacao.md`, CMS-INC-012); a lista de áudios já
  deixou o player fora dos cartões pelo mesmo motivo (`audios.md`, D2); e o script do VLibras,
  de outra origem, só carrega depois que a pessoa liga o botão
  (`docs/specs/v8/barra-acessibilidade.md`, V8-ACE-030). Opções: (a) o player na capa, como
  hoje, com o isolamento do bloco de incorporação, carregado ao abrir a capa; (b) o mesmo player
  pelo `youtube-nocookie.com`, também carregado ao abrir a capa; (c) sem player na capa: um
  cartão com a miniatura, a marca "Ao vivo agora" e o título, que leva à página do vídeo, onde
  está o player; a ilha que troca o cartão pelo player depois do clique, já sem cookies, fica
  para o trabalho de frontend do v8, como a do carrossel (`capa-destaques.md`, D3); (d) essa
  ilha já nesta parte. Na opção (c), o Google ainda recebe o IP e o navegador de quem abre a
  capa, pelos pedidos das miniaturas, mas sem script, sem cookie do player e sem o endereço da
  página, como na lista de vídeos; essa exposição é tratada na D8. Recomendação: (c): a capa
  não carrega player nem script do serviço de vídeo sem ação do visitante; a CMS-INC-012 não
  ganha exceção nova; a capa fica leve; e o visitante chega ao player com um clique. Com (a) ou
  (b) a capa carrega o player para quem não quer assisti-lo, e (d) põe Vue na capa por um ganho
  que cabe no trabalho de frontend do v8 (CMS-ROT-015 e 016). A troca do player das páginas de
  vídeo e do bloco de incorporação, para o modo sem cookies e o clique para carregar, é assunto
  do aviso da LGPD, na F7.
  Decisão (2026-12-05, por delegação do responsável, na recomendação): (c).
- D2. De onde partem as escolhas (CMS-CVI-001 e 010). Opções: (a) os dois blocos partem das
  páginas de vídeo do `cms` que o usuário lê, e o estado vem do registro que a página aponta,
  como na lista de vídeos (`videos.md`, CMS-VID-030); o registro sem página não aparece; (b)
  como hoje: a TV Câmara pelas páginas, e a transmissão ao vivo direto do registro, sem página
  e, por isso, sem link; (c) os dois direto dos registros. Hoje os 2.593 registros têm página, e
  o documento é criado na mesma execução da coleta que cria o registro. Com o intervalo padrão
  do migrador (60 s), a transmissão que começa sem página aparece, em geral, um minuto depois; o
  atraso real é medido na F2. Com (a), a redação tira um vídeo da capa como o tira das listas,
  pela visibilidade ou pela marca de listagem, e o cartão leva à página. Recomendação: (a).
  Decisão (2026-12-05, por delegação do responsável, na recomendação): (a).
- D3. Os agendados (CMS-CVI-002 e 003). Hoje eles entram primeiro, sem olhar a data de
  estreia. Um evento agendado que não acontece continua agendado no YouTube, e a coleta o mantém
  assim: na capa de hoje ele ocuparia um dos quatro lugares, com "Estreia programada" e uma
  data passada, até o canal apagá-lo. No histórico, o início real veio 6 minutos depois do
  horário agendado na mediana e até 106 minutos depois em 99% dos casos. Opções: (a) como hoje;
  (b) os agendados não entram, e os quatro são sempre vídeos gravados; (c) como hoje, mas só
  entra o agendado com data de estreia, até 24 horas depois dela; o que passou disso não entra
  nem como gravado. Recomendação: (c): mantém o aviso da próxima transmissão, que é o motivo da
  regra de hoje, e a janela de 24 horas cobre com folga os atrasos medidos.
  Decisão (2026-12-05, por delegação do responsável, na recomendação): (c).
- D4. Os programas diários (CMS-CVI-004). Três dos quatro nomes não têm vídeo há mais de um
  ano, mas "sessão ordinária" está em 37 dos 100 vídeos mais novos, e a regra mudou os quatro
  vídeos em 246 dos últimos 365 dias. Opções: (a) a regra de hoje, com os quatro nomes numa
  lista fechada, num lugar só, no código; (b) sem a regra: os quatro gravados mais novos; (c)
  só "sessão ordinária". Recomendação: (a): é o mesmo conteúdo de hoje, os nomes sem vídeo não
  custam nada e voltam a valer se o programa voltar; a edição da lista pela redação cabe nas
  telas de operador (F3).
  Decisão (2026-12-05, por delegação do responsável, na recomendação): (a).
- D5. Transmissões ao mesmo tempo (CMS-CVI-010). No último ano, de 170 transmissões, houve 55
  pares no ar ao mesmo tempo, em 37 dias: cerca de 69 horas com duas no ar, de 239 horas
  transmitidas, e nunca mais de duas. Em 49 desses pares, somando 68 horas, é o mesmo evento
  transmitido duas vezes: a cópia marcada "vertical" no título, o mesmo título repetido ou a
  mesma solenidade com outro nome. Os outros 6, somando 40 minutos no ano, são a reunião da CCJ
  no começo ou no fim de uma sessão ordinária. Opções: (a) uma só: a que começou por último, que
  é a de publicação mais nova, porque a coleta grava o início real como publicação da página;
  hoje vale o registro criado por último, que em geral é o agendado por último, e a escolha muda
  em 20 dos 55 pares do último ano; (b) todas as que estão no ar, até duas, lado a lado. Com (b),
  em quase todo o tempo com duas no ar a capa mostraria o mesmo evento duas vezes; com (a), um
  evento diferente fica fora da capa cerca de 40 minutos por ano, e continua marcado como "Ao
  vivo agora" na lista de vídeos. A redação tira a cópia da capa e das listas pela marca de
  listagem (D2). O registro preso em transmissão por falha da coleta é tratado pela janela da
  D7, nas duas opções. Recomendação: (a). Revista em 2026-12-05, na revisão da spec: a primeira
  redação tratava a sobreposição como rara e dizia que (a) era como hoje; com a medição
  corrigida, a sobreposição é frequente, mas quase sempre do mesmo evento, e a decisão continua
  (a), agora pela transmissão que começou por último.
  Decisão (2026-12-05, por delegação do responsável, na recomendação): (a).
- D6. Para quem lê restritas (CMS-CVI-001, 010 e 023). Opções: (a) a escolha usa a leitura do
  usuário, como os destaques (`capa-destaques.md`, CMS-CAP-020) e as notícias dos parlamentares
  (`capa-parlamentares.md`, D4), e a página restrita sai marcada; (b) só páginas públicas, para
  todos, como hoje. Nas duas, a página sem data de publicação, ou com publicação futura, não
  entra, embora o leitor de restritos e o superusuário a leiam fora da capa: sem isso, a única
  página de vídeo sem data, restrita e com "sessão ordinária" no título, seria a primeira
  candidata para eles e tiraria da capa a sessão mais nova. Recomendação: (a).
  Decisão (2026-12-05, por delegação do responsável, na recomendação): (a).
- D7. O registro preso em transmissão (CMS-CVI-011 e 012). A coleta só regrava o registro quando
  o serviço responde com sucesso (`cmj/videos/functions.py:58` a `56`): numa falha, como a cota
  esgotada, o registro continua "ao vivo" até uma coleta dar certo (`cmj/videos/tasks.py:54` a
  `72`). Hoje esse registro aparece na capa, sem limite, como "TV Câmara - Ao Vivo". No
  histórico, a transmissão mais longa durou 13,1 horas, e 99,9% delas, até 10,6 horas. Opções:
  (a) como hoje, sem limite; (b) só conta como transmissão o registro cujo início real, ou, sem
  ele, a publicação da página, foi há menos de 24 horas; o que passou disso não entra em nenhum
  dos dois blocos, como o agendado da D3. A referência é o início real lido do registro, e não a
  publicação da página, porque em 13 das 1.756 transmissões a publicação ficou até 118 horas
  antes do início real. Recomendação: (b): o primeiro bloco depois do Acesso Rápido não anuncia
  "Ao vivo agora" um evento encerrado; a janela cobre com folga a transmissão mais longa; e a
  regra é a mesma do agendado. O custo é tirar da capa uma transmissão de mais de 24 horas, que
  não houve no histórico. A lista de vídeos continua a marcar o registro como ele está
  (`videos.md`, CMS-VID-022).
  Decisão (2026-12-05, por delegação do responsável, na recomendação): (b).
- D8. A miniatura de outra origem na capa (CMS-CVI-044). Os cartões dos dois blocos mostram a
  miniatura do registro, de `i.ytimg.com`, host do Google, como na lista de vídeos (`videos.md`,
  D2). Com ela, o navegador de quem abre a capa pede até cinco imagens a outra origem, e o Google
  recebe o IP e o navegador do visitante, sem script e sem o endereço da página. A E1 deixou a
  capa sem pedido a outra origem (`capa-destaques.md`, CMS-CAP-046), e a capa é a página mais
  aberta do portal. Hoje a capa do portal atual já pede essas quatro miniaturas a todo
  visitante, ao abrir a página, além do player da transmissão. Opções: (a) a miniatura do
  registro, como na lista de vídeos, com carregamento adiado pelo navegador e sem o endereço da
  página, numa exceção à CMS-CAP-046 parecida com a da CMS-INC-012; (b) os cartões da capa sem
  miniatura de fora, só com título e dados, até a guarda das miniaturas no portal; (c) guardar
  as miniaturas no portal nesta parte, o que pede ao servidor buscar 2.593 imagens de outra
  origem, contra a CMS-CVI-046. Recomendação: (a): a exposição é menor que a de hoje na mesma
  capa, é a que a D10 já aceitou nas listas de vídeos e é só de imagem; o cartão sem imagem
  empobrece o bloco mais visual da capa e dificulta reconhecer o vídeo; quem zera a exposição é
  a guarda das miniaturas no portal, que vale para a capa e para as listas de uma vez, e a
  transparência pede a menção ao serviço na política de privacidade, com o aviso da LGPD (F7).
  Decisão (2026-12-05, por delegação do responsável, na recomendação): (a).
- D9. Onde o bloco acha a seção do canal (CMS-CVI-022). O endereço `galerias/videos` hoje está
  só no migrador (`cmj/cms/migrador/transformacao.py::Acertos`), num módulo que importa o sigad, e
  os serviços não podem importá-lo (`roteiro.md`, CMS-ROT-012). Opções: (a) pelos dados: a seção da
  candidata mais nova que aponta um registro de vídeo, que pela CMS-VID-002 é a do espelho do canal,
  sem endereço fixo nos serviços; (b) mover a lista para um módulo sem sigad, lido pelo migrador e
  pelos serviços, como fonte única; (c) uma segunda cópia do endereço no serviço. Recomendação: (a):
  não copia o texto fixo, não muda o migrador e segue a regra que já define a seção do canal; (b)
  mexe no migrador por um ganho só desta parte, e (c) cria duas fontes para a mesma lista. Decisão
  (2026-12-05, por delegação do responsável, na recomendação): (a).
- D10. O desenho da transmissão na capa (CMS-CVI-020 e 024). O cartão laranja claro mostrava o
  aviso no menor texto do bloco, sem nada que convidasse a clicar. Visto na tela, com a transmissão
  simulada, o responsável pediu a versão proposta (2026-12-12): a tarja na cor profunda, com o aviso
  em destaque, o sinal de tocar e o botão "Assistir agora". O nome "TV Câmara - Ao Vivo" e o aviso
  diziam a mesma coisa e viraram uma frase só. Aprovada na tela (2026-12-12). No mesmo dia, o responsável levou a tarja da
  abertura para baixo do Acesso Rápido, ligada aos destaques (`capa-destaques.md`, D14).
- D11. O sinal de tocar nos cartões de vídeo (CMS-CVI-024). Pedido do responsável (2026-12-12): o
  mesmo da transmissão, um pouco transparente e opaco com o ponteiro em cima. Como o cartão é o mesmo,
  vale também na lista de vídeos.

## Fora do escopo

- Sessões da quinzena e popups (E4 e E5).
- A ilha que toca a transmissão na própria capa, que fica para o trabalho de frontend do v8.
- O modo sem cookies e o clique para carregar o player nas páginas de vídeo e no bloco de
  incorporação, com o aviso da LGPD e a menção ao serviço de vídeo na política de privacidade
  (F7), que também cobre a exceção das miniaturas da capa (D8).
- A página `tv-cmj/ao-vivo`, com o player de outro serviço, que já está no `cms` como notícia
  (`videos.md`, CMS-VID-005).
- A edição da lista de programas diários pela redação (F3).
- A guarda das miniaturas no portal, que tira da capa e das listas o pedido a outra origem (D8).
- Mudança nas tasks do app de vídeos e criação da página de cada vídeo novo pelo `cms` (F5).
- Cache da capa, teste de carga e medição do atraso do migrador (F2).
- Compartilhamento e endereço curto (F7).
