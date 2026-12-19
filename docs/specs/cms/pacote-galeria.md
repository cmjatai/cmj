# CMS: pacote de galeria e contêiner de arquivos

Status: implementado; aprovado pelo responsável em 2026-12-05; ligado no despachante no mesmo
dia, depois da conferência na produção simulada, junto da mídia
Última verificação: 2026-12-05 (commit `9284a0079`)
Código principal: `cmj/cms/services/s_pacote.py`, `cmj/cms/views/v_pacote.py`,
`cmj/cms/models/m_pacote.py`, `cmj/cms/tasks/t_pacotes.py`, `cmj/cms/conferencia/pacote.py`,
`_frontend/v8/src/modules/cms/ilhas/EsperaDoPacote.vue`
Testes: `cmj/cms/tests/test_pacote.py`, `_frontend/v8/tests/cms/pacote-espera.spec.js`
Quando ler: Antes de mexer no pacote das fotos da galeria e do álbum do acervo ou no contêiner de
arquivos.

Esta é a mini-spec da parte D24 do `roteiro.md`. As 9 dúvidas foram decididas pelo responsável em
2026-12-04, todas na recomendação. No portal atual, quem vê uma galeria pode baixar
as fotos dela num arquivo compactado. Esse arquivo é montado em memória a cada pedido, sem limite
nem cache, e é entregue a anônimo. O levantamento de legado registrou isso como risco alto, na spec
de mídia do sigad, guardada fora do `master`. O portal atual tem também o contêiner de arquivos,
que montaria um arquivo único com todos os arquivos dele, mas esse pedido falha sempre. As partes
D4, D9, D12 e D3 deixaram as duas coisas para esta parte:
- `galeria.md`: o pacote de arquivos da galeria;
- `albuns.md` e `acervo.md`: o arquivo com as fotos do álbum;
- `arquivo.md`, D1: o arquivo único montado de um contêiner de arquivos.

Esta parte diz o que continua e com que limite. O pacote é guardado e gerado por uma task, com
teto, e não montado na requisição. O contêiner de arquivos não ganha o arquivo único. As regras
seguem a opção recomendada de cada dúvida, e a regra que depende de uma dúvida cita o número
dela.

As regras de leitura estão em `servicos.md`, CMS-SRV-036 e 037. As da entrega de arquivo pelo
servidor web, da fila com teto e do cache da mídia estão em `midia.md`, CMS-MID-020 a 042 e 056
a 061. Os números vêm de medição feita em 2026-12-04 no banco de desenvolvimento, com a sessão em
somente leitura, e da leitura do código do portal atual. O volume de mídia não foi lido.

## O que os dados mostram

| O que | Quanto |
| --- | --- |
| Blocos de galeria no `cms` | 654: 403 em notícias, 242 em páginas de álbum (D9) e 9 em páginas institucionais |
| Em página que o anônimo lê | 652 |
| Itens de galeria | 15.303, de 15.201 mídias distintas |
| Itens por galeria | mediana 19, máximo 123; 48 galerias passam de 50, e 3 de 100 |
| Mesma mídia repetida na mesma galeria | 43 casos |
| Páginas com galeria | 647: 646 com uma galeria e uma com 8 |
| Tipo da versão em uso das mídias de galeria | 15.055 JPEG, 145 PNG e 1 TIFF |
| Mídias de galeria que pertencem a um álbum do acervo | 15.127 |
| Álbuns do acervo (D12) | 773, com 60.573 mídias: mediana 49, máximo 588; 206 passam de 100, e um de 500 |
| Contêineres de arquivos no portal atual | 1, com uma parte, um PDF |

O tamanho dos arquivos não está no banco. Nem a versão do `cms` nem a do sigad guardam
bytes ou dimensões: o portal atual abre a imagem para saber a largura, e o `metadata` da versão do
sigad só tem as chaves de armazenamento e as assinaturas. O tamanho de um pacote só pode ser
conhecido ao montá-lo, arquivo a arquivo.

O portal atual oferece o arquivo compactado só na lista de galerias, num botão de cada cartão.
O endereço é o da parte de galeria seguido de `?zipfile`. Por exemplo,
`/galerias/imagens/<página>/<contêiner>/<parte>?zipfile`. Nenhuma das 657 partes de galeria tem
caminho no `cms`, então, com o cookie, esse endereço continua com o portal atual. O arquivo leva
o original da versão mais recente de cada imagem citada, com o nome `<id>-<nome do arquivo>`.
Não confere a visibilidade de cada imagem e não tem limite de número nem de tamanho.

No `cms`, o item de galeria não tem visibilidade própria: segue a página do bloco. A mídia é lida
por quem lê alguma página que a cita (CMS-SRV-036). Por isso, quem lê a página lê todas as imagens
das galerias dela, e o pacote de uma página é o mesmo para todos os seus leitores. O álbum do
acervo é lido só por quem consulta o acervo (CMS-SRV-037).

O único contêiner de arquivos está na notícia "Câmara lança cartilha para prevenção à Covid-19",
com um PDF. No `cms`, ela já mostra o arquivo como um bloco (`arquivo.md`, CMS-ARQ-005).

## Escopo

- App que recebe o código: `cmj.cms`.
  - O registro do pacote fica em `models/`.
  - A escolha do conteúdo, os limites, a fila e a geração ficam em serviços.
  - A geração roda numa task da fila `cq_cms`.
  - A entrega reaproveita a da mídia.
  - O botão é um parcial em `_templates/v8/v8/partials/cms/`.
- Pontos de entrada planejados:
  - o endereço da página com galeria e o do álbum do acervo, seguidos de `.zip`, pelo despachante
    e só para leitura;
  - a task de geração;
  - a camada `pacote` do `cms_conferir`;
  - a rota gerada `/api/cms/pacote/`, que vem com o app, sem acesso público.
- Legado tocado:
  - `cmj/cms/services/s_despacho.py`, por mais uma exceção à regra do ponto;
  - `_frontend/v8/src/css/temas/oficial/elementos.css`, para o botão, só com tokens; pede rebuild
    do v8, deixado para o final.

  O `docker/nginx/` não muda: o pacote fica no armazenamento protegido, que o local interno da
  mídia já entrega. O sigad é só lido.
- Pede migration: o registro do pacote é um model novo.
- Fica para depois:
  - o endereço `?zipfile` do portal atual, que continua com ele até a virada (D5);
  - a edição das galerias e dos álbuns (Fase F);
  - o visualizador de imagens, do trabalho de frontend.

## Regras

### O que continua

- CMS-PAC-001 [implementado] O pacote de fotos continua para a página que tem galeria e para o álbum do
  acervo (D1). O pacote de uma página leva as imagens de todas as galerias dela, na ordem dos
  blocos e, dentro de cada bloco, na ordem dos itens. Evidência:
  `cmj/cms/services/s_pacote.py::ConteudoDoPacote`, `cmj/cms/models/m_pacote.py::Pacote`.
- CMS-PAC-002 [implementado] O pacote é guardado e gerado fora da requisição, por uma task, e não
  montado a cada pedido (D1). Evidência: `cmj/cms/services/s_pacote.py::GeradorDePacote`,
  `cmj/cms/tasks/t_pacotes.py::task_cms_pacote`.
- CMS-PAC-003 [implementado] O contêiner de arquivos não ganha arquivo único: os arquivos dele aparecem
  um a um, como blocos, como já hoje no `cms` (`arquivo.md`, CMS-ARQ-005). Nenhum endereço do
  `cms` devolve PDF montado de imagens (D2). Evidência:
  `cmj/cms/services/s_despacho.py::PedidoDePacote`.

### Conteúdo do pacote

- CMS-PAC-010 [implementado] O pacote leva o arquivo da versão em uso de cada mídia, o original, sem
  conversão (D3). A mídia repetida na mesma página entra uma vez, na primeira posição.
  Evidência: `cmj/cms/services/s_pacote.py::ConteudoDoPacote.de`.
- CMS-PAC-011 [implementado] Só entram mídias cujo tipo está na lista de tipos de imagem entregues
  pelo `cms` (`midia.md`, CMS-MID-022). A mídia de outro tipo, ou sem versão com arquivo, fica
  de fora e é contada no registro do pacote. Evidência:
  `cmj/cms/services/s_pacote.py::ConteudoDoPacote.de`,
  `cmj/cms/services/s_pacote.py::ConteudoPronto`.
- CMS-PAC-012 [implementado] O nome de cada arquivo dentro do pacote é formado pela posição, com três
  algarismos, e por um trecho saneado do título da mídia ou, sem título, do nome do arquivo, com
  a extensão do tipo. O nome tem só letras sem acento, algarismos, hífen e ponto, não tem barra
  nem `..`, e é único no pacote. Nenhum nome vem do caminho no armazenamento além do último
  trecho. Evidência: `cmj/cms/services/s_pacote.py::NomesNoPacote`.
- CMS-PAC-013 [implementado] O pacote leva também um arquivo de texto com o título da página ou do
  álbum, o endereço dela e, para cada imagem, o nome no pacote, o título, a descrição em texto
  puro e o crédito (D8). Evidência: `cmj/cms/services/s_pacote.py::GeradorDePacote._creditos`.
- CMS-PAC-014 [implementado] O arquivo compactado não comprime de novo as imagens: guarda cada uma como
  está. Evidência: `cmj/cms/services/s_pacote.py::GeradorDePacote._montar`.

### Endereço e despacho

- CMS-PAC-020 [implementado] O endereço do pacote é o endereço canônico da página ou do álbum do acervo
  seguido de `.zip` (D5). É a segunda exceção à regra de que endereço com ponto fica com o portal
  atual, ao lado da largura da mídia (muda `despachante.md`, CMS-DSP-010, e `midia.md`,
  CMS-MID-002). Evidência: `cmj/cms/services/s_despacho.py::PedidoDePacote`,
  `cmj/cms/services/s_despacho.py::Despacho.decidir`.
- CMS-PAC-021 [implementado] O pedido de pacote de endereço que não é de página com galeria nem de
  álbum do acervo, que não existe, ou que o usuário não lê recebe a resposta de endereço
  inexistente do v8. Não há pacote de seção, de mídia solta nem de página sem galeria.
  Evidência: `cmj/cms/views/v_pacote.py::AlvoDoPedido`.
- CMS-PAC-022 [implementado] O apelido da página leva o pedido de pacote ao endereço do pacote no
  canônico, como a página (`apelidos-erros.md`). Evidência:
  `cmj/cms/views/v_pacote.py::PacoteDoCmsView.get`.
- CMS-PAC-023 [implementado] O endereço `?zipfile` do portal atual não é atendido pelo `cms`: continua
  com o portal atual até a virada de leitura, que decide o que fazer com ele (D5).
  Evidência: `cmj/cms/services/s_despacho.py::PedidoDePacote`.

### Geração

- CMS-PAC-030 [implementado] O pedido de um pacote que ainda não existe, ou que existe para um
  conteúdo que mudou, deixa um pedido de geração na fila e responde com a página de espera
  (CMS-PAC-034). A requisição nunca abre, mede, gera nem grava arquivo, e não grava no banco,
  como a da mídia (`midia.md`, CMS-MID-036). Evidência:
  `cmj/cms/services/s_pacote.py::LocalizadorDePacote.situacao`,
  `cmj/cms/views/v_pacote.py::PacoteDoCmsView.get`.
- CMS-PAC-031 [implementado] O conteúdo do pacote tem uma impressão digital, formada pela lista
  ordenada de mídias e versões. O pacote guardado vale enquanto a impressão digital dele for a do
  conteúdo de agora; com outra, é um pacote novo. Evidência:
  `cmj/cms/services/s_pacote.py::DigitalDoPacote`.
- CMS-PAC-032 [implementado] A geração tem teto, como a das miniaturas (`midia.md`, CMS-MID-061):
  - uma task por alvo e impressão digital, sem repetição enquanto houver uma pendente;
  - um máximo de pedidos pendentes; acima dele o pedido não é enfileirado, e a resposta continua
    sendo a página de espera.

  Evidência: `cmj/cms/services/s_pacote.py::FilaDePacotes`.
- CMS-PAC-033 [implementado] A task confere os limites antes de montar (D4):
  - número máximo de imagens: 150 para a página e 600 para o álbum do acervo;
  - tamanho máximo do pacote: 1 GiB, somado arquivo a arquivo pelo tamanho no armazenamento.

  O alvo acima de um limite fica registrado como sem pacote, com o motivo, e o pedido não se
  repete enquanto o conteúdo não mudar. Os limites vêm das variáveis de ambiente
  `CMS_PACOTE_IMAGENS_DA_PAGINA`, `CMS_PACOTE_IMAGENS_DO_ALBUM`, `CMS_PACOTE_MAXIMO_DE_BYTES` e
  `CMS_PACOTE_MAXIMO_DE_PENDENTES`, declaradas nas settings do `cms`, com esses valores como
  padrão; valor que não é número positivo vale o padrão. Até 2026-12-05 elas não estavam
  declaradas, e só os padrões valiam. Evidência: `cmj/settings/cms.py::CMS_PACOTE_IMAGENS_DA_PAGINA`, `cmj/cms/services/s_pacote.py::LimitesDoPacote`, `cmj/cms/services/s_pacote.py::GeradorDePacote.gerar`.
- CMS-PAC-034 [implementado] A task monta o pacote arquivo a arquivo, lendo e escrevendo em blocos,
  sem carregar uma imagem inteira em memória. Grava num arquivo provisório e troca o nome no fim,
  para ninguém receber pacote pela metade. Só depois registra o pacote como pronto, com o número
  de imagens e o tamanho. Evidência: `cmj/cms/services/s_pacote.py::GeradorDePacote._montar`.
- CMS-PAC-035 [implementado] O pacote fica no armazenamento protegido, num prefixo próprio do `cms`
  para pacotes, ao lado dos prefixos de mídia (muda `midia.md`, CMS-MID-021 e 056, que passam a
  aceitar esse prefixo para a entrega). O nome do arquivo vem do tipo e do número do alvo e da
  impressão digital, nunca do título nem da requisição. Evidência:
  `cmj/cms/services/s_pacote.py::CaminhoDePacote`.
- CMS-PAC-036 [implementado] Ao registrar um pacote novo, a task apaga o arquivo do pacote anterior do
  mesmo alvo, só dentro do prefixo de pacotes (D7). Nada fora desse prefixo é apagado.
  Evidência: `cmj/cms/services/s_pacote.py::GeradorDePacote.registrar`,
  `cmj/cms/services/s_pacote.py::GeradorDePacote._apagar`.
- CMS-PAC-037 [implementado] A falha da task deixa o alvo sem pacote e libera o pedido; a página de
  espera continua valendo, e um novo pedido pode tentar de novo depois do prazo da trava.
  Evidência: `cmj/cms/services/s_pacote.py::GeradorDePacote.gerar`.

### Entrega e cache

- CMS-PAC-040 [implementado] O pacote pronto é entregue como a mídia (`midia.md`, CMS-MID-020 e 021): a
  aplicação confere a leitura e indica ao servidor web o local interno, que entrega os bytes.
  Fora do container, em modo de desenvolvimento, a entrega é em fluxo. Evidência:
  `cmj/cms/views/v_pacote.py::PacoteDoCmsView.entregar`.
- CMS-PAC-041 [implementado] A resposta é de arquivo para baixar, de tipo `application/zip`, sem que o
  navegador adivinhe o tipo. O nome sugerido sai do último trecho do endereço da página ou do
  álbum, com a extensão `.zip`. Evidência: `cmj/cms/views/v_pacote.py::PacoteDoCmsView.entregar`.
- CMS-PAC-042 [implementado] A resposta ao anônimo, de pacote de página que o anônimo lê, pode ficar em
  cache compartilhado pelo prazo da mídia, com o validador formado pelo alvo e pela impressão
  digital. Toda outra resposta de pacote é privada (`roteiro.md`, CMS-ROT-033).
  Evidência: `cmj/cms/views/v_pacote.py::PacoteDoCmsView.entregar`.
- CMS-PAC-043 [implementado] A página de espera é do v8, sem cache nenhum, com o código 202 e o
  cabeçalho de nova tentativa, de 10 segundos. Tem o título "Baixar as fotos", que vale também
  depois que as fotos ficam prontas. Diz que o arquivo está sendo preparado e que o
  download começa sozinho quando ele ficar pronto (CMS-PAC-044); sem JavaScript, diz que o botão
  baixa as fotos quando o arquivo estiver pronto. Não pede para tentar de novo em alguns minutos
  (mudança do responsável em 2026-12-05). O alvo acima do limite recebe uma página do v8 que diz
  que as fotos são muitas para um arquivo só, com o link para a página (D6). Evidência: `cmj/cms/views/v_pacote.py::PacoteDoCmsView.get`, `_templates/v8/v8/cms/pacote_espera.html:1`, `_templates/v8/v8/cms/pacote_limite.html:1`.
- CMS-PAC-044 [implementado] Na página de espera, uma ilha do v8 confere a cada 10 segundos se o
  arquivo ficou pronto, sem recarregar a página: o e-MAG pede para não criar página com
  atualização automática periódica, e o leitor de tela perderia a posição a cada recarga
  (decisão do responsável em 2026-12-05). A mudança aparece numa região de status, que o leitor
  de tela anuncia:
  - pronto, a ilha diz que as fotos estão prontas, começa o download pela navegação comum ao
    mesmo endereço e mostra o botão "Baixar as fotos", para o navegador que não o começar;
  - acima do limite, a mesma navegação leva à página do limite;
  - depois de 60 conferências, 10 minutos, a ilha para, diz que a preparação está demorando e
    mostra o botão para pedir de novo. A falha de uma conferência conta como uma conferência.

  A ilha só mostra texto: nada de HTML montado a partir da resposta. Evidência: `_frontend/v8/src/modules/cms/ilhas/EsperaDoPacote.vue:19`, `_templates/v8/v8/cms/pacote_espera.html:7`.
- CMS-PAC-045 [implementado] O pedido do cliente do v8 ao endereço do pacote recebe só o estado
  (espera, pronto ou limite) e o número de imagens, em JSON, sem cache, e nunca o arquivo. O
  pedido de geração e a conferência de leitura são os mesmos do pedido da página. Item da
  varredura: 3. Evidência: `cmj/cms/views/v_pacote.py::PacoteDoCmsView.get`,
  `_frontend/v8/src/modules/cms/api.js:7`.

### Botão

- CMS-PAC-050 [implementado] O bloco de galeria, em toda página que tem um, e a tela do álbum do acervo
  mostram o botão "Baixar as fotos", que leva ao endereço do pacote (D9). Na página com mais de
  uma galeria, o botão aparece uma vez, depois da primeira galeria. O botão é um link comum, sem o
  atributo `download`: o pacote ainda não pronto abre a página de espera no navegador, e o pronto é
  baixado pelo `Content-Disposition` da entrega (CMS-PAC-041). Evidência: `cmj/cms/services/s_pacote.py::MontadorDoBotao`, `_templates/v8/v8/partials/cms/blocos.html:46`, `_templates/v8/v8/cms/album.html:10`.
- CMS-PAC-051 [implementado] O botão diz o número de imagens e, quando o pacote já está pronto, o
  tamanho. O alvo registrado como acima do limite não mostra o botão. Evidência: `cmj/cms/services/s_pacote.py::MontadorDoBotao._botao`, `_templates/v8/v8/partials/cms/botao_do_pacote.html:2`.
- CMS-PAC-052 [implementado] O botão é HTML do Django, sem Vue, num parcial, e aparece só para quem lê
  a página ou o álbum, porque a tela inteira já é só dele. Evidência: `_templates/v8/v8/partials/cms/botao_do_pacote.html:2`.

### Conferência

- CMS-PAC-060 [implementado] O command `cms_conferir` ganha a camada `pacote`. Para uma amostra das
  páginas com galeria que o anônimo lê, compara a lista de imagens que o pacote do `cms` levaria
  com a lista de imagens citadas pela galeria no portal atual, na ordem. Lê só o banco: não pede o
  arquivo compactado do portal atual nem gera pacote. Evidência: `cmj/cms/conferencia/pacote.py::ConferidorDePacotes.comparar`, `cmj/cms/conferencia/pacote.py::ConferidorDePacotes._do_cms`, `cmj/cms/conferencia/pacote.py::ConferidorDePacotes._do_portal_atual`.
- CMS-PAC-061 [implementado] A mesma camada confere, com o cookie, que o endereço do pacote responde
  com a página de espera ou com o arquivo, e que o de uma página restrita responde como
  inexistente ao anônimo. Evidência: `cmj/cms/conferencia/pacote.py::ConferidorDePacotes._tela`.
- CMS-PAC-062 [implementado] As diferenças esperadas desta spec ficam declaradas na lista da
  conferência (`conferencia.md`, CMS-CNF-013). Evidência:
  `cmj/cms/conferencia/pacote.py::ConferidorDePacotes`.

## Requisitos de segurança

Modelagem feita em 2026-12-04 sobre o endereço do pacote, a fila, a task, a entrega e o botão,
pelos sete itens da varredura de `docs/specs/README.md`.

- CMS-PAC-070 [implementado] Todo pedido confere a leitura pelo serviço da página ou do álbum, com o
  usuário da requisição. A página restrita e o álbum do acervo respondem como inexistentes a quem
  não os lê, sem título nem tamanho, e sem deixar pedido na fila. Item da varredura: 1.
  Evidência: `cmj/cms/views/v_pacote.py::AlvoDoPedido`, `cmj/cms/services/s_leitura.py:189`.
- CMS-PAC-071 [implementado] O registro do pacote não é público na API. Os campos de arquivo no
  armazenamento ficam reservados ao superusuário, como os da versão de mídia (`api-acesso.md`).
  Item da varredura: 2. Evidência: `cmj/cms/services/s_campos.py::CAMPOS_RESERVADOS`.
- CMS-PAC-072 [implementado] Da requisição, o pacote só usa o caminho, o usuário e se o pedido é do
  cliente do v8, que recebe só o estado (CMS-PAC-045). Nenhum parâmetro escolhe as imagens, a
  largura, o limite ou o nome. Itens da varredura: 1 e 3.
  Evidência: `cmj/cms/views/v_pacote.py::PacoteDoCmsView`.
- CMS-PAC-073 [implementado] O caminho entregue ao servidor web vem só do registro do pacote e é
  conferido de novo na saída, como o da mídia (`midia.md`, CMS-MID-021 e 056). O nome sugerido e
  os nomes dentro do pacote são saneados (CMS-PAC-012 e 041), sem travessia de pasta nem
  caractere de controle. Item da varredura: 4. Evidência:
  `cmj/cms/services/s_pacote.py::CaminhoDePacote`, `cmj/cms/services/s_pacote.py::NomesNoPacote`.
- CMS-PAC-074 [implementado] A resposta de pacote de página que não é pública, e a de quem entrou, é
  privada; a página de espera e a de limite não vão para cache nenhum. Item da varredura: 5.
  Evidência: `cmj/cms/views/v_pacote.py::PacoteDoCmsView.entregar`,
  `cmj/cms/views/v_pacote.py::PacoteDoCmsView.get`.
- CMS-PAC-075 [implementado] Nenhuma imagem de outro site entra no pacote: só arquivos do armazenamento
  protegido, sob os prefixos de mídia do `cms`. Item da varredura: 6. Evidência: `cmj/cms/services/s_pacote.py::CaminhoDePacote`, `cmj/cms/services/s_pacote.py::ConteudoDoPacote.de`.
- CMS-PAC-076 [implementado] O custo tem teto em todos os pontos (contra o risco alto do portal atual).
  Item da varredura: 7. Evidência: `cmj/cms/services/s_pacote.py::FilaDePacotes`, `cmj/cms/services/s_pacote.py::LimitesDoPacote`, `cmj/cms/services/s_pacote.py::GeradorDePacote._montar`.
  - A requisição faz um número fixo de consultas e não abre arquivo.
  - A geração tem uma task por alvo e conteúdo, um máximo de pendentes e os limites de número e
    de tamanho.
  - A montagem é em blocos, sem a imagem inteira em memória.
  - O disco ocupado tem no máximo um pacote por alvo.

## Desenho

| Peça | Onde | Padrão | Papel |
| --- | --- | --- | --- |
| `Pacote` | models | | O pacote de um alvo, página ou álbum: impressão digital, estado (pronto ou acima do limite), motivo, caminho no armazenamento, número de imagens e tamanho. Um por alvo |
| `ConteudoDoPacote` | serviços | Query Object | As mídias de uma página ou de um álbum, na ordem, sem repetição, com a versão em uso, em consultas fixas |
| `DigitalDoPacote` | serviços | Value Object | A impressão digital da lista de mídias e versões |
| `LimitesDoPacote` | serviços | Value Object | Número de imagens por tipo de alvo, tamanho máximo e máximo de pendentes, lidos das settings num lugar só (`from_settings`) |
| `NomesNoPacote` | serviços | Strategy | Os nomes saneados e únicos dentro do arquivo e o do texto de créditos |
| `FilaDePacotes` | serviços | Gateway | Enfileira com trava por alvo e impressão digital e com teto de pendentes, como a das miniaturas |
| `GeradorDePacote` | serviços | Service | Confere os limites, monta em arquivo provisório em blocos, troca o nome, registra e apaga o anterior |
| `LocalizadorDePacote` | serviços | Service | O alvo de um endereço com `.zip`, para quem o lê, e o pacote dele, em consultas fixas |
| Regra do `.zip` no `Despacho` | serviços | Specification | Diz se o endereço com ponto é um pedido de pacote: um ponto só, sufixo `zip` |
| `EntregaDeArquivo`, `PoliticaDeCache` | serviços | Strategy | As da mídia, reaproveitadas para o pacote |
| `PacoteDoCmsView` | views | | Lê só o caminho, chama o localizador e responde com o arquivo, a página de espera ou a de limite |
| Task de geração | tasks, fila `cq_cms` | | Chama o gerador |
| `partials/cms/botao_do_pacote.html` | templates | | O botão, com o número de imagens e o tamanho |
| `ConferidorDePacotes` | conferência | Strategy | A camada `pacote` do `cms_conferir` |

As telas que mostram o botão (bloco de galeria, álbum do acervo) incluem o parcial; nenhuma página
estende outra (`docs/specs/v8/templates.md`, V8-TPL-050).

## Diferenças esperadas na conferência

- O pacote do `cms` tem nomes de arquivo novos, com a posição e o título, e o texto de créditos; o
  do portal atual usa o número do documento e o nome do arquivo (CMS-PAC-012 e 013).
- A mídia repetida na mesma galeria entra uma vez no pacote do `cms` (CMS-PAC-010). São 43 casos.
- A página com 8 galerias tem um pacote só, com as imagens das 8; o portal atual tem um por
  galeria (CMS-PAC-001).
- O endereço do pacote é outro, e o de hoje, `?zipfile`, segue com o portal atual (CMS-PAC-020 e
  023).
- O botão aparece na página da galeria, e não na lista de galerias (CMS-PAC-050).
- O contêiner de arquivos não tem arquivo único no `cms`; no portal atual, o pedido falha
  (CMS-PAC-003).

Conferência em desenvolvimento, em 2026-12-05: 30 páginas com galeria comparadas, sem
diferença. A tela não foi conferida, porque o tipo do pacote não está ligado no servidor de
desenvolvimento.

Conferência na produção simulada, em 2026-12-05, pelo `docker/prodsim/midia.sh`, com a mídia do
dev montada e o tipo ligado: o pedido de uma galeria de 3 imagens passou pela página de espera
(202, com `Retry-After` e sem cache), a task gerou o pacote no worker em 12 s, e o arquivo saiu
íntegro, com o pedido de parte (206) e o condicional (304); o pacote de página restrita
respondeu 404.

Decisões tomadas na implementação, em 2026-12-05, sem o responsável, pela opção que seria a
recomendada:
- O tipo do pacote fica só em conferência no despachante, como a mídia (`midia.md`,
  CMS-MID-005): o pacote é entregue pelo mesmo local interno do servidor web, que ainda não foi
  conferido em produção. O botão só aparece com o tipo ligado, para nunca levar a um endereço que
  o portal atual não atende. Ligado em 2026-12-05, junto da mídia, depois da conferência na
  produção simulada.
- O caminho do pacote é conferido por uma peça própria, só com o prefixo de pacotes; os prefixos
  da mídia não mudam (CMS-MID-021 e 056 ficam como estão).
- O nome e os créditos usam o título, a descrição e o crédito da citação e, sem eles, os da mídia.
- A página de limite responde 200, sem cache.


## Riscos de segurança

Nenhum: a parte só lê o legado (2026-12-04).

## Dúvidas

- D1. O pacote continua? (CMS-PAC-001 e 002). **Consequência prática:** muda quanto disco e
  processamento o recurso usa. Opções:
  - (a) continua, para a página com galeria e para o álbum do acervo, guardado e gerado por task,
    com limites;
  - (b) continua, montado em fluxo a cada pedido, com limites e uma montagem por vez, sem disco,
    mas prendendo um processo da aplicação enquanto o arquivo sai;
  - (c) deixa de existir: as imagens continuam abrindo uma a uma.

  Recomendação: (a). Mantém o recurso, tira a montagem da requisição e reaproveita a entrega pelo
  servidor web e a fila com teto da mídia. Decisão (2026-12-04): (a).
- D2. O contêiner de arquivos (CMS-PAC-003). Há um só, com um PDF, e o pedido dele falha hoje.
  Opções:
  - (a) não ganha arquivo único: os arquivos aparecem um a um, como já aparecem;
  - (b) ganha o arquivo único, PDF quando todos são imagens e compactado nos outros casos.

  Recomendação: (a). O recurso nunca funcionou, e o único caso tem um arquivo só. Decisão (2026-12-04): (a).
- D3. Original ou largura fixa (CMS-PAC-010). Opções:
  - (a) o original da versão em uso;
  - (b) a largura de 1.024, que é menor, mas depende de miniaturas que podem não existir ainda.

  Recomendação: (a). É o que o portal atual entrega e o que a imprensa usa; os limites seguram o
  tamanho. Decisão (2026-12-04): (a).
- D4. Limites (CMS-PAC-033). **Consequência prática:** os 206 álbuns do acervo com mais de 100
  imagens e o maior, com 588, ficam dentro ou fora. Opções:
  - (a) 150 imagens para a página, 600 para o álbum do acervo e 1 GiB por pacote, nas settings;
  - (b) só o limite de tamanho;
  - (c) 150 imagens para os dois, deixando de fora 206 álbuns do acervo.

  Recomendação: (a). A maior galeria tem 123 imagens e o maior álbum, 588; o tamanho, que o banco
  não guarda, é conferido na montagem. Decisão (2026-12-04): (a).
- D5. Endereço (CMS-PAC-020 e 023). Opções:
  - (a) o endereço da página ou do álbum seguido de `.zip`, com mais uma exceção à regra do ponto;
    o `?zipfile` de hoje fica com o portal atual até a virada de leitura;
  - (b) o parâmetro `?pacote` no endereço da página, sem mexer no despachante;
  - (c) manter o endereço de hoje, criando caminhos para as 657 partes de galeria, o que pede um
    alvo novo no caminho.

  Recomendação: (a). Um endereço por arquivo, sem parâmetro que mude o tipo da resposta, no mesmo
  molde da largura da mídia. Decisão (2026-12-04): (a).
- D6. O primeiro pedido, com o pacote ainda por gerar (CMS-PAC-030 e 043). Opções:
  - (a) página de espera do v8, código 202, e o pedido vai para a fila;
  - (b) o botão só aparece com o pacote pronto, e a geração vem da cópia do migrador, para todos
    os alvos;
  - (c) gerar todos os pacotes na cópia, de antemão.

  Recomendação: (a). Gera só o que alguém pede. Com (b) e (c), o disco teria uma cópia de todas
  as imagens de todas as galerias. Decisão (2026-12-04): (a).
- D7. O pacote anterior quando o conteúdo muda (CMS-PAC-036). Opções:
  - (a) a task que registra o novo apaga o arquivo do anterior, só no prefixo de pacotes;
  - (b) o arquivo anterior fica.

  Recomendação: (a). O disco fica com no máximo um pacote por alvo. Decisão (2026-12-04): (a).
- D8. Créditos (CMS-PAC-013). Opções:
  - (a) o pacote leva um arquivo de texto com o título, a descrição e o crédito de cada imagem;
  - (b) só as imagens, como hoje.

  Recomendação: (a). Quem baixa as fotos para publicar precisa do crédito, que o arquivo de imagem
  não traz. Decisão (2026-12-04): (a).
- D9. Onde o botão aparece (CMS-PAC-050). Hoje ele está só nos cartões da lista de galerias.
  Opções:
  - (a) no bloco de galeria, em toda página que tem um, e na tela do álbum do acervo;
  - (b) só na página de álbum (D9) e na tela do álbum do acervo;
  - (c) também nos cartões da lista de álbuns, como hoje.

  Recomendação: (a). O botão fica junto das fotos que ele baixa, e a lista continua só de
  navegação. Decisão (2026-12-04): (a).

## Fora do escopo

- O endereço `?zipfile` do portal atual, que segue com ele (D5).
- O arquivo compactado de documentos administrativos, que é do sistema legislativo, e não do
  `cms`.
- A edição de galerias e de álbuns e o envio de mídia (Fase F).
- O visualizador de imagens, do trabalho de frontend do v8.
- A limpeza de pacotes que ninguém pede há muito tempo: com a D7, o disco tem no máximo um por
  alvo.
