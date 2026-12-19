---
name: spec-legado
description: Extrai do código legado uma spec do comportamento atual de uma capacidade, com regras identificadas, evidências em arquivo e símbolo (ou linha), riscos de segurança e dúvidas para decisão humana. Use ao documentar um domínio existente em docs/specs ou antes de alterar um comportamento que ainda não tem spec. Para funcionalidade que ainda não existe, use spec-nova.
---

# Extrair spec do legado

Produza `docs/specs/<dominio>/<capacidade>.md` descrevendo o que o sistema faz hoje. O código prova
o comportamento, não a intenção: nunca apresente um comportamento observado como regra de negócio
aprovada.

Antes de começar, leia `docs/specs/README.md`: cabeçalho, marcadores, IDs, varredura de segurança,
severidade e regras de publicação valem aqui sem exceção.

## Limites

- Não altere código, testes, migrations ou dados.
- Documente uma capacidade por vez. Se o pedido for amplo, proponha o recorte antes de ler tudo.
- Não leia `.env` nem credenciais, e não consulte dados de produção.
- Não proponha refatoração na spec. Riscos e incoerências vão para `Dúvidas`, e os de segurança
  também para `Riscos de segurança`.
- Confirme falhas de segurança só no ambiente local e sem escrita. Nunca contra produção.

## Processo

1. Localize a definição central da capacidade: models, constantes e choices.
2. Procure **todos os pontos de escrita**, não só os óbvios: views, forms, API, signals, tasks,
   commands, outros apps e frontend. Neste projeto, confira também `sapl/`, `cmj/api/`,
   `_templates/v2018/` e os três frontends (`_frontend/v6`, `v8` e `v2018`).
3. Procure quem lê o estado e toma decisões com ele: permissões, filtros, relatórios e cálculos.
4. Aplique a varredura de segurança de `docs/specs/README.md` aos pontos encontrados nos passos 2
   e 3.
5. Leia cada trecho com a indentação original antes de concluir. `return`, `else` e blocos aninhados
   mudam a regra.
6. Quando a leitura for ambígua, confirme com uma verificação sem escrita, como inspecionar o SQL de
   um queryset ou os campos de um serializer.
7. Procure testes existentes e registre se a regra está coberta.
8. Escreva a spec e confira se toda evidência citada continua correta. No Python ela cita o
   símbolo (`arquivo.py::Classe.metodo`); nos demais arquivos, a linha (`arquivo.html:12`).
9. Rode `python manage.py specs_check --spec <arquivo da spec>` e resolva todos os achados. A spec
   só está pronta sem achados. No branch de uma spec com risco `-SEG-`, o achado `SPEC-SEG` de
   "risco no master" não aparece. Se aparecer, você está no `master`, e a spec não pode ficar lá.

Spec com risco Crítico ou Alto em aberto segue a seção `Publicação` de `docs/specs/README.md`
(branch local, sem push, aviso imediato de Crítico). Isso vale também para quem escrever o teste da
correção: esta skill não altera testes.

## Com ultracode

Esta seção vale só quando uma mensagem do sistema confirmar que o ultracode está ligado. Sem essa
confirmação, ignore-a e não use workflow. Se o estado mudar no meio da tarefa, siga a confirmação
mais recente. Pergunta ou conversa não abre workflow, mesmo com o ultracode ligado.

- Se o pedido for amplo, o recorte é proposto ao usuário antes do primeiro workflow.
- Passos 2 a 4: um workflow de levantamento, com agentes que procuram por caminhos diferentes (por
  camada, pelo nome dos campos e choices, pelas permissões) e devolvem achados com
  `arquivo.py::simbolo`, ou `arquivo:linha` fora do Python.
- Passos 5 a 7: cada regra e cada risco candidato passa por agentes independentes que tentam
  refutá-lo lendo o trecho com a indentação original. Fica o que a maioria não refuta.
- A spec é escrita fora do workflow, num passo só, assim como os passos 8 e 9.
- Risco Crítico confirmado dentro do workflow: o script o registra com `log()` no momento da
  confirmação, e ele é o primeiro assunto com o usuário quando o workflow terminar.
- Não conte com esta skill nem com as memórias nos agentes. O prompt de cada um diz: só leitura
  (sem editar arquivo, `git add` ou commit); sem `pytest`; não ler `.env` nem credenciais; banco de
  desenvolvimento só com `PGOPTIONS="-c default_transaction_read_only=on"`; nada contra produção;
  não varrer o volume de mídia.

## Formato

Cabeçalho conforme `docs/specs/README.md`, com `Status: observado` e o `Quando ler:` preenchido
(uma frase que começa por "Antes de" ou "Ao" e diz quando abrir a spec).

```markdown
## Escopo
## Regras
- PREFIXO-001 [observado] Regra em uma frase. Evidência: `arquivo.py::Classe.metodo`.
## Riscos de segurança
- PREFIXO-SEG-001 [Crítica] [observado] ... (formato completo em docs/specs/README.md)
## Dúvidas
- D1. Fato observado, risco concreto e pergunta a decidir.
## Fora do escopo
```

## Ao terminar

Informe primeiro os riscos Críticos e Altos, depois as dúvidas que exigem decisão, das de maior
risco para as de menor.
