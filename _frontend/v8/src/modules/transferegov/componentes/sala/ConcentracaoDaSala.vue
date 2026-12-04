<template>
  <div
    class="flex flex-col gap-6"
    data-tgv-concentracao
  >
    <dl class="m-0 grid grid-cols-1 gap-3 md:grid-cols-3">
      <div
        class="v8-cartao flex flex-col gap-1"
        data-tgv-indice
      >
        <dt class="-mt-2 -ml-2 mb-2 text-sm text-texto-suave">
          Índice de concentração (HHI)
          <Etiqueta class="ml-1">
            calculado
          </Etiqueta>
        </dt>
        <dd class="m-0 flex flex-col items-center gap-1 font-titulo text-lg font-semibold">
          {{ dados.indice === null ? '—' : formatarQuantidade(dados.indice) }}
          <Etiqueta
            v-if="dados.faixa"
            :tom="TOM_DA_FAIXA[dados.faixa]"
          >
            {{ dados.faixa }}
          </Etiqueta>
        </dd>
      </div>
      <div class="v8-cartao flex flex-col gap-1">
        <dt class="-mt-2 -ml-2 mb-2 text-sm text-texto-suave">
          Órgão líder do repasse aprovado
        </dt>
        <dd class="m-0 text-center">
          <template v-if="dados.lider">
            <span class="block font-titulo text-lg font-semibold">{{ formatarPercentual(dados.lider.percentual) }}</span>
            <span class="text-sm">{{ dados.lider.orgao }}</span>
          </template>
          <template v-else>
            —
          </template>
        </dd>
      </div>
      <div class="v8-cartao flex flex-col gap-1">
        <dt class="-mt-2 -ml-2 mb-2 text-sm text-texto-suave">
          Órgãos com repasse aprovado
        </dt>
        <dd class="m-0 text-center font-titulo text-lg font-semibold">
          {{ formatarQuantidade(dados.orgaos) }}
        </dd>
      </div>
    </dl>
    <p class="m-0 text-sm text-texto-suave">
      O índice soma os quadrados das participações de cada órgão no repasse aprovado: abaixo de 1.500, desconcentrado; até 2.500, moderado; acima, concentrado.
    </p>

    <div class="grid gap-6 lg:grid-cols-2">
      <CartaoDeGrafico :grafico="dados.pareto_orgaos" />
      <CartaoDeGrafico :grafico="dados.pareto_autores" />
      <CartaoDeGrafico
        class="lg:col-span-2"
        :grafico="rejeicoes"
      />
    </div>
  </div>
</template>

<script setup>
// A concentração na sala de situação (docs/specs/transferegov/sala-de-situacao.md, TGV-SAL-006):
// o índice de Herfindahl-Hirschman, o órgão líder, os Paretos e as rejeições por ano.

// 1. Imports
import { computed } from 'vue'
import Etiqueta from '~@/componentes/Etiqueta.vue'
import CartaoDeGrafico from '~@/modules/transferegov/componentes/sala/CartaoDeGrafico.vue'
import { formatarPercentual, formatarQuantidade } from '~@/modules/transferegov/formatos'

// 2. Composables
// 3. Props & Emits
const props = defineProps({
  // `sala.concentracao` do JSON da sala.
  dados: {
    type: Object,
    required: true
  }
})

// 4. State & Refs
const TOM_DA_FAIXA = { desconcentrado: 'sucesso', moderado: 'aviso', concentrado: 'perigo' }

// 5. Computed Properties
const rejeicoes = computed(() => ({
  chave: 'rejeicoes',
  titulo: 'Rejeições por ano, com a taxa sobre as decididas',
  tipo: 'barras',
  formato: 'quantidade',
  formato_secundario: 'percentual',
  categorias: props.dados.rejeicoes.categorias,
  series: [
    { nome: 'Rejeitadas ou canceladas', valores: props.dados.rejeicoes.rejeitadas, cor: '--cor-perigo' },
    { nome: 'Taxa de rejeição', valores: props.dados.rejeicoes.taxa, tipo: 'linha', eixo: 1, cor: '--cor-texto' }
  ]
}))

// 6. Watchers
// 7. Events & Lifecycle Hooks
// 8. Functions
</script>
