<template>
  <div
    class="flex flex-col gap-6"
    data-tgv-execucao-da-sala
  >
    <CartaoDeGrafico :grafico="grafico" />
    <section class="flex flex-col gap-2">
      <h3 class="m-0 font-titulo text-base font-semibold">
        Últimos lançamentos
      </h3>
      <Tabela
        rotulo="Últimos lançamentos financeiros"
        rotulo-vazio="Nenhum lançamento nesta seleção."
        :colunas="COLUNAS"
        :linhas="linhas"
        selecionavel
        @selecionar="linha => emit('selecionar', linha.transferencia)"
      >
        <template #celula-data="{ valor }">
          {{ formatarData(valor) }}
        </template>
        <template #celula-valor="{ valor }">
          <span class="whitespace-nowrap">{{ formatarMoeda(valor) }}</span>
        </template>
      </Tabela>
    </section>
  </div>
</template>

<script setup>
// A execução financeira na sala de situação (docs/specs/transferegov/sala-de-situacao.md,
// TGV-SAL-001): empenhado, desembolsado e executado declarado por mês, dos cinco módulos, e os
// últimos lançamentos, cada um abrindo o dossiê.

// 1. Imports
import { computed } from 'vue'
import Tabela from '~@/componentes/Tabela.vue'
import CartaoDeGrafico from '~@/modules/transferegov/componentes/sala/CartaoDeGrafico.vue'
import { formatarData, formatarMoeda } from '~@/modules/transferegov/formatos'

// 2. Composables
// 3. Props & Emits
const props = defineProps({
  // `sala.execucao` do JSON da sala.
  dados: {
    type: Object,
    required: true
  }
})
const emit = defineEmits(['selecionar'])

// 4. State & Refs
const COLUNAS = [
  { chave: 'data', rotulo: 'Data' },
  { chave: 'tipo', rotulo: 'Tipo' },
  { chave: 'numero', rotulo: 'Transferência' },
  { chave: 'valor', rotulo: 'Valor', alinhar: 'direita' }
]

// 5. Computed Properties
const grafico = computed(() => ({
  chave: 'execucao_por_mes',
  titulo: 'Execução financeira por mês',
  tipo: 'barras',
  formato: 'moeda',
  categorias: props.dados.meses,
  series: props.dados.series
}))
const linhas = computed(() => props.dados.ultimos.map((linha, posicao) => ({ ...linha, id: posicao })))

// 6. Watchers
// 7. Events & Lifecycle Hooks
// 8. Functions
</script>
