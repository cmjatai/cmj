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
      .filter(f => /^\s*--(?:z-[a-z]+|duracao|curva)\s*:/m.test(ler(f)))
    expect(fora).toEqual([])
    expect(tokensOficial()).toMatch(/--z-popover:\s*\d+/)
    expect(tokensOficial()).toMatch(/--duracao:\s*\d+ms/)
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
      ['realce-profunda', 'profunda', 3]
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

  it('V8-TEMA-028: nenhum arquivo publicado do frontend passa do limite do service worker', () => {
    const limite = 2 * 1024 * 1024
    const grandes = []
    const ver = pasta => fs.readdirSync(pasta, { withFileTypes: true }).forEach(item => {
      const caminho = path.join(pasta, item.name)
      if (item.isDirectory()) {
        ver(caminho)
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
