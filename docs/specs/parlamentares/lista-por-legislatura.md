# Parlamentares: lista por legislatura

Status: desejado; adiada pelo responsável em 2026-11-30, para a reformulação futura de
`sapl/parlamentares`. Da tela nova nada é implementado agora, e as dúvidas ficam sem decisão. A
exceção é PARL-LEG-040, implementada na tela do portal atual
Última verificação: 2026-11-30 (commit `cffd3833e`); PARL-LEG-040 em 2026-12-12 (commit
`e5b99b63d`)
Código principal: `cmj/sigad/views.py` (só a tela do portal atual); o da tela nova, a criar
Testes: `cmj/sigad/tests/test_mesa_diretora.py` (só a tela do portal atual); os da tela nova, a criar
Quando ler: Antes de mexer na Mesa da tela `/parlamentar` ou de retomar a lista por legislatura,
adiada.

No portal atual, `/parlamentar` mostra os parlamentares de uma legislatura: o seletor das
legislaturas, as sessões legislativas da escolhida, a Mesa Diretora da sessão escolhida, os
titulares, os suplentes, os inativos e as comissões da sessão, com a fotografia de cada pessoa.
Hoje quem atende esse endereço é uma view do CMS antigo, que lê o cadastro do sistema
legislativo. Esta spec descreve a tela nova, no v8.

Por decisão do responsável (2026-11-30), a tela é do sistema legislativo, e não do `cms`: tudo o
que ela mostra vem do cadastro de parlamentares e de comissões, e a regra de quem é titular,
suplente ou inativo é legislativa. A regra fica num serviço de `sapl.parlamentares`, e a tela,
no lado Django do v8. Do `cms` vêm só o endereço, que é o de uma seção, o link para a página
de cada parlamentar e a trilha, descritos em `docs/specs/cms/parlamentares.md`. Essa parte,
que era a D14 do roteiro do `cms`, saiu do escopo dele em 2026-12-05 e volta com a
reformulação de `sapl/parlamentares`.

Os números vêm de medição feita em 2026-11-30 no banco de desenvolvimento, com a sessão em
somente leitura, e o comportamento de hoje, da leitura do código do portal atual.

## O que os dados mostram

| Medida | Quantidade |
| --- | --- |
| Legislaturas, uma delas a atual | 20 |
| Sessões legislativas, de 3 a 8 por legislatura | 81 |
| Mandatos por legislatura | de 10 a 19 |
| Parlamentares com algum mandato | 171 |
| Parlamentares com mandato que têm página no portal | 164 |
| Mandatos na legislatura atual, todos de titular, todos com página e com fotografia | 10 |
| Registros de composição de Mesa, em 75 das 81 sessões legislativas | 251 |
| Comissões, com 99 composições e 302 participações | 20 |
| Afastamentos registrados, de 3 parlamentares, nenhum da legislatura atual | 5 |

A tela de hoje:

- lê dois parâmetros: `l`, o número do registro da legislatura, e `sl`, o da sessão
  legislativa. Sem eles, vale a legislatura atual e a sessão legislativa atual dela ou, se
  nenhuma é a atual, a primeira. Com `sl`, a legislatura é a da sessão;
- mostra o seletor com as 20 legislaturas e, da escolhida, as sessões legislativas;
- da sessão escolhida, mostra a Mesa Diretora, com o cargo de cada membro e o presidente no meio
  (PARL-LEG-040); os demais parlamentares da legislatura, em ordem de nome, separados em titulares,
  suplentes e inativos; e as comissões que têm composição no período da sessão, com os membros
  e o cargo de cada um;
- só na legislatura atual separa os inativos: quem tem mandato fora da data de hoje. Nas
  outras, todos saem como titular ou suplente;
- cada pessoa leva à página dela no portal; quem não tem página, e todos os inativos, levam à
  ficha no sistema legislativo. A comissão leva à tela da composição dela;
- a fotografia sai recortada, em miniatura gerada no servidor na primeira exibição; quem não
  tem fotografia sai com a imagem padrão de perfil;
- tem dois botões para a lista de parlamentares do sistema legislativo, e um de edição para
  quem pode alterar parlamentar.

Três comportamentos de hoje que esta parte não repete:

- o valor de `l` ou de `sl` que não é número derruba a tela, com erro do servidor; o número
  que não existe abre a tela sem legislatura escolhida, vazia;
- a tela percorre todas as legislaturas e sessões a cada requisição, mesmo mostrando uma só:
  são 615 consultas para a legislatura atual e 394 para a mais antiga, sem cache;
- o parlamentar que tem afastamento registrado, mas não em vigor, some da lista da legislatura
  atual. Hoje nenhum dos 10 está nesse caso.

O sistema legislativo tem a própria lista de parlamentares por legislatura, em `/parl`, com
filtro por legislatura e em forma de tabela: é outra tela, pública, que continua onde está.

## Escopo

- Apps que recebem o código: `sapl.parlamentares`, com um arquivo novo em `services/`, sem
  mudar o que já existe no app; e `cmj.v8`, com a view, o montador da tela e o template, em
  `_templates/v8/v8/parlamentares/`.
- Pontos de entrada planejados: a tela do v8, chamada pelo despachante do `cms` no endereço da
  seção de lista de parlamentares, com os parâmetros `l` e `sl`
  (`docs/specs/cms/parlamentares.md`, CMS-PLS-001). A tela não tem rota própria nesta parte.
- Legado tocado: `_frontend/v8/src/css/temas/oficial/elementos.css` (seletor de legislatura,
  cartão de pessoa e bloco de comissão), que pede rebuild do v8, deixado para o final. Os models
  de parlamentares e de comissões são só lidos.
- Depende da página do parlamentar só no link: sem a página no v8, o mesmo endereço é atendido
  pelo portal atual.
- Fica para depois: a fotografia recortada pela região escolhida no cadastro; as metatags; o
  compartilhamento; a migração da lista `/parl` do sistema legislativo para o v8.

## Regras

### Escolha da legislatura e da sessão

- PARL-LEG-001 [desejado] A composição de uma legislatura é montada por um serviço de
  `sapl.parlamentares`, que recebe a escolha já conferida e devolve os dados prontos: a tela, a
  view e o template não decidem quem é titular, suplente, inativo, da Mesa ou de comissão.
  Evidência: a criar.
- PARL-LEG-002 [desejado] Sem parâmetro, vale a legislatura atual e, dela, a sessão legislativa
  atual; sem sessão atual, a primeira da legislatura. Sem legislatura atual, vale a mais
  recente. Evidência: a criar.
- PARL-LEG-003 [desejado] O parâmetro `l` escolhe a legislatura pelo número do registro, e a
  sessão passa a ser a atual dela ou, sem atual, a primeira. O parâmetro `sl` escolhe a sessão
  legislativa, e a legislatura passa a ser a dela; com os dois, vale `sl`. Evidência: a criar.
- PARL-LEG-004 [desejado] O valor de `l` ou de `sl` que não é um inteiro positivo, ou que não é
  de registro existente, recebe a resposta de endereço inexistente do v8. Nenhum valor derruba
  a tela. Evidência: a criar.
- PARL-LEG-005 [desejado] A legislatura sem sessão legislativa mostra só os parlamentares dela,
  sem Mesa e sem comissões. Evidência: a criar.

### Tela

- PARL-LEG-010 [desejado] A tela tem o seletor das legislaturas, da mais recente para a mais
  antiga, com o número e os anos de cada uma, e a escolhida marcada; e as sessões legislativas
  da escolhida, na ordem do número, com a escolhida marcada. Cada item é um link com o
  parâmetro dele. Evidência: a criar.
- PARL-LEG-011 [desejado] A Mesa Diretora da sessão escolhida mostra cada membro com o cargo, na
  ordem e com o destaque de PARL-LEG-040. A sessão sem composição de Mesa sai sem o bloco.
  Evidência: a criar.
- PARL-LEG-012 [desejado] Os demais parlamentares com mandato na legislatura saem em ordem de
  nome parlamentar, em três grupos: titulares, suplentes e inativos. Quem está na Mesa não se
  repete nos grupos. O grupo vazio não aparece. Evidência: a criar.
- PARL-LEG-013 [desejado] Só a legislatura atual tem o grupo de inativos: é inativo quem não tem
  mandato em vigor na data de hoje ou tem afastamento em vigor nela. Nas outras legislaturas
  cada pessoa sai como titular ou suplente, pelo mandato dela. O afastamento que já terminou
  não tira ninguém da lista. Evidência: a criar.
- PARL-LEG-014 [desejado] As comissões que têm composição no período da sessão escolhida saem
  cada uma com o nome, que leva à tela da composição no sistema legislativo, e os membros, com
  o cargo de cada um. De cada comissão vale a composição mais recente do período.
  Evidência: a criar.
- PARL-LEG-015 [desejado] Cada pessoa aparece com a fotografia e o nome parlamentar. O nome leva
  à página dela no portal, quando a porta de páginas de parlamentar devolve o endereço; sem
  página, leva à ficha no sistema legislativo. A regra é a mesma para ativos e inativos.
  Evidência: a criar.
- PARL-LEG-016 [desejado] O endereço da página de cada parlamentar é pedido a uma porta do v8,
  uma vez para a lista inteira. Sem fonte registrada na porta, ninguém tem página, e todos
  levam à ficha. A tela e o serviço não importam o `cms`. Evidência: a criar.
- PARL-LEG-017 [desejado] A fotografia é o arquivo do cadastro, pelo endereço de mídia, com o
  enquadramento pelo CSS; sem fotografia, sai a imagem padrão de perfil do v8. A tela não gera
  miniatura. Evidência: a criar.
- PARL-LEG-018 [desejado] O título, a descrição, o endereço e a trilha da tela são os que quem
  a chama informa: a tela não tem endereço fixo nem trilha própria. Evidência: a criar.
- PARL-LEG-019 [desejado] A tela é HTML do Django, sem Vue: trocar de legislatura ou de sessão
  é seguir um link. Evidência: a criar.

### Portal atual

- PARL-LEG-040 [implementado] Em `/parlamentar`, quem ocupa na sessão escolhida um cargo com a
  marca de presidente (`CargoMesa.presidente`) fica no meio da Mesa Diretora e em destaque,
  qualquer que seja o nome do cargo. Os demais membros se dividem entre os dois lados, na ordem do
  cadastro dos cargos. A sessão com duas Mesas no mesmo período deixa os dois presidentes no meio,
  e a Mesa sem presidente não destaca ninguém. Pedido do responsável em 2026-12-12: a ordem pelo
  nome do cargo punha o secretário no meio, e o destaque era da posição. Evidência:
  `cmj/sigad/views.py::PathParlamentarView.get_context_data`,
  `cmj/sigad/views.py::PathParlamentarView._presidente_ao_centro`,
  `_templates/v2018/path/path_parlamentares.html:72`,
  `_frontend/v2018/src/__globals/2018/scss/apps/__app_parlamentares.scss:111`.

## Requisitos de segurança

Modelagem feita em 2026-11-30 sobre a tela e os dois parâmetros, pelos sete itens da varredura
de `docs/specs/README.md`.

- PARL-LEG-030 [desejado] A tela é pública, como hoje, e só mostra o que é público no cadastro:
  quem a chama já conferiu a leitura do endereço. O link para a página de um parlamentar só sai
  quando a porta diz que o usuário a lê. Item da varredura: 1. Evidência: a criar.
- PARL-LEG-031 [desejado] Do parlamentar saem só o nome parlamentar, a fotografia, o cargo na
  Mesa ou na comissão e se o mandato é de titular. Documentos pessoais, endereço, telefone,
  e-mail, data de nascimento e o que mais o cadastro guarda não são lidos pelo serviço nem
  aparecem, nem em atributo. Item da varredura: 2. Evidência: a criar.
- PARL-LEG-032 [desejado] Da requisição só são lidos `l` e `sl`, convertidos para inteiro
  positivo, com tamanho limitado, antes de qualquer consulta. O valor nunca entra em texto de
  consulta nem em endereço montado: os links da tela levam o número do registro lido do banco.
  Item da varredura: 3. Evidência: a criar.
- PARL-LEG-033 [desejado] Nomes, cargos e títulos saem com escape. Os links para o sistema
  legislativo são montados pelo nome da rota, com o número do registro, nunca com texto do
  cadastro. Item da varredura: 4. Evidência: a criar.
- PARL-LEG-034 [desejado] A tela não tem ação de escrita nem botão de edição: quem mantém o
  cadastro usa as telas do sistema legislativo. Item da varredura: 5. Evidência: a criar.
- PARL-LEG-035 [desejado] A tela não carrega script nem biblioteca de outro site e não chama
  outro serviço. Item da varredura: 6. Evidência: a criar.
- PARL-LEG-036 [desejado] O serviço e a tela fazem um número fixo de consultas, qualquer que
  seja o número de legislaturas, de sessões, de parlamentares e de comissões, e só leem os
  mandatos, a Mesa e as comissões da legislatura e da sessão escolhidas. Nenhuma requisição
  abre arquivo nem gera miniatura. Item da varredura: 7. Evidência: a criar.

## Desenho

| Peça | Onde | Padrão | Papel |
| --- | --- | --- | --- |
| `EscolhaDeLegislatura` | `sapl/parlamentares/services/` | Value Object | Os parâmetros `l` e `sl` já conferidos; valor inválido vira exceção própria |
| `LegislaturasDaCasa` | `sapl/parlamentares/services/` | Repository | As legislaturas e as sessões, e a escolhida de um pedido |
| `ParlamentaresDaLegislatura` | `sapl/parlamentares/services/` | Query Object | Os mandatos da legislatura, com a Mesa da sessão e os afastamentos em vigor |
| `SituacaoDoMandato` | `sapl/parlamentares/services/` | Specification | Titular, suplente ou inativo, pela data e pelo afastamento |
| `ComissoesDaSessao` | `sapl/parlamentares/services/` | Query Object | As comissões com composição no período da sessão, com os membros |
| `PessoaDaLegislatura`, `ComissaoDaSessao`, `ComposicaoDaLegislatura` | `sapl/parlamentares/services/` | Value Object | O que o serviço devolve, sem link de página |
| `ComposicaoDaLegislaturaService` | `sapl/parlamentares/services/` | Facade | Recebe a escolha e devolve a composição, com consultas fixas |
| `PortaDePaginasDeParlamentar` | `cmj/v8/services/` | Porta, com fonte nula por padrão | Por parlamentar, o endereço da página dele que o usuário lê; uma chamada para a lista |
| `MontadorDaListaDeParlamentares` | `cmj/v8/services/` | Builder | Junta a composição com os links da porta e os da ficha |
| `ListaDeParlamentaresView` | `cmj/v8/views` | | Lê `l` e `sl`, chama o montador e responde, com o título, a descrição e a trilha recebidos |

O serviço fica num arquivo novo do app de parlamentares e não importa o v8 nem o `cms`. A tela
do v8 importa o serviço e a porta. Quem liga a tela a um endereço é o `cms`
(`docs/specs/cms/parlamentares.md`).

## Diferenças esperadas na conferência

- O valor inválido de `l` ou de `sl` derruba a tela no portal atual e responde como endereço
  inexistente no v8; o número que não existe abre a tela vazia no portal atual e responde como
  inexistente no v8 (PARL-LEG-004).
- A fotografia sai sem o recorte escolhido no cadastro (PARL-LEG-017).
- Os botões para a lista do sistema legislativo e o de edição não aparecem (PARL-LEG-034 e D4).
- O parlamentar com afastamento já terminado, que o portal atual tira da lista da legislatura
  atual, aparece no v8 (PARL-LEG-013). Hoje não há caso.

## Riscos de segurança

Nenhum: a parte só lê o cadastro do sistema legislativo (2026-11-30).

## Dúvidas

- D1. O que a tela mostra (PARL-LEG-010 a 014). Opções: (a) tudo o que mostra hoje: seletor de
  legislatura e de sessão, Mesa, titulares, suplentes, inativos e comissões; (b) só o seletor
  de legislatura e os parlamentares, com a Mesa, e as comissões ficam na tela delas no sistema
  legislativo; (c) só a legislatura atual, sem seletor. Recomendação: (a).
- D2. Valor de `l` ou de `sl` que não existe (PARL-LEG-004). Hoje o número que não existe abre a
  tela vazia. Opções: (a) resposta de endereço inexistente, como a página fora do intervalo das
  listas; (b) cai na legislatura atual, sem aviso. Recomendação: (a). Atenção: resposta que não
  é de sucesso conta para o bloqueio de endereço no proxy da frente, como já vale para as
  listas paginadas.
- D3. Inativos e afastados (PARL-LEG-013). Hoje o afastamento que já terminou tira a pessoa da
  lista, e o que está em vigor a deixa entre os titulares, o que parece invertido. Opções: (a)
  a regra escrita aqui: inativo é quem não tem mandato em vigor ou tem afastamento em vigor, e
  ninguém some; (b) reproduzir o comportamento de hoje; (c) sem grupo de inativos: só titulares
  e suplentes, pelo mandato. Recomendação: (a).
- D4. Botões para o sistema legislativo (PARL-LEG-034). Hoje há dois botões para a lista de
  parlamentares do sistema legislativo e um de edição para quem pode alterar. Opções: (a) a
  tela não tem nenhum dos três; quem edita chega pelo menu da Administração; (b) um link "ver
  em tabela" para a lista do sistema legislativo, para todos; (c) os três, como hoje.
  Recomendação: (a).
- D5. Link de quem é inativo (PARL-LEG-015). Hoje o inativo leva sempre à ficha do sistema
  legislativo, mesmo tendo página no portal. Opções: (a) a mesma regra para todos: a página do
  portal, quando existe e o usuário a lê, e a ficha, quando não; (b) como hoje.
  Recomendação: (a).
- D6. Ordem das legislaturas no seletor (PARL-LEG-010). Hoje saem na ordem do cadastro, em
  quadrinhos só com o número. Opções: (a) da mais recente para a mais antiga, com o número e os
  anos; (b) como hoje. Recomendação: (a).
- D7. Aparência (PARL-LEG-010 a 015). Opções: (a) elementos do tema oficial do v8, sem a moldura
  de subsite: a moldura é da página de cada parlamentar, e a lista é uma tela de seção comum;
  (b) a lista também dentro de uma moldura, com faixa própria. Recomendação: (a).
- D8. Cache. A tela de hoje não tem cache e custa centenas de consultas. Com consultas fixas, o
  custo cai para poucas. Opções: (a) sem cache nesta parte; (b) cache da tela por legislatura e
  sessão, apagado quando o cadastro muda, o que pede sinal nos apps do sistema legislativo.
  Recomendação: (a).

- D9. Onde fica a conferência entre os dois portais. Opções: (a) uma camada do
  `cms_conferir`, que já pede os mesmos endereços com e sem a troca de portal e compara as
  pessoas de cada grupo; (b) só os testes do serviço e da tela, sem camada de conferência.
  Recomendação: (a).

## Fora do escopo

- A página de cada parlamentar.
- A lista `/parl` e a ficha de parlamentares do sistema legislativo, e a edição do cadastro.
  Quando a lista `/parl` for migrada para o v8, as duas telas viram uma só, e `/parlamentar`
  pode passar a ser um redirecionamento.
- A fotografia recortada e a entrega de mídia pelo `cms`.
- A tela da composição de comissão e a da Mesa Diretora no sistema legislativo.
- Qualquer mudança nos models de parlamentares e de comissões.
