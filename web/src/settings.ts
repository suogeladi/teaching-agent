import { reactive } from 'vue'
import { api } from './api'

export interface ProviderOption {
  id: string
  base_url: string
  requires_key: boolean
}

export interface ChatSettings {
  provider: string
  base_url: string
  model: string
  key_configured: boolean
  key_masked: string
  key_source: string
  requires_key: boolean
  overridden: boolean
  embedding_model: string
  embedding_endpoint: string
  providers: ProviderOption[]
  version: string
}

export const chatSettings = reactive<ChatSettings>({
  provider: 'openai',
  base_url: 'https://api.openai.com/v1',
  model: '',
  key_configured: false,
  key_masked: '',
  key_source: 'none',
  requires_key: true,
  overridden: false,
  embedding_model: '',
  embedding_endpoint: '',
  providers: [],
  version: '0.4.0',
})

export async function refreshChatSettings(): Promise<ChatSettings> {
  const data = await api('settings') as ChatSettings
  Object.assign(chatSettings, data)
  return chatSettings
}

export async function saveModelSelection(model: string): Promise<ChatSettings> {
  const previous = chatSettings.model
  chatSettings.model = model
  try {
    const data = await api('settings/save', {
      provider: chatSettings.provider,
      base_url: chatSettings.base_url,
      model,
    }) as ChatSettings
    Object.assign(chatSettings, data)
    return chatSettings
  } catch (error) {
    chatSettings.model = previous
    throw error
  }
}

export function providerBaseUrl(provider: string): string {
  return chatSettings.providers.find(item => item.id === provider)?.base_url || ''
}
