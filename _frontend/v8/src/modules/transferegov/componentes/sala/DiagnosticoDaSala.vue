<template>
  <div
    class="@container flex flex-col gap-8"
    data-tgv-diagnostico
  >
    <section
      class="flex flex-col gap-3"
      data-tgv-achados
    >
      <h3 class="m-0 font-titulo text-base font-semibold">
        Achados
      </h3>
      <p
        v-if="!dados.achados.length"
        class="m-0 text-sm text-texto-suave"
      >
        Nenhum achado para estes filtros.
      </p>
      <ul
        v-else
        class="m-0 grid list-none grid-cols-1 gap-3 p-0 @3xl:grid-cols-2"
      >
        <li
          v-for="achado in dados.achados"
          :key="achado.chave"
          class="v8-cartao flex flex-col gap-2"
          :data-tgv-achado="achado.chave"
          :data-tgv-nivel="achado.nivel"
        >
          <p class="m-0 flex items-start gap-2">
            <Etiqueta
              class="shrink-0"
              :tom="achado.nivel"
            >
              {{ ROTULO_DO_NIVEL[achado.nivel] || achado.nivel }}
            </Etiqueta>
            <strong class="font-titulo">{{ achado.titulo }}</strong>
          </p>
          <p class="m-0 text-sm text-texto-suave">
            {{ achado.detalhe }}
          </p>
          <button
            v-if="achado.destino"
            type="button"
            class="v8-btn v8-btn-fantasma self-start"
            :data-tgv-destino="achado.chave"
            @click="emit('destino', achado.destino)"
          >
            {{ achado.destino.rotulo }}
          </button>
        </li>
      </ul>
    </section>

    <section
      class="flex flex-col gap-3"
      data-tgv-carta-de-controle
    >
      <p
        v-if="!carta.grafico"
        class="m-0 text-sm text-texto-suave"
      >
        Sem anos com {{ carta.minimo }} ou mais transferências decididas: não há carta de controle para estes filtros.
      </p>
      <template v-else>
        <CartaoDeGrafico
          :grafico="carta.grafico"
          altura="22rem"
        />
        <p class="m-0 text-sm text-texto-suave">
          Média do período: <strong>{{ formatarPercentual(carta.media) }}</strong> das decididas aprovadas
          <Etiqueta class="ml-1">
            calculado
          </Etiqueta>.
          Os limites de 2σ e 3σ de cada ano dependem de quantas transferências ele decidiu.
          <template v-if="carta.fora.length">
            Com menos de {{ carta.minimo }} decididas, ficam fora: {{ carta.fora.join(', ') }}.
          </template>
        </p>
        <ul
          v-if="carta.sinais.length"
          class="m-0 flex list-none flex-col gap-1 p-0 text-sm"
          data-tgv-sinais
        >
          <li
            v-for="sinal in carta.sinais"
            :key="`${sinal.chave}-${sinal.lado}`"
            :data-tgv-sinal="`${sinal.chave}-${sinal.lado}`"
          >
            <Etiqueta :tom="sinal.lado === 'abaixo' ? 'perigo' : 'sucesso'">
              {{ sinal.lado === 'abaixo' ? 'Abaixo da média' : 'Acima da média' }}
            </Etiqueta>
            {{ primeiraMaiuscula(sinal.rotulo) }}: {{ sinal.anos.join(', ') }}
          </li>
        </ul>
        <p
          v-else
          class="m-0 text-sm"
        >
          Nenhum ano dispara as regras de Western Electric.
        </p>
        <Recolhivel titulo="Números da carta">
          <Tabela
            rotulo="Números da carta de controle"
            :colunas="COLUNAS_DA_CARTA"
            :linhas="pontos"
          >
            <template #celula-taxa="{ valor }">
              {{ formatarPercentual(valor) }}
            </template>
            <template #celula-limites_3s="{ linha }">
              <span class="whitespace-nowrap">{{ formatarPercentual(linha.inferior_3s) }} a {{ formatarPercentual(linha.superior_3s) }}</span>
            </template>
            <template #celula-limites_2s="{ linha }">
              <span class="whitespace-nowrap">{{ formatarPercentual(linha.inferior_2s) }} a {{ formatarPercentual(linha.superior_2s) }}</span>
            </template>
            <template #celula-sinais="{ valor }">
              {{ valor.length ? valor.map(chave => ROTULO_DO_SINAL[chave] || chave).join('; ') : '—' }}
            </template>
          </Tabela>
        </Recolhivel>
      </template>
    </section>

    <section
      class="flex flex-col gap-3"
      data-tgv-causas
    >
      <h3 class="m-0 font-titulo text-base font-semibold">
        Causas prováveis de rejeição
      </h3>
      <p
        v-if="!causas.rejeitadas"
        class="m-0 text-sm text-texto-suave"
      >
        Nenhuma transferência rejeitada ou cancelada para estes filtros.
      </p>
      <template v-else>
        <p class="m-0 text-sm text-texto-suave">
          {{ formatarQuantidade(causas.rejeitadas) }} rejeitadas ou canceladas, entre {{ formatarQuantidade(causas.decididas) }} decididas;
          {{ formatarQuantidade(causas.com_parecer) }} com parecer registrado. O motivo sai do parecer, da situação na fonte ou da
          situação do portal; o tipo de objeto, de termos do objeto.
        </p>
        <div class="grid grid-cols-1 gap-6 @4xl:grid-cols-2">
          <div
            class="flex flex-col gap-2"
            data-tgv-motivos
          >
            <h4 class="m-0 font-titulo text-sm font-semibold">
              Motivo registrado
            </h4>
            <ul class="m-0 flex list-none flex-col gap-2 p-0">
              <li
                v-for="motivo in causas.motivos"
                :key="motivo.chave"
                class="flex flex-col gap-1"
                :data-tgv-motivo="motivo.chave"
              >
                <p class="m-0 flex flex-wrap items-baseline justify-between gap-2">
                  <span class="font-semibold">{{ motivo.rotulo }}</span>
                  <span class="whitespace-nowrap">
                    {{ formatarQuantidade(motivo.quantidade) }} ({{ formatarPercentual(motivo.percentual) }})
                  </span>
                </p>
                <p
                  v-if="textoDasBases(motivo)"
                  class="m-0 text-xs text-texto-suave"
                >
                  {{ textoDasBases(motivo) }}
                </p>
                <Recolhivel
                  v-if="motivo.exemplos.length"
                  :titulo="`Exemplos (${motivo.exemplos.length})`"
                >
                  <ul class="m-0 flex list-none flex-col gap-2 p-0">
                    <li
                      v-for="exemplo in motivo.exemplos"
                      :key="exemplo.id"
                      class="flex flex-col gap-1"
                      data-tgv-exemplo
                    >
                      <p class="m-0 text-sm">
                        <button
                          type="button"
                          class="v8-btn v8-btn-fantasma"
                          :data-tgv-abrir-exemplo="exemplo.id"
                          @click="emit('selecionar', exemplo.id)"
                        >
                          {{ exemplo.numero || `#${exemplo.id}` }}
                        </button>
                        <span class="text-texto-suave">{{ [exemplo.ano, exemplo.orgao].filter(Boolean).join(' · ') }}</span>
                      </p>
                      <blockquote
                        v-if="exemplo.trecho"
                        class="m-0 border-l-2 border-borda pl-3 text-sm"
                      >
                        {{ exemplo.trecho }}
                      </blockquote>
                    </li>
                  </ul>
                </Recolhivel>
              </li>
            </ul>
          </div>
          <div
            class="flex flex-col gap-2"
            data-tgv-objetos
          >
            <CartaoDeGrafico
              :grafico="causas.grafico_objetos"
              altura="18rem"
            />
            <p class="m-0 text-sm text-texto-suave">
              Taxa do conjunto: <strong>{{ formatarPercentual(causas.taxa_geral) }}</strong>. Destacado o tipo com
              pelo menos 5 decididas e 15 pontos acima dela.
            </p>
            <Tabela
              rotulo="Rejeição por tipo de objeto"
              :colunas="COLUNAS_DOS_OBJETOS"
              :linhas="objetos"
            >
              <template #celula-taxa="{ linha }">
                <span class="whitespace-nowrap">
                  {{ formatarPercentual(linha.taxa) }}
                  <Etiqueta
                    v-if="linha.acima"
                    class="ml-1"
                    tom="aviso"
                  >
                    acima
                  </Etiqueta>
                </span>
              </template>
            </Tabela>
          </div>
        </div>
      </template>
    </section>
  </div>
</template>

<script setup>
// O diagnóstico da sala de situação (docs/specs/transferegov/sala-de-situacao.md, TGV-SAL-007
// e 010 a 012, D5): os achados por regra, cada um com o caminho para a carteira; a carta de
// controle p da taxa de aprovação, com os sinais de Western Electric; e as causas prováveis de
// rejeição, pelo motivo registrado, com o trecho do parecer, e pelo tipo de objeto. Os números
// e os textos chegam prontos do servidor; os trechos entram como texto.

// 1. Imports
import { computed } from 'vue'
import Etiqueta from '~@/componentes/Etiqueta.vue'
import Recolhivel from '~@/componentes/Recolhivel.vue'
import Tabela from '~@/componentes/Tabela.vue'
import CartaoDeGrafico from '~@/modules/transferegov/componentes/sala/CartaoDeGrafico.vue'
import { formatarPercentual, formatarQuantidade } from '~@/modules/transferegov/formatos'

// 2. Composables
// 3. Props & Emits
const props = defineProps({
  // `sala.diagnostico` do JSON da sala.
  dados: {
    type: Object,
    required: true
  }
})
// `destino`: { aba, recorte?, filtros? } de um achado; `selecionar`: o id de um exemplo.
const emit = defineEmits(['destino', 'selecionar'])

// 4. State & Refs
const ROTULO_DO_NIVEL = { perigo: 'Crítico', aviso: 'Atenção', info: 'Informação' }
const ROTULO_DO_SINAL = {
  alem_de_3s: 'além de 3σ',
  dois_de_tres: 'dois de três além de 2σ',
  oito_seguidos: 'oito seguidos do mesmo lado'
}
const ROTULO_DA_BASE = { parecer: 'pelo parecer', fonte: 'pela situação na fonte', situacao: 'pela situação do portal' }
const COLUNAS_DA_CARTA = [
  { chave: 'ano', rotulo: 'Ano' },
  { chave: 'decididas', rotulo: 'Decididas', alinhar: 'direita' },
  { chave: 'aprovadas', rotulo: 'Aprovadas', alinhar: 'direita' },
  { chave: 'taxa', rotulo: 'Taxa', alinhar: 'direita' },
  { chave: 'limites_2s', rotulo: 'Limites de 2σ', alinhar: 'direita' },
  { chave: 'limites_3s', rotulo: 'Limites de 3σ', alinhar: 'direita' },
  { chave: 'sinais', rotulo: 'Sinais' }
]
const COLUNAS_DOS_OBJETOS = [
  { chave: 'rotulo', rotulo: 'Tipo de objeto' },
  { chave: 'decididas', rotulo: 'Decididas', alinhar: 'direita' },
  { chave: 'rejeitadas', rotulo: 'Rejeitadas ou canceladas', alinhar: 'direita' },
  { chave: 'taxa', rotulo: 'Taxa', alinhar: 'direita' }
]

// 5. Computed Properties
const carta = computed(() => props.dados.carta)
const causas = computed(() => props.dados.causas)
const pontos = computed(() => carta.value.pontos.map(ponto => ({ ...ponto, id: ponto.ano })))
const objetos = computed(() => (causas.value.objetos || []).map(objeto => ({ ...objeto, id: objeto.chave })))

// 6. Watchers
// 7. Events & Lifecycle Hooks
// 8. Functions
function textoDasBases(motivo) {
  return Object.entries(motivo.por_base || {})
    .filter(([, quantidade]) => quantidade)
    .map(([base, quantidade]) => `${formatarQuantidade(quantidade)} ${ROTULO_DA_BASE[base] || base}`)
    .join(' · ')
}

function primeiraMaiuscula(texto) {
  return texto ? texto.charAt(0).toUpperCase() + texto.slice(1) : ''
}
</script>
