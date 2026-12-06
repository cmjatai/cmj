import { gravarCookieV8 } from '~@/core/cookies'

// Barra de acessibilidade (docs/specs/v8/barra-acessibilidade.md).
//
// O HTML chega pronto do Django: `<html data-tema data-fonte data-vlibras>` vêm dos cookies, e o
// botão de contraste traz o tema escolhido antes dele. Aqui ficam as ações dos botões, que trocam os atributos e gravam os cookies sem
// recarregar, e as teclas de atalho. Só valores das listas abaixo chegam ao atributo e ao cookie.

export const FONTES = ['87', '100', '112', '125', '150']
export const FONTE_PADRAO = '100'
export const TEMA_DE_CONTRASTE = 'contraste'
export const LIGADO = 'ligado'
export const DESLIGADO = 'desligado'

// Endereços fixos: nunca vêm de cookie, de atributo da página nem da requisição (V8-ACE-051).
export const VLIBRAS_SCRIPT = 'https://vlibras.gov.br/app/vlibras-plugin.js'
export const VLIBRAS_APP = 'https://vlibras.gov.br/app'

const COOKIE_CONTRASTE = 'v8_contraste'
const COOKIE_FONTE = 'v8_fonte'
const COOKIE_VLIBRAS = 'v8_vlibras'
const SELETOR_BARRA = '[data-v8-acessibilidade]'
const SELETOR_GRUPO = '.v8-acess-grupo'
const CONSULTA_TELA_ESTREITA = '(max-width: 63.999rem)'
const CAMPOS_DE_TEXTO = ['INPUT', 'TEXTAREA', 'SELECT']
const ACOES = ['contraste', 'vlibras', 'fonte-maior', 'fonte-menor', 'fonte-padrao']

function raiz() {
  return document.documentElement
}

function marcar(acao, valor) {
  document.querySelectorAll(`[data-v8-acao="${acao}"]`).forEach(botao => {
    botao.setAttribute('aria-pressed', valor ? 'true' : 'false')
  })
}

export function contrasteLigado() {
  return raiz().getAttribute('data-tema') === TEMA_DE_CONTRASTE
}

// Liga o tema de contraste ou volta ao tema escolhido antes, que o Django informa (V8-ACE-010).
export function aplicarContraste(ligar) {
  const base =
    document.querySelector('[data-v8-acao="contraste"]')?.getAttribute('data-v8-tema-base') || 'oficial'
  raiz().setAttribute('data-tema', ligar ? TEMA_DE_CONTRASTE : base)
  gravarCookieV8(COOKIE_CONTRASTE, ligar ? LIGADO : DESLIGADO)
  marcar('contraste', contrasteLigado())
  return contrasteLigado()
}

export function fonteEmVigor() {
  const atributo = raiz().getAttribute('data-fonte')
  return FONTES.includes(atributo) ? atributo : FONTE_PADRAO
}

function limitarBotoesDeFonte() {
  const posicao = FONTES.indexOf(fonteEmVigor())
  const limites = { 'fonte-menor': posicao === 0, 'fonte-maior': posicao === FONTES.length - 1 }
  Object.entries(limites).forEach(([acao, noLimite]) => {
    document.querySelectorAll(`[data-v8-acao="${acao}"]`).forEach(botao => {
      botao.disabled = noLimite
    })
  })
}

// Só um passo da lista chega ao atributo e ao cookie (V8-ACE-020 e 050).
export function aplicarFonte(passo) {
  if (!FONTES.includes(passo)) {
    return false
  }
  if (passo === FONTE_PADRAO) {
    raiz().removeAttribute('data-fonte')
  } else {
    raiz().setAttribute('data-fonte', passo)
  }
  gravarCookieV8(COOKIE_FONTE, passo)
  limitarBotoesDeFonte()
  return true
}

export function moverFonte(direcao) {
  const posicao = FONTES.indexOf(fonteEmVigor()) + direcao
  return posicao >= 0 && posicao < FONTES.length ? aplicarFonte(FONTES[posicao]) : false
}

export function vlibrasLigado() {
  return raiz().getAttribute('data-vlibras') === LIGADO
}

// O script de fora só entra na página quando o VLibras está ligado (V8-ACE-030).
export function carregarVLibras() {
  if (document.querySelector('[data-v8-vlibras]')) {
    return false
  }
  const caixa = document.createElement('div')
  caixa.setAttribute('vw', '')
  caixa.setAttribute('data-v8-vlibras', '')
  caixa.className = 'enabled'
  const botao = document.createElement('div')
  botao.setAttribute('vw-access-button', '')
  botao.className = 'active'
  const miolo = document.createElement('div')
  miolo.setAttribute('vw-plugin-wrapper', '')
  const topo = document.createElement('div')
  topo.className = 'vw-plugin-top-wrapper'
  miolo.appendChild(topo)
  caixa.append(botao, miolo)
  document.body.appendChild(caixa)

  const script = document.createElement('script')
  script.src = VLIBRAS_SCRIPT
  script.async = true
  script.addEventListener('load', () => {
    if (window.VLibras?.Widget) {
      new window.VLibras.Widget(VLIBRAS_APP)
    }
  })
  document.body.appendChild(script)
  return true
}

export function alternarVLibras(recarregar = () => window.location.reload()) {
  if (vlibrasLigado()) {
    // Desligar: o tradutor não tem como sair da página, então ela é recarregada sem ele.
    gravarCookieV8(COOKIE_VLIBRAS, DESLIGADO)
    raiz().removeAttribute('data-vlibras')
    marcar('vlibras', false)
    recarregar()
    return false
  }
  gravarCookieV8(COOKIE_VLIBRAS, LIGADO)
  raiz().setAttribute('data-vlibras', LIGADO)
  marcar('vlibras', true)
  carregarVLibras()
  return true
}

export function executarAcao(acao) {
  if (acao === 'contraste') {
    aplicarContraste(!contrasteLigado())
  } else if (acao === 'vlibras') {
    alternarVLibras()
  } else if (acao === 'fonte-maior') {
    moverFonte(1)
  } else if (acao === 'fonte-menor') {
    moverFonte(-1)
  } else if (acao === 'fonte-padrao') {
    aplicarFonte(FONTE_PADRAO)
  } else {
    return false
  }
  return true
}

// Em campo de texto a combinação continua digitando o caractere dela (V8-ACE-008).
function digitando(alvo) {
  return Boolean(alvo && (CAMPOS_DE_TEXTO.includes(alvo.tagName) || alvo.isContentEditable))
}

// Alt Gr, ou Ctrl e Alt juntos, mais um número da fileira de cima do teclado (V8-ACE-005).
export function teclaDeAtalho(event) {
  const combinacao = event.getModifierState?.('AltGraph') || (event.ctrlKey && event.altKey)
  const achado = /^Digit([0-9])$/.exec(event.code || '')
  return combinacao && achado ? achado[1] : null
}

export function iniciarAcessibilidade() {
  const barra = document.querySelector(SELETOR_BARRA)
  if (!barra) {
    // Layout sem barra: o VLibras ligado ainda vale para a página.
    if (vlibrasLigado()) {
      carregarVLibras()
    }
    return () => {}
  }

  function aoClicar(event) {
    const botao = event.target?.closest?.('[data-v8-acao]')
    const acao = botao?.getAttribute('data-v8-acao')
    if (botao && ACOES.includes(acao) && !botao.disabled) {
      event.preventDefault()
      executarAcao(acao)
    }
  }

  function aoTeclar(event) {
    const tecla = teclaDeAtalho(event)
    if (tecla === null || digitando(event.target)) {
      return
    }
    const item = barra.querySelector(`[data-v8-tecla="${tecla}"]`)
    if (!item || item.disabled) {
      return
    }
    event.preventDefault()
    item.click()
  }

  document.addEventListener('click', aoClicar)
  document.addEventListener('keydown', aoTeclar)
  // Em tela estreita a barra fica recolhida no botão "Acessibilidade"; em tela larga, onde o
  // botão não aparece, ela está sempre aberta. Vale ao carregar e ao redimensionar (V8-ACE-006).
  const telaEstreita = window.matchMedia(CONSULTA_TELA_ESTREITA)
  function acompanharLargura() {
    const grupo = barra.querySelector(SELETOR_GRUPO)
    if (telaEstreita.matches) {
      grupo?.removeAttribute('open')
    } else {
      grupo?.setAttribute('open', '')
    }
  }
  telaEstreita.addEventListener?.('change', acompanharLargura)
  acompanharLargura()
  marcar('contraste', contrasteLigado())
  marcar('vlibras', vlibrasLigado())
  limitarBotoesDeFonte()
  if (vlibrasLigado()) {
    carregarVLibras()
  }

  return () => {
    document.removeEventListener('click', aoClicar)
    document.removeEventListener('keydown', aoTeclar)
    telaEstreita.removeEventListener?.('change', acompanharLargura)
  }
}

export default { iniciarAcessibilidade }
