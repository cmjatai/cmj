<template>
  <article
    data-zon-ficha
    :aria-labelledby="idDoTitulo"
  >
    <button
      type="button"
      class="v8-btn v8-btn-fantasma -ms-2"
      data-zon-voltar
      @click="emit('fechar')"
    >
      <span aria-hidden="true">←</span> Todas as zonas
    </button>
    <h2
      :id="idDoTitulo"
      ref="titulo"
      class="mt-2 mb-1 flex items-baseline gap-2 font-titulo text-lg leading-snug font-semibold outline-none"
      tabindex="-1"
    >
      <span
        class="v8-mapa-cor"
        :style="{ background: `var(${zona.cor})` }"
        aria-hidden="true"
      />
      {{ zona.nome }}
    </h2>
    <p class="m-0 flex flex-wrap items-center gap-2 text-sm text-texto-suave">
      <Etiqueta :tom="TOM_DA_CONFERENCIA[zona.conferencia.valor]">
        {{ zona.conferencia.rotulo }}
      </Etiqueta>
      {{ zona.tipo }} · {{ hectares(zona.hectares) }}
    </p>

    <p
      v-if="zona.desatualizada"
      class="v8-alerta v8-alerta-aviso mt-3"
      data-zon-desatualizada
    >
      A lei mudou depois deste desenho.
    </p>
    <p
      v-for="aviso in zona.avisos"
      :key="aviso"
      class="v8-alerta v8-alerta-aviso mt-3"
      data-zon-aviso
    >
      {{ aviso }}
    </p>
    <p
      v-if="zona.observacao"
      class="mt-3 text-sm"
      data-zon-observacao
    >
      {{ zona.observacao }}
    </p>

    <section
      v-if="vizinhas.length"
      class="mt-4 rounded-md bg-superficie-2 p-3"
      data-zon-vizinhas
    >
      <h3 class="m-0 text-sm font-semibold">
        Neste ponto, a lei também põe
      </h3>
      <button
        v-for="vizinha in vizinhas"
        :key="vizinha.slug"
        type="button"
        class="v8-mapa-item"
        @click="emit('escolher', vizinha.slug)"
      >
        <span
          class="v8-mapa-cor"
          :style="{ background: `var(${vizinha.cor})` }"
          aria-hidden="true"
        />
        {{ vizinha.nome }}
      </button>
    </section>

    <section
      v-if="zona.trechos.length"
      class="mt-4"
      data-zon-trechos
    >
      <h3 class="m-0 text-sm font-semibold">
        O que a lei diz
      </h3>
      <p
        v-for="trecho in zona.trechos"
        :key="trecho"
        class="my-2"
      >
        {{ trecho }}
      </p>
      <a
        v-if="doTrecho"
        :href="doTrecho.endereco"
      >{{ redacao(doTrecho) }}</a>
    </section>
    <section
      v-for="item in itens"
      :key="item.endereco + item.papel"
      class="mt-4"
      data-zon-texto
    >
      <h3
        :class="item.inicio ? 'sr-only' : 'm-0 text-sm font-semibold'"
      >
        {{ TITULOS[item.papel] }}
      </h3>
      <p class="my-2">
        <strong v-if="item.inicio">{{ item.inicio }}</strong>{{ item.resto }}
      </p>
      <a :href="item.endereco">{{ redacao(item) }}</a>
    </section>

    <footer class="mt-5 border-t border-borda pt-3 text-sm text-texto-suave">
      {{ origem }}
    </footer>
  </article>
</template>

<script setup>
// A ficha de uma zona (docs/specs/zoneamento/tela.md, ZON-TEL-013, 023 e 025). Tudo entra como texto.

// 1. Imports
import { computed, nextTick, ref, useId, watch } from 'vue'
import Etiqueta from '~@/componentes/Etiqueta.vue'
import { dataEmPortugues, hectares, partirTexto, TOM_DA_CONFERENCIA } from '~@/modules/zoneamento/zonas'

// 3. Props & Emits
const props = defineProps({
  zona: {
    type: Object,
    required: true
  },
  // As outras zonas que a lei põe no ponto clicado.
  vizinhas: {
    type: Array,
    default: () => []
  }
})
const emit = defineEmits(['escolher', 'fechar'])

// 4. State & Refs
const TITULOS = { conceituacao: 'Conceituação', memorial: 'Memorial descritivo', complemento: 'Complemento' }
const idDoTitulo = useId()
const titulo = ref(null)

// 5. Computed Properties
// Na faixa, o trecho que a criou basta: o memorial inteiro é o da zona de onde ela saiu.
const itens = computed(() => (props.zona.faixa ? [] : props.zona.itens.map(item => ({ ...item, ...partirTexto(item.texto) }))))
const doTrecho = computed(() => {
  const trecho = props.zona.trechos[0]
  return props.zona.itens.find(item => trecho && item.texto.includes(trecho)) || props.zona.itens[0] || null
})

const origem = computed(() => `Desenho: ${props.zona.fonte}${props.zona.leis.length ? `, com ${props.zona.leis.join(' e ')}` : ''}.`)

// 6. Watchers
// O leitor de tela é levado ao nome da zona quando ela muda.
watch(() => props.zona.slug, () => nextTick(() => titulo.value?.focus({ preventScroll: true })), { immediate: true })

// 8. Functions
function redacao(item) {
  return item.redacao ? `Redação dada pela ${item.redacao}` : `Redação original, de ${dataEmPortugues(item.desde)}`
}
</script>
