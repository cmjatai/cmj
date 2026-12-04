<template>
  <div class="grid gap-8 md:grid-cols-2">
    <div class="flex flex-col gap-2">
      <code class="text-xs text-texto-suave">Grafico tipo="barras" empilhado, com linha no segundo eixo</code>
      <Grafico
        rotulo="Projetos por ano e situação, com o valor do ano"
        tipo="barras"
        empilhado
        :categorias="ANOS"
        :series="EVOLUCAO"
        formato-secundario="moeda"
      />
    </div>
    <div class="flex flex-col gap-2">
      <code class="text-xs text-texto-suave">Grafico tipo="linhas"</code>
      <Grafico
        rotulo="Valor executado por ano"
        tipo="linhas"
        :categorias="ANOS"
        :series="[{ nome: 'Executado', valores: [120000, 180000, 90000, 240000, 310000] }]"
        formato="moeda"
      />
    </div>
    <div class="flex flex-col gap-2">
      <code class="text-xs text-texto-suave">Grafico tipo="rosca"</code>
      <Grafico
        rotulo="Valor por origem"
        tipo="rosca"
        :categorias="['Origem A', 'Origem B', 'Origem C']"
        :series="[{ nome: 'Valor', valores: [520000, 310000, 140000] }]"
        formato="moeda"
      />
    </div>
    <div class="flex flex-col gap-2">
      <code class="text-xs text-texto-suave">Grafico Pareto: barras com o acumulado no segundo eixo</code>
      <Grafico
        rotulo="Pareto de valor por órgão de exemplo"
        tipo="barras"
        :categorias="['Órgão A', 'Órgão B', 'Órgão C', 'Outros']"
        :series="PARETO"
        formato="moeda"
        formato-secundario="percentual"
      />
    </div>
    <div class="flex flex-col gap-2">
      <code class="text-xs text-texto-suave">Grafico tipo="funil"</code>
      <Grafico
        rotulo="Pedidos por etapa"
        tipo="funil"
        :categorias="['Recebidos', 'Analisados', 'Aprovados', 'Entregues']"
        :series="[{ nome: 'Pedidos', valores: [120, 84, 51, 37] }]"
      />
    </div>
    <div class="flex flex-col gap-2">
      <code class="text-xs text-texto-suave">Grafico tipo="radar", de 0 a 100</code>
      <Grafico
        rotulo="Três equipes em cinco eixos"
        tipo="radar"
        :categorias="['Volume', 'Valor', 'Qualidade', 'Prazo', 'Regularidade']"
        :series="RADAR"
        formato="percentual"
        :maximo="100"
      />
    </div>
    <div class="flex flex-col gap-2 md:col-span-2">
      <code class="text-xs text-texto-suave">Grafico tipo="linhas" com faixas em degraus e pontos em destaque (carta de controle)</code>
      <Grafico
        rotulo="Taxa de acerto por ano, com os limites de controle"
        tipo="linhas"
        :categorias="ANOS_DA_CARTA"
        :series="CARTA"
        :faixas="FAIXAS"
        formato="percentual"
        :minimo="0"
        :maximo="100"
      />
    </div>
  </div>
</template>

<script setup>
// Ilha `ds-graficos` da vitrine (docs/specs/v8/componentes.md, V8-CMP-065 a 068): o componente
// Grafico com dados fixos e fictícios, sem requisição.

// 1. Imports
import Grafico from '~@/componentes/Grafico.vue'

// 2. Composables
// 3. Props & Emits
// 4. State & Refs
const ANOS = ['2022', '2023', '2024', '2025', '2026']
const EVOLUCAO = [
  { nome: 'Concluídos', valores: [4, 3, 2, 1, 0], cor: '--cor-sucesso' },
  { nome: 'Em andamento', valores: [1, 2, 3, 4, 2], cor: '--cor-primaria' },
  { nome: 'Recusados', valores: [2, 1, 1, 0, 1], cor: '--cor-perigo' },
  { nome: 'Valor do ano', valores: [310000, 280000, 420000, 390000, 150000], tipo: 'linha', eixo: 1, cor: '--cor-texto' }
]
const RADAR = [
  { nome: 'Equipe A', valores: [100, 80, 62, 70, 90] },
  { nome: 'Equipe B', valores: [45, 100, 75, 40, 60] },
  { nome: 'Equipe C', valores: [20, 15, 95, 85, 30] }
]
const ANOS_DA_CARTA = ['2019', '2020', '2021', '2022', '2023', '2024', '2025']
const CARTA = [
  {
    nome: 'Taxa de acerto',
    valores: [52, 61, 48, 22, 55, 58, 90],
    cor: '--cor-primaria',
    destaques: [
      { indice: 3, cor: '--cor-perigo' },
      { indice: 6, cor: '--cor-sucesso' }
    ]
  },
  { nome: 'Média', valores: [55, 55, 55, 55, 55, 55, 55], cor: '--cor-texto-suave', tracejado: true }
]
const FAIXAS = [
  { nome: 'Limites de 3σ', inferior: [25, 30, 20, 28, 31, 27, 33], superior: [85, 80, 90, 82, 79, 83, 77], cor: '--cor-aviso', degraus: true },
  { nome: 'Limites de 2σ', inferior: [35, 38, 32, 37, 39, 36, 40], superior: [75, 72, 78, 73, 71, 74, 70], cor: '--cor-aviso', degraus: true }
]
const PARETO = [
  { nome: 'Valor', valores: [500000, 300000, 120000, 80000] },
  { nome: 'Acumulado', valores: [50, 80, 92, 100], tipo: 'linha', eixo: 1, cor: '--cor-perigo' }
]
</script>
