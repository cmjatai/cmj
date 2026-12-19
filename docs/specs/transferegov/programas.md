# Transferegov: programas (lote 5 da parte 4)

Status: implementado; as cinco dúvidas decididas em 2026-12-04 pela recomendação, por delegação do responsável
Última verificação: 2026-12-04 (commit `b02c8a851`)
Código principal: `cmj/transferegov/coleta/catalogo.py`, `cmj/transferegov/unificado/programas.py`,
`cmj/transferegov/unificado/normalizadores.py`, `cmj/transferegov/unificado/transformador.py`
Testes: `cmj/transferegov/tests/test_programas.py`
Quando ler: Antes de mexer no programa federal de cada transferência.

Esta é a mini-spec do quinto lote de fontes de detalhe da parte 4 do `roteiro.md`: o **programa
federal** de cada transferência, a política que a financia. O lote dá:
- o nome e o código do programa a todas as transferências;
- o objetivo do programa no dossiê.

Hoje as discricionárias, as parcerias e o TED não têm programa. O fundo a fundo mostra o nome do
fundo repassador, e as especiais, a programação orçamentária.

Em 2026-12-04 o responsável delegou as decisões das dúvidas deste lote: cada uma foi tomada pela
recomendação e está registrada na seção Dúvidas.

Sondagem de 2026-12-04, na API real, com os três municípios de desenvolvimento:

- **Discricionárias:** a proposta não traz o id do programa, e a fonte de programas não é filtrada
  pela proposta. As metas da proposta, já coletadas (`metas.md`), trazem o nome e o código do
  programa: 327 das 330 metas de Jataí.
- **Parcerias, fundo a fundo e TED:** o registro principal traz o `id_programa`, e as fontes de
  programa (`programa`, `programas`) aceitam lista. Foram 16, 5 e 3 programas, cada módulo numa
  consulta, com nome, código, ano, situação e objetivo.
- **Especiais:** o plano de ação traz o `id_programa`, mas o filtro da fonte
  (`programas-especiais`) é inteiro: uma consulta por programa, 8 nos três municípios. O programa
  das especiais não tem nome, só código, ano e órgão.
- **Um programa serve a muitas transferências**, inclusive de municípios diferentes.

## Escopo

- App que recebe o código: `cmj.transferegov`.
- Coleta: quatro fontes de referência no catálogo, alcançadas pelo `id_programa` dos registros
  principais da unidade e não ligadas a uma captura principal.
- Registro unificado: o código do programa na transferência; o nome do programa vindo da fonte de
  programa; o objetivo do programa como texto da justificativa; o contexto da normalização com os
  programas; a transferência refeita quando o programa muda; versão 7 do normalizador. Com
  migration.
- Telas: o código do programa no dossiê e o objetivo na seção "Justificativa".
- Pontos de entrada: os mesmos das partes anteriores. Não há rota nova.
- Legado tocado: nenhum além do app.

### Fontes do lote

| Módulo | Fonte | Chave | Alcançada por | Consulta |
| --- | --- | --- | --- | --- |
| Parcerias | `programa` | `id_programa` | `id_programa` da proposta | Lote de até 100 |
| Fundo a fundo | `programas` | `id_programa` | `id_programa` do plano de ação | Lote de até 100 |
| Especiais | `programas-especiais` | `id_programa` | `id_programa` do plano de ação | Uma por programa |
| TED | `programas` | `id_programa` | `id_programa` do plano de ação | Lote de até 100 |

### Campos do programa

| Campo | Discricionárias (meta) | Parcerias | Fundo a fundo | Especiais | TED |
| --- | --- | --- | --- | --- | --- |
| Programa (nome) | `nome_programa` | `nm_programa` | `nome_programa` | (não há: fica a programação orçamentária) | `tx_nome_programa` |
| Código do programa | `cod_programa` | `cd_programa` | `codigo_programa` | `codigo_programa` | `tx_codigo_programa` |
| Objetivo do programa (texto) | (não há) | `ds_objetivo` | `objetivo_programa` | (não há) | `tx_objetivo_programa` |

## Regras

### Coleta

- TGV-PRO-001 [implementado] O catálogo ganha as fontes da tabela "Fontes do lote", cada uma depois
  da fonte principal do módulo, consultadas pelos `id_programa` dos registros principais conferidos
  da unidade (D1). Evidência: `cmj/transferegov/coleta/catalogo.py::CatalogoDeFontes.padrao`.
- TGV-PRO-002 [implementado] As fontes de programa são de referência: a captura delas não é ligada a
  uma captura principal nem entra no hash dos detalhes (TGV-INS-006 e 007), porque um programa
  serve a muitas transferências (D1). Evidência: `cmj/transferegov/coleta/catalogo.py::Fonte`,
  `cmj/transferegov/coleta/catalogo.py::CatalogoDeFontes.com_pai`.
- TGV-PRO-003 [implementado] O objetivo do programa passa pela máscara de dado pessoal na captura
  (TGV-JUS-003). Evidência: `cmj/transferegov/coleta/catalogo.py::CatalogoDeFontes.padrao`.

### Registro unificado

- TGV-PRO-020 [implementado] O programa e o código do programa da transferência saem da tabela
  "Campos do programa". O programa da fonte de programa substitui o que o registro principal
  trazia, como o nome do fundo no fundo a fundo (D3). Sem nome na fonte, como nas especiais, fica
  o do registro principal. Evidência: `cmj/transferegov/unificado/programas.py::Programa`,
  `cmj/transferegov/unificado/normalizadores.py::Normalizador.completar_com_o_programa`.
- TGV-PRO-021 [implementado] Nas discricionárias, o programa e o código vêm da primeira meta da
  proposta que os traga, na ordem das metas (TGV-MET-023) (D2). Evidência:
  `cmj/transferegov/unificado/programas.py::ProgramaDasDiscricionarias`.
- TGV-PRO-022 [implementado] O objetivo do programa entra como mais um texto da justificativa, com o
  tipo "Objetivo do programa", depois dos outros (TGV-JUS-021) (D4). Evidência:
  `cmj/transferegov/unificado/transformador.py::TransformadorDeCapturas.textos_com_o_programa`.
- TGV-PRO-023 [implementado] Os programas são lidos pelo contexto da normalização, numa consulta por
  fonte de programa para toda a transformação. Evidência: `cmj/transferegov/unificado/normalizadores.py::ContextoDaNormalizacao`, `cmj/transferegov/unificado/normalizadores.py::ContextoDaNormalizacao.programa`.
- TGV-PRO-024 [implementado] A transferência também é refeita quando a captura do programa dela
  ganha versão depois da última transformação dela (TGV-UNI-051) (D5). A troca de nome do
  programa não entra no histórico campo a campo: o histórico usa o programa atual em todos os
  estados. Evidência:
  `cmj/transferegov/unificado/transformador.py::TransformadorDeCapturas.pendentes`.
- TGV-PRO-025 [implementado] O normalizador passa à versão 7, e a execução seguinte refaz todas as
  transferências (TGV-UNI-052). Evidência:
  `cmj/transferegov/unificado/normalizadores.py::RegistroDeNormalizadores`.

### Telas

- TGV-PRO-040 [implementado] O dossiê mostra o código do programa entre os campos, logo depois do
  programa, e o objetivo do programa na seção "Justificativa" (TGV-JUS-040). Evidência:
  `cmj/transferegov/services/s_telas.py::CamposDoDossie`.

## Requisitos de segurança

- TGV-PRO-060 [implementado] O lote não cria rota HTTP, tela nem rota na API gerada; o programa sai
  só pelas telas da parte 3, que exigem a permissão de leitura (TGV-TEL-002) e o cookie da troca de portal
  (TGV-TEL-002). Item da varredura: 1. Evidência:
  `cmj/transferegov/services/s_telas.py::CamposDoDossie`.
- TGV-PRO-061 [implementado] Das fontes de programa só vão para a transferência o nome, o código e o
  objetivo, este mascarado (TGV-PRO-003). Itens da varredura: 2 e 5. Evidência:
  `cmj/transferegov/unificado/programas.py::Programa`.
- TGV-PRO-062 [implementado] A consulta de programa só leva ids de registros principais conferidos,
  só com dígitos (TGV-INS-062). Item da varredura: 7. Evidência:
  `cmj/transferegov/coleta/alcance.py::AlcancePorPai.valores`.

## Riscos de segurança

Nenhum risco encontrado nos itens 1 a 7 no legado alcançado (2026-12-04, por leitura do código).
Limite conhecido: um programa citado por dois municípios monitorados fica com a captura do
primeiro que o leu (TGV-COL-044) e só é atualizado pela unidade dele. Com Jataí só, como na
produção, não acontece.

## Dúvidas

- D1. Como coletar um programa que serve a muitas transferências. Opções: (a) fonte de
  referência, alcançada pelos ids dos registros principais e lida pelo contexto da normalização,
  sem ligação a uma captura principal; (b) fonte de detalhe comum, ligada a uma transferência só.
  Recomendação: (a), porque a ligação a uma só deixaria as outras sem o programa. Decisão
  (2026-12-04, pela recomendação, por delegação do responsável): (a).
- D2. Programa das discricionárias, cuja proposta não traz o id do programa. Opções: (a) o nome
  e o código das metas, já coletadas; (b) a fonte `todos-programas`, alcançada pelo id do
  programa das emendas, que só cobre as propostas de emenda. Recomendação: (a), que cobre 327 de
  330 metas sem consulta nova. Decisão (2026-12-04, pela recomendação, por delegação do
  responsável): (a).
- D3. Fundo a fundo, que hoje mostra o nome do fundo repassador como programa. Opções: (a) o nome
  do programa da fonte de programas; (b) manter o fundo. Recomendação: (a), porque o programa
  ("Aldir Blanc", por exemplo) diz a política, e o fundo é só o repassador. Decisão (2026-12-04,
  pela recomendação, por delegação do responsável): (a).
- D4. Objetivo do programa. Opções: (a) mais um texto da justificativa; (b) campo da
  transferência; (c) fora. Recomendação: (a), que reaproveita a seção do dossiê e a máscara.
  Decisão (2026-12-04, pela recomendação, por delegação do responsável): (a).
- D5. Programa que muda depois de a transferência ser montada. Opções: (a) a transferência é
  refeita quando o programa ganha versão; (b) só na próxima vez que ela mudar. Recomendação:
  (a), para o dossiê não mostrar nome velho. Decisão (2026-12-04, pela recomendação, por
  delegação do responsável): (a).

## Fora do escopo

- Programas abertos a que o município poderia concorrer: parte 6.
- Filtro e faceta por programa no explorador.
- Datas de recebimento de propostas e valores do programa.
