<template>
  <div class="flex flex-col gap-8">
    <div class="flex flex-col gap-2">
      <code class="text-xs text-texto-suave">BarraDeFiltros</code>
      <BarraDeFiltros
        :ativos="ativos"
        @remover="removerFiltro"
        @limpar="limparFiltros"
      >
        <Selecao
          v-model="bairro"
          rotulo="Bairro"
          placeholder="Bairro"
          :opcoes="BAIRROS"
        />
        <input
          v-model="busca"
          type="search"
          class="v8-entrada"
          aria-label="Busca"
          placeholder="Busca"
        >
      </BarraDeFiltros>
    </div>

    <div class="flex flex-col gap-2">
      <code class="text-xs text-texto-suave">Tabela, Etiqueta</code>
      <Tabela
        v-model:ordem="ordem"
        rotulo="Pessoas de exemplo"
        rotulo-vazio="Ninguém com estes filtros."
        :colunas="COLUNAS"
        :linhas="pessoas"
        @selecionar="linha => (escolhida = linha.nome)"
      >
        <template #celula-situacao="{ linha }">
          <Etiqueta :tom="linha.tom">
            {{ linha.situacao }}
          </Etiqueta>
        </template>
      </Tabela>
      <p
        class="text-sm text-texto-suave"
        data-ds-dados-escolhida
      >
        {{ escolhida }}
      </p>
      <p class="flex flex-wrap gap-2">
        <Etiqueta
          v-for="tom in TONS"
          :key="tom"
          :tom="tom"
        >
          {{ tom }}
        </Etiqueta>
      </p>
    </div>

    <div class="flex flex-col gap-2">
      <code class="text-xs text-texto-suave">IntervaloDeAnos</code>
      <IntervaloDeAnos
        v-model="periodo"
        rotulo="Período de exemplo"
        :min="2015"
        :max="2026"
        :hoje="2026"
        @confirmar="valor => (periodoConfirmado = valor ? valor.join(' a ') : 'Tudo')"
      />
      <p
        class="m-0 text-sm text-texto-suave"
        data-ds-dados-periodo
      >
        Confirmado: {{ periodoConfirmado }}
      </p>
    </div>

    <div class="flex flex-col gap-2">
      <code class="text-xs text-texto-suave">LinhaDoTempo</code>
      <LinhaDoTempo
        rotulo="Linha do tempo de exemplo"
        hoje="2026-11-22"
        :linhas="LINHAS"
        :tipos-de-marco="MARCOS"
        @selecionar="id => (escolhida = rotuloDaLinha(id))"
      />
    </div>
  </div>
</template>

<script setup>
// Ilha `ds-dados` da vitrine (V8-CMP-052): os componentes do grupo "Dados" de componentes.md, com
// dados fixos e fictícios. A ordenação e o filtro da amostra são locais; nada vai ao servidor
// (V8-DS-044).

// 1. Imports
import { computed, ref } from 'vue'
import BarraDeFiltros from '~@/componentes/BarraDeFiltros.vue'
import Etiqueta from '~@/componentes/Etiqueta.vue'
import IntervaloDeAnos from '~@/componentes/IntervaloDeAnos.vue'
import LinhaDoTempo from '~@/componentes/LinhaDoTempo.vue'
import Selecao from '~@/componentes/Selecao.vue'
import Tabela from '~@/componentes/Tabela.vue'

// 2. Composables
// 3. Props & Emits
// 4. State & Refs
const TONS = ['neutra', 'sucesso', 'info', 'aviso', 'perigo']
const BAIRROS = [
  { valor: 'Centro', rotulo: 'Centro' },
  { valor: 'Vila Nova', rotulo: 'Vila Nova' },
  { valor: 'Jardim Sul', rotulo: 'Jardim Sul' }
]
const COLUNAS = [
  { chave: 'nome', rotulo: 'Nome', ordenavel: true },
  { chave: 'bairro', rotulo: 'Bairro' },
  { chave: 'valor', rotulo: 'Valor', ordenavel: true, alinhar: 'direita' },
  { chave: 'situacao', rotulo: 'Situação' }
]
const PESSOAS = [
  { id: 1, nome: 'Ana Lima', bairro: 'Centro', valor: 1250, situacao: 'Em dia', tom: 'sucesso' },
  { id: 2, nome: 'Bruno Costa', bairro: 'Vila Nova', valor: 980, situacao: 'A vencer', tom: 'aviso' },
  { id: 3, nome: 'Carla Dias', bairro: 'Jardim Sul', valor: 4300, situacao: 'Vencida', tom: 'perigo' },
  { id: 4, nome: 'Davi Rocha', bairro: 'Centro', valor: 610, situacao: 'Em análise', tom: 'info' }
]
const MARCOS = [
  { tipo: 'envio', rotulo: 'Envio' },
  { tipo: 'resultado', rotulo: 'Resultado' },
  { tipo: 'celebracao', rotulo: 'Celebração' },
  { tipo: 'assinatura', rotulo: 'Assinatura', forma: 'estrela' },
  { tipo: 'fim', rotulo: 'Fim' },
  { tipo: 'entrega', rotulo: 'Entrega', forma: 'triangulo' }
]
const LINHAS = [
  linhaDeAmostra(1, '2026', 'Projeto A', 'Em análise', 'info', { inicio: '2026-03-02', analise_ate: '2026-11-22', fim_estimado: '2027-06-30' }),
  linhaDeAmostra(2, '2025', 'Projeto B', 'A vencer', 'aviso', {
    inicio: '2025-02-10',
    analise_ate: '2025-05-20',
    assinatura: '2025-06-12',
    fim: '2026-12-31',
    entrega: '2027-03-01'
  }),
  linhaDeAmostra(3, '2024', 'Projeto C', 'Em dia', 'sucesso', { inicio: '2024-04-01', analise_ate: '2024-08-15', fim: '2028-03-31' }),
  linhaDeAmostra(4, '2022', 'Projeto D', 'Vencida', 'perigo', { inicio: '2022-01-15', analise_ate: '2022-06-01', fim: '2025-12-31' }),
  linhaDeAmostra(5, '2020', 'Projeto E', 'Encerrada', 'neutra', { inicio: '2020-05-05', fim: '2023-05-05' })
]
const bairro = ref(undefined)
const busca = ref('')
const ordem = ref('nome')
const escolhida = ref('')
// O IntervaloDeAnos: o v-model acompanha o arraste; o confirmado, o fim dele.
const periodo = ref(null)
const periodoConfirmado = ref('Tudo')

// 5. Computed Properties
const ativos = computed(() => [
  ...(bairro.value ? [{ chave: 'bairro', rotulo: 'Bairro', valor: bairro.value }] : []),
  ...(busca.value ? [{ chave: 'busca', rotulo: 'Busca', valor: busca.value }] : [])
])

const pessoas = computed(() => {
  const termo = busca.value.trim().toLowerCase()
  const filtradas = PESSOAS.filter(
    pessoa => (!bairro.value || pessoa.bairro === bairro.value) && (!termo || pessoa.nome.toLowerCase().includes(termo))
  )
  const chave = ordem.value.replace(/^-/, '')
  return _.orderBy(filtradas, [chave], [ordem.value.startsWith('-') ? 'desc' : 'asc'])
})

// 6. Watchers
// 7. Events & Lifecycle Hooks
// 8. Functions
// Linha de amostra: marcos de envio, resultado, celebração, assinatura, fim e entrega tirados
// das datas; assinatura e entrega com as formas que a vitrine escolhe.
function linhaDeAmostra(id, grupo, rotulo, rotuloDoTom, tom, datas) {
  const marcos = [
    ['envio', datas.inicio],
    ['resultado', datas.analise_ate],
    ['celebracao', datas.analise_ate],
    ['assinatura', datas.assinatura],
    ['fim', datas.fim],
    ['entrega', datas.entrega]
  ]
    .filter(([, data]) => data)
    .map(([tipo, data]) => ({ tipo, data, rotulo: MARCOS.find(marco => marco.tipo === tipo).rotulo }))
  return {
    id,
    grupo,
    rotulo,
    subrotulo: 'Unidade de exemplo',
    fim: null,
    fim_estimado: null,
    analise_ate: null,
    ...datas,
    marcos,
    tom,
    rotulo_do_tom: rotuloDoTom
  }
}

function rotuloDaLinha(id) {
  return LINHAS.find(item => item.id === id)?.rotulo || ''
}

function removerFiltro(chave) {
  if (chave === 'bairro') {
    bairro.value = undefined
  } else {
    busca.value = ''
  }
}

function limparFiltros() {
  bairro.value = undefined
  busca.value = ''
}
</script>
