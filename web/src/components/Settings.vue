<script setup lang="ts">
import { computed } from 'vue'
import { Database, Info, Languages, Palette, ServerCog } from 'lucide-vue-next'
import type { Row } from '../api'
import { t, type Locale, type MessageKey } from '../i18n'
import { applyPreferences, prefs } from '../prefs'
import SettingsAbout from './SettingsAbout.vue'
import SettingsApi from './SettingsApi.vue'
import SettingsAppearance from './SettingsAppearance.vue'
import SettingsData from './SettingsData.vue'

defineProps<{ items: Row[] }>()
const emit = defineEmits<{
  (e: 'notice', value: string): void
  (e: 'error', value: unknown): void
  (e: 'changed'): void
  (e: 'cleared', payload: { kind: 'chat' | 'doc'; deleted: number }): void
}>()

const section = defineModel<string>('section', { default: 'api' })

const CATEGORIES = [
  { id: 'api', icon: ServerCog, label: 'settings.nav.api' as MessageKey },
  { id: 'language', icon: Languages, label: 'settings.nav.language' as MessageKey },
  { id: 'appearance', icon: Palette, label: 'settings.nav.appearance' as MessageKey },
  { id: 'data', icon: Database, label: 'settings.nav.data' as MessageKey },
  { id: 'about', icon: Info, label: 'settings.nav.about' as MessageKey },
]

const languages: { id: Locale; label: MessageKey; note: string }[] = [
  { id: 'zh-CN', label: 'settings.language.zh', note: '中文（简体）' },
  { id: 'en', label: 'settings.language.en', note: 'English' },
]

const active = computed(() => CATEGORIES.some(item => item.id === section.value) ? section.value : 'api')

function choose(id: string) {
  section.value = id
}

function changeLanguage(id: Locale) {
  applyPreferences({ language: id })
}
</script>

<template>
  <div class="settings-layout">
    <aside class="settings-nav" role="tablist" :aria-label="t('settings.title')">
      <button
        v-for="item in CATEGORIES"
        :key="item.id"
        type="button"
        class="settings-tab"
        :class="{ active: active === item.id }"
        role="tab"
        :aria-selected="active === item.id"
        @click="choose(item.id)"
      >
        <component :is="item.icon" />
        <span>{{ t(item.label) }}</span>
      </button>
    </aside>

    <div class="settings-content">
      <SettingsApi
        v-if="active === 'api'"
        @notice="emit('notice', $event)"
        @error="emit('error', $event)"
        @saved="emit('changed')"
      />
      <section v-else-if="active === 'language'" class="settings-section">
        <h2>{{ t('settings.language.title') }}</h2>
        <p class="section-desc">{{ t('settings.language.desc') }}</p>
        <div class="panel fields">
          <div class="language-cards" role="radiogroup" :aria-label="t('settings.language.title')">
            <button
              v-for="item in languages"
              :key="item.id"
              type="button"
              class="language-card"
              :class="{ active: prefs.language === item.id }"
              role="radio"
              :aria-checked="prefs.language === item.id"
              @click="changeLanguage(item.id)"
            >
              <span class="language-code">{{ item.id === 'zh-CN' ? '中' : 'EN' }}</span>
              <span>
                <strong>{{ t(item.label) }}</strong>
                <small>{{ item.note }}</small>
              </span>
            </button>
          </div>
          <p class="hint">{{ t('settings.language.note') }}</p>
        </div>
      </section>
      <SettingsAppearance v-else-if="active === 'appearance'" @notice="emit('notice', $event)" />
      <SettingsData
        v-else-if="active === 'data'"
        :items="items"
        @notice="emit('notice', $event)"
        @error="emit('error', $event)"
        @cleared="emit('cleared', $event)"
        @changed="emit('changed')"
      />
      <SettingsAbout v-else-if="active === 'about'" />
    </div>
  </div>
</template>
