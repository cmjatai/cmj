<template>
  <span :class="['v8-etiqueta', `v8-etiqueta-${tomValido}`]">
    <slot />
  </span>
</template>

<script setup>
// Etiqueta (docs/specs/v8/componentes.md, grupo "Dados"): texto curto com o tom de uma cor
// semântica do tema, sobre a classe `v8-etiqueta` de componentes.css. O tom só escolhe a classe:
// o texto da etiqueta é que diz o significado, e a cor nunca é o único sinal (V8-CMP-047).
//
//   <Etiqueta tom="perigo">Vencida</Etiqueta>

// 1. Imports
import { computed } from 'vue'

// 2. Composables
// 3. Props & Emits
const props = defineProps({
  // Um de TONS. Tom desconhecido vale como `neutra`.
  tom: {
    type: String,
    default: 'neutra'
  }
})

// 4. State & Refs
const TONS = ['neutra', 'sucesso', 'aviso', 'perigo', 'info']

// 5. Computed Properties
const tomValido = computed(() => (TONS.includes(props.tom) ? props.tom : 'neutra'))

// 6. Watchers
// 7. Events & Lifecycle Hooks
// 8. Functions
</script>
