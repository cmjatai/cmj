# CMS: fundação do app

Status: implementado
Última verificação: 2026-11-29 (commit `1239ebe86`)
Código principal: `cmj/cms/`, `cmj/settings/cms.py`
Testes: `cmj/cms/tests/test_fundacao.py`
Quando ler: Antes de mexer na política de HTML, no estado de somente leitura, na base dos serviços
ou nos testes de arquitetura do `cms`.

Esta é a mini-spec da parte C1 do `roteiro.md`. Ela cria o app `cms` sem nenhuma tela e sem
nenhum registro, e põe no lugar as quatro peças de que todas as outras partes dependem: a
política de HTML, o estado de somente leitura, a base dos serviços e os testes de arquitetura
que vigiam os limites do app. Nada muda em tela nenhuma do portal.

As três dúvidas foram decididas pelo responsável em 2026-11-29, e todas as regras estão
implementadas, com teste.

## Escopo

- App que recebe o código: `cmj.cms`, com rótulo `cms`, registrado em `CMJ_APPS` depois do
  `cmj.v8`, de que ele depende.
- Pontos de entrada planejados: nenhum. A parte não tem rota, task nem command. A única coisa
  que um template pode chamar é a tag de HTML de conteúdo.
- Legado tocado: `cmj/settings/apps.py` (registro do app) e `cmj/settings/project.py`, que soma
  o módulo novo de settings do `cms`.
- Fica para as partes seguintes: os models e as migrations (C3), o despachante (C2), o migrador
  (C3 e C4), a API e os grupos (C5).

## Regras

### App

- CMS-FUN-001 [implementado] O app `cmj.cms` existe, com rótulo `cms`, e está em `CMJ_APPS`. Nesta
  parte ele não tem models, migrations nem rotas.
  Evidência: `cmj/cms/apps.py::AppConfig`, `cmj/settings/apps.py::CMJ_APPS`.
- CMS-FUN-002 [implementado] O código do app fica em pacotes por papel: serviços, tags de template e
  testes. O migrador e a conferência terão cada um o seu pacote, criados nas partes deles.
  Evidência: `cmj/cms/services/s_base.py::ServicoDoCms`,
  `cmj/cms/templatetags/cms_tags.py::register`.

### Política de HTML

- CMS-FUN-010 [implementado] O `cms` tem uma política de HTML só, usada pelos serviços, pelo migrador
  e pela exibição. Ela parte da política de texto rico do projeto e é mais estreita: do estilo
  embutido fica só o alinhamento do texto, e o atributo de classe não é aceito.
  Evidência: `cmj/cms/services/s_html.py::PoliticaDeHtml`,
  `cmj/cms/services/s_html.py::PoliticaDeHtml.from_settings`.
- CMS-FUN-011 [implementado] A política não aceita `script`, `style`, `iframe`, manipulador de evento
  nem endereço de esquema diferente de `http`, `https`, `mailto` e `tel`.
  Evidência: `cmj/cms/services/s_html.py::PoliticaDeHtml.html`.
- CMS-FUN-012 [implementado] A política é idempotente: aplicada duas vezes dá o mesmo resultado da
  primeira.
  Evidência: `cmj/cms/services/s_html.py::PoliticaDeHtml.html`.
- CMS-FUN-013 [implementado] A política tem um segundo modo, de texto puro, que tira toda a marcação.
  É o dos títulos e dos rótulos.
  Evidência: `cmj/cms/services/s_html.py::PoliticaDeHtml.texto`.
- CMS-FUN-014 [implementado] O HTML de conteúdo chega ao template por uma tag só, que aplica a
  política de novo antes de marcar o valor como seguro.
  Evidência: `cmj/cms/templatetags/cms_tags.py::cms_html`,
  `cmj/cms/services/s_html.py::PoliticaDeHtml.seguro`.
- CMS-FUN-015 [implementado] A política é o único lugar do `cms` que marca um texto como HTML seguro.
  Evidência: `cmj/cms/services/s_html.py::PoliticaDeHtml.seguro`.

### Estado de somente leitura

- CMS-FUN-020 [implementado] O estado de somente leitura do `cms` vem da configuração
  `CMS_SOMENTE_LEITURA`, lida do ambiente num módulo de settings do `cms`. Sem a variável, o
  valor é verdadeiro.
  Evidência: `cmj/settings/cms.py::CMS_SOMENTE_LEITURA`, `cmj/settings/project.py:10`.
- CMS-FUN-021 [implementado] Uma peça só lê essa configuração e responde se o `cms` aceita gravação.
  Os serviços a recebem no construtor e não leem settings.
  Evidência: `cmj/cms/services/s_virada.py::EstadoDaVirada.from_settings`,
  `cmj/cms/services/s_base.py::ServicoDoCms.__init__`.

### Base dos serviços

- CMS-FUN-030 [implementado] A base dos serviços do `cms` herda da camada de serviço do projeto e
  aplica o estado de somente leitura antes da regra de cada model: com ele ligado, o `pode`
  recusa criação, alteração e exclusão a qualquer usuário, e o `validar` recusa a gravação
  (`servicos.md`, CMS-SRV-002).
  Evidência: `cmj/cms/services/s_base.py::ServicoDoCms.pode`,
  `cmj/cms/services/s_base.py::ServicoDoCms.validar`.
- CMS-FUN-031 [implementado] O serviço pode declarar que o registro dele é próprio do `cms`, e então
  o estado de somente leitura não o alcança. É o caso da trilha de rota (`trilhas.md`,
  CMS-TRI-004).
  Evidência: `cmj/cms/services/s_base.py::ServicoDoCms`,
  `cmj/cms/services/s_base.py::ServicoDoCms.gravacao_fechada`.
- CMS-FUN-032 [implementado] Com o estado desligado, a base não recusa nada por conta própria: vale a
  regra de cada serviço.
  Evidência: `cmj/cms/services/s_base.py::ServicoDoCms.pode_no_model`.

### Testes de arquitetura

- CMS-FUN-040 [implementado] Um teste reprova qualquer módulo do `cms` que importe o sigad fora dos
  pacotes do migrador e da conferência (`roteiro.md`, CMS-ROT-012).
  Evidência: `cmj/cms/tests/test_fundacao.py::test_so_o_migrador_e_a_conferencia_importam_o_sigad`,
  `cmj/cms/tests/varredura.py::VarreduraDoCodigo`.
- CMS-FUN-041 [implementado] Um teste reprova qualquer módulo do app do v8 que importe o `cms`, fora
  do módulo que monta as rotas da troca de portal (`roteiro.md`, CMS-ROT-011).
  Evidência: `cmj/cms/tests/test_fundacao.py::test_app_do_v8_nao_importa_o_cms`.
- CMS-FUN-042 [implementado] Um teste reprova, fora dos serviços, do migrador e da conferência,
  qualquer módulo do `cms` que consulte ou grave um model direto (`servicos.md`, CMS-SRV-102).
  Evidência: `cmj/cms/tests/test_fundacao.py::test_fora_dos_servicos_ninguem_consulta_model_direto`.
- CMS-FUN-043 [implementado] Um teste reprova qualquer uso de marcação de texto como seguro no `cms`
  fora da política de HTML, e qualquer serviço do `cms` que receba a requisição.
  Evidência:
  `cmj/cms/tests/test_fundacao.py::test_marca_de_seguro_so_na_politica_e_servico_sem_requisicao`.
- CMS-FUN-044 [implementado] Um teste confere que todo campo de texto de model do `cms` está
  declarado, na política, como HTML ou como texto puro, e que todo campo declarado como HTML
  está também registrado como texto rico no saneamento global do projeto. Sem models, o teste
  passa vazio; cada parte que cria um model o satisfaz.
  Evidência: `cmj/cms/services/s_html.py::RegistroDeCamposDeTexto.pendencias`,
  `cmj/cms/tests/test_fundacao.py::test_todo_campo_de_texto_do_cms_esta_declarado_e_registrado`.

## Requisitos de segurança

Modelagem feita em 2026-11-29. A parte não tem ponto de entrada próprio; os itens da varredura
de `docs/specs/README.md` foram aplicados à tag de HTML e às peças que as outras partes usam.

- CMS-FUN-050 [implementado] Texto com `script`, manipulador de evento, endereço `javascript:` ou
  `data:`, `iframe`, `style` ou comentário sai da política sem nenhum deles, nos dois modos.
  Item da varredura: 4.
  Evidência: `cmj/cms/services/s_html.py::PoliticaDeHtml.html`.
- CMS-FUN-051 [implementado] A tag de HTML não confia no que está gravado: o valor que chegou ao
  banco por fora do serviço é saneado na exibição. Item da varredura: 4.
  Evidência: `cmj/cms/services/s_html.py::PoliticaDeHtml.seguro`.
- CMS-FUN-052 [implementado] O padrão da configuração é o seguro: sem a variável de ambiente, ou com
  valor que não se lê como falso, o `cms` não aceita gravação pelas telas nem pela API.
  Item da varredura: 6.
  Evidência: `cmj/settings/cms.py::CMS_SOMENTE_LEITURA`.
- CMS-FUN-053 [implementado] Do estilo embutido nenhuma propriedade além do alinhamento sobrevive, de
  modo que conteúdo gravado não muda posição, tamanho, cor nem visibilidade de nada na página.
  Item da varredura: 4.
  Evidência: `cmj/cms/services/s_html.py::PoliticaDeHtml.html`.

Itens 1, 2, 3, 5 e 7: a parte não tem rota, não serializa dado, não toca arquivo, não usa cache
nem dispara tarefa.

## Desenho

| Peça | Onde | Padrão | Papel |
| --- | --- | --- | --- |
| `PoliticaDeHtml` | serviços | Facade sobre o saneamento do projeto, com `from_settings()` | Os dois modos, HTML e texto puro, e o único ponto que marca como seguro |
| `RegistroDeCamposDeTexto` | serviços | Registry | Diz, por model e campo, se o campo é HTML ou texto puro (CMS-FUN-044) |
| `EstadoDaVirada` | serviços | Value Object, com `from_settings()` | Se o `cms` aceita gravação (CMS-FUN-020 e 021) |
| `ServicoDoCms` | serviços | Template Method sobre a camada de serviço do projeto | Aplica o estado da virada antes da regra do model (CMS-FUN-030 a 032) |
| Tag `cms_html` | tags de template | Adaptador | Leva o valor à política e devolve o HTML seguro (CMS-FUN-014) |
| `VarreduraDoCodigo` | testes | Visitor sobre a árvore sintática | Acha imports e chamadas proibidos (CMS-FUN-040 a 043) |

Cada peça recebe as colaboradoras no construtor.

## Riscos de segurança

Nenhum: a parte não alcança código existente além do registro do app (2026-11-29).

## Dúvidas

- D1. Alcance da política estreita (CMS-FUN-010). A D4 de `migrador.md` decidiu que o migrador
  mantém só o alinhamento do estilo e descarta as classes. Opções: (a) essa é a política do
  `cms` inteiro: vale também para o que a redação escrever no editor novo; (b) a política do
  `cms` é a de texto rico do projeto, que aceita estilo e classe, e só o migrador estreita.
  Recomendação: (a): o que entra pelo editor fica com a mesma aparência do que veio do sigad, e
  nenhum conteúdo mexe no visual do portal. Decisão (2026-11-29): (a).
- D2. Saneamento na exibição (CMS-FUN-014 e 051). Opções: (a) a tag aplica a política a cada
  exibição, como o filtro de texto rico que o portal já tem; (b) a tag confia no que foi saneado
  na gravação. Recomendação: (a): cobre o registro gravado por fora do serviço, e o custo é
  pequeno. Decisão (2026-11-29): (a).
- D3. Convivência com o saneamento global (CMS-FUN-044). O sinal do projeto tira a marcação de
  todo campo de texto que não esteja registrado como texto rico. Opções: (a) cada parte registra
  os campos de HTML dos models dela no saneamento global, e o teste da C1 cobra isso; (b) o
  sinal global passa a ignorar o app `cms`, que se saneia sozinho. A (b) mexe no sinal que
  protege todos os apps. Recomendação: (a). Decisão (2026-11-29): (a).

## Fora do escopo

- Models, migrations, rotas, telas, migrador, API e grupos: as partes seguintes do `roteiro.md`.
- A conversão do estilo antigo das páginas: `migrador.md`.
- O editor de texto do `cms`: a parte do editor.
