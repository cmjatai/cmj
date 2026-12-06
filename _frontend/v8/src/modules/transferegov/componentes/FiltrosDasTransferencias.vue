<template>
  <BarraDeFiltros
    rotulo="Filtros das transferências"
    :ativos="ativos"
    @remover="removerFiltro"
    @limpar="limparFiltros"
  >
    <component
      :is="recolhida ? Recolhivel : 'div'"
      v-bind="recolhida ? { titulo: 'Filtros' } : {}"
      class="v8-filtros-linha @container"
      data-tgv-filtros-recolhiveis
    >
      <!-- Grade de 12 colunas, pela largura da barra (TGV-TEL-018): a primeira coluna tem um
           mínimo, para a UF caber. -->
      <div
        class="grid grid-cols-12 items-end gap-3 @5xl:grid-cols-[minmax(5.75rem,1fr)_repeat(11,minmax(0,1fr))]"
        data-tgv-grade
      >
        <template
          v-for="campo in CAMPOS_DA_BARRA"
          :key="campo.chave"
        >
          <div
            v-if="campo.chave === 'busca'"
            :class="['v8-campo mb-0', campo.classe]"
            data-tgv-filtro="busca"
          >
            <label
              class="v8-rotulo"
              for="tgv-busca"
            >Busca</label>
            <input
              id="tgv-busca"
              v-model="textoDaBusca"
              type="search"
              class="v8-entrada"
              placeholder="Número, objeto, recebedor…"
              data-tgv-busca
              @input="buscarDepois"
              @keydown.enter.prevent="buscarAgora"
            >
          </div>
          <div
            v-else-if="campo.chave === 'periodo'"
            :class="['v8-campo mb-0', campo.classe]"
            data-tgv-filtro="periodo"
          >
            <template v-if="atual?.periodo">
              <span class="v8-rotulo">Período</span>
              <IntervaloDeAnos
                v-model="rascunhoDoPeriodo"
                rotulo="Período"
                :min="atual.periodo.min"
                :max="atual.periodo.max"
                :hoje="atual.periodo.hoje"
                @confirmar="escolherPeriodo"
              />
            </template>
          </div>
          <div
            v-else
            :class="['v8-campo mb-0', campo.classe]"
            :data-tgv-filtro="campo.chave"
          >
            <label
              class="v8-rotulo"
              :for="`tgv-filtro-${campo.chave}`"
            >{{ FILTRO_DA_CHAVE[campo.chave].rotulo }}</label>
            <SelecaoBusca
              v-if="FILTRO_DA_CHAVE[campo.chave].comBusca"
              :id="`tgv-filtro-${campo.chave}`"
              class="max-w-none"
              :model-value="estado.filtros[campo.chave] || undefined"
              :opcoes="opcoesDe(campo.chave)"
              :disabled="!opcoesDe(campo.chave).length"
              placeholder="Todos"
              @update:model-value="valor => escolher(campo.chave, valor)"
            />
            <Selecao
              v-else
              :id="`tgv-filtro-${campo.chave}`"
              :model-value="estado.filtros[campo.chave] || undefined"
              :opcoes="opcoesDe(campo.chave)"
              :disabled="!opcoesDe(campo.chave).length"
              placeholder="Todos"
              @update:model-value="valor => escolher(campo.chave, valor)"
            />
          </div>
        </template>
      </div>
    </component>
  </BarraDeFiltros>
</template>

<script setup>
// A barra de filtros das transferências, do explorador e da sala de situação
// (docs/specs/transferegov/telas.md, TGV-TEL-012, 013 e 018; docs/specs/transferegov/
// sala-de-situacao.md, TGV-SAL-002): facetas com a quantidade, busca, período, as fichas dos
// filtros aplicados e a do recorte. Não navega: emite `navegar` com as mudanças, e quem a usa
// leva o estado ao endereço.

// 1. Imports
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import BarraDeFiltros from '~@/componentes/BarraDeFiltros.vue'
import IntervaloDeAnos from '~@/componentes/IntervaloDeAnos.vue'
import Recolhivel from '~@/componentes/Recolhivel.vue'
import Selecao from '~@/componentes/Selecao.vue'
import SelecaoBusca from '~@/componentes/SelecaoBusca.vue'
import { FILTROS } from '~@/modules/transferegov/endereco'
import { formatarQuantidade } from '~@/modules/transferegov/formatos'

// 2. Composables
// 3. Props & Emits
const props = defineProps({
  // O estado do endereço (`estadoDaQuery`).
  estado: {
    type: Object,
    required: true
  },
  // A última resposta do JSON: filtros aplicados, facetas, período e recorte.
  atual: {
    type: Object,
    default: null
  },
  // A resposta em `atual` é a do estado em `estado` (não está carregando outra).
  confirmado: {
    type: Boolean,
    default: false
  },
  // Os controles num recolhível, com as fichas sempre à vista (a sala de situação).
  recolhida: {
    type: Boolean,
    default: false
  }
})
const emit = defineEmits(['navegar'])

// 4. State & Refs
// Espera depois da última tecla antes de pedir a busca, em milissegundos.
const ESPERA_DA_BUSCA = 400
// A barra em 12 colunas (TGV-TEL-018), em três linhas na barra larga: UF 1, município 2, módulo,
// tipo e órgão 3; situação e parlamentar 3, busca 6; ano 2, período 10. Na barra média, as
// colunas dobram, e a busca fica sozinha na linha; na estreita, cada campo ocupa a linha, menos
// UF e município, que dividem a primeira. Os campos enchem a coluna. As classes ficam escritas
// por inteiro, para o Tailwind encontrá-las.
const CAMPOS_DA_BARRA = [
  { chave: 'uf', classe: 'col-span-4 @3xl:col-span-2 @5xl:col-span-1' },
  { chave: 'municipio', classe: 'col-span-8 @3xl:col-span-4 @5xl:col-span-2' },
  { chave: 'modulo', classe: 'col-span-12 @3xl:col-span-6 @5xl:col-span-3' },
  { chave: 'tipo', classe: 'col-span-12 @3xl:col-span-6 @5xl:col-span-3' },
  { chave: 'orgao', classe: 'col-span-12 @3xl:col-span-6 @5xl:col-span-3' },
  { chave: 'situacao', classe: 'col-span-12 @3xl:col-span-6 @5xl:col-span-3' },
  { chave: 'parlamentar', classe: 'col-span-12 @3xl:col-span-6 @5xl:col-span-3' },
  { chave: 'busca', classe: 'col-span-12 @5xl:col-span-6' },
  { chave: 'ano', classe: 'col-span-12 @3xl:col-span-3 @5xl:col-span-2' },
  { chave: 'periodo', classe: 'col-span-12 @3xl:col-span-9 @5xl:col-span-10' }
]
const FILTRO_DA_CHAVE = Object.fromEntries(FILTROS.map(filtro => [filtro.chave, filtro]))
const textoDaBusca = ref('')
// O período enquanto o deslizante é arrastado; o endereço só muda ao confirmar (TGV-PAI-012).
const rascunhoDoPeriodo = ref(null)
// A busca só vai ao endereço depois de uma pausa na digitação.
const buscarDepois = _.debounce(buscarAgora, ESPERA_DA_BUSCA)

// 5. Computed Properties
// Os filtros aplicados, como fichas. Valor que o servidor ignorou não vira ficha.
const ativos = computed(() => {
  const aplicados = props.atual?.filtros
  const confere = Boolean(aplicados) && props.confirmado
  const fichas = FILTROS.filter(filtro => props.estado.filtros[filtro.chave])
    .filter(filtro => !confere || !vazio(aplicados[filtro.chave]))
    .map(filtro => ({
      chave: filtro.chave,
      rotulo: filtro.rotulo,
      valor: rotuloDaOpcao(filtro.chave, props.estado.filtros[filtro.chave])
    }))
  // O período (docs/specs/transferegov/paineis.md, TGV-PAI-010), com o rótulo do servidor.
  if ((props.estado.de || props.estado.ate) && (!confere || aplicados.de || aplicados.ate)) {
    fichas.push({ chave: 'periodo', rotulo: 'Período', valor: confere ? props.atual.periodo?.rotulo : textoDoPeriodo() })
  }
  // O recorte de um indicador ou alerta da sala (TGV-SAL-004), com o rótulo do servidor.
  if (props.estado.recorte && (!confere || aplicados.recorte)) {
    fichas.push({ chave: 'recorte', rotulo: 'Recorte', valor: props.atual?.recorte?.rotulo || props.estado.recorte })
  }
  if (props.estado.busca) {
    fichas.push({ chave: 'busca', rotulo: 'Busca', valor: props.estado.busca })
  }
  return fichas
})

// 6. Watchers
// O deslizante mostra o período do endereço, nos limites do domínio que o servidor mandou.
watch(
  () => [props.estado.de, props.estado.ate, props.atual?.periodo?.min, props.atual?.periodo?.max],
  ([de, ate, min, max]) => {
    rascunhoDoPeriodo.value = de || ate ? [Number(de || min), Number(ate || max)] : null
  },
  { immediate: true }
)

// Voltar e avançar trazem outra busca: o campo acompanha o endereço.
watch(
  () => props.estado.busca,
  valor => {
    if (valor !== textoDaBusca.value.trim()) {
      buscarDepois.cancel()
      textoDaBusca.value = valor
    }
  },
  { immediate: true }
)

// 7. Events & Lifecycle Hooks
onBeforeUnmount(() => buscarDepois.cancel())

// 8. Functions
function vazio(valor) {
  return valor === null || valor === undefined || valor === '' || (Array.isArray(valor) && !valor.length)
}

// Opções de um filtro: as da faceta, com a quantidade no rótulo (TGV-TEL-013).
function opcoesDe(chave) {
  return (props.atual?.facetas?.[chave] || []).map(opcao => ({
    valor: String(opcao.valor),
    rotulo: `${opcao.rotulo} (${formatarQuantidade(opcao.quantidade)})`
  }))
}

function rotuloDaOpcao(chave, valor) {
  const opcao = (props.atual?.facetas?.[chave] || []).find(item => String(item.valor) === valor)
  return opcao ? String(opcao.rotulo) : valor
}

function escolher(chave, valor) {
  emit('navegar', { filtros: { [chave]: vazio(valor) ? '' : String(valor) } })
}

function removerFiltro(chave) {
  if (chave === 'busca') {
    buscarDepois.cancel()
    textoDaBusca.value = ''
    emit('navegar', { busca: '' })
    return
  }
  if (chave === 'periodo') {
    emit('navegar', { de: '', ate: '' })
    return
  }
  if (chave === 'recorte') {
    emit('navegar', { recorte: '' })
    return
  }
  emit('navegar', { filtros: { [chave]: '' } })
}

function limparFiltros() {
  buscarDepois.cancel()
  textoDaBusca.value = ''
  emit('navegar', {
    filtros: Object.fromEntries(FILTROS.map(filtro => [filtro.chave, ''])),
    de: '',
    ate: '',
    recorte: '',
    busca: ''
  })
}

// O período escolhido vai ao endereço; `null` é "Tudo".
function escolherPeriodo(intervalo) {
  const [de, ate] = intervalo || ['', '']
  if (String(de) !== props.estado.de || String(ate) !== props.estado.ate) {
    emit('navegar', { de: String(de), ate: String(ate) })
  }
}

function textoDoPeriodo() {
  const { de, ate } = props.estado
  if (de && ate) {
    return de === ate ? de : `${de} a ${ate}`
  }
  return de ? `desde ${de}` : `até ${ate}`
}

function buscarAgora() {
  buscarDepois.cancel()
  const busca = textoDaBusca.value.trim()
  if (busca !== props.estado.busca) {
    emit('navegar', { busca })
  }
}
</script>
