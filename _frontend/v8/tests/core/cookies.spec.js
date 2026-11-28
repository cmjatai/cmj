import { afterEach, describe, expect, it, vi } from 'vitest'

import { gravarCookieV8, lerCookie } from '~@/core/cookies'

const URL_INICIAL = window.location.href

// O jsdom do Vitest fica em `globalThis.jsdom`: é o único jeito de trocar o protocolo da página.
function irPara(url) {
  globalThis.jsdom.reconfigure({ url: new URL(url, URL_INICIAL).href })
}

// Apaga os cookies nos dois caminhos: o de hoje (Path=/) e o antigo (Path=/v8/).
function limparCookiesV8() {
  irPara('/v8/')
  document.cookie.split(';').forEach(c => {
    const nome = c.split('=')[0].trim()
    if (nome) {
      document.cookie = `${nome}=; Max-Age=0; Path=/v8/`
      document.cookie = `${nome}=; Max-Age=0; Path=/`
    }
  })
  irPara(URL_INICIAL)
}

describe('cookies do v8', () => {
  afterEach(() => {
    limparCookiesV8()
  })

  it('V8-ARQ-004: o cookie é gravado com Path=/, e o antigo, de Path=/v8/, é apagado', () => {
    const gravacao = vi.spyOn(document, 'cookie', 'set')

    gravarCookieV8('v8_tema', 'escuro')

    expect(gravacao.mock.calls.map(chamada => chamada[0])).toEqual([
      'v8_tema=; Path=/v8/; Max-Age=0; SameSite=Lax',
      'v8_tema=escuro; Path=/; Max-Age=31536000; SameSite=Lax'
    ])
  })

  it('V8-PORTAL-012: a preferência vale nas páginas do v8 e nos caminhos do portal', () => {
    gravarCookieV8('v8_sidebar', 'recolhida')

    for (const caminho of ['/', '/v8/demo/', '/sistema/core/trecho/']) {
      irPara(caminho)
      expect(lerCookie('v8_sidebar')).toBe('recolhida')
    }
  })

  it('V8-PORTAL-012: a gravação nova não fica encoberta pela antiga sob /v8/', () => {
    irPara('/v8/')
    document.cookie = 'v8_modo=claro; Path=/v8/; Max-Age=31536000; SameSite=Lax'

    gravarCookieV8('v8_modo', 'escuro')

    expect(lerCookie('v8_modo')).toBe('escuro')
    expect(document.cookie.match(/v8_modo=/g)).toHaveLength(1)
  })

  it.each([
    'tema',
    'sessionid',
    'csrftoken',
    'xv8_tema',
    'V8_tema',
    'v8_',
    'v8_tema; Path=/',
    '',
    null,
    undefined
  ])('V8-ARQ-004: nome que não começa por v8_ é recusado (%s)', nome => {
    const gravacao = vi.spyOn(document, 'cookie', 'set')

    expect(() => gravarCookieV8(nome, 'x')).toThrow()

    expect(gravacao).not.toHaveBeenCalled()
  })

  it('V8-ARQ-004: lerCookie devolve null quando o cookie não existe', () => {
    irPara('/v8/')

    expect(lerCookie('v8_tema')).toBeNull()

    gravarCookieV8('v8_tema', 'claro')
    expect(lerCookie('v8_tema')).toBe('claro')
    // Nome que é só o final de outro não casa.
    expect(lerCookie('tema')).toBeNull()
    expect(lerCookie('v8_te')).toBeNull()
  })

  it('V8-ARQ-067: o cookie tem SameSite=Lax e, em https, Secure', () => {
    const gravacao = vi.spyOn(document, 'cookie', 'set')

    gravarCookieV8('v8_tema', 'claro')
    expect(gravacao).toHaveBeenLastCalledWith(
      'v8_tema=claro; Path=/; Max-Age=31536000; SameSite=Lax'
    )

    irPara('https://localhost:3000/v8/')
    try {
      gravarCookieV8('v8_tema', 'escuro')
      expect(gravacao).toHaveBeenLastCalledWith(
        'v8_tema=escuro; Path=/; Max-Age=31536000; SameSite=Lax; Secure'
      )
      expect(lerCookie('v8_tema')).toBe('escuro')
    } finally {
      document.cookie = 'v8_tema=; Max-Age=0; Path=/; Secure'
    }
  })

  it('V8-ARQ-067: o valor não consegue acrescentar atributos ao cookie', () => {
    const gravacao = vi.spyOn(document, 'cookie', 'set')

    gravarCookieV8('v8_tema', 'escuro; Path=/; Domain=exemplo.com')

    const escrito = gravacao.mock.calls.at(-1)[0]
    expect(escrito.match(/Path=/g)).toHaveLength(1)
    expect(escrito).not.toContain('Domain=')
    expect(escrito.endsWith('; Path=/; Max-Age=31536000; SameSite=Lax')).toBe(true)
  })
})
