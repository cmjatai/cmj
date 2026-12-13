// Regras do CSS dos temas, conferidas lendo os arquivos (docs/specs/v8/temas.md).
import fs from 'fs'
import path from 'path'
import { describe, expect, it } from 'vitest'
import {
  PASTA_CSS,
  PASTA_TEMAS,
  RAIZ,
  arquivosDoTema,
  blocos,
  blocosDeCor,
  contraste,
  cores,
  declaracoes,
  ler,
  partesDoSeletor,
  pastasDeTema,
  resolvedor,
  semComentarios,
  variaveis
} from './apoio'

const OFICIAL = path.join(PASTA_TEMAS, 'oficial')
const tokensOficial = () => ler(path.join(OFICIAL, 'tokens.css'))

// Todo CSS e todo .vue de src/, menos os assets.
function fontes(pasta = path.join(RAIZ, 'src')) {
  return fs.readdirSync(pasta, { withFileTypes: true }).flatMap(item => {
    const caminho = path.join(pasta, item.name)
    if (item.isDirectory()) {
      return item.name === 'assets' ? [] : fontes(caminho)
    }
    return /\.(css|vue)$/.test(item.name) ? [caminho] : []
  })
}

const ehTokens = caminho => /[\\/]css[\\/]temas[\\/][a-z][a-z0-9-]*[\\/]tokens\.css$/.test(caminho)

describe('CSS dos temas', () => {
  it('V8-TEMA-010: o oficial reúne o CSS padrão e é o único com @theme', () => {
    const indice = semComentarios(ler(path.join(OFICIAL, 'index.css')))
    const importados = [...indice.matchAll(/@import\s+"\.\/([a-z-]+\.css)"/g)].map(m => m[1])
    expect(importados[0]).toBe('tokens.css')
    ;['shell.css', 'componentes.css', 'overlays.css'].forEach(arquivo => {
      expect(importados).toContain(arquivo)
    })
    importados.forEach(arquivo => expect(fs.existsSync(path.join(OFICIAL, arquivo)), arquivo).toBe(true))
    expect(arquivosDoTema('oficial').map(f => path.basename(f)).sort()).toEqual(
      ['index.css', ...importados].sort()
    )

    const comTheme = fontes().filter(f => /@theme\b/.test(semComentarios(ler(f))))
    expect(comTheme.map(f => path.relative(PASTA_CSS, f))).toEqual(['temas/oficial/tokens.css'])
  })

  it('V8-TEMA-011: camadas e movimento só têm valor no oficial', () => {
    const fora = pastasDeTema()
      .filter(nome => nome !== 'oficial')
      .flatMap(nome => arquivosDoTema(nome))
      .filter(f => /^\s*--(?:z-[a-z]+|duracao[a-z-]*|curva|desfoque)\s*:/m.test(ler(f)))
    expect(fora).toEqual([])
    expect(tokensOficial()).toMatch(/--z-popover:\s*\d+/)
    expect(tokensOficial()).toMatch(/--duracao:\s*\d+ms/)
    // A linha da rolagem fina passa por cima de todas as camadas (V8-OVL-001).
    const camadas = [...tokensOficial().matchAll(/--z-([a-z]+):\s*(\d+);/g)]
    expect(camadas.map(([, nome]) => nome)).toEqual([
      'base', 'sticky', 'drawer', 'modal', 'toast', 'popover', 'rolagem'
    ])
    const alturas = camadas.map(([, , valor]) => Number(valor))
    expect([...alturas].sort((a, b) => a - b)).toEqual(alturas)
  })

  it('V8-SHELL-066: todo texto do topo se lê sobre o vidro, com qualquer fundo, em todo tema', () => {
    const parte = /--cor-topo-vidro: color-mix\(in srgb, var\(--cor-topo\) (\d+)%, transparent\);/g
    const partes = [...tokensOficial().matchAll(parte)].map(m => Number(m[1]) / 100)
    expect(partes).toHaveLength(3)
    expect(new Set(partes).size).toBe(1)
    const canais = hex => [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16))
    const misturar = (hex, fundo) =>
      '#' +
      canais(hex)
        .map((c, i) => Math.round(c * partes[0] + canais(fundo)[i] * (1 - partes[0])))
        .map(c => c.toString(16).padStart(2, '0'))
        .join('')
    const baixos = []
    pastasDeTema().forEach(nome => {
      ;['claro', 'escuro'].forEach(modo => {
        const cor = resolvedor(nome, modo)
        ;['#000000', '#ffffff'].forEach(fundo => {
          const vidro = misturar(cor('--cor-topo'), fundo)
          // O texto pede 4,5:1; a barra da página atual e os ícones coloridos, 3:1.
          ;[['sobre-topo', 4.5], ['acento-forte', 3], ['acento', 3], ['primaria', 3]].forEach(([frente, minimo]) => {
            const razao = contraste(cor(`--cor-${frente}`), vidro)
            if (!(razao >= minimo)) {
              baixos.push(`${nome} ${modo} ${fundo}: ${frente} = ${razao.toFixed(2)}`)
            }
          })
        })
      })
    })
    expect(baixos).toEqual([])

    // No alto contraste, o topo é opaco.
    const contrasteAlto = ler(path.join(PASTA_TEMAS, 'contraste', 'tokens.css'))
    const opacos = [...contrasteAlto.matchAll(/--cor-topo: (#\w+);\s*--cor-topo-vidro: (#\w+);/g)]
    expect(opacos).toHaveLength(3)
    opacos.forEach(([, topo, vidro]) => expect(vidro).toBe(topo))
  })

  it('V8-TEMA-013: no oficial, toda cor tem valor no claro, no escuro e sem modo escolhido', () => {
    const { claro, escuro, sistema } = blocosDeCor(tokensOficial(), ':root')
    expect(cores(claro.corpo).length).toBeGreaterThan(15)
    expect(cores(escuro.corpo)).toEqual(cores(claro.corpo))
    expect(cores(sistema.corpo)).toEqual(cores(claro.corpo))
    expect(claro.corpo).toMatch(/color-scheme:\s*light/)
    expect(escuro.corpo).toMatch(/color-scheme:\s*dark/)
    expect(sistema.corpo).toMatch(/color-scheme:\s*dark/)
  })

  it('V8-TEMA-018: a paleta da casa é só do oficial, com valor fixo, e só as cores a usam', () => {
    const { claro } = blocosDeCor(tokensOficial(), ':root')
    const tons = [...declaracoes(claro.corpo).matchAll(/(--paleta-[a-z0-9-]+)\s*:\s*([^;]+);/g)]
    expect(tons.length).toBeGreaterThan(20)
    tons.forEach(([, nome, valor]) => expect(valor, nome).toMatch(/^#[0-9a-f]{6}$/))
    // quem a usa é o valor de uma --cor-*, e mais ninguém
    semComentarios(tokensOficial())
      .split('\n')
      .filter(linha => linha.includes('var(--paleta-'))
      .forEach(linha => expect(linha).toMatch(/^\s*--cor-[a-z0-9-]+: var\(--paleta-[a-z0-9-]+\);$/))
    const fora = fontes()
      .filter(f => f !== path.join(OFICIAL, 'tokens.css'))
      .filter(f => /--paleta-/.test(semComentarios(ler(f))))
    expect(fora).toEqual([])
  })

  it('V8-TEMA-019: texto, ação, foco e acento têm contraste no claro e no escuro, em todo tema', () => {
    const pares = [
      ['texto', 'fundo', 7],
      ['texto', 'superficie-2', 7],
      ['texto-suave', 'fundo', 4.5],
      ['texto-suave', 'superficie-2', 4.5],
      ['primaria', 'superficie', 4.5],
      ['primaria', 'fundo', 4.5],
      ['sobre-primaria', 'primaria', 4.5],
      ['sobre-perigo', 'perigo', 4.5],
      ['sucesso', 'superficie', 4.5],
      ['aviso', 'superficie', 4.5],
      ['info', 'superficie', 4.5],
      ['perigo', 'superficie', 4.5],
      ['acento-forte', 'superficie', 4.5],
      ['acento-forte', 'acento-suave', 4.5],
      ['acento', 'superficie', 3],
      ['realce', 'fundo', 3],
      ['sobre-topo', 'topo', 7],
      ['sobre-profunda', 'profunda', 4.5],
      ['realce-profunda', 'profunda', 3],
      ['sobre-zona', 'zona', 4.5],
      ['sobre-primaria', 'acento', 4.5]
    ]
    const baixos = []
    pastasDeTema().forEach(nome => {
      ;['claro', 'escuro'].forEach(modo => {
        const cor = resolvedor(nome, modo)
        pares.forEach(([frente, tras, minimo]) => {
          const razao = contraste(cor(`--cor-${frente}`), cor(`--cor-${tras}`))
          if (!(razao >= minimo)) {
            baixos.push(`${nome} ${modo}: ${frente} sobre ${tras} = ${razao.toFixed(2)}`)
          }
        })
      })
    })
    expect(baixos).toEqual([])
  })

  it('CMS-CAP-031: na zona da capa, o crédito, mais suave, ainda se lê, em todo tema', () => {
    const capa = semComentarios(ler(path.join(OFICIAL, 'capa.css')))
    const mistura = /\[data-cms="credito"\] \{\s*color: color-mix\(in srgb, var\(--cor-sobre-zona\) (\d+)%, var\(--cor-zona\)\);/
    const parte = Number(mistura.exec(capa)[1]) / 100
    const canais = hex => [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16))
    pastasDeTema().forEach(nome => {
      ;['claro', 'escuro'].forEach(modo => {
        const cor = resolvedor(nome, modo)
        const [letra, zona] = [cor('--cor-sobre-zona'), cor('--cor-zona')]
        const credito = canais(letra).map((c, i) => Math.round(c * parte + canais(zona)[i] * (1 - parte)))
        const hex = '#' + credito.map(c => c.toString(16).padStart(2, '0')).join('')
        expect(contraste(hex, zona), `${nome} ${modo}`).toBeGreaterThanOrEqual(4.5)
      })
    })
  })

  it('V8-TEMA-030: o link sob o ponteiro muda de cor, sem sublinhado, e se lê em todo tema', () => {
    pastasDeTema().forEach(nome => {
      ;['claro', 'escuro'].forEach(modo => {
        const cor = resolvedor(nome, modo)
        const ponteiro = cor('--cor-link-ponteiro')
        ;['fundo', 'superficie', 'superficie-2', 'topo'].forEach(fundo => {
          expect(contraste(ponteiro, cor(`--cor-${fundo}`)), `${nome} ${modo} ${fundo}`).toBeGreaterThanOrEqual(4.5)
        })
        ;['profunda', 'zona'].forEach(fundo => {
          const razao = contraste(cor('--cor-link-ponteiro-profunda'), cor(`--cor-${fundo}`))
          expect(razao, `${nome} ${modo} ${fundo}`).toBeGreaterThanOrEqual(4.5)
        })
        expect([cor('--cor-primaria'), cor('--cor-texto')], `${nome} ${modo}`).not.toContain(ponteiro)
      })
    })
    const shell = semComentarios(ler(path.join(OFICIAL, 'shell.css')))
    expect(shell).toMatch(
      /\.v8-body a:is\(:hover, :focus-visible\) \{\s*color: var\(--v8-link-ponteiro, var\(--cor-link-ponteiro\)\);/
    )
    // só o tema de alto contraste sublinha, e em todo link, com o ponteiro ou sem ele
    const sublinham = fontes().filter(f => /(?:text-decoration(?:-line)?:|@apply[^;]*)\s*underline/.test(semComentarios(ler(f))))
    expect(sublinham.map(f => path.relative(PASTA_CSS, f))).toEqual(['temas/contraste/regras.css'])
  })

  it('V8-TEMA-031: a imagem de um link cresce sob o ponteiro, e o link corta a sobra', () => {
    const elementos = semComentarios(ler(path.join(OFICIAL, 'elementos.css')))
    ;[
      '[data-cms="galeria"] > li > a:not([class]):has(> img)',
      '[data-cms="miniatura"]:not([class]) {',
      'figure[data-alinhamento]:not([class]) > a:not([class]):has(> img)'
    ].forEach(alvo => {
      const bloco = elementos.slice(elementos.lastIndexOf(alvo))
      expect(bloco.slice(0, bloco.indexOf('}')), alvo).toContain('overflow: hidden;')
    })
    // o zoom só existe com ponteiro que paira e para quem não pediu menos movimento
    const componentes = semComentarios(ler(path.join(OFICIAL, 'componentes.css')))
    const inicio = componentes.indexOf('@media (hover: hover) and (prefers-reduced-motion: no-preference)')
    expect(inicio).toBeGreaterThan(0)
    expect(componentes.match(/scale: 1\.05;/g)).toHaveLength(1)
    expect(componentes.indexOf('scale: 1.05;')).toBeGreaterThan(inicio)
    expect(componentes.slice(inicio)).toMatch(/transition: scale var\(--duracao-zoom\) var\(--curva\);/)
  })

  it('V8-TEMA-029: cada grupo tem matiz próprio, legível no cheio e no suave, em todo tema', () => {
    pastasDeTema().forEach(nome => {
      ;['claro', 'escuro'].forEach(modo => {
        const cor = resolvedor(nome, modo)
        ;[1, 2, 3].forEach(n => {
          const onde = `${nome} ${modo} ${n}`
          expect(contraste(cor(`--cor-sobre-grupo-${n}`), cor(`--cor-grupo-${n}`)), onde).toBeGreaterThanOrEqual(4.5)
          expect(contraste(cor('--cor-texto'), cor(`--cor-grupo-${n}-suave`)), onde).toBeGreaterThanOrEqual(7)
        })
      })
    })
    const oficial = resolvedor('oficial', 'claro')
    const cheias = [1, 2, 3].map(n => oficial(`--cor-grupo-${n}`))
    expect(new Set(cheias).size).toBe(3)
    expect(cheias).not.toContain(oficial('--cor-acento'))
  })

  it('V8-TEMA-019: o único botão na cor de acento é o da pesquisa da capa', () => {
    const laranjas = fontes()
      .filter(f => f.endsWith('.css') && !ehTokens(f))
      .flatMap(f => blocos(ler(f)))
      .filter(b => /v8-btn/.test(b.seletor) && /--cor-acento|--cor-brise/.test(declaracoes(b.corpo)))
      .map(b => b.seletor)
    expect(laranjas).toEqual([
      '.v8-pesquisa-linha > .v8-btn-primario',
      '.v8-pesquisa-linha > .v8-btn-primario:hover'
    ])
  })

  it('V8-TEMA-026: a fonte é servida pelo portal, com a licença ao lado, e nada vem de fora', () => {
    const css = semComentarios(tokensOficial())
    const faces = [...css.matchAll(/@font-face\s*\{([^}]*)\}/g)].map(m => m[1])
    expect(faces.length).toBe(1)
    const endereco = /url\("([^"]+)"\)/.exec(faces[0])[1]
    expect(endereco).toMatch(/^\/fonts\//)
    expect(fs.existsSync(path.join(RAIZ, 'src/assets', endereco))).toBe(true)
    expect(fs.existsSync(path.join(RAIZ, 'src/assets/fonts/archivo-OFL.txt'))).toBe(true)
    expect(faces[0]).toMatch(/font-display:\s*swap/)
    expect(css).toMatch(/--fonte-base:\s*"Archivo", system-ui/)
    expect(fontes().filter(f => /https?:\/\//.test(semComentarios(ler(f))) && f.endsWith('.css'))).toEqual([])
  })

  it('V8-TEMA-027: o texto corrido das páginas para na largura de leitura', () => {
    const css = semComentarios(ler(path.join(OFICIAL, 'elementos.css')))
    expect(css).toMatch(/\[data-cms="pagina"\]:not\(\[class\]\) :where\(p[^{]+\{\s*max-width: var\(--largura-leitura\);/)
  })

  it('V8-TEMA-028: nenhum arquivo que o service worker guarda passa do limite dele', () => {
    const limite = 2 * 1024 * 1024
    // o mapa de fundo fica fora do que ele guarda (V8-CMP-077), e só por isso pode ser maior
    const foraDoServiceWorker = path.join(RAIZ, 'src/assets/mapas')
    expect(ler(path.join(RAIZ, 'vite.config.js'))).toMatch(/globIgnores: \[[^\]]*'mapas\/\*\*'/)
    const grandes = []
    const ver = pasta => fs.readdirSync(pasta, { withFileTypes: true }).forEach(item => {
      const caminho = path.join(pasta, item.name)
      if (item.isDirectory()) {
        if (caminho !== foraDoServiceWorker) {
          ver(caminho)
        }
      } else if (fs.statSync(caminho).size > limite) {
        grandes.push(path.relative(RAIZ, caminho))
      }
    })
    ver(path.join(RAIZ, 'src/assets'))
    expect(grandes).toEqual([])
  })

  it('V8-TEMA-014: um tema só redefine tokens do oficial, e cada cor nos três blocos', () => {
    const doOficial = new Set(
      blocos(tokensOficial())
        .filter(b => b.seletor.startsWith(':root'))
        .flatMap(b => variaveis(b.corpo))
    )
    const outros = pastasDeTema().filter(nome => nome !== 'oficial')
    expect(outros.length).toBeGreaterThan(0)
    outros.forEach(nome => {
      const raiz = `:root[data-tema="${nome}"]`
      const css = ler(path.join(PASTA_TEMAS, nome, 'tokens.css'))
      const permitidos = [raiz, `${raiz}[data-modo="escuro"]`, `${raiz}:not([data-modo])`]
      const deSeletor = blocos(css).filter(b => !b.seletor.startsWith('@'))
      deSeletor.forEach(b => expect(permitidos, `${nome}: ${b.seletor}`).toContain(b.seletor))
      blocos(css)
        .filter(b => b.seletor.startsWith('@'))
        .forEach(b => expect(b.seletor, nome).toMatch(/^@media \(prefers-color-scheme: dark\)$/))
      deSeletor.forEach(b => {
        variaveis(b.corpo).forEach(variavel => {
          expect(doOficial.has(variavel), `${nome}: ${variavel}`).toBe(true)
        })
      })
      const { claro, escuro, sistema } = blocosDeCor(css, raiz)
      expect(claro, nome).toBeDefined()
      const deCor = cores(claro.corpo)
      expect(deCor.length, nome).toBeGreaterThan(0)
      expect(cores(escuro.corpo), nome).toEqual(deCor)
      expect(cores(sistema.corpo), nome).toEqual(deCor)

      const indice = semComentarios(ler(path.join(PASTA_TEMAS, nome, 'index.css')))
      const importados = [...indice.matchAll(/@import\s+"([^"]+)"/g)].map(m => m[1])
      expect(importados[0], nome).toBe('./tokens.css')
      importados.forEach(arquivo => expect(arquivo, nome).toMatch(/^\.\/(tokens|regras)\.css$/))
    })
  })

  it('V8-TEMA-015: as regras de um tema ficam na camada temas, sob o seletor do tema', () => {
    const classesDoOficial = new Set(
      arquivosDoTema('oficial').flatMap(f => [...ler(f).matchAll(/\.(v8-[a-z0-9-]+)/g)].map(m => m[1]))
    )
    const comRegras = pastasDeTema().filter(nome => fs.existsSync(path.join(PASTA_TEMAS, nome, 'regras.css')))
    expect(comRegras.length).toBeGreaterThan(0)
    pastasDeTema()
      .filter(nome => nome !== 'oficial')
      .forEach(nome => {
        arquivosDoTema(nome).forEach(arquivo => {
          const css = semComentarios(ler(arquivo))
          expect(css, arquivo).not.toMatch(/@(theme|font-face|source|plugin|utility)\b/)
          if (!arquivo.endsWith('index.css')) {
            expect(css, arquivo).not.toMatch(/@import\b/)
          }
        })
      })
    comRegras.forEach(nome => {
      const css = semComentarios(ler(path.join(PASTA_TEMAS, nome, 'regras.css')))
      const doTopo = blocos(css).filter(b => b.nivel === 0)
      expect(doTopo.map(b => b.seletor), nome).toEqual(['@layer temas'])
      const raiz = `:root[data-tema="${nome}"]`
      const camada = doTopo[0].corpo
      const primeiroNivel = blocos(camada).filter(b => b.nivel === 0)
      expect(primeiroNivel.length, nome).toBeGreaterThan(0)
      primeiroNivel.forEach(b => {
        b.seletor.split(',').forEach(parte => expect(parte.trim().startsWith(raiz), `${nome}: ${parte}`).toBe(true))
      })
      ;[...css.matchAll(/\.(v8-[a-z0-9-]+)/g)].forEach(m => {
        expect(classesDoOficial.has(m[1]), `${nome}: ${m[1]}`).toBe(true)
      })
    })
  })

  it('V8-DS-011: elementos sem classe só recebem estilo no conteúdo e no corpo dos overlays', () => {
    const css = ler(path.join(OFICIAL, 'elementos.css'))
    const todos = blocos(css)
    expect(todos.filter(b => b.nivel === 0).map(b => b.seletor)).toEqual(['@layer base'])
    expect(todos.filter(b => b.nivel === 1).map(b => b.seletor)).toEqual([
      ':where(.v8-conteudo, .v8-overlay-corpo, .v8-nua)'
    ])
    const regras = todos.filter(b => b.nivel === 2)
    expect(regras.length).toBeGreaterThan(20)
    regras.forEach(regra => {
      partesDoSeletor(regra.seletor).forEach(parte => {
        expect(parte, regra.seletor).toMatch(/:not\(\[class\]\)/)
      })
    })
    expect(todos.filter(b => b.nivel > 2)).toEqual([])
    // O elementos.css entra no oficial depois dos tokens que ele usa.
    const indice = semComentarios(ler(path.join(OFICIAL, 'index.css')))
    expect(indice.indexOf('./elementos.css')).toBeGreaterThan(indice.indexOf('./tokens.css'))
  })

  it('V8-TEMA-016: o @theme do oficial expõe cores, fontes e raios por var() e tira a paleta', () => {
    const tema = blocos(tokensOficial()).find(b => b.seletor === '@theme inline')
    expect(tema).toBeDefined()
    const corpo = tema.corpo
    expect(corpo).toMatch(/--color-\*:\s*initial/)
    expect(corpo).toMatch(/--radius-\*:\s*initial/)
    const valores = [...corpo.matchAll(/(--[a-z-]+)(?<!\*)\s*:\s*([^;]+);/g)]
      .filter(m => !m[2].trim().startsWith('initial'))
    expect(valores.length).toBeGreaterThan(15)
    valores.forEach(([, nome, valor]) => expect(valor.trim(), nome).toMatch(/^var\(--(cor|fonte|raio)/))
    ;['--color-primaria', '--font-sans', '--font-mono', '--radius-md'].forEach(nome => {
      expect(valores.map(m => m[1])).toContain(nome)
    })
  })

  it('V8-TEMA-017: fonte, sombra e raio vêm de token', () => {
    const regras = {
      'font-family': /^(var\(--fonte-[a-z-]+\)|inherit)$/,
      'box-shadow': /^(var\(--sombra-[a-z0-9-]+\)|none)$/,
      'border-radius': /^(var\(--raio(-[a-z]+)?\)|0|50%|inherit)$/
    }
    const achadas = []
    fontes()
      .filter(f => !ehTokens(f))
      .forEach(caminho => {
        semComentarios(ler(caminho))
          .split('\n')
          .forEach((linha, i) => {
            const m = /^\s*(font-family|box-shadow|border-radius)\s*:\s*([^;]+);/.exec(linha)
            if (m && !regras[m[1]].test(m[2].trim())) {
              achadas.push(`${path.relative(RAIZ, caminho)}:${i + 1}: ${linha.trim()}`)
            }
          })
      })
    expect(achadas).toEqual([])
    ;['--fonte-base', '--fonte-mono', '--raio-sm', '--raio-lg', '--sombra-1', '--sombra-3'].forEach(nome => {
      expect(tokensOficial()).toMatch(new RegExp(`${nome}:`))
    })
  })
})
