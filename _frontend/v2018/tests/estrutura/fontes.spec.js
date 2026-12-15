// Regras conferidas lendo os arquivos: de onde vêm as fontes, os ícones e o resto do CSS.
import fs from 'fs'
import path from 'path'
import { pathToFileURL } from 'url'
import * as sass from 'sass'
import { describe, expect, it } from 'vitest'

const RAIZ = path.resolve(__dirname, '../..')
const FRONTENDS = path.resolve(RAIZ, '..')
const MODULOS = path.join(RAIZ, 'node_modules')

// `@import` ou `url()` com endereço de outro servidor, com ou sem o protocolo. O `data:` e o
// `xmlns` dentro dele não são pedidos à rede.
const PEDIDO_EXTERNO = /(?:@import\s*(?:url\(\s*)?|url\(\s*|image-set\(\s*)["']?(?:https?:)?\/\/[^\s"')]+/gi

// Famílias que o computador de quem lê já tem, e as palavras genéricas do CSS.
const DO_SISTEMA = [
  'arial', 'helvetica', 'courier', 'courier new', 'sans-serif', 'monospace', 'inherit',
  // Nunca teve arquivo: sai na Helvetica, que vem depois dela na regra.
  'sourcesansprosemibold'
]

function arquivos (pasta, extensoes) {
  return fs.readdirSync(pasta, { withFileTypes: true }).flatMap(item => {
    const caminho = path.join(pasta, item.name)
    if (item.isDirectory()) {
      return arquivos(caminho, extensoes)
    }
    return extensoes.some(extensao => item.name.endsWith(extensao)) ? [caminho] : []
  })
}

// CSS que o build leva dos pacotes sem passar pelo app.scss: importado em JS ou, no TinyMCE, copiado
// pelo vue.config.js.
const CSS_DOS_PACOTES = [
  '@fortawesome/fontawesome-free/css',
  '@phosphor-icons/web/src',
  'jquery-ui-themes/themes/pepper-grinder',
  'tinymce/skins',
  'vue-resize/dist'
]

// O comentário de linha só conta no começo dela: no meio, o `//` pode ser do próprio endereço.
function semComentarios (texto) {
  return texto.replace(/\/\*[\s\S]*?\*\//g, '').replace(/^\s*\/\/.*$/gm, '')
}

// O CSS de um arquivo: ele inteiro ou, no componente Vue, só os blocos <style>.
function css (caminho) {
  const texto = fs.readFileSync(caminho, 'utf8')
  const estilo = caminho.endsWith('.vue')
    ? [...texto.matchAll(/<style[^>]*>([\s\S]*?)<\/style>/g)].map(bloco => bloco[1]).join('\n')
    : texto
  return semComentarios(estilo)
}

function pedidosExternos (texto) {
  return texto.match(PEDIDO_EXTERNO) || []
}

// O CSS do portal depois do Sass. O `~` é do webpack: aponta para node_modules.
function cssDoPortal () {
  return sass.compile(path.join(RAIZ, 'src/__globals/2018/scss/app.scss'), {
    logger: sass.Logger.silent,
    importers: [{
      findFileUrl: url => url.startsWith('~') ? pathToFileURL(path.join(MODULOS, url.slice(1))) : null
    }]
  }).css
}

function familias (texto) {
  return [...texto.matchAll(/font-family:\s*([^;}]+)/g)]
    .flatMap(achado => achado[1].replace('!important', '').split(','))
    .map(nome => nome.trim().replace(/["']/g, '').toLowerCase())
    .filter(nome => nome && !nome.startsWith('var('))
}

describe('fontes e ícones', () => {
  it.each([
    '@import url(https://fonts.exemplo.org/css?family=Lato);',
    '@import "//cdn.exemplo.org/a.css";',
    '@import"https://cdn.exemplo.org/a.css";',
    'a { background: image-set("https://exemplo.org/a.png" 1x); }',
    "a { background: url( 'http://exemplo.org/a.png' ); }"
  ])('V2018-EST-017: a varredura reconhece %s', exemplo => {
    expect(pedidosExternos(exemplo)).toHaveLength(1)
  })

  it('V2018-EST-017: a varredura ignora o que não vai à rede', () => {
    const exemplo = `
      // @import url(https://fonts.exemplo.org/css?family=Lato);
      /* url(https://exemplo.org/a.png) */
      a { background: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg'/%3E"); }
      b { background: url(~@/assets/img/a.png); }`
    expect(pedidosExternos(semComentarios(exemplo))).toEqual([])
  })

  it.each(['v2018', 'v6', 'v8'])('V2018-EST-017: o CSS do %s não pede nada a outro servidor', frontend => {
    const src = path.join(FRONTENDS, frontend, 'src')
    const fontes = arquivos(src, ['.scss', '.css', '.vue'])
    expect(fontes.length).toBeGreaterThan(0)
    const externos = fontes.flatMap(caminho =>
      pedidosExternos(css(caminho)).map(pedido => `${path.relative(src, caminho)}: ${pedido}`))
    expect(externos).toEqual([])
  })

  it.each(CSS_DOS_PACOTES)('V2018-EST-017: o CSS de %s não pede nada a outro servidor', pacote => {
    const folhas = arquivos(path.join(MODULOS, pacote), ['.css'])
    expect(folhas.length).toBeGreaterThan(0)
    expect(folhas.flatMap(caminho => pedidosExternos(css(caminho)))).toEqual([])
  })

  describe('CSS do portal compilado', () => {
    const compilado = cssDoPortal()
    const blocos = compilado.match(/@font-face\s*{[^}]*}/g) || []
    const declaradas = new Set(blocos.flatMap(familias))

    it('V2018-EST-017: não pede nada a outro servidor, nem pelo que vem dos pacotes', () => {
      expect(pedidosExternos(semComentarios(compilado))).toEqual([])
    })

    it('V2018-EST-018: todo arquivo de fonte declarado existe no pacote', () => {
      const enderecos = blocos.flatMap(bloco => [...bloco.matchAll(/url\("([^"]+)"\)/g)].map(achado => achado[1]))
      expect(enderecos.length).toBeGreaterThanOrEqual(blocos.length)
      const faltam = enderecos.filter(endereco =>
        !endereco.startsWith('~') || !fs.existsSync(path.join(MODULOS, endereco.slice(1).split('?')[0])))
      expect(faltam).toEqual([])
    })

    it('V2018-EST-018: toda família escrita no src é declarada ou é do sistema, e toda declarada é usada', () => {
      const usadas = new Set(arquivos(path.join(RAIZ, 'src'), ['.scss', '.vue'])
        .filter(caminho => path.basename(caminho) !== '_fontes.scss')
        .flatMap(caminho => familias(css(caminho))))
      expect([...usadas].filter(nome => !declaradas.has(nome) && !DO_SISTEMA.includes(nome))).toEqual([])
      expect([...declaradas].filter(nome => !usadas.has(nome))).toEqual(['bootstrap-icons'])
    })

    it('V2018-EST-019: a Lato só tem os pesos 100 e 300', () => {
      const pesos = blocos.filter(bloco => bloco.includes('"Lato"'))
        .map(bloco => bloco.match(/font-weight:\s*([^;]+)/)[1])
      expect([...new Set(pesos)].sort()).toEqual(['100', '300'])
    })
  })
})
