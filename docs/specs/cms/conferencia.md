# CMS: conferência de cada parte

Status: acordado (confirmado pelo responsável em 2026-11-29; nada implementado)
Última verificação: 2026-11-29 (commit `d712477f7`)
Código principal: a criar, no app novo cmj/cms
Testes: a criar
Quando ler: Ao conferir uma parte do `cms`: testes, conferência de dados, paridade de conteúdo e de
acesso, prints e aprovação visual.

Cada parte do `roteiro.md` só fica pronta depois de conferida. Esta spec diz o que é conferido,
em que ordem, com que ferramenta e o que conta como diferença aceita. A conferência tem um lado
automático, que roda quantas vezes for preciso, e um lado humano: a aprovação visual do
responsável, que é o critério de pronto.

A conferência compara sempre duas coisas que existem ao mesmo tempo: o portal atual, que lê o
sigad, e o v8, que lê o `cms`. No mesmo endereço, sem o cookie da troca de portal responde o
portal atual, e com o cookie responde o v8.

Todas as regras são `[acordado]`, confirmadas pelo responsável em 2026-11-29, e nenhuma existe no
código. As quatro dúvidas foram decididas pelo responsável em 2026-11-29, e as regras estão na
opção escolhida.

## Escopo

- App que recebe as ferramentas: `cmj.cms`, num pacote próprio de conferência, com o command
  `cms_conferir`.
- Pontos de entrada planejados: o command `cms_conferir`. Não há rota HTTP nem task.
- Legado tocado: nenhum. O sigad é só lido, pelas mesmas funções que as telas do portal atual
  usam.
- Ambiente: só o de desenvolvimento. Nada desta spec roda contra produção.

## Camadas, na ordem

| Camada | O que responde | Quem faz |
| --- | --- | --- |
| 1. Testes | As regras da mini-spec valem, em cada perfil de acesso | `pytest`, só os testes da parte |
| 2. Conferência de dados | O que o `cms` entrega é o que o portal atual entrega, por capacidade | `cms_conferir` |
| 3. Repetição do migrador | Rodar de novo não grava nada | `cms_migrar` |
| 4. Paridade de conteúdo | A página do v8 tem o conteúdo da página do portal atual | `cms_conferir`, por HTTP |
| 5. Paridade de acesso | O que não é público não aparece no v8 | `cms_conferir`, por HTTP, e os testes da camada 1 |
| 6. Prints | Os dois portais lado a lado, no mesmo endereço | Navegador automatizado, fora do repositório |
| 7. Aprovação visual | A tela está boa | O responsável |
| 8. Checagens finais | O repositório continua consistente | `specs_check`, `check`, testes de varredura do v8 |

Uma camada só começa com a anterior sem pendência.

## Regras

### Testes

- CMS-CNF-001 [acordado] Toda regra da mini-spec da parte que vira código tem teste ligado a ela.
  Evidência: a criar.
- CMS-CNF-002 [acordado] Cada ponto de entrada da parte tem teste de acesso para anônimo, conta
  sem vínculo, leitor de restritos e superusuário e, quando a parte grava, para a redação e a
  estrutura. Evidência: a criar.
- CMS-CNF-003 [acordado] As regras de negócio são testadas direto no serviço, sem HTTP. Por ponto
  de entrada bastam os testes de acesso e o de que ele chama o serviço. Evidência: a criar.
- CMS-CNF-004 [acordado] Os testes criam os próprios dados e não dependem do banco de
  desenvolvimento. Os do migrador montam a origem no banco de teste e conferem a projeção.
  Evidência: a criar.
- CMS-CNF-005 [acordado] Toda parte que mexe no migrador testa a repetição, com a contagem de
  gravações por tabela igual a zero na segunda execução, a exclusão por ausência e a falha de um
  agregado sem afetar os outros. Evidência: a criar.
- CMS-CNF-006 [acordado] Cada tela pública tem teste que fixa o teto de consultas ao banco, e o
  teto não cresce com o número de itens da tela. Evidência: a criar.

### Conferência de dados

- CMS-CNF-010 [acordado] Cada capacidade conferida tem um comparador, que põe lado a lado a saída
  da função que a tela do portal atual usa e a saída do serviço do `cms`. O lado do portal atual
  nunca é uma consulta reescrita para a conferência. Evidência: a criar.
- CMS-CNF-011 [acordado] Os comparadores cobrem, conforme a parte: quais páginas cada seção lista
  para anônimo e em que ordem, os blocos de cada página, as mídias que cada página cita, a
  árvore de cada navegação, os itens de cada destaque e os endereços e para onde cada um leva.
  Evidência: a criar.
- CMS-CNF-012 [acordado] A conferência de dados cobre todos os registros do tipo, e não uma
  amostra. Evidência: a criar.
- CMS-CNF-013 [acordado] Toda diferença esperada está declarada numa lista, cada uma ligada à
  decisão que a criou, pelo ID da regra. Diferença fora da lista reprova a conferência.
  Evidência: a criar.
- CMS-CNF-014 [acordado] O command abre a própria transação em somente leitura e não grava nada,
  nem no banco, nem no armazenamento de arquivos. Evidência: a criar.
- CMS-CNF-015 [acordado] O resultado traz as contagens e, de cada diferença, o tipo, o id e o
  campo. O command termina com código 1 quando há diferença não esperada. Evidência: a criar.

### Repetição do migrador

- CMS-CNF-020 [acordado] Depois da cópia, o modo do migrador que só relata não tem nada a gravar,
  e uma segunda execução deixa o registro de execução com zero gravados e zero excluídos.
  Evidência: a criar.
- CMS-CNF-021 [acordado] A parte confere os três atos da redação no editor atual, feitos pelo
  responsável ou a pedido dele: editar, despublicar e excluir uma página aparecem no v8 no ciclo
  seguinte. Evidência: a criar.

### Paridade de conteúdo

- CMS-CNF-030 [acordado] A amostra de endereços é tirada do banco por estratos do tipo conferido,
  com semente fixa, de modo que a mesma chamada dá a mesma amostra. Os estratos são a seção, o
  ano de publicação e o que a página contém. Evidência: a criar.
- CMS-CNF-031 [acordado] A amostra tem até 30 endereços por tipo, mais todos os casos especiais
  que a mini-spec da parte lista. O tipo com até 50 páginas é conferido inteiro.
  Evidência: a criar.
- CMS-CNF-032 [acordado] Cada endereço é pedido duas vezes ao servidor de desenvolvimento, sem o
  cookie e com ele, e são comparados: o código da resposta, o título, o texto do conteúdo, os
  links do conteúdo, as imagens e as metatags. Nas listagens, também a sequência de itens da
  primeira e da última página. Evidência: a criar.
- CMS-CNF-033 [acordado] A comparação é do conteúdo, não da marcação: espaços, entidades e a
  largura pedida de uma imagem não contam como diferença. Evidência: a criar.
- CMS-CNF-034 [acordado] O pedido é feito sem motor de JavaScript: o que a página do v8 mostra
  sem JavaScript é o que se compara. Evidência: a criar.
- CMS-CNF-035 [acordado] As diferenças esperadas de conteúdo seguem a mesma lista de CMS-CNF-013.
  Evidência: a criar.

### Paridade de acesso

- CMS-CNF-040 [acordado] Uma amostra de endereços que não são públicos é pedida como anônimo, sem
  o cookie e com ele. No v8 todos respondem como endereço inexistente. Evidência: a criar.
- CMS-CNF-041 [acordado] Os demais perfis são conferidos nos testes da camada 1, e não por HTTP:
  a conferência não faz login nem cria conta no banco de desenvolvimento. Evidência: a criar.
- CMS-CNF-042 [acordado] O endereço que o portal atual entrega a anônimo e o v8 não entrega, ou o
  contrário, só passa se estiver na lista de diferenças esperadas. Evidência: a criar.

### Prints

- CMS-CNF-050 [acordado] De cada tipo de tela da parte são fotografados três endereços: um comum,
  o mais longo e um caso de borda que a mini-spec aponta. Evidência: a criar.
- CMS-CNF-051 [acordado] Cada endereço é fotografado no portal atual, nas larguras de 390 e de
  1.280, e no v8, nas mesmas larguras, no modo claro e no escuro. Evidência: a criar.
- CMS-CNF-052 [acordado] Os prints ficam fora do repositório, numa pasta por parte e data, e
  nenhum é versionado. Evidência: a criar.
- CMS-CNF-053 [acordado] Cada par vem com a descrição do que bate, do que difere e do que falta.
  A diferença que não foi decidida é corrigida ou vira dúvida antes da aprovação.
  Evidência: a criar.

### Aprovação e fecho

- CMS-CNF-060 [acordado] A parte fica "aguardando aprovação" quando as camadas 1 a 6 estão sem
  pendência, e "pronta" só com a aprovação explícita do responsável. Só então o tipo dela é
  ligado no despachante (`roteiro.md`, CMS-ROT-004). Evidência: a criar.
- CMS-CNF-061 [acordado] O ajuste pedido na aprovação refaz as camadas que ele afeta.
  Evidência: a criar.
- CMS-CNF-062 [acordado] A parte só vai para commit com o `specs_check` sem achados, o
  `manage.py check` limpo, o `makemigrations --check --dry-run` mostrando só o que é dela e os
  testes de varredura do v8 passando. Evidência: a criar.

## Requisitos de segurança

- CMS-CNF-070 [acordado] A conferência roda só no ambiente de desenvolvimento. O command recusa
  rodar fora do modo de desenvolvimento. Item da varredura: 6. Evidência: a criar.
- CMS-CNF-071 [acordado] O cookie da troca de portal usado na conferência é gerado no próprio
  ambiente, sem senha e sem login de conta real. Item da varredura: 1. Evidência: a criar.
- CMS-CNF-072 [acordado] O resultado da conferência leva só tipo, id, campo e endereço: nenhum
  nome, e-mail nem trecho de conteúdo. Item da varredura: 2. Evidência: a criar.
- CMS-CNF-073 [acordado] O print de tela que não é pública fica na máquina do responsável e não
  vai para o repositório nem para serviço externo. Item da varredura: 2. Evidência: a criar.
- CMS-CNF-074 [acordado] A conferência não varre, não mede e não apaga nada no armazenamento de
  arquivos. As imagens são pedidas só pelas páginas da amostra, como num acesso comum.
  Item da varredura: 3. Evidência: a criar.
- CMS-CNF-075 [acordado] A amostra tem teto por execução, e os pedidos vão só ao servidor local.
  Item da varredura: 7. Evidência: a criar.

## Desenho

| Peça | Padrão | Papel |
| --- | --- | --- |
| Comparador de cada capacidade | Strategy, Registry | Saída da função do portal atual contra a do serviço do `cms` |
| Lista de diferenças esperadas | Specification | Cada diferença aceita, ligada ao ID da regra que a decidiu |
| Amostrador | Strategy por estrato | Tira os endereços do banco, com semente fixa |
| Coletor de página | Gateway | Pede o endereço ao servidor de desenvolvimento, sem e com o cookie |
| Extrator de conteúdo | Strategy | Tira título, texto, links, imagens e metatags de uma resposta |
| Resultado da conferência | Value Object | Contagens e diferenças, sem conteúdo |
| Conferência | Facade, com `from_settings()` | Monta as peças; é o que o command chama |

O pacote da conferência fica à parte dos serviços. Ele e o do migrador são os únicos do `cms`
que importam o sigad, e os dois saem junto com o sigad, depois da virada de escrita.

## Riscos de segurança

Nenhum: a spec descreve ferramenta nova, de uso em desenvolvimento (2026-11-29).

## Dúvidas

- D1. Onde ficam as ferramentas da conferência. Opções: (a) num pacote do `cms`, em classes, com
  o command `cms_conferir` e testes próprios; (b) em scripts fora do repositório, como as
  conferências de paridade já feitas na LOA. O roteiro tem mais de 30 partes, e cada uma repete
  a conferência. Recomendação: (a): a ferramenta acompanha a versão do migrador e fica à mão de
  quem continuar o trabalho. Decisão (2026-11-29): (a).
- D2. Tamanho da paridade de conteúdo (CMS-CNF-030 e 031). Opções: (a) amostra de até 30
  endereços por tipo, por estratos, mais os casos especiais, e o tipo pequeno inteiro; a
  conferência de dados, que é barata, cobre tudo; (b) todos os endereços, sempre. São 15.833
  páginas, e cada uma pede duas respostas e as imagens dela. Recomendação: (a).
  Decisão (2026-11-29): (a).
- D3. Quantos prints por tipo de tela (CMS-CNF-050 e 051). Opções: (a) três endereços, com 2
  prints do portal atual e 4 do v8 cada um, 18 por tipo; (b) um endereço só, 6 prints; (c) mais
  endereços. Recomendação: (a). Decisão (2026-11-29): (a).
- D4. Perfis autenticados na paridade por HTTP (CMS-CNF-041). Opções: (a) por HTTP só anônimo;
  leitor de restritos, redação e superusuário são conferidos nos testes, com dados criados no
  banco de teste; (b) criar contas de conferência no banco de desenvolvimento e fazer login com
  elas. Recomendação: (a): não grava conta nem sessão no banco de desenvolvimento, e os testes
  cobrem cada perfil em todo ponto de entrada. Decisão (2026-11-29): (a).

## Fora do escopo

- Teste de carga da capa e ensaio na produção simulada: o preparo da virada de leitura, no
  `roteiro.md`.
- Testes do frontend do v8: seguem `docs/frontend/v8.md`.
- Rebuild dos frontends, push e docker, que ficam com o responsável.
