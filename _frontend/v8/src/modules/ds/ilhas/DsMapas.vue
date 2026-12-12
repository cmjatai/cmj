<template>
  <div class="flex flex-col gap-2">
    <code class="text-xs text-texto-suave">Mapa com áreas, a escolhida em destaque e o painel suspenso por cima</code>
    <div class="relative h-[32rem] overflow-hidden rounded-md border border-borda">
      <Mapa
        v-model:escolhida="escolhida"
        rotulo="Três áreas de exemplo"
        embutido
        :areas="AREAS"
        :pintar="pintar"
        :vista="VISTA"
      />
      <section
        class="v8-mapa-painel"
        aria-label="Áreas de exemplo"
      >
        <header class="px-4 py-3 font-titulo font-semibold">
          Áreas de exemplo
        </header>
        <div class="v8-mapa-corpo">
          <Chave
            v-model="pintar"
            class="mb-3"
            rotulo="Mostrar as cores de todas"
          />
          <button
            v-for="item in AREAS"
            :key="item.id"
            type="button"
            class="v8-mapa-item"
            :aria-pressed="escolhida === item.id ? 'true' : 'false'"
            @click="escolhida = escolhida === item.id ? '' : item.id"
          >
            <span
              class="v8-mapa-cor"
              :style="{ background: `var(${item.cor})` }"
              aria-hidden="true"
            />
            {{ item.nome }}
          </button>
        </div>
      </section>
      <p class="v8-mapa-aviso">
        Áreas fictícias.
      </p>
    </div>
  </div>
</template>

<script setup>
// Seção "Mapas" da vitrine (docs/specs/v8/ds.md, V8-DS-026), com áreas fictícias.

// 1. Imports
import { ref } from 'vue'
import Chave from '~@/componentes/Chave.vue'
import Mapa from '~@/componentes/Mapa.vue'

// 4. State & Refs
const VISTA = [-51.745, -17.9, -51.695, -17.865]
// A "C" fica inteira sobre a "A": a de maior precedência vem primeiro, e a outra perde aquela parte.
const AREAS = [
  { id: 'c', nome: 'Área C, por cima da A', cor: '--cor-zoneamento-ze', geometria: area(anel(-51.728, -17.885, -51.722, -17.879)) },
  { id: 'b', nome: 'Área B', cor: '--cor-zoneamento-zr-02', geometria: area(anel(-51.716, -17.888, -51.706, -17.876)) },
  {
    id: 'a',
    nome: 'Área A',
    cor: '--cor-zoneamento-zr-01',
    geometria: area(anel(-51.734, -17.89, -51.718, -17.874)),
    pintura: area(anel(-51.734, -17.89, -51.718, -17.874), anel(-51.728, -17.885, -51.722, -17.879))
  }
]
const escolhida = ref('')
const pintar = ref(true)

// 8. Functions
function anel(oeste, sul, leste, norte) {
  const canto = [oeste, sul]
  return [canto, [leste, sul], [leste, norte], [oeste, norte], canto]
}

// O primeiro anel é o contorno, e os outros são furos.
function area(...aneis) {
  return { type: 'MultiPolygon', coordinates: [aneis] }
}
</script>
