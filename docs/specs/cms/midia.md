# CMS: mídia

Status: implementado; aprovado pelo responsável em 2026-11-30. Desligado no despachante em
2026-12-03, por decisão do responsável, para a publicação parcial do `cms`: o tipo `midia` fica
fora de `DespachoDoCms.APROVADOS` (CMS-MID-005) até a entrega pelo nginx (`X-Accel-Redirect`,
pedido de parte do arquivo e 404 de fora para `/midiaprotegida/`) e a task de miniatura serem
conferidas em produção simulada. Religado em 2026-12-05, depois dessa conferência
(`docker/prodsim/midia.sh`, sem falha), por decisão do responsável.
Última verificação: 2026-11-30 (commit `e8edd1a83`)
Código principal: `cmj/cms/services/s_midia.py`, `cmj/cms/views/v_midia.py`,
`cmj/cms/tasks/t_miniaturas.py`, `cmj/cms/services/s_despacho.py`,
`docker/nginx/cmj_docker.conf`
Testes: `cmj/cms/tests/test_midia.py`
Quando ler: Antes de mexer na entrega de arquivo e miniatura pelo `cms`, na conferência de leitura
ou na geração de miniatura.

Esta é a mini-spec da parte D23 do `roteiro.md`. Hoje toda imagem e todo arquivo das páginas do
`cms` são pedidos no endereço da mídia, e quem responde é o portal atual: o despachante entrega
a ele todo endereço que tem ponto, e o caminho puro da mídia é de um tipo que o `cms` ainda não
atende. Esta parte faz o `cms` entregar o arquivo original e as miniaturas, conferindo a leitura
a cada pedido, sem ler o conteúdo do arquivo dentro da aplicação.

As regras gerais estão em `modelo.md`, CMS-MOD-050 a 054 e 102 a 104, em `servicos.md`,
CMS-SRV-036 e 037, em `galeria.md`, CMS-GAL-040, em `acervo.md`, CMS-ACV-012 e 032, e em
`despachante.md`, CMS-DSP-010. Os números vêm de medição feita em 2026-11-30 no banco de
desenvolvimento, com a sessão em somente leitura. O volume de mídia é remoto: nada desta spec
leu, listou ou mediu arquivo nele; o que se diz dos arquivos vem dos registros e do código.

## O que os dados mostram

O `cms` tem 64.908 mídias e 64.994 versões: 62 mídias têm mais de uma versão.

| Tipo de conteúdo da versão | Versões |
| --- | --- |
| JPEG | 64.287 |
| PNG | 566 |
| PDF | 135 |
| TIFF | 4 |
| Documento de texto de escritório | 2 |

Todo caminho de arquivo é relativo, tem seis níveis e começa por `sigad/documento/`. Toda mídia
tem caminho canônico (64.908), e 15.157 têm também o endereço de uma citação de galeria.
Nenhum bloco de texto aponta um endereço de mídia: os endereços de mídia que as telas mostram
são todos escritos pelos templates do `cms`, no formato `/<caminho>` e `/<caminho>.<largura>`,
com as larguras 256, 512 e 1.024.

| Mídias | Total | Citadas por página | Sem citação |
| --- | --- | --- | --- |
| De álbum do acervo | 60.315 | 14.982 | 45.333 |
| Fora de álbum | 4.593 | 4.593 | 0 |

O anônimo lê hoje, pelo serviço da mídia, 18.108 mídias. As páginas usam 4.470 blocos de
imagem, 123 blocos de arquivo e 15.157 itens de galeria.

Como o portal atual entrega:

- o arquivo sai pelo endereço da parte ou da citação, e a aplicação o lê inteiro para montar a
  resposta;
- o número depois do endereço pede a miniatura, de uma lista de oito larguras, e o valor fora
  da lista vira 96; a miniatura que falta é gerada na própria leitura e gravada ao lado do
  original, com a largura no começo do nome;
- a resposta sai com cache de 30 dias, e o nome sugerido é o caminho do arquivo no
  armazenamento;
- o arquivo fica no armazenamento protegido, que não tem endereço público. O nginx do container
  tem um local interno para entrega de arquivo, mas ele aponta o armazenamento comum, e não o
  protegido.

## Escopo

- App que recebe o código: `cmj.cms`. A decisão de quem lê e do que sai fica em serviços; a
  tela, em `views/`; a geração de miniatura, numa task da fila `cq_cms`.
- Pontos de entrada planejados: o endereço de um caminho de mídia e o mesmo endereço seguido de
  ponto e largura, pelo despachante, só para leitura; a task de geração de miniatura.
- Legado tocado: `cmj/cms/services/s_despacho.py` (a regra do ponto), `docker/nginx/` (um local
  interno para o armazenamento protegido) e os `docker/start*.sh` só se a fila mudar, o que não
  é o caso. O sigad é só lido. Mudança em `docker/` pede ler antes
  `docs/backend/monitoramento.md`.
- Fica para depois: o arquivo compactado da galeria e o contêiner de arquivos (D24); o envio, a
  rotação e a edição de mídia (Fase F); os endereços antigos com outros sufixos e a resposta de
  erro igual nos dois portais (D25); as fotografias de parlamentar e os demais arquivos do
  sistema legislativo, que não são mídia do `cms`.

## Regras

### Despacho

- CMS-MID-001 [implementado] O endereço de um caminho de mídia, o canônico, o de uma citação ou um
  apelido, é do tipo mídia e, com o tipo ligado, é atendido pelo `cms`, que entrega o arquivo da
  versão em uso.
  Evidência: `cmj/cms/views/v_ligados.py::DespachoDoCms`,
  `cmj/cms/services/s_midia.py::RespostaDeMidia`.
- CMS-MID-002 [implementado] O endereço de um caminho de mídia seguido de um ponto e de uma largura
  só de algarismos também é do tipo mídia e pede a miniatura dessa largura. É uma das duas
  exceções à regra de que endereço com ponto fica com o portal atual (`despachante.md`,
  CMS-DSP-010), ao lado do pedido do pacote de fotos (`pacote-galeria.md`, CMS-PAC-020):
  qualquer outro endereço com ponto continua com ele.
  Evidência: `cmj/cms/services/s_despacho.py::PedidoDeMiniatura`,
  `cmj/cms/services/s_despacho.py::Despacho.decidir`.
- CMS-MID-003 [implementado] A largura tem de estar na lista fechada do `cms`. O pedido de largura
  numérica fora da lista é redirecionado para o mesmo endereço com a largura da lista mais
  próxima; o sufixo que não é número responde como endereço inexistente. Nenhuma miniatura é
  gerada fora da lista.
  Evidência: `cmj/cms/services/s_midia.py::LargurasDeMiniatura.mais_proxima`,
  `cmj/cms/services/s_midia.py::RespostaDeMidia.montar`.
- CMS-MID-004 [implementado] O endereço de citação e o apelido entregam a mesma mídia que o
  canônico, sem redirecionar.
  Evidência: `cmj/cms/services/s_midia.py::RespostaDeMidia.montar`.
- CMS-MID-005 [implementado] Com o tipo mídia desligado, todos esses endereços continuam com o
  portal atual, como hoje. Ligar e desligar o tipo é a virada e a volta atrás desta parte: o
  tipo está em `DespachoDoCms.APROVADOS` desde 2026-12-05.
  Evidência: `cmj/cms/services/s_despacho.py::Despacho.decidir`.

### Leitura

- CMS-MID-010 [implementado] Todo pedido confere a leitura pelo serviço da mídia, com o usuário da
  requisição: lê a mídia quem lê alguma página que a cita e, a de álbum, também quem consulta o
  acervo (`servicos.md`, CMS-SRV-036).
  Evidência: `cmj/cms/services/s_midia.py::LocalizadorDeMidia.le`.
- CMS-MID-011 [implementado] O pedido de imagem (original ou largura de JPEG ou PNG) que o usuário
  não lê, ou que não existe, recebe uma imagem substituta, pequena, sem cache e igual nos dois
  casos: a resposta não diz se a imagem existe (D11). O pedido de arquivo que não é imagem, por
  quem não o lê, recebe a resposta de endereço inexistente do v8.
  Evidência: `cmj/cms/services/s_midia.py::RespostaDeMidia._recusar`,
  `cmj/cms/services/s_midia.py::ImagemSubstituta`.
- CMS-MID-012 [implementado] A imagem do acervo que nenhuma página cita só abre para quem consulta
  o acervo, mesmo a que hoje é pública no portal atual (`acervo.md`, CMS-ACV-012).
  Evidência: `cmj/cms/services/s_leitura.py:140`.
- CMS-MID-013 [implementado] A mídia sem versão com arquivo responde como inexistente.
  Evidência: `cmj/cms/services/s_midia.py::LocalizadorDeMidia.versao_de`.
- CMS-MID-014 [implementado] A versão entregue é a mais recente da mídia.
  Evidência: `cmj/cms/services/s_midia.py::LocalizadorDeMidia.versao_de`.

### Entrega do arquivo

- CMS-MID-020 [implementado] A aplicação não lê o conteúdo do arquivo: responde com os cabeçalhos e
  com a indicação de um local interno do servidor web, que entrega os bytes. Esse local só
  responde a pedido vindo da aplicação.
  Evidência: `cmj/cms/services/s_midia.py::EntregaPeloServidorWeb`,
  `docker/nginx/cmj_docker.conf:93`.
- CMS-MID-021 [implementado] O caminho entregue ao servidor web vem só do registro da versão, nunca
  da requisição, e é conferido de novo na saída: relativo, sem subir de pasta, sem caractere de
  controle e dentro dos prefixos de mídia do `cms`. O que não passa responde como inexistente.
  Evidência: `cmj/cms/services/s_midia.py::CaminhoDeArquivo`,
  `cmj/cms/services/s_midia.py::GeradorDeMiniatura.estado`.
- CMS-MID-022 [implementado] O tipo de conteúdo da resposta é o do registro, quando está na lista de
  tipos entregues; fora dela sai como arquivo genérico. A resposta sempre proíbe o navegador de
  adivinhar o tipo.
  Evidência: `cmj/cms/services/s_midia.py::TiposDeEntrega.tipo`,
  `cmj/cms/services/s_midia.py::EntregaDeArquivo.responder`.
- CMS-MID-023 [implementado] JPEG, PNG e PDF abrem no navegador; qualquer outro tipo é entregue para
  baixar. Nenhum arquivo enviado é interpretado como página do portal.
  Evidência: `cmj/cms/services/s_midia.py::TiposDeEntrega`,
  `cmj/cms/services/s_midia.py::EntregaDeArquivo.responder`.
- CMS-MID-024 [implementado] O nome sugerido do arquivo sai do último trecho do endereço da mídia,
  com a extensão do tipo, e nunca do caminho no armazenamento.
  Evidência: `cmj/cms/services/s_midia.py::NomeSugerido`.
- CMS-MID-025 [implementado] O pedido de parte do arquivo e o pedido só de cabeçalhos são atendidos
  pelo mesmo caminho, com a mesma conferência de leitura.
  Evidência: `cmj/cms/views/v_midia.py::MidiaDoCmsView`,
  `cmj/cms/services/s_midia.py::EntregaPeloServidorWeb.corpo`.
- CMS-MID-026 [implementado] Fora do container, no servidor de desenvolvimento, a entrega é feita
  em fluxo pela aplicação, e só em modo de desenvolvimento.
  Evidência: `cmj/cms/services/s_midia.py::EntregaEmFluxo`,
  `cmj/cms/services/s_midia.py::ConfiguracaoDeMidia.from_settings`.

### Miniaturas

- CMS-MID-030 [implementado] As larguras aceitas são as que as telas do `cms` pedem: 256, 512 e
  1.024.
  Evidência: `cmj/cms/services/s_midia.py::LargurasDeMiniatura`.
- CMS-MID-031 [implementado] A miniatura fica ao lado do original, com o nome que o portal atual já
  usa, a largura antes do nome do arquivo: as que ele gerou são reaproveitadas.
  Evidência: `cmj/cms/services/s_midia.py::CaminhoDeArquivo.miniatura`.
- CMS-MID-032 [implementado] O registro da versão guarda as larguras que têm miniatura e as que não
  precisam dela. O pedido de largura registrada recebe a miniatura; o de largura ainda não
  registrada recebe o original e deixa um pedido de geração na fila.
  Evidência: `cmj/cms/services/s_midia.py::EscolhaDeMiniatura`,
  `cmj/cms/models/m_midia.py::VersaoDeMidia`, `cmj/cms/services/s_midia.py::LargurasRegistradas`.
- CMS-MID-033 [implementado] A geração é feita por uma task, fora da requisição, uma por versão e
  largura. Ela primeiro confere se a miniatura já existe e, existindo, só registra. Quando
  gera, grava num arquivo provisório e troca o nome no fim, para ninguém receber miniatura pela
  metade.
  Evidência: `cmj/cms/services/s_midia.py::GeradorDeMiniatura`,
  `cmj/cms/services/s_midia.py::GeradorDeMiniatura._gerar`,
  `cmj/cms/tasks/t_miniaturas.py::task_cms_miniatura`.
- CMS-MID-034 [implementado] Só JPEG e PNG ganham miniatura. A imagem menor que a largura pedida
  não ganha: a largura é registrada como o próprio original.
  Evidência: `cmj/cms/services/s_midia.py::GeradorDeMiniatura._gerar`,
  `cmj/cms/services/s_midia.py::GeradorDeMiniatura.estado`.
- CMS-MID-035 [implementado] A task recusa o arquivo acima de um tamanho em bytes e a imagem acima
  de um número de pontos, sem abrir a imagem inteira, e registra a largura como sem miniatura,
  para o pedido não se repetir.
  Evidência: `cmj/cms/services/s_midia.py::GeradorDeMiniatura.estado`,
  `cmj/cms/services/s_midia.py::GeradorDeMiniatura._gerar`.
- CMS-MID-036 [implementado] A requisição nunca abre, mede, gera nem grava arquivo, e não grava no
  banco.
  Evidência: `cmj/cms/services/s_midia.py::EscolhaDeMiniatura.escolher`.

### Cache

- CMS-MID-040 [implementado] A resposta ao anônimo, de mídia que o anônimo lê, pode ficar em cache
  compartilhado, por um prazo fixo, de um dia, com revalidação. Toda outra resposta de mídia é
  privada.
  Evidência: `cmj/cms/services/s_midia.py::PoliticaDeCache`,
  `cmj/cms/services/s_midia.py::PoliticaDeCache.cabecalho`.
- CMS-MID-041 [implementado] A resposta leva um validador formado pela versão e pela largura, e a
  data da versão. O pedido condicional recebe a resposta de não alterado só depois da
  conferência de leitura.
  Evidência: `cmj/cms/services/s_midia.py::PoliticaDeCache.validador`,
  `cmj/cms/services/s_midia.py::RespostaDeMidia.montar`.
- CMS-MID-042 [implementado] A resposta de quem não lê, a imagem substituta ou a de endereço
  inexistente, não vai para cache nenhum.
  Evidência: `cmj/cms/services/s_midia.py::ImagemSubstituta.resposta`.

## Requisitos de segurança

Modelagem feita em 2026-11-30 sobre os dois formatos de endereço, a entrega pelo servidor web e
a task de miniatura, pelos sete itens da varredura de `docs/specs/README.md`.

- CMS-MID-050 [implementado] A leitura é conferida em todo pedido, no serviço da mídia, e não uma
  vez por sessão nem pelo endereço: a mídia que deixa de ser citada por página pública deixa de
  abrir para o público no pedido seguinte. Item da varredura: 1.
  Evidência: `cmj/cms/services/s_midia.py::RespostaDeMidia.montar`.
- CMS-MID-051 [implementado] O local interno do servidor web não é alcançável de fora, em nenhum
  dos blocos dele, e o armazenamento protegido continua sem endereço público. Item da
  varredura: 1.
  Evidência: `docker/nginx/cmj_docker.conf:93`.
- CMS-MID-052 [implementado] A resposta de quem não lê é a mesma para mídia que existe e para
  largura válida ou inválida dela: não dá para saber, de fora, se a mídia existe. Item da
  varredura: 1.
  Evidência: `cmj/cms/services/s_midia.py::RespostaDeMidia.montar`.
- CMS-MID-053 [implementado] Nenhuma miniatura é gerada, e nenhum pedido de geração é enfileirado,
  por pedido de quem não lê a mídia. Item da varredura: 1.
  Evidência: `cmj/cms/services/s_midia.py::EscolhaDeMiniatura.escolher`.
- CMS-MID-054 [implementado] Nenhum cabeçalho e nenhum registro de log mostra o caminho do arquivo
  no armazenamento, o id de origem, a chave de armazenamento externo, quem enviou ou o título
  da mídia. O log leva o id da mídia e o resultado. Item da varredura: 2.
  Evidência: `cmj/cms/services/s_midia.py::RespostaDeMidia._registrar`.
- CMS-MID-055 [implementado] Da requisição só são lidos o caminho e a largura, e a largura é
  convertida para inteiro e conferida contra a lista antes de qualquer consulta. Nenhum
  parâmetro escolhe versão, arquivo, tipo ou nome. Item da varredura: 3.
  Evidência: `cmj/cms/services/s_despacho.py::PedidoDeMiniatura`,
  `cmj/cms/services/s_midia.py::GeradorDeMiniatura.gerar`.
- CMS-MID-056 [implementado] O caminho interno é montado só do registro e codificado para o
  cabeçalho, sem quebra de linha nem caractere que o servidor web interprete. Travessia de
  pasta, caminho absoluto e prefixo fora da lista são recusados. Item da varredura: 3.
  Evidência: `cmj/cms/services/s_midia.py::EntregaPeloServidorWeb.corpo`.
- CMS-MID-057 [implementado] O arquivo de tipo que o navegador executa ou monta como página, como
  imagem vetorial e HTML, nunca abre no navegador: sai para baixar, como arquivo genérico, com
  política de conteúdo que não deixa nada rodar. Item da varredura: 4.
  Evidência: `cmj/cms/services/s_midia.py::TiposDeEntrega`,
  `cmj/cms/services/s_midia.py::EntregaDeArquivo`.
- CMS-MID-058 [implementado] O nome sugerido do arquivo é saneado e codificado: sem aspas, sem
  quebra de linha e sem separador de pasta. Item da varredura: 4.
  Evidência: `cmj/cms/services/s_midia.py::NomeSugerido`.
- CMS-MID-059 [implementado] Só os métodos de leitura são atendidos, e a leitura não muda estado
  visível: o único efeito é o pedido de geração de miniatura, limitado pela CMS-MID-061. Item
  da varredura: 5.
  Evidência: `cmj/cms/views/v_midia.py::MidiaDoCmsView`.
- CMS-MID-060 [implementado] A entrega e a geração não buscam nada fora do armazenamento do portal:
  nenhum endereço externo é pedido, e as chaves de armazenamento externo não são usadas. Item
  da varredura: 6.
  Evidência: `cmj/cms/services/s_midia.py::GeradorDeMiniatura.estado`.
- CMS-MID-061 [implementado] A geração tem teto: uma task por versão e largura, sem repetição
  enquanto houver uma pendente, concorrência limitada pela fila e um máximo de pedidos
  pendentes; acima dele o pedido não é enfileirado, e a resposta continua sendo o original.
  Item da varredura: 7.
  Evidência: `cmj/cms/services/s_midia.py::FilaDeMiniaturas`,
  `cmj/cms/services/s_midia.py::FilaDeMiniaturas.pedir`.
- CMS-MID-062 [implementado] O pedido de mídia faz um número fixo e pequeno de consultas, e a
  aplicação não carrega arquivo em memória, qualquer que seja o tamanho dele. Item da
  varredura: 7.
  Evidência: `cmj/cms/services/s_midia.py::RespostaDeMidia.montar`.

## Desenho

| Peça | Onde | Padrão | Papel |
| --- | --- | --- | --- |
| Regra do ponto no `Despacho` | serviços | Specification | Diz se o endereço com ponto é um pedido de miniatura: um ponto só, sufixo só de algarismos |
| `ResolvedorDeCaminhos` | serviços | | Resolve o endereço sem o sufixo e devolve o alvo do tipo mídia, com a largura pedida |
| `LargurasDeMiniatura` | serviços | Value Object | A lista fechada; converte e confere a largura |
| `LocalizadorDeMidia` | serviços | Service | A mídia de um caminho para quem a lê, com a versão em uso, em consultas fixas |
| `CaminhoDeArquivo` | serviços | Value Object | O caminho relativo já conferido: travessia, prefixo, caracteres |
| `TiposDeEntrega` | serviços | Specification | Tipos que abrem no navegador, tipos que saem para baixar e o tipo genérico |
| `PoliticaDeCache` | serviços | Strategy | Compartilhado ou privado, prazo e validador, pelo leitor e pela mídia |
| `EntregaDeArquivo` | serviços | Strategy | Monta a resposta: pelo local interno do servidor web ou, em desenvolvimento, em fluxo |
| `EscolhaDeMiniatura` | serviços | Service | Miniatura registrada, original, ou original com pedido de geração |
| `FilaDeMiniaturas` | serviços | Gateway | Enfileira com trava por versão e largura e com teto de pendentes |
| `GeradorDeMiniatura` | serviços | Service | Confere se existe, aplica os limites, gera em arquivo provisório, troca o nome e registra |
| Task de miniatura | tasks | | Chama o gerador, na fila `cq_cms` |
| Larguras na versão | model | | Campo novo na versão de mídia, de texto com formato fechado e não de dado livre, com migration compatível com a versão anterior |
| `LargurasRegistradas` | serviços | Value Object | Lê e escreve o texto das larguras examinadas; ignora o que está fora do formato |
| `ConfiguracaoDeMidia` | serviços | Value Object | O armazenamento, o local interno e os limites, lidos das settings num lugar só |
| `NomeSugerido` | serviços | Value Object | O nome do arquivo na resposta, saneado, do endereço da mídia |
| `ImagemSubstituta` | serviços | Value Object | O que recebe quem pede imagem que não lê ou que não existe |
| `RespostaDeMidia` | serviços | Builder | Junta leitura, escolha, cache e entrega na resposta, com consultas fixas |
| `ConferidorDeMidia` | conferência | | Camada `midia` do `cms_conferir`: amostra pequena, código, tipo e tamanho nos dois portais |
| `MidiaDoCmsView` | views | | Recebe o alvo do despachante, chama os serviços e responde |
| Local interno | nginx do container | | Aponta o armazenamento protegido, só para pedido interno, sem cabeçalho de cache próprio |

Na entrega pelo servidor web, o validador que chega ao cliente pode ser o que o servidor web
calcula do arquivo, e não o da aplicação: nos dois casos o pedido condicional passa antes pela
conferência de leitura. A conferência em dev usa a entrega em fluxo; a entrega pelo servidor
web foi conferida na produção simulada em 2026-12-05, com a mídia do dev montada, pelo
`docker/prodsim/midia.sh`: o original sem o local interno na resposta, o pedido de parte do
arquivo (206), o pedido condicional (304), `/midiaprotegida/` pedido de fora (404), a imagem
substituta e a miniatura gerada pela task no worker, com o cache de verdade (registrada em 6 s).
Os limites da geração seguem sem base medida, porque o volume de mídia não é lido.

O local interno novo não redefine o cabeçalho do IP do cliente: ele não passa pelo proxy da
aplicação. A conferência em dev compara, para uma amostra de mídias lidas pelo anônimo, o
código, o tipo e o tamanho da resposta dos dois portais, sem guardar o conteúdo.

## Diferenças esperadas na conferência

- A imagem do Banco de Imagens que nenhuma página cita abre hoje para qualquer pessoa, quando
  é pública, e no `cms` o público recebe a imagem substituta (CMS-MID-011 e 012).
- A largura fora da lista vira 96 no portal atual e é redirecionada para a largura da lista
  mais próxima no `cms` (CMS-MID-003).
- O primeiro pedido de uma miniatura que ainda não existe recebe o original no `cms`, e a
  miniatura gerada na hora no portal atual (CMS-MID-032).
- O cache passa de 30 dias para o prazo curto, e o nome sugerido deixa de ser o caminho do
  armazenamento (CMS-MID-040 e 024).

- A imagem de álbum que uma página pública cita abre, no `cms`, também no endereço canônico
  dela, para quem lê a página; o portal atual só a entrega no endereço da citação e responde
  como inexistente no canônico (CMS-MID-004 e 010).

## Riscos de segurança

A parte não registra risco do legado. Do próprio desenho ficam três pontos que as regras não
fecham sozinhas:

- Enquanto os dois portais convivem, o endereço pedido sem a troca de portal continua
  respondido pelo portal atual. O fechamento das imagens do acervo sem citação (CMS-MID-012) só
  vale para todos na virada de leitura.
- A resposta de inexistente do `cms` e a do portal atual não são iguais. Até a parte dos erros
  (D25), dá para distinguir, pelo corpo, o endereço que o `cms` recusou do que não existe em
  lugar nenhum.
- A resposta em cache compartilhado continua válida até o prazo vencer, mesmo depois de a mídia
  deixar de ser pública. O prazo curto limita a janela (D4).

## Dúvidas

- D1. Quem gera a miniatura (CMS-MID-032 a 036). Opções: (a) uma task, sob demanda: o primeiro
  pedido recebe o original e enfileira a geração, e o registro da versão passa a dizer que a
  largura existe; as que o portal atual já gerou são achadas pela própria task, uma a uma, sem
  varrer o volume; (b) na leitura, como hoje, com trava, gravação atômica e limites: mais
  simples, mas uma requisição continua abrindo imagem e gravando no armazenamento; (c) uma
  carga em lote que confere e gera tudo de uma vez, o que percorre o volume inteiro; (d) o
  `cms` não gera nada: usa as que existirem e entrega o original no resto, o que pede conferir
  o arquivo a cada pedido. Recomendação: (a).
  Decisão (2026-11-30): (a).
- D2. Larguras (CMS-MID-030). Opções: (a) 256, 512 e 1.024, que são as que as telas do `cms`
  pedem; (b) as oito do portal atual. Recomendação: (a): menos arquivos gerados, e nenhuma tela
  do `cms` usa as outras.
  Decisão (2026-11-30): (a).
- D3. Largura fora da lista (CMS-MID-003). Opções: (a) responde como inexistente; (b) cai numa
  largura padrão, como hoje, entregando outra imagem no endereço pedido; (c) redireciona para a
  largura da lista mais próxima. Recomendação: (c), revista em 2026-11-30: a resposta de
  inexistente conta para o bloqueio no proxy da frente, as imagens vêm em rajada, e páginas
  antigas ou de fora pedem as larguras do portal atual que saem da lista (24, 48, 96, 128 e
  768). O redirecionamento não conta, não gera miniatura nova e mantém um endereço por imagem.
  Decisão (2026-11-30): (c).
- D4. Prazo do cache compartilhado da mídia pública (CMS-MID-040). Opções: (a) uma hora, com
  revalidação; (b) um dia, com revalidação; (c) 30 dias, como hoje. Recomendação: (b), revista
  em 2026-11-30: o cache que pesa é o do navegador de cada visitante, e a revalidação responde
  sem corpo e sem contar como erro. O prazo é a janela em que uma imagem despublicada ainda sai
  do cache de quem já a viu.
  Decisão (2026-11-30): (b).
- D5. Resposta a quem está autenticado (CMS-MID-040). Opções: (a) sempre privada, com
  revalidação; (b) compartilhada quando o anônimo também lê a mídia, o que pede uma segunda
  conferência por pedido. Recomendação: (a).
  Decisão (2026-11-30): (a).
- D6. Como o arquivo sai (CMS-MID-020 e 051). Opções: (a) pelo local interno do servidor web,
  novo, apontando o armazenamento protegido, o que mexe em `docker/nginx/` e pede recriar os
  containers; (b) em fluxo pela aplicação, sem mexer no servidor web, ocupando um processo da
  aplicação durante toda a transferência; (c) por uma action da API gerada, na rota da versão
  de mídia, reaproveitando a entrega de arquivos da API (`docs/specs/api/arquivos.md`), com os
  templates do v8 apontando para ela e o despachante sem mudança. Recomendação: (a), com o
  endereço de hoje. A (c) foi estudada em 2026-11-30 a pedido do responsável: a conferência de
  leitura pelo `get_queryset` e o registro da entrega servem, mas o campo da versão é texto e
  não campo de arquivo, o local interno de hoje aponta o armazenamento comum, a miniatura da
  API aceita qualquer tamanho e grava com outro nome, a resposta sai sempre sem cache, e as
  imagens, que vêm às dezenas por página, passariam a contar como requisições de API. A mudança no servidor web é a mesma nos
  três caminhos, salvo o (b).
  Decisão (2026-11-30): (a).
- D7. Imagens do acervo sem citação durante a convivência. Opções: (a) aceitar que o portal
  atual continue a entregá-las a quem não está no v8, até a virada de leitura; (b) fechar antes
  no portal atual, o que mexe no sigad e contraria a decisão de não corrigi-lo. Recomendação: (a).
  Decisão (2026-11-30): (a).
- D8. Arquivo que não é imagem (CMS-MID-023). Opções: (a) PDF abre no navegador, e os demais
  tipos saem para baixar; (b) tudo o que não é imagem sai para baixar. Recomendação: (a). O TIFF,
  que o navegador não mostra, sai para baixar nos dois casos.
  Decisão (2026-11-30): (a).
- D9. Endereço de citação e apelido (CMS-MID-004). Opções: (a) entregam a mídia direto; (b)
  redirecionam para o canônico, o que dobra os pedidos de cada galeria. Recomendação: (a).
  Decisão (2026-11-30): (a).
- D10. Limites da geração (CMS-MID-035 e 061). Faltam os números: tamanho máximo do arquivo,
  número máximo de pontos da imagem e máximo de pedidos pendentes. Opções: (a) 40 MB, 60
  milhões de pontos e 200 pendentes, ajustáveis por configuração; (b) outros valores, dados
  pelo responsável. Recomendação: (a), a conferir contra o tamanho real das fotos do acervo, que
  esta spec não mediu.
  Decisão (2026-11-30): (a).
- D11. Resposta ao pedido de imagem que o usuário não lê ou que não existe (CMS-MID-011), aberta
  em 2026-11-30. Uma página traz dezenas de imagens, e cada resposta de inexistente conta para
  o bloqueio no proxy da frente: a sessão que expirou numa página do acervo, o link antigo para
  uma das imagens do acervo que deixam de ser públicas e o buscador de imagens produzem rajadas
  de erro. Opções: (a) o pedido de imagem (original ou largura de JPEG ou PNG) recebe uma
  imagem substituta, pequena, sem cache e igual nos dois casos, que não diz se a imagem existe;
  página e arquivo que não é imagem continuam respondendo como inexistentes; (b) responde como
  inexistente, como as páginas. Com (a), quem varre endereços de imagem deixa de aparecer para
  o bloqueio, e em troca não recebe nada. Recomendação: (a), por margem pequena.
  Decisão (2026-11-30): (a).

## Fora do escopo

- Arquivo compactado da galeria e contêiner de arquivos.
- Envio, troca, rotação e exclusão de mídia.
- Página própria de imagem e visualizador.
- Endereços antigos com outros sufixos e a resposta de erro igual nos dois portais.
- Fotografias de parlamentar e arquivos do sistema legislativo.
- Armazenamento externo e rede de distribuição de conteúdo.
