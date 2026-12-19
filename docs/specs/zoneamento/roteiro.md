# Zoneamento: roteiro de construção

Status: acordado: ZON-ROT-001 a 011 são decisões do responsável (2026-12-12), com as 002 a 005, 008, 010 e 011 implementadas; ZON-ROT-020 a 025, regras de todas as partes, implementadas na parte 1
Última verificação: 2026-12-12 (branch `zoneamento-conferencia`, sobre o commit `49414695e`)
Código principal: `cmj/zoneamento/`
Testes: `cmj/zoneamento/tests/`, `_frontend/v8/tests/componentes/mapa.spec.js`
Quando ler: Antes de criar ou mexer em `cmj/zoneamento`, para saber as decisões do app e a próxima
parte.

Este é o plano de construção do `zoneamento` e o registro de onde ele está. Cada parte tem mini-spec
própria antes do código.

**Ao terminar uma parte, atualize a coluna Estado dela e a linha Última verificação.**

## Fontes

| Fonte | O que dá | Uso |
| --- | --- | --- |
| Compilação da Lei 3.068/2010 (Art. 5º, §§ 1º a 32) e da Lei 4.149/2019 | O texto vigente de cada zona | É o que vale |
| Desenho em CAD da Prefeitura, com o zoneamento de 2016 a 2018 | 64 polígonos fechados, com o tipo pela legenda; quadras, lotes e nomes de rua, em UTM | Base do desenho |
| Mapa de zoneamento da Prefeitura em PDF (2023) | Camada vetorial, sem coordenadas | Segunda opinião e as zonas que a base não tem |
| Mapa urbano da Prefeitura em PDF (2026) | Quadras e lotes mais novos | Loteamentos posteriores à base |
| OpenStreetMap | Ruas e córregos com nome | Conferência dos nomes e das posições, e o mapa de fundo |

## Escopo

- App que recebe o código: `cmj.zoneamento`, com rótulo `zoneamento`.
- Legado tocado ao longo do roteiro, cada toque na parte que o faz: `cmj/settings/apps.py`,
  `cmj/globalrules/map_rules.py` e `requirements/requirements.txt` (parte 1); rotas, ilhas, menu da
  Administração, design system e build do v8 (partes 2 e 3); imagem base (parte 3).
- Legado só lido: `sapl/compilacao`.

## Decisões do responsável

Tomadas em 2026-12-12, ao aprovar o plano que precedeu esta spec.

- ZON-ROT-001 [acordado] O app é só do zoneamento. Evidência: a criar.
- ZON-ROT-002 [implementado] O desenho é convertido antes e guardado no banco. Não há chave de API nem
  serviço externo consultado na hora do acesso. Evidência:
  `cmj/zoneamento/services/s_telas.py::ServicoDoMapa.desenhos`.
- ZON-ROT-003 [implementado] O mapa de fundo é do OpenStreetMap, servido pelo próprio portal, com o
  crédito sempre visível. Evidência: `_frontend/v8/src/componentes/mapas/fundo.js:4`.
- ZON-ROT-004 [implementado] Toda zona mostra a situação da conferência: conferida, em conferência ou
  divergente, e neste caso em que ponto. Evidência:
  `cmj/zoneamento/services/s_telas.py::ServicoDoMapa.zona`.
- ZON-ROT-005 [implementado] Só vale a redação aberta na compilação. Redação declarada inconstitucional
  não vale, e o app não faz voltar a anterior: o item que ficar sem redação aberta aparece como "sem
  memorial vigente". É o caso do § 4º, item 2. Evidência:
  `cmj/zoneamento/services/s_lei.py::LeitorDaLei.aberto`.
- ZON-ROT-006 [acordado] Entra também a zona de influência criada pela Lei 4.149/2019, em grupo
  próprio e com a base legal dela, porque se sobrepõe às do Art. 5º. Evidência: a criar.
- ZON-ROT-007 [acordado] Onde um mapa da Prefeitura difere da lei, vale a lei. Evidência: a criar.
- ZON-ROT-008 [implementado] Arquivo novo em CAD entra pela Administração, é convertido e comparado pelo
  sistema, e só é publicado quando uma pessoa confirma. Evidência:
  `cmj/zoneamento/services/s_publicacao.py::ServicoDaPublicacao.pedir`.
- ZON-ROT-009 [acordado] Mudança na lei é percebida pelo sistema, que marca a zona como
  desatualizada. O ajuste do desenho é por arquivo; o editor no mapa é a última parte.
  Evidência: a criar.
- ZON-ROT-010 [implementado] As geometrias ficam em GeoJSON, sem PostGIS. Evidência: `cmj/zoneamento/models/m_desenho.py::DesenhoDaZona`.
- ZON-ROT-011 [implementado] As telas começam restritas ao superusuário, ao grupo "Testadores do V8", que
  lê o mapa, e ao grupo "Zoneamento - Gestão", que também opera (ZON-ATU-080). A abertura ao público é decisão do responsável, sem condição automática. Evidência:
  `cmj/zoneamento/views/v_mapa.py::AcessoDoMapa`.

## Regras para todas as partes

- ZON-ROT-020 [implementado] O código fica em classes com padrão de projeto declarado, colaboradores
  injetados no construtor e um `from_settings()` para a configuração padrão, sem funções soltas. Um
  teste de arquitetura reprova função no nível do módulo fora das tasks, dos testes e das
  migrations. Evidência:
  `cmj/zoneamento/tests/test_arquitetura.py::test_nenhuma_funcao_solta_nem_montada_dentro_de_outra`.
- ZON-ROT-021 [implementado] A regra de negócio fica nos serviços do app e no serviço de cada model, pelo
  contrato de `docs/specs/servico/contrato.md`. Evidência: `cmj/zoneamento/services/s_registros.py::ServicoDeRegistroDoZoneamento`, `cmj/zoneamento/services/s_desenho.py::ServicoDoDesenho`.
- ZON-ROT-022 [implementado] Nenhum módulo do app grava na compilação. Evidência: `cmj/zoneamento/services/s_lei.py::LeitorDaLei`.
- ZON-ROT-023 [implementado] Nenhum model nasce público na API gerada. Evidência: `cmj/globalrules/map_rules.py::rules_v8_testadores`.
- ZON-ROT-024 [implementado] O texto da lei sai como texto puro, sem o HTML guardado na compilação, e o
  template o escapa. Evidência: `cmj/zoneamento/services/s_lei.py::TextoPuro`.
- ZON-ROT-025 [implementado] Os testes não acessam a rede nem os arquivos de origem: usam amostras
  pequenas e fictícias. Evidência: `cmj/zoneamento/tests/amostras.py::DxfDeTeste`.

## Partes

| Parte | Spec | O que entrega | Estado |
| --- | --- | --- | --- |
| 1 | `dados.md` (`ZON-DAD`) | App, models, leitura da lei, importação do CAD, ajustes das leis posteriores, carga e relatório de conferência | Implementada em 2026-12-12; a conferência das zonas é feita na tela da parte 3 |
| 2 | `tela.md` (`ZON-TEL`) | A tela do mapa no v8, o componente de mapa no design system e o mapa de fundo do OpenStreetMap | Implementada em 2026-12-12 |
| 3 | `atualizacao.md` (`ZON-ATU`) | Atualização por arquivo na Administração: envio, leitura, comparação, revisão, publicação e volta; conferência das zonas e cadastros | Implementada em 2026-12-12 |
| 4 | a escrever | O que pode em cada zona: ocupação dos terrenos e usos do solo | A fazer |
| 5 | a escrever | Editor no mapa | A fazer |

As partes 1 a 3 formam a primeira entrega.

## Riscos de segurança

Nenhum risco encontrado nos itens 1 a 7 (2026-12-12): o roteiro não tem código, e os riscos de cada
parte são tratados na mini-spec dela.

## Dúvidas

Nenhuma aberta.

## Fora do escopo

- Camada de quadras e lotes, busca por endereço e comparação com a revisão do Plano Diretor: sob
  decisão do responsável.
