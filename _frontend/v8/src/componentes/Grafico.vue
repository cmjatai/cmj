<template>
  <figure
    class="m-0"
    role="group"
    :aria-label="rotulo"
    data-v8-grafico
  >
    <div
      ref="area"
      class="w-full"
      :style="{ height: altura }"
    />
  </figure>
</template>

<script setup>
// Gráfico do design system (docs/specs/v8/componentes.md, V8-CMP-060 a 064 e 066 a 068): o ECharts por partes,
// com o `option` montado dos atalhos e as cores dos tokens do tema em vigor. Redesenha quando os
// dados, o tamanho ou o tema mudam, e descarta o gráfico ao desmontar. Não faz requisição.
//
//   <Grafico rotulo="Repasse por ano" tipo="barras" :categorias="anos" :series="[{ nome: 'Repasse', valores }]" formato="moeda" />
//   <Grafico rotulo="Etapas" tipo="funil" :categorias="etapas" :series="[{ nome: 'Propostas', valores }]" />
//   <Grafico rotulo="Eixos" tipo="radar" :categorias="eixos" :series="modulos" :maximo="100" />
//   <Grafico rotulo="Carta" tipo="linhas" :categorias="anos" :series="taxas" :faixas="[{ nome, inferior, superior }]" />

// 1. Imports
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { iniciar } from '~@/componentes/graficos/motor'
import { montarOpcao, temaDosTokens } from '~@/componentes/graficos/opcao'

// 2. Composables
// 3. Props & Emits
const props = defineProps({
  // Rótulo acessível do gráfico; os números também vão em texto ou tabela por quem usa (V8-CMP-063).
  rotulo: {
    type: String,
    required: true
  },
  tipo: {
    type: String,
    default: 'barras',
    validator: valor => ['barras', 'linhas', 'rosca', 'funil', 'radar'].includes(valor)
  },
  categorias: {
    type: Array,
    default: () => []
  },
  // [{ nome, valores, tipo?: 'barra' | 'linha', eixo?: 0 | 1, cor?: '--cor-...', tracejado?: true,
  //    destaques?: [{ indice, cor? }] }]
  series: {
    type: Array,
    default: () => []
  },
  empilhado: {
    type: Boolean,
    default: false
  },
  horizontal: {
    type: Boolean,
    default: false
  },
  // moeda, quantidade ou percentual
  formato: {
    type: String,
    default: 'quantidade'
  },
  // Formato do segundo eixo, quando alguma série usa `eixo: 1`.
  formatoSecundario: {
    type: String,
    default: ''
  },
  // Faixas atrás das séries, de `inferior` a `superior` em cada categoria (V8-CMP-068):
  // [{ nome, inferior, superior, cor?: '--cor-...', degraus?: true }]
  faixas: {
    type: Array,
    default: () => []
  },
  // Limites do eixo de valor; no radar, o máximo de todos os eixos.
  minimo: {
    type: Number,
    default: null
  },
  maximo: {
    type: Number,
    default: null
  },
  // `option` do ECharts mesclado por cima, para os casos ricos.
  opcao: {
    type: Object,
    default: null
  },
  altura: {
    type: String,
    default: '18rem'
  }
})

// 4. State & Refs
const area = ref(null)
let grafico = null
let observadorDeTamanho = null
let observadorDoTema = null
let preferenciaDeCor = null

// 5. Computed Properties
// 6. Watchers
watch(
  () => [
    props.tipo,
    props.categorias,
    props.series,
    props.faixas,
    props.minimo,
    props.maximo,
    props.empilhado,
    props.horizontal,
    props.formato,
    props.formatoSecundario,
    props.opcao
  ],
  desenhar,
  { deep: true }
)

// 7. Events & Lifecycle Hooks
onMounted(() => {
  grafico = iniciar(area.value)
  desenhar()
  if (typeof ResizeObserver !== 'undefined') {
    // O tamanho muda a legenda e os rótulos: redimensiona e refaz o `option`.
    observadorDeTamanho = new ResizeObserver(() => {
      grafico?.resize()
      desenhar()
    })
    observadorDeTamanho.observe(area.value)
  }
  // O tema e o modo ficam em atributos do <html> (V8-CMP-062).
  if (typeof MutationObserver !== 'undefined') {
    observadorDoTema = new MutationObserver(desenhar)
    observadorDoTema.observe(document.documentElement, { attributes: true, attributeFilter: ['data-tema', 'data-modo', 'class'] })
  }
  preferenciaDeCor = window.matchMedia?.('(prefers-color-scheme: dark)') || null
  preferenciaDeCor?.addEventListener?.('change', desenhar)
})

onBeforeUnmount(() => {
  observadorDeTamanho?.disconnect()
  observadorDoTema?.disconnect()
  preferenciaDeCor?.removeEventListener?.('change', desenhar)
  grafico?.dispose()
  grafico = null
})

// 8. Functions
function desenhar() {
  if (!grafico || !area.value) {
    return
  }
  const tema = temaDosTokens(window.getComputedStyle(area.value))
  grafico.setOption(montarOpcao({ ...props, largura: area.value.clientWidth, alturaEmPx: area.value.clientHeight }, tema), true)
}
</script>
