# Transferegov: emendas e apoiadores (lote 3 da parte 4)

Status: implementado; as cinco dúvidas decididas pelo responsável em 2026-12-04, todas na recomendação
Última verificação: 2026-12-04 (commit `2b091ef8f`)
Código principal: `cmj/transferegov/coleta/catalogo.py`, `cmj/transferegov/coleta/detalhes.py`,
`cmj/transferegov/unificado/emendas.py`, `cmj/transferegov/unificado/normalizadores.py`,
`cmj/transferegov/unificado/transformador.py`, `cmj/transferegov/services/s_telas.py`
Testes: `cmj/transferegov/tests/test_emendas.py`, `_frontend/v8/tests/transferegov/dossie.spec.js`
Quando ler: Antes de mexer nas emendas e nos apoiadores das transferências ou no filtro de
parlamentar.

Esta é a mini-spec do terceiro lote de fontes de detalhe da parte 4 do `roteiro.md`: as
**emendas parlamentares** que financiam cada transferência e os **apoiadores** que as indicaram.
Hoje só as especiais trazem o parlamentar e a emenda (`registro-unificado.md`, tabela de campos).
Com este lote, as discricionárias e as parcerias também trazem, e o filtro de parlamentar do
explorador passa a valer para elas.

Sondagem de 2026-12-03, na API real, com Jataí:

- **Discricionárias (`emenda`):** 55 emendas em 53 das 269 propostas; duas propostas têm duas
  emendas. Cada emenda traz número, ano, parlamentar, código do parlamentar, tipo (individual,
  comissão, relator geral), se é impositiva e o valor de repasse. O filtro `id_proposta` aceita
  lista.
- **Parcerias (`distribuicao-recurso-proposta`):** as 10 parcerias de Jataí têm a emenda, com
  número, parlamentar, tipo e valor. O filtro `id_proposta` aceita lista.
- **Apoiadores das parcerias (`indicacao-beneficiario-emenda-parlamentar`):** quem indicou o
  beneficiário da emenda. O tipo do apoiador é uma lista fechada no OpenAPI, "Parlamentar" ou
  "Comissão"; numa amostra nacional de 200, foram 195 e 5. A ligação com a distribuição é pelo id
  do beneficiário da emenda, que não é a chave da distribuição. O registro traz também um id
  mascarado do apoiador.
- **Apoiadores das discricionárias (`apoiadores-emendas-programas`):** não têm o id da proposta.
  Chegam a um município pelo CNPJ do proponente, uma consulta por CNPJ: o filtro é texto, mas não
  aceita lista, e pelo programa a consulta traz 23 mil registros do país. Em Jataí são 82
  registros; só 4 trazem informação que a emenda não traz (outro parlamentar solicitante). A fonte
  tem campos de pessoa física solicitante, com CPF, vazios em Jataí. Oito deles são de emendas
  destinadas a Jataí sem proposta correspondente.
- **Grafia:** o mesmo parlamentar vem como "Flávia Morais" nas especiais e "FLAVIA MORAIS" nas
  discricionárias.
- **Custo:** cerca de 35 chamadas a mais numa execução completa dos três municípios de
  desenvolvimento, que hoje usa 265 das 300. Se passar do teto, as unidades que sobram ficam para
  a execução seguinte (TGV-COL-026). Com Jataí só, como na produção, fica perto de 10 a mais.

## Escopo

- App que recebe o código: `cmj.transferegov`.
- Coleta: três fontes de detalhe no catálogo, e a ligação do detalhe pelo campo do pai, que nem
  sempre é a chave do pai.
- Registro unificado: um registro derivado novo, a emenda da transferência, refeito com ela; o
  parlamentar e a emenda da transferência; a chave normalizada do parlamentar; versão 5 do
  normalizador. Fica em `unificado/` e em `models/m_unificado.py`, com migration.
- Telas: o filtro e a faceta de parlamentar passam a ler as emendas, e o dossiê ganha a seção
  "Emendas". Ficam em `services/s_telas.py`, no template e na ilha do dossiê.
- Pontos de entrada: os mesmos das partes anteriores. Não há rota nova.
- Legado tocado: nenhum além do app.

### Fontes do lote

| Módulo | Fonte | Chave | Pai | Filtro | Campo no pai | Consulta |
| --- | --- | --- | --- | --- | --- | --- |
| Discricionárias | `emenda` | `id_emenda` | `propostas` | `id_proposta` | `id_proposta` | Lote de até 100 |
| Parcerias | `distribuicao-recurso-proposta` | `id_distribuicao_recurso_proposta` | `proposta` | `id_proposta` | `id_proposta` | Lote de até 100 |
| Parcerias | `indicacao-beneficiario-emenda-parlamentar` | `id_indicacao_beneficiario_emenda_parlamentar` | `distribuicao-recurso-proposta` | `id_beneficiario_emenda_parlamentar` | `id_beneficiario_emenda_parlamentar` | Lote de até 100 |

### Campos da emenda

| Campo | Discricionárias | Parcerias | Especiais (do plano de ação) |
| --- | --- | --- | --- |
| Número | `nr_emenda` | `nr_emenda_proposta` | `numero_emenda_parlamentar_plano_acao` |
| Ano | `ano_emenda` | o ano do número (`2025.4399.0004`) | `ano_emenda_parlamentar_plano_acao` |
| Parlamentar | `nome_parlamentar` | `nm_parlamentar_proposta` | `nome_parlamentar_emenda_plano_acao` |
| Tipo na fonte | `tipo_parlamentar` | `in_tipo_emenda_parlamentar_proposta` | (não há) |
| Impositiva | `ind_impositivo` | (não há) | (não há) |
| Valor | `valor_repasse_emenda` | `valor_emenda` | o valor do plano de ação |
| Apoiadores | (não há) | `nm_apoiador` das indicações | (não há) |

## Regras

### Coleta

- TGV-EME-001 [implementado] O catálogo ganha as fontes da tabela "Fontes do lote", cada uma depois
  da fonte-pai (D1). Evidência: `cmj/transferegov/coleta/catalogo.py::CatalogoDeFontes.padrao`.
- TGV-EME-002 [implementado] O lote por vírgula é declarado fonte a fonte, só onde a sondagem
  confirmou que o filtro aceita lista. O filtro ser texto no OpenAPI é condição, não garantia
  (TGV-INS-002). Evidência: `cmj/transferegov/coleta/catalogo.py::CatalogoDeFontes.padrao`.
- TGV-EME-003 [implementado] A captura de detalhe se liga à captura-pai cujo campo do pai tem o
  valor do campo dela, que nem sempre é a chave do pai, como a indicação, ligada à distribuição
  pelo id do beneficiário da emenda. Com mais de um pai com o mesmo valor, vale o de menor id
  (TGV-INS-006). Evidência: `cmj/transferegov/coleta/detalhes.py::LigadorDeDetalhes.ligar_fonte`.
- TGV-EME-004 [implementado] O id mascarado do apoiador é descartado na captura.
  Evidência: `cmj/transferegov/coleta/catalogo.py::CatalogoDeFontes`.

### Registro unificado

- TGV-EME-020 [implementado] A emenda da transferência é um registro derivado, apagado e refeito
  inteiro a cada transformação dela, como as metas (TGV-MET-020), com os campos da tabela "Campos
  da emenda" e a chave do parlamentar (D2). Evidência: `cmj/transferegov/models/m_unificado.py::EmendaDaTransferencia`, `cmj/transferegov/unificado/emendas.py::EmendasDasDiscricionarias`, `cmj/transferegov/unificado/emendas.py::EmendasDasParcerias`, `cmj/transferegov/unificado/transformador.py::TransformadorDeCapturas.gravar_emendas`.
- TGV-EME-021 [implementado] Nas especiais, a emenda sai do próprio plano de ação, com o valor do
  plano. Evidência: `cmj/transferegov/unificado/emendas.py::EmendasDasEspeciais`.
- TGV-EME-022 [implementado] O tipo da emenda é normalizado em individual, bancada, comissão,
  relator ou outro, e o texto da fonte fica guardado (D5). Evidência:
  `cmj/transferegov/unificado/emendas.py::MapaDoTipoDeEmenda`.
- TGV-EME-023 [implementado] A chave do parlamentar é o nome sem acento, em maiúsculas e com os
  espaços simples: "Flávia Morais" e "FLAVIA MORAIS" têm a mesma chave (D3). Evidência:
  `cmj/transferegov/unificado/emendas.py::EmendaNormalizada.chave_do_parlamentar`.
- TGV-EME-024 [implementado] As emendas de uma transferência ficam em ordem de valor, a maior antes,
  com desempate pelo número. O parlamentar e a emenda da transferência são os da primeira
  (TGV-UNI-010). Evidência: `cmj/transferegov/unificado/emendas.py::OrdemDasEmendas`,
  `cmj/transferegov/unificado/normalizadores.py::Normalizador.completar_com_a_maior_emenda`.
- TGV-EME-025 [implementado] O texto de busca da transferência inclui o parlamentar e o número de
  todas as emendas dela (TGV-TEL-015). Evidência:
  `cmj/transferegov/unificado/transformador.py::TransformadorDeCapturas.texto_de_busca`.
- TGV-EME-026 [implementado] As fontes de emenda entram no histórico campo a campo, porque mudam o
  parlamentar e a emenda da transferência: a primeira versão não gera mudança (TGV-INS-025). O
  registro derivado da emenda fica fora do histórico, como as metas (TGV-MET-024).
  Evidência: `cmj/transferegov/unificado/normalizadores.py::Normalizador.fontes_de_detalhe`.
- TGV-EME-027 [implementado] O normalizador passa à versão 5, e a execução seguinte refaz todas as
  transferências (TGV-UNI-052). Evidência:
  `cmj/transferegov/unificado/normalizadores.py::RegistroDeNormalizadores`.

### Telas

- TGV-EME-040 [implementado] O filtro e a faceta de parlamentar leem as emendas: a transferência
  aparece em cada parlamentar das emendas dela e é contada uma vez em cada um. O valor do filtro é
  comparado pela chave do parlamentar, e o rótulo da opção é uma grafia da fonte (D2 e D3).
  Evidência: `cmj/transferegov/services/s_telas.py::FacetasDaConsulta.filtrar`,
  `cmj/transferegov/services/s_telas.py::FacetasDaConsulta.faceta_do_parlamentar`.
- TGV-EME-041 [implementado] O dossiê tem a seção "Emendas", quando há emenda: uma tabela com número,
  ano, parlamentar, tipo, impositiva, valor e apoiadores. Sem JavaScript, a mesma tabela vem no
  HTML. Evidência: `cmj/transferegov/services/s_telas.py::EmendasDoDossie`, `_templates/v8/v8/partials/transferegov/dossie.html:61`, `_frontend/v8/src/modules/transferegov/componentes/DossieDaTransferencia.vue:186`.

## Requisitos de segurança

- TGV-EME-060 [implementado] O lote não cria rota HTTP, tela nem rota na API gerada. As emendas saem
  só pelo explorador e pelo dossiê, que exigem a permissão de leitura (TGV-TEL-002) e o cookie da troca de portal
  (TGV-TEL-002), e o model novo segue o serviço dos registros do app (TGV-COL-006). Item da
  varredura: 1. Evidência:
  `cmj/transferegov/services/s_registros.py::ServicoDeRegistroDoTransferegov`,
  `cmj/transferegov/models/m_unificado.py::EmendaDaTransferencia`.
- TGV-EME-061 [implementado] O apoiador guardado é sempre parlamentar ou comissão, a lista fechada do
  OpenAPI; um teste reprova a cópia do OpenAPI que abrir outro tipo. O id mascarado não é
  guardado, e a fonte de apoiadores com pessoa física (das discricionárias) não é coletada (D1).
  Itens da varredura: 2 e 5. Evidência: `cmj/transferegov/coleta/catalogo.py::CatalogoDeFontes`,
  `cmj/transferegov/coleta/catalogo.py::CatalogoDeFontes.padrao`.
- TGV-EME-062 [implementado] O nome do parlamentar e do apoiador é texto puro, nunca marcado como
  HTML seguro (TGV-ROT-022). Item da varredura: 4. Evidência: `_templates/v8/v8/partials/transferegov/dossie.html:61`.
- TGV-EME-063 [implementado] A faceta de parlamentar é uma consulta agrupada, como as outras
  (TGV-TEL-013), e o filtro não repete a transferência que tem duas emendas do mesmo parlamentar.
  Item da varredura: 7. Evidência:
  `cmj/transferegov/services/s_telas.py::FacetasDaConsulta.faceta_do_parlamentar`.

## Riscos de segurança

Nenhum risco encontrado nos itens 1 a 7 no legado alcançado (2026-12-04, por leitura do código):
o lote só toca o próprio app.

## Dúvidas

- D1. Quais fontes entram. Opções:
  - (a) as emendas das discricionárias e das parcerias e as indicações das parcerias;
  - (b) também os apoiadores das discricionárias, por CNPJ do proponente, com uma estratégia de
    alcance nova e a ligação pelo número da emenda.

  Recomendação: (a). Em Jataí, 4 dos 82 apoiadores das discricionárias trazem algo que a emenda
  não traz, a fonte tem campos de pessoa física com CPF, e o alcance por CNPJ pede uma consulta
  por CNPJ. Decisão (2026-12-04): (a).
- D2. Transferência com mais de uma emenda. Opções:
  - (a) um registro derivado por emenda; o filtro e a faceta de parlamentar leem as emendas, e o
    parlamentar da transferência é o da maior emenda, para a lista;
  - (b) só o campo da transferência, com o parlamentar da maior emenda.

  Recomendação: (a). Com (b), a proposta com duas emendas some do filtro do segundo parlamentar.
  Decisão (2026-12-04): (a).
- D3. Grafias diferentes do mesmo parlamentar. Opções:
  - (a) filtro e faceta pela chave normalizada (sem acento e em maiúsculas), mostrando uma grafia
    da fonte;
  - (b) como a fonte traz, com uma opção por grafia.

  Recomendação: (a). Com (b), "Flávia Morais" e "FLAVIA MORAIS" seriam duas opções. Nomes
  diferentes do mesmo parlamentar (apelido e nome civil) continuam separados: o código do
  parlamentar não vem em todas as fontes. Decisão (2026-12-04): (a).
- D4. Emendas destinadas ao município sem proposta (8 em Jataí, vistas nos apoiadores das
  discricionárias). Opções:
  - (a) fora deste lote, como expansão da parte 6 (aviso de emenda ainda não usada);
  - (b) agora.

  Recomendação: (a). Elas dependem da fonte de apoiadores, que fica fora pela D1. Decisão
  (2026-12-04): (a).
- D5. Tipo da emenda. Opções:
  - (a) normalizado em individual, bancada, comissão, relator ou outro, guardando o texto da
    fonte;
  - (b) só o texto da fonte ("INDIVIDUAL", "Individual", "RELATOR GERAL").

  Recomendação: (a). A tabela do dossiê fica igual nos módulos, e um painel futuro (parte 5) pode
  agrupar por tipo. Decisão (2026-12-04): (a).

## Fora do escopo

- Apoiadores das discricionárias (D1) e emendas sem proposta (D4).
- Beneficiários de emendas dos programas do fundo a fundo (`programas-beneficiarios`): em Jataí,
  sem número de emenda nem parlamentar.
- Código do parlamentar como chave entre módulos: não vem nas parcerias.
- Painel de emendas por parlamentar: parte 5.
