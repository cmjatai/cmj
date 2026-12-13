<template>
  <div data-zon-conferencia-mapa>
    <p
      v-if="falha"
      class="v8-alerta v8-alerta-erro m-0"
      role="alert"
      data-zon-falha
    >
      O mapa não abriu, e sem ver o desenho não dá para conferir esta zona. Recarregue a página ou use outro navegador.
    </p>
    <template v-else>
      <div class="zon-revisao-mapa">
        <Mapa
          rotulo="Desenho da zona"
          embutido
          fixa
          :areas="areas"
          :escolhida="dados.zona"
          @ponto="noPonto = $event"
          @falha="falha = true"
        />
      </div>
      <p
        class="mt-2 mb-0 text-sm text-texto-suave"
        aria-live="polite"
        data-zon-ponto
      >
        {{ aviso }}
      </p>
    </template>
  </div>
</template>

<script setup>
// O desenho da zona que está sendo conferida (docs/specs/zoneamento/atualizacao.md, ZON-ATU-051). A
// zona em destaque é sempre a da página: clicar em outra só diz o nome dela, para o formulário ao
// lado nunca falar de uma zona e o mapa mostrar outra.

// 1. Imports
import { computed, onMounted, ref, shallowRef } from 'vue'
import Mapa from '~@/componentes/Mapa.vue'
import http from '~@/http/client'
import { areasDoMapa } from '~@/modules/zoneamento/zonas'

// 3. Props & Emits
const props = defineProps({
  // { zonas: [{ slug, nome, cor, precedencia }], zona, desenhos }
  dados: {
    type: Object,
    required: true
  }
})

// 4. State & Refs
const desenhos = shallowRef({})
const noPonto = ref([])
const falha = ref(false)

// 5. Computed Properties
const areas = computed(() => areasDoMapa(props.dados.zonas, desenhos.value))
const nomes = computed(() => new Map(props.dados.zonas.map(zona => [zona.slug, zona.nome])))
const aviso = computed(() =>
  noPonto.value.length
    ? `Neste ponto: ${noPonto.value.map(slug => nomes.value.get(slug)).join('; ')}.`
    : 'Clique no mapa para saber que zonas há em cada ponto.'
)

// 7. Events & Lifecycle Hooks
onMounted(async () => {
  try {
    desenhos.value = (await http.get(props.dados.desenhos)).zonas
  } catch {
    falha.value = true
  }
})
</script>
