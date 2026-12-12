<template>
  <div
    class="v8-mapa-tela"
    :data-recolhido="aberto ? undefined : ''"
    data-zon-tela
  >
    <Mapa
      v-if="!falha"
      v-model:escolhida="escolhida"
      rotulo="Mapa das zonas urbanas de Jataí"
      :areas="areas"
      :pintar="pintar"
      :folga="folga"
      :vista="CIDADE"
      @ponto="aoClicarNoPonto"
      @falha="falha = true"
    />

    <section
      ref="painel"
      class="v8-mapa-painel"
      aria-label="Zonas"
    >
      <header class="flex items-center gap-2 px-4 py-3">
        <div class="flex-1">
          <a
            class="text-sm"
            :href="dados.enderecos.portal"
          >Voltar ao portal</a>
          <h1 class="m-0 font-titulo text-xl leading-tight font-semibold">
            Zoneamento de Jataí
          </h1>
        </div>
        <button
          type="button"
          class="v8-btn v8-btn-icone"
          :aria-label="aberto ? 'Recolher o painel' : 'Abrir o painel'"
          :aria-expanded="aberto ? 'true' : 'false'"
          :aria-controls="idDoCorpo"
          data-zon-recolher
          @click="aberto = !aberto"
        >
          <svg
            class="v8-mapa-seta size-5"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="2"
            aria-hidden="true"
          ><path :d="ICONES.acima" /></svg>
        </button>
      </header>
      <div
        v-show="aberto"
        :id="idDoCorpo"
        ref="corpo"
        class="v8-mapa-corpo"
      >
        <p
          v-if="falha"
          class="v8-alerta v8-alerta-aviso mb-3"
          role="alert"
          data-zon-falha
        >
          O mapa não abriu neste navegador. A lista e os textos da lei continuam aqui.
        </p>
        <FichaDaZona
          v-if="zona"
          :zona="zona"
          :vizinhas="vizinhas"
          @escolher="escolherVizinha"
          @fechar="escolhida = ''"
        />
        <template v-else>
          <Chave
            v-if="!falha"
            v-model="pintar"
            class="mb-3"
            rotulo="Mostrar as cores de todas as zonas"
          />
          <MenuDasZonas
            v-model:busca="busca"
            :tipos="dados.tipos"
            @escolher="escolherNaLista"
          />
        </template>
      </div>
    </section>

    <p class="v8-mapa-aviso">
      Mapa informativo: vale o texto da lei.
    </p>
  </div>
</template>

<script setup>
// A tela do mapa do zoneamento (docs/specs/zoneamento/tela.md): o mapa na janela inteira, com o menu
// das zonas suspenso. Os textos vêm do Django na página; as geometrias, do JSON do v8.

// 1. Imports
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, shallowRef, useId, watch } from 'vue'
import Chave from '~@/componentes/Chave.vue'
import { ICONES } from '~@/componentes/icones'
import Mapa from '~@/componentes/Mapa.vue'
import http from '~@/http/client'
import FichaDaZona from '~@/modules/zoneamento/componentes/FichaDaZona.vue'
import MenuDasZonas from '~@/modules/zoneamento/componentes/MenuDasZonas.vue'
import { areasDoMapa, enderecoDaZona, listarZonas } from '~@/modules/zoneamento/zonas'

// 2. Composables
// 3. Props & Emits
const props = defineProps({
  dados: {
    type: Object,
    required: true
  }
})

// 4. State & Refs
// A cidade, e não o recorte inteiro: é o que interessa ao abrir.
const CIDADE = [-51.775, -17.935, -51.67, -17.825]
const idDoCorpo = useId()
const painel = ref(null)
const corpo = ref(null)
const desenhos = shallowRef({})
const escolhida = ref(props.dados.escolhida)
const noPonto = ref([])
const busca = ref('')
const pintar = ref(true)
const aberto = ref(true)
const falha = ref(false)
const folga = reactive({ top: 0, right: 0, bottom: 0, left: 0 })
let rolagemDaLista = 0

// 5. Computed Properties
const zonas = computed(() => listarZonas(props.dados.tipos))
const porSlug = computed(() => new Map(zonas.value.map(item => [item.slug, item])))
const areas = computed(() => areasDoMapa(zonas.value, desenhos.value))
const zona = computed(() => porSlug.value.get(escolhida.value) || null)
const vizinhas = computed(() =>
  noPonto.value.includes(escolhida.value)
    ? noPonto.value.filter(slug => slug !== escolhida.value).map(slug => porSlug.value.get(slug))
    : []
)

// 6. Watchers
watch(escolhida, (slug, anterior) => {
  if (slug) {
    aberto.value = true
  } else {
    noPonto.value = []
  }
  if (!anterior) {
    rolagemDaLista = corpo.value.scrollTop
  }
  nextTick(() => arrumarPainel(slug, anterior))
  const endereco = enderecoDaZona(props.dados.enderecos.pagina, slug)
  if (endereco !== window.location.pathname + window.location.search) {
    window.history.pushState(null, '', endereco)
  }
})
watch(aberto, medirNoProximoQuadro)

// 7. Events & Lifecycle Hooks
onMounted(async () => {
  medir()
  window.addEventListener('resize', medir)
  window.addEventListener('popstate', lerEndereco)
  try {
    desenhos.value = (await http.get(props.dados.enderecos.desenhos)).zonas
  } catch {
    falha.value = true
  }
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', medir)
  window.removeEventListener('popstate', lerEndereco)
})

// 8. Functions
// Quanto o painel cobre do mapa, para a câmera enquadrar a zona no que sobra.
function medir() {
  const caixa = painel.value?.getBoundingClientRect()
  if (!caixa) {
    return
  }
  const embaixo = caixa.width > window.innerWidth * 0.8
  folga.left = embaixo ? 0 : aberto.value ? Math.round(caixa.right) : 0
  folga.bottom = embaixo ? Math.round(caixa.height) : 0
}

function medirNoProximoQuadro() {
  requestAnimationFrame(medir)
}

// A ficha abre do começo. Ao fechar, a lista volta para onde estava, e o foco, para a zona que saiu.
function arrumarPainel(slug, anterior) {
  if (!corpo.value) {
    return
  }
  corpo.value.scrollTop = slug ? 0 : rolagemDaLista
  if (!slug) {
    corpo.value.querySelector(`[data-zon-item="${anterior}"]`)?.focus({ preventScroll: true })
  }
}

function lerEndereco() {
  const slug = new URLSearchParams(window.location.search).get('zona') || ''
  escolhida.value = porSlug.value.has(slug) ? slug : ''
}

function aoClicarNoPonto(slugs) {
  noPonto.value = slugs
}

function escolherNaLista(slug) {
  noPonto.value = []
  escolhida.value = slug
}

// A outra zona do mesmo ponto: a lista das do ponto continua a mesma.
function escolherVizinha(slug) {
  escolhida.value = slug
}
</script>
