import { defineStore } from 'pinia'
import { ref } from 'vue'
import { api, type Schemas } from '../api'
import { useShopeeConfig } from './shopeeConfig'

export type TikTokConnection = Schemas['TikTokConnectionStatus']

/**
 * Dev → Marketplaces, TikTok Shop / Tokopedia: the connection (no secrets, loaded without the
 * unlock) and the connect flow, inside the same unlock window as the Shopee tokens.
 */
export const useTikTokConnection = defineStore('tiktokConnection', () => {
  const status = ref<TikTokConnection | null>(null)
  const config = useShopeeConfig()
  const headers = () => ({ 'X-Config-Token': config.token ?? '' })

  async function load() {
    status.value = await api().get<TikTokConnection>('/admin/tiktok-connection')
  }

  async function authLink(): Promise<string> {
    try {
      return (await api().post<Schemas['TikTokAuthLink']>('/admin/tiktok-connection/auth-link', undefined, headers())).url
    } catch (e) {
      config.rejected(e)
      throw e
    }
  }

  async function connect(body: { address?: string; code?: string; state?: string | null; shop_id?: string | null; dev_shop?: boolean }) {
    try {
      status.value = await api().post<TikTokConnection>('/admin/tiktok-connection/connect', body, headers())
    } catch (e) {
      config.rejected(e)
      throw e
    }
  }

  return { status, load, authLink, connect }
})
