<template>
  <div data-cms="pacote-espera-ilha">
    <p
      role="status"
      data-cms="pacote-situacao"
    >
      {{ mensagem }}
    </p>
    <p v-if="botao">
      <a
        class="v8-btn"
        :href="endereco"
      >{{ botao }}</a>
    </p>
  </div>
</template>

<script setup>
// Espera do pacote de fotos (docs/specs/cms/pacote-galeria.md, CMS-PAC-044): confere a cada
// 10 segundos se o arquivo ficou pronto, sem recarregar a página (o e-MAG pede para não criar
// página com atualização automática periódica), e diz a mudança numa região de status, que o
// leitor de tela anuncia. Pronto, o download começa pela navegação comum ao mesmo endereço;
// acima do limite, a mesma navegação leva à página que o explica. Depois de 60 conferências,
// 10 minutos, para e diz que está demorando.

// 1. Imports
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { ir } from '~@/core/navegacao'
import { estadoDoPacote } from '~@/modules/cms/api'

// 2. Composables

// 3. Props & Emits
const props = defineProps({
  // endereço do pacote, no canônico: o mesmo da conferência e do download
  endereco: {
    type: String,
    required: true
  },
  imagens: {
    type: Number,
    default: 0
  }
})

// 4. State & Refs
const INTERVALO = 10000
const MAXIMO_DE_CONFERENCIAS = 60
const ESPERA = 'espera'
const PRONTO = 'pronto'
const LIMITE = 'limite'
const DEMORA = 'demora'

const estado = ref(ESPERA)
let conferencias = 0
let relogio = null
let desmontado = false

// 5. Computed Properties
const fotos = computed(() => (props.imagens === 1 ? 'com 1 foto' : `com as ${props.imagens} fotos`))

const mensagem = computed(() => {
  if (estado.value === PRONTO) {
    return 'As fotos estão prontas, e o download começou. Se ele não começar, use o botão abaixo.'
  }
  if (estado.value === LIMITE) {
    return 'As fotos são muitas para um arquivo só.'
  }
  if (estado.value === DEMORA) {
    return 'A preparação das fotos está demorando mais que o esperado. Você pode pedir de novo pelo botão abaixo.'
  }
  return `O arquivo ${fotos.value} está sendo preparado. O download começa sozinho assim que ele ficar pronto.`
})

const botao = computed(() => {
  if (estado.value === PRONTO) {
    return 'Baixar as fotos'
  }
  if (estado.value === DEMORA) {
    return 'Pedir as fotos de novo'
  }
  return ''
})

// 6. Watchers

// 7. Events & Lifecycle Hooks
onMounted(agendar)

onBeforeUnmount(() => {
  desmontado = true
  clearTimeout(relogio)
})

// 8. Functions
function agendar() {
  relogio = setTimeout(conferir, INTERVALO)
}

async function conferir() {
  relogio = null
  conferencias += 1
  let resposta = null
  try {
    resposta = await estadoDoPacote(props.endereco)
  } catch {
    // a falha de uma conferência conta como uma conferência e não interrompe a espera
    resposta = null
  }
  if (desmontado) {
    return
  }
  if (resposta?.estado === PRONTO || resposta?.estado === LIMITE) {
    estado.value = resposta.estado
    ir(props.endereco)
    return
  }
  if (conferencias >= MAXIMO_DE_CONFERENCIAS) {
    estado.value = DEMORA
    return
  }
  agendar()
}
</script>
