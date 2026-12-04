<template>
  <div
    class="@container flex flex-col gap-6"
    data-tgv-painel
  >
    <!-- Uma linha na largura média ou maior, cada cartão com a largura do conteúdo, sem cortar o
         valor (docs/specs/transferegov/paineis.md, D13); abaixo, dois por linha, e um no celular,
         onde o valor em dinheiro não cabe em meia largura. -->
    <dl
      class="m-0 grid grid-cols-1 gap-3 @lg:grid-cols-2 @4xl:grid-flow-col @4xl:grid-cols-none @4xl:auto-cols-auto"
      data-tgv-indicadores
    >
      <div
        v-for="indicador in indicadores"
        :key="indicador.chave"
        class="v8-cartao flex flex-col gap-1"
        :data-tgv-indicador="indicador.chave"
      >
        <dt class="-mt-2 -ml-2 mb-2 text-sm text-texto-suave">
          {{ indicador.rotulo }}
          <Etiqueta
            v-if="indicador.calculado"
            class="ml-1"
          >
            calculado
          </Etiqueta>
        </dt>
        <dd class="m-0 whitespace-nowrap text-center font-titulo text-lg font-semibold">
          {{ textoDoIndicador(indicador) }}
        </dd>
      </div>
    </dl>

    <div class="grid gap-6 lg:grid-cols-2">
      <!-- O último gráfico, quando fica sozinho na linha, ocupa a linha inteira (TGV-PAI-003). -->
      <section
        v-for="(grafico, posicao) in graficos"
        :key="grafico.chave"
        :class="['flex flex-col gap-2', { 'lg:col-span-2': sozinhoNaLinha(posicao) }]"
        :data-tgv-grafico="grafico.chave"
      >
        <h2 class="m-0 font-titulo text-base font-semibold">
          {{ grafico.titulo }}
        </h2>
        <p
          v-if="!grafico.categorias.length"
          class="m-0 text-sm text-texto-suave"
        >
          Sem dados para estes filtros.
        </p>
        <Grafico
          v-else
          :rotulo="grafico.titulo"
          :tipo="grafico.tipo"
          :categorias="grafico.categorias"
          :series="grafico.series"
          :formato="grafico.formato"
          :formato-secundario="grafico.formato_secundario"
          :empilhado="grafico.empilhado"
          altura="20rem"
        />
      </section>
    </div>
  </div>
</template>

<script setup>
// Visão de painéis do explorador (docs/specs/transferegov/paineis.md, TGV-PAI-001 a 009): os
// indicadores e os gráficos que o servidor montou, pelo componente Grafico do design system. Os
// números também saem em texto nos indicadores e em tabela na página sem JavaScript.

// 1. Imports
import { computed } from 'vue'
import Etiqueta from '~@/componentes/Etiqueta.vue'
import Grafico from '~@/componentes/Grafico.vue'
import { formatarMoeda, formatarPercentual, formatarQuantidade } from '~@/modules/transferegov/formatos'

// 2. Composables
// 3. Props & Emits
const props = defineProps({
  // A resposta do JSON do painel.
  resposta: {
    type: Object,
    required: true
  }
})

// 4. State & Refs
const FORMATADORES = { moeda: formatarMoeda, percentual: formatarPercentual, quantidade: formatarQuantidade }

// 5. Computed Properties
const indicadores = computed(() => props.resposta.painel?.indicadores || [])
const graficos = computed(() => props.resposta.painel?.graficos || [])

// 6. Watchers
// 7. Events & Lifecycle Hooks
// 8. Functions
function sozinhoNaLinha(posicao) {
  return posicao === graficos.value.length - 1 && graficos.value.length % 2 === 1
}

function textoDoIndicador(indicador) {
  const formatar = FORMATADORES[indicador.formato] || formatarQuantidade
  return formatar(indicador.valor) || '—'
}
</script>
