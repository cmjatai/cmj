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
  })

  it('CMS-ARS-025: o atalho sem ícone leva o de documento, para o nome ficar alinhado', () => {
    const links = montar({ titulo: 'Acesso Rápido', grupos: GRUPOS }).findAll('[role="tabpanel"] a')
    links.forEach(link => {
      expect(link.element.firstElementChild.matches('svg.v8-icone[aria-hidden="true"]')).toBe(true)
      expect(link.element.firstElementChild.querySelector('use').getAttribute('href')).toBe('#v8-i-documento')
    })
  })

  it('CMS-ARS-016: só o atalho que sai do portal tem a seta, com nome para o leitor de tela', () => {
    const [interno, externo] = montar({ titulo: 'Acesso Rápido', grupos: GRUPOS }).findAll('[role="tabpanel"] a')
    expect(interno.find('[data-cms="externo"]').exists()).toBe(false)
    const seta = externo.find('[data-cms="externo"]')
    expect([seta.attributes('role'), seta.attributes('aria-label')]).toEqual(['img', 'abre em outra aba'])
    // a seta não entra no texto do link
    expect(externo.text()).toBe('Webmail')
  })

  it('CMS-ARS-003: sem grupos, não há aba', () => {
    const ilha = montar({ titulo: 'Acesso Rápido', grupos: [] })
    expect(ilha.findAll('[role="tab"]')).toHaveLength(0)
  })

  it('CMS-ARS-014, CMS-ARS-015: um matiz por grupo e as colunas pela quantidade de atalhos', () => {
    const css = fs.readFileSync(path.resolve(__dirname, '../../src/css/temas/oficial/acesso-rapido.css'), 'utf8')
    ;[1, 2, 3].forEach(n => {
      // o mesmo matiz na aba, no grupo sem abas e no painel, que vem depois da lista
      expect(css).toContain(`:nth-of-type(3n + ${n}),\n  [data-cms="acesso-rapido"] .v8-abas-painel:nth-child(3n + ${n + 1})`)
      expect(css).toContain(`--v8-tom: var(--cor-grupo-${n});`)
    })
    expect(css).toMatch(/--v8-colunas: 2;/)
    expect(css).toMatch(/:has\(> :nth-child\(9\)\) \{\s*--v8-colunas: 3;/)
    expect(css).toMatch(/:has\(> :nth-child\(17\)\) \{\s*--v8-colunas: 4;/)
  })

  it('CMS-ARS-018: com título, os botões ficam na linha dele e o painel na largura toda', () => {
    const css = fs.readFileSync(path.resolve(__dirname, '../../src/css/temas/oficial/acesso-rapido.css'), 'utf8')
    const inicio = css.indexOf('[data-cms="acesso-rapido"]:has(> h2) {')
    const regra = css.slice(inicio, css.indexOf('@media (scripting: enabled)', inicio))
    ;['flex-wrap: wrap;', 'justify-content: space-between;', 'display: contents;', 'flex: 0 0 100%;'].forEach(d =>
      expect(regra).toContain(d)
    )
  })

  it('CMS-ARS-017: antes das abas só o primeiro grupo aparece, e os outros voltam se a ilha falhar', () => {
    const css = fs.readFileSync(path.resolve(__dirname, '../../src/css/temas/oficial/acesso-rapido.css'), 'utf8')
    const regra = /@media \(scripting: enabled\) \{\s*\[data-vue-island\] > \[data-cms="grupo-de-acesso"\]:not\(:first-of-type\) \{([^}]*)\}/.exec(css)[1]
    expect(regra).toMatch(/max-height: 0;/)
    expect(regra).toMatch(/animation-name: v8-acesso-mostra;\s*animation-delay: var\(--duracao-espera\);\s*animation-fill-mode: forwards;/)
    expect(css).toMatch(/@keyframes v8-acesso-mostra \{\s*to \{\s*visibility: visible;\s*max-height: none;/)
  })
})
