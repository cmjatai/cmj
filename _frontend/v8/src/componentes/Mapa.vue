<template>
  <div
    ref="area"
    class="v8-mapa-area"
    role="region"
    :aria-label="rotulo"
    data-v8-mapa
  />
</template>

<script setup>
// Mapa do design system (docs/specs/v8/componentes.md, V8-CMP-070 a 079): áreas coloridas sobre um
// mapa de fundo servido pelo portal. A área escolhida ganha contorno forte, o resto escurece e a
// câmera a enquadra. Não faz requisição de dados: recebe as geometrias por props.
//
//   <Mapa v-model:escolhida="slug" rotulo="Zonas" :areas="areas" :folga="{ left: 380 }" @ponto="aoClicar" />
//   areas: [{ id, nome, cor: '--cor-zoneamento-ze', geometria, pintura? }], a de maior precedência primeiro

// 1. Imports
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { colecoesDaEscolhida, colecoesDasAreas, coresDosNomes, montarEstilo, opacidades, opacidadesDeBaixo } from '~@/componentes/mapas/estilo'
import { creditoDoFundo, enderecoDoArquivo, FUNDO } from '~@/componentes/mapas/fundo'
import { areasNoPonto, limitesDe } from '~@/componentes/mapas/geometria'

// 2. Composables
// 3. Props & Emits
const props = defineProps({
  rotulo: {
    type: String,
    required: true
  },
  // MultiPolygon em longitude e latitude; `pintura` é a parte que a área pinta, quando não é toda.
  areas: {
    type: Array,
    default: () => []
  },
  // Áreas mostradas de leve por baixo, sem clique: o que havia antes. Mesmo formato de `areas`.
  abaixo: {
    type: Array,
    default: () => []
  },
  // As de baixo com a cor normal: como o conjunto fica depois.
  previa: {
    type: Boolean,
    default: false
  },
  // Esconde as cores de todas e deixa só a escolhida.
  pintar: {
    type: Boolean,
    default: true
  },
  // Espaço coberto por cima do mapa, em pixels, que a câmera desconta: { top, right, bottom, left }.
  folga: {
    type: Object,
    default: () => ({})
  },
  // Dentro de uma página que rola: a roda do mouse só aproxima com a tecla Ctrl, e o toque, com dois
  // dedos. Sem isto, o mapa é a tela toda.
  embutido: {
    type: Boolean,
    default: false
  },
  // A escolhida não muda com o clique, que só avisa o ponto: para a página em que ela é o assunto.
  fixa: {
    type: Boolean,
    default: false
  },
  // O que aparece ao abrir: [oeste, sul, leste, norte]. Sem isto, o fundo inteiro.
  vista: {
    type: Array,
    default: null
  }
})
const emit = defineEmits(['ponto', 'pronto', 'falha'])
const escolhida = defineModel('escolhida', { type: String, default: '' })

// 4. State & Refs
const MARGEM = 32
const area = ref(null)
let motor = null
let mapa = null
let flutuante = null
let observadorDoTema = null
let preferenciaDeCor = null
let desmontado = false

// 5. Computed Properties
// 6. Watchers
watch(() => props.areas, trocarAreas)
watch(() => props.abaixo, trocarAbaixo)
watch(() => [props.pintar, props.previa], aplicarOpacidades)
watch(escolhida, () => {
  desenharEscolhida()
  enquadrar()
})

// 7. Events & Lifecycle Hooks
onMounted(async () => {
  try {
    motor = await import('~@/componentes/mapas/motor')
    const limites = await motor.abrirFundo(enderecoDoArquivo(FUNDO.arquivo))
    if (desmontado) {
      return
    }
    mapa = motor.iniciar(area.value, {
      estilo: estilo(),
      limites,
      vista: limitesDaEscolhida() || props.vista || limites,
      folga: margens(),
      embutido: props.embutido,
      credito: creditoDoFundo()
    })
  } catch {
    emit('falha')
    return
  }
  // as fontes só existem depois do primeiro quadro, que não vem com a aba escondida: o que mudou até lá
  // é aplicado aqui, e de novo quando o estilo é refeito
  mapa.on('style.load', preencher)
  flutuante = motor.rotuloFlutuante()
  mapa.on('click', aoClicar)
  mapa.on('mousemove', 'areas-pintura', aoPassar)
  mapa.on('mouseleave', 'areas-pintura', aoSair)
  mapa.once('load', () => emit('pronto'))
  // O tema e o modo ficam em atributos do <html>, como nos gráficos (V8-CMP-062).
  observadorDoTema = new MutationObserver(redesenhar)
  observadorDoTema.observe(document.documentElement, { attributes: true, attributeFilter: ['data-tema', 'data-modo'] })
  preferenciaDeCor = window.matchMedia('(prefers-color-scheme: dark)')
  preferenciaDeCor.addEventListener?.('change', redesenhar)
})

onBeforeUnmount(() => {
  desmontado = true
  observadorDoTema?.disconnect()
  preferenciaDeCor?.removeEventListener?.('change', redesenhar)
  flutuante?.remove()
  mapa?.remove()
  mapa = null
})

// 8. Functions
function calculado() {
  return window.getComputedStyle(area.value)
}

function escuro() {
  return calculado().colorScheme.includes('dark')
}

function areaEscolhida() {
  return props.areas.find(item => item.id === escolhida.value) || null
}

function limitesDaEscolhida() {
  const atual = areaEscolhida()
  return atual ? limitesDe(atual.geometria) : null
}

function margens() {
  const { top = 0, right = 0, bottom = 0, left = 0 } = props.folga
  return { top: top + MARGEM, right: right + MARGEM, bottom: bottom + MARGEM, left: left + MARGEM }
}

function estilo() {
  return montarEstilo({
    camadasDoFundo: motor.camadasDoFundo(escuro(), coresDosNomes(calculado())),
    endereco: enderecoDoArquivo(FUNDO.arquivo),
    simbolos: enderecoDoArquivo(escuro() ? FUNDO.simbolos.escuro : FUNDO.simbolos.claro),
    areas: props.areas,
    abaixo: props.abaixo,
    previa: props.previa,
    escolhida: areaEscolhida(),
    pintar: props.pintar,
    estilo: calculado()
  })
}

// O tema mudou: o estilo é refeito inteiro, e a vista continua onde está.
function redesenhar() {
  mapa?.setStyle(estilo())
}

function trocar(fonte, dados) {
  mapa?.getSource(fonte)?.setData(dados)
}

function desenharAreas() {
  const { contornos, pinturas } = colecoesDasAreas(props.areas, calculado())
  trocar('contornos', contornos)
  trocar('pinturas', pinturas)
  desenharEscolhida()
}

function preencher() {
  desenharAreas()
  trocarAbaixo()
}

function trocarAreas() {
  desenharAreas()
  if (escolhida.value) {
    enquadrar()
  }
}

function trocarAbaixo() {
  const { contornos, pinturas } = colecoesDasAreas(props.abaixo, calculado())
  trocar('abaixo-contornos', contornos)
  trocar('abaixo-pinturas', pinturas)
  aplicarOpacidades()
}

function desenharEscolhida() {
  const { escolhida: contorno, sombra } = colecoesDaEscolhida(areaEscolhida(), calculado())
  trocar('escolhida', contorno)
  trocar('sombra', sombra)
  aplicarOpacidades()
}

function aplicarOpacidades() {
  if (!mapa?.getLayer('areas-pintura')) {
    return
  }
  const { pintura, contorno } = opacidades(props.pintar, Boolean(areaEscolhida()), props.abaixo.length > 0)
  const deBaixo = opacidadesDeBaixo(props.previa)
  mapa.setPaintProperty('abaixo-pintura', 'fill-opacity', deBaixo.pintura)
  mapa.setPaintProperty('abaixo-contorno', 'line-opacity', deBaixo.contorno)
  mapa.setPaintProperty('areas-pintura', 'fill-opacity', pintura)
  mapa.setPaintProperty('areas-contorno', 'line-opacity', contorno)
  mapa.setPaintProperty('areas-tracejado', 'line-opacity', contorno)
}

// Quem pede menos movimento vai direto ao lugar, sem a câmera viajar.
function enquadrar() {
  const limites = limitesDaEscolhida()
  if (!mapa || !limites) {
    return
  }
  const parado = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  mapa.fitBounds(limites, { padding: margens(), maxZoom: 17, duration: parado ? 0 : 700 })
}

function aoClicar(evento) {
  const achadas = areasNoPonto(props.areas, [evento.lngLat.lng, evento.lngLat.lat])
  if (!props.fixa) {
    escolhida.value = achadas[0]?.id || ''
  }
  emit('ponto', achadas.map(item => item.id))
}

function aoPassar(evento) {
  const nome = evento.features?.[0]?.properties.nome
  if (!nome || !props.pintar) {
    return
  }
  mapa.getCanvas().style.cursor = 'pointer'
  flutuante.setLngLat(evento.lngLat).setText(nome).addTo(mapa)
}

function aoSair() {
  mapa.getCanvas().style.cursor = ''
  flutuante.remove()
}
</script>
