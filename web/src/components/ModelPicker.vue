<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { Bot, Check, ChevronDown, LoaderCircle, RefreshCw, Search, Settings2 } from 'lucide-vue-next'
import { api } from '../api'
import { t } from '../i18n'
import { chatSettings, saveModelSelection } from '../settings'

const emit = defineEmits<{
  (e: 'error', value: unknown): void
  (e: 'notice', value: string): void
  (e: 'manage'): void
}>()

const RECENT_KEY = 'zhike.recentModels.v1'
const catalogCache = new Map<string, string[]>()
const attempted = new Set<string>()

function readRecent(): Record<string, string[]> {
  try {
    const parsed = JSON.parse(localStorage.getItem(RECENT_KEY) || '{}')
    if (!parsed || typeof parsed !== 'object') return {}
    const result: Record<string, string[]> = {}
    for (const [address, list] of Object.entries(parsed)) {
      if (Array.isArray(list)) {
        result[address] = list.filter(item => typeof item === 'string' && item.trim()).slice(0, 8)
      }
    }
    return result
  } catch {
    return {}
  }
}

const root = ref<HTMLElement>()
const panelStyle = ref<Record<string, string>>({})
function fitPanel() {
  if (!open.value || !root.value) return
  const rect = root.value.getBoundingClientRect()
  const top = root.value.closest('.scroll')?.getBoundingClientRect().top ?? 0
  const available = rect.top - top - 20
  const width = Math.min(300, innerWidth - 32)
  panelStyle.value = available >= 220
    ? { maxHeight: available + 'px', right: Math.min(0, rect.right - width - 12) + 'px' }
    : { position: 'fixed', right: '12px', bottom: '12px', maxHeight: (innerHeight - top - 24) + 'px' }
}
const searchInput = ref<HTMLInputElement>()
const open = ref(false)
const query = ref('')
const models = ref<string[]>([])
const loading = ref(false)
const loadError = ref('')
const selecting = ref<string | null>(null)
const recentMap = ref<Record<string, string[]>>(readRecent())

const address = computed(() => chatSettings.base_url || chatSettings.provider)
const recent = computed(() => recentMap.value[address.value] || [])

const mergedModels = computed(() => {
  const result: string[] = []
  const seen = new Set<string>()
  const add = (value: string | undefined) => {
    const model = (value || '').trim()
    if (model && !seen.has(model)) {
      seen.add(model)
      result.push(model)
    }
  }
  add(chatSettings.model)
  for (const model of recent.value) add(model)
  for (const model of models.value) add(model)
  return result
})

const filteredModels = computed(() => {
  const keyword = query.value.trim().toLowerCase()
  if (!keyword) return mergedModels.value
  return mergedModels.value.filter(model => model.toLowerCase().includes(keyword))
})

const recentVisible = computed(() => {
  const keyword = query.value.trim().toLowerCase()
  const list = filteredModels.value
  return list.filter(model => recent.value.includes(model))
})

const otherVisible = computed(() => {
  const recentSet = new Set(recentVisible.value)
  return filteredModels.value.filter(model => !recentSet.has(model))
})

function persistRecent() {
  try {
    localStorage.setItem(RECENT_KEY, JSON.stringify(recentMap.value))
  } catch {
    // 本地存储不可用时仅保留本次会话记录。
  }
}

function pushRecent(model: string) {
  const current = recentMap.value[address.value] || []
  const next = [model, ...current.filter(item => item !== model)].slice(0, 8)
  recentMap.value = { ...recentMap.value, [address.value]: next }
  persistRecent()
}

function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : String(error)
}

async function ensureModels() {
  const currentAddress = address.value
  if (catalogCache.has(currentAddress)) {
    models.value = catalogCache.get(currentAddress) || []
    loadError.value = ''
    return
  }
  if (attempted.has(currentAddress)) return
  attempted.add(currentAddress)
  loading.value = true
  loadError.value = ''
  try {
    const result = await api('settings/models', {
      provider: chatSettings.provider,
      base_url: chatSettings.base_url,
    })
    const list = Array.isArray(result.models) ? result.models.filter((item: unknown) => typeof item === 'string') : []
    models.value = list
    catalogCache.set(currentAddress, list)
  } catch (error) {
    loadError.value = errorMessage(error)
  } finally {
    loading.value = false
  }
}

function retryModels() {
  const currentAddress = address.value
  attempted.delete(currentAddress)
  catalogCache.delete(currentAddress)
  ensureModels()
}

function close() {
  open.value = false
  query.value = ''
}

function toggle() {
  if (open.value) {
    close()
    return
  }
  open.value = true
  fitPanel()
  loadRecentRefresh()
  ensureModels()
  nextTick(() => searchInput.value?.focus({ preventScroll: true }))
}

function loadRecentRefresh() {
  recentMap.value = readRecent()
}

async function choose(model: string) {
  if (selecting.value) return
  if (model === chatSettings.model) {
    close()
    return
  }
  selecting.value = model
  try {
    await saveModelSelection(model)
    pushRecent(model)
    close()
    emit('notice', t('picker.modelChanged', { model }))
  } catch (error) {
    emit('error', error)
  } finally {
    selecting.value = null
  }
}

function manage() {
  close()
  emit('manage')
}

function onPointerDown(event: PointerEvent) {
  if (!open.value) return
  const target = event.target as Node | null
  if (root.value && target && !root.value.contains(target)) close()
}

function onKeydown(event: KeyboardEvent) {
  if (event.key === 'Escape' && open.value) {
    event.preventDefault()
    event.stopPropagation()
    close()
  }
}

watch(() => chatSettings.key_configured, () => {
  attempted.delete(address.value)
  catalogCache.delete(address.value)
})

onMounted(() => {
  window.addEventListener('resize', fitPanel)
  root.value?.closest('.scroll')?.addEventListener('scroll', fitPanel)
  document.addEventListener('pointerdown', onPointerDown, true)
  window.addEventListener('keydown', onKeydown, true)
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', fitPanel)
  root.value?.closest('.scroll')?.removeEventListener('scroll', fitPanel)
  document.removeEventListener('pointerdown', onPointerDown, true)
  window.removeEventListener('keydown', onKeydown, true)
})
</script>

<template>
  <div ref="root" class="model-picker">
    <button
      type="button"
      class="model-trigger"
      :title="chatSettings.model || t('picker.configure')"
      :aria-expanded="open"
      aria-haspopup="listbox"
      @click.stop="toggle"
    >
      <Bot />
      <span>{{ chatSettings.model?.split('/').pop() || t('picker.empty') }}</span>
      <ChevronDown />
    </button>
    <div v-if="open" class="model-pop panel" :style="panelStyle" role="dialog" :aria-label="t('picker.current')" @click.stop>
      <div class="model-search">
        <Search />
        <input
          ref="searchInput"
          v-model="query"
          :placeholder="t('picker.search')"
          :aria-label="t('picker.search')"
          maxlength="120"
        >
      </div>
      <p v-if="chatSettings.requires_key && !chatSettings.key_configured" class="model-warning">
        {{ t('picker.noKey') }}
      </p>
      <p v-if="loading" class="model-hint"><LoaderCircle class="spin" />{{ t('picker.loading') }}</p>
      <div v-else-if="loadError" class="model-error-row">
        <p class="model-error">{{ t('picker.loadFailed') }}</p>
        <button type="button" class="chip" @click="retryModels"><RefreshCw />{{ t('common.retry') }}</button>
      </div>
      <div class="model-list" role="listbox">
        <template v-if="filteredModels.length">
          <template v-if="recentVisible.length">
            <div class="model-section">{{ t('picker.recent') }}</div>
            <button
              v-for="model in recentVisible"
              :key="'recent-' + model"
              type="button"
              class="model-item"
              :class="{ active: model === chatSettings.model }"
              role="option"
              :aria-selected="model === chatSettings.model"
              :title="model"
              :disabled="!!selecting"
              @click="choose(model)"
            >
              <span>{{ model }}</span>
              <LoaderCircle v-if="selecting === model" class="spin model-check" />
              <Check v-else-if="model === chatSettings.model" class="model-check" />
            </button>
          </template>
          <template v-if="otherVisible.length">
            <div v-if="recentVisible.length" class="model-section">{{ t('picker.all') }}</div>
            <button
              v-for="model in otherVisible"
              :key="'all-' + model"
              type="button"
              class="model-item"
              :class="{ active: model === chatSettings.model }"
              role="option"
              :aria-selected="model === chatSettings.model"
              :title="model"
              :disabled="!!selecting"
              @click="choose(model)"
            >
              <span>{{ model }}</span>
              <LoaderCircle v-if="selecting === model" class="spin model-check" />
              <Check v-else-if="model === chatSettings.model" class="model-check" />
            </button>
          </template>
        </template>
        <div v-else class="model-empty">
          <p>{{ query.trim() ? t('picker.noMatch') : t('picker.empty') }}</p>
          <button type="button" class="chip" @click="manage">{{ t('picker.configure') }}</button>
        </div>
      </div>
      <div class="model-footer">
        <button type="button" class="model-manage" @click="manage">
          <Settings2 />{{ t('picker.manage') }}
        </button>
      </div>
    </div>
  </div>
</template>
