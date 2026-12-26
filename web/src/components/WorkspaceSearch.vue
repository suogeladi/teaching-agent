<script setup lang="ts">
import { computed, ref, nextTick } from 'vue'
import { Search, MessageSquare, FileText, Folder, X } from 'lucide-vue-next'
import { t, locale } from '../i18n'
import type { Row, Space } from '../api'

const props = defineProps<{ rows: Row[]; spaces:Space[] }>()
const emit = defineEmits<{ open: [row: Row]; start:[id:string] }>()
const dialog = ref<HTMLDialogElement>()
const term = ref('')
const selected = ref(0)
const matches = computed(() => {
  const filter = term.value.trim().toLowerCase()
  const folders = props.spaces.filter(s=>s.name.toLowerCase().includes(filter))
  const ids = new Set(folders.map(s=>s.id))
  return [...folders.map(s=>({...s,kind:'space',updated:0})), ...props.rows.filter(row =>
    (row.kind === 'chat' || row.kind === 'doc') &&
    (ids.has(row.space || '') || row.name.toLowerCase().includes(filter)))]
})
function show() {
  term.value = ''
  selected.value = 0
  dialog.value?.showModal()
  dialog.value?.querySelector('input')?.focus()
}
function move(delta: number) {
  if (!matches.value.length) return
  selected.value = (selected.value + delta + matches.value.length) % matches.value.length
  nextTick(() => dialog.value?.querySelector('.current')?.scrollIntoView({block: 'nearest'}))
}
function choose(row?: Row) {
  if (!row) return
  dialog.value?.close()
  if (row.kind === 'space') emit('start',row.id)
  else emit('open', row)
}
defineExpose({ show })
</script>

<template>
  <dialog ref="dialog" class="finder" :aria-label="t('sidebar.find')" @click.self="dialog?.close()">
    <div>
      <div class="finder-input">
        <Search />
        <input v-model="term" autofocus :placeholder="t('sidebar.find')" @input="selected = 0"
          @keydown.down.prevent="move(1)" @keydown.up.prevent="move(-1)"
          @keydown.enter.prevent="!$event.isComposing && choose(matches[selected])">
        <button class="ghost" :aria-label="t('common.close')" @click="dialog?.close()"><X /></button>
      </div>
      <div class="finder-list">
        <p v-if="!matches.length">{{ t('sidebar.noResult') }}</p>
        <button v-for="(row,i) in matches" :key="row.id" :class="{ current: selected === i }" @click="choose(row)">
          <Folder v-if="row.kind === 'space'"/><MessageSquare v-else-if="row.kind === 'chat'" /><FileText v-else />
          <span class="truncate">{{ row.name }}</span>
          <small>{{ row.kind === 'space' ? t('sidebar.newChat') : new Date(row.updated).toLocaleDateString(locale) }}</small>
        </button>
      </div>
    </div>
  </dialog>
</template>
<style scoped>
.finder{margin:12vh auto 0;width:min(550px,92vw);border:1px solid var(--line);border-radius:16px;background:var(--paper);color:var(--ink);box-shadow:0 16px 65px #16243e20}
.finder::backdrop{background:#0a122b36;backdrop-filter:blur(3px)}
.finder-input,.finder-list button{display:flex;align-items:center;gap:12px;padding:10px 14px}
.finder-input{border-bottom:1px solid var(--line)}
.finder .finder-input input{background:transparent;border:none;padding:7px 0;box-shadow:none}
.finder-list{padding:8px;max-height:55dvh;overflow:auto}
.finder-list button{width:100%;justify-content:flex-start;border-radius:8px}
.finder-list button:is(:hover,.current){background:var(--bg)}
.finder-list small{margin-left:auto}
.finder-list p{text-align:center}
</style>
