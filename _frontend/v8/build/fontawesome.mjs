// Ícones do Font Awesome no v8 (docs/specs/v8/fontawesome.md, V8-FA-002): no build, lê o pacote
// oficial `@fortawesome/fontawesome-free` e gera os arquivos que o Django lê para escrever cada
// ícone como SVG no HTML. Um arquivo por família (sólido, regular e marcas), com a largura, a altura
// e o traçado de cada ícone, e um com a versão, a atribuição, os apelidos e os nomes do Font
// Awesome 4. Nenhuma página pede esses arquivos; como o resto do dist, eles também saem entre os
// estáticos (D5 da spec).

import fs from 'fs'
import path from 'path'

export const FAMILIAS = ['solid', 'regular', 'brands']
export const PASTA_NO_DIST = 'fontawesome'
// O pacote oficial, instalado como dependência do v8.
export const PACOTE = path.resolve('node_modules/@fortawesome/fontawesome-free')

// A família do prefixo curto dos nomes do Font Awesome 4 (`metadata/shims.yml`).
const PREFIXOS = { fas: 'solid', far: 'regular', fab: 'brands' }

// `shims.yml` tem dois níveis só: o nome antigo e, abaixo, `name` e `prefix`.
export function lerNomesAntigos(texto) {
  const antigos = {}
  let atual = null
  for (const linha of texto.split('\n')) {
    const topo = linha.match(/^([a-z0-9-]+):\s*$/)
    if (topo) {
      atual = topo[1]
      antigos[atual] = { nome: atual, familia: null }
      continue
    }
    const campo = linha.match(/^\s+(name|prefix):\s*([a-z0-9-]+)\s*$/)
    if (!campo || !atual) {
      continue
    }
    if (campo[1] === 'name') {
      antigos[atual].nome = campo[2]
    } else {
      antigos[atual].familia = PREFIXOS[campo[2]] || null
    }
  }
  return Object.fromEntries(Object.entries(antigos).map(([velho, novo]) => [velho, [novo.nome, novo.familia]]))
}

export function gerarIconesFontAwesome(pastaDoPacote) {
  const ler = relativo => fs.readFileSync(path.join(pastaDoPacote, relativo), 'utf8')
  const versao = JSON.parse(ler('package.json')).version
  const metadados = JSON.parse(ler('metadata/icon-families.json'))
  const icones = Object.fromEntries(FAMILIAS.map(familia => [familia, {}]))
  const apelidos = {}
  for (const [nome, dados] of Object.entries(metadados)) {
    const desenhos = (dados.svgs && dados.svgs.classic) || {}
    for (const familia of FAMILIAS) {
      const svg = desenhos[familia]
      if (!svg) {
        continue
      }
      const traco = Array.isArray(svg.path) ? svg.path.join(' ') : svg.path
      icones[familia][nome] = [Number(svg.width), Number(svg.height), traco]
    }
    for (const apelido of (dados.aliases && dados.aliases.names) || []) {
      apelidos[apelido] = nome
    }
  }
  const nomes = {
    versao,
    licenca: 'CC BY 4.0, https://fontawesome.com/license/free',
    apelidos,
    antigos: lerNomesAntigos(ler('metadata/shims.yml')),
  }
  return {
    'nomes.json': JSON.stringify(nomes),
    ...Object.fromEntries(FAMILIAS.map(familia => [`${familia}.json`, JSON.stringify(icones[familia])])),
  }
}

// Plugin do Vite: só no build, grava os arquivos em `dist/v8/fontawesome/`.
export function iconesFontAwesome(pastaDoPacote = PACOTE) {
  return {
    name: 'icones-fontawesome',
    apply: 'build',
    generateBundle() {
      for (const [arquivo, conteudo] of Object.entries(gerarIconesFontAwesome(pastaDoPacote))) {
        this.emitFile({ type: 'asset', fileName: `${PASTA_NO_DIST}/${arquivo}`, source: conteudo })
      }
    },
  }
}
