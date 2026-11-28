import { describe, expect, it, vi } from 'vitest'

import { abrirMenuEstreito } from '~@/core/boot'
import { abrirElemento } from '~@/core/triggers'

vi.mock('~@/core/triggers', async original => ({
  ...(await original()),
  abrirElemento: vi.fn()
}))

function botao(acao) {
  const elemento = document.createElement('button')
  elemento.setAttribute('data-v8-acao', acao)
  return elemento
}

describe('menu em tela estreita', () => {
  it('V8-SHELL-032: a barra da sidebar abre o menu da seção como drawer, com o título dela', () => {
    const daSidebar = botao('sidebar')
    daSidebar.innerHTML = '<span class="v8-menu-rotulo"> Administração </span><svg></svg>'
    abrirMenuEstreito(daSidebar)
    expect(abrirElemento).toHaveBeenLastCalledWith(
      'v8-menu-lateral',
      { side: 'left', size: 'sm', title: 'Administração' },
      daSidebar
    )

    // Sem texto na barra, o título é o genérico.
    const semTexto = botao('sidebar')
    abrirMenuEstreito(semTexto)
    expect(abrirElemento).toHaveBeenLastCalledWith(
      'v8-menu-lateral',
      { side: 'left', size: 'sm', title: 'Menu da seção' },
      semTexto
    )
  })

  it('V8-SHELL-034: o botão do menu abre o menu principal como drawer', () => {
    const doMenu = botao('menu')
    abrirMenuEstreito(doMenu)
    expect(abrirElemento).toHaveBeenLastCalledWith(
      'v8-menu-principal',
      { side: 'left', size: 'sm', title: 'Menu' },
      doMenu
    )
  })
})
