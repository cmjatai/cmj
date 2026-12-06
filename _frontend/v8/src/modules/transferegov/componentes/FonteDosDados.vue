<template>
  <div class="text-sm text-texto-suave">
    <p class="m-0">
      Fonte: dados abertos do Transferegov.
    </p>
    <ul
      v-if="modulos.length || fonte?.ultima_execucao"
      class="m-0 flex list-none flex-wrap gap-x-4 gap-y-1 p-0"
    >
      <li
        v-for="modulo in modulos"
        :key="modulo.modulo"
        data-tgv-fonte-modulo
      >
        {{ modulo.rotulo }}: carga de {{ formatarDataHora(modulo.data_da_fonte) || 'data desconhecida' }}
      </li>
      <li
        v-if="fonte?.ultima_execucao"
        data-tgv-fonte-execucao
      >
        Última execução concluída: {{ formatarDataHora(fonte.ultima_execucao) }}
      </li>
    </ul>
  </div>
</template>

<script setup>
// A fonte dos dados, com a data da última carga de cada módulo e a da última execução concluída
// (TGV-TEL-070). Usado no explorador e no dossiê.

// 1. Imports
import { computed } from 'vue'
import { formatarDataHora } from '~@/modules/transferegov/formatos'

// 2. Composables
// 3. Props & Emits
const props = defineProps({
  // { modulos: [{ modulo, rotulo, data_da_fonte }], ultima_execucao }
  fonte: {
    type: Object,
    default: null
  }
})

// 4. State & Refs
// 5. Computed Properties
const modulos = computed(() => props.fonte?.modulos || [])

// 6. Watchers
// 7. Events & Lifecycle Hooks
// 8. Functions
</script>
