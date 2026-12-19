# Sigad: lógica que está nos dados

Status: observado
Última verificação: 2026-11-29 (commit `cce4ed141`)
Código principal: `cmj/sigad/models.py`, `cmj/sigad/views.py`, `cmj/core/templatetags/menus.py`,
`cmj/utils/__init__.py`, `cmj/sigad/templatetags/sigad_filters.py`, `cmj/videos/functions.py`
Testes: nenhum
Quando ler: Antes de mexer em menus, trilha, PNTP, Acesso Rápido ou no que dependa de uma classe
específica do sigad.

Parte do comportamento do CMS do portal não está escrita em regra de código: está em convenções de
preenchimento dos registros, que o código lê. Um título `__` vira separador de menu; um
identificador de classe escrito no código só funciona enquanto o registro existir. Esta spec
registra essas convenções, o que os dados contêm hoje e o código que depende de cada uma.

Todas as regras são `[observado]`. Cada uma junta um fato dos dados e o trecho de código que o lê.
Os fatos foram medidos em 2026-11-29 no banco de desenvolvimento, com a sessão do PostgreSQL em
somente leitura (`default_transaction_read_only=on`), por consultas de contagem pelo ORM; as
principais estão na seção Consultas. O banco de desenvolvimento é uma cópia dos dados reais, e os
números mudam com o uso: valem como ordem de grandeza. Nenhuma consulta foi feita em produção.

O registro de auditoria do banco de desenvolvimento não tem linhas de classe nem de documento. O
histórico de revisões e a data de modificação, que dependem dele, não puderam ser medidos.

## Escopo

- Convenções de preenchimento de `Classe` que o menu, a trilha e as páginas interpretam.
- Identificadores e endereços de registros escritos no código.
- O que os registros de `Documento`, de mídia, de caixa de publicação e de endereço curto contêm.
- Campos sem uso ou com uso diferente do nome.

## Regras

### Árvore de classes

- SIGAD-DAD-001 [observado] São 429 classes: 20 raízes, 265 no segundo nível, 124 no terceiro e
  20 no quarto. Nenhum endereço de classe se repete. Evidência: `cmj/sigad/models.py::Classe`.
- SIGAD-DAD-002 [observado] Por perfil: 219 estruturais, 42 de conteúdo, 16 mistas, 147 de
  redirecionamento por endereço e 5 de redirecionamento por view. Evidência:
  `cmj/sigad/models.py::Classe`.
- SIGAD-DAD-003 [observado] Por template: 164 de página de parlamentar, 146 do PNTP, 82 de lista
  em linha, 14 de galeria de vídeos, 14 de banco de imagens, 2 de álbuns, 2 de áudios, 2 de
  subsite e 1 de cada um destes: lista de parlamentares, documento específico e mapa do site.
  Evidência: `cmj/sigad/models.py::CLASSE_TEMPLATES_CHOICE_FILES`.
- SIGAD-DAD-004 [observado] A ordem entre irmãos é o campo `codigo`; só um par de irmãos tem o
  mesmo código. Evidência: `cmj/sigad/models.py::Classe`.
- SIGAD-DAD-005 [observado] `apelido` está preenchido em 46 classes e substitui o título no menu
  e nas listas. Evidência: `cmj/core/templatetags/menus.py::sigad_navbar.get_how_menu`.

### Convenções de menu

- SIGAD-DAD-010 [observado] Sete classes têm o título `__`. No menu, o título que começa por `__`
  sai vazio, e o item sem título e sem endereço é desenhado como separador. Evidência:
  `cmj/core/templatetags/menus.py::sigad_navbar.get_how_menu`, `_templates/v2018/menus/nav.html:22`.
- SIGAD-DAD-011 [observado] As sete classes de título `__` estão marcadas para o menu, fora do
  mapa do site, sem filhos e sem documentos. Como o endereço vem do título, os delas são o do pai
  seguido de barra, com sufixo numérico nas repetidas. Evidência:
  `cmj/sigad/models.py::Slugged.generate_unique_slug`.
- SIGAD-DAD-012 [observado] Dezesseis classes têm `url_redirect` igual a `__`, todas marcadas
  para o menu. O valor que começa por `__` tira o endereço do item de menu e desliga o
  redirecionamento da classe. Evidência:
  `cmj/core/templatetags/menus.py::sigad_navbar.get_how_menu`, `cmj/sigad/views.py::PathView.get`.
- SIGAD-DAD-013 [observado] No menu, o item sem endereço e com filhos abre o submenu, e o item
  sem endereço, com título e sem filhos vira cabeçalho de grupo. Evidência:
  `_templates/v2018/menus/nav.html:7`, `_templates/v2018/menus/nav.html:24`.
- SIGAD-DAD-014 [observado] Nenhuma classe usa `url_redirect` igual a `#`, valor que o mapa do
  site trata como âncora. Evidência: `_templates/v2018/menus/sigad/menu.html:7`.
- SIGAD-DAD-015 [observado] Estão marcadas 175 classes para o mapa do site, 110 para o Acesso à
  Informação e 67 para o menu geral. Evidência: `cmj/core/templatetags/menus.py::sigad_run`.

### Redirecionamentos

- SIGAD-DAD-020 [observado] As 147 classes de redirecionamento por endereço têm todas um destino:
  83 caminhos do próprio portal, 61 endereços de outros sistemas e 3 endereços completos do
  portal em produção. Evidência: `cmj/sigad/views.py::PathView.get`.
- SIGAD-DAD-021 [observado] Outras 11 classes, de perfil estrutural, de conteúdo ou misto,
  também têm destino preenchido e também redirecionam: o redirecionamento não confere o perfil.
  Evidência: `cmj/sigad/views.py::PathView.get`.
- SIGAD-DAD-022 [observado] Cinco classes guardam o endereço completo do portal em produção, e o
  redirecionamento leva a ele qualquer que seja o ambiente em que o portal está rodando.
  Evidência: `cmj/sigad/views.py::PathView.get`.
- SIGAD-DAD-023 [observado] Os destinos externos são cinco sistemas: o de acesso à informação
  (53 classes) e outros quatro, com 4, 3, 2 e 2 classes. Evidência:
  `cmj/sigad/views.py::PathView.get`.
- SIGAD-DAD-024 [observado] Das classes de redirecionamento por endereço, 3 têm documentos e 4
  têm classes filhas, que a página nunca mostra. Evidência: `cmj/sigad/views.py::PathView.get`.

### Trilha das telas de fora do CMS

- SIGAD-DAD-030 [observado] As 5 classes de redirecionamento por view guardam em `url_redirect`
  o nome de uma rota: resumo de sessão, detalhe de matéria, detalhe de documento administrativo,
  pauta de sessão e pauta de comissão. Evidência: `cmj/sigad/models.py::Classe`.
- SIGAD-DAD-031 [observado] A trilha de uma tela de fora do CMS é achada procurando a classe
  pública cujo `url_redirect` começa pelo endereço da tela ou pelo nome da rota dela. Evidência:
  `cmj/utils/__init__.py::get_breadcrumb_classes`.
- SIGAD-DAD-032 [observado] Duas das cinco classes de redirecionamento por view são restritas, e
  a busca da trilha só olha classes públicas. Evidência:
  `cmj/utils/__init__.py::get_breadcrumb_classes`.
- SIGAD-DAD-033 [observado] Nenhuma dessas classes termina o valor em `,list`, que é a única forma
  em que a página da classe redireciona para a rota. Evidência: `cmj/sigad/views.py::PathView.get`.
- SIGAD-DAD-034 [observado] Na trilha, as classes de redirecionamento por view somem das posições
  intermediárias. Evidência: `cmj/core/templatetags/menus.py::breadcrumb_function`.

### PNTP, Acesso Rápido e Serviços

- SIGAD-DAD-040 [observado] São 153 classes marcadas como PNTP: 119 sob `transparencia`, 10 sob
  `institucional`, 10 sob `acesso-rapido`, 9 sob `servicos`, 1 sob `fale-conosco` e 4 raízes.
  Evidência: `cmj/sigad/models.py::ClasseManager.qs_pntp`.
- SIGAD-DAD-041 [observado] Das 131 classes PNTP sem filha PNTP, 119 redirecionam, 5 têm
  documento e 7 estão vazias. Evidência:
  `cmj/core/templatetags/menus.py::app_pntp_content.recursive_classes`.
- SIGAD-DAD-042 [observado] Só 7 documentos estão marcados como PNTP, e a página do PNTP lista
  os documentos publicados e marcados de cada classe. Evidência:
  `cmj/core/templatetags/menus.py::app_pntp_content.recursive_classes`.
- SIGAD-DAD-043 [observado] O código `atricon` está em 87 classes, todas sob `transparencia`; 75
  têm a forma `9.9`, e as outras juntam vários códigos em texto livre (`9.9 e 9.9`, `9.9 a 9.9`).
  Evidência: `cmj/sigad/models.py::Classe`, `_frontend/v2018/src/modules/pntp/PntpListItem.vue:18`.
- SIGAD-DAD-044 [observado] O Acesso Rápido e os Serviços não têm itens próprios: 55 das 58
  relações entre classes ligam os grupos de `acesso-rapido` e de `servicos` a classes de outros
  ramos, com ordem. Evidência: `cmj/core/templatetags/menus.py::app_pntp_content.recursive_classes`.
- SIGAD-DAD-045 [observado] Das classes referenciadas, 47 são de `transparencia`, 9 do próprio
  `acesso-rapido`, 1 de `fale-conosco` e 1 raiz. Uma não é pública e 3 não são PNTP. Evidência:
  `cmj/core/templatetags/menus.py::app_pntp_content.recursive_classes`.
- SIGAD-DAD-046 [observado] `pntp_servico` está em 19 classes e separa, na página do PNTP, o
  ramo de serviços do ramo de transparência. Evidência: `cmj/sigad/models.py::Classe`.
- SIGAD-DAD-047 [observado] No Acesso à Informação, o algarismo das unidades de `col_in_inf` é a
  coluna e a ordem do valor é a ordem de leitura. Noventa e cinco classes têm o valor 1, e 15 têm
  valores de 2 a 41. Evidência: `cmj/sigad/templatetags/sigad_filters.py::list_in_informacao`.

### Registros citados pelo código

- SIGAD-DAD-050 [observado] O espelho do YouTube grava as páginas de vídeo na classe de id 233,
  que hoje é `galerias/videos`, com 2.590 páginas. Evidência:
  `cmj/videos/functions.py::video_documento_na_galeria`.
- SIGAD-DAD-051 [observado] Há 326 páginas de vídeo fora da classe 233, todas sob `old`.
  Evidência: `cmj/videos/functions.py::video_documento_na_galeria`.
- SIGAD-DAD-052 [observado] As páginas de vídeo são criadas com o usuário de id 1 como dono. O
  usuário existe e é dono de 3.321 documentos raiz. Evidência:
  `cmj/videos/functions.py::video_documento_na_galeria`.
- SIGAD-DAD-053 [observado] A classe de id 215 é `institucional/procuradoria-geral`, com 78
  documentos; o código que a cita não é chamado por nenhuma tela. Evidência:
  `cmj/sigad/views.py::PaginaInicialView.get_noticias_da_procuradoria`.
- SIGAD-DAD-054 [observado] O envio à rede social deixa de fora os documentos da classe de id 10,
  que é `banco-de-imagens`. Essa classe não tem documento próprio: os álbuns ficam nas classes de
  ano. Evidência: `cmj/core/signals_functions.py::redesocial_post_function_time_call_documento`.
- SIGAD-DAD-055 [observado] Os popups vêm da caixa de publicação da classe de endereço `popup`,
  que existe e tem 24 documentos. Evidência:
  `cmj/sigad/templatetags/sigad_filters.py::caixa_publicacao_popup`.
- SIGAD-DAD-056 [observado] O Acesso Rápido da capa vem da classe de endereço `acesso-rapido`,
  que existe e é PNTP. Evidência: `_templates/v2018/path/pagina_inicial_servicos.html:5`.
- SIGAD-DAD-057 [observado] A página do parlamentar esconde a mesa e as comissões do parlamentar
  de id 7, que existe. Evidência: `_templates/v2018/path/path_parlamentar.html:142`.
- SIGAD-DAD-058 [observado] As caixas de publicação são achadas pela chave. As chaves lidas são
  `noticias_destaque` (5 documentos), `noticias_secundarias` (8), `popup_destaque` (nenhum) e
  `video_destaque` (cinco caixas, uma por classe sob `old`, todas vazias). Evidência:
  `_templates/v2018/path/pagina_inicial_noticias_principais.html:3`,
  `_templates/v2018/path/path_galeria_video.html:11`.
- SIGAD-DAD-059 [observado] A caixa de chave `folder_noticias`, da classe `noticias`, tem 3
  documentos e nenhum código a lê. Evidência:
  `cmj/sigad/templatetags/sigad_filters.py::caixa_publicacao`.

### Parlamentares

- SIGAD-DAD-060 [observado] Há 164 classes de página de parlamentar, todas filhas diretas de
  `parlamentar` e cada uma de um parlamentar diferente. Evidência: `cmj/sigad/models.py::Classe`.
- SIGAD-DAD-061 [observado] Dos 172 parlamentares, 8 não têm classe; os 10 ativos têm. A página
  e os links do parlamentar usam a primeira classe dele. Evidência:
  `_templates/v2018/parlamentares/base_parlamentares.html:34`.
- SIGAD-DAD-062 [observado] Nenhuma classe de template de parlamentar está sem parlamentar, caso
  em que a página falharia. Evidência: `cmj/sigad/views.py::PathView.get_context_data_classe`.

### Documentos

- SIGAD-DAD-070 [observado] São 110.662 registros de documento: 15.833 raízes, 16.896 contêineres
  e 77.933 partes. As partes são 64.788 imagens, 8.876 textos, 3.431 vídeos, 654 galerias, 124
  arquivos e 60 áudios. Evidência: `cmj/sigad/models.py::Documento`.
- SIGAD-DAD-071 [observado] As raízes estão em `noticias` (10.588), `galerias` (2.879), `old`
  (1.441), `banco-de-imagens` (769) e `institucional` (99); as demais classes somam 57.
  Evidência: `cmj/sigad/models.py::Documento`.
- SIGAD-DAD-072 [observado] Em 206 raízes o tipo difere do tipo padrão da classe, que só é
  aplicado na criação pela API. Evidência: `cmj/api/serializers.py::DocumentoSerializer.create`.
- SIGAD-DAD-073 [observado] `old_path` está em 41.497 registros, 7.840 deles raízes, e é por ele
  que o endereço do portal anterior é redirecionado. Evidência:
  `cmj/sigad/views.py::PathView._pre_dispatch`.
- SIGAD-DAD-074 [observado] `extra_data` só existe nas 2.590 páginas de vídeo da classe 233 e nas
  2.590 partes de vídeo delas. Evidência: `cmj/videos/functions.py::video_documento_na_galeria`.
- SIGAD-DAD-075 [observado] Têm parlamentar 8.484 raízes, matéria legislativa 2.621 e classe
  relacionada 44. Evidência: `cmj/sigad/models.py::Documento`.
- SIGAD-DAD-076 [observado] Têm texto na própria raiz 3.998 documentos, quase todos notícias.
  Em 7 deles o texto contém a palavra `markdown`, que é o que faz a página tratá-lo como markdown.
  Evidência: `_templates/v2018/path/path_documento.html:167`.
- SIGAD-DAD-077 [observado] Nenhum título de documento nem de classe contém marcação. A descrição
  contém marcação em 221 raízes. Evidência: `_templates/v2018/base_path.html:60`.
- SIGAD-DAD-078 [observado] Das 8.787 partes de texto com conteúdo, 5.857 têm marcação: 1.169 com
  classes de estilo, 1.114 com estilo embutido, 155 com link, 92 com tabela e 56 com imagem.
  Nenhuma tem `iframe` nem `script`. Evidência: `sapl/sanitize.py::RICH_TEXT_FIELDS`.
- SIGAD-DAD-079 [observado] Das 3.491 partes de vídeo e de áudio, 1.142 guardam o código de
  incorporação, 2.348 de vídeo estão sem texto e 1 tem outro conteúdo. Evidência:
  `_templates/v2018/path/path_fragments.html:106`.
- SIGAD-DAD-080 [observado] A data de publicação mais antiga é de 2008, e a criação mais antiga
  é de 2017: o conteúdo anterior veio de outro portal. Evidência: `cmj/sigad/models.py::Documento`.

### Vídeos

- SIGAD-DAD-085 [observado] Há 2.590 vídeos do canal espelhados, e cada um tem uma página na
  classe 233. Evidência: `cmj/videos/functions.py::video_documento_na_galeria`.
- SIGAD-DAD-086 [observado] Os vínculos de vídeo apontam para 3.380 documentos do CMS, 689
  sessões plenárias, 200 itens de ordem do dia, 18 matérias e 10 itens de expediente. Evidência:
  `cmj/videos/functions.py::vincular_sistema_aos_videos`.

### Mídia

- SIGAD-DAD-090 [observado] São 65.559 mídias e 65.658 versões; 71 mídias têm mais de uma versão.
  Evidência: `cmj/sigad/models.py::Midia`.
- SIGAD-DAD-091 [observado] As versões são 64.887 JPEG, 616 PNG, 145 PDF, 4 TIFF, 2 documentos de
  texto e 4 sem tipo registrado. Evidência: `cmj/sigad/models.py::VersaoDeMidia`.
- SIGAD-DAD-092 [observado] 650 mídias não têm documento, que é o estado em que fica a mídia de
  documento excluído; 127 delas apontam para um registro de auditoria que não existe no banco de
  desenvolvimento. Evidência: `cmj/sigad/models.py::Documento.delete`.
- SIGAD-DAD-093 [observado] O `metadata` das versões guarda as chaves de armazenamento e, em
  8.301 versões, o resultado da leitura de assinaturas. Evidência:
  `cmj/core/tasks.py::task_signed_files_extraction_function.signed_name_and_date_extract`.

### Outros registros

- SIGAD-DAD-095 [observado] A única chave em `metadata` de documento é `send`, o estado de envio
  à rede social, em 2.465 registros. A única em `metadata` de classe é `styles`, em 2 classes.
  Evidência: `cmj/core/tasks.py::send_telegram_sigad_documento`,
  `cmj/sigad/forms.py::ClasseForm.save`.
- SIGAD-DAD-096 [observado] Dos 45.674 endereços curtos, 45.658 foram criados automaticamente e
  16 à mão; há 1.804.596 registros de acesso. Evidência:
  `cmj/sigad/models.py::UrlShortenerManager.get_or_create_short`.

### Campos sem uso ou com uso diferente do nome

- SIGAD-DAD-100 [observado] `menu_lateral` é falso nas 429 classes; o menu lateral das páginas
  de documento nunca aparece. Evidência: `_templates/v2018/base_path.html:83`.
- SIGAD-DAD-101 [observado] `list_in_menu_sapl` está em 7 classes e só é lido pelo template do
  modo `vs`. Evidência: `_templates/vs/navbar_principal.html:11`.
- SIGAD-DAD-102 [observado] `public_date` e `public_end_date` não estão preenchidos em nenhuma
  classe. Evidência: `cmj/sigad/models.py::ClasseManager.qs_classes_publicas`.
- SIGAD-DAD-103 [observado] `subtitle` e `apelido` não estão preenchidos em nenhum documento
  raiz; `autor` está em 149. Evidência: `cmj/sigad/models.py::Slugged`.
- SIGAD-DAD-104 [observado] O template do documento está vazio em 211 notícias, que usam o
  template padrão da classe. Evidência: `cmj/sigad/views.py::PathView._pre_dispatch`.

## Riscos de segurança

Esta spec não tem ponto de entrada próprio: descreve registros e o código que os lê. A varredura
dos itens 1 a 7 de `docs/specs/README.md` é feita na spec de cada capacidade que usa estes dados
(2026-11-29).

## Dúvidas

- D1. O menu depende de registros com título `__` e de `url_redirect` igual a `__`
  (SIGAD-DAD-010 a 013). Separador, grupo e item sem link devem virar tipos de item de menu?
- D2. Cinco classes guardam o endereço completo do portal em produção (SIGAD-DAD-022). Em
  desenvolvimento e em produção simulada, esses itens saem do ambiente. O destino deve ser
  relativo?
- D3. A trilha das telas de fora do CMS depende de 5 classes cujo destino é um nome de rota
  (SIGAD-DAD-030 a 033), duas delas restritas e por isso fora da busca. Renomear a rota apaga a
  trilha sem aviso. Esse vínculo deve ser um cadastro próprio?
- D4. O código cita registros pelo id (233, 215, 10, usuário 1, parlamentar 7) e pelo endereço
  (`popup`, `acesso-rapido`), e a classe 10 não tem os documentos que a regra quer excluir
  (SIGAD-DAD-050 a 057). Esses vínculos devem virar configuração nomeada?
- D5. O Acesso Rápido e os Serviços são montados por referência a classes da Transparência
  (SIGAD-DAD-044 e 045), e 4 referências apontam para classe não pública ou fora do PNTP. É o
  comportamento pretendido para esses itens?
- D6. Onze classes que não são de redirecionamento redirecionam, e 7 classes de redirecionamento
  guardam documentos ou classes filhas que ninguém vê (SIGAD-DAD-021 e 024). São resto de dados?
- D7. O texto é tratado como markdown quando contém a palavra `markdown` (SIGAD-DAD-076). O
  formato do texto deve ser um campo?
- D8. `menu_lateral`, `list_in_menu_sapl`, as datas de publicação da classe e a caixa
  `folder_noticias` não têm efeito (SIGAD-DAD-059, 100 a 102). Podem ser deixados para trás?
- D9. 650 mídias estão sem documento e 523 delas também sem registro de auditoria
  (SIGAD-DAD-092). Devem ser guardadas?
- D10. As 326 páginas de vídeo sob `old` não são do espelho do canal (SIGAD-DAD-051). Continuam
  como páginas comuns?

## Fora do escopo

- Estados de visibilidade e o que eles contêm.
- Regras de cada tela e da API: nas specs de cada capacidade.
- Conteúdo de `metadata` além do nome das chaves.

## Consultas

Rodadas com `PGOPTIONS="-c default_transaction_read_only=on" python manage.py shell`, depois de
conferir `SHOW transaction_read_only`. `C` é `Classe`, `D` é `Documento` e `R` é
`D.objects.filter(parent__isnull=True)`.

```python
C.objects.values_list("perfil").annotate(n=Count("id"))
C.objects.values_list("template_classe").annotate(n=Count("id"))
C.objects.filter(titulo__startswith="__").values_list("slug", "list_in_menu", "url_redirect")
C.objects.filter(url_redirect="__").count()
C.objects.exclude(url_redirect="").values_list("perfil", "url_redirect")
C.objects.filter(perfil=99).values_list("slug", "url_redirect", "visibilidade")
C.objects.filter(pntp=True).values_list("raiz__slug").annotate(n=Count("id"))
C.objects.exclude(atricon="").values_list("atricon", flat=True)
RelacionamentoEntreClasses.objects.values_list("referente__slug").annotate(n=Count("id"))
C.objects.filter(list_in_inf=True).values_list("col_in_inf").annotate(n=Count("id"))
C.objects.filter(parlamentar__isnull=False).values_list("template_classe").annotate(n=Count("id"))
D.objects.values_list("tipo").annotate(n=Count("id"))
R.exclude(tipo=F("classe__tipo_doc_padrao")).count()
R.filter(tipo=40).values_list("classe__slug").annotate(n=Count("id"))
D.objects.filter(tipo=100, texto__contains="style=").count()
D.objects.filter(tipo__in=[800, 850], texto__contains="<iframe").count()
Midia.objects.filter(documento__isnull=True).count()
VersaoDeMidia.objects.values_list("content_type").annotate(n=Count("id"))
CaixaPublicacao.objects.values_list("key", "classe__slug").annotate(n=Count("caixapublicacaorelationship"))
UrlShortener.objects.filter(automatico=True).count()
```
