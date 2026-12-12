// Rolagem fina: o padrão de toda área que rola dentro da página (docs/specs/v8/shell.md,
// V8-SHELL-037), nos dois sentidos e sem marcar elemento nenhum.
//
// Quem rola continua sendo o navegador: roda, toque, teclado e foco. Aqui a barra nativa sai e, no
// lugar dela, fica uma linha fina sobre o conteúdo, igual em todo navegador: ela aparece quando o
// mouse se move sobre a área ou quando ela rola, some depois de um tempo parada e pode ser
// arrastada. O CSS só esconde as barras nativas com o atributo que este módulo põe no <html>: sem
// JavaScript, elas ficam. A barra da página inteira é sempre a do navegador.
//
// Há uma linha por sentido na página toda, no fim do <body>, levada para cima da área da vez. Nada
// entra dentro da área: ela pode ter padding, ser flex, ser do Vue ou ser um <textarea>.

export const ATRIBUTO_FINA = 'data-v8-rolagem-fina'
export const ATRIBUTO_SENTIDO = 'data-v8-sentido'
export const ATRIBUTO_VISIVEL = 'data-v8-rolagem-visivel'
export const ATRIBUTO_ARRASTANDO = 'data-v8-rolagem-arrastando'
export const CLASSE_PINO = 'v8-rolagem-pino'
// Tempo, em milissegundos, que a linha fica à vista depois do último movimento.
export const TEMPO_VISIVEL = 1000
// Tamanho mínimo da linha, em pixels, para ela continuar fácil de pegar com muito conteúdo.
export const TAMANHO_MINIMO_PINO = 24

const BOTAO_PRINCIPAL = 0
// Distância da linha até a borda da área, em pixels.
const FOLGA = 2
// Canto de puxar de um campo redimensionável, que a linha não cobre.
const CANTO_DE_REDIMENSIONAR = 16
// Roda que anda por linhas, e não por pixels.
const PIXELS_POR_LINHA = 16
// A AreaRolagem (Reka UI) desenha as próprias barras.
const SELETOR_BARRA_PROPRIA = '[data-reka-scroll-area-viewport]'

// O que muda de um sentido para o outro.
export const SENTIDOS = {
  vertical: {
    overflow: 'overflowY',
    conteudo: 'scrollHeight',
    janela: 'clientHeight',
    posicao: 'scrollTop',
    ponteiro: 'clientY',
    roda: 'deltaY',
    tamanho: 'height',
    inicio: 'top',
    fim: 'bottom',
    lugar: (visivel, curso) =>
      `translate(calc(${visivel.right - FOLGA}px - 100%), ${curso}px)`
  },
  horizontal: {
    overflow: 'overflowX',
    conteudo: 'scrollWidth',
    janela: 'clientWidth',
    posicao: 'scrollLeft',
    ponteiro: 'clientX',
    roda: 'deltaX',
    tamanho: 'width',
    inicio: 'left',
    fim: 'right',
    lugar: (visivel, curso) =>
      `translate(${curso}px, calc(${visivel.bottom - FOLGA}px - 100%))`
  }
}

const estiloDe = elemento => elemento.ownerDocument.defaultView.getComputedStyle(elemento)

// A área que rola neste sentido, a partir de `alvo` e subindo até o <body>, que não conta.
export function acharArea(alvo, sentido) {
  const { body, documentElement } = alvo.ownerDocument
  for (let area = alvo; area && area !== body && area !== documentElement; area = area.parentElement) {
    // Um pixel de sobra é arredondamento; sem janela, o elemento é de linha e não rola.
    if (area[sentido.janela] > 0 && area[sentido.conteudo] - area[sentido.janela] > 1) {
      if (/auto|scroll/.test(estiloDe(area)[sentido.overflow])) {
        return area.matches(SELETOR_BARRA_PROPRIA) ? null : area
      }
    }
  }
  return null
}

const cortar = (a, b) => ({
  top: Math.max(a.top, b.top),
  left: Math.max(a.left, b.left),
  bottom: Math.min(a.bottom, b.bottom),
  right: Math.min(a.right, b.right)
})

// A parte da área que está mesmo à vista: sem a borda dela, dentro da tela e dos elementos em volta
// que cortam o que passa deles. Assim, a linha de uma tabela comprida fica no pé da tela.
function parteVisivel(area) {
  const { documentElement, body } = area.ownerDocument
  const { top, left } = area.getBoundingClientRect()
  let visivel = cortar(
    {
      top: top + area.clientTop,
      left: left + area.clientLeft,
      bottom: top + area.clientTop + area.clientHeight,
      right: left + area.clientLeft + area.clientWidth
    },
    {
      top: 0,
      left: 0,
      bottom: area.ownerDocument.defaultView.innerHeight,
      right: documentElement.clientWidth || area.ownerDocument.defaultView.innerWidth
    }
  )
  let { position } = estiloDe(area)
  for (let pai = area.parentElement; pai && pai !== body && position !== 'fixed'; pai = pai.parentElement) {
    const estilo = estiloDe(pai)
    // O que está posicionado só é cortado a partir do elemento que serve de referência a ele.
    if (position === 'absolute' && estilo.position === 'static') {
      continue
    }
    if (/auto|scroll|hidden|clip/.test(`${estilo.overflowX} ${estilo.overflowY}`)) {
      visivel = cortar(visivel, pai.getBoundingClientRect())
    }
    position = estilo.position
  }
  return visivel
}

// A linha de um sentido: acompanha a área da vez e trata o arraste.
export class LinhaDeRolagem {
  constructor(sentido, { documento, tempoVisivel, janela }) {
    this.sentido = SENTIDOS[sentido]
    this.tempoVisivel = tempoVisivel
    this.janela = janela
    this.area = null
    this.folgas = { inicio: FOLGA, fim: FOLGA }
    this.geometria = null
    this.temporizador = null
    this.quadro = null
    this.arraste = null
    this.sobreOPino = false

    this.pino = documento.createElement('div')
    this.pino.className = CLASSE_PINO
    this.pino.setAttribute(ATRIBUTO_SENTIDO, sentido)
    this.pino.setAttribute('aria-hidden', 'true')
    this.pino.hidden = true

    this.ouvintes = {
      pointerenter: () => this.entrarNoPino(),
      pointerleave: () => this.sairDoPino(),
      pointerdown: event => this.comecarArraste(event),
      pointermove: event => this.arrastar(event),
      pointerup: event => this.terminarArraste(event),
      pointercancel: event => this.terminarArraste(event),
      // Para o resto da página, a linha faz parte da área: clicar nela não é clicar fora do painel.
      click: event => event.stopPropagation(),
      wheel: event => this.rolarPelaRoda(event)
    }
    Object.entries(this.ouvintes).forEach(([tipo, ouvinte]) =>
      this.pino.addEventListener(tipo, ouvinte, { passive: false })
    )
    documento.body.append(this.pino)
  }

  parar() {
    this.esconder()
    this.pino.remove()
  }

  // Sob o mouse ou arrastando, a linha é da área em que está, e outra não a toma.
  ocupada() {
    return Boolean(this.arraste || this.sobreOPino)
  }

  mostrarEm(area) {
    if (this.ocupada() || !area) {
      return
    }
    this.assumir(area)
    this.mostrar()
  }

  assumir(area) {
    if (area === this.area) {
      return
    }
    this.area = area
    const { borderTopRightRadius, borderBottomRightRadius, borderBottomLeftRadius, resize } = estiloDe(area)
    const vertical = this.sentido === SENTIDOS.vertical
    // Num canto redondo, a linha começa depois da curva.
    const doCanto = raio => Math.max(FOLGA, (parseFloat(raio) || 0) / 2)
    this.folgas = {
      inicio: doCanto(vertical ? borderTopRightRadius : borderBottomLeftRadius),
      fim: resize && resize !== 'none' ? CANTO_DE_REDIMENSIONAR : doCanto(borderBottomRightRadius)
    }
  }

  // Tamanho e lugar da linha, proporcionais à parte visível do conteúdo. Sem o que rolar, ou com a
  // área fora da página ou dentro de um grupo fechado, não há linha, e o retorno é nulo.
  medir() {
    const { sentido, area, folgas } = this
    const exposta = area?.isConnected && area.checkVisibility?.({ visibilityProperty: true }) !== false
    const janela = exposta ? area[sentido.janela] : 0
    const sobra = janela > 0 ? area[sentido.conteudo] - janela : 0
    const visivel = sobra > 0 ? parteVisivel(area) : null
    const trilho = visivel
      ? visivel[sentido.fim] - visivel[sentido.inicio] - folgas.inicio - folgas.fim
      : 0
    if (trilho <= 0 || visivel.right <= visivel.left || visivel.bottom <= visivel.top) {
      this.geometria = null
      return null
    }
    const proporcional = Math.round((trilho * janela) / area[sentido.conteudo])
    const tamanho = Math.max(proporcional, Math.min(TAMANHO_MINIMO_PINO, trilho))
    const curso = trilho - tamanho
    const andado = curso * (Math.min(Math.max(area[sentido.posicao], 0), sobra) / sobra)
    this.pino.style[sentido.tamanho] = `${tamanho}px`
    this.pino.style.transform = sentido.lugar(visivel, visivel[sentido.inicio] + folgas.inicio + andado)
    this.geometria = { sobra, curso }
    return this.geometria
  }

  mostrar() {
    if (!this.medir()) {
      this.esconder()
      return
    }
    this.pino.hidden = false
    this.pino.setAttribute(ATRIBUTO_VISIVEL, '')
    this.acompanhar()
    this.agendarEsconder()
  }

  // Enquanto a linha está à vista, ela segue a área a cada quadro: a página que rola por trás, o
  // painel que desliza, o grupo que abre. A área que some leva a linha junto.
  acompanhar() {
    if (this.quadro !== null) {
      return
    }
    const passo = () => {
      this.quadro = null
      if (!this.pino.hasAttribute(ATRIBUTO_VISIVEL)) {
        return
      }
      if (this.medir()) {
        this.acompanhar()
      } else {
        this.esconder()
      }
    }
    this.quadro = this.janela.requestAnimationFrame(passo)
  }

  agendarEsconder() {
    clearTimeout(this.temporizador)
    if (!this.ocupada()) {
      this.temporizador = setTimeout(() => this.apagar(), this.tempoVisivel)
    }
  }

  // Parada, a linha se apaga aos poucos, no lugar em que está.
  apagar() {
    clearTimeout(this.temporizador)
    if (this.quadro !== null) {
      this.janela.cancelAnimationFrame(this.quadro)
      this.quadro = null
    }
    this.pino.removeAttribute(ATRIBUTO_VISIVEL)
  }

  // Sem área, some de uma vez.
  esconder() {
    this.apagar()
    this.pino.hidden = true
    this.pino.removeAttribute(ATRIBUTO_ARRASTANDO)
    this.area = null
    this.arraste = null
    this.sobreOPino = false
  }

  entrarNoPino() {
    this.sobreOPino = true
    this.mostrar()
  }

  sairDoPino() {
    this.sobreOPino = false
    this.agendarEsconder()
  }

  comecarArraste(event) {
    event.stopPropagation()
    if (event.button !== BOTAO_PRINCIPAL || !this.medir()) {
      return
    }
    // Sem o padrão, o arraste selecionaria o texto da página e tiraria o foco de onde está.
    event.preventDefault()
    this.pino.setPointerCapture?.(event.pointerId)
    this.arraste = {
      ponteiro: event[this.sentido.ponteiro],
      posicao: this.area[this.sentido.posicao]
    }
    this.pino.setAttribute(ATRIBUTO_ARRASTANDO, '')
    this.mostrar()
  }

  // O deslocamento do ponteiro vale, no conteúdo, a sobra dividida pelo curso da linha.
  arrastar(event) {
    if (!this.arraste || !this.geometria || this.geometria.curso <= 0) {
      return
    }
    const { sobra, curso } = this.geometria
    const andado = event[this.sentido.ponteiro] - this.arraste.ponteiro
    this.area[this.sentido.posicao] = this.arraste.posicao + (andado * sobra) / curso
  }

  terminarArraste(event) {
    if (!this.arraste) {
      return
    }
    this.arraste = null
    if (this.pino.hasPointerCapture?.(event.pointerId)) {
      this.pino.releasePointerCapture(event.pointerId)
    }
    this.pino.removeAttribute(ATRIBUTO_ARRASTANDO)
    this.agendarEsconder()
  }

  // A roda sobre a linha rola o que rolaria embaixo dela. Sem área nesse sentido, rola a página.
  rolarPelaRoda(event) {
    Object.values(SENTIDOS).forEach(sentido => {
      const area = event[sentido.roda] && this.area ? acharArea(this.area, sentido) : null
      if (area) {
        event.preventDefault()
        area[sentido.posicao] += event[sentido.roda] * (event.deltaMode ? PIXELS_POR_LINHA : 1)
      }
    })
  }
}

// Ouve a página inteira e entrega a cada linha a área em que a pessoa está.
export class RolagemFina {
  constructor({
    documento = document,
    tempoVisivel = TEMPO_VISIVEL,
    janela = documento.defaultView
  } = {}) {
    this.documento = documento
    this.linhas = Object.keys(SENTIDOS).map(
      sentido => new LinhaDeRolagem(sentido, { documento, tempoVisivel, janela })
    )
    this.aoMexer = event => this.mostrarEm(event.target)
  }

  iniciar() {
    this.documento.documentElement.setAttribute(ATRIBUTO_FINA, '')
    // Na captura, porque o evento de rolagem não sobe até o documento.
    this.documento.addEventListener('pointermove', this.aoMexer, { capture: true, passive: true })
    this.documento.addEventListener('scroll', this.aoMexer, { capture: true, passive: true })
    return this
  }

  parar() {
    this.documento.removeEventListener('pointermove', this.aoMexer, { capture: true })
    this.documento.removeEventListener('scroll', this.aoMexer, { capture: true })
    this.documento.documentElement.removeAttribute(ATRIBUTO_FINA)
    this.linhas.forEach(linha => linha.parar())
  }

  // A rolagem da página inteira tem o documento como alvo, e não um elemento.
  mostrarEm(alvo) {
    if (!alvo?.ownerDocument || this.linhas.some(linha => linha.pino === alvo)) {
      return
    }
    this.linhas.forEach(linha => linha.mostrarEm(acharArea(alvo, linha.sentido)))
  }
}

// Liga a rolagem fina na página e devolve a função que a desliga.
export function iniciarRolagemFina(opcoes = {}) {
  const rolagem = new RolagemFina(opcoes).iniciar()
  return () => rolagem.parar()
}

export default { iniciarRolagemFina, RolagemFina }
