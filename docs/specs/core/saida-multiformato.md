# Core: saída em vários formatos (`MultiFormatOutputMixin`)

Status: observado e implementado (as regras `[observado]` são do legado e não mudaram; as
`[implementado]` foram decididas em 2026-12-03 e têm teste)
Última verificação: 2026-12-15 (CORE-MFO-034 e 035, no branch `loa-prestacao-xlsx`); o restante,
2026-12-03 (commit `f860710a7`, mais as mudanças desta spec)
Código principal: `cmj/mixins.py`, `cmj/core/services/s_exportacao.py`,
`_templates/v2018/crud/format_options.html`, `_templates/v2018/crud/gate.html`,
`_templates/v2018/relatorios/pdf/json_to_pdf.html`
Testes: `cmj/core/tests/test_saida_multiformato.py`
Quando ler: Antes de mexer na exportação CSV, XLSX, JSON ou PDF das listas e pesquisas
(`MultiFormatOutputMixin`).

O `MultiFormatOutputMixin` acrescenta a uma tela de lista ou de pesquisa a exportação do resultado
filtrado em CSV, XLSX, JSON e PDF. A tela declara os formatos, os campos de cada formato e, se
quiser, ganchos por campo; o mixin cuida do pedido, da verificação de quem exporta e da geração
dos arquivos. Esta spec descreve o mixin e só os pontos das telas que dependem dele.

## Escopo

- **Mixin:** `MultiFormatOutputMixin` (`cmj/mixins.py:784-1106`), porta de entrada das telas, com
  dois caminhos: `dispatch` e `render_to_response`, para views do Django (`ListView`,
  `FilterView`, `TemplateView`), e `create_response`, para as `SearchView` do Haystack, que não têm
  `dispatch`.
- **Serviço:** `cmj/core/services/s_exportacao.py`, com as peças que o mixin monta:
  - `Celula`, `Cabecalho`, `Relatorio` e `PedidoDeExportacao` (Value Objects);
  - `MontadorDoRelatorio` (Builder);
  - `PoliticaDeExportacao` e `ProtecaoContraFormula` (Strategy);
  - `VerificacaoRecaptcha`, com `VerificacaoDispensada` como Null Object;
  - os geradores `GeradorCsv`, `GeradorXlsx`, `GeradorJson` e `GeradorPdf`, sobre a base
    `GeradorDeArquivo` (Template Method).

  A tela troca a política, a verificação e o nome do arquivo em `get_exportacao_politica`,
  `get_exportacao_verificacao` e `get_exportacao_nome` (`cmj/mixins.py::MultiFormatOutputMixin`);
  liga a página de escolha do formato com `exportacao_com_escolha` e aceita parâmetros antigos como
  pedido de um formato em `exportacao_apelidos` (`cmj/mixins.py::MultiFormatOutputMixin`).
- **Templates:** os botões de exportação (`crud/format_options.html`), a página de verificação e
  de escolha do formato (`crud/gate.html`, comum a outras telas) e o PDF genérico (`relatorios/pdf/json_to_pdf.html`).
- **Configuração:** `EXPORTACAO_PDF_MAX_ITEMS`
  (`cmj/settings/project.py::EXPORTACAO_PDF_MAX_ITEMS`).
- **Quem usa (só como origem das evidências):** `MateriaLegislativaPesquisaView`
  (`sapl/materia/views.py::MateriaLegislativaPesquisaView.get_filterset_kwargs`),
  `NormaDestaquesView` e `NormaPesquisaView` (`sapl/norma/views.py::NormaDestaquesView`,
  `sapl/norma/views.py::NormaPesquisaView`), `RegistroVotacaoFilterView` e
  `PesquisarSessaoPlenariaView` (`sapl/sessao/filterviews.py::RegistroVotacaoFilterView`,
  `sapl/sessao/filterviews.py::PesquisarSessaoPlenariaView`),
  `DocumentoAdministrativoCrud.ListView`, uma `TemplateView` com CSV, XLSX, JSON e PDF e o apelido
  `relatorio` para o PDF (`sapl/protocoloadm/views.py::DocumentoAdministrativoCrud.ListView`,
  `sapl/protocoloadm/views.py::DocumentoAdministrativoCrud.ListView`) e, no Haystack,
  `MateriaSearchView` e `NormaSearchView` (`cmj/search/views.py::MateriaSearchView`,
  `cmj/search/views.py::NormaSearchView`).

## Regras

### Formatos e pedido

- CORE-MFO-001 [observado] Os formatos aceitos são os de `formats_export`, por padrão CSV, XLSX e
  JSON. O PDF só existe na view que o acrescenta. Evidência:
  `cmj/mixins.py::MultiFormatOutputMixin`, `cmj/search/views.py::MateriaSearchView`,
  `sapl/sessao/filterviews.py::RegistroVotacaoFilterView`.
- CORE-MFO-002 [implementado] O formato vem do parâmetro `format` do corpo do POST ou, sem ele, da
  query string, que é onde fica depois da página de verificação. A tela lê o formato pedido por
  `formato_da_exportacao()`. Sem formato, a view responde a página de sempre, com `formats_export`
  no contexto. Evidência: `cmj/core/services/s_exportacao.py::PedidoDeExportacao`,
  `cmj/mixins.py::MultiFormatOutputMixin`. Teste:
  `test_formato_vem_do_post_e_depois_da_query_string`.
- CORE-MFO-003 [implementado] Formato fora de `formats_export` volta à tela, no mesmo endereço sem o
  `format`, com a mensagem "Formato de exportação inválido.". Evidência:
  `cmj/mixins.py::MultiFormatOutputMixin`,
  `cmj/mixins.py::MultiFormatOutputMixin.render_to_response`. Teste:
  `test_formato_invalido_volta_a_tela_com_mensagem`.
- CORE-MFO-031 [implementado] A tela pode aceitar parâmetros antigos da query string como pedido de
  um formato, em `exportacao_apelidos` (por exemplo, `{"pdf": "pdf"}` faz `?pdf` valer como
  `format=pdf`). O `format` explícito vem antes do apelido. O pedido pelo apelido passa pela mesma
  verificação, e o apelido sai do endereço de retorno como o `format`. Sem apelidos, nada muda.
  Evidência: `cmj/core/services/s_exportacao.py::PedidoDeExportacao.da_requisicao`,
  `cmj/mixins.py::MultiFormatOutputMixin`,
  `cmj/mixins.py::MultiFormatOutputMixin.get_exportacao_nome`. Testes:
  `test_apelido_pede_o_formato_e_sai_do_endereco_de_retorno`,
  `test_apelido_passa_pela_verificacao_como_o_formato`.
- CORE-MFO-004 [observado] O formato escolhido chama o método `render_to_<formato>` da view, que
  pode ser substituído ou acrescentado por ela. Evidência:
  `cmj/mixins.py::MultiFormatOutputMixin.create_response`,
  `cmj/mixins.py::MultiFormatOutputMixin.render_to_response`.
- CORE-MFO-005 [observado] Sem `title` no contexto, o relatório recebe "Relatório - " seguido do
  nome plural do model. Evidência: `cmj/mixins.py::MultiFormatOutputMixin.create_response`,
  `cmj/mixins.py::MultiFormatOutputMixin._exportacao_acima_do_teto`.

### Verificação de quem exporta

- CORE-MFO-025 [implementado] Quem não tem a permissão `list_` do model, anônimo incluído, passa por
  uma página de verificação reCAPTCHA antes de qualquer formato; é o mesmo critério do `get_all` da
  API. O pedido com `format` recebe a página, que envia um POST ao mesmo endereço, com os filtros e
  o formato na query string. Com a verificação aceita, sai o arquivo; recusada ou sem resposta, a
  página volta com "Ocorreu um erro na validação do reCAPTCHA." ou "Verificação do reCAPTCHA não
  efetuada.". Quem tem a permissão exporta direto. Em desenvolvimento (`DEBUG`) a verificação é
  dispensada, como no `GoogleRecapthaViewMixin`. Vale também para o Haystack. Evidência:
  `cmj/mixins.py::MultiFormatOutputMixin`, `cmj/mixins.py::MultiFormatOutputMixin.create_response`,
  `cmj/core/services/s_exportacao.py:417-483`. Testes:
  `test_anonimo_recebe_a_pagina_de_verificacao`,
  `test_anonimo_com_recaptcha_recusado_volta_a_pagina_com_erro`,
  `test_anonimo_com_recaptcha_aceito_recebe_o_arquivo`,
  `test_quem_pode_listar_o_model_exporta_sem_verificacao`,
  `test_em_desenvolvimento_a_verificacao_e_dispensada`,
  `test_busca_do_haystack_tambem_passa_pela_verificacao`.
- CORE-MFO-026 [implementado] A página de verificação é a `crud/gate.html`, com o título
  `Exportar <nome plural do model> em <FORMATO>`, o botão `Baixar <FORMATO>` e o "Retornar" para a
  tela sem o `format`. Como o download não troca a página, ela avisa que o arquivo está sendo
  gerado e reinicia o reCAPTCHA, que vale uma vez só, para a pessoa poder baixar de novo. As outras
  telas que usam o template não mudam. Evidência: `cmj/mixins.py::MultiFormatOutputMixin`,
  `_templates/v2018/crud/gate.html:76-81`, `_templates/v2018/crud/gate.html:90-111`. Teste:
  `test_pagina_de_verificacao_nomeia_o_formato_e_volta_a_tela`.
- CORE-MFO-027 [implementado] Nas views do Django, o formato e a verificação são conferidos no
  `dispatch` do mixin, antes do método da view. Depois disso, o restante da cadeia de `dispatch`
  segue, com as permissões checadas ali. O POST aceito vai para o `get` da view, de modo que o
  `get` próprio de uma tela também roda. O POST sem `format` segue para o `post` da view ou, sem
  ele, responde 405. A verificação acontece uma vez só por pedido. Evidência:
  `cmj/mixins.py::MultiFormatOutputMixin`,
  `cmj/mixins.py::MultiFormatOutputMixin.render_to_response`. Testes:
  `test_exportacao_verificada_passa_pelo_get_da_view`,
  `test_exportacao_verificada_nao_pula_a_permissao_da_view`,
  `test_post_sem_formato_numa_view_sem_post_responde_405`.

- CORE-MFO-032 [implementado] Com `exportacao_com_escolha`, o GET com `?exportar` e sem formato abre
  a página de escolha (`crud/gate.html`), com o título `Exportar <nome plural do model>`, um botão
  por formato de `formats_export`, na mesma ordem, e o "Retornar" para a tela sem `exportar`. O
  botão envia o formato no corpo do POST (`format`), para o mesmo endereço, com os filtros na query
  string. Quem precisa de verificação (CORE-MFO-025) vê o reCAPTCHA na página, e a recusa volta à
  mesma página de escolha, com o erro; quem não precisa, ou em desenvolvimento (`DEBUG`), vê a
  página sem o reCAPTCHA e sem carregar o script do Google. Os botões ficam lado a lado, separados
  por 1 pixel em branco (`_templates/v2018/crud/gate.html:6-9`). Tela sem `exportacao_com_escolha`
  ignora o `exportar`. Evidência: `cmj/mixins.py::MultiFormatOutputMixin`,
  `_templates/v2018/crud/gate.html:9-11`, `_templates/v2018/crud/gate.html:46-52`,
  `_templates/v2018/crud/gate.html:59-68`. Testes:
  `test_pagina_de_escolha_tem_um_botao_por_formato_e_o_recaptcha`,
  `test_pagina_de_escolha_sem_recaptcha_para_quem_pode_listar`,
  `test_escolha_com_recaptcha_aceito_gera_o_formato_do_botao`,
  `test_escolha_com_recaptcha_recusado_volta_a_escolha_com_erro`,
  `test_tela_sem_escolha_ignora_o_parametro_exportar`.

- CORE-MFO-034 [implementado] Na página de escolha, cada botão tem o rótulo que a tela dá ao formato
  em `exportacao_rotulos`, ou, sem ele, o formato em maiúsculas. O valor enviado no `format`
  continua sendo o formato. Com isso, um formato que não é arquivo, como o relatório para impressão
  da prestação de contas da LOA (LOA-PCT-073), pode ter um rótulo próprio. Evidência:
  `cmj/mixins.py::MultiFormatOutputMixin`,
  `cmj/mixins.py::MultiFormatOutputMixin._pagina_de_exportacao`. Teste:
  `test_rotulo_do_botao_e_o_da_tela_ou_o_formato_em_maiusculas`.
- CORE-MFO-035 [implementado] O título da página de escolha vem de `get_exportacao_titulo()`, que a
  tela pode substituir; o padrão é `Exportar <nome plural do model>` (CORE-MFO-032). Evidência:
  `cmj/mixins.py::MultiFormatOutputMixin`,
  `cmj/mixins.py::MultiFormatOutputMixin._pagina_de_exportacao`. Teste:
  `test_titulo_da_pagina_de_escolha_vem_de_get_exportacao_titulo`.
- CORE-MFO-036 [implementado] A tela pode declarar, em `exportacao_formatos_de_pagina`, os formatos
  que trocam a página em vez de baixar um arquivo, como o relatório para impressão da prestação de
  contas da LOA (LOA-PCT-073). O botão desses formatos sai marcado (`data-pagina`), e o envio por
  ele não mostra o aviso de download nem reinicia o reCAPTCHA (CORE-MFO-026). Sem a declaração, nada
  muda. Evidência: `cmj/mixins.py::MultiFormatOutputMixin`,
  `cmj/mixins.py::MultiFormatOutputMixin._pagina_de_exportacao`,
  `_templates/v2018/crud/gate.html:63`, `_templates/v2018/crud/gate.html:94-102`. Teste:
  `test_botao_de_formato_que_troca_a_pagina_nao_avisa_de_download`.
- CORE-MFO-037 [implementado] No XLSX, a `Planilha` pode declarar em `hiperlinks` os campos cujo
  link da célula vira hiperlink, com o valor da célula como texto. Só links `http` e `https` viram
  hiperlink; outro esquema, ou o link que o Excel recusa (longo demais ou acima do limite de links
  da aba), sai como texto. Sem a declaração, o link da célula continua de fora do XLSX, e as URLs
  dentro de textos nunca viram link (CORE-MFO-014). Evidência:
  `cmj/core/services/s_exportacao.py::Planilha`, `cmj/core/services/s_exportacao.py::GeradorXlsx`.
  Teste: `test_xlsx_grava_hiperlink_so_nos_campos_da_planilha_e_so_http`.

### Conjunto exportado

- CORE-MFO-006 [implementado] Nas views do Django, a exportação desfaz a paginação: o
  `render_to_<formato>` e o teto do PDF recebem uma cópia do contexto em que `object_list` (e cada
  lista de `multi_object_list`) é uma nova consulta sem o fatiamento, e sai o resultado filtrado
  inteiro, mesmo que a tela já tenha lido a página antes, como fazem as telas do CRUD. O contexto
  da tela continua com a página, para quem voltar a ela num erro. No CSV, no XLSX e no JSON o
  mixin não põe limite de linhas (a tela pode ter o seu). Evidência:
  `cmj/mixins.py::MultiFormatOutputMixin.render_to_response`,
  `cmj/mixins.py::MultiFormatOutputMixin`. Testes: `test_exportacao_desfaz_a_paginacao`,
  `test_pagina_ja_lida_exporta_tudo_e_conta_tudo_no_teto`.
- CORE-MFO-029 [implementado] Para quem não tem a permissão `list_` do model, o PDF tem teto de
  linhas: `EXPORTACAO_PDF_MAX_ITEMS`, 1.000 por padrão. Acima dele, a tela volta sem o `format`,
  com o aviso "O resultado passa de N registros, o máximo para exportar em PDF. Refine a
  pesquisa ou exporte em CSV, XLSX ou JSON.", em que N é o teto. A contagem para no primeiro registro acima do teto.
  O valor veio de uma medição local do PDF genérico: 2.000 linhas levaram 9,6 s e cerca de 460 MiB
  no processo; 500 linhas, 2,5 s e 320 MiB. Evidência: `cmj/settings/project.py:46-48`,
  `cmj/core/services/s_exportacao.py::PoliticaDeExportacao.passa_do_teto`,
  `cmj/mixins.py::MultiFormatOutputMixin`. Testes: `test_pdf_acima_do_teto_volta_a_tela_com_aviso`,
  `test_teto_vale_so_para_o_pdf_e_para_quem_nao_pode_listar`,
  `test_pagina_ja_lida_exporta_tudo_e_conta_tudo_no_teto`.
- CORE-MFO-007 [observado] `multi_object_list` só serve para desfazer a paginação: os geradores leem
  apenas `context["object_list"]`. Evidência: `cmj/mixins.py::MultiFormatOutputMixin`.
- CORE-MFO-008 [implementado] Nas `SearchView` do Haystack, a exportação reúne o `pk` de todos os
  resultados, consulta o model por `id__in` e mantém nas linhas a ordem da busca. Evidência:
  `cmj/mixins.py::MultiFormatOutputMixin.create_response`,
  `cmj/core/services/s_exportacao.py::MontadorDoRelatorio.linhas`. Teste:
  `test_busca_do_haystack_exporta_na_ordem_dos_resultados`.

### Colunas e células

- CORE-MFO-009 [observado] As colunas de cada formato são os nomes em `fields_report[<formato>]`.
  Com `queryset_values_for_formats[<formato>]` verdadeiro (padrão nos quatro), a lista passa por
  `values(*campos)`, e então todo nome da lista, mesmo o que tem gancho, precisa ser aceito pelo
  `values()`. Evidência: `cmj/mixins.py::MultiFormatOutputMixin`,
  `cmj/core/services/s_exportacao.py::MontadorDoRelatorio._itens`.
- CORE-MFO-010 [implementado] Cada célula tem valor, link e classe css. O método `hook_<campo>(obj)`
  da view tem precedência: tupla é `(valor, link, classe)`, lista é uma célula de vários valores,
  qualquer outro retorno é o valor. Sem gancho, o valor vem da chave do dicionário (com
  `values()`) ou do caminho de atributos separado por `__`, e um gerenciador de relação múltipla
  vira os itens unidos por " - ". Evidência: `cmj/core/services/s_exportacao.py::Celula`,
  `cmj/core/services/s_exportacao.py::MontadorDoRelatorio`. Teste:
  `test_gancho_tupla_lista_ou_valor_e_caminho_de_atributos`.
- CORE-MFO-023 [implementado] No caminho de atributos, um passo vazio (como `tipo__sigla` com
  `tipo` nulo, ou relação reversa inexistente) dá célula vazia. Evidência:
  `cmj/core/services/s_exportacao.py::MontadorDoRelatorio._valor_do_caminho`. Teste:
  `test_passo_vazio_no_caminho_da_celula_vazia`.
- CORE-MFO-011 [implementado] O cabeçalho vem de `hook_header_<campo>()`: tupla é
  `(rótulo, classe)`, texto é o rótulo inteiro. Sem gancho, vêm os `verbose_name` do caminho unidos
  por "/"; o prefixo `object__` é ignorado, e a relação sem `verbose_name` próprio usa o nome plural
  do model relacionado. Evidência: `cmj/core/services/s_exportacao.py:76-84`,
  `cmj/core/services/s_exportacao.py::MontadorDoRelatorio.cabecalhos`,
  `cmj/core/services/s_exportacao.py::MontadorDoRelatorio._rotulo_do_caminho`. Teste:
  `test_cabecalho_do_gancho_e_do_model`.
- CORE-MFO-021 [implementado] O mesmo cabeçalho sai em todos os formatos; o rótulo de um gancho em
  texto sai inteiro também no XLSX. Evidência:
  `cmj/core/services/s_exportacao.py::GeradorXlsx._escrever_planilha`. Teste:
  `test_cabecalho_em_texto_sai_inteiro_no_xlsx`.
- CORE-MFO-015 [implementado] As linhas do mesmo registro (mesmo `pk`), que o `values()` repete
  quando um campo atravessa uma relação múltipla, viram uma linha só, em qualquer posição da lista.
  A coluna com valores diferentes passa a ter a lista deles, sem repetição e sem os vazios: no CSV e
  no XLSX, um valor por linha dentro da célula; no JSON e no PDF, uma lista. A linha sem chave de
  registro não é juntada. Evidência: `cmj/core/services/s_exportacao.py::Celula.juntar`,
  `cmj/core/services/s_exportacao.py::MontadorDoRelatorio`,
  `cmj/core/services/s_exportacao.py::GeradorDePlanilha`. Testes:
  `test_linhas_do_mesmo_registro_viram_uma_em_qualquer_posicao`,
  `test_relacao_multipla_sai_numa_celula_em_todos_os_formatos`.
- CORE-MFO-016 [implementado] Cada formato tem tantas colunas quantos são os campos de
  `fields_report`, inclusive o relatório de uma coluna só. Evidência:
  `cmj/core/services/s_exportacao.py::GeradorCsv.conteudo`,
  `cmj/core/services/s_exportacao.py::GeradorXlsx._escrever_planilha`. Teste:
  `test_relatorio_de_uma_coluna_sai_com_uma_coluna`.

### Geradores

- CORE-MFO-012 [implementado] O JSON é `{"headers": {campo: [rótulo, classe]}, "results": [[[valor,
  link, classe], ...], ...]}`, anexo `portalcmj_<nome da rota>.json` (`portalcmj_relatorio.json`
  quando a requisição não tem rota). O mesmo dicionário fica em `context["json_results"]`, que o
  PDF usa. Evidência: `cmj/core/services/s_exportacao.py::Relatorio.como_json`,
  `cmj/core/services/s_exportacao.py::GeradorJson`, `cmj/mixins.py::MultiFormatOutputMixin`. Teste:
  `test_json_traz_cabecalhos_e_celulas`.
- CORE-MFO-013 [implementado] O CSV usa `;` como separador, aspas em todo valor não numérico e a
  linha de cabeçalho primeiro; anexo `portalcmj_<nome da rota>.csv`. Texto que começa com `=`, `+`,
  `-`, `@`, tabulação ou retorno de carro ganha um apóstrofo no início, para a planilha não o ler
  como fórmula; números saem como números. Evidência:
  `cmj/core/services/s_exportacao.py::ProtecaoContraFormula`,
  `cmj/core/services/s_exportacao.py::GeradorCsv`. Teste:
  `test_csv_neutraliza_formula_e_mantem_numeros`.
- CORE-MFO-014 [implementado] O XLSX é montado em memória numa planilha só, com o cabeçalho em
  negrito e a largura das colunas ajustada ao conteúdo. Todo texto é gravado como texto, nunca como
  fórmula ou link; anexo `portalcmj_<nome da rota>.xlsx`. Evidência:
  `cmj/core/services/s_exportacao.py::GeradorXlsx`. Teste:
  `test_xlsx_grava_texto_como_texto_numa_planilha_so`.
- CORE-MFO-022 [implementado] No XLSX, número sai como número, data com o formato `dd/mm/aaaa`,
  data e hora com `dd/mm/aaaa hh:mm` no horário local, e hora com `hh:mm`. Célula vazia fica em
  branco, e valor de outro tipo é gravado como texto. Evidência:
  `cmj/core/services/s_exportacao.py::GeradorXlsx`,
  `cmj/core/services/s_exportacao.py::GeradorXlsx._escrever`. Teste:
  `test_xlsx_formata_datas_e_grava_tipo_desconhecido_como_texto`.
- CORE-MFO-033 [implementado] O gerador de XLSX aceita, no lugar de um relatório, uma lista de
  planilhas (`Planilha`), cada uma com o nome da aba, o relatório e o formato de número de cada
  coluna, por campo (como `#,##0.00`). As regras da CORE-MFO-014 e 022 valem em cada aba, e o
  número da coluna com formato sai com ele. A tela usa isso no próprio `render_to_xlsx`; o
  `render_to_xlsx` padrão continua gerando uma planilha só. Evidência:
  `cmj/core/services/s_exportacao.py::Planilha`, `cmj/core/services/s_exportacao.py::GeradorXlsx`,
  `cmj/core/services/s_exportacao.py::GeradorXlsx._escrever`. Teste:
  `test_xlsx_com_varias_planilhas_e_formato_de_numero_por_coluna`.
- CORE-MFO-017 [implementado] O PDF monta o JSON de `fields_report["pdf"]` e o renderiza no primeiro
  template que existir entre `relatorios/pdf/<ClasseDaView>_pdf.html` e
  `relatorios/pdf/json_to_pdf.html`, com WeasyPrint (`make_pdf`) e a base de endereços da
  LOA-LST-086; abre no navegador (`inline`), com o nome `portalcmj_<nome da rota>.pdf`. Evidência:
  `cmj/mixins.py::MultiFormatOutputMixin`, `cmj/core/services/s_exportacao.py::GeradorPdf`. Testes:
  `test_pdf_abre_no_navegador_com_o_nome_da_rota`,
  `test_pdf_usa_o_template_proprio_da_view_antes_do_generico`.
- CORE-MFO-018 [implementado] O `json_to_pdf.html` monta uma tabela com o cabeçalho e uma linha por
  registro. Todo valor sai escapado, salvo o que o gancho da view marcou como seguro
  (`format_html`). A célula com link vira `<a>`, a célula de vários valores vira uma lista de
  itens, e o valor nulo sai vazio. Evidência:
  `_templates/v2018/relatorios/pdf/json_to_pdf.html:44-74`. Teste:
  `test_pdf_generico_escapa_os_valores_e_aceita_marcacao_do_gancho`.
- CORE-MFO-019 [implementado] Toda resposta exportada leva `Cache-Control: no-cache`,
  `Pragma: no-cache` e `Expires: 0`. Evidência:
  `cmj/core/services/s_exportacao.py::GeradorDeArquivo.responder`. Teste:
  `test_arquivo_exportado_nao_vai_para_cache`.

### Botões

- CORE-MFO-020 [implementado] O bloco "Exportar" de `crud/format_options.html` mostra um botão para
  cada formato de `formats_export`, desde que o contexto traga `url_reverse`. Cada botão é um link
  GET para a rota com `?format=<formato>` e os filtros de `filter_url`, marcado com
  `rel="nofollow"` para os robôs de busca não o seguirem. Evidência:
  `_templates/v2018/crud/format_options.html:7-22`. Teste:
  `test_botoes_de_exportacao_nao_sao_seguidos_por_robos`.

### Telas que usam o mixin

- CORE-MFO-024 [implementado] Na pesquisa de matérias e na de normas do Haystack, os ganchos do PDF
  montam a epígrafe com link, a ementa e os nomes dos autores com `format_html`: os textos saem
  escapados, e só a marcação do gancho passa. Evidência: `cmj/search/views.py::MateriaSearchView`,
  `cmj/search/views.py::NormaSearchView.hook_epigrafe_ementa`. Testes:
  `test_ganchos_do_pdf_da_busca_escapam_os_textos`,
  `test_autores_do_pdf_da_busca_de_materias_saem_escapados`.
- CORE-MFO-030 [implementado] No PDF da pesquisa de matérias do Haystack, os filtros aplicados são os
  da página, montados pelo `InfoFilterMixin`, que escapa rótulos e valores. Evidência:
  `cmj/search/views.py::MateriaSearchView.render_to_pdf`,
  `cmj/search/views.py::InfoFilterMixin._infofilter_item`. Teste:
  `test_filtros_do_pdf_da_busca_de_materias_saem_escapados`.
- CORE-MFO-028 [implementado] A pesquisa de votações lê o formato por `formato_da_exportacao()`, e
  a exigência de filtrar por ano para gerar o PDF continua valendo depois da página de verificação.
  Evidência: `sapl/sessao/filterviews.py::RegistroVotacaoFilterView.get_context_data`. Teste:
  `test_pdf_de_votacoes_exige_ano_tambem_depois_da_verificacao`.

## Riscos de segurança

Varredura dos itens 1 a 7 em 2026-12-03, sobre o mixin, o serviço, os três templates e o que o PDF
alcança. A verificação local usou o banco de desenvolvimento em somente leitura e um servidor HTTP
de teste na própria máquina; nada foi gravado.

Nenhum risco aberto. Item 1: a verificação e o teto do PDF valem para quem não tem a permissão
`list_` do model (CORE-MFO-025 e 029), e o POST aceito não pula as permissões da view
(CORE-MFO-027). Item 3: o PDF só busca `data:` e recursos do próprio portal (LOA-LST-082). Item 4:
o formato só chama `render_to_<formato>` de `formats_export` (CORE-MFO-003), e o texto exportado
não vira fórmula (CORE-MFO-013 e 014) nem marcação no PDF (CORE-MFO-018, 024 e 030). Item 7: o
PDF, o formato caro, tem teto (CORE-MFO-029).

## Dúvidas

Todas resolvidas em 2026-12-03, na recomendação.

- D2. Resolvida: CORE-MFO-015.
- D3. Resolvida: CORE-MFO-003.
- D4. Resolvida: CORE-MFO-016.
- D6. Resolvida: CORE-MFO-008.
- D8. Resolvida: CORE-MFO-021, CORE-MFO-022 e CORE-MFO-023.
- D9. Resolvida: CORE-MFO-017 (nome `portalcmj_<nome da rota>.pdf`).

## Fora do escopo

- O comportamento de cada tela que usa o mixin (filtros, permissões, campos e ganchos próprios),
  salvo as regras CORE-MFO-024, 028 e 030. O limite próprio de 5.000 registros da pesquisa de
  matérias no JSON e no PDF (`cmj/search/views.py::MateriaSearchView.to_json`) é da tela.
- `PdfOutputMixin` e `GoogleRecapthaViewMixin`, que ficam no mesmo arquivo.
- `make_pdf`, `pdf_base_url` e o buscador do PDF (LOA-LST-082 e LOA-LST-086, em
  `docs/specs/loa/listagem-emendas.md`).
- O conteúdo das planilhas da listagem de emendas da LOA, a primeira tela a usar a página de
  escolha e várias planilhas (LOA-LST-092 a 095, em `docs/specs/loa/listagem-emendas.md`).
