import $ from 'jquery'
import axios from 'axios'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import AgrupamentoUpdate from '@/__apps/loa/agrupamento/AgrupamentoUpdate'

vi.mock('axios', () => ({
  default: { get: vi.fn(), post: vi.fn(), patch: vi.fn(), delete: vi.fn() }
}))

const PK = '7'
const URL_INCLUIR = '/api/loa/agrupamentoregistrocontabil/create_for_agrupamento_update/'

const flush = async () => {
  for (let i = 0; i < 5; i++) await new Promise((resolve) => setTimeout(resolve, 0))
}

// O campo como o Django o entrega: valor inicial sem máscara e a classe do widget
// PercentualInput, que não é a da máscara global de 2 casas (.decimalinput)
const montarTela = async () => {
  document.body.innerHTML = `
    <div class="container-loa agrupamento-update">
      <form>
        <input type="hidden" name="ano_loa" value="2027">
        <input type="text" name="perc_despesa" value="100.0000000"
          class="percentualinput form-control text-right">
        <input type="text" name="despesa_codigo">
        <input type="search" name="busca_despesa">
        <button type="button" id="add_registro"></button>
        <div class="busca-render"></div>
        <div class="registro-render"></div>
      </form>
    </div>`
  const tela = new AgrupamentoUpdate($('.container-loa'))
  await flush()
  return tela
}

const campo = () => $('input[name="perc_despesa"]')

// o plugin da máscara escuta o evento input quando o navegador o tem, como o jsdom
const digitar = (texto) => campo().val(texto).trigger('input')

describe('percentual dos registros contábeis com 7 casas', () => {
  beforeEach(() => {
    window.history.pushState({}, '', `/loa/agrupamento/${PK}/edit`)
    axios.get.mockResolvedValue({ data: [] })
  })

  afterEach(() => {
    document.body.innerHTML = ''
    vi.restoreAllMocks()
    axios.get.mockReset()
    axios.post.mockReset()
  })

  it('LOA-AGR-101: o valor inicial do servidor aparece com 7 casas', async () => {
    await montarTela()

    expect(campo().val()).toBe('100,0000000')
  })

  it('LOA-AGR-101: aceita 123,1234567 e -123,1234567', async () => {
    await montarTela()

    digitar('1231234567')
    expect(campo().val()).toBe('123,1234567')

    digitar('-1231234567')
    expect(campo().val()).toBe('-123,1234567')
  })

  it('LOA-AGR-101: envia o percentual digitado e volta o campo para 100,0000000', async () => {
    axios.post.mockResolvedValue({ data: {} })
    await montarTela()

    digitar('-1231234567')
    $('#add_registro').trigger('click')
    await flush()

    expect(axios.post).toHaveBeenCalledWith(
      URL_INCLUIR,
      expect.objectContaining({ percentual: '-123,1234567' })
    )
    expect(campo().val()).toBe('100,0000000')
  })
})
