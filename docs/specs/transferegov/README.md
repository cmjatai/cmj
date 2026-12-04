# Transferegov: acompanhamento das transferências federais por município

Specs do `transferegov`, o app que mantém no portal uma réplica local dos dados abertos do
Transferegov sobre os municípios monitorados, começando por Jataí, e os mostra no v8: propostas,
planos de ação, parcerias e termos dos cinco módulos da API pública, com o histórico de cada
registro, a linha do tempo (Gantt) e os painéis.
O propósito é o acompanhamento e a transparência, que cabem à função fiscalizadora da Câmara.
Marcadores, IDs, ligação com testes e varredura de segurança seguem
[`docs/specs/README.md`](../README.md).

| Spec | Prefixo | Assunto |
| --- | --- | --- |
| [roteiro.md](./roteiro.md) | `TGV-ROT` | Decisões que valem para todo o app, regras comuns às partes, a lista das partes com o estado de cada uma |
| [coleta.md](./coleta.md) | `TGV-COL` | Parte 1: o app sem tela; o mecanismo genérico de coleta, com catálogo, abrangência por município, plano e tetos; a réplica versionada das fontes principais dos cinco módulos; a execução periódica e o command |
| [registro-unificado.md](./registro-unificado.md) | `TGV-UNI` | Parte 2: a transferência, registro único dos cinco módulos, com as segmentações, a situação normalizada, o tipo de recebedor, os eventos da linha do tempo e o histórico campo a campo |
| [telas.md](./telas.md) | `TGV-TEL` | Parte 3: o explorador em Vue (lista com filtros, facetas e busca, linha do tempo com o Gantt de portfólio e dossiê), o JSON do v8 que o alimenta, a página de operador das coletas, o prazo calculado, a fonte e o acesso |
| [instrumento.md](./instrumento.md) | `TGV-INS` | Parte 4, lote 1: o instrumento dos cinco módulos (convênio, parceria, termo de adesão, plano de trabalho e termo de execução), a consulta em lote pelas chaves dos pais, a situação que segue a execução e a prestação de contas, e o prazo da prestação de contas nas telas |
| [metas.md](./metas.md) | `TGV-MET` | Parte 4, lote 2: metas e etapas dos cinco módulos, em cadeia de detalhes, como registros derivados da transferência; a tabela de metas no dossiê e o Gantt de segundo nível |
| [emendas.md](./emendas.md) | `TGV-EME` | Parte 4, lote 3: emendas parlamentares das discricionárias, das parcerias e das especiais, como registros derivados da transferência, os apoiadores das parcerias, o filtro de parlamentar pelas emendas e a tabela no dossiê |
| [justificativas.md](./justificativas.md) | `TGV-JUS` | Parte 4, lote 4: justificativas das propostas e análises e pareceres dos órgãos, como registros derivados da transferência, com CPF, e-mail e telefone mascarados na captura; as seções no dossiê |
| [programas.md](./programas.md) | `TGV-PRO` | Parte 4, lote 5: o programa federal de cada transferência, por fontes de referência, com o nome, o código e o objetivo do programa |
| [execucao-financeira.md](./execucao-financeira.md) | `TGV-FIN` | Parte 4, lote 6: empenhado, desembolsado, executado declarado e saldo em conta na transferência, e os lançamentos financeiros no dossiê |
| [paineis.md](./paineis.md) | `TGV-PAI` | Parte 5: a visão de painéis do explorador, com indicadores, evolução, repasse por módulo, Paretos e execução por ano, pelo componente de gráficos do design system |
| [programas-abertos.md](./programas-abertos.md) | `TGV-PAB` | Parte 6, primeiro item: os programas federais com prazo de proposta em curso a que o município monitorado poderia concorrer, por janela (voluntária, emenda e beneficiário específico) |
| [sala-de-situacao.md](./sala-de-situacao.md) | `TGV-SAL` | Parte 6, segundo item: a sala de situação em tela cheia, inspirada no painel do especialista, com abas, alertas, funil, concentração, diagnóstico e modo de apresentação, no design system do v8 |

## Por onde começar

- Para continuar a construção: o `roteiro.md` diz qual é a próxima parte. Cada parte tem uma
  mini-spec própria, escrita aqui, com prefixo próprio, antes do código.
- Para entender a fonte: a seção "Fonte" do `roteiro.md` e as fontes principais em `coleta.md`.

## Limites que valem para todas as specs

- As telas, a API do portal e o Gantt leem só o banco do portal, nunca a API do Transferegov na
  hora do acesso.
- Os dados só são gravados pela coleta: nenhum usuário cria, altera ou exclui registro do app.
- Nada é baixado sem um plano dentro dos tetos das settings (`roteiro.md`, TGV-ROT-014).
- O que vem da fonte nunca é sobrescrito sem guardar a versão anterior, e o que some da fonte é
  marcado como ausente, nunca apagado.
- Nenhum teste fala com a API real, exceto o teste de contrato, pedido explicitamente
  (`roteiro.md`, TGV-ROT-009).
