# Zoneamento: tela

Status: implementado; dúvidas D1 e D2 decididas pelo responsável em 2026-12-12
Última verificação: 2026-12-12 (branch `zoneamento-arquivo`, sobre o commit `e2bce9e3d`)
Código principal: `cmj/zoneamento/services/s_telas.py`, `cmj/zoneamento/views/v_mapa.py`,
`cmj/zoneamento/importacao/pintura.py`, `_templates/v8/v8/zoneamento/mapa.html`,
`_templates/v8/v8/partials/zoneamento/zona.html`, `_frontend/v8/src/modules/zoneamento/`
Testes: `cmj/zoneamento/tests/test_telas.py`, `_frontend/v8/tests/zoneamento/tela.spec.js`,
`_frontend/v8/tests/componentes/mapa.spec.js`, `_frontend/v8/tests/build/mapa.spec.js`
Quando ler: Antes de mexer na página do mapa no v8, no menu lateral, na ficha da zona ou no mapa de
fundo.

Esta é a mini-spec da parte 2 do `roteiro.md`: a tela do mapa no v8. O mapa ocupa a janela inteira,
um menu lateral suspenso lista as zonas, e a zona escolhida, na lista ou no mapa, aparece destacada
com o resto escurecido.

## Escopo

- App que recebe o código: `cmj.zoneamento`, com o serviço em `services/s_telas.py` e as views em
  `views/v_mapa.py`; a ilha em `_frontend/v8/src/modules/zoneamento/`.
- Design system: o componente `Mapa`, a peça `componentes/mapas/motor.js`, as cores dos tipos de zona
  e a amostra na vitrine. As regras deles vão para `docs/specs/v8/componentes.md` e `ds.md`.
- Pontos de entrada: a página `/zoneamento`, no layout `minimal`, e o JSON
  `/v8/zoneamento/desenhos/`, os dois só no conjunto da troca de portal.
- Legado tocado: `cmj/v8/urls_raiz.py` (rotas), `core/ilhas.js`, `vite.config.js` (pedaço próprio do
  mapa), `package.json` e lock do v8 (`maplibre-gl`, `pmtiles` e `@protomaps/basemaps`), tokens e CSS do
  tema oficial, e as soluções da capa (`cmj/cms/services/s_capa_solucoes.py`, D2).
- Bibliotecas: MapLibre GL, o leitor de PMTiles e o estilo do Protomaps, só nesta tela. Medido em
  2026-12-12: 1,1 MB, 314 KB comprimidos, mais o processo de apoio da MapLibre.

## Regras

### Página

- ZON-TEL-001 [implementado] `/zoneamento` é uma página do v8 no layout `minimal`, com o mapa na janela
  inteira, sem rolagem da página.
  Evidência: `_frontend/v8/src/css/temas/oficial/mapa.css:60`, `_frontend/v8/src/css/temas/oficial/mapa.css:82`, `_templates/v8/v8/zoneamento/mapa.html:1`.
- ZON-TEL-002 [implementado] O HTML do Django já traz, sem JavaScript, o título, a explicação, a lista das
  zonas por tipo e o texto vigente de cada uma, com o link para o dispositivo na lei. A ilha monta o
  mapa sobre isso. Com JavaScript, esse texto só aparece se a ilha não vier no tempo de espera
  (`--duracao-espera`).
  Evidência: `_templates/v8/v8/zoneamento/mapa.html:13`, `_templates/v8/v8/partials/zoneamento/zona.html:10`, `_frontend/v8/src/css/temas/oficial/mapa.css:76`.
- ZON-TEL-003 [implementado] Os dados das zonas vão para a ilha por `json_script`; as geometrias vêm do
  JSON do v8, comprimidas, com identificador de versão para o navegador não baixar de novo o que não
  mudou.
  Evidência: `cmj/zoneamento/views/v_mapa.py::DesenhosJsonView`, `cmj/zoneamento/services/s_telas.py::ServicoDoMapa.versao`, `_frontend/v8/src/modules/zoneamento/ilhas/MapaDoZoneamento.vue:170`.
- ZON-TEL-004 [implementado] O número de consultas ao banco não cresce com o número de zonas.
  Evidência: `cmj/zoneamento/services/s_lei.py::LeitorDaLei.das_zonas`,
  `cmj/zoneamento/services/s_telas.py::ServicoDoMapa.pagina`.
- ZON-TEL-005 [implementado] O aviso "Mapa informativo: vale o texto da lei" e o crédito ao OpenStreetMap
  ficam sempre à vista.
  Evidência: `_frontend/v8/src/modules/zoneamento/ilhas/MapaDoZoneamento.vue:91`, `_frontend/v8/src/componentes/mapas/motor.js:85`.
- ZON-TEL-006 [implementado] Um botão volta ao portal. A capa leva à tela por uma placa em "Soluções da
  Câmara", visível só a quem tem acesso (D2).
  Evidência: `_frontend/v8/src/modules/zoneamento/ilhas/MapaDoZoneamento.vue:29`,
  `cmj/cms/services/s_capa_solucoes.py::CatalogoDaCamara`.

### Mapa

- ZON-TEL-010 [implementado] Ao abrir, o mapa mostra a cidade com todas as zonas em cor suave. Uma chave
  esconde as cores e deixa só a zona escolhida.
  Evidência: `_frontend/v8/src/modules/zoneamento/ilhas/MapaDoZoneamento.vue:121`, `_frontend/v8/src/modules/zoneamento/ilhas/MapaDoZoneamento.vue:79`.
- ZON-TEL-011 [implementado] Onde a lei põe mais de uma zona, pinta por cima a de redação mais recente
  (ZON-DAD-009) ou a que recebeu a área num arquivo publicado depois (ZON-ATU-039), e as outras aparecem
  pelo contorno tracejado.
  Evidência: `cmj/zoneamento/importacao/pintura.py::CalculadorDePintura.calcular`, `cmj/zoneamento/services/s_pintura.py::PintorDoMapa.pintar`, `_frontend/v8/src/componentes/mapas/estilo.js:97`.
- ZON-TEL-012 [implementado] A zona escolhida ganha contorno forte, o resto do mapa escurece e a câmera a
  enquadra, descontando o espaço do menu, e as cores das outras zonas recuam. Quem pede menos movimento não vê a câmera viajar.
  Evidência: `_frontend/v8/src/componentes/Mapa.vue:234`, `_frontend/v8/src/componentes/mapas/estilo.js:106`, `_frontend/v8/src/modules/zoneamento/ilhas/MapaDoZoneamento.vue:183`.
- ZON-TEL-013 [implementado] Clicar num ponto com mais de uma zona escolhe a que aparece pintada ali, e a
  ficha diz quais outras a lei põe ali, cada uma clicável.
  Evidência: `cmj/zoneamento/services/s_telas.py::ServicoDoMapa.ordenar`, `_frontend/v8/src/componentes/Mapa.vue:243`, `_frontend/v8/src/modules/zoneamento/componentes/FichaDaZona.vue:63`.
- ZON-TEL-014 [implementado] Clicar fora das zonas, ou fechar a ficha, desfaz a escolha.
  Evidência: `_frontend/v8/src/componentes/Mapa.vue:243`, `_frontend/v8/src/modules/zoneamento/ilhas/MapaDoZoneamento.vue:72`.
- ZON-TEL-015 [implementado] Com o ponteiro sobre uma zona, o nome dela aparece.
  Evidência: `_frontend/v8/src/componentes/Mapa.vue:251`.
- ZON-TEL-016 [implementado] Tudo o que se faz no mapa se faz também pela lista, com o teclado. O mapa tem
  rótulo acessível, e a cor nunca é o único sinal. Ao abrir a ficha, o foco vai para o nome da zona; ao
  fechar, volta para ela na lista.
  Evidência: `_frontend/v8/src/modules/zoneamento/componentes/MenuDasZonas.vue:44`, `_frontend/v8/src/modules/zoneamento/ilhas/MapaDoZoneamento.vue:198`, `_frontend/v8/src/modules/zoneamento/ilhas/MapaDoZoneamento.vue:10`.
- ZON-TEL-017 [implementado] Sem suporte gráfico no navegador, ou se o mapa falhar, a lista e as fichas
  continuam funcionando, com uma mensagem.
  Evidência: `_frontend/v8/src/modules/zoneamento/ilhas/MapaDoZoneamento.vue:63`, `_frontend/v8/src/componentes/Mapa.vue:114`.

### Menu lateral e ficha

- ZON-TEL-020 [implementado] O menu lateral fica suspenso sobre o mapa, à esquerda, e pode ser recolhido.
  As zonas vêm agrupadas por tipo, com a cor do mapa ao lado.
  Evidência: `_frontend/v8/src/modules/zoneamento/componentes/MenuDasZonas.vue:32`, `_frontend/v8/src/modules/zoneamento/ilhas/MapaDoZoneamento.vue:40`.
- ZON-TEL-021 [implementado] Em tela estreita, o menu vira uma gaveta na parte de baixo, que abre com o
  toque e deixa o mapa à vista.
  Evidência: `_frontend/v8/src/css/temas/oficial/mapa.css:90`, `_frontend/v8/src/css/temas/oficial/mapa.css:202`.
- ZON-TEL-022 [implementado] A busca filtra as zonas pelo nome e pelo que o texto delas cita, como uma rua,
  sem diferenciar acento nem caixa. A faixa responde pelo trecho que a criou, e não pelo texto inteiro
  da zona de onde saiu.
  Evidência: `_frontend/v8/src/modules/zoneamento/zonas.js:23`, `_frontend/v8/src/modules/zoneamento/zonas.js:5`.
- ZON-TEL-023 [implementado] A ficha mostra o nome, a situação da conferência, os avisos e a observação, a
  área, o texto vigente com a lei que deu cada redação, o link para o dispositivo e a fonte do desenho
  com as leis aplicadas. Na faixa, vem primeiro o trecho que a criou.
  Evidência: `_frontend/v8/src/modules/zoneamento/componentes/FichaDaZona.vue:84`, `_frontend/v8/src/modules/zoneamento/zonas.js:45`, `cmj/zoneamento/services/s_telas.py::ServicoDoMapa.zona`.
- ZON-TEL-024 [implementado] A zona escolhida fica no endereço (`?zona=<slug>`), que pode ser compartilhado
  e já abre com ela escolhida. Zona que não existe é ignorada.
  Evidência: `_frontend/v8/src/modules/zoneamento/zonas.js:60`, `_frontend/v8/src/modules/zoneamento/ilhas/MapaDoZoneamento.vue:208`, `cmj/zoneamento/services/s_telas.py::ServicoDoMapa.pagina`.
- ZON-TEL-025 [implementado] Zona desatualizada (ZON-DAD-026) diz que a lei mudou depois do desenho.
  Evidência: `_frontend/v8/src/modules/zoneamento/componentes/FichaDaZona.vue:37`,
  `cmj/zoneamento/services/s_desenho.py::ServicoDoDesenho.desatualizado`.

### Mapa de fundo

- ZON-TEL-030 [implementado] O fundo é um recorte do OpenStreetMap em um arquivo só (`.pmtiles`), com o
  município inteiro, para os povoados também aparecerem, e uma folga em volta, versionado com o frontend e servido pelo portal. O navegador baixa dele
  só as partes que a vista pede, e nada é pedido a servidor de terceiros.
  Evidência: `_frontend/v8/src/componentes/mapas/fundo.js:5`, `_frontend/v8/src/componentes/mapas/motor.js:39`.
- ZON-TEL-031 [implementado] O nome do arquivo traz a data dos dados, e o crédito do mapa a mostra. A área
  coberta é lida do próprio arquivo. Trocar o recorte é trocar o arquivo e o nome dele, num lugar só.
  Evidência: `_frontend/v8/src/componentes/mapas/fundo.js:17`, `_frontend/v8/src/componentes/mapas/motor.js:44`.
- ZON-TEL-032 [implementado] O fundo tem a versão clara e a escura, conforme o modo da página, e os nomes
  saem em português, na fonte do tema.
  Evidência: `_frontend/v8/src/componentes/mapas/motor.js:49`, `_frontend/v8/src/componentes/Mapa.vue:126`.
- ZON-TEL-033 [implementado] A biblioteca do mapa e o fundo ficam em pedaços próprios do build, fora do que
  toda página carrega e fora do que o service worker guarda de antemão.
  Evidência: `_frontend/v8/vite.config.js:191`, `_frontend/v8/vite.config.js:65`.

## Requisitos de segurança

- ZON-TEL-080 [implementado] A página e o JSON exigem a permissão de leitura da zona
  (`zoneamento.list_zona`), além do cookie da troca de portal: anônimo vai ao login, autenticado sem
  permissão recebe 403, e o JSON responde 401 e 403. Item da varredura: 1.
  Evidência: `cmj/zoneamento/views/v_mapa.py::AcessoDoMapa`, `cmj/v8/urls_raiz.py::urlpatterns`.
- ZON-TEL-081 [implementado] O serviço lê pelo contrato dos models (`visiveis`), então quem não tem a
  permissão não recebe nada nem por outra entrada. Item 1.
  Evidência: `cmj/zoneamento/services/s_telas.py::ServicoDoMapa.publicados`.
- ZON-TEL-082 [implementado] As respostas são privadas e só trazem o que a tela mostra: nada do arquivo de
  origem, do histórico de desenhos nem de usuário. Item 2.
  Evidência: `cmj/zoneamento/views/v_mapa.py::DesenhosJsonView.get`,
  `cmj/zoneamento/services/s_telas.py::ServicoDoMapa.zona`.
- ZON-TEL-083 [implementado] Texto da lei, nomes e nomes de rua entram como texto, no HTML e no mapa, nunca
  como HTML. Item 4.
  Evidência: `_templates/v8/v8/partials/zoneamento/zona.html:10`, `_frontend/v8/src/modules/zoneamento/componentes/FichaDaZona.vue:113`, `_frontend/v8/src/componentes/mapas/motor.js:91`.
- ZON-TEL-084 [implementado] `?zona=` só serve para achar uma zona entre as que o usuário lê. Item 4.
  Evidência: `cmj/zoneamento/services/s_telas.py::ServicoDoMapa.pagina`.

## Riscos de segurança

Nenhum risco encontrado nos itens 1 a 7 no legado alcançado (2026-12-12, por leitura do código).

## Como trocar o mapa de fundo

O programa `pmtiles` (https://github.com/protomaps/go-pmtiles) recorta o arquivo do dia publicado pelo
Protomaps, que só fica no ar por alguns dias. O retângulo é o do município na malha do IBGE, com uma
folga de 5 km:

```bash
pmtiles extract https://build.protomaps.com/AAAAMMDD.pmtiles \
  _frontend/v8/src/assets/mapas/jatai-AAAAMMDD.pmtiles \
  --bbox=-52.36,-18.59,-51.10,-17.22 --maxzoom=15
```

Conferido no recorte de 2026-12-11 (6,7 MB): os povoados de Naveslândia e Estância estão nele, com
nome. Depois de gerar outro, troque o nome em `_frontend/v8/src/componentes/mapas/fundo.js` e apague o arquivo anterior.

## Dúvidas

- D1. Mapa de fundo. Opções: (a) próprio, montado com os dados do OpenStreetMap, no visual do design
  system: 223 KB comprimidos, sem prédios; (b) o recorte em `.pmtiles` previsto no plano, mais
  detalhado, com prédios e comércio, que pede um programa externo para gerar, mais duas bibliotecas,
  e um visual que não é o nosso. Recomendação: (a). Decisão: (b), o recorte pronto (2026-12-12).
- D2. De onde se chega à tela. Opções: (a) uma placa em "Soluções da Câmara", na capa, como a das
  transferências federais, visível só a quem tem acesso; (b) só pelo endereço, até a abertura ao
  público. Recomendação: (a). Decisão: (a), a placa na capa (2026-12-12).

## Fora do escopo

- Envio de arquivo e publicação: parte 3.
- O que pode em cada zona: parte 4.
- Busca por endereço, localização do aparelho e camada de lotes: sob decisão do responsável.
