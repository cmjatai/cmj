// O mapa no build (docs/specs/v8/componentes.md, V8-CMP-077, e docs/specs/zoneamento/tela.md,
// ZON-TEL-033): pedaço próprio, processo de apoio servido como JavaScript e nada guardado de antemão.
import fs from 'fs'
import path from 'path'
import { describe, expect, it, vi } from 'vitest'

const CONFIGURACAO = fs.readFileSync(path.resolve(__dirname, '../../vite.config.js'), 'utf8')

// A configuração inteira carregaria os plugins: o que interessa são as duas funções da saída.
function funcoesDaSaida() {
  const corpo = CONFIGURACAO.match(/manualChunks\(id\) (\{[\s\S]*?\n {10}\}),/)[1]
  const nome = CONFIGURACAO.match(/assetFileNames: (info => .*)/)[1]
  return new Function(`return { pedaco: function (id) ${corpo}, arquivo: ${nome} }`)()
}

describe('mapa no build', () => {
  it('V8-CMP-077, ZON-TEL-033: as bibliotecas do mapa ficam num pedaço só delas', () => {
    vi.spyOn(console, 'debug').mockImplementation(() => {})
    const { pedaco } = funcoesDaSaida()
    ;['maplibre-gl/dist/maplibre-gl.mjs', 'pmtiles/dist/esm/index.js', '@protomaps/basemaps/dist/esm/index.js', 'fflate/esm/browser.js'].forEach(
      nome => expect(pedaco(`/x/node_modules/${nome}`), nome).toBe('mapa')
    )
    expect(pedaco('/x/node_modules/vue/dist/vue.js')).toBe('vendor')
    expect(pedaco('/x/src/componentes/Mapa.vue')).toBeUndefined()
    vi.restoreAllMocks()
  })

  it('V8-CMP-077: o processo de apoio sai como .js, que o nginx entrega como JavaScript', () => {
    const { arquivo } = funcoesDaSaida()
    expect(arquivo({ names: ['maplibre-gl-worker.mjs'] })).toBe('[name]-[hash].js')
    expect(arquivo({ names: ['main.css'] })).toBe('[name]-[hash][extname]')
    expect(arquivo({})).toBe('[name]-[hash][extname]')
  })

  it('V8-CMP-077: o service worker não guarda o mapa de antemão', () => {
    const fora = CONFIGURACAO.match(/globIgnores: \[(.*)\]/)[1]
    ;['mapa-*', 'motor-*', 'maplibre-gl-worker-*', 'mapas/**'].forEach(padrao => expect(fora).toContain(`'${padrao}'`))
  })
})
