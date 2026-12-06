<template>
  <div
    class="v8-filtros"
    role="group"
    :aria-label="rotulo"
  >
    <div class="v8-filtros-controles">
      <slot />
    </div>
    <div
      v-if="ativos.length"
      class="v8-filtros-ativos"
    >
      <ul
        class="v8-filtros-fichas"
        :aria-label="rotuloAtivos"
      >
        <li
          v-for="ativo in ativos"
          :key="ativo.chave"
          class="v8-ficha"
        >
          <span class="v8-ficha-texto">
            <span class="v8-ficha-rotulo">{{ ativo.rotulo }}:</span>
            {{ ativo.valor }}
          </span>
          <button
            type="button"
            class="v8-ficha-remover"
            :aria-label="`Remover o filtro ${ativo.rotulo}: ${ativo.valor}`"
            @click="emit('remover', ativo.chave)"
          >
            <svg
              class="v8-icone"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="2"
              stroke-linecap="round"
              stroke-linejoin="round"
              aria-hidden="true"
            >
              <path :d="ICONES.fechar" />
            </svg>
          </button>
        </li>
      </ul>
      <button
        type="button"
        class="v8-btn v8-btn-fantasma"
        @click="emit('limpar')"
      >
        {{ rotuloLimpar }}
      </button>
    </div>
  </div>
</template>

<script setup>
// Barra de filtros (docs/specs/v8/componentes.md, grupo "Dados"): os controles de filtro no slot
// e, abaixo, os filtros aplicados como fichas removíveis (V8-CMP-048). Não guarda filtro nenhum:
// só avisa qual ficha foi removida, ou que tudo deve ser limpo.
//
//   <BarraDeFiltros :ativos="[{ chave: 'uf', rotulo: 'UF', valor: 'GO' }]" @remover="tirar" @limpar="limpar">
//     <Selecao v-model="uf" rotulo="UF" :opcoes="ufs" />
//   </BarraDeFiltros>

// 1. Imports
import { ICONES } from '~@/componentes/icones'

// 2. Composables
// 3. Props & Emits
defineProps({
  // [{ chave, rotulo, valor }]: `valor` é o texto mostrado na ficha.
  ativos: {
    type: Array,
    default: () => []
  },
  rotulo: {
    type: String,
    default: 'Filtros'
  },
  rotuloAtivos: {
    type: String,
    default: 'Filtros aplicados'
  },
  rotuloLimpar: {
    type: String,
    default: 'Limpar filtros'
  }
})
const emit = defineEmits(['remover', 'limpar'])

// 4. State & Refs
// 5. Computed Properties
// 6. Watchers
// 7. Events & Lifecycle Hooks
// 8. Functions
</script>
