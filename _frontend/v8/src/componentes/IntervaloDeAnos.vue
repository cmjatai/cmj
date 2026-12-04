<template>
  <div
    class="v8-intervalo-anos"
    role="group"
    :aria-label="rotulo"
  >
    <GrupoAlternadores
      :model-value="atalhoMarcado"
      :rotulo="rotulo"
      :itens="ATALHOS_DE_ANOS"
      @update:model-value="escolherAtalho"
    />
    <div
      v-if="max > min"
      class="v8-intervalo-anos-faixa"
    >
      <Deslizante
        :model-value="mostrado"
        rotulo="Intervalo de anos"
        :min="min"
        :max="max"
        :passo="1"
        @update:model-value="moverIntervalo"
        @confirmar="confirmarIntervalo"
      />
      <span
        class="v8-intervalo-anos-texto"
        aria-live="polite"
      >
        {{ texto }}
      </span>
    </div>
  </div>
</template>

<script setup>
// Intervalo de anos (docs/specs/v8/componentes.md, grupo "Dados", V8-CMP-053): atalhos "Tudo",
// "10 anos", "5 anos", "2 anos" e "Ano corrente", contados do ano de hoje, e um deslizante entre o
// menor e o maior ano do domínio. O v-model é `[primeiro, ultimo]`, ou `null` para o domínio
// inteiro. `update:modelValue` acompanha o arraste; `confirmar` sai ao escolher um atalho e ao
// soltar o deslizante, para quem só age no fim (um filtro que vai ao servidor).
//
//   <IntervaloDeAnos v-model="periodo" :min="2008" :max="2026" :hoje="2026" @confirmar="filtrar" />

// 1. Imports
import { computed } from 'vue'
import Deslizante from '~@/componentes/Deslizante.vue'
import GrupoAlternadores from '~@/componentes/GrupoAlternadores.vue'
import {
  ATALHOS_DE_ANOS,
  atalhoDoIntervalo,
  intervaloDoAtalho,
  intervaloNoDominio,
  valorDoIntervalo
} from '~@/componentes/anos'

// 2. Composables
// 3. Props & Emits
const props = defineProps({
  modelValue: {
    type: Array,
    default: null
  },
  // O atalho marcado (v-model:atalho). Sem ele, a marca sai do intervalo.
  atalho: {
    type: String,
    default: undefined
  },
  min: {
    type: Number,
    required: true
  },
  max: {
    type: Number,
    required: true
  },
  // O ano de hoje, de onde os atalhos contam; sem ele, vale o maior ano do domínio.
  hoje: {
    type: Number,
    default: null
  },
  rotulo: {
    type: String,
    default: 'Período'
  }
})
const emit = defineEmits(['update:modelValue', 'update:atalho', 'confirmar'])

// 4. State & Refs
// 5. Computed Properties
const dominio = computed(() => ({ min: props.min, max: props.max, hoje: props.hoje ?? props.max }))
const mostrado = computed(() => intervaloNoDominio(props.modelValue, dominio.value))
const atalhoMarcado = computed(() =>
  props.atalho !== undefined ? props.atalho : atalhoDoIntervalo(props.modelValue, dominio.value)
)
const texto = computed(() => {
  const [primeiro, ultimo] = mostrado.value
  return primeiro === ultimo ? String(primeiro) : `${primeiro} a ${ultimo}`
})

// 6. Watchers
// 7. Events & Lifecycle Hooks
// 8. Functions
function escolherAtalho(valor) {
  emit('update:atalho', valor || '')
  if (!valor) {
    return
  }
  const intervalo = valor === 'tudo' ? null : valorDoIntervalo(intervaloDoAtalho(valor, dominio.value), dominio.value)
  emit('update:modelValue', intervalo)
  emit('confirmar', intervalo)
}

function moverIntervalo(lista) {
  const intervalo = valorDoIntervalo(lista, dominio.value)
  emit('update:modelValue', intervalo)
  emit('update:atalho', atalhoDoIntervalo(intervalo, dominio.value))
}

function confirmarIntervalo(lista) {
  emit('confirmar', valorDoIntervalo(lista, dominio.value))
}
</script>
