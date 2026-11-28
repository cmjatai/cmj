// Rolagem fina: a sidebar, pelo atributo `data-v8-rolagem` (docs/specs/v8/shell.md, V8-SHELL-037),
// e o corpo dos drawers, pela diretiva `v-rolagem-fina` (docs/specs/v8/overlays.md, V8-OVL-035).
//
// Quem rola continua sendo o navegador: roda, toque, teclado e foco. Aqui a barra nativa sai e, no
// lugar dela, fica uma linha fina sobre o conteúdo, igual em todo navegador: ela aparece quando o
// mouse se move sobre o elemento ou quando ele rola, some depois de um tempo parada e pode ser
// arrastada. O CSS só esconde a barra nativa no elemento já assumido: sem JavaScript, ela fica.
//
// O elemento que rola não leva padding: o trilho da linha se prende à borda da janela de rolagem, e
// o espaço interno fica num filho.

export const SELETOR_ROLAGEM = '[data-v8-rolagem]'
export const ATRIBUTO_PRONTA = 'data-v8-rolagem-pronta'
export const ATRIBUTO_VISIVEL = 'data-v8-rolagem-visivel'
export const ATRIBUTO_ARRASTANDO = 'data-v8-rolagem-arrastando'
export const CLASSE_TRILHO = 'v8-rolagem-trilho'
export const CLASSE_PINO = 'v8-rolagem-pino'
// Tempo, em milissegundos, que a linha fica à vista depois do último movimento.
export const TEMPO_VISIVEL = 1000
// Altura mínima da linha, em pixels, para ela continuar fácil de pegar com muito conteúdo.
export const ALTURA_MINIMA_PINO = 24

const BOTAO_PRINCIPAL = 0

// A linha de um elemento: cria o trilho e o pino, segue a rolagem e trata o arraste.
export class RolagemFina {
  constructor(elemento, { tempoVisivel = TEMPO_VISIVEL, documento = elemento.ownerDocument } = {}) {
    this.elemento = elemento
    this.tempoVisivel = tempoVisivel
    this.trilho = documento.createElement('div')
    this.pino = documento.createElement('div')
    this.geometria = null
    this.temporizador = null
    this.arraste = null
    this.sobreOPino = false
    this.observador = null

    this.aoMover = () => this.mostrar()
    this.aoRolar = () => this.mostrar()
    this.aoEntrarNoPino = () => this.entrarNoPino()
    this.aoSairDoPino = () => this.sairDoPino()
    this.aoPressionar = event => this.comecarArraste(event)
    this.aoArrastar = event => this.arrastar(event)
    this.aoSoltar = event => this.terminarArraste(event)
  }

  iniciar() {
    this.trilho.className = CLASSE_TRILHO
    this.trilho.setAttribute('aria-hidden', 'true')
    this.pino.className = CLASSE_PINO
    this.trilho.append(this.pino)
    this.elemento.prepend(this.trilho)
    this.elemento.setAttribute(ATRIBUTO_PRONTA, '')

    this.elemento.addEventListener('pointermove', this.aoMover, { passive: true })
    this.elemento.addEventListener('scroll', this.aoRolar, { passive: true })
    this.pino.addEventListener('pointerenter', this.aoEntrarNoPino)
    this.pino.addEventListener('pointerleave', this.aoSairDoPino)
    this.pino.addEventListener('pointerdown', this.aoPressionar)
    this.pino.addEventListener('pointermove', this.aoArrastar)
    this.pino.addEventListener('pointerup', this.aoSoltar)
    this.pino.addEventListener('pointercancel', this.aoSoltar)
    this.observarTamanho()
    return this
  }

  parar() {
    this.elemento.removeEventListener('pointermove', this.aoMover)
    this.elemento.removeEventListener('scroll', this.aoRolar)
    this.observador?.disconnect()
    this.observador = null
    clearTimeout(this.temporizador)
    this.trilho.remove()
    this.elemento.removeAttribute(ATRIBUTO_PRONTA)
    this.elemento.removeAttribute(ATRIBUTO_VISIVEL)
    this.elemento.removeAttribute(ATRIBUTO_ARRASTANDO)
  }

  // Grupo que abre ou fecha muda a altura do conteúdo: a linha visível acompanha.
  observarTamanho() {
    const Observador = this.elemento.ownerDocument.defaultView?.ResizeObserver
    if (typeof Observador !== 'function') {
      return
    }
    this.observador = new Observador(() => {
      if (this.elemento.hasAttribute(ATRIBUTO_VISIVEL)) {
        this.medir()
      }
    })
    this.observador.observe(this.elemento)
    ;[...this.elemento.children]
      .filter(filho => filho !== this.trilho)
      .forEach(filho => this.observador.observe(filho))
  }

  // Altura e posição da linha, proporcionais à parte visível do conteúdo. Sem o que rolar, não há
  // linha, e o retorno é nulo.
  medir() {
    const { scrollHeight, clientHeight, scrollTop } = this.elemento
    const sobra = scrollHeight - clientHeight
    if (sobra <= 0 || clientHeight <= 0) {
      // A linha antiga, mesmo invisível, não pode deixar o conteúdo mais alto que a janela.
      this.pino.style.height = '0px'
      this.pino.style.transform = 'none'
      this.geometria = null
      this.esconder()
      return null
    }
    const proporcional = Math.round((clientHeight * clientHeight) / scrollHeight)
    const altura = Math.max(proporcional, Math.min(ALTURA_MINIMA_PINO, clientHeight))
    const curso = clientHeight - altura
    const topo = curso * (Math.min(Math.max(scrollTop, 0), sobra) / sobra)
    this.pino.style.height = `${altura}px`
    this.pino.style.transform = `translateY(${topo}px)`
    this.geometria = { sobra, curso }
    return this.geometria
  }

  mostrar() {
    if (!this.medir()) {
      return
    }
    this.elemento.setAttribute(ATRIBUTO_VISIVEL, '')
    this.agendarEsconder()
  }

  // Sobre a linha ou arrastando, ela não some.
  agendarEsconder() {
    clearTimeout(this.temporizador)
    if (this.arraste || this.sobreOPino) {
      return
    }
    this.temporizador = setTimeout(() => this.esconder(), this.tempoVisivel)
  }

  esconder() {
    clearTimeout(this.temporizador)
    this.elemento.removeAttribute(ATRIBUTO_VISIVEL)
  }

  entrarNoPino() {
    this.sobreOPino = true
    clearTimeout(this.temporizador)
  }

  sairDoPino() {
    this.sobreOPino = false
    this.agendarEsconder()
  }

  comecarArraste(event) {
    if (event.button !== BOTAO_PRINCIPAL || !this.medir()) {
      return
    }
    // Sem o padrão, o arraste selecionaria o texto do menu.
    event.preventDefault()
    this.pino.setPointerCapture?.(event.pointerId)
    this.arraste = { y: event.clientY, topo: this.elemento.scrollTop }
    this.elemento.setAttribute(ATRIBUTO_ARRASTANDO, '')
    this.mostrar()
  }

  // O deslocamento do ponteiro vale, no conteúdo, a sobra dividida pelo curso da linha.
  arrastar(event) {
    if (!this.arraste || !this.geometria || this.geometria.curso <= 0) {
      return
    }
    const { sobra, curso } = this.geometria
    this.elemento.scrollTop = this.arraste.topo + ((event.clientY - this.arraste.y) * sobra) / curso
  }

  terminarArraste(event) {
    if (!this.arraste) {
      return
    }
    this.arraste = null
    if (this.pino.hasPointerCapture?.(event.pointerId)) {
      this.pino.releasePointerCapture(event.pointerId)
    }
    this.elemento.removeAttribute(ATRIBUTO_ARRASTANDO)
    this.agendarEsconder()
  }
}

// Assume os elementos de `raiz` com `data-v8-rolagem`, uma vez cada, e devolve a função que os
// solta.
export function iniciarRolagens(raiz = document, opcoes = {}) {
  const rolagens = [...raiz.querySelectorAll(SELETOR_ROLAGEM)]
    .filter(elemento => !elemento.hasAttribute(ATRIBUTO_PRONTA))
    .map(elemento => new RolagemFina(elemento, opcoes).iniciar())
  return () => rolagens.forEach(rolagem => rolagem.parar())
}

const rolagensDaDiretiva = new WeakMap()

// Diretiva para o elemento que o Vue monta depois do carregamento, como o corpo de um drawer:
// `v-rolagem-fina`, ou `v-rolagem-fina="false"` para deixar a barra nativa.
export const vRolagemFina = {
  mounted(elemento, { value }) {
    if (value === false || elemento.hasAttribute(ATRIBUTO_PRONTA)) {
      return
    }
    rolagensDaDiretiva.set(elemento, new RolagemFina(elemento).iniciar())
  },
  beforeUnmount(elemento) {
    rolagensDaDiretiva.get(elemento)?.parar()
    rolagensDaDiretiva.delete(elemento)
  }
}

export default { iniciarRolagens, RolagemFina, vRolagemFina }
