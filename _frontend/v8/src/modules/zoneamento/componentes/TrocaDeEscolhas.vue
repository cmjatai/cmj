<template>
  <details
    class="v8-cartao mt-4"
    data-zon-trocar
    @toggle="abrir"
  >
    <summary>Trocar a camada ou os tipos</summary>
    <p class="text-sm">
      O arquivo é lido de novo com o que você escolher, e as decisões já tomadas nele são apagadas.
    </p>
    <p
      v-if="erro"
      class="v8-alerta v8-alerta-erro"
      role="alert"
    >
      {{ erro }}
    </p>
    <EscolhasDoArquivo
      v-else-if="lido"
      tudo
      :camadas="lido.camadas"
      :combinacoes="lido.combinacoes"
      :tipos="lido.tipos"
      :salvar="salvar"
      @pronto="emit('pronto')"
    />
    <p
      v-else
      role="status"
    >
      Carregando…
    </p>
  </details>
</template>

<script setup>
// A volta de uma escolha errada (docs/specs/zoneamento/atualizacao.md, ZON-ATU-006): enquanto nada do
// arquivo está no mapa, a camada e o tipo de cada hachura podem ser trocados. Só busca os dados ao abrir.

// 1. Imports
import { shallowRef, ref } from 'vue'
import { mensagemDoErro } from '~@/modules/zoneamento/api'
import EscolhasDoArquivo from '~@/modules/zoneamento/componentes/EscolhasDoArquivo.vue'

// 3. Props & Emits
const props = defineProps({
  // função que devolve as camadas, as combinações e os tipos
  carregar: {
    type: Function,
    required: true
  },
  salvar: {
    type: Function,
    required: true
  }
})
const emit = defineEmits(['pronto'])

// 4. State & Refs
const lido = shallowRef(null)
const erro = ref('')

// 8. Functions
async function abrir(evento) {
  if (!evento.target.open || lido.value) {
    return
  }
  erro.value = ''
  try {
    lido.value = await props.carregar()
  } catch (falha) {
    erro.value = mensagemDoErro(falha)
  }
}
</script>
