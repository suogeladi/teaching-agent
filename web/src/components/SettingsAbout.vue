<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import {
  Activity, ExternalLink, GitBranch, LoaderCircle, RefreshCw, Server, Wifi,
} from 'lucide-vue-next'
import { api } from '../api'
import { t, type MessageKey } from '../i18n'

type ServiceKey = 'api' | 'milvus' | 'mcp'
type ServiceStatus = 'unchecked' | 'checking' | 'ok' | 'error'
type ServiceState = { status: ServiceStatus; message: string }

const loading = ref(true)
const loadError = ref('')
const app = reactive({
  name: '知课 AI',
  version: '0.4.0',
  repository: null as string | null,
})
const diagnosing = ref(false)
const diagnosticMessage = ref('')
const services = reactive<Record<ServiceKey, ServiceState>>({
  api: { status: 'unchecked', message: '' },
  milvus: { status: 'unchecked', message: '' },
  mcp: { status: 'unchecked', message: '' },
})

const SERVICE_KEYS: ServiceKey[] = ['api', 'milvus', 'mcp']
const SERVICE_LABELS: Record<ServiceKey, MessageKey> = {
  api: 'settings.about.api',
  milvus: 'settings.about.milvus',
  mcp: 'settings.about.mcp',
}
const STATUS_LABELS: Record<ServiceStatus, MessageKey> = {
  unchecked: 'settings.about.unchecked',
  checking: 'settings.about.checking',
  ok: 'settings.about.ok',
  error: 'settings.about.error',
}

function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : String(error)
}

async function loadAbout() {
  loading.value = true
  loadError.value = ''
  try {
    const data = await api('about')
    app.name = typeof data.name === 'string' && data.name ? data.name : app.name
    app.version = typeof data.version === 'string' && data.version ? data.version : app.version
    app.repository = typeof data.repository === 'string' && data.repository ? data.repository : null
  } catch (error) {
    loadError.value = errorMessage(error)
  } finally {
    loading.value = false
  }
}

async function diagnose() {
  if (diagnosing.value) return
  diagnosing.value = true
  diagnosticMessage.value = ''
  for (const key of SERVICE_KEYS) services[key] = { status: 'checking', message: '' }
  try {
    const data = await api('diagnostics', {})
    const results = data.services && typeof data.services === 'object' ? data.services : {}
    for (const key of SERVICE_KEYS) {
      const item = results[key]
      if (item && item.status === 'ok') {
        services[key] = { status: 'ok', message: typeof item.message === 'string' ? item.message : '' }
      } else {
        services[key] = {
          status: 'error',
          message: item && typeof item.message === 'string' && item.message
            ? item.message
            : t('settings.about.error'),
        }
      }
    }
    diagnosticMessage.value = t('settings.about.done')
  } catch (error) {
    const message = errorMessage(error)
    for (const key of SERVICE_KEYS) {
      if (services[key].status === 'checking') services[key] = { status: 'error', message }
    }
    diagnosticMessage.value = message
  } finally {
    diagnosing.value = false
  }
}

onMounted(loadAbout)
</script>

<template>
  <section class="settings-section">
    <h2>{{ t('settings.about.title') }}</h2>

    <div v-if="loading" class="panel centered compact">
      <LoaderCircle class="spin" />
      <p>{{ t('common.loading') }}</p>
    </div>
    <div v-else-if="loadError" class="panel">
      <p class="status-line error" role="alert">{{ loadError }}</p>
      <button class="chip" @click="loadAbout"><RefreshCw />{{ t('common.retry') }}</button>
    </div>
    <template v-else>
      <div class="panel about-card">
        <div class="row">
          <span class="about-mark"><img src="/mark.svg" alt=""></span>
          <div>
            <h3>{{ app.name }}</h3>
            <small>{{ t('settings.about.appName') }}</small>
          </div>
          <span class="version-badge">v{{ app.version }}</span>
        </div>
        <div class="row">
          <GitBranch />
          <strong>{{ t('settings.about.repo') }}</strong>
          <a
            v-if="app.repository"
            class="repo-link ml-auto"
            :href="app.repository"
            target="_blank"
            rel="noopener noreferrer"
          >{{ app.repository }}<ExternalLink /></a>
          <span v-else class="ml-auto muted">{{ t('settings.about.repoUnset') }}</span>
        </div>
      </div>

      <div class="panel fields">
        <div class="line wrap">
          <div>
            <h3>{{ t('settings.about.services') }}</h3>
            <p class="hint">{{ t('settings.about.diagnoseNote') }}</p>
          </div>
          <button class="primary ml-auto" :disabled="diagnosing" @click="diagnose">
            <LoaderCircle v-if="diagnosing" class="spin" /><Activity v-else />
            {{ diagnosing ? t('settings.about.diagnosing') : t('settings.about.diagnose') }}
          </button>
        </div>

        <div class="service-list">
          <div v-for="key in SERVICE_KEYS" :key="key" class="service-row">
            <span class="service-icon">
              <Wifi v-if="key === 'api'" />
              <Server v-else-if="key === 'milvus'" />
              <Activity v-else />
            </span>
            <div class="service-main">
              <strong>{{ t(SERVICE_LABELS[key]) }}</strong>
              <small v-if="services[key].message">{{ services[key].message }}</small>
            </div>
            <span class="status-badge" :class="services[key].status">
              <LoaderCircle v-if="services[key].status === 'checking'" class="spin" />
              {{ t(STATUS_LABELS[services[key].status]) }}
            </span>
          </div>
        </div>
        <p v-if="diagnosticMessage" class="status-line" :class="diagnosing ? 'loading' : 'ok'" role="status">
          {{ diagnosticMessage }}
        </p>
      </div>
    </template>
  </section>
</template>
