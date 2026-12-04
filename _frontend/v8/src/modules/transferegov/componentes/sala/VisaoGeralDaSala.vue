<template>
  <div
    class="@container flex flex-col gap-6"
    data-tgv-visao-geral
  >
    <dl
      class="m-0 grid grid-cols-1 gap-3 @lg:grid-cols-2 @4xl:grid-cols-4"
      data-tgv-indicadores-da-sala
    >
      <div
        v-for="indicador in dados.indicadores"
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
          <button
            v-if="indicador.recorte"
            type="button"
            class="v8-btn v8-btn-fantasma font-titulo text-lg font-semibold"
            :title="`Ver na carteira: ${indicador.rotulo}`"
            :data-tgv-recorte="indicador.recorte"
            @click="emit('recorte', indicador.recorte)"
          >
            {{ texto(indicador) }}
          </button>
          <span v-else>{{ texto(indicador) }}</span>
        </dd>
      </div>
    </dl>

    <div class="grid gap-6 lg:grid-cols-2">
      <CartaoDeGrafico :grafico="dados.evolucao" />
      <CartaoDeGrafico :grafico="dados.por_modulo" />
    </div>

    <div class="grid gap-6 lg:grid-cols-2">
      <section
        class="flex flex-col gap-2"
        data-tgv-funil
      >
        <h3 class="m-0 font-titulo text-base font-semibold">
          Funil, do cadastro à execução
        </h3>
        <CartaoDeGrafico
          :grafico="funil"
          altura="18rem"
        />
        <ul class="m-0 flex list-none flex-col gap-1 p-0 text-sm">
          <li
            v-for="tempo in dados.funil.tempos"
            :key="tempo.rotulo"
            data-tgv-tempo-do-funil
          >
            {{ tempo.rotulo }}: <strong>{{ tempo.mediana_em_dias === null ? '—' : `${formatarQuantidade(tempo.mediana_em_dias)} dias` }}</strong>
            <span class="text-texto-suave">(mediana de {{ formatarQuantidade(tempo.quantidade) }}, calculada)</span>
          </li>
          <li v-if="dados.funil.conversao !== null">
            Chegaram à execução: <strong>{{ formatarPercentual(dados.funil.conversao) }}</strong> das cadastradas
          </li>
        </ul>
      </section>
      <CartaoDeGrafico
        :grafico="dados.radar_dos_modulos"
        altura="22rem"
        data-tgv-radar-dos-modulos
      />
    </div>

    <section
      class="flex flex-col gap-2"
      data-tgv-modulos-da-sala
    >
      <h3 class="m-0 font-titulo text-base font-semibold">
        Módulos
      </h3>
      <Tabela
        rotulo="Módulos da seleção"
        :colunas="COLUNAS_DOS_MODULOS"
        :linhas="modulos"
      >
        <template #celula-valor="{ valor }">
          <span class="whitespace-nowrap">{{ formatarMoeda(valor) }}</span>
        </template>
        <template #celula-aprovacao="{ valor }">
          {{ valor === null ? '—' : formatarPercentual(valor) }}
        </template>
        <template #celula-execucao="{ valor }">
          {{ formatarPercentual(valor) }}
        </template>
      </Tabela>
    </section>
  </div>
</template>

<script setup>
// A visão geral da sala de situação (docs/specs/transferegov/sala-de-situacao.md, TGV-SAL-004,
// 005 e 013): os indicadores, cada um levando à carteira com o recorte dele, a evolução, o
// repasse por módulo, o funil com os tempos medianos e os eixos de cada módulo, no radar e na
// tabela.

// 1. Imports
import { computed } from 'vue'
import Etiqueta from '~@/componentes/Etiqueta.vue'
import Tabela from '~@/componentes/Tabela.vue'
import CartaoDeGrafico from '~@/modules/transferegov/componentes/sala/CartaoDeGrafico.vue'
import { formatarMoeda, formatarPercentual, formatarQuantidade } from '~@/modules/transferegov/formatos'

// 2. Composables
// 3. Props & Emits
const props = defineProps({
  // `sala.visao_geral` do JSON da sala.
  dados: {
    type: Object,
    required: true
  }
})
const emit = defineEmits(['recorte'])

// 4. State & Refs
const FORMATADORES = { moeda: formatarMoeda, percentual: formatarPercentual, quantidade: formatarQuantidade }
const COLUNAS_DOS_MODULOS = [
  { chave: 'rotulo', rotulo: 'Módulo' },
  { chave: 'quantidade', rotulo: 'Transferências', alinhar: 'direita' },
  { chave: 'valor', rotulo: 'Repasse', alinhar: 'direita' },
  { chave: 'aprovacao', rotulo: 'Aprovação', alinhar: 'direita' },
  { chave: 'execucao', rotulo: 'Em execução ou concluídas', alinhar: 'direita' },
  { chave: 'regularidade', rotulo: 'Anos com transferência', alinhar: 'direita' }
]

// 5. Computed Properties
const funil = computed(() => ({
  chave: 'funil',
  titulo: 'Transferências por etapa',
  tipo: 'funil',
  formato: 'quantidade',
  categorias: props.dados.funil.etapas.map(etapa => etapa.rotulo),
  series: [{ nome: 'Transferências', valores: props.dados.funil.etapas.map(etapa => etapa.quantidade) }]
}))
const modulos = computed(() => props.dados.modulos.map(modulo => ({ ...modulo, id: modulo.modulo })))

// 6. Watchers
// 7. Events & Lifecycle Hooks
// 8. Functions
function texto(indicador) {
  const formatar = FORMATADORES[indicador.formato] || formatarQuantidade
  return formatar(indicador.valor) || '—'
}
</script>
