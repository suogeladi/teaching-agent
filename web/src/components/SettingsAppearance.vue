<script setup lang="ts">
import { computed } from 'vue'
import { Check, RotateCcw } from 'lucide-vue-next'
import { t, type MessageKey } from '../i18n'
import {
  ACCENT_OPTIONS, FONT_SIZES, THEME_MODES, TOGGLE_KEYS,
  prefs, resetAppearancePreferences, type Accent, type Toggles,
} from '../prefs'

const emit = defineEmits<{ (e: 'notice', value: string): void }>()

const TOGGLE_LABELS: Record<keyof Toggles, MessageKey> = {
  expandSidebar: 'settings.appearance.toggle.expandSidebar',
  recentChats: 'settings.appearance.toggle.recentChats',
  recentDocs: 'settings.appearance.toggle.recentDocs',
  quickTools: 'settings.appearance.toggle.quickTools',
  animations: 'settings.appearance.toggle.animations',
}

const themeLabel: Record<string, MessageKey> = {
  light: 'settings.appearance.light',
  dark: 'settings.appearance.dark',
  system: 'settings.appearance.system',
}

const accentLabel: Record<Accent, MessageKey> = {
  violet: 'settings.appearance.accent.violet',
  blue: 'settings.appearance.accent.blue',
  emerald: 'settings.appearance.accent.emerald',
  orange: 'settings.appearance.accent.orange',
  rose: 'settings.appearance.accent.rose',
  slate: 'settings.appearance.accent.slate',
}

const toggles = computed(() => TOGGLE_KEYS.map(key => ({
  key,
  label: t(TOGGLE_LABELS[key]),
})))

function swatchText(id: Accent): string {
  return id === 'violet' || id === 'slate' ? '#ffffff' : '#0b1220'
}

function reset() {
  resetAppearancePreferences()
  emit('notice', t('settings.appearance.resetDone'))
}
</script>

<template>
  <section class="settings-section">
    <h2>{{ t('settings.appearance.title') }}</h2>

    <div class="panel fields">
      <div>
        <h3>{{ t('settings.appearance.theme') }}</h3>
        <div class="theme-cards" role="radiogroup" :aria-label="t('settings.appearance.theme')">
          <button
            v-for="mode in THEME_MODES"
            :key="mode"
            type="button"
            class="theme-card"
            :class="{ active: prefs.theme === mode }"
            role="radio"
            :aria-checked="prefs.theme === mode"
            @click="prefs.theme = mode"
          >
            <span class="theme-preview" :class="'preview-' + mode">
              <i></i><i></i><i></i>
            </span>
            <span class="theme-label">{{ t(themeLabel[mode]) }}</span>
            <Check v-if="prefs.theme === mode" class="theme-check" />
          </button>
        </div>
      </div>

      <div>
        <h3>{{ t('settings.appearance.accent') }}</h3>
        <div class="accent-grid" role="radiogroup" :aria-label="t('settings.appearance.accent')">
          <button
            v-for="option in ACCENT_OPTIONS"
            :key="option.id"
            type="button"
            class="accent-swatch"
            :class="{ active: prefs.accent === option.id }"
            role="radio"
            :aria-checked="prefs.accent === option.id"
            :title="t(accentLabel[option.id])"
            @click="prefs.accent = option.id"
          >
            <span class="swatch-dot" :style="{ background: option.hex, color: swatchText(option.id) }">
              <Check v-if="prefs.accent === option.id" />
            </span>
            <span>{{ t(accentLabel[option.id]) }}</span>
          </button>
        </div>
      </div>

      <div>
        <h3>{{ t('settings.appearance.fontSize') }}</h3>
        <div class="segmented" role="radiogroup" :aria-label="t('settings.appearance.fontSize')">
          <button
            v-for="size in FONT_SIZES"
            :key="size"
            type="button"
            :class="{ active: prefs.fontSize === size }"
            role="radio"
            :aria-checked="prefs.fontSize === size"
            @click="prefs.fontSize = size"
          >{{ size }} px</button>
        </div>
        <div class="preview-box">
          <small>{{ t('settings.appearance.preview') }}</small>
          <p :style="{ fontSize: prefs.fontSize + 'px' }">{{ t('settings.appearance.previewText') }}</p>
          <span class="primary preview-button" :style="{ fontSize: prefs.fontSize + 'px' }">{{ t('common.confirm') }}</span>
        </div>
      </div>
    </div>

    <div class="panel fields appearance-toggles">
      <h3>{{ t('settings.appearance.toggles') }}</h3>
      <div v-for="item in toggles" :key="item.key" class="toggle-row">
        <span>{{ item.label }}</span>
        <button
          type="button"
          class="switch"
          :class="{ on: prefs.toggles[item.key] }"
          role="switch"
          :aria-checked="prefs.toggles[item.key]"
          :aria-label="item.label"
          @click="prefs.toggles[item.key] = !prefs.toggles[item.key]"
        ><span></span></button>
      </div>
      <div class="line wrap">
        <button type="button" class="chip" @click="reset"><RotateCcw />{{ t('settings.appearance.reset') }}</button>
      </div>
      <p class="hint">{{ t('settings.appearance.resetNote') }}</p>
    </div>
  </section>
</template>
