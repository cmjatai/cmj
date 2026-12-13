<template>
  <div class="v8-campo">
    <label
      class="v8-rotulo"
      :for="id"
    >Zona que recebe a área</label>
    <select
      :id="id"
      v-model="destino"
      class="v8-entrada"
      data-zon-destino
    >
      <option :value="null">
        Escolha a zona
      </option>
      <optgroup
        v-if="opcoes.encostam.length"
        label="Encostam na área"
      >
        <option
          v-for="zona in opcoes.encostam"
          :key="zona.chave"
          :value="zona.chave"
        >
          {{ zona.nome }}
        </option>
      </optgroup>
      <optgroup
        v-if="opcoes.outras.length"
        :label="`Outras zonas ${tipo}`"
      >
        <option
          v-for="zona in opcoes.outras"
          :key="zona.chave"
          :value="zona.chave"
        >
          {{ zona.nome }}
        </option>
      </optgroup>
    </select>
    <p class="text-sm text-texto-suave">
      Se uma lei criou esta área, ela costuma ser uma zona própria, mesmo encostando em outra do mesmo tipo.
    </p>
  </div>
</template>

<script setup>
// O destino de uma mudança ou de um grupo (docs/specs/zoneamento/atualizacao.md, ZON-ATU-025 e 031).
// As que encostam vêm à frente, e nenhuma vem escolhida.

// 1. Imports
import { computed, useId } from 'vue'
import { destinosPossiveis } from '~@/modules/zoneamento/revisao'

// 3. Props & Emits
const props = defineProps({
  zonas: {
    type: Array,
    required: true
  },
  tipo: {
    type: String,
    required: true
  },
  sugestoes: {
    type: Array,
    default: () => []
  }
})
const destino = defineModel({ type: Number, default: null })

// 4. State & Refs
const id = useId()

// 5. Computed Properties
const opcoes = computed(() => destinosPossiveis(props.zonas, props.tipo, props.sugestoes))
</script>
