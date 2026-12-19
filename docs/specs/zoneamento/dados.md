# Zoneamento: dados

Status: implementado; dúvidas D1 a D4 decididas pelo responsável em 2026-12-12
Última verificação: 2026-12-12 (branch `zoneamento-conferencia`, sobre o commit `49414695e`)
Código principal: `cmj/zoneamento/`
Testes: `cmj/zoneamento/tests/`
Quando ler: Antes de mexer nos models ou na carga (`zoneamento_carregar`), mudar um perímetro ou
tirar o LibreDWG da imagem base.

Esta é a mini-spec da parte 1 do `roteiro.md`. Ela entrega os dados do mapa; a tela é a da `tela.md`: as zonas, o
texto vigente de cada uma, o desenho e a conferência entre os dois.

## Escopo

- App que recebe o código: `cmj.zoneamento`, novo. Pacotes por papel: `models/`, `services/` (leitura
  da lei, serviços dos models, carga), `importacao/` (conversão, leitura do CAD e do PDF, ajustes,
  conferência), `management/commands/`, `dados/` (tipos, fontes, manifesto das zonas e o GeoJSON) e
  `tests/`.
- Pontos de entrada planejados: os commands `zoneamento_importar` (dev: gera os dados versionados a
  partir dos arquivos de origem), `zoneamento_carregar` (dev e produção: grava os dados versionados
  no banco) e `zoneamento_conferir` (relatório). Esta parte não traz tela, rota HTTP nem task: as que
  gravam por arquivo são da `atualizacao.md`. Não há rota na API gerada.
- Legado tocado: `cmj/settings/apps.py` (`CMJ_APPS`), `cmj/globalrules/map_rules.py` (leitura para
  o grupo "Testadores do V8") e `requirements/requirements.txt` (`shapely`).
- Legado só lido: `Dispositivo` e `TextoArticulado` da compilação.

## Conceitos

| Conceito | O que é |
| --- | --- |
| Tipo de zona | A sigla da lei: ZR-01 a ZR-04, ZE, ZI, ZIA, ZEIA, ZES, ZIUP, ZEU, ZIT e ZIPQ |
| Zona | Uma área com um tipo e um dispositivo da lei que a cria |
| Faixa | Zona criada por exclusão dentro do memorial de outra, como "os lotes de frente para a rua X pertencem à Zona Estrutural" |
| Desenho | Uma versão do polígono de uma zona, com a origem e a conferência |
| Base | O desenho em CAD da Prefeitura de 2016 a 2018 |
| Ajuste | A mudança que uma lei posterior à base faz no desenho |
| Manifesto | `zonas.json`: de que partes, de que fontes, cada zona é feita |
| Mosaico | As zonas que repartem a cidade sem se sobrepor; as demais são desenhadas por cima |
| Texto da zona | Conceituação, memorial e complementos vigentes, lidos da compilação |

## O que a base tem e o que falta

Levantamento de 2026-12-12, por leitura do arquivo em CAD e da compilação:

| § | Zona | Na base |
| --- | --- | --- |
| 1º a 5º | ZR I, partes I a V | Sim; o § 5º em duas áreas e o § 4º em três |
| 6º e 7º | ZR I, partes VI e VII | Não: a área está como ZR-03 (§ 14) ou ZE (§ 17) |
| 8º | ZR I, "Parte VII" repetida | Sim |
| 9º, 10 e 11 | ZR II, partes I a III | Não: a área está dentro da ZE do § 17. O mapa de 2023 traz o contorno dos §§ 10 e 11 |
| 12 e 13 | ZR II, partes IV e V | Sim |
| 14 e 15 | ZR III | Sim, em 9 e 10 áreas; o Setor Cylleneo França, que o § 14 cita, está como ZEU |
| 16 | ZR IV | Sim |
| 17 | ZE, parte I | Sim, com o perímetro reescrito em 2016 |
| 18 e 19 | ZE, partes II e III | Não: estão dentro da ZE do § 17. O mapa de 2023 traz o contorno do § 19 |
| 20 e 21 | ZI I e ZI II | Sim; o § 20 com o perímetro anterior a 2018 |
| 22 | ZIA | Não; há no mapa de 2023 |
| 23 e 24 | ZES I e ZES II | Sim |
| 25 | ZIUP I | Não: está dentro da ZE do § 17. O mapa de 2023 traz o contorno |
| 26 | ZIUP II | Sim |
| 27 a 29 | ZEU I a III | Sim |
| 30 | ZIT I | Não; há no mapa de 2023 |
| 31 | ZIT II | Sim |
| 32 | ZEIA | Não; a lei traz as coordenadas |
| Lei 4.149 | Zona de influência do Parque do Queixada | Não; a lei traz as coordenadas |

As faixas da base são 17: oito de ZE e nove de ZR-02. Quatro polígonos da base não têm texto vigente
que os ampare (D4).

## Regras

### App e models

- ZON-DAD-001 [implementado] O app é `cmj.zoneamento`, com rótulo `zoneamento`, registrado em
  `CMJ_APPS`. Evidência: `cmj/zoneamento/apps.py::AppConfig`.
- ZON-DAD-002 [implementado] O pacote `importacao` e a `shapely` não são carregados pelas rotas nem na
  subida do Django: só os commands e as tarefas (ZON-ATU-088) os importam. Evidência:
  `cmj/zoneamento/management/commands/zoneamento_importar.py:7`.
- ZON-DAD-003 [implementado] `TipoDeZona` tem sigla única, nome, ordem, cor (nome de um token do design
  system) e grupo: Art. 5º ou outras leis. Evidência: `cmj/zoneamento/models/m_zona.py::TipoDeZona`.
- ZON-DAD-004 [implementado] `Zona` tem tipo, nome, endereço curto único (`slug`), ordem, se é faixa, a
  via ou área citada e o dispositivo da lei que a cria. Excluir o dispositivo na compilação não é
  impedido pelo app: a zona fica, sem o vínculo. Evidência: `cmj/zoneamento/models/m_zona.py::Zona`.
- ZON-DAD-005 [implementado] O nome da zona traz o parágrafo, como "ZR I, Parte VII (§ 7º)", porque a
  lei repete o nome em dois parágrafos. Evidência: `cmj/zoneamento/dados/zonas.json:135`.
- ZON-DAD-006 [implementado] `DesenhoDaZona` guarda a geometria, a origem (base em CAD, coordenadas da
  lei, memorial, mapa em PDF ou arquivo), a fonte, as leis aplicadas sobre a base, a impressão digital
  do texto com que foi carregado, a situação (rascunho, publicado ou substituído) e a conferência (em
  conferência, conferida ou divergente) com a observação. Guarda também a área em hectares e a parte que
  a zona pinta no mapa quando outra fica por cima dela (`tela.md`, ZON-TEL-011) e a área que um arquivo
  publicado deu a ela (ZON-ATU-039). Evidência:
  `cmj/zoneamento/models/m_desenho.py::DesenhoDaZona`.
- ZON-DAD-007 [implementado] Uma zona tem no máximo um desenho publicado, e o banco garante. Publicar um
  desenho marca o anterior como substituído, na mesma transação; nenhum desenho é apagado nem
  alterado na geometria. Evidência:
  `cmj/zoneamento/services/s_desenho.py::ServicoDoDesenho.publicar`,
  `cmj/zoneamento/models/m_desenho.py::DesenhoDaZona.Meta`.
- ZON-DAD-008 [implementado] A geometria é um `MultiPolygon` em GeoJSON, em longitude e latitude SIRGAS
  2000, com sete casas decimais, válido, fechado e dentro da área do município. O que não cumpre é
  recusado. Evidência: `cmj/zoneamento/importacao/geometria.py::ConversorGeoJson.conferir`.
- ZON-DAD-009 [implementado] Quando a lei põe um ponto em mais de uma zona, todas são desenhadas. O
  texto da zona diz a data da redação mais recente, e é por ela que o mapa decide qual pinta por cima
  (D1). A exceção é a área dada por um arquivo publicado (ZON-ATU-039). Evidência: `cmj/zoneamento/services/s_lei.py::TextoDaZona.redacao_mais_recente`, `cmj/zoneamento/importacao/montagem.py::MontadorDeZonas.mosaico`.
- ZON-DAD-010 [implementado] Cada faixa é uma zona própria, do tipo a que os lotes passaram, ligada ao
  dispositivo que a criou (D2). O texto dela traz só as frases vigentes que a citam; se nenhuma a
  citar, sai com aviso. Evidência: `cmj/zoneamento/services/s_lei.py::TrechoCitado`.

### Texto vigente

- ZON-DAD-020 [implementado] O leitor parte do dispositivo da zona e segue a cadeia de substituição até
  o parágrafo atual. Evidência: `cmj/zoneamento/services/s_lei.py::LeitorDaLei.atual`.
- ZON-DAD-021 [implementado] Só entra redação aberta: sem fim de vigência e sem marca de
  inconstitucionalidade. Evidência: `cmj/zoneamento/services/s_lei.py::LeitorDaLei.aberto`.
- ZON-DAD-022 [implementado] O texto sai separado em conceituação, memorial e complementos, pelo começo
  de cada item. Parágrafo com tudo num texto só, como o § 32, é separado pela mesma regra, e parágrafo
  sem marca nenhuma é o próprio memorial. Evidência:
  `cmj/zoneamento/services/s_lei.py::SeparadorDePapeis`.
- ZON-DAD-023 [implementado] Zona sem memorial aberto sai com o aviso "sem memorial vigente" e com a
  norma que deixou o item assim. Evidência: `cmj/zoneamento/services/s_lei.py::LeitorDaLei.avisos`.
- ZON-DAD-024 [implementado] Cada item diz a lei que deu a redação e desde quando. Sem essa informação
  na compilação, é a redação original. Evidência:
  `cmj/zoneamento/services/s_lei.py::LeitorDaLei.item`.
- ZON-DAD-025 [implementado] O texto sai sem HTML e com os espaços normalizados. Evidência:
  `cmj/zoneamento/services/s_lei.py::TextoPuro`.
- ZON-DAD-026 [implementado] A impressão digital é o resumo criptográfico do texto vigente, insensível a
  HTML, espaços e maiúsculas. Diferente da gravada no desenho publicado, ou da que uma pessoa conferiu por
  último (ZON-ATU-052), a zona está desatualizada, e repetir a carga não esconde isso. Evidência:
  `cmj/zoneamento/services/s_lei.py::TextoDaZona.impressao_digital`,
  `cmj/zoneamento/services/s_desenho.py::ServicoDoDesenho.desatualizado`.

### Importação da base

- ZON-DAD-030 [implementado] O arquivo em CAD é convertido para DXF por um programa externo, em processo
  separado, e lido em fluxo: só as camadas usadas ficam na memória. Arquivo já em DXF pula a
  conversão. Evidência: `cmj/zoneamento/importacao/cad.py::ConversorDeDwg`,
  `cmj/zoneamento/importacao/cad.py::LeitorDeDxf`.
- ZON-DAD-031 [implementado] Cada hachura da camada de zoneamento vira um polígono, com linhas, arcos e
  curvas de polilinha, e os anéis internos viram vazios. Evidência:
  `cmj/zoneamento/importacao/cad.py::ContornoDeHachura`.
- ZON-DAD-032 [implementado] O tipo do polígono da base vem da combinação de padrão e cor da hachura,
  aprendida na legenda do próprio arquivo. Combinação fora da legenda sai sem tipo, e não é adivinhada.
  Evidência: `cmj/zoneamento/importacao/base.py::DesenhoBase.legenda`.
- ZON-DAD-033 [implementado] As coordenadas UTM (fuso 22 sul, SIRGAS 2000) são convertidas para
  longitude e latitude com erro menor que um centímetro. Evidência:
  `cmj/zoneamento/importacao/geodesia.py::ConversorUtm`.
- ZON-DAD-034 [implementado] O manifesto `zonas.json` diz de que partes cada zona é feita e o tipo dela,
  e é revisado à mão. Polígono da base que nenhuma zona usa, ou parte que não casa com a fonte,
  interrompe a importação. Evidência:
  `cmj/zoneamento/importacao/montagem.py::MontadorDeZonas.conferir_base`.
- ZON-DAD-035 [implementado] As zonas da base e dos ajustes formam um mosaico sem sobreposição: o ajuste
  corta a faixa, a faixa corta a zona, e a menor corta a maior. Cada corte acima de 0,1 ha sai no
  relatório. As demais zonas são desenhadas por cima, sem cortar. Evidência:
  `cmj/zoneamento/importacao/montagem.py::MontadorDeZonas.mosaico`.

### Ajustes das leis posteriores

- ZON-DAD-040 [implementado] Cada mudança do Art. 5º posterior à base é uma zona do manifesto com as
  leis que a fizeram. Perímetro reescrito substitui o polígono da base, que fica citado no manifesto.
  Evidência: `cmj/zoneamento/importacao/montagem.py::MontadorDeZonas.zona`.
- ZON-DAD-041 [implementado] A área do ajuste vem de um de três critérios: o contorno do mapa de 2023, só
  quando o texto vigente ampara a mudança; o perímetro traçado pelas vias do texto; ou a faixa ao longo
  do eixo de uma via, quando o texto cita a via e não os lotes. Evidência:
  `cmj/zoneamento/importacao/montagem.py::FontesDoDesenho.de_mapa`,
  `cmj/zoneamento/importacao/montagem.py::FontesDoDesenho.de_memorial`,
  `cmj/zoneamento/importacao/montagem.py::FontesDoDesenho.de_via`.
- ZON-DAD-043 [implementado] Ajuste cujo alvo não existe nas fontes, como rua que não está no mapa,
  interrompe a importação com a mensagem. Evidência:
  `cmj/zoneamento/importacao/malha.py::ViaNaoEncontrada`.
- ZON-DAD-044 [implementado] O desenho lista as leis aplicadas sobre a base. Evidência:
  `cmj/zoneamento/services/s_carga.py::ServicoDeCarga.desenho`.

### Zonas fora da base

- ZON-DAD-050 [implementado] A ZEIA e a zona de influência do Parque do Queixada são montadas com as
  coordenadas escritas na lei. Evidência:
  `cmj/zoneamento/importacao/coordenadas.py::LeitorDePerimetros`.
- ZON-DAD-051 [implementado] Cada lado do perímetro por coordenadas é conferido com o azimute e a
  distância do próprio texto, e cada área, com a declarada. Diferença acima de um metro, ou de 1% da
  área, sai no relatório com o vértice. Evidência:
  `cmj/zoneamento/importacao/coordenadas.py::ConferenteDePerimetro`.
- ZON-DAD-052 [implementado] A ZEIA usa as coordenadas da redação de 2014, que conferem sem diferença,
  porque a vigente repete as mesmas seis áreas com erros de digitalização. O desenho diz isso na
  observação, e a compilação não é alterada. Evidência:
  `cmj/zoneamento/dados/zonas.json:811`.
- ZON-DAD-053 [implementado] Os §§ 6º, 7º, 9º e 18 são traçados pelas vias do memorial, na ordem do
  texto, e os §§ 10, 11, 19, 22, 25 e 30 vêm do mapa de 2023 (D3). Onde a via está interrompida no mapa,
  o traçado segue reto até a retomada. Evidência: `cmj/zoneamento/importacao/tracado.py::Tracador`,
  `cmj/zoneamento/importacao/malha.py::MalhaViaria.caminho`,
  `cmj/zoneamento/importacao/pdf.py::MapaEmPdf`.
- ZON-DAD-054 [implementado] Polígono da base sem texto vigente que o ampare entra como divergente, com a
  explicação (D4). Evidência: `cmj/zoneamento/dados/zonas.json:1506`.

### Carga e conferência

- ZON-DAD-060 [implementado] O resultado da importação é um GeoJSON versionado, com uma feição por zona e
  a origem de cada uma. Ele não traz texto, nome nem atributo do arquivo de origem. Evidência:
  `cmj/zoneamento/importacao/importador.py::Importador.feicao`.
- ZON-DAD-061 [implementado] `zoneamento_carregar` cria os tipos, as zonas e os desenhos que faltam, numa
  transação, e repetir a carga não muda nada. O cadastro que já existe não é alterado: a diferença vira
  aviso (ZON-ATU-054). `--simular` mostra o que mudaria e desfaz. Zona que saiu dos dados fica no banco, com
  aviso. A carga espera a leitura ou a publicação que estiver em curso
  (ZON-ATU-046). Evidência: `cmj/zoneamento/services/s_carga.py::ServicoDeCarga.carregar`.
- ZON-DAD-062 [implementado] A carga só substitui desenho que veio de outra carga e mudou de contorno: o
  publicado por arquivo, pela Administração, fica (ZON-ATU-047), e a conferência marcada por uma pessoa
  também (ZON-ATU-056).
  Evidência:
  `cmj/zoneamento/services/s_carga.py::ServicoDeCarga.desenho`,
  `cmj/zoneamento/services/s_carga.py::ServicoDeCarga.acertar`.
- ZON-DAD-063 [implementado] Dispositivo que não existe no banco, ou que não é de uma das leis esperadas,
  não interrompe a carga: a zona entra sem o vínculo, e o command avisa. Evidência:
  `cmj/zoneamento/services/s_carga.py::ServicoDeCarga.dispositivo`.
- ZON-DAD-064 [implementado] Nenhum desenho é carregado como conferido. Só uma pessoa marca a zona como
  conferida. Evidência: `cmj/zoneamento/services/s_carga.py::ServicoDeCarga.desenho`.
- ZON-DAD-065 [implementado] `zoneamento_conferir` mostra, por zona, as vias citadas no texto que
  encostam no desenho e as que não encostam, as sobreposições, as áreas, as divergências com o mapa de
  2023 e as zonas sem memorial ou desatualizadas. Evidência:
  `cmj/zoneamento/importacao/conferencia.py::ConferenteDoDesenho`.

## Requisitos de segurança

- ZON-DAD-080 [implementado] Pelas telas geradas, só tipo e zona são gravados, por quem opera o zoneamento
  (ZON-ATU-089). Os outros models recusam a qualquer usuário: gravam a carga e as ações próprias da
  `atualizacao.md`, que conferem a permissão (ZON-ATU-080). Lê quem tem a permissão de leitura, dada ao grupo "Testadores do V8" e ao que opera o
  zoneamento.
  Itens da varredura: 1 e 2. Evidência: `cmj/zoneamento/services/s_registros.py::ServicoDeRegistroDoZoneamento`,
  `cmj/globalrules/map_rules.py::rules_v8_testadores`.
- ZON-DAD-081 [implementado] Nenhum model do app tem rota na API gerada nem é público no `map_rules`.
  Item 2. Evidência: `cmj/globalrules/map_rules.py::rules_v8_testadores`.
- ZON-DAD-082 [implementado] O conversor é chamado sem shell, com lista de argumentos, tempo limite e
  pasta temporária própria, apagada no fim. O caminho do arquivo vem do operador do command ou do
  armazenamento protegido (ZON-ATU-084), nunca de requisição. Itens 3 e 4. Evidência:
  `cmj/zoneamento/importacao/cad.py::ConversorDeDwg.converter`.
- ZON-DAD-083 [implementado] O conteúdo do arquivo é dado não confiável: texto e número fora do esperado
  são descartados ou interrompem a leitura, sem execução nem busca de endereço. Item 4. Evidência:
  `cmj/zoneamento/importacao/cad.py::ContornoDeHachura.aneis`.
- ZON-DAD-084 [implementado] O arquivo de origem não entra no repositório, e o GeoJSON versionado só tem
  as propriedades previstas. Item 2. Evidência:
  `cmj/zoneamento/importacao/importador.py::Importador.feicao`.

## Riscos de segurança

Nenhum risco encontrado nos itens 1 a 7 (2026-12-12, por leitura do código novo e do legado alcançado):
a parte só lê a compilação e não cria rota.

## Dúvidas

- D1. A lei se sobrepõe: o § 17 (ZE, Parte I), reescrito em 2016 e 2018, passou a contornar todo o
  centro, e os §§ 9º, 10 e 11 (ZR II), 18 e 19 (ZE) e 25 (ZIUP I) continuam vigentes dentro dele. O
  mesmo ocorre com os §§ 6º e 7º diante do § 14. Opções: (a) desenhar todos, pintar o mapa pela
  redação mais recente e avisar, no ponto clicado, todas as zonas que o alcançam; (b) desenhar só a
  do § 17 e listar as outras sem desenho; (c) pintar pela mais específica, a menor. Recomendação: (a),
  porque mostra o conflito sem decidi-lo. Decisão: a recomendação (2026-12-12).
- D2. Faixas por exclusão ("os lotes de frente para a rua X pertencem à Zona Estrutural"). Opções:
  (a) cada faixa é uma zona própria, do tipo a que passou, ligada ao parágrafo que a criou; (b) as
  faixas entram na zona "Parte I" do tipo. Recomendação: (a), porque a ficha mostra o texto exato que
  criou a faixa, e só parte das leis diz a qual "Parte" ela pertence. Decisão: a recomendação (2026-12-12).
- D3. Zonas fora da base. Opções: (a) desenhar agora os §§ 6º, 7º, 9º, 10, 11, 18, 19 e 25 pelas ruas
  do memorial, e os §§ 22 e 30 pelo mapa de 2023, todos em conferência; (b) deixá-las só na lista, sem
  desenho. Recomendação: (a). Decisão: a recomendação (2026-12-12).
- D4. Quatro polígonos da base não têm texto vigente que os ampare: a faixa de ZE entre a Av.
  Petrobrás e o Jardim Paraíso, o Residencial Flamboyant, a Cohacol 5 e uma área de 3,5 ha junto à
  Av. Dona Filhinha, dentro da ZR I. Opções: (a) mostrar como divergentes, dizendo que falta amparo no
  texto; (b) não mostrar. Recomendação: (a), porque a ausência também informa. Decisão: a recomendação (2026-12-12).

## Fora do escopo

- Tela, rota e mapa de fundo: parte 2.
- Envio de arquivo, task e publicação pela Administração: parte 3.
- Tabelas de uso e ocupação: parte 4.
