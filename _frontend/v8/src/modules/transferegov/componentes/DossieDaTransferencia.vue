<template>
  <article
    class="flex flex-col gap-6"
    data-tgv-dossie
  >
    <dl
      v-if="dossie.situacao || dossie.prazo"
      class="m-0 flex flex-wrap gap-x-6 gap-y-2"
    >
      <div
        v-if="dossie.situacao"
        class="flex flex-wrap items-center gap-2"
        data-tgv-situacao
      >
        <dt class="text-sm text-texto-suave">
          Situação (calculada):
        </dt>
        <dd class="m-0">
          <Etiqueta :tom="dossie.situacao.tom">
            {{ dossie.situacao.rotulo }}
          </Etiqueta>
        </dd>
      </div>
      <div
        v-if="dossie.prazo"
        class="flex flex-wrap items-center gap-2"
        data-tgv-prazo
      >
        <dt class="text-sm text-texto-suave">
          Prazo (calculado):
        </dt>
        <dd class="m-0">
          <Etiqueta :tom="dossie.prazo.tom">
            {{ dossie.prazo.rotulo }}
          </Etiqueta>
        </dd>
      </div>
    </dl>

    <p
      v-if="dossie.ausente_desde"
      class="v8-alerta v8-alerta-aviso"
      data-tgv-ausente
    >
      Ausente da fonte desde {{ formatarData(dossie.ausente_desde) }}.
    </p>

    <section :aria-labelledby="`${prefixo}-dados`">
      <component
        :is="nivel"
        :id="`${prefixo}-dados`"
        class="mb-2 font-titulo text-base font-semibold"
      >
        Dados da transferência
      </component>
      <dl class="v8-lista-dados">
        <template
          v-for="campo in dossie.campos || []"
          :key="campo.chave"
        >
          <dt>{{ campo.rotulo }}</dt>
          <dd :data-tgv-campo="campo.chave">
            {{ formatarCampo(campo) || '—' }}
            <Etiqueta
              v-if="campo.calculado"
              class="ml-1"
            >
              calculado
            </Etiqueta>
          </dd>
        </template>
      </dl>
    </section>

    <section
      v-if="textos.length"
      :aria-labelledby="`${prefixo}-textos`"
      data-tgv-textos
    >
      <component
        :is="nivel"
        :id="`${prefixo}-textos`"
        class="mb-2 font-titulo text-base font-semibold"
      >
        Justificativa
      </component>
      <dl class="m-0 flex flex-col gap-3">
        <div
          v-for="texto in textos"
          :key="texto.tipo"
        >
          <dt class="font-semibold">
            {{ texto.rotulo }}
          </dt>
          <dd
            class="m-0 whitespace-pre-line"
            data-tgv-texto
          >
            {{ texto.texto }}
          </dd>
        </div>
      </dl>
    </section>

    <section
      v-if="analises.length"
      :aria-labelledby="`${prefixo}-analises`"
      data-tgv-analises
    >
      <component
        :is="nivel"
        :id="`${prefixo}-analises`"
        class="mb-2 font-titulo text-base font-semibold"
      >
        Análises e pareceres
      </component>
      <Sanfona
        :itens="analises"
        multipla
        :nivel="nivel === 'h2' ? 'h3' : 'h4'"
      >
        <template
          v-for="analise in analises"
          :key="analise.valor"
          #[analise.valor]
        >
          <p class="m-0 whitespace-pre-line">
            {{ analise.parecer || 'Sem parecer.' }}
          </p>
        </template>
      </Sanfona>
    </section>

    <section
      v-if="execucao"
      :aria-labelledby="`${prefixo}-execucao`"
      data-tgv-execucao
    >
      <component
        :is="nivel"
        :id="`${prefixo}-execucao`"
        class="mb-2 font-titulo text-base font-semibold"
      >
        Execução financeira
      </component>
      <dl class="v8-lista-dados">
        <template
          v-for="valor in execucao.valores"
          :key="valor.chave"
        >
          <dt>{{ valor.rotulo }}</dt>
          <dd :data-tgv-execucao-valor="valor.chave">
            {{ formatarMoeda(valor.valor) }}
          </dd>
        </template>
        <template v-if="execucao.percentual_desembolsado">
          <dt>Desembolsado do repasse</dt>
          <dd data-tgv-execucao-percentual>
            {{ formatarPercentual(execucao.percentual_desembolsado) }}
            <Etiqueta class="ml-1">
              calculado
            </Etiqueta>
          </dd>
        </template>
      </dl>
      <Tabela
        v-if="lancamentos.length"
        class="mt-4"
        rotulo="Lançamentos financeiros"
        :selecionavel="false"
        :colunas="COLUNAS_DOS_LANCAMENTOS"
        :linhas="lancamentos"
      >
        <template #celula-data="{ valor }">
          {{ formatarData(valor) || '—' }}
        </template>
        <template #celula-valor="{ valor }">
          {{ valor ? formatarMoeda(valor) : '—' }}
        </template>
      </Tabela>
    </section>

    <section
      v-if="emendas.length"
      :aria-labelledby="`${prefixo}-emendas`"
      data-tgv-emendas
    >
      <component
        :is="nivel"
        :id="`${prefixo}-emendas`"
        class="mb-2 font-titulo text-base font-semibold"
      >
        Emendas
      </component>
      <Tabela
        rotulo="Emendas"
        :selecionavel="false"
        :colunas="COLUNAS_DAS_EMENDAS"
        :linhas="emendas"
      >
        <template #celula-impositiva="{ valor }">
          {{ valor === true ? 'sim' : valor === false ? 'não' : '—' }}
        </template>
        <template #celula-valor="{ valor }">
          {{ valor ? formatarMoeda(valor) : '—' }}
        </template>
      </Tabela>
    </section>

    <section
      v-if="metas.length"
      :aria-labelledby="`${prefixo}-metas`"
      data-tgv-metas
    >
      <component
        :is="nivel"
        :id="`${prefixo}-metas`"
        class="mb-2 font-titulo text-base font-semibold"
      >
        Metas e etapas
      </component>
      <Tabela
        rotulo="Metas e etapas"
        :selecionavel="false"
        :colunas="COLUNAS_DAS_METAS"
        :linhas="metas"
      >
        <template #celula-numero="{ linha }">
          <span :class="linha.etapa ? 'pl-4' : 'font-semibold'">{{ linha.numero }}</span>
        </template>
        <template #celula-periodo="{ linha }">
          {{ periodo(linha) || '—' }}
        </template>
        <template #celula-valor="{ valor }">
          {{ valor ? formatarMoeda(valor) : '—' }}
        </template>
      </Tabela>
    </section>

    <section :aria-labelledby="`${prefixo}-linha`">
      <component
        :is="nivel"
        :id="`${prefixo}-linha`"
        class="mb-2 font-titulo text-base font-semibold"
      >
        Linha do tempo
      </component>
      <LinhaDoTempo
        v-if="dossie.linha"
        rotulo="Linha do tempo da transferência"
        :linhas="linhasDoGantt"
        :hoje="hoje"
        :tipos-de-marco="TIPOS_DE_MARCO"
        :agrupar="false"
        :com-zoom="false"
      />
      <ol
        v-if="eventos.length"
        class="mt-4 flex list-none flex-col gap-2 p-0"
        data-tgv-eventos
      >
        <li
          v-for="(evento, posicao) in eventos"
          :key="`${evento.tipo}-${posicao}`"
          class="flex flex-wrap items-center gap-2"
        >
          <span class="font-semibold">{{ evento.rotulo }}:</span>
          <span class="text-sm">{{ periodo(evento) }}</span>
          <Etiqueta :tom="evento.origem === 'estimada' ? 'info' : 'neutra'">
            {{ ORIGENS[evento.origem] || evento.origem }}
          </Etiqueta>
          <Etiqueta
            v-if="evento.inconsistente"
            tom="aviso"
            data-tgv-inconsistente
          >
            vigência inconsistente
          </Etiqueta>
        </li>
      </ol>
    </section>

    <section :aria-labelledby="`${prefixo}-historico`">
      <component
        :is="nivel"
        :id="`${prefixo}-historico`"
        class="mb-2 font-titulo text-base font-semibold"
      >
        Histórico de mudanças
      </component>
      <Tabela
        rotulo="Histórico de mudanças"
        rotulo-vazio="Nenhuma mudança registrada."
        :selecionavel="false"
        :colunas="COLUNAS_DO_HISTORICO"
        :linhas="mudancas"
      >
        <template #celula-antes="{ valor }">
          {{ textoDe(valor) }}
        </template>
        <template #celula-depois="{ valor }">
          {{ textoDe(valor) }}
        </template>
        <template #celula-em="{ valor }">
          {{ formatarDataHora(valor) }}
        </template>
      </Tabela>
    </section>

    <FonteDosDados :fonte="dossie.fonte" />
  </article>
</template>

<script setup>
// Dossiê de uma transferência (TGV-TEL-040 a 042): situação e prazo como chegam do servidor,
// ausência da fonte, campos com rótulo, justificativa, análises, emendas, metas e etapas, a linha
// do tempo do registro com o
// cronograma abaixo, os eventos e o histórico.
// Usado no painel lateral do explorador e na página própria do dossiê (TGV-TEL-043). Não pede
// nada ao servidor: recebe a resposta do JSON do dossiê.

// 1. Imports
import { computed, useId } from 'vue'
import Etiqueta from '~@/componentes/Etiqueta.vue'
import LinhaDoTempo from '~@/componentes/LinhaDoTempo.vue'
import Sanfona from '~@/componentes/Sanfona.vue'
import Tabela from '~@/componentes/Tabela.vue'
import FonteDosDados from '~@/modules/transferegov/componentes/FonteDosDados.vue'
import {
  TIPOS_DE_MARCO,
  formatarCampo,
  formatarData,
  formatarDataHora,
  formatarMoeda,
  formatarPercentual,
  hojeEmBrasilia,
  paraLinhaDoTempo
} from '~@/modules/transferegov/formatos'

// 2. Composables
// 3. Props & Emits
const props = defineProps({
  // A resposta do JSON do dossiê.
  dossie: {
    type: Object,
    required: true
  },
  // Nível dos títulos das seções: h2 na página própria, h3 no painel lateral.
  nivel: {
    type: String,
    default: 'h2'
  }
})

// 4. State & Refs
const prefixo = `tgv-dossie-${useId()}`
const ORIGENS = { fonte: 'fonte', estimada: 'estimada' }
const COLUNAS_DO_HISTORICO = [
  { chave: 'rotulo', rotulo: 'Campo' },
  { chave: 'antes', rotulo: 'Antes' },
  { chave: 'depois', rotulo: 'Depois' },
  { chave: 'em', rotulo: 'Em' }
]
const COLUNAS_DOS_LANCAMENTOS = [
  { chave: 'data', rotulo: 'Data' },
  { chave: 'tipo', rotulo: 'Tipo' },
  { chave: 'numero', rotulo: 'Número' },
  { chave: 'situacao', rotulo: 'Situação' },
  { chave: 'valor', rotulo: 'Valor' }
]
const COLUNAS_DAS_EMENDAS = [
  { chave: 'numero', rotulo: 'Número' },
  { chave: 'ano', rotulo: 'Ano' },
  { chave: 'parlamentar', rotulo: 'Parlamentar' },
  { chave: 'tipo', rotulo: 'Tipo' },
  { chave: 'impositiva', rotulo: 'Impositiva' },
  { chave: 'valor', rotulo: 'Valor' },
  { chave: 'apoiadores', rotulo: 'Apoiadores' }
]
const COLUNAS_DAS_METAS = [
  { chave: 'numero', rotulo: 'Número' },
  { chave: 'descricao', rotulo: 'Descrição' },
  { chave: 'periodo', rotulo: 'Período' },
  { chave: 'valor', rotulo: 'Valor' }
]

// 5. Computed Properties
const eventos = computed(() => props.dossie.eventos || [])
const mudancas = computed(() =>
  (props.dossie.mudancas || []).map((mudanca, posicao) => ({ id: posicao, ...mudanca, rotulo: mudanca.rotulo || mudanca.campo }))
)
// Textos da justificativa e análises, da mais recente para a mais antiga, cada parecer
// recolhido sob um título com a data, o tipo e o resultado
// (docs/specs/transferegov/justificativas.md, TGV-JUS-040).
const textos = computed(() => props.dossie.textos || [])
const analises = computed(() =>
  (props.dossie.analises || []).map((analise, posicao) => ({
    ...analise,
    valor: `analise-${posicao}`,
    titulo: [formatarData(analise.data) || 'sem data', analise.tipo, analise.resultado].filter(Boolean).join(' — ')
  }))
)
// Execução financeira: valores, percentual calculado e lançamentos, do mais recente
// (docs/specs/transferegov/execucao-financeira.md, TGV-FIN-040).
const execucao = computed(() => props.dossie.execucao || null)
const lancamentos = computed(() =>
  (execucao.value?.lancamentos || []).map((lancamento, posicao) => ({
    ...lancamento,
    id: `lancamento-${posicao}`,
    numero: lancamento.numero || '—',
    situacao: lancamento.situacao || '—'
  }))
)
// Emendas, da maior para a menor (docs/specs/transferegov/emendas.md, TGV-EME-041).
const emendas = computed(() =>
  (props.dossie.emendas || []).map((emenda, posicao) => ({
    ...emenda,
    id: `emenda-${posicao}`,
    numero: emenda.numero || '—',
    ano: emenda.ano || '—',
    parlamentar: emenda.parlamentar || '—',
    tipo: emenda.tipo || '—',
    apoiadores: emenda.apoiadores || '—'
  }))
)
// Metas e, abaixo de cada uma, as etapas dela (docs/specs/transferegov/metas.md, TGV-MET-040).
const metas = computed(() =>
  (props.dossie.metas || []).flatMap((meta, posicao) => [
    { ...meta, id: `meta-${posicao}`, numero: `Meta ${meta.numero}`.trim() },
    ...(meta.etapas || []).map((etapa, indice) => ({
      ...etapa,
      id: `etapa-${posicao}-${indice}`,
      numero: `Etapa ${etapa.numero}`.trim(),
      etapa: true
    }))
  ])
)
// A linha da transferência e, abaixo, as do cronograma, recuadas por nível (TGV-MET-041).
const linhasDoGantt = computed(() => [
  paraLinhaDoTempo(props.dossie.linha),
  ...(props.dossie.cronograma || []).map(paraLinhaDoTempo)
])
// O dia da linha de hoje: o da resposta, se ela trouxer; senão, hoje em Brasília.
const hoje = computed(() => props.dossie.hoje || props.dossie.linha?.hoje || hojeEmBrasilia())

// 6. Watchers
// 7. Events & Lifecycle Hooks
// 8. Functions
function periodo(evento) {
  const inicio = formatarData(evento.inicio)
  const fim = formatarData(evento.fim)
  if (inicio && fim && inicio !== fim) {
    return `${inicio} a ${fim}`
  }
  return inicio || fim
}

function textoDe(valor) {
  return valor === null || valor === undefined || valor === '' ? '—' : String(valor)
}
</script>
