# Painelset: ativação das visões

Status: implementado, com PSET-ATV-003 a 006 observadas no comportamento anterior e mantidas
Última verificação: 2026-12-13 (branch `painelset-condicoes`, sobre o commit `1f07dfc3e`)
Código principal: `cmj/painelset/services/s_ativacao.py`, `cmj/painelset/tasks_function.py`,
`cmj/painelset/models.py`
Testes: `cmj/painelset/tests/test_ativacao.py`
Quando ler: Antes de criar condição nova para uma visão de painel ou de mexer na tarefa que troca a
visão no ar.

Um painel de evento tem várias visões e mostra uma por vez. Nos painéis de seleção automática, uma
tarefa do Celery escolhe a visão a cada segundo, pela regra que cada uma guarda em
`VisaoDePainel.config`, na chave `activates`. Esta spec define o formato da regra, o catálogo fechado
do que ela pode perguntar ao banco e onde isso é conferido.

## Escopo

- Serviço: `cmj/painelset/services/s_ativacao.py`. Os nomes `RegraDeAtivacao`,
  `InterpretadorDeAtivacao` e `CatalogoDeCondicoes` são os do desenho do bloco ao vivo no v8.
- Pontos de entrada: a tarefa `task_painelset_refresh_states`, que avalia; a API gerada
  (`/api/painelset/visaodepainel/`) e o admin do Django, que gravam.
- Legado tocado: só a avaliação da condição em `tasks_function.py`. A ordem das visões, a visão que
  fica no ar e a gravação do `active` não mudaram.

## Formato

```yaml
activates:
- activate:
    painelset__individuo__com_a_palavra:
      value: true
      func_exec:
        exists: true
    painelset__evento__cronometro__state:
      value: running
      func_exec:
        exists: true
```

| Condição | Valores de `value` |
| --- | --- |
| `painelset__evento__cronometro__state` | `stopped`, `running`, `paused`, `finished` |
| `painelset__individuo__com_a_palavra` | `true`, `false` |
| `sessao__expedientemateria__discussao_aberta` | `true`, `false` |
| `sessao__expedientemateria__votacao_aberta` | `true`, `false` |
| `sessao__ordemdia__discussao_aberta` | `true`, `false` |
| `sessao__ordemdia__votacao_aberta` | `true`, `false` |
| `sessao__sessaoplenaria__iniciada` | `true`, `false` |

| Função em `func_exec` | Argumento | Atendida quando |
| --- | --- | --- |
| `exists` | `true` ou `false` | existe, ou não existe, registro com o valor |
| `count` | inteiro a partir de zero | a quantidade de registros com o valor é a informada |

## Regras

### Avaliação

- PSET-ATV-001 [implementado] `activates` é uma lista de alternativas, e basta uma atendida. Cada
  alternativa é um objeto com a chave `activate`, e todas as condições dela são exigidas. Evidência:
  `cmj/painelset/services/s_ativacao.py:177-205`,
  `cmj/painelset/services/s_ativacao.py::InterpretadorDeAtivacao`.
- PSET-ATV-002 [implementado] Uma condição pergunta, por `exists` ou por `count`, sobre os registros
  que têm o valor informado. Com as duas funções, as duas são exigidas. Evidência:
  `cmj/painelset/services/s_ativacao.py:47-67`, `cmj/painelset/services/s_ativacao.py::Condicao`.
- PSET-ATV-003 [observado] A condição só enxerga os registros ligados ao evento, ao painel e à
  sessão plenária da visão: toda relação do model com um deles entra no filtro, sem que a
  configuração a cite. Evidência:
  `cmj/painelset/services/s_ativacao.py::RepositorioDeCondicoes.do_contexto`.
- PSET-ATV-004 [observado] Painel sem sessão plenária associada não restringe pela sessão: as
  condições da ordem do dia e das matérias do expediente enxergam os registros de qualquer sessão. A
  condição da própria sessão plenária continua presa ao painel e, sem sessão associada, não encontra
  registro. Evidência: `cmj/painelset/services/s_ativacao.py::RepositorioDeCondicoes.do_contexto`.
- PSET-ATV-005 [observado] Entre os painéis de seleção automática de eventos não encerrados, fica no
  ar a primeira visão, pela posição, cuja regra é atendida. Sem nenhuma, a última. Evidência:
  `cmj/painelset/tasks_function.py::task_refresh_states_from_visaodepainel_function`.
- PSET-ATV-006 [observado] A visão sem `activates` não é avaliada e conserva a situação que tinha,
  ativa ou não, a menos que uma visão anterior a ela entre no ar, o que a desativa. Se ela já estava
  ativa, pode ficar ativa junto com uma visão posterior. Evidência:
  `cmj/painelset/tasks_function.py::task_refresh_states_from_visaodepainel_function`.

### Catálogo

- PSET-ATV-010 [implementado] As condições e as funções são as das tabelas acima, e só elas. O
  catálogo cobre todos os painéis padrão. Uma condição nova entra no catálogo, por código, e não só
  na configuração. Evidência: `cmj/painelset/services/s_ativacao.py::CatalogoDeCondicoes`.
- PSET-ATV-011 [implementado] Na avaliação, a alternativa com uma condição, um valor, uma função ou
  um formato que o catálogo não aceita conta como não atendida, e nada é consultado por ela. As outras
  alternativas da visão, as outras visões e os outros painéis seguem avaliados. Evidência:
  `cmj/painelset/services/s_ativacao.py::Alternativa.atendida`,
  `cmj/painelset/services/s_ativacao.py::InterpretadorDeAtivacao.ler`,
  `cmj/painelset/services/s_ativacao.py::InterpretadorDeAtivacao._motivo_da_recusa`.
- PSET-ATV-012 [implementado] A recusa na avaliação deixa um aviso no log, com a visão e o motivo, no
  máximo um a cada 10 minutos por visão. O texto da configuração sai numa linha só e com tamanho
  limitado. Evidência: `cmj/painelset/services/s_ativacao.py::AvisoDeRecusa`,
  `cmj/painelset/services/s_ativacao.py::InterpretadorDeAtivacao._nome`.
- PSET-ATV-013 [implementado] Um erro ao avaliar uma alternativa vai para o log e conta como não
  atendida: não impede as outras. Evidência:
  `cmj/painelset/services/s_ativacao.py::InterpretadorDeAtivacao._avaliar`.

## Requisitos de segurança

- PSET-ATV-020 [implementado] A visão com condição fora do catálogo não é gravada: a API responde 400
  com o motivo no campo `config`, e o admin do Django mostra o erro no campo. A configuração sem
  condição é aceita. Item da varredura: 1. Evidência:
  `cmj/painelset/services/s_ativacao.py::ServicoDaVisaoDePainel`,
  `cmj/painelset/models.py::VisaoDePainel`, `cmj/painelset/models.py::VisaoDePainel.clean`.
- PSET-ATV-021 [implementado] A troca da visão no ar e a cópia de um painel não passam pela
  conferência da gravação, para uma configuração antiga não parar o painel durante a sessão. Nelas
  vale a recusa da avaliação (PSET-ATV-011). Item da varredura: 1. Evidência:
  `cmj/painelset/models.py::VisaoDePainel`, `cmj/painelset/models.py::Painel.copy`.

Itens 2 a 4 e 6 da varredura: a regra não serializa campos, não toca arquivos, não executa comandos e
não lê configuração. Item 5: o log leva só o texto da configuração, nunca dado consultado. Item 7: cada
condição custa uma consulta por função a cada segundo, e só grava regra quem tem a permissão do model.

## Riscos de segurança

Nenhum risco encontrado nos itens 1 a 7 (2026-12-13), no código que a capacidade toca.

## Dúvidas

Nenhuma em aberto. O catálogo fechado, conferido ao gravar e ao avaliar, foi aprovado pelo
responsável em 2026-12-13. Nesse dia, as 513 visões do banco usavam só as sete condições da tabela,
todas com `exists`.

## Fora do escopo

- As demais chaves de `config` e de `styles` da visão, do painel e dos widgets.
- O cronômetro, o corte de microfone e o envio às mesas de som.
- As telas do painel. Quando a API recusa a regra, o editor de visões do v6 mostra o motivo, como
  texto, na mensagem e no campo; o que foi digitado fica no campo, e a visão na tela segue com a
  configuração gravada (`_frontend/v6/src/modules/painelset/painel/editors/VisaoEditor.vue`).
