// O estilo do mapa (docs/specs/v8/componentes.md, V8-CMP-072 a 074): funções puras que juntam o fundo
// às áreas, com as cores dos tokens do tema em vigor. Nada aqui importa a biblioteca do mapa.
import { colecao, feicao, foraDe } from '~@/componentes/mapas/geometria'

// Cores do desenho que não são das áreas.
export const TOKENS_DO_MAPA = {
  contorno: '--cor-texto',
  halo: '--cor-superficie',
  sombra: '--cor-scrim',
  nome: '--cor-texto',
  nomeSuave: '--cor-texto-suave'
}

// `estilo` é o CSSStyleDeclaration calculado de um elemento da página.
export function corDoToken(estilo, token) {
  return estilo.getPropertyValue(token).trim()
}

export function coresDoMapa(estilo) {
  return Object.fromEntries(Object.entries(TOKENS_DO_MAPA).map(([nome, token]) => [nome, corDoToken(estilo, token)]))
}

export function coresDosNomes(estilo) {
  const { nome, nomeSuave, halo } = coresDoMapa(estilo)
  return { forte: nome, suave: nomeSuave, halo }
}

// As áreas em duas coleções: o contorno de todas e a parte que cada uma pinta. A que não pinta
// inteira leva `parcial`, e o contorno dela sai tracejado.
export function colecoesDasAreas(areas, estilo) {
  const contornos = []
  const pinturas = []
  // a de maior precedência vem primeiro na lista e é desenhada por último
  for (const area of [...areas].reverse()) {
    const propriedades = { id: area.id, nome: area.nome, cor: corDoToken(estilo, area.cor), parcial: Boolean(area.pintura) }
    contornos.push(feicao(area.geometria, propriedades))
    const pintura = area.pintura || area.geometria
    if (pintura.coordinates.length) {
      pinturas.push(feicao(pintura, propriedades))
    }
  }
  return { contornos: colecao(contornos), pinturas: colecao(pinturas) }
}

export function colecoesDaEscolhida(area, estilo) {
  return {
    escolhida: area ? colecao([feicao(area.geometria, { cor: corDoToken(estilo, area.cor) })]) : colecao(),
    sombra: area ? colecao([feicao(foraDe(area.geometria))]) : colecao()
  }
}

// Com uma área escolhida, as outras recuam: a cor dela é a que aparece. Sobre outras áreas
// (`sobre`), a cor é mais forte, para não se misturar com a de baixo.
export function opacidades(pintar, temEscolhida = false, sobre = false) {
  if (!pintar) {
    return { pintura: 0, contorno: 0 }
  }
  if (sobre) {
    return { pintura: temEscolhida ? 0.45 : 0.75, contorno: 0.9 }
  }
  return temEscolhida ? { pintura: 0.2, contorno: 0.45 } : { pintura: 0.42, contorno: 0.8 }
}

// As áreas de baixo aparecem de leve, ou com a cor normal na prévia.
export function opacidadesDeBaixo(previa) {
  return previa ? { pintura: 0.42, contorno: 0.8 } : { pintura: 0.14, contorno: 0.45 }
}

// `camadasDoFundo`: as camadas do estilo do fundo. Os nomes ficam por cima das áreas.
export function montarEstilo({ camadasDoFundo, endereco, simbolos, areas, abaixo = [], previa = false, escolhida, pintar, estilo }) {
  const cores = coresDoMapa(estilo)
  const deBaixo = colecoesDasAreas(abaixo, estilo)
  const opacidadeDeBaixo = opacidadesDeBaixo(previa)
  const { contornos, pinturas } = colecoesDasAreas(areas, estilo)
  const daEscolhida = colecoesDaEscolhida(escolhida, estilo)
  const { pintura, contorno } = opacidades(pintar, Boolean(escolhida), abaixo.length > 0)
  const geojson = data => ({ type: 'geojson', data })
  return {
    version: 8,
    sprite: simbolos,
    sources: {
      fundo: { type: 'vector', url: `pmtiles://${endereco}` },
      'abaixo-pinturas': geojson(deBaixo.pinturas),
      'abaixo-contornos': geojson(deBaixo.contornos),
      pinturas: geojson(pinturas),
      contornos: geojson(contornos),
      sombra: geojson(daEscolhida.sombra),
      escolhida: geojson(daEscolhida.escolhida)
    },
    layers: [
      ...camadasDoFundo.filter(camada => camada.type !== 'symbol'),
      { id: 'abaixo-pintura', type: 'fill', source: 'abaixo-pinturas', paint: { 'fill-color': ['get', 'cor'], 'fill-opacity': opacidadeDeBaixo.pintura, 'fill-antialias': false } },
      { id: 'abaixo-contorno', type: 'line', source: 'abaixo-contornos', paint: { 'line-color': ['get', 'cor'], 'line-width': 1, 'line-opacity': opacidadeDeBaixo.contorno } },
      { id: 'areas-pintura', type: 'fill', source: 'pinturas', paint: { 'fill-color': ['get', 'cor'], 'fill-opacity': pintura, 'fill-antialias': false } },
      { id: 'areas-contorno', type: 'line', source: 'contornos', filter: ['!', ['get', 'parcial']], paint: { 'line-color': ['get', 'cor'], 'line-width': 1.2, 'line-opacity': contorno } },
      {
        id: 'areas-tracejado',
        type: 'line',
        source: 'contornos',
        filter: ['get', 'parcial'],
        paint: { 'line-color': ['get', 'cor'], 'line-width': 2, 'line-dasharray': [3, 2], 'line-opacity': contorno }
      },
      { id: 'sombra', type: 'fill', source: 'sombra', paint: { 'fill-color': cores.sombra, 'fill-opacity': 0.5, 'fill-antialias': false } },
      { id: 'escolhida-pintura', type: 'fill', source: 'escolhida', paint: { 'fill-color': ['get', 'cor'], 'fill-opacity': 0.35 } },
      { id: 'escolhida-halo', type: 'line', source: 'escolhida', layout: { 'line-join': 'round' }, paint: { 'line-color': cores.halo, 'line-width': 7 } },
      { id: 'escolhida-contorno', type: 'line', source: 'escolhida', layout: { 'line-join': 'round' }, paint: { 'line-color': cores.contorno, 'line-width': 3 } },
      ...camadasDoFundo.filter(camada => camada.type === 'symbol')
    ]
  }
}
