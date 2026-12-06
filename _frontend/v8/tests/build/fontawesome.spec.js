// Ícones do Font Awesome para o Django (docs/specs/v8/fontawesome.md, V8-FA-002): o passo do build
// lê o pacote oficial e gera um arquivo por família e um com os nomes. Testado com um pacote mínimo
// no formato do oficial.
import fs from 'fs'
import os from 'os'
import path from 'path'
import { afterEach, describe, expect, it } from 'vitest'
import { gerarIconesFontAwesome, iconesFontAwesome, lerNomesAntigos } from '../../build/fontawesome.mjs'

const METADADOS = {
  gear: {
    aliases: { names: ['cog'] },
    svgs: { classic: { solid: { width: '512', height: '512', path: 'M1 1z' } } }
  },
  newspaper: {
    svgs: {
      classic: {
        solid: { width: '512', height: '512', path: 'M2 2z' },
        regular: { width: '512', height: '512', path: 'M3 3z' }
      }
    }
  },
  searchengin: {
    svgs: { classic: { brands: { width: '460', height: '512', path: 'M4 4z' } } }
  }
}
const SHIMS = 'area-chart:\n  name: chart-area\nfile-o:\n  prefix: far\n  name: file\nfacebook:\n  prefix: fab\n'

describe('arquivos dos ícones do Font Awesome', () => {
  let pasta

  afterEach(() => {
    if (pasta) fs.rmSync(pasta, { recursive: true, force: true })
    pasta = null
  })

  function pacote() {
    pasta = fs.mkdtempSync(path.join(os.tmpdir(), 'fa-'))
    fs.mkdirSync(path.join(pasta, 'metadata'))
    fs.writeFileSync(path.join(pasta, 'package.json'), JSON.stringify({ version: '7.3.1' }))
    fs.writeFileSync(path.join(pasta, 'metadata/icon-families.json'), JSON.stringify(METADADOS))
    fs.writeFileSync(path.join(pasta, 'metadata/shims.yml'), SHIMS)
    return pasta
  }

  it('V8-FA-002: um arquivo por família e um com a versão, os apelidos e os nomes antigos', () => {
    const arquivos = gerarIconesFontAwesome(pacote())
    expect(Object.keys(arquivos).sort()).toEqual(['brands.json', 'nomes.json', 'regular.json', 'solid.json'])
    expect(JSON.parse(arquivos['solid.json'])).toEqual({ gear: [512, 512, 'M1 1z'], newspaper: [512, 512, 'M2 2z'] })
    expect(JSON.parse(arquivos['regular.json'])).toEqual({ newspaper: [512, 512, 'M3 3z'] })
    expect(JSON.parse(arquivos['brands.json'])).toEqual({ searchengin: [460, 512, 'M4 4z'] })
    const nomes = JSON.parse(arquivos['nomes.json'])
    expect(nomes.versao).toBe('7.3.1')
    expect(nomes.licenca).toContain('CC BY 4.0')
    expect(nomes.apelidos).toEqual({ cog: 'gear' })
    expect(nomes.antigos).toEqual({
      'area-chart': ['chart-area', null],
      'file-o': ['file', 'regular'],
      facebook: ['facebook', 'brands']
    })
  })

  it('V8-FA-002: o plugin só roda no build e grava os arquivos na pasta dos ícones', () => {
    const plugin = iconesFontAwesome(pacote())
    expect(plugin.apply).toBe('build')
    const emitidos = []
    plugin.generateBundle.call({ emitFile: arquivo => emitidos.push(arquivo) })
    expect(emitidos.map(arquivo => arquivo.fileName).sort()).toEqual([
      'fontawesome/brands.json',
      'fontawesome/nomes.json',
      'fontawesome/regular.json',
      'fontawesome/solid.json'
    ])
    expect(emitidos.every(arquivo => arquivo.type === 'asset' && typeof arquivo.source === 'string')).toBe(true)
  })

  it('V8-FA-004: lê os nomes do Font Awesome 4 do shims.yml', () => {
    expect(lerNomesAntigos('a:\n  name: b\nc:\n  prefix: far\n')).toEqual({ a: ['b', null], c: ['c', 'regular'] })
  })
})
