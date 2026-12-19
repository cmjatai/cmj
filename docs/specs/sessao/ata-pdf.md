# Sessão: diagramação do PDF da ata eletrônica

Status: implementado
Última verificação: 2026-12-15 (branch `sessao-ata-pdf-quebra`, sobre o commit `78ab3cbcb`)
Código principal: `cmj/core/services/s_html_para_pdf.py`, `cmj/mixins.py`,
`sapl/sessao/views/resumos.py`
Testes: `sapl/sessao/tests/test_ata_pdf.py`
Quando ler: Antes de mexer na diagramação do PDF da ata eletrônica ou no HTML que vai para o
WeasyPrint.

Como o HTML da ata eletrônica (`/sessao/<pk>/ata_eletronica.pdf`) é ajustado antes de o WeasyPrint
gerar o PDF, para que nenhuma linha seja interrompida no meio do parágrafo.

## Escopo

Só a diagramação do texto corrido da ata. O conteúdo e a ordem dos blocos (`blocos_ata/`,
`ResumoOrdenacao`) não são descritos aqui.

## Contexto

O WeasyPrint (verificado na 70.0) quebra a linha logo depois da primeira palavra quando o resto de
um trecho de texto só passa da largura da linha pelo espaço final, e o trecho é seguido de uma tag:
abertura ou fechamento de `<b>` e `<strong>`, ou `<br>`. Os blocos da ata juntam texto digitado e
negritos separados por quebras de linha do template, e cada separação vira esse espaço final. O
ponto em que a quebra aparece muda com o texto anterior: qualquer edição desloca as linhas. Verificado
com a ata da sessão 1431 do banco de dev, que tinha "agradeceu" sozinho numa linha, e com um
parágrafo mínimo em `sapl/sessao/tests/test_ata_pdf.py`.

## Regras

- SESSAO-ATA-001 [implementado] O PDF da ata não interrompe uma linha no meio do parágrafo: a view
  passa o HTML pelo ajuste de espaços (SESSAO-ATA-002) antes de gerar o PDF. O
  `PdfOutputMixin` aplica, em ordem, as Strategies de `ajustes_do_html`, vazio por padrão, e a ata
  liga o `EspacosJuntoDasTags`. Evidência: `sapl/sessao/views/resumos.py::ResumoAtaPdfView`,
  `cmj/mixins.py::PdfOutputMixin`, `cmj/mixins.py::PdfOutputMixin.render_to_response`.
- SESSAO-ATA-002 [implementado] O ajuste muda só a posição do espaço, nunca o texto visível. O
  espaço antes do fechamento de uma tag de texto (`b`, `strong`, `i`, `em`, `span`, `a` e afins)
  passa para depois dele; o espaço antes da abertura passa para dentro dela; o espaço antes de
  `<br>` sai. Conta só o espaço que o HTML junta num só (espaço, tabulação e quebra de linha); o
  `&nbsp;` fica onde está. Evidência: `cmj/core/services/s_html_para_pdf.py::EspacosJuntoDasTags`,
  `cmj/core/services/s_html_para_pdf.py::EspacosJuntoDasTags.aplicar`.

## Riscos de segurança

Nenhum risco encontrado nos itens 1 a 7 (2026-12-15): o ajuste só reposiciona espaços no HTML já
renderizado e não muda o que a rota entrega nem quem a alcança. Fora do recorte: a rota do PDF é
pública e gera o PDF a cada requisição (`sapl/sessao/urls.py::urlpatterns`).

## Dúvidas

Nenhuma.
