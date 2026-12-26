import { computed, reactive, ref, watch } from 'vue'
import { locale, setLocale, type Locale } from './i18n'

export type ThemeMode = 'light' | 'dark' | 'system'
export type Accent = 'violet' | 'blue' | 'emerald' | 'orange' | 'rose' | 'slate'
export type FontSize = typeof FONT_SIZES[number]

export interface Toggles {
  expandSidebar: boolean
  recentChats: boolean
  recentDocs: boolean
  quickTools: boolean
  animations: boolean
}

export interface Preferences {
  language: Locale
  theme: ThemeMode
  accent: Accent
  fontSize: FontSize
  toggles: Toggles
}

export const ACCENT_OPTIONS: { id: Accent; hex: string }[] = [
  { id: 'violet', hex: '#6C5CE7' },
  { id: 'blue', hex: '#3B82F6' },
  { id: 'emerald', hex: '#10B981' },
  { id: 'orange', hex: '#F97316' },
  { id: 'rose', hex: '#F43F5E' },
  { id: 'slate', hex: '#475569' },
]

export const FONT_SIZES = [10, 11, 12, 14, 16, 18] as const
export const THEME_MODES: ThemeMode[] = ['light', 'dark', 'system']
export const TOGGLE_KEYS: (keyof Toggles)[] = [
  'expandSidebar', 'recentChats', 'recentDocs', 'quickTools', 'animations',
]

export const DEFAULT_TOGGLES: Toggles = {
  expandSidebar: true,
  recentChats: true,
  recentDocs: true,
  quickTools: true,
  animations: true,
}

export const DEFAULT_PREFERENCES: Preferences = {
  language: 'zh-CN',
  theme: 'light',
  accent: 'violet',
  fontSize: 14,
  toggles: { ...DEFAULT_TOGGLES },
}

const STORAGE_KEY = 'zhike.preferences.v1'
const systemDark = ref(false)

export const prefs = reactive<Preferences>({
  ...DEFAULT_PREFERENCES,
  toggles: { ...DEFAULT_TOGGLES },
})

export const systemThemeDark = computed(() => systemDark.value)
export const isDark = computed(() => prefs.theme === 'dark' || (prefs.theme === 'system' && systemDark.value))

function validAccent(value: unknown): value is Accent {
  return ACCENT_OPTIONS.some(option => option.id === value)
}

function validTheme(value: unknown): value is ThemeMode {
  return value === 'light' || value === 'dark' || value === 'system'
}

function validFont(value: unknown): value is FontSize {
  return FONT_SIZES.some(size => size === value)
}

function sanitize(raw: unknown): Preferences | null {
  if (!raw || typeof raw !== 'object') return null
  const data = raw as Record<string, unknown>
  const togglesRaw = data.toggles
  if (!togglesRaw || typeof togglesRaw !== 'object') return null
  const toggleData = togglesRaw as Record<string, unknown>
  const toggles = { ...DEFAULT_TOGGLES }
  for (const key of TOGGLE_KEYS) {
    if (typeof toggleData[key] === 'boolean') toggles[key] = toggleData[key] as boolean
  }
  return {
    language: data.language === 'en' ? 'en' : 'zh-CN',
    theme: validTheme(data.theme) ? data.theme : 'light',
    accent: validAccent(data.accent) ? data.accent : 'violet',
    fontSize: validFont(data.fontSize) ? data.fontSize : 14,
    toggles,
  }
}

function save() {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify({
      language: prefs.language,
      theme: prefs.theme,
      accent: prefs.accent,
      fontSize: prefs.fontSize,
      toggles: { ...prefs.toggles },
    }))
  } catch {
    // 本地存储不可用时保留本次会话中的外观选择。
  }
}

function applyToDocument() {
  if (typeof document === 'undefined') return
  const root = document.documentElement
  const dark = isDark.value
  root.classList.toggle('dark', dark)
  root.dataset.theme = dark ? 'dark' : 'light'
  root.dataset.accent = prefs.accent
  root.style.setProperty('--scale', String(prefs.fontSize / 14))
  root.style.setProperty('--ui-font-size', `${prefs.fontSize}px`)
  root.classList.toggle('no-anim', !prefs.toggles.animations)
}

export function applyPreferences(next: Partial<Preferences>) {
  if (validTheme(next.theme)) prefs.theme = next.theme
  if (validAccent(next.accent)) prefs.accent = next.accent
  if (validFont(next.fontSize)) prefs.fontSize = next.fontSize
  if (next.toggles) {
    for (const key of TOGGLE_KEYS) {
      if (typeof next.toggles[key] === 'boolean') prefs.toggles[key] = next.toggles[key]
    }
  }
  if (next.language === 'zh-CN' || next.language === 'en') {
    prefs.language = next.language
    setLocale(next.language)
  }
  save()
  applyToDocument()
}

export function resetAppearancePreferences() {
  prefs.theme = DEFAULT_PREFERENCES.theme
  prefs.accent = DEFAULT_PREFERENCES.accent
  prefs.fontSize = DEFAULT_PREFERENCES.fontSize
  for (const key of TOGGLE_KEYS) prefs.toggles[key] = DEFAULT_TOGGLES[key]
  save()
  applyToDocument()
}

export function resetAllPreferences() {
  prefs.theme = DEFAULT_PREFERENCES.theme
  prefs.accent = DEFAULT_PREFERENCES.accent
  prefs.fontSize = DEFAULT_PREFERENCES.fontSize
  for (const key of TOGGLE_KEYS) prefs.toggles[key] = DEFAULT_TOGGLES[key]
  prefs.language = DEFAULT_PREFERENCES.language
  setLocale(DEFAULT_PREFERENCES.language)
  save()
  applyToDocument()
}

export function exportPreferences(): Preferences {
  return {
    language: prefs.language,
    theme: prefs.theme,
    accent: prefs.accent,
    fontSize: prefs.fontSize,
    toggles: { ...prefs.toggles },
  }
}

export function toggleHeaderTheme() {
  prefs.theme = isDark.value ? 'light' : 'dark'
}

let initialized = false

export function initPrefs() {
  if (initialized) return
  initialized = true
  let loaded: Preferences | null = null
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
    if (raw) loaded = sanitize(JSON.parse(raw))
    if (!loaded && (localStorage.theme === 'dark' || localStorage.theme === 'light')) {
      loaded = { ...DEFAULT_PREFERENCES, toggles: { ...DEFAULT_TOGGLES }, theme: localStorage.theme }
    }
  } catch {
    loaded = null
  }
  if (loaded) {
    prefs.language = loaded.language
    prefs.theme = loaded.theme
    prefs.accent = loaded.accent
    prefs.fontSize = loaded.fontSize
    for (const key of TOGGLE_KEYS) prefs.toggles[key] = loaded.toggles[key]
  } else {
    prefs.language = locale.value
  }
  if (prefs.language !== locale.value) setLocale(prefs.language)
  if (typeof window !== 'undefined' && typeof window.matchMedia === 'function') {
    const media = window.matchMedia('(prefers-color-scheme: dark)')
    systemDark.value = media.matches
    const listener = (event: MediaQueryListEvent) => {
      systemDark.value = event.matches
      applyToDocument()
    }
    if (typeof media.addEventListener === 'function') media.addEventListener('change', listener)
    else if (typeof media.addListener === 'function') media.addListener(listener)
  }
  watch(() => [prefs.theme, prefs.accent, prefs.fontSize, prefs.toggles], () => {
    applyToDocument()
    save()
  }, { deep: true })
  watch(locale, value => {
    if (prefs.language !== value) prefs.language = value
    save()
  })
  applyToDocument()
}
