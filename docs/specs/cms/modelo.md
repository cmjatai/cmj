# CMS: modelo de dados

Status: acordado (confirmado pelo responsável em 2026-11-29; nada implementado)
Última verificação: 2026-11-29 (commit `d712477f7`)
Código principal: a criar, no app novo cmj/cms
Testes: `cmj/cms/tests/test_capa.py`
Quando ler: Antes de criar ou mexer em model do `cms` ou de levantar de onde vem um dado no sigad.

O `cms` é o app que vai substituir o CMS atual do portal (`cmj/sigad`) como fonte das páginas do
frontend v8. Esta spec define os conceitos e os registros do `cms`: o que cada um guarda, o que o
banco garante e de onde cada dado vem no sigad. As regras de acesso e de gravação ficam em
`servicos.md`, a cópia dos dados em `migrador.md` e a ordem de construção em `roteiro.md`.

O ponto de partida é a separação de papéis que hoje dividem o mesmo registro. No sigad, a classe é
ao mesmo tempo seção de conteúdo, item de menu, separador, redirecionador, item do PNTP e página
de parlamentar, e o documento guarda na mesma tabela a página e as partes dela (`dados.md`,
SIGAD-DAD-002, 010 a 013, 020 e 070). No `cms`, cada papel é um registro próprio.

Todas as regras são `[acordado]`, confirmadas pelo responsável em 2026-11-29, e nenhuma existe no
código. Os números citados vêm de `dados.md` e de medições feitas em 2026-11-29 no banco de
desenvolvimento, com a sessão em somente leitura.

## Escopo

- App que recebe: `cmj.cms`, novo, com rótulo `cms`, registrado entre os apps do portal.
- Pontos de entrada planejados: nenhum nesta spec. Os models são usados pelos serviços, pela API
  gerada e pelas telas do v8, cada um na sua spec.
- Legado tocado: nenhum. O sigad não muda; ele é lido pelo migrador.
- Decisões já tomadas pelo responsável (2026-11-28 e 29): app novo com migrador repetível; o
  sigad é a fonte até a virada; mesmos endereços públicos; a API do `cms` é só a gerada; o app de
  vídeos continua separado e o `cms` depende dele; o Banco de Imagens é interno e a imagem só
  chega ao público por citação; o código de incorporação colado pela redação é aceito de qualquer
  origem.

## Conceitos

| Conceito | Registro | Papel |
| --- | --- | --- |
| Seção | `Secao` | Nó da árvore de conteúdo: agrupa páginas e decide como listá-las |
| Endereço | `Caminho` | Cada endereço público do CMS, com o que ele abre ou para onde redireciona |
| Página | `Pagina` | Unidade de conteúdo publicada: notícia, página institucional, galeria, vídeo, áudio |
| Bloco | `Bloco` | Pedaço ordenado de uma página: texto, imagem, galeria, incorporação, arquivo |
| Item de galeria | `ItemDeGaleria` | Citação ordenada de uma mídia por um bloco de galeria |
| Álbum | `Album` | Conjunto interno de mídias do Banco de Imagens |
| Mídia | `Midia`, `VersaoDeMidia` | Imagem ou arquivo guardado, com as versões |
| Navegação | `Navegacao`, `ItemDeNavegacao` | Árvore nomeada de itens: menu geral, Transparência, Acesso Rápido, Serviços |
| Atalho | `Atalho` | Destino nomeado e reutilizável: rótulo, ícone, descrição e para onde leva |
| Trilha de rota | `TrilhaDeRota` | Onde uma tela de fora do CMS, ou um app inteiro, se pendura na navegação (`trilhas.md`) |
| Destaque | `Destaque`, `ItemDeDestaque` | Lista ordenada e nomeada de páginas: os destaques da capa |
| Regra de acesso | `RegraDeAcesso` | Quem, além do grupo, lê ou edita uma seção ou página restrita |
| Execução do migrador | `ExecucaoDoMigrador` | Cada rodada da cópia do sigad, com as contagens e o resultado |
| Divergência | `Divergencia` | Caso da origem que não coube no modelo e espera decisão ou correção |

## Regras

### Comum a todos os registros

- CMS-MOD-001 [acordado] Todo registro do `cms` guarda quem criou, quem alterou por último, quando
  foi criado e quando foi alterado. Evidência: a criar.
- CMS-MOD-002 [acordado] Todo registro vindo do sigad guarda o model e o id de origem e a
  impressão digital da origem, e o par destino e origem é único. Evidência: a criar.
- CMS-MOD-003 [acordado] Nenhum registro do `cms` aponta para registro do sigad por chave
  estrangeira. Evidência: a criar.
- CMS-MOD-004 [acordado] O registro que o código precisa achar pelo nome tem uma chave textual
  única e opcional (`Secao`, `Navegacao`, `Destaque`); o código nunca cita id. Evidência: a criar.

### Seção

- CMS-MOD-010 [acordado] A seção tem pai opcional, título, rótulo curto opcional, subtítulo,
  descrição, ordem entre irmãs e visibilidade, que é pública ou restrita. Evidência: a criar.
- CMS-MOD-011 [acordado] A seção tem uma apresentação, que diz como a página dela lista o
  conteúdo: lista de notícias, galerias, vídeos, áudios, subsite, página única, página de
  parlamentar, lista de parlamentares, Transparência ou mapa do site. Pode ter também um destino
  de redirecionamento, para onde o endereço dela leva (`listagem.md`, CMS-LIS-001, 002 e 007).
  Evidência: a criar.
- CMS-MOD-012 [acordado] A seção pode ter uma página de capa, que precisa ser uma página da
  própria seção. Evidência: a criar.
- CMS-MOD-013 [acordado] A seção de subsite tem um tema escolhido numa lista fechada; não guarda
  CSS livre. Evidência: a criar.
- CMS-MOD-014 [acordado] A seção de página de parlamentar aponta para um parlamentar, e cada
  parlamentar tem no máximo uma. Evidência: a criar.
- CMS-MOD-015 [acordado] A seção guarda o tipo padrão das páginas criadas nela.
  Evidência: a criar.
- CMS-MOD-016 [acordado] O banco recusa seção que seja pai de si mesma, e o serviço recusa ciclo
  na árvore. Evidência: a criar.
- CMS-MOD-017 [acordado] A seção guarda a visibilidade efetiva, que é a mais restritiva entre a
  dela e a das seções acima. O campo é derivado: quem o preenche é o serviço, nunca quem edita
  (`servicos.md`, CMS-SRV-021 e 024). Evidência: a criar.

### Endereço

- CMS-MOD-020 [acordado] Cada endereço público do CMS é um registro de `Caminho`, e o texto do
  endereço é único no banco, sem distinguir maiúsculas. Evidência: a criar.
- CMS-MOD-021 [acordado] O caminho tem exatamente um alvo: uma seção, uma página, uma mídia, um
  item de navegação ou um destino de redirecionamento. O banco garante que só um está
  preenchido. Evidência: a criar.
- CMS-MOD-022 [acordado] Cada seção, página e item de navegação com página própria tem um caminho
  canônico; os demais caminhos do mesmo alvo são apelidos, que redirecionam para o canônico.
  Evidência: a criar.
- CMS-MOD-023 [acordado] O caminho canônico não muda quando o título muda. Trocá-lo é um ato de
  quem edita, e o endereço antigo vira apelido. Evidência: a criar.
- CMS-MOD-024 [acordado] O caminho de redirecionamento guarda o destino e se o redirecionamento é
  permanente. Evidência: a criar.
- CMS-MOD-025 [acordado] O endereço não começa por prefixo reservado a outras rotas do portal, e
  a lista de prefixos reservados fica num lugar só. Evidência: a criar.
- CMS-MOD-026 [acordado] O endereço do portal anterior de cada página migra como apelido dela.
  Evidência: a criar.

### Página e bloco

- CMS-MOD-030 [acordado] A página pertence a uma seção e tem tipo (notícia, página, galeria,
  vídeo ou áudio), título, descrição, autor opcional, visibilidade (pública, restrita ou
  privada), data de início e de fim de publicação, e a marca de aparecer nas listagens.
  Evidência: a criar.
- CMS-MOD-031 [acordado] A página liga-se a parlamentares, a matérias legislativas e a seções
  relacionadas. Evidência: a criar.
- CMS-MOD-032 [acordado] A página de vídeo do canal aponta para o registro do vídeo no app de
  vídeos, e não guarda cópia dos dados dele. Evidência: a criar.
- CMS-MOD-033 [acordado] A página guarda o estado de envio a cada rede social. Evidência: a criar.
- CMS-MOD-034 [acordado] O conteúdo da página é uma lista ordenada de blocos, e a ordem é única
  dentro da página. Evidência: a criar.
- CMS-MOD-035 [acordado] O bloco tem tipo (texto, imagem, galeria, incorporação ou arquivo),
  largura (normal ou estendida), e título, descrição e autor opcionais. Evidência: a criar.
- CMS-MOD-036 [acordado] O bloco de texto guarda HTML já saneado. Evidência: a criar.
- CMS-MOD-037 [acordado] O bloco de imagem e o de arquivo apontam para uma mídia; o de imagem tem
  alinhamento. Evidência: a criar.
- CMS-MOD-038 [acordado] O bloco de incorporação guarda o endereço do conteúdo incorporado, de
  esquema `http` ou `https`, e não guarda HTML. O provedor é deduzido do endereço.
  Evidência: a criar.
- CMS-MOD-039 [acordado] O bloco de incorporação de um vídeo do canal aponta também para o
  registro do vídeo. Evidência: a criar.
- CMS-MOD-040 [acordado] O bloco de galeria tem itens ordenados, cada um citando uma mídia, com
  título, descrição e autor próprios opcionais. A mesma mídia pode ser citada por várias galerias.
  Evidência: a criar.
- CMS-MOD-041 [acordado] O banco garante que cada bloco tem só os dados do tipo dele.
  Evidência: a criar.

### Mídia e álbum

- CMS-MOD-050 [acordado] A mídia tem título, descrição e crédito opcionais e uma ou mais versões;
  a versão guarda o caminho do arquivo no armazenamento, o tipo do conteúdo e quem enviou. A
  versão em uso é a mais recente. Evidência: a criar.
- CMS-MOD-051 [acordado] O arquivo migrado continua no caminho em que está; o `cms` guarda o
  mesmo caminho e não copia arquivo. Evidência: a criar.
- CMS-MOD-052 [acordado] O registro de versão não carrega chave de armazenamento externo nem
  marcação que dispare leitura do arquivo ao gravar. Evidência: a criar.
- CMS-MOD-053 [acordado] O álbum é interno: tem seção, título, descrição e data, e as mídias dele
  têm ordem. Uma mídia pertence a no máximo um álbum. Evidência: a criar.
- CMS-MOD-054 [acordado] A mídia enviada direto para uma página não tem álbum. Evidência: a criar.

### Navegação

- CMS-MOD-060 [acordado] Uma navegação é uma árvore nomeada de itens. O menu geral, a
  Transparência, o Acesso Rápido e os Serviços são navegações. A navegação pode ter um atalho de
  raiz, que diz para onde ela mesma leva (`navegacao.md`, CMS-NAV-035; decisão do responsável
  em 2026-11-29). Evidência: a criar.
- CMS-MOD-061 [acordado] O item de navegação tem pai opcional, ordem entre irmãos e tipo: atalho,
  grupo, cabeçalho ou separador. Só o item do tipo atalho aponta para um atalho.
  Evidência: a criar.
- CMS-MOD-062 [acordado] O atalho tem rótulo, descrição, ícone e um alvo: uma seção, uma página,
  um caminho do próprio portal ou um endereço externo. O banco garante que só um está preenchido.
  Evidência: a criar.
- CMS-MOD-063 [acordado] O mesmo atalho pode estar em vários itens, de navegações diferentes ou
  de grupos diferentes da mesma. Evidência: a criar.
- CMS-MOD-064 [acordado] O atalho tem um código de transparência opcional, em texto livre.
  Evidência: a criar.
- CMS-MOD-065 [acordado] O item de primeiro nível pode ter o número da coluna em que aparece no
  painel de Acesso à Informação. Evidência: a criar.
- CMS-MOD-066 [acordado] O caminho do próprio portal guardado num atalho é relativo; endereço
  completo só para site externo. Evidência: a criar.
- CMS-MOD-067 [acordado] O mapa do site não tem marcação própria: é derivado das navegações.
  Evidência: a criar.
- CMS-MOD-068 [acordado] O item de navegação está ativo ou inativo. O item inativo e os que
  estão abaixo dele não aparecem fora das telas de operador (`servicos.md`, CMS-SRV-038).
  Evidência: a criar.

### Trilha de rota

- CMS-MOD-070 [acordado] A trilha de rota liga uma rota do portal, ou um namespace inteiro, a um
  item de navegação, que é a âncora da tela; a trilha da tela passa pela linha de ascendentes
  desse item. Como ela é resolvida está em `trilhas.md`. Evidência: a criar.
- CMS-MOD-071 [acordado] A trilha de rota é única por alcance, nome e parâmetros, e o serviço
  recusa nome de rota ou de namespace que não existe. Evidência: a criar.
- CMS-MOD-072 [retirada] Substituída por CMS-MOD-073.
- CMS-MOD-073 [acordado] A trilha de rota guarda o alcance (rota ou namespace), o nome, os
  parâmetros opcionais, a âncora opcional, um rótulo opcional e se está ativa. Ela não tem
  origem no sigad e fica fora de CMS-MOD-002 (`trilhas.md`, CMS-TRI-001 a 004).
  Evidência: a criar.

### Destaque

- CMS-MOD-080 [implementado] O destaque é uma lista nomeada de páginas, com ordem, achada pela chave.
  Evidência: `cmj/cms/models/m_destaque.py::Destaque`.
- CMS-MOD-081 [implementado] A mesma página não entra duas vezes no mesmo destaque.
  Evidência: `cmj/cms/models/m_destaque.py::ItemDeDestaque.Meta`.

### Regra de acesso

- CMS-MOD-090 [acordado] A regra de acesso liga um usuário a uma seção ou a uma página, com o
  papel de leitor ou de editor. O banco garante que só um dos dois alvos está preenchido.
  Evidência: a criar.
- CMS-MOD-091 [acordado] A regra é única por usuário, alvo e papel. Evidência: a criar.

### Registros do migrador

- CMS-MOD-095 [acordado] A execução do migrador guarda início, fim, versão do transformador,
  contagens de agregados lidos, candidatos, gravados e excluídos, o resultado e a geração do
  conteúdo, que avança só quando a execução grava (`migrador.md`, CMS-MIG-044 e 113).
  Evidência: a criar.
- CMS-MOD-096 [acordado] A divergência guarda o tipo, o model e o id da origem, uma frase curta,
  a raiz examinada em que foi vista e a execução que a viu por último, e é única por tipo e
  origem (`migrador.md`, CMS-MIG-114; `operacao-migrador.md`, D5).
  Evidência: a criar.
- CMS-MOD-097 [acordado] Os registros do migrador são do sistema: não têm dono nem origem, e
  ficam fora de CMS-MOD-001 e 002. Evidência: a criar.

## Requisitos de segurança

- CMS-MOD-100 [acordado] A unicidade do endereço e a exclusividade do alvo de caminho, de atalho,
  de bloco e de regra de acesso são garantidas pelo banco, não só pelo formulário. Item da varredura: 1. Evidência: a criar.
- CMS-MOD-101 [acordado] Nenhum campo do `cms` guarda CSS, script ou HTML sem saneamento: o HTML
  só existe no bloco de texto e nas descrições, e é saneado antes de gravar. Item da varredura: 4. Evidência: a criar.
- CMS-MOD-102 [acordado] O arquivo de mídia fica num armazenamento sem endereço público; o `cms`
  só o entrega por uma rota que confere o acesso. Item da varredura: 3. Evidência: a criar.
- CMS-MOD-103 [acordado] O destino de um caminho de redirecionamento e o alvo externo de um atalho
  aceitam só os esquemas `http` e `https`. Item da varredura: 4. Evidência: a criar.
- CMS-MOD-104 [acordado] O registro de mídia não guarda chave de armazenamento externo, e os
  campos de origem do migrador não saem pela API para quem não é superusuário. Item da varredura: 2. Evidência: a criar.

## Desenho

| Peça | Onde | Padrão | Papel |
| --- | --- | --- | --- |
| Models em módulos por conceito | models do app, um módulo por conceito | | Um conceito por arquivo, como na LOA |
| Base de origem | mixin abstrato dos models | Template Method | Campos de origem e impressão digital (CMS-MOD-002) |
| `Secao`, `ItemDeNavegacao` | models | Composite | Árvores com pai e ordem |
| `Caminho` | models | Identity Map persistido | Registro único de endereços e apelidos (CMS-MOD-020 a 026) |
| `Atalho` | models | Flyweight | Um destino compartilhado por vários itens (CMS-MOD-063) |
| Tipos de bloco | serviços | Strategy, Registry | O que cada tipo de bloco exige, valida e exibe |
| Apresentações de seção | serviços | Strategy, Registry | O que cada apresentação lista |
| Serviço de cada model | serviços | Contrato do serviço do model | Regras de acesso e de gravação (`servicos.md`) |

## De onde vem cada dado

| No sigad | No cms |
| --- | --- |
| Classe estrutural, de conteúdo ou mista, que lista conteúdo | `Secao` |
| `parent`, `codigo` | Pai e ordem da seção, ou do item de navegação |
| `titulo`, `apelido`, `subtitle`, `descricao` | Título, rótulo curto, subtítulo e descrição da seção ou do atalho |
| `slug` de classe e de documento raiz | `Caminho` canônico |
| `old_path` | `Caminho` apelido |
| `template_classe` | Apresentação da seção |
| `tipo_doc_padrao`, `template_doc_padrao` | Tipo padrão das páginas da seção |
| `parlamentar`, `capa` | Parlamentar e capa da seção |
| `metadata.styles` | Tema da seção |
| Marca de menu geral | Item na navegação do menu geral |
| Classe não pública marcada para o menu, o mapa do site ou a Transparência | Item de navegação inativo |
| Visibilidade da classe | Visibilidade da seção; a classe privada não vira seção privada (`servicos.md`, D2 e D3) |
| Título `__` | Item de navegação separador |
| Destino `__` | Item de navegação grupo ou cabeçalho |
| Classe de redirecionamento por endereço | `Atalho`, os itens que o usam e um `Caminho` de redirecionamento no endereço antigo |
| Classe de redirecionamento por view | `TrilhaDeRota`, criada na carga inicial das trilhas (`trilhas.md`) |
| Marca PNTP, `pntp_servico`, classe com template PNTP | Itens das navegações de Transparência e de Serviços |
| `atricon`, `icon_classe` | Código de transparência e ícone do atalho |
| Relação entre classes referente e referenciada | Itens de navegação que apontam o mesmo atalho |
| Marca de Acesso à Informação, `col_in_inf` | Navegação `acesso-a-informacao`, com a coluna em cada categoria (`acesso-informacao.md`) |
| Documento raiz | `Pagina` |
| Contêiner e parte | `Bloco`, com a largura do contêiner |
| Parte de vídeo e de áudio | Bloco de incorporação |
| Referência entre documentos | `ItemDeGaleria` |
| Álbum do Banco de Imagens | `Album` |
| `Midia`, `VersaoDeMidia` | `Midia`, `VersaoDeMidia`, com o mesmo caminho de arquivo |
| `extra_data` | Não migra: a página de vídeo aponta o registro do vídeo |
| `metadata.send` | Estado de envio da página |
| Caixa de publicação | `Destaque` e `ItemDeDestaque` |
| Regras de classe e de documento com usuário | `RegraDeAcesso` com papel de leitor |
| `menu_lateral`, `list_in_menu_sapl`, datas de publicação da classe, caixas sem leitor | Não migram |

## Dúvidas

- D1. Menu geral, Transparência, Acesso Rápido e Serviços como navegações de um mesmo tipo, com
  atalhos reutilizáveis (CMS-MOD-060 a 066). Opções: (a) um tipo só de navegação, como proposto;
  (b) menu e catálogo de transparência em registros separados. Recomendação: (a), porque os 55
  itens do Acesso Rápido e dos Serviços são os mesmos da Transparência (SIGAD-DAD-044). Decisão (2026-11-29): (a).
- D2. Contêiner. Opções: (a) a página tem blocos em sequência, e a largura do contêiner vira
  atributo do bloco (CMS-MOD-035); (b) manter um nível de faixa entre a página e os blocos.
  Dos 16.896 contêineres, 3.392 estão vazios, nenhum tem descrição e 825 têm título, 775 deles
  contêineres estendidos de notícia; 628 páginas têm mais de um contêiner. Recomendação: (a), com
  o título do contêiner passando ao primeiro bloco dele que não tenha título, e o caso em que os
  dois têm título saindo no relatório do migrador. Decisão (2026-11-29): (a). Ajuste do mesmo dia
  (`migrador.md`, CMS-MIG-065): nesse caso o título vira um bloco só de título, e nada se perde.
- D3. Página de parlamentar. Opções: (a) seção própria ligada ao parlamentar, como hoje
  (CMS-MOD-014); (b) página derivada do cadastro do parlamentar, sem registro no `cms`.
  Recomendação: (a), que mantém endereço, ordem e presença no menu sem regra especial. Decisão (2026-11-29): (a).
- D4. Banco de Imagens. Opções: (a) `Album` e `Midia` como registros próprios e internos
  (CMS-MOD-053); (b) álbum como página de um tipo interno. Os 768 álbuns têm todos um só
  contêiner, com 60.316 imagens; 14.982 delas são citadas por galerias, e 100 por mais de uma.
  Recomendação: (a). Decisão (2026-11-29): (a).
- D5. Endereço estável (CMS-MOD-023). Opções: (a) o endereço só muda por ato de quem edita, e o
  antigo vira apelido; (b) o endereço acompanha o título, como hoje, deixando apelido automático.
  Recomendação: (a). Decisão (2026-11-29): (a).
- D6. Endereços atuais de imagem e de referência, cerca de 80 mil. Opções: (a) migram como
  caminhos que apontam a mídia, e a mídia sai quando alguma página visível a cita; (b) não migram,
  e a mídia só tem o endereço novo. Recomendação: (a), que preserva os links existentes.
  Decisão (2026-11-29): (a).
- D7. Versões de mídia. Opções: (a) manter a tabela de versões (CMS-MOD-050); (b) guardar só a
  versão atual. Recomendação: (a): a cópia fica direta e 71 mídias têm mais de uma versão.
  Decisão (2026-11-29): (a).
- D8. Mapa do site (CMS-MOD-067). Opções: (a) derivado das navegações; (b) marcação própria, como
  hoje. Recomendação: (a): hoje as duas marcações não coincidem (SIGAD-DAD-015). Decisão (2026-11-29): (a).
- D9. Texto guardado na própria página, em 3.998 documentos, 7 deles em markdown (SIGAD-DAD-076).
  Opções: (a) vira o primeiro bloco de texto, com o markdown convertido; (b) a página mantém um
  campo de texto próprio. Recomendação: (a). Decisão (2026-11-29): (a).
- D10. Documento marcado como PNTP, 7 registros (SIGAD-DAD-042). Opções: (a) vira atalho para a
  página, num item da navegação; (b) a página mantém a marca. Recomendação: (a). Decisão (2026-11-29): (a).
- D11. Endereços curtos e o registro de acessos (SIGAD-DAD-096). Opções: (a) ficam onde estão,
  fora do `cms`; (b) migram para o `cms`. Recomendação: (a): eles guardam o endereço longo, que
  não muda. Decisão (2026-11-29): (a).
- D12. As 326 páginas de vídeo fora do espelho do canal (SIGAD-DAD-051). Opções: (a) páginas de
  vídeo comuns, com bloco de incorporação; (b) ligá-las ao registro do vídeo quando existir.
  Recomendação: (a). Decisão (2026-11-29): (a).

## Fora do escopo

- Quem lê e quem grava cada registro, e a regra de "publicado": `servicos.md`.
- Como os dados chegam do sigad e o que é normalizado na cópia: `migrador.md`.
- Telas, templates e rotas: uma mini-spec por parte do `roteiro.md`.
- Índice de busca e envio à rede social: parte de integrações do roteiro.
