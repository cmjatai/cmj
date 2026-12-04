<template>
  <section
    class="flex flex-col gap-2"
    :data-tgv-grafico="grafico.chave"
  >
    <h3 class="m-0 font-titulo text-base font-semibold">
      {{ grafico.titulo }}
    </h3>
    <p
      v-if="!grafico.categorias?.length"
      class="m-0 text-sm text-texto-suave"
    >
      Sem dados para estes filtros.
    </p>
    <Grafico
      v-else
      :rotulo="grafico.titulo"
      :tipo="grafico.tipo || 'barras'"
      :categorias="grafico.categorias"
      :series="grafico.series"
      :formato="grafico.formato || 'quantidade'"
      :formato-secundario="grafico.formato_secundario || ''"
      :empilhado="Boolean(grafico.empilhado)"
      :horizontal="Boolean(grafico.horizontal)"
      :faixas="grafico.faixas || []"
      :minimo="grafico.minimo ?? null"
      :maximo="grafico.maximo ?? null"
      :altura="altura"
    />
    <p
      v-if="grafico.nota && grafico.categorias?.length"
      class="m-0 text-sm text-texto-suave"
      data-tgv-nota-do-grafico
    >
      {{ grafico.nota }}
    </p>
  </section>
</template>

<script setup>
// Um gráfico da sala de situação com o título e o aviso de seleção vazia
// (docs/specs/transferegov/sala-de-situacao.md, TGV-SAL-001), pelo `Grafico` do design system.
// Recebe o descritor que o servidor monta: { chave, titulo, tipo, categorias, series, formato,
// faixas?, minimo?, maximo?, nota? }.

// 1. Imports
import Grafico from '~@/componentes/Grafico.vue'

// 2. Composables
// 3. Props & Emits
defineProps({
  grafico: {
    type: Object,
    required: true
  },
  altura: {
    type: String,
    default: '20rem'
  }
})

// 4. State & Refs
// 5. Computed Properties
// 6. Watchers
// 7. Events & Lifecycle Hooks
// 8. Functions
</script>
