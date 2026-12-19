# Transferegov: programas abertos (parte 6)

Status: implementado; dúvidas D1 a D7 decididas pelo responsável em 2026-12-04
Última verificação: 2026-12-04 (commit `40238df90`)
Código principal: `cmj/transferegov/coleta/alcance.py`, `cmj/transferegov/coleta/catalogo.py`,
`cmj/transferegov/coleta/unidade.py`, `cmj/transferegov/services/s_programas_abertos.py`,
`cmj/transferegov/views/v_telas.py`, `_templates/v8/v8/transferegov/programas_abertos.html`
Testes: `cmj/transferegov/tests/test_programas_abertos.py`
Quando ler: Antes de mexer nos programas com prazo de proposta em curso.

Esta é a mini-spec do primeiro item da parte 6 do `roteiro.md`, escolhido pelo responsável em
2026-12-04: os **programas federais abertos a que o município monitorado poderia concorrer**. As
partes 1 a 5 olham para o que já foi proposto; esta olha para o que ainda dá para propor: os
programas com prazo de recebimento de propostas em curso, em que o município se enquadra.

Sondagem de 2026-12-04, na API real (`dados` de 2026-12-04):

- **Discricionárias (`todos-programas`):** 1.260.558 linhas no total, uma por programa, UF, natureza
  jurídica e qualificação habilitadas; uma página leva até 2 minutos sem filtro. Os filtros
  `sit_programa`, `uf_programa` e `ano_programa` funcionam. O de natureza jurídica **não filtra
  linha a linha**: com "DISPONIBILIZADO", "GO", "Administração Pública Municipal" e 2026 voltam 242
  linhas de 204 programas, mas só 84 deles têm linha municipal; sem o filtro voltam 1.076 linhas
  e os mesmos 84 programas municipais. O filtro fica, porque reduz o volume a um quarto sem perder
  programa municipal, e a natureza é conferida em cada linha. Dos 84, hoje estão abertos 4 para
  proposta voluntária, 15 para emenda parlamentar e 11 para proponente específico (a contagem
  apresentada na D1, de 9, 33 e 30, incluía linhas de outras naturezas). Nenhum programa de 2025
  está aberto. O mesmo programa se repete em linhas que só diferem pela lista
  `programas_propostas` (até 6.040 ids de proposta por linha).
- **Fundo a fundo (`programas`, `programas-beneficiarios`):** 127 programas, numa consulta; 4 com
  janela aberta para beneficiário voluntário e 17 para beneficiário específico. A lista de
  beneficiários específicos tem o código IBGE do município: Jataí está em 5 programas.
- **Parcerias (`programa`):** 186 programas, numa consulta. As janelas abertas são de termo de
  fomento (organizações da sociedade civil), de emendas já nomeadas e da Lei de Incentivo à
  Reciclagem; nenhuma recebe proposta de prefeitura, e a fonte não diz a quem o programa atende.
- **Especiais:** só chegam por emenda, sem janela de proposta. **TED:** é entre órgãos federais.

## Escopo

- App que recebe o código: `cmj.transferegov`.
- Coleta: três fontes de referência novas no catálogo, na unidade do módulo: os programas das
  discricionárias pela UF do município monitorado (estratégia `AlcancePorUf`, chave programa e
  UF), a lista dos programas disponibilizados do fundo a fundo (estratégia `AlcanceFixo`, com o
  nome `programas-abertos`, porque o caminho da API já serve aos programas da parte 4) e os
  beneficiários do fundo a fundo pelo código IBGE (D3, D4).
- Registro: as capturas são o registro, uma por programa e UF; sem model novo nem migration. O
  serviço lê as janelas delas.
- Serviço: os programas abertos de um município numa data, com a janela, o prazo e a marca de
  "já tem transferência neste programa".
- Tela: uma página de operador no v8 (D5).
- Legado tocado: `cmj/v8/urls_raiz.py` (a rota nova). Nenhum outro.

### Janelas

| Janela | Discricionárias | Fundo a fundo | Quem pode propor |
| --- | --- | --- | --- |
| Proposta voluntária | `dt_prog_ini_receb_prop` a `dt_prog_fim_receb_prop` | `data_inicio_…_beneficiarios_voluntarios` a `data_fim_…` | Qualquer proponente habilitado (UF e natureza jurídica) |
| Emenda parlamentar | `dt_prog_ini_emenda_par` a `dt_prog_fim_emenda_par` | `data_inicio_…_beneficiarios_emendas` a `data_fim_…` | Quem tem emenda indicada para o programa |
| Beneficiário específico | `dt_prog_ini_benef_esp` a `dt_prog_fim_benef_esp` | `data_inicio_…_beneficiarios_especificos` a `data_fim_…` | Só os nomeados pelo concedente |

## Regras

- TGV-PAB-001 [implementado] Um programa está aberto para o município numa janela quando a data de
  hoje está entre o início e o fim dela, o programa está disponibilizado e o município se enquadra
  (D1). Evidência: `cmj/transferegov/services/s_programas_abertos.py::ClassificadorDaJanela`,
  `cmj/transferegov/services/s_programas_abertos.py::ServicoDeProgramasAbertos.linhas`.
- TGV-PAB-002 [implementado] Nas discricionárias, o município se enquadra quando a UF dele e a natureza
  "Administração Pública Municipal" estão habilitadas no programa; a natureza é conferida em cada
  linha, porque o filtro da API não a garante. Na janela de beneficiário
  específico, só entra o fundo a fundo, em que a lista de beneficiários traz o município pelo
  código IBGE; nas discricionárias a fonte não diz quem é o específico (D1). Evidência: `cmj/transferegov/coleta/alcance.py::AlcancePorUf.confere`, `cmj/transferegov/coleta/catalogo.py::CatalogoDeFontes`, `cmj/transferegov/services/s_programas_abertos.py::LeitorDeProgramaDiscricionario`, `cmj/transferegov/services/s_programas_abertos.py::LeitorDeProgramaDoFundo`.
- TGV-PAB-003 [implementado] A coleta lê os programas das discricionárias por UF dos municípios
  monitorados, situação "DISPONIBILIZADO", natureza "Administração Pública Municipal" e os anos
  anterior, corrente e seguinte, numa consulta por UF e ano, compartilhada pelos municípios da
  mesma UF; e
  os programas do fundo a fundo inteiros, com os beneficiários por código IBGE de cada município
  (D3). Evidência: `cmj/transferegov/coleta/alcance.py::AlcancePorUf`, `cmj/transferegov/coleta/alcance.py::AlcanceFixo`, `cmj/transferegov/coleta/catalogo.py::CatalogoDeFontes.padrao`, `cmj/transferegov/coleta/catalogo.py::Fonte.endereco`, `cmj/transferegov/coleta/conteudo.py::ConteudoDaFonte.chave`, `cmj/transferegov/coleta/unidade.py::ColetaDaUnidade.ler`.
- TGV-PAB-004 [implementado] A lista `programas_propostas` é descartada na captura: um programa vira um
  registro por UF, e o hash não muda a cada proposta nova de outro município do país.
  Evidência: `cmj/transferegov/coleta/catalogo.py::CatalogoDeFontes`.
- TGV-PAB-005 [implementado] Os programas são lidos uma vez por dia: as fontes estão na unidade do
  módulo, que só roda quando a carga da fonte muda (a data de atualização do módulo, diária),
  dentro do teto de chamadas por execução (TGV-ROT-014) (D4). Evidência: `cmj/transferegov/services/s_coleta.py::ServicoDeColeta.conduzir`, `cmj/transferegov/coleta/unidade.py::ColetaDaUnidade.__init__`.
- TGV-PAB-006 [implementado] A tela lista os programas abertos de um município monitorado, do prazo
  mais próximo ao mais distante, com programa, órgão, modalidade, janela, fim do prazo, dias
  restantes (rotulados como calculados, TGV-TEL-071; em tom de perigo até 7 dias e de aviso até
  30), se há chamamento público e os textos de descrição, critérios de seleção e observação
  recolhidos. A janela vai numa etiqueta, com um filtro por janela (D2). A tela é uma página
  própria, ligada a partir do explorador, renderizada pelo Django sem Vue (D5). Evidência: `cmj/transferegov/services/s_programas_abertos.py::ServicoDeProgramasAbertos.listar`, `cmj/transferegov/services/s_programas_abertos.py::ClassificadorDaJanela.prazo`, `_templates/v8/v8/transferegov/programas_abertos.html:38`, `_templates/v8/v8/transferegov/explorador.html:10`.
- TGV-PAB-007 [implementado] O programa em que o município já tem transferência, pelo código do
  programa (`programas.md`, TGV-PRO), traz a marca "já tem transferência", que abre o explorador
  com o município e a busca pelo código; o código do programa entra na busca da transferência
  (normalizador na versão 9) (D6). Evidência: `cmj/transferegov/services/s_programas_abertos.py::ServicoDeProgramasAbertos.transferencias`, `cmj/transferegov/unificado/transformador.py::TransformadorDeCapturas`.
- TGV-PAB-008 [implementado] As janelas que abrem nos próximos 30 dias também aparecem, marcadas "abre
  em" com a data (D7). Evidência: `cmj/transferegov/services/s_programas_abertos.py::ClassificadorDaJanela`, `cmj/transferegov/services/s_programas_abertos.py::ClassificadorDaJanela.prazo`.

## Requisitos de segurança

- TGV-PAB-060 [implementado] A rota da tela fica só no conjunto da troca de portal
  (`cmj/v8/urls_raiz.py`) e exige a permissão de leitura, como as outras telas do app (TGV-TEL-001 e 002):
  anônimo e usuário comum não a alcançam. Item da varredura: 1. Evidência: `cmj/v8/urls_raiz.py::urlpatterns`, `cmj/transferegov/views/v_telas.py::ProgramasAbertosView`.
- TGV-PAB-061 [implementado] Descrição, critérios de seleção e observação são texto puro: escapados no
  template, sem `|safe` (TGV-ROT-022), e com CPF, e-mail e telefone mascarados na captura, antes do
  hash (TGV-ROT-023, como em `justificativas.md`). A lista de beneficiários do fundo a fundo não
  guarda nome de parlamentar nem número de emenda além do que a tela mostra. Itens da varredura: 2,
  4 e 5. Evidência: `cmj/transferegov/coleta/catalogo.py::CatalogoDeFontes`,
  `_templates/v8/v8/transferegov/programas_abertos.html:59`.
- TGV-PAB-062 [implementado] Os parâmetros da tela são de listas fechadas: o município entre os
  monitorados e a janela entre as três; valor desconhecido é ignorado. Item da varredura: 4.
  Evidência: `cmj/transferegov/services/s_programas_abertos.py::FiltrosDosProgramas`.
- TGV-PAB-063 [implementado] A tela é montada num número fixo de consultas, qualquer que seja o número
  de programas, e a coleta não passa dos tetos (TGV-ROT-014). Item da varredura: 7.
  Evidência: `cmj/transferegov/services/s_programas_abertos.py::RepositorioDeProgramasAbertos`.

## Riscos de segurança

Nenhum risco encontrado nos itens 1 a 7 no legado alcançado (2026-12-04, por leitura do código).

## Dúvidas

- D1. Quais módulos e janelas entram. Opções: (a) discricionárias (proposta voluntária e emenda
  parlamentar) e fundo a fundo (voluntário, emenda e o específico em que o município está
  nomeado); ficam de fora as parcerias, as especiais, o TED e o específico das discricionárias,
  em que a fonte não diz quem é o nomeado; (b) só a proposta voluntária das discricionárias, o
  núcleo de "poderia concorrer"; (c) tudo, inclusive o específico das discricionárias sem saber se
  é o município. Recomendação: (a). Decisão (2026-12-04, do responsável): (a).
- D2. Como a tela mostra as janelas. Opções: (a) uma lista só, com a janela numa etiqueta e um
  filtro por janela, e o prazo em tom de perigo até 7 dias e de aviso até 30; (b) uma seção por
  janela. Recomendação: (a). Decisão (2026-12-04, do responsável): (a).
- D3. Recorte da coleta das discricionárias. Opções: (a) anos corrente e seguinte, por UF dos
  municípios monitorados (na sondagem, nenhum programa do ano anterior estava aberto); (b) só o ano
  corrente; (c) também o ano anterior, por segurança, a mais consultas lentas. Recomendação: (a).
  Decisão (2026-12-04, do responsável): (c), contra a recomendação.
- D4. Frequência. A consulta das discricionárias leva de 17 a 25 s por página, e os prazos mudam
  pouco. Opções: (a) uma vez por dia, na primeira execução do dia; (b) em toda execução, de hora
  em hora, como as outras fontes. Recomendação: (a). Decisão (2026-12-04, do responsável): (a).
- D5. Onde fica a tela. Opções: (a) página própria, `/transferencias-federais/programas-abertos`,
  ligada a partir do explorador, renderizada pelo Django sem Vue, com filtros por GET; (b) uma
  quarta aba do explorador (os filtros dele, como situação, parlamentar e período, não servem a
  programas). Recomendação: (a). Decisão (2026-12-04, do responsável): (a).
- D6. Marca de "já tem transferência neste programa". Opções: (a) sim, pelo código do programa
  que o app já tem; (b) não. Recomendação: (a). Decisão (2026-12-04, do responsável): (a).
- D7. Janelas futuras. Opções: (a) mostrar também as que abrem nos próximos 30 dias, marcadas "abre
  em"; (b) só as abertas hoje. Recomendação: (a). Decisão (2026-12-04, do responsável): (a).

## Fora do escopo

- Parcerias, especiais e TED (D1).
- Avisos de programa novo ou de prazo perto do fim (outro item da parte 6).
- Varredura nacional: só as UFs dos municípios monitorados.
- Proposta ao Transferegov a partir do portal: a tela só informa.
