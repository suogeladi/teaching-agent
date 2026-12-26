<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { LoaderCircle } from 'lucide-vue-next'
import { api, render } from './api'
import { t, type MessageKey } from './i18n'

const props = defineProps<{ tool: string; base: string; baseName: string }>()
const emit = defineEmits<{ (e: 'error', value: unknown): void }>()

const tab = ref<'mcp' | 'skills' | 'events'>('mcp')
const selected = ref('calculate_grade')
const meta = ref<any>({})
const events = ref<any[]>([])
const usual = ref(85)
const finalScore = ref(90)
const q = ref('')
const result = ref('')
const busy = ref(false)

const names: Record<string, MessageKey> = {
  calculate_grade: 'tools.tool.calculate_grade',
  search_knowledge: 'tools.tool.search_knowledge',
  ask_knowledge: 'tools.tool.ask_knowledge',
}

const tabs: { id: 'mcp' | 'skills' | 'events'; label: MessageKey }[] = [
  { id: 'mcp', label: 'tools.tab.mcp' },
  { id: 'skills', label: 'tools.tab.skills' },
  { id: 'events', label: 'tools.tab.events' },
]

const currentTools = computed(() => (meta.value.tools || []).filter((item: any) => item.name === selected.value))

async function run(fn: () => Promise<void>) {
  busy.value = true
  result.value = ''
  try {
    await fn()
  } catch (error) {
    emit('error', error)
  } finally {
    busy.value = false
  }
}

watch(() => props.tool, tool => {
  result.value = ''
  selected.value = tool || 'calculate_grade'
  tab.value = 'mcp'
  run(async () => { meta.value = await api('tools') })
}, { immediate: true })

watch(tab, value => {
  if (value === 'events') run(async () => { events.value = await api('events') })
})

function invoke() {
  run(async () => {
    const args = selected.value === 'calculate_grade'
      ? { usual: usual.value, final: finalScore.value }
      : { question: q.value }
    const data = await api('tool/' + selected.value, { base: props.base, ...args })
    if (data.total !== undefined) {
      result.value = t('tools.total', { total: data.total })
    } else {
      result.value = data.answer
        || (data.chunks || []).map((chunk: any) => chunk.source + '\n' + chunk.text).join('\n\n')
        || t('tools.noMatch')
    }
  })
}
</script>

<template>
  <h2>{{ t('tools.title') }}</h2>
  <div class="tabs mb-5">
    <button v-for="item in tabs" :key="item.id" :class="{ active: tab === item.id }" @click="tab = item.id">
      {{ t(item.label) }}
    </button>
  </div>
  <div v-if="tab === 'mcp'" class="panel fields">
    <label>
      {{ t('tools.select') }}
      <select v-model="selected" @change="result = ''">
        <option v-for="(label, key) in names" :key="key" :value="key">{{ t(label) }} · {{ key }}</option>
      </select>
    </label>
    <details v-for="item in currentTools" :key="item.name">
      <summary>{{ item.description }}</summary>
      <pre>{{ JSON.stringify(item.inputSchema, null, 2) }}</pre>
    </details>
    <div v-if="selected === 'calculate_grade'" class="line wrap">
      <label>{{ t('tools.usual') }}<input type="number" min="0" max="100" v-model.number="usual"></label>
      <label>{{ t('tools.final') }}<input type="number" min="0" max="100" v-model.number="finalScore"></label>
    </div>
    <label v-else>{{ t('tools.question', { base: baseName }) }}
      <input v-model="q" :placeholder="t('tools.questionPlaceholder')">
    </label>
    <button class="primary" :disabled="busy" @click="invoke">{{ t('tools.run') }}</button>
    <strong class="whitespace-pre-wrap" v-if="result">{{ result }}</strong>
  </div>
  <div v-else-if="tab === 'skills'" class="panel">
    <details class="snippet" v-for="skill in (meta.skills || {})" :key="skill.name">
      <summary>{{ skill.name }} · {{ skill.description }}</summary>
      <div class="prose" v-html="render(skill.body)"></div>
    </details>
  </div>
  <div v-else class="panel">
    <p v-if="!events.length">{{ t('tools.noRecords') }}</p>
    <div class="row" v-for="event in events" :key="event.task + event.started">
      <span>{{ event.task }}</span>
      <small class="ml-auto">{{ new Date(event.started).toLocaleString() }}</small>
      {{ event.ms }} ms · {{ event.ok ? t('tools.success') : t('tools.failed') }}
    </div>
  </div>
  <p class="line" v-if="busy"><LoaderCircle class="spin" />{{ t('tools.connecting') }}</p>
</template>
