// Cookies do v8 (V8-ARQ-004 e V8-ARQ-067).
//
// Todo cookie criado pelo frontend tem nome iniciado por `v8_` e guarda só uma preferência de tela.
// O `Path=/` faz a preferência valer também nas páginas do v8 que respondem nos caminhos do portal
// (troca de portal e CRUD gerado). A versão antiga, com `Path=/v8/`, é apagada a cada gravação.

const NOME_VALIDO = /^v8_[A-Za-z0-9_]+$/
const UM_ANO = 31536000

export function lerCookie(nome) {
  const prefixo = `${nome}=`
  const partes = document.cookie ? document.cookie.split(';') : []
  for (const parte of partes) {
    const item = parte.trim()
    if (item.startsWith(prefixo)) {
      const valor = item.slice(prefixo.length)
      try {
        return decodeURIComponent(valor)
      } catch {
        return valor
      }
    }
  }
  return null
}

export function gravarCookieV8(nome, valor) {
  if (!NOME_VALIDO.test(String(nome))) {
    throw new Error(`Cookie do v8 precisa de nome iniciado por "v8_": ${nome}`)
  }
  const seguro = window.location.protocol === 'https:' ? '; Secure' : ''
  // A de antes de as preferências valerem no portal: no mesmo nome, ela encobriria esta sob /v8/.
  document.cookie = `${nome}=; Path=/v8/; Max-Age=0; SameSite=Lax${seguro}`
  const cookie = `${nome}=${encodeURIComponent(valor)}; Path=/; Max-Age=${UM_ANO}; SameSite=Lax${seguro}`
  document.cookie = cookie
  return cookie
}

export default { lerCookie, gravarCookieV8 }
