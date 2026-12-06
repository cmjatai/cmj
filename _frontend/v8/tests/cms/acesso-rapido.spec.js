// Bloco de Acesso Rápido em abas (docs/specs/cms/acesso-rapido.md, CMS-ARS-004 e 010 a 013).
import fs from 'fs'
import path from 'path'
import { afterEach, describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import { ilhas } from '~@/core/ilhas'
import AcessoRapido from '~@/modules/cms/ilhas/AcessoRapido.vue'

const FONTE = path.resolve(__dirname, '../../src/modules/cms/ilhas/AcessoRapido.vue')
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
const HOSTIL = '<img src=x onerror="alert(1)">'

// o mesmo atalho, "Ouvidoria", nos dois grupos, cada vez com o número do item dele
const GRUPOS = [
  {
    id: 11,
    rotulo: 'Cidadãos',
    cartoes: [
      { id: 21, rotulo: 'Ouvidoria', url: '/ouvidoria', externo: false },
      { id: 22, rotulo: 'Webmail', url: 'https://mail.exemplo.invalid/', externo: true }
    ]
  },
  {
    id: 12,
    rotulo: 'Servidores',
    cartoes: [{ id: 23, rotulo: 'Ouvidoria', url: '/ouvidoria', externo: false }]
  }
]

describe('ilha do Acesso Rápido', () => {
  let montado

  function montar(props) {
    montado = mount(AcessoRapido, { props, attachTo: document.body })
    return montado
  }

  afterEach(() => {
    montado?.unmount()
    montado = null
  })

  it('CMS-ARS-011: registrada e com um grupo por aba, a primeira aberta, pelo componente Abas', () => {
    expect(Object.hasOwn(ilhas, 'cms-acesso-rapido')).toBe(true)
    const ilha = montar({ titulo: 'Acesso Rápido', grupos: GRUPOS })
    expect(ilha.find('[role="tablist"]').attributes('aria-label')).toBe('Acesso Rápido')
    const abas = ilha.findAll('[role="tab"]')
    expect(abas.map(aba => aba.text())).toEqual(['Cidadãos', 'Servidores'])
    expect(abas.map(aba => aba.attributes('aria-selected'))).toEqual(['true', 'false'])
    const painel = ilha.find('[role="tabpanel"]')
    expect(painel.findAll('a').map(link => [link.text(), link.attributes('href')])).toEqual([
      ['Ouvidoria', '/ouvidoria'],
      ['Webmail', 'https://mail.exemplo.invalid/']
    ])
    expect(fs.readFileSync(FONTE, 'utf8')).toMatch(/import Abas from '~@\/componentes\/Abas\.vue'/)
  })

  it('CMS-ARS-013: escolher uma aba troca o painel sem mudar o endereço nem o histórico', async () => {
    const endereco = window.location.href
    const historico = window.history.length
    const ilha = montar({ titulo: 'Acesso Rápido', grupos: GRUPOS })
    await ilha.findAll('[role="tab"]')[1].trigger('mousedown', { button: 0, ctrlKey: false })
    expect(ilha.findAll('[role="tab"]').map(aba => aba.attributes('aria-selected'))).toEqual(['false', 'true'])
    // o atalho repetido tem a chave do item, não a do atalho (CMS-ARS-004)
    const aberto = ilha.find('[role="tabpanel"][data-state="active"]')
    expect(aberto.findAll('a').map(link => link.text())).toEqual(['Ouvidoria'])
    expect([window.location.href, window.history.length]).toEqual([endereco, historico])
  })

  it('CMS-ARS-012: os dados chegam pelas props e o rótulo sai como texto', () => {
    const ilha = montar({
      titulo: HOSTIL,
      grupos: [{ id: 1, rotulo: HOSTIL, cartoes: [{ id: 2, rotulo: HOSTIL, url: '/x', externo: false }] }]
    })
    expect(ilha.find('img').exists()).toBe(false)
    expect(ilha.find('[role="tab"]').text()).toBe(HOSTIL)
    const codigo = fs.readFileSync(FONTE, 'utf8')
    // sem HTML montado, sem chamada ao servidor e na ordem de seções do projeto
    expect(codigo).not.toMatch(/v-html|innerHTML|fetch\(|~@\/http|axios/)
    const posicoes = SECOES.map(secao => codigo.indexOf(secao))
    expect(posicoes.every(p => p > 0)).toBe(true)
    expect(posicoes).toEqual([...posicoes].sort((a, b) => a - b))
  })

  it('CMS-ARS-045: o link para fora abre em outra aba, sem dar acesso à página do portal', () => {
    const ilha = montar({ titulo: 'Acesso Rápido', grupos: GRUPOS })
    const [interno, externo] = ilha.find('[role="tabpanel"]').findAll('a')
    expect(interno.attributes('target')).toBeUndefined()
    expect([externo.attributes('target'), externo.attributes('rel')]).toEqual(['_blank', 'noopener noreferrer'])
  })

  it('V8-FA-010: o cartão mostra o ícone do atalho antes do rótulo, do desenho recebido', () => {
    const comIcone = [
      {
        id: 11,
        rotulo: 'Cidadãos',
        cartoes: [
          { id: 21, rotulo: 'Ouvidoria', url: '/ouvidoria', externo: false, icone: { largura: 512, altura: 512, desenho: 'M4 4z' } },
          { id: 22, rotulo: 'Webmail', url: 'https://mail.exemplo.invalid/', externo: true, icone: null }
        ]
      }
    ]
    const links = montar({ titulo: 'Acesso Rápido', grupos: comIcone }).findAll('[role="tabpanel"] a')
    const svg = links[0].find('svg.v8-icone')
    expect(svg.attributes('viewBox')).toBe('0 0 512 512')
    expect(svg.find('path').attributes('d')).toBe('M4 4z')
    expect(links[0].element.firstElementChild.tagName.toLowerCase()).toBe('svg')
    expect(links[0].text()).toBe('Ouvidoria')
    expect(links[1].find('svg').exists()).toBe(false)
  })

  it('CMS-ARS-003: sem grupos, não há aba', () => {
    const ilha = montar({ titulo: 'Acesso Rápido', grupos: [] })
    expect(ilha.findAll('[role="tab"]')).toHaveLength(0)
  })
})
