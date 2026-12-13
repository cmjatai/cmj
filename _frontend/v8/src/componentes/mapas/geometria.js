// Geometria do mapa (docs/specs/v8/componentes.md, V8-CMP-073 e 074): funções puras sobre
// MultiPolygon em GeoJSON, com longitude e latitude.

const MUNDO = [[-180, -85], [180, -85], [180, 85], [-180, 85], [-180, -85]]

export function contem(geometria, [x, y]) {
  let dentro = false
  for (const poligono of geometria.coordinates) {
    for (const anel of poligono) {
      for (let i = 0, j = anel.length - 1; i < anel.length; j = i++) {
        const [xi, yi] = anel[i]
        const [xj, yj] = anel[j]
        if (yi > y !== yj > y && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) {
          dentro = !dentro
        }
      }
    }
  }
  return dentro
}

// As áreas que contêm o ponto: primeiro a que aparece pintada ali, e as outras na ordem em que vieram,
// da maior precedência para a menor.
export function areasNoPonto(areas, ponto) {
  const ali = areas.filter(area => contem(area.geometria, ponto))
  const pintada = ali.find(area => !area.pintura || contem(area.pintura, ponto))
  return pintada ? [pintada, ...ali.filter(area => area !== pintada)] : ali
}

// [oeste, sul, leste, norte], ou null sem geometria.
export function limitesDe(geometria) {
  const pontos = geometria.coordinates.flat(2)
  if (!pontos.length) {
    return null
  }
  const xs = pontos.map(ponto => ponto[0])
  const ys = pontos.map(ponto => ponto[1])
  return [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)]
}

// Tudo menos a área: é o que escurece quando ela está escolhida. O vazio de dentro da área também
// escurece, porque volta como polígono à parte.
export function foraDe(geometria) {
  const mundo = [MUNDO, ...geometria.coordinates.map(poligono => poligono[0])]
  const vazios = geometria.coordinates.flatMap(poligono => poligono.slice(1).map(anel => [anel]))
  return { type: 'MultiPolygon', coordinates: [mundo, ...vazios] }
}

export function feicao(geometria, propriedades = {}) {
  return { type: 'Feature', properties: propriedades, geometry: geometria }
}

export function colecao(feicoes = []) {
  return { type: 'FeatureCollection', features: feicoes }
}

// O ponto trazido para dentro de [oeste, sul, leste, norte].
export function prender([x, y], [oeste, sul, leste, norte]) {
  return [Math.min(Math.max(x, oeste), leste), Math.min(Math.max(y, sul), norte)]
}
