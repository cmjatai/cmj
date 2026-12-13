<template>
  <p
    class="v8-alerta v8-alerta-info"
    role="status"
    data-zon-espera
  >
    {{ mensagem }}
  </p>
</template>

<script setup>
// Espera da leitura e da publicação (docs/specs/zoneamento/atualizacao.md, ZON-ATU-010): confere de
// tempos em tempos e avisa quando termina. Para no limite de conferências e na primeira recusa de
// acesso: uma aba esquecida não pode ficar pedindo para sempre.

// 1. Imports
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { EM_ESPERA } from '~@/modules/zoneamento/revisao'

// 3. Props & Emits
const props = defineProps({
  situacao: {
    type: String,
    required: true
  },
  // função que devolve a situação atual
  conferir: {
    type: Function,
    required: true
  }
})
const emit = defineEmits(['pronto'])

// 4. State & Refs
const INTERVALO = 4000
const MAXIMO = 90
const RECUSAS = [401, 403, 404]
const parou = ref('')
let conferencias = 0
let relogio = null
let desmontado = false

// 5. Computed Properties
const mensagem = computed(() => {
  if (parou.value === 'recusa') {
    return 'Seu acesso a esta página venceu. Recarregue para continuar.'
  }
  if (parou.value === 'parado') {
    return 'A tarefa foi interrompida antes de terminar. Recarregue a página e use o botão em "Outras ações", no fim dela.'
  }
  if (parou.value === 'demora') {
    return 'Está demorando mais que o normal. Recarregue a página daqui a alguns minutos.'
  }
  return props.situacao === 'publicando'
    ? 'O mapa está sendo atualizado. Esta página muda sozinha quando terminar.'
    : 'O desenho está sendo lido. Costuma levar menos de um minuto, e esta página muda sozinha quando terminar.'
})

// 7. Events & Lifecycle Hooks
onMounted(agendar)

onBeforeUnmount(() => {
  desmontado = true
  clearTimeout(relogio)
})

// 8. Functions
function agendar() {
  relogio = setTimeout(perguntar, INTERVALO)
}

async function perguntar() {
  conferencias += 1
  let resposta = null
  try {
    resposta = await props.conferir()
  } catch (erro) {
    if (RECUSAS.includes(erro.status)) {
      parou.value = 'recusa'
      return
    }
  }
  if (desmontado) {
    return
  }
  if (resposta && !EM_ESPERA.includes(resposta.situacao)) {
    emit('pronto')
  } else if (resposta?.parado) {
    parou.value = 'parado'
  } else if (conferencias >= MAXIMO) {
    parou.value = 'demora'
  } else {
    agendar()
  }
}
</script>
