<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { AlertTriangle, Download, FileJson, LoaderCircle, RotateCcw, Trash2, Upload } from 'lucide-vue-next'
import { api, downloadJson, type Row } from '../api'
import { t } from '../i18n'
import { applyPreferences, exportPreferences, resetAllPreferences, type Preferences } from '../prefs'
import { chatSettings } from '../settings'

const props = defineProps<{ items: Row[] }>()
const emit = defineEmits<{
  (e: 'notice', value: string): void
  (e: 'error', value: unknown): void
  (e: 'cleared', payload: { kind: 'chat' | 'doc'; deleted: number }): void
  (e: 'changed'): void
}>()

type ConfirmKind = '' | 'chat' | 'doc' | 'import' | 'reset'
type ImportInfo = {
  config: {
    app: string
    version: number
    preferences: Preferences
    chat: { provider: string; baseUrl: string; model: string }
  }
  sameEndpoint: boolean
  keyWillBeCleared: boolean
}

const confirmKind = ref<ConfirmKind>('')
const pendingImport = ref<ImportInfo['config'] | null>(null)
const importInfo = ref<ImportInfo | null>(null)
const fileInput = ref<HTMLInputElement>()
const working = ref(false)
const feedback = ref<{ state: 'idle' | 'ok' | 'error'; text: string }>({ state: 'idle', text: '' })

const chatCount = computed(() => props.items.filter(row => row.kind === 'chat').length)
const docCount = computed(() => props.items.filter(row => row.kind === 'doc').length)

function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : String(error)
}

function ok(text: string) {
  feedback.value = { state: 'ok', text }
  emit('notice', text)
}

function fail(text: string) {
  feedback.value = { state: 'error', text }
  emit('error', text)
}

function providerLabel(id: string): string {
  switch (id) {
    case 'siliconflow': return t('settings.provider.siliconflow')
    case 'deepseek': return t('settings.provider.deepseek')
    case 'openai': return t('settings.provider.openai')
    case 'ollama': return t('settings.provider.ollama')
    default: return t('settings.provider.custom')
  }
}

function askClear(kind: 'chat' | 'doc') {
  if (working.value) return
  pendingImport.value = null
  importInfo.value = null
  confirmKind.value = kind
}

function askReset() {
  if (working.value) return
  pendingImport.value = null
  importInfo.value = null
  confirmKind.value = 'reset'
}

function cancelConfirm() {
  if (working.value) return
  confirmKind.value = ''
  pendingImport.value = null
  importInfo.value = null
}

async function clearRecords() {
  const kind = confirmKind.value
  if (kind !== 'chat' && kind !== 'doc') return
  working.value = true
  try {
    const result = await api('data/clear/' + kind, {})
    const deleted = typeof result.deleted === 'number' ? result.deleted : 0
    confirmKind.value = ''
    emit('cleared', { kind, deleted })
    ok(kind === 'chat'
      ? t('settings.data.clearedChats', { count: deleted })
      : t('settings.data.clearedDocs', { count: deleted }))
  } catch (error) {
    fail(errorMessage(error))
  } finally {
    working.value = false
  }
}

async function exportConfig() {
  if (working.value) return
  working.value = true
  try {
    const data = await api('settings/export', { preferences: exportPreferences() })
    downloadJson('zhike-ai-config-v1.json', data)
    ok(t('settings.data.exportDone'))
  } catch (error) {
    fail(errorMessage(error))
  } finally {
    working.value = false
  }
}

function chooseFile() {
  if (working.value) return
  fileInput.value?.click()
}

async function onFileChange(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  let parsed: unknown
  try {
    parsed = JSON.parse(await file.text())
  } catch {
    fail(t('settings.data.fileReadFailed'))
    return
  }
  working.value = true
  try {
    const info = await api('settings/config/validate', { config: parsed }) as ImportInfo
    pendingImport.value = info.config
    importInfo.value = info
    confirmKind.value = 'import'
  } catch (error) {
    fail(t('settings.data.importInvalid', { reason: errorMessage(error) }))
  } finally {
    working.value = false
  }
}

async function confirmImport() {
  if (!pendingImport.value) return
  working.value = true
  const config = pendingImport.value
  try {
    const data = await api('settings/config/import', { config })
    Object.assign(chatSettings, data)
    applyPreferences(config.preferences)
    confirmKind.value = ''
    pendingImport.value = null
    importInfo.value = null
    ok(t('settings.data.importSuccess'))
    emit('changed')
  } catch (error) {
    confirmKind.value = ''
    pendingImport.value = null
    importInfo.value = null
    fail(t('settings.data.importFailed', { reason: errorMessage(error) }))
  } finally {
    working.value = false
  }
}

async function confirmReset() {
  working.value = true
  try {
    const data = await api('settings/reset', {})
    Object.assign(chatSettings, data)
    resetAllPreferences()
    confirmKind.value = ''
    ok(t('settings.data.resetSuccess'))
    emit('changed')
  } catch (error) {
    confirmKind.value = ''
    fail(t('settings.data.resetFailed', { reason: errorMessage(error) }))
  } finally {
    working.value = false
  }
}

function confirmAction() {
  if (confirmKind.value === 'chat' || confirmKind.value === 'doc') clearRecords()
  else if (confirmKind.value === 'import') confirmImport()
  else if (confirmKind.value === 'reset') confirmReset()
}

function onKeydown(event: KeyboardEvent) {
  if (event.key === 'Escape' && confirmKind.value) {
    event.preventDefault()
    event.stopPropagation()
    cancelConfirm()
  }
}

onMounted(() => window.addEventListener('keydown', onKeydown, true))
onBeforeUnmount(() => window.removeEventListener('keydown', onKeydown, true))
</script>

<template>
  <section class="settings-section">
    <h2>{{ t('settings.data.title') }}</h2>

    <div class="data-grid">
      <div class="panel data-card">
        <div>
          <h3>{{ t('settings.data.chats') }}</h3>
          <strong class="count">{{ t('settings.data.count', { count: chatCount }) }}</strong>
          <p>{{ t('settings.data.clearChatsScope', { count: chatCount }) }}</p>
        </div>
        <button class="chip danger" :disabled="working || !chatCount" @click="askClear('chat')">
          <Trash2 />{{ t('settings.data.clearChats') }}
        </button>
      </div>
      <div class="panel data-card">
        <div>
          <h3>{{ t('settings.data.docs') }}</h3>
          <strong class="count">{{ t('settings.data.count', { count: docCount }) }}</strong>
          <p>{{ t('settings.data.clearDocsScope', { count: docCount }) }}</p>
        </div>
        <button class="chip danger" :disabled="working || !docCount" @click="askClear('doc')">
          <Trash2 />{{ t('settings.data.clearDocs') }}
        </button>
      </div>
    </div>

    <div class="panel fields">
      <div class="data-action">
        <div>
          <h3>{{ t('settings.data.export') }}</h3>
          <p>{{ t('settings.data.exportDesc') }}</p>
        </div>
        <button class="chip" :disabled="working" @click="exportConfig"><Download />{{ t('settings.data.export') }}</button>
      </div>
      <div class="data-action">
        <div>
          <h3>{{ t('settings.data.import') }}</h3>
          <p>{{ t('settings.data.importDesc') }}</p>
        </div>
        <button class="chip" :disabled="working" @click="chooseFile"><Upload />{{ t('settings.data.chooseFile') }}</button>
        <input ref="fileInput" hidden type="file" accept="application/json,.json" @change="onFileChange">
      </div>
      <div class="data-action">
        <div>
          <h3>{{ t('settings.data.reset') }}</h3>
          <p>{{ t('settings.data.resetDesc') }}</p>
        </div>
        <button class="chip danger" :disabled="working" @click="askReset"><RotateCcw />{{ t('settings.data.reset') }}</button>
      </div>
      <p v-if="feedback.text" class="status-line" :class="feedback.state" role="status">{{ feedback.text }}</p>
      <p v-if="working" class="line"><LoaderCircle class="spin" />{{ t('common.loading') }}</p>
    </div>

    <div v-if="confirmKind" class="modal" @click.self="cancelConfirm">
      <div class="panel confirm-panel" role="dialog" aria-modal="true">
        <template v-if="confirmKind === 'chat' || confirmKind === 'doc'">
          <h3><AlertTriangle class="danger-icon" />{{
            confirmKind === 'chat'
              ? t('settings.data.clearChatsConfirmTitle')
              : t('settings.data.clearDocsConfirmTitle')
          }}</h3>
          <p>{{
            confirmKind === 'chat'
              ? t('settings.data.clearChatsConfirmBody', { count: chatCount })
              : t('settings.data.clearDocsConfirmBody', { count: docCount })
          }}</p>
        </template>
        <template v-else-if="confirmKind === 'import' && pendingImport && importInfo">
          <h3><FileJson class="danger-icon" />{{ t('settings.data.importConfirmTitle') }}</h3>
          <strong>{{ t('settings.data.importScope') }}</strong>
          <ul class="scope-list">
            <li>{{ t('settings.data.importLanguage') }} · {{
              pendingImport.preferences.language === 'en' ? 'English' : t('settings.language.zh')
            }}</li>
            <li>{{ t('settings.data.importAppearance') }}</li>
            <li>
              {{ t('settings.data.importChat') }} · {{ providerLabel(pendingImport.chat.provider) }}
              <small>{{ pendingImport.chat.baseUrl }}</small>
              <small>{{ pendingImport.chat.model }}</small>
            </li>
          </ul>
          <p class="hint" :class="{ warning: importInfo.keyWillBeCleared }">
            {{ importInfo.keyWillBeCleared ? t('settings.data.importKeyClear') : t('settings.data.importKeyKeep') }}
          </p>
        </template>
        <template v-else-if="confirmKind === 'reset'">
          <h3><AlertTriangle class="danger-icon" />{{ t('settings.data.resetConfirmTitle') }}</h3>
          <p>{{ t('settings.data.resetConfirmBody') }}</p>
        </template>
        <div class="line justify-end wrap">
          <button type="button" :disabled="working" @click="cancelConfirm">{{ t('common.cancel') }}</button>
          <button type="button" class="primary danger" :disabled="working" @click="confirmAction">
            <LoaderCircle v-if="working" class="spin" />{{ t('common.confirm') }}
          </button>
        </div>
      </div>
    </div>
  </section>
</template>
