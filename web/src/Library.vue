<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Plus, UploadCloud, LoaderCircle, MessagesSquare, RefreshCw, Search } from 'lucide-vue-next'
import { api, render, retrievalLabel, type Chunk, type Row } from './api'
import { t, type MessageKey } from './i18n'

const props = defineProps<{ bases: Row[]; defaultId: string; upload: boolean }>()
const emit = defineEmits<{
  (e: 'refresh'): void
  (e: 'notice', value: string): void
  (e: 'error', value: unknown): void
  (e: 'ask'): void
}>()

const base = defineModel<string>({ required: true })
const name = ref('')
const builtin = computed(() => base.value.startsWith('builtin_'))
const adding = ref(props.upload && (builtin.value || base.value === props.defaultId))
const catalog = ref<{source:string;file:string}[]>([])
const selected = ref('')
const chunks = ref<Chunk[]>([])
const results = ref<Chunk[] | null>(null)
const query = ref('')
const file = ref<File>()
const size = ref(400)
const overlap = ref(50)
const sample = ref<any>(null)
type Stage = '' | 'create' | 'preview' | 'index' | 'search' | 'sync'
const working = ref<Stage>('')

const STAGE_LABELS: Record<Exclude<Stage, ''>, MessageKey> = {
  create: 'library.workingCreate',
  preview: 'library.workingPreview',
  index: 'library.workingIndex',
  search: 'library.search',
  sync: 'library.syncing',
}

const files = computed(() => new Set(chunks.value.map(chunk => chunk.source)).size)
const workingLabel = computed(() => working.value ? t(STAGE_LABELS[working.value]) : '')

async function run(stage: Exclude<Stage, ''>, fn: () => Promise<void>) {
  if (working.value) return
  working.value = stage
  try {
    await fn()
  } catch (error) {
    emit('error', error)
  } finally {
    working.value = ''
  }
}

async function load() {
  const id = base.value
  if (!id) return
  if (builtin.value) {
    const list = await api('courses/' + id)
    if (id !== base.value) return
    catalog.value = list
    selected.value = list[0]?.file || ''
  }
  await readFile()
}

async function readFile() {
  const id = base.value, file = selected.value
  results.value = null
  chunks.value = []
  const data = await api('chunks/' + id + (file ? '?source=' + encodeURIComponent(file) : ''))
  if (id === base.value && file === selected.value) chunks.value = data
}

watch(base, () => {
  selected.value = ''
  catalog.value = []
  chunks.value = []
  results.value = null
  file.value = undefined
  load().catch(error => emit('error', error))
}, { immediate: true })

watch([file, size, overlap], () => { sample.value = null })

function create() {
  run('create', async () => {
    base.value = await api('base', { name: name.value })
    emit('refresh')
    adding.value = false
    name.value = ''
  })
}

function uploadFile() {
  if (!file.value) return
  const preview = !sample.value
  const data = new FormData()
  data.append('file', file.value)
  data.append('size', String(size.value))
  data.append('overlap', String(overlap.value))
  data.append('preview', String(preview))
  run(preview ? 'preview' : 'index', async () => {
    const result = await api('upload/' + base.value, data)
    if (preview) {
      sample.value = result
    } else {
      file.value = undefined
      results.value = null
      emit('notice', t('library.imported', { count: result.count }))
      emit('refresh')
      await load()
    }
  })
}

function syncVectors() {
  run('sync', async () => {
    const summary = await api('courses/sync-vectors', {})
    emit('notice', t('library.synced', summary))
    emit('refresh')
    await load()
  })
}

function test() {
  run('search', async () => {
    const id = base.value
    const matches = await api('search', { base: id, question: query.value })
    if (id === base.value) results.value = matches
  })
}
</script>

<template>
  <div class="line wrap">
    <h2>{{ t('library.title') }}</h2>
    <button class="primary ml-auto" @click="adding = !adding"><Plus />{{ t('library.new') }}</button>
  </div>
  <div class="course-shelf">
    <button v-for="row in bases.filter(b => b.id.startsWith('builtin_'))" :key="row.id"
      :disabled="!!working" :class="{active:base === row.id}" @click="base = row.id">
      {{ row.name }} <strong>{{ row.count }}</strong>
    </button>
  </div>
  <form v-if="adding" class="panel line mb-4" @submit.prevent="create">
    <input v-model="name" required :placeholder="t('library.namePlaceholder')" maxlength="50">
    <button class="primary" :disabled="!!working">{{ t('library.create') }}</button>
  </form>
  <div class="split">
    <div class="panel fields">
      <label>
        {{ t('library.current') }}
        <select v-model="base" :disabled="!!working">
          <option v-for="item in bases" :key="item.id" :value="item.id">{{ item.name }}</option>
        </select>
      </label>
      <label v-if="builtin">
        {{ t('library.browse', { count: catalog.length }) }}
        <select v-model="selected" :size="base === 'builtin_plans' ? 7 : 1" @change="readFile().catch(error => emit('error', error))">
          <option v-for="entry in catalog" :key="entry.file" :value="entry.file">{{ entry.source }}</option>
        </select>
        <small>{{ t('library.scope') }}</small>
      </label>
      <small v-else>{{ t('library.filesChunks', { files, chunks: chunks.length }) }}</small>
      <template v-if="base === defaultId || builtin">
        <p>{{ t('library.readonly') }}</p>
        <template v-if="builtin">
          <small>{{ t('library.vectorNote') }}</small>
          <button class="chip" :disabled="!!working" @click="syncVectors">
            <RefreshCw />{{ t('library.sync') }}
          </button>
        </template>
      </template>
      <template v-else>
        <label class="drop" @dragover.prevent @drop.prevent="!working && (file = $event.dataTransfer?.files?.[0])">
          <UploadCloud />{{ file?.name || t('library.drop') }}<small>{{ t('library.formats') }}</small>
          <input hidden type="file" accept=".pdf,.docx,.txt,.md,.jpg,.jpeg,.png" :disabled="!!working" @change="file = ($event.target as HTMLInputElement).files?.[0]">
        </label>
        <div class="line wrap">
          <label>{{ t('library.sliceLength') }}<input type="number" v-model.number="size" :disabled="!!working"></label>
          <label>{{ t('library.overlapLength') }}<input type="number" v-model.number="overlap" :disabled="!!working"></label>
        </div>
        <template v-if="sample">
          <small>{{ t('library.previewInfo', { count: sample.count }) }}</small>
          <p>{{ sample.sample.slice(0, 180) }}</p>
        </template>
        <button class="primary" :disabled="!file || !!working" @click="uploadFile">
          {{ sample ? t('library.confirmIndex') : t('library.previewIndex') }}
        </button>
        <small>{{ t('library.uploadNote') }}</small>
      </template>
      <span v-if="working" class="line"><LoaderCircle class="spin" />{{ workingLabel }}</span>
      <button class="chip" :disabled="!chunks.length" @click="emit('ask')">
        <MessagesSquare />{{ t('library.askHere') }}
      </button>
    </div>
    <div class="panel">
      <form class="line wrap" @submit.prevent="test">
        <input v-model="query" :placeholder="t('library.searchPlaceholder')" required>
        <button class="chip" :disabled="!!working || !chunks.length"><Search />{{ t('library.search') }}</button>
      </form>
      <button v-if="results" class="mt-4" @click="results = null">{{ t('library.showAll') }}</button>
      <p v-if="!(results ?? chunks).length">{{ results ? t('library.noMatch') : t('library.noMaterials') }}</p>
      <article v-if="builtin && !results && chunks.length" class="prose mt-4">
        <a v-if="chunks[0].url" :href="chunks[0].url" target="_blank" rel="noopener noreferrer" class="chip">{{ t('library.original') }} ↗</a>
        <div v-html="render(chunks.map(c => c.text).join(''))"></div>
      </article>
      <div class="snippet" v-for="chunk in (results ?? (builtin ? [] : chunks))" :key="chunk.source + chunk.start_index + (chunk.page ?? '')">
        <h3>{{ chunk.source }}</h3>
        <small v-if="chunk.retrieval">{{ retrievalLabel(chunk) }}</small>
        <a v-if="builtin && chunk.url" :href="chunk.url" target="_blank" rel="noopener noreferrer" class="chip">{{ t('library.original') }} ↗</a>
        <small v-if="!builtin">
          {{ t('library.pageMeta', { page: chunk.page, index: chunk.start_index }) }}
          {{ chunk.score ? ' · ' + chunk.score.toFixed(3) : '' }}
        </small>
        <p>{{ chunk.text }}</p>
      </div>
    </div>
  </div>
</template>
