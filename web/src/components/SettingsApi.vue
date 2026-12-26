<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { Check, Eye, EyeOff, LoaderCircle, Pencil, RefreshCw, Save, ServerCog, Wifi } from 'lucide-vue-next'
import { api } from '../api'
import { t } from '../i18n'
import { chatSettings, providerBaseUrl, refreshChatSettings } from '../settings'

const emit = defineEmits<{
  (e: 'notice', value: string): void
  (e: 'error', value: unknown): void
  (e: 'saved'): void
}>()

const PROVIDER_IDS = ['siliconflow', 'deepseek', 'openai', 'ollama', 'custom']

const loading = ref(true)
const loadingError = ref('')
const form = reactive({ provider: 'openai', base_url: '', model: '', api_key: '' })
const initial = reactive({ provider: 'openai', base_url: '', model: '' })
const keyEditing = ref(false)
const keyVisible = ref(false)
const revealedKey = ref('')
const revealing = ref(false)

const models = ref<string[]>([])
const modelsState = ref<'idle' | 'loading' | 'ok' | 'empty' | 'error'>('idle')
const modelsMessage = ref('')

const testState = ref<'idle' | 'loading' | 'ok' | 'error'>('idle')
const testMessage = ref('')

const saveState = ref<'idle' | 'loading' | 'ok' | 'error'>('idle')
const saveMessage = ref('')

function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : String(error)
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

function normalizeForCompare(value: string): string {
  return value.trim().replace(/\/+$/, '')
}

const addressChanged = computed(() => (
  form.provider !== initial.provider
  || normalizeForCompare(form.base_url) !== normalizeForCompare(initial.base_url)
))

const showConfiguredKey = computed(() => chatSettings.key_configured && !addressChanged.value)
const isKeylessOllama = computed(() => form.provider === 'ollama')

function resetProbeStatus() {
  models.value = []
  modelsState.value = 'idle'
  modelsMessage.value = ''
  testState.value = 'idle'
  testMessage.value = ''
  saveState.value = 'idle'
  saveMessage.value = ''
}

function resetActionResult() {
  testState.value = 'idle'
  testMessage.value = ''
  saveState.value = 'idle'
  saveMessage.value = ''
}

function syncFromStore() {
  form.provider = chatSettings.provider || 'openai'
  form.base_url = chatSettings.base_url || providerBaseUrl(form.provider)
  form.model = chatSettings.model || ''
  form.api_key = ''
  initial.provider = form.provider
  initial.base_url = form.base_url
  initial.model = form.model
  keyEditing.value = false
  keyVisible.value = false
  revealedKey.value = ''
  resetProbeStatus()
}

async function load() {
  loading.value = true
  loadingError.value = ''
  try {
    await refreshChatSettings()
    syncFromStore()
  } catch (error) {
    loadingError.value = t('settings.api.loadFailed', { reason: errorMessage(error) })
  } finally {
    loading.value = false
  }
}

function clearRevealed() {
  keyVisible.value = false
  revealedKey.value = ''
}

function onProviderChange() {
  if (form.provider === 'custom') {
    form.base_url = ''
  } else {
    form.base_url = providerBaseUrl(form.provider)
  }
  form.api_key = ''
  keyEditing.value = false
  clearRevealed()
  resetProbeStatus()
}

function onBaseUrlInput() {
  form.api_key = ''
  keyEditing.value = false
  clearRevealed()
  resetProbeStatus()
}

async function revealKey() {
  if (!showConfiguredKey.value || revealing.value) return
  revealing.value = true
  try {
    const result = await api('settings/api-key/reveal', {})
    if (!showConfiguredKey.value || keyEditing.value) return
    revealedKey.value = typeof result.api_key === 'string' ? result.api_key : ''
    keyVisible.value = !!revealedKey.value
    if (!revealedKey.value) emit('error', t('settings.api.keyRevealFailed'))
  } catch (error) {
    emit('error', t('settings.api.keyRevealFailed') + ' ' + errorMessage(error))
  } finally {
    revealing.value = false
  }
}

function hideKey() {
  clearRevealed()
}

function editKey() {
  clearRevealed()
  form.api_key = ''
  keyEditing.value = true
  saveState.value = 'idle'
  saveMessage.value = ''
}

function cancelEditKey() {
  form.api_key = ''
  keyEditing.value = false
  keyVisible.value = false
  resetActionResult()
}

async function fetchModels() {
  if (modelsState.value === 'loading') return
  if (!form.base_url.trim()) {
    modelsState.value = 'error'
    modelsMessage.value = t('settings.api.validationBaseUrl')
    return
  }
  modelsState.value = 'loading'
  modelsMessage.value = ''
  try {
    const payload: Record<string, string> = {
      provider: form.provider,
      base_url: form.base_url.trim(),
    }
    if (form.api_key.trim()) payload.api_key = form.api_key.trim()
    const result = await api('settings/models', payload)
    const list = Array.isArray(result.models)
      ? result.models.filter((item: unknown) => typeof item === 'string')
      : []
    models.value = list
    if (!list.length) {
      modelsState.value = 'empty'
      modelsMessage.value = t('settings.api.modelsEmpty')
    } else {
      modelsState.value = 'ok'
      modelsMessage.value = result.cached
        ? t('settings.api.modelsCached', { count: list.length })
        : t('settings.api.modelsLoaded', { count: list.length })
    }
  } catch (error) {
    models.value = []
    modelsState.value = 'error'
    modelsMessage.value = t('settings.api.modelsFailed', { reason: errorMessage(error) })
  }
}

async function testConnection() {
  if (testState.value === 'loading') return
  if (!form.model.trim()) {
    testState.value = 'error'
    testMessage.value = t('settings.api.validationModel')
    return
  }
  if (!form.base_url.trim()) {
    testState.value = 'error'
    testMessage.value = t('settings.api.validationBaseUrl')
    return
  }
  testState.value = 'loading'
  testMessage.value = ''
  try {
    const payload: Record<string, string> = {
      provider: form.provider,
      base_url: form.base_url.trim(),
      model: form.model.trim(),
    }
    if (form.api_key.trim()) payload.api_key = form.api_key.trim()
    await api('settings/test', payload)
    testState.value = 'ok'
    testMessage.value = t('settings.api.testOk')
  } catch (error) {
    testState.value = 'error'
    testMessage.value = t('settings.api.testFailed', { reason: errorMessage(error) })
  }
}

async function save() {
  if (saveState.value === 'loading') return
  if (!form.model.trim()) {
    saveState.value = 'error'
    saveMessage.value = t('settings.api.validationModel')
    return
  }
  if (!form.base_url.trim()) {
    saveState.value = 'error'
    saveMessage.value = t('settings.api.validationBaseUrl')
    return
  }
  saveState.value = 'loading'
  saveMessage.value = ''
  try {
    const payload: Record<string, string> = {
      provider: form.provider,
      base_url: form.base_url.trim(),
      model: form.model.trim(),
    }
    if (form.api_key.trim()) payload.api_key = form.api_key.trim()
    const data = await api('settings/save', payload)
    Object.assign(chatSettings, data)
    form.provider = chatSettings.provider
    form.base_url = chatSettings.base_url
    form.model = chatSettings.model
    form.api_key = ''
    initial.provider = chatSettings.provider
    initial.base_url = chatSettings.base_url
    initial.model = chatSettings.model
    keyEditing.value = false
    clearRevealed()
    testState.value = 'idle'
    testMessage.value = ''
    saveState.value = 'ok'
    saveMessage.value = t('settings.api.saved')
    emit('saved')
    emit('notice', t('settings.api.saved'))
  } catch (error) {
    saveState.value = 'error'
    saveMessage.value = t('settings.api.saveFailed', { reason: errorMessage(error) })
    emit('error', t('settings.api.saveFailed', { reason: errorMessage(error) }))
  }
}

onMounted(load)
</script>

<template>
  <section class="settings-section">
    <h2>{{ t('settings.api.title') }}</h2>
    <p class="section-desc">{{ t('settings.api.desc') }}</p>

    <div v-if="loading" class="panel centered compact">
      <LoaderCircle class="spin" />
      <p>{{ t('settings.api.loading') }}</p>
    </div>
    <div v-else-if="loadingError" class="panel">
      <p class="status-line error" role="alert">{{ loadingError }}</p>
      <button class="chip" @click="load"><RefreshCw />{{ t('common.retry') }}</button>
    </div>
    <form v-else class="panel fields" @submit.prevent="save">
      <label>
        {{ t('settings.api.provider') }}
        <select v-model="form.provider" @change="onProviderChange">
          <option v-for="id in PROVIDER_IDS" :key="id" :value="id">{{ providerLabel(id) }}</option>
        </select>
      </label>

      <label>
        {{ t('settings.api.baseUrl') }}
        <input
          v-model="form.base_url"
          :placeholder="providerBaseUrl(form.provider) || 'https://your-service.example/v1'"
          maxlength="500"
          spellcheck="false"
          autocomplete="off"
          @input="onBaseUrlInput"
        >
      </label>
      <p class="hint">{{ t('settings.api.baseUrlHint') }}</p>

      <div class="field-group">
        <label>{{ t('settings.api.key') }}</label>
        <template v-if="keyEditing || !showConfiguredKey">
          <div class="key-row">
            <input
              v-model="form.api_key"
              :type="keyVisible ? 'text' : 'password'"
              :placeholder="t('settings.api.keyPlaceholder')"
              maxlength="10000"
              autocomplete="new-password"
              spellcheck="false"
            >
            <button type="button" class="chip" @click="keyVisible = !keyVisible">
              <EyeOff v-if="keyVisible" /><Eye v-else />
              {{ keyVisible ? t('settings.api.keyHide') : t('settings.api.keyView') }}
            </button>
            <button v-if="keyEditing" type="button" class="chip" @click="cancelEditKey">{{ t('settings.api.keyCancelEdit') }}</button>
          </div>
          <p v-if="isKeylessOllama" class="hint">{{ t('settings.api.localKeyless') }}</p>
          <p v-else-if="addressChanged" class="hint warning">{{ t('settings.api.keyNewAddressHint') }}</p>
        </template>
        <template v-else>
          <div class="key-row">
            <div class="key-display" :class="{ masked: !keyVisible }">
              <code v-if="keyVisible && revealedKey">{{ revealedKey }}</code>
              <span v-else-if="showConfiguredKey">{{ chatSettings.key_masked || '••••••••' }}</span>
              <span v-else>{{ t('settings.api.keyNotConfigured') }}</span>
            </div>
            <template v-if="showConfiguredKey">
              <button v-if="!keyVisible" type="button" class="chip" :disabled="revealing" @click="revealKey">
                <LoaderCircle v-if="revealing" class="spin" /><Eye v-else />{{ t('settings.api.keyView') }}
              </button>
              <button v-else type="button" class="chip" @click="hideKey"><EyeOff />{{ t('settings.api.keyHide') }}</button>
              <button v-if="!keyVisible" type="button" class="chip" @click="editKey"><Pencil />{{ t('settings.api.keyEdit') }}</button>
            </template>
          </div>
          <p v-if="isKeylessOllama" class="hint">{{ t('settings.api.localKeyless') }}</p>
          <p v-else class="hint">{{ t('settings.api.keyKeepHint') }}</p>
        </template>
      </div>

      <label>
        {{ t('settings.api.model') }}
        <input
          v-model.trim="form.model"
          list="settings-model-options"
          :placeholder="t('settings.api.modelPlaceholder')"
          maxlength="200"
          spellcheck="false"
          autocomplete="off"
          @input="resetActionResult"
        >
        <datalist id="settings-model-options">
          <option v-for="model in models" :key="model" :value="model" />
        </datalist>
      </label>
      <p class="hint">{{ t('settings.api.modelHint') }}</p>

      <div v-if="models.length" class="model-options" role="listbox">
        <button
          v-for="model in models"
          :key="model"
          type="button"
          class="model-option"
          :class="{ active: form.model === model }"
          :title="model"
          role="option"
          :aria-selected="form.model === model"
          @click="form.model = model; resetActionResult()"
        >
          <span>{{ model }}</span>
          <Check v-if="form.model === model" />
        </button>
      </div>

      <p v-if="modelsMessage" class="status-line" :class="modelsState" role="status">{{ modelsMessage }}</p>
      <p v-if="testMessage" class="status-line" :class="testState" role="status">{{ testMessage }}</p>
      <p v-if="saveMessage" class="status-line" :class="saveState" role="status">{{ saveMessage }}</p>

      <p class="hint test-note">{{ t('settings.api.testNote') }}</p>
      <div class="line wrap">
        <button type="button" class="chip" :disabled="modelsState === 'loading'" @click="fetchModels">
          <LoaderCircle v-if="modelsState === 'loading'" class="spin" /><ServerCog v-else />
          {{ modelsState === 'loading' ? t('settings.api.fetching') : t('settings.api.fetchModels') }}
        </button>
        <button type="button" class="chip" :disabled="testState === 'loading'" @click="testConnection">
          <LoaderCircle v-if="testState === 'loading'" class="spin" /><Wifi v-else />
          {{ testState === 'loading' ? t('settings.api.testing') : t('settings.api.test') }}
        </button>
        <button class="primary" :disabled="saveState === 'loading'">
          <LoaderCircle v-if="saveState === 'loading'" class="spin" /><Save v-else />
          {{ saveState === 'loading' ? t('common.saving') : t('settings.api.save') }}
        </button>
      </div>
    </form>

    <div class="panel embedding-info">
      <h3>{{ t('settings.api.embedding') }}</h3>
      <div class="row">
        <strong>{{ t('settings.api.embeddingModel') }}</strong>
        <span class="ml-auto">{{ chatSettings.embedding_model || t('settings.api.notSet') }}</span>
      </div>
      <div class="row">
        <strong>{{ t('settings.api.embeddingEndpoint') }}</strong>
        <span class="ml-auto">{{ chatSettings.embedding_endpoint || t('settings.api.notSet') }}</span>
      </div>
    </div>
  </section>
</template>
