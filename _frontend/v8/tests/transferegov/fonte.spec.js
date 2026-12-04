// Regras do módulo do Transferegov conferidas no código-fonte e com texto hostil
// (docs/specs/transferegov/telas.md, "Frontend" e "Requisitos de segurança").
import fs from 'fs'
import path from 'path'
import { afterEach, describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import DossieDaTransferencia from '~@/modules/transferegov/componentes/DossieDaTransferencia.vue'
import { assentar, limparStores } from '../demo/apoio'
import { linhaDaLista, linhaDoGantt, montarExplorador, respostaDossie, respostaLinhaDoTempo, respostaLista, simularServidor } from './apoio'

const RAIZ = path.resolve(__dirname, '../..')
const MODULO = path.join(RAIZ, 'src/modules/transferegov')
const HOSTIL = '<img src=x onerror="alert(1)">'

const SECOES = [
  '// 1. Imports',
  '// 2. Composables',
  '// 3. Props & Emits',
  '// 4. State & Refs',
  '// 5. Computed Properties',
  '// 6. Watchers',
  '// 7. Events & Lifecycle Hooks',
  '// 8. Functions'
]

function arquivos(pasta) {
  return fs.readdirSync(pasta, { withFileTypes: true }).flatMap(item => {
    const caminho = path.join(pasta, item.name)
    return item.isDirectory() ? arquivos(caminho) : [caminho]
  })
}

const fontes = arquivos(MODULO)
const ler = caminho => fs.readFileSync(caminho, 'utf8')
const nome = caminho => path.relative(MODULO, caminho)
const componentes = fontes.filter(caminho => caminho.endsWith('.vue'))

describe('código do módulo do Transferegov', () => {
  let montado

  afterEach(() => {
    montado?.wrapper.unmount()
    montado = null
    limparStores()
  })

  it('TGV-TEL-076: componentes em script setup na ordem do projeto, com o design system, o cliente HTTP e sem cor literal', () => {
    expect(componentes.map(nome).sort()).toEqual([
      'componentes/DossieDaTransferencia.vue',
      'componentes/FiltrosDasTransferencias.vue',
      'componentes/FonteDosDados.vue',
      'componentes/LinhaDoTempoDeTransferencias.vue',
      'componentes/PainelDeTransferencias.vue',
      'componentes/PainelDoDossie.vue',
      'componentes/TabelaDeTransferencias.vue',
      // a sala de situação (docs/specs/transferegov/sala-de-situacao.md)
      'componentes/sala/AlertasDaSala.vue',
      'componentes/sala/CartaoDeGrafico.vue',
      'componentes/sala/ConcentracaoDaSala.vue',
      'componentes/sala/DiagnosticoDaSala.vue',
      'componentes/sala/EmendasDaSala.vue',
      'componentes/sala/ExecucaoDaSala.vue',
      'componentes/sala/OportunidadesDaSala.vue',
      'componentes/sala/VisaoGeralDaSala.vue',
      'ilhas/ExploradorDeTransferencias.vue',
      'ilhas/PaginaDoDossie.vue',
      'ilhas/SalaDeSituacao.vue'
    ])
    componentes.forEach(caminho => {
      const codigo = ler(caminho)
      expect(codigo, nome(caminho)).toMatch(/<script setup>/)
      const posicoes = SECOES.map(secao => codigo.indexOf(secao))
      expect(posicoes.every(p => p > 0), nome(caminho)).toBe(true)
      expect(posicoes, nome(caminho)).toEqual([...posicoes].sort((a, b) => a - b))
      expect(codigo, nome(caminho)).not.toMatch(/<style/)
    })
    fontes.forEach(caminho => {
      const codigo = ler(caminho)
      // Cor só pelos tokens do tema; requisição só pelo cliente HTTP do v8.
      expect(codigo, nome(caminho)).not.toMatch(/#[0-9a-fA-F]{3,8}\b|\b(?:rgba?|hsla?|oklch|oklab)\(|--cor-[a-z-]+\s*:/)
      expect(codigo, nome(caminho)).not.toMatch(/(?<![\w.])fetch\(|XMLHttpRequest|axios|Resources\./)
    })
    const todos = fontes.map(ler).join('\n')
    ;['Selecao', 'SelecaoBusca', 'Paginacao', 'Abas', 'Tabela', 'Etiqueta', 'BarraDeFiltros', 'LinhaDoTempo', 'Grafico'].forEach(base => {
      expect(todos, base).toContain(`from '~@/componentes/${base}.vue'`)
    })
    expect(todos).toContain('from \'~@/overlays/useDrawer\'')
    const comHttp = fontes.filter(caminho => /from '~@\/http\/client'/.test(ler(caminho))).map(nome)
    expect(comHttp.sort()).toEqual(['componentes/PainelDoDossie.vue', 'ilhas/ExploradorDeTransferencias.vue', 'ilhas/SalaDeSituacao.vue'])
  })

  it('TGV-TEL-079: o módulo só compõe os componentes do grupo Dados, sem tabela nem Gantt próprios', () => {
    fontes.forEach(caminho => {
      const codigo = ler(caminho)
      expect(codigo, nome(caminho)).not.toMatch(/<table\b|<th\b|class="v8-tabela|class="v8-etiqueta|v8-linha-tempo-/)
    })
  })

  it('TGV-TEL-082: nenhum v-html, e o texto da fonte sai escapado', async () => {
    fontes.forEach(caminho => expect(ler(caminho), nome(caminho)).not.toMatch(/v-html|innerHTML|outerHTML|insertAdjacentHTML/))

    simularServidor()
    montado = await montarExplorador({
      inicial: respostaLista({ linhas: [linhaDaLista(42, { recebedor: HOSTIL, objeto: HOSTIL, numero: HOSTIL })] })
    })
    await assentar()
    expect(montado.wrapper.find('tbody img').exists()).toBe(false)
    expect(montado.wrapper.find('tbody').text()).toContain(HOSTIL)
    montado.wrapper.unmount()

    montado = await montarExplorador({
      caminho: '/transferencias-federais?visao=linha-do-tempo',
      visao: 'linha-do-tempo',
      inicial: respostaLinhaDoTempo({
        riscos: [linhaDaLista(51, { recebedor: HOSTIL })],
        linhas: [linhaDoGantt(61, '2026', { rotulo: HOSTIL, subrotulo: HOSTIL })]
      })
    })
    await assentar()
    expect(montado.wrapper.find('img').exists()).toBe(false)
    expect(montado.wrapper.text()).toContain(HOSTIL)

    const dossie = mount(DossieDaTransferencia, {
      props: {
        dossie: respostaDossie({
          campos: [{ chave: 'objeto', rotulo: HOSTIL, valor: HOSTIL, tipo: 'texto', calculado: false }],
          eventos: [{ tipo: 'x', rotulo: HOSTIL, inicio: '2024-01-01', fim: null, origem: HOSTIL, inconsistente: false }],
          mudancas: [{ campo: 'objeto', rotulo: HOSTIL, antes: HOSTIL, depois: HOSTIL, em: '2024-01-01' }]
        })
      }
    })
    expect(dossie.find('img').exists()).toBe(false)
    expect(dossie.text()).toContain(HOSTIL)
    dossie.unmount()
  })
})
