<template>
  <div data-zon-menu>
    <label
      class="sr-only"
      :for="idDaBusca"
    >Buscar zona ou rua</label>
    <input
      :id="idDaBusca"
      v-model="busca"
      class="v8-entrada"
      type="search"
      placeholder="Buscar zona ou rua"
      autocomplete="off"
    >
    <p
      class="sr-only"
      role="status"
    >
      {{ quantidade }} {{ quantidade === 1 ? 'zona' : 'zonas' }}
    </p>
    <p
      v-if="!quantidade"
      class="mt-3 text-sm text-texto-suave"
    >
      Nenhuma zona cita “{{ busca }}”.
    </p>
    <section
      v-for="tipo in filtrados"
      :key="tipo.sigla"
      class="mt-4"
      :aria-label="`${tipo.sigla}, ${tipo.nome}`"
      data-zon-tipo
    >
      <h2 class="mx-2 mb-1 text-xs font-semibold text-texto-suave">
        {{ tipo.sigla }} · {{ tipo.nome }}
      </h2>
      <ul class="m-0 list-none p-0">
        <li
          v-for="zona in tipo.zonas"
          :key="zona.slug"
        >
          <button
            type="button"
            class="v8-mapa-item"
            :data-zon-item="zona.slug"
            @click="emit('escolher', zona.slug)"
          >
            <span
              class="v8-mapa-cor"
              :style="{ background: `var(${tipo.cor})` }"
              aria-hidden="true"
            />
            <span class="flex-1">{{ zona.nome }}</span>
            <Etiqueta
              v-if="zona.conferencia.valor === 'divergente'"
              tom="aviso"
            >
              Divergente
            </Etiqueta>
          </button>
        </li>
      </ul>
    </section>
  </div>
</template>

<script setup>
// A lista das zonas por tipo, com a busca (docs/specs/zoneamento/tela.md, ZON-TEL-016, 020 e 022).

// 1. Imports
import { computed, useId } from 'vue'
import Etiqueta from '~@/componentes/Etiqueta.vue'
import { filtrarTipos } from '~@/modules/zoneamento/zonas'

// 3. Props & Emits
const props = defineProps({
  tipos: {
    type: Array,
    required: true
  }
})
const emit = defineEmits(['escolher'])
const busca = defineModel('busca', { type: String, default: '' })

// 4. State & Refs
const idDaBusca = useId()

// 5. Computed Properties
const filtrados = computed(() => filtrarTipos(props.tipos, busca.value))
const quantidade = computed(() => filtrados.value.reduce((soma, tipo) => soma + tipo.zonas.length, 0))
</script>
