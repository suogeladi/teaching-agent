import { createApp } from 'vue'
import App from './App.vue'
import './style.css'
import { initLocale } from './i18n'
import { initPrefs } from './prefs'

initLocale()
initPrefs()
createApp(App).mount('#app')
