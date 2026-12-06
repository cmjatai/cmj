import $ from 'jquery'
import axios from 'axios'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import AgrupamentoUpdate from '@/__apps/loa/agrupamento/AgrupamentoUpdate'

vi.mock('axios', () => ({
  default: { get: vi.fn(), post: vi.fn(), patch: vi.fn(), delete: vi.fn() }
}))

const PK = '7'
const URL_FORCAR = `/api/loa/agrupamento/${PK}/forcar_finalidade_nas_emendas/`

const flush = async () => {
  for (let i = 0; i < 5; i++) await new Promise((resolve) => setTimeout(resolve, 0))
}

const montarTela = async () => {
  document.body.innerHTML = `
    <div class="container-loa agrupamento-update">
      <form>
        <input type="hidden" name="ano_loa" value="2027">
        <button type="button" id="forcar_finalidade_nas_emendas"></button>
        <textarea name="finalidade" id="id_finalidade"></textarea>
        <input type="text" name="busca_emendaloa">
        <div class="busca-render-emendaloa"></div>
        <div class="emendaloa-selecteds"></div>
        <div class="registro-render"></div>
      </form>
    </div>`
  const tela = new AgrupamentoUpdate($('.container-loa'))
  await flush()
  return tela
}

const emenda = (id, finalidade) => ({
  id,
  fase: 15,
  tipo: 99,
  str_valor: '1.000,00',
  indicacao: `Indicação ${id}`,
  prefixo_finalidade: '',
  finalidade,
  str_parlamentares: ['Parlamentar A'],
  str_fase: 'Fase 15',
  link_detail_backend: `/loa/emendaloa/${id}`,
  permite_juncao_coletiva: true
})

// finalidade que o servidor devolve para as selecionadas; muda depois de forçar
let finalidadeDasEmendas = 'Própria'

const textoDasSelecionadas = () => $('.emendaloa-selecteds').text()

describe('finalidade global nas emendas', () => {
  beforeEach(() => {
    window.history.pushState({}, '', `/loa/agrupamento/${PK}/edit`)
    finalidadeDasEmendas = 'Própria'
    axios.get.mockImplementation((url) => {
      if (url.includes('/emendas/')) return Promise.resolve({ data: [emenda(1, finalidadeDasEmendas)] })
      if (url === `/api/loa/agrupamento/${PK}/`) return Promise.resolve({ data: { finalidade: 'Global' } })
      return Promise.resolve({ data: [] })
    })
  })

  afterEach(() => {
    document.body.innerHTML = ''
    vi.restoreAllMocks()
    axios.get.mockReset()
    axios.post.mockReset()
  })

  it('LOA-AGR-098: confirma, envia, mostra a mensagem verde e atualiza as selecionadas', async () => {
    await montarTela()
    const confirmar = vi.spyOn(window, 'confirm').mockReturnValue(true)
    axios.post.mockImplementation(() => {
      finalidadeDasEmendas = 'Global'
      return Promise.resolve({
        data: { detail: 'Finalidade global aplicada a 2 Emenda(s) em edição contábil.', alteradas: 2, fora: 0 }
      })
    })
    expect(textoDasSelecionadas()).toContain('Própria')

    $('#forcar_finalidade_nas_emendas').trigger('click')
    await flush()

    expect(confirmar).toHaveBeenCalledTimes(1)
    expect(axios.post).toHaveBeenCalledWith(URL_FORCAR)
    const sucesso = $('.agrupamento-mensagens .alert-success')
    expect(sucesso.text()).toContain('Finalidade global aplicada a 2 Emenda(s) em edição contábil.')
    // refresh das selecionadas com a finalidade nova
    expect(textoDasSelecionadas()).toContain('Global')
    expect(textoDasSelecionadas()).not.toContain('Própria')
  })

  it('LOA-AGR-098: sem a confirmação nada é enviado', async () => {
    await montarTela()
    vi.spyOn(window, 'confirm').mockReturnValue(false)

    $('#forcar_finalidade_nas_emendas').trigger('click')
    await flush()

    expect(axios.post).not.toHaveBeenCalled()
  })

  it('LOA-AGR-099: a recusa do servidor aparece como mensagem de erro', async () => {
    await montarTela()
    vi.spyOn(window, 'confirm').mockReturnValue(true)
    axios.post.mockRejectedValue({
      response: { status: 400, data: ['O agrupamento não tem finalidade global para aplicar às Emendas.'] }
    })

    $('#forcar_finalidade_nas_emendas').trigger('click')
    await flush()

    const erro = $('.agrupamento-mensagens .alert-danger')
    expect(erro.text()).toContain('Não foi possível forçar a finalidade global nas Emendas.')
    expect(erro.text()).toContain('O agrupamento não tem finalidade global para aplicar às Emendas.')
  })
})
