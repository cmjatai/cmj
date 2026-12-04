<template>
  <div
    class="flex flex-col gap-6"
    data-tgv-emendas-da-sala
  >
    <p
      v-if="!dados.autores.length"
      class="m-0 text-sm text-texto-suave"
    >
      Nenhuma emenda nesta seleção.
    </p>
    <template v-else>
      <ul class="m-0 grid list-none grid-cols-1 gap-3 p-0 sm:grid-cols-2 lg:grid-cols-4">
        <li
          v-for="autor in dados.autores"
          :key="autor.chave"
          class="v8-cartao flex flex-col gap-1"
          data-tgv-autor
        >
          <span
            class="truncate font-semibold"
            :title="autor.rotulo"
          >{{ autor.rotulo }}</span>
          <span class="font-titulo text-lg font-semibold">{{ formatarMoeda(autor.total) }}</span>
          <span class="text-sm text-texto-suave">
            {{ formatarQuantidade(autor.quantidade) }} emenda{{ autor.quantidade === 1 ? '' : 's' }} em {{ formatarQuantidade(autor.transferencias) }} transferência{{ autor.transferencias === 1 ? '' : 's' }}
          </span>
          <span class="flex flex-wrap gap-1">
            <Etiqueta
              v-for="tipo in autor.tipos"
              :key="tipo"
            >
              {{ tipo }}
            </Etiqueta>
          </span>
        </li>
      </ul>
      <CartaoDeGrafico
        :grafico="grafico"
        altura="28rem"
      />
    </template>
  </div>
</template>

<script setup>
// As emendas na sala de situação (docs/specs/transferegov/sala-de-situacao.md, TGV-SAL-001):
// um cartão por autor (parlamentar, bancada ou comissão), pela chave normalizada, e o total dos
// doze maiores.

// 1. Imports
import { computed } from 'vue'
import Etiqueta from '~@/componentes/Etiqueta.vue'
import CartaoDeGrafico from '~@/modules/transferegov/componentes/sala/CartaoDeGrafico.vue'
import { formatarMoeda, formatarQuantidade } from '~@/modules/transferegov/formatos'

// 2. Composables
// 3. Props & Emits
const props = defineProps({
  // `sala.emendas` do JSON da sala.
  dados: {
    type: Object,
    required: true
  }
})

// 4. State & Refs
const MAIORES = 12

// 5. Computed Properties
const grafico = computed(() => {
  const maiores = props.dados.autores.slice(0, MAIORES).reverse()
  return {
    chave: 'emendas_por_autor',
    titulo: 'Valor das emendas dos doze maiores autores',
    tipo: 'barras',
    horizontal: true,
    formato: 'moeda',
    categorias: maiores.map(autor => autor.rotulo),
    series: [{ nome: 'Valor', valores: maiores.map(autor => Number(autor.total || 0)) }]
  }
})

// 6. Watchers
// 7. Events & Lifecycle Hooks
// 8. Functions
</script>
