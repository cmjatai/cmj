# Transferegov: roteiro de construção

Status: acordado e implementado: TGV-ROT-001 a 015 são decisões do responsável (2026-12-03); TGV-ROT-020 a 026, regras de todas as partes, implementadas e confirmadas pelo responsável em 2026-12-03
Última verificação: 2026-12-04 (branch `transferegov`, sobre o commit `1ec98b5a8`)
Código principal: `cmj/transferegov/`
Testes: `cmj/transferegov/tests/`
Quando ler: Antes de criar ou mexer em `cmj/transferegov`, para saber as decisões do app, o que foi
feito e o que está sob decisão.

Este é o plano de construção do `transferegov` e o registro de onde ele está. O app é construído
em partes, cada uma com mini-spec própria antes do código. A primeira parte só coleta; as telas
vêm depois, no v8, que hoje só é visto com o cookie da troca de portal.

**Ao terminar uma parte, atualize a coluna Estado dela e a linha Última verificação.**

## Fonte

API de dados abertos do Transferegov, em `https://api-publica.transferegov.gestao.gov.br/<módulo>/`.
Cada módulo publica o próprio OpenAPI em `/<módulo>/openapi.json`, não pede autenticação e
informa a data da última carga em `/<módulo>/data-atualizacao`. Sondagem de 2026-12-03:

| Módulo | Caminho | O que é | Endpoints |
| --- | --- | --- | --- |
| Discricionárias e legais | `discricionarias` | Propostas e convênios por programa, inclusive os de emenda parlamentar | 17 |
| Especiais | `especiais` | Transferências especiais (emendas que vão direto ao ente, ADPF 854) | 24 |
| Parcerias | `parcerias` | Propostas e parcerias da gestão de parcerias | 20 |
| Fundo a fundo | `fundoafundo` | Planos de ação de repasse entre fundos | 21 |
| TED | `ted` | Termos de execução descentralizada entre órgãos federais | 18 |

Dois comportamentos da API moldam todo o desenho: filtro de nome desconhecido é ignorado sem erro
(a consulta devolve a base nacional), e cada módulo tem nomes, chaves e filtros próprios. As
regras de coleta que tratam disso estão em `coleta.md`.

## Escopo

- App que recebe o código: `cmj.transferegov`, com rótulo `transferegov`.
- Legado tocado ao longo do roteiro, cada toque na parte que o faz: `cmj/settings/apps.py` e um
  arquivo de settings do app, agregado em `cmj/settings/project.py`; `cmj/celery.py` (agenda);
  `conftest.py` e `pyproject.toml` (teste de contrato); `docs/backend/convencoes.md` e o
  `CLAUDE.md` (fila e lista de specs); nas partes de tela, as rotas do v8, o registro de ilhas e,
  na dos painéis, o componente de gráficos do design system (`docs/specs/v8/componentes.md`).

## Decisões do responsável

Tomadas em 2026-12-03, ao aprovar o levantamento de cenário que precedeu esta spec.

- TGV-ROT-001 [acordado] O propósito é o acompanhamento e a transparência das transferências
  federais para Jataí. As funções de gestão interna da captação (responsável, prazo interno,
  anexos, parecer interno) ficam fora, até haver usuário delas no portal. Evidência: a criar.
- TGV-ROT-002 [retirada] Substituída por TGV-ROT-011.
- TGV-ROT-003 [acordado] Os cinco módulos entram desde a primeira parte, no nível do registro
  principal de cada um. Os detalhes (instrumento, metas, etapas, emendas, justificativas, execução
  financeira) vêm depois, começando pelas discricionárias. Evidência: a criar.
- TGV-ROT-004 [acordado] O portal mantém uma réplica local atualizada por task periódica. As telas,
  a API do portal e o Gantt leem só essa réplica, nunca a API do Transferegov na hora do acesso.
  Evidência: a criar.
- TGV-ROT-005 [acordado] O histórico conta desde a primeira carga: o que vem da fonte nunca é
  sobrescrito sem guardar a versão anterior, e o que some da fonte é marcado como ausente, nunca
  apagado. Evidência: a criar.
- TGV-ROT-006 [acordado] O registro unificado dos cinco módulos é um model materializado, montado a
  partir das capturas, e é dele que telas, API e Gantt leem. Evidência: a criar.
- TGV-ROT-007 [retirada] Substituída por TGV-ROT-015.
- TGV-ROT-008 [acordado] Os gráficos usam o ECharts, atrás de um componente base do design system
  do v8, que é a biblioteca única de gráficos do v8. O Gantt não usa biblioteca. Evidência: a criar.
- TGV-ROT-009 [acordado] Os testes não falam com a API real: usam respostas gravadas. A exceção ao
  vigia de rede é estreita: um teste de contrato contra a API real, que só roda quando pedido
  explicitamente, só alcança o host da API e fica fora da suíte padrão e do CI. Evidência: a criar.
- TGV-ROT-010 [acordado] As leituras interpretativas do painel que inspirou o app (diagnóstico por
  palavra-chave, PDCA, carta de controle, hoshin) ficam para depois, validadas com o especialista
  na regra de negócio. Evidência: a criar.
- TGV-ROT-011 [acordado] A abrangência é configurável: um registro no banco dos municípios
  monitorados, cada um ligado ao cadastro de municípios do portal (`core.Municipio`, cujo `id` é o
  código IBGE). Entra todo recebedor com sede no município: Prefeitura, fundos municipais,
  entidades locais e órgãos federais. A abrangência inicial é Jataí (5211909); em desenvolvimento,
  também Rio Verde (5218805) e Mineiros (5213103). Evidência: a criar.
- TGV-ROT-012 [acordado] O destino é todo o Transferegov. A coleta é genérica, guiada por um
  catálogo de fontes, e cada lote de fontes entra numa parte curta que só acrescenta ao catálogo.
  Ampliar a abrangência a uma UF ou ao país é subir os tetos e, nas fontes em que consultar
  município a município não compensa, trocar a estratégia de alcance por uma varredura nacional,
  numa parte própria. Evidência: a criar.
- TGV-ROT-013 [acordado] As telas filtram por UF, município e outras segmentações: módulo, tipo de
  recebedor, órgão, programa, modalidade, situação, parlamentar e ano. O registro unificado as
  carrega como campos indexados. Evidência: a criar.
- TGV-ROT-014 [acordado] Há um ponto de controle do volume baixado: nada é baixado sem um plano
  dentro dos tetos das settings (municípios, registros por consulta e chamadas por execução).
  Evidência: a criar.
- TGV-ROT-015 [acordado] As telas são do v8, com os tokens do design system; um tema escuro
  próprio, se vier, entra como tema nomeado. As telas de exploração dos dados (lista, linha do
  tempo, dossiê e, depois, os painéis) formam uma aplicação Vue:
  - a primeira tela sai renderizada pelo Django, legível sem JavaScript;
  - os dados seguintes vêm de endpoints JSON próprios do v8, e não da API gerada;
  - a regra de negócio fica no servidor, e o Vue só desenha.

  A decisão é do responsável (2026-12-03) e vale só para o transferegov: o resto da parte
  anônima do portal segue o mínimo de Vue (`docs/frontend/v8.md`). Evidência: a criar.

## Regras para todas as partes

- TGV-ROT-026 [implementado] O código do app fica em classes com padrão de projeto declarado,
  colaboradores injetados no construtor e um `from_settings()` para a configuração padrão, sem
  funções soltas. Um teste de arquitetura reprova função no nível do módulo fora das tasks do
  Celery, dos testes e das migrations. Evidência: `cmj/transferegov/tests/test_arquitetura.py::test_nenhuma_funcao_no_nivel_do_modulo_fora_das_tasks`, `cmj/transferegov/services/s_coleta.py::ServicoDeColeta.from_settings`.

- TGV-ROT-020 [implementado] A regra de negócio fica nos serviços do app
  (`cmj/transferegov/services/s_*.py`) e no serviço de cada model, pelo contrato de
  `docs/specs/servico/contrato.md`. Task, command, views e ilhas só chamam o serviço.
  Evidência: `cmj/transferegov/tasks/t_coleta.py::ExecucaoPelaTask`, `cmj/transferegov/management/commands/transferegov_coletar.py:15`, `cmj/transferegov/views/v_telas.py::AcessoDoTransferegov.servico`.
- TGV-ROT-021 [implementado] Nenhum model do app aceita gravação por usuário: o serviço de cada um
  recusa criar, alterar e excluir, e só a coleta grava. Nenhum model nasce público na API gerada; a
  publicação de cada um é decidida na parte que precisar dela. Evidência:
  `cmj/transferegov/services/s_registros.py::ServicoDeRegistroDoTransferegov`.
- TGV-ROT-022 [implementado] Texto que vem da fonte (objeto, justificativa, parecer) é texto puro: nunca
  é marcado como HTML seguro, e o template o escapa. Evidência: `_templates/v8/v8/partials/transferegov/dossie.html:10`.
- TGV-ROT-023 [implementado] Dado pessoal ou de contato que vem da fonte não sai em tela, API, índice de
  busca, log nem registro de execução. O que cada parte guarda está na mini-spec dela.
  Evidência: `cmj/transferegov/coleta/catalogo.py::CatalogoDeFontes`.
- TGV-ROT-024 [implementado] As telas mostram a fonte e a data da última carga de cada módulo, e
  distinguem o dado da fonte do que o portal calcula (situação normalizada, alerta de prazo, data
  projetada). Evidência: `cmj/transferegov/services/s_telas.py::FrescorDaFonte`,
  `cmj/transferegov/services/s_telas.py::CamposDoDossie`.
- TGV-ROT-025 [implementado] A abertura das telas ao público segue a do v8: decisão do responsável,
  caso a caso, sem condição automática. Evidência:
  `cmj/transferegov/views/v_telas.py::AcessoDoTransferegov`.

## Partes

| Parte | Spec | O que entrega | Estado |
| --- | --- | --- | --- |
| 1 | `coleta.md` (`TGV-COL`) | O app sem tela; mecanismo genérico de coleta (catálogo, abrangência, plano e tetos); réplica versionada das fontes principais dos cinco módulos; execução periódica; command | Implementada em 2026-12-03; carga de desenvolvimento feita com Jataí, Rio Verde e Mineiros; falta o deploy |
| 2 | `registro-unificado.md` (`TGV-UNI`) | Registro unificado dos cinco módulos, com as segmentações; situação normalizada, histórico por campo e eventos da linha do tempo | Implementada em 2026-12-03, com a carga de desenvolvimento refeita (1.158 transferências); falta o deploy |
| 3 | `telas.md` (`TGV-TEL`) | Telas no v8: lista com filtros, dossiê do registro, Gantt de portfólio com paridade com o painel de origem, estado das coletas | Implementada em 2026-12-03 (explorador em Vue no design system oficial); falta o rebuild do v8 e o deploy |
| 4 | `instrumento.md` (`TGV-INS`, lote 1), `metas.md` (`TGV-MET`, lote 2), `emendas.md` (`TGV-EME`, lote 3), `justificativas.md` (`TGV-JUS`, lote 4), `programas.md` (`TGV-PRO`, lote 5), `execucao-financeira.md` (`TGV-FIN`, lote 6) | Lotes de fontes de detalhe, uma parte curta por lote: instrumento; metas e etapas; emendas e apoiadores; justificativas; programas; execução financeira. Com eles, o Gantt de segundo nível e os alertas de prestação de contas | Lote 1 (instrumento) implementado em 2026-12-03, com a carga de desenvolvimento feita (240 instrumentos); falta o rebuild do v8 e o deploy. Lote 2 (metas e etapas) implementado em 2026-12-03, com a carga de desenvolvimento feita; falta o rebuild do v8 e o deploy. Lote 3 (emendas e apoiadores) implementado em 2026-12-04, com a carga de desenvolvimento feita; falta o rebuild do v8 e o deploy. Lote 4 (justificativas e pareceres) implementado em 2026-12-04, com a carga de desenvolvimento feita; falta o rebuild do v8 e o deploy. Lote 5 (programas) implementado em 2026-12-04, por delegação, com a carga de desenvolvimento feita; falta o deploy. Lote 6 (execução financeira) implementado em 2026-12-04, por delegação, com a carga de desenvolvimento feita; falta o rebuild do v8 e o deploy. A parte 4 está completa |
| 5 | `paineis.md` (`TGV-PAI`) | Painéis: indicadores, evolução, Pareto, emendas por parlamentar, execução financeira; componente de gráficos do design system, se ainda não existir | Implementada em 2026-12-04, por delegação, com o componente `Grafico` (ECharts) no design system do v8; falta o rebuild do v8 e o deploy |
| 6 | `programas-abertos.md` (`TGV-PAB`, programas abertos), `sala-de-situacao.md` (`TGV-SAL`, sala de situação); os demais a escrever | Expansões, cada uma por decisão do responsável: varredura nacional das fontes, programas abertos, avisos de mudança, busca e chat, página pública de transparência, cruzamento com a execução municipal | Programas abertos implementados em 2026-12-04, com a página própria no v8; sala de situação acordada e implementada em 2026-12-04, em três lotes; falta o deploy; os demais itens sob decisão |

## Ciclo de cada parte

1. Mini-spec da parte nesta pasta, com prefixo próprio, regras `[desejado]` e os requisitos de
   segurança dos pontos de entrada dela (skill `spec-nova`).
2. Dúvidas decididas pelo responsável, regras `[acordado]`.
3. Testes e código, com a regra no serviço; `python manage.py specs_check` sem achado.
4. Coluna Estado e linha Última verificação atualizadas aqui.

## Riscos de segurança

Nenhum risco encontrado nos itens 1 a 7 (2026-12-03): o roteiro não tem código, e os riscos de
cada parte são tratados na mini-spec dela.

## Dúvidas

Nenhuma aberta: as decisões de escopo estão em TGV-ROT-001 a 015 e 026.

## Fora do escopo

- Gestão interna da captação (TGV-ROT-001).
- Outros municípios e comparação regional.
- Outras APIs, como o Portal da Transparência e o IBGE/SIDRA: cada uma pede decisão e exceção de
  rede próprias.
