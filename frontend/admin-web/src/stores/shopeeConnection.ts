import { defineStore } from 'pinia'
import { ref } from 'vue'
import { api, type Schemas } from '../api'

export type ShopeeConnection = Schemas['ShopeeConnectionStatus']

/** Dev → Marketplaces, Shopee: the connection (no secrets, loaded without the unlock). */
export const useShopeeConnection = defineStore('shopeeConnection', () => {
  const status = ref<ShopeeConnection | null>(null)

  async function load() {
    status.value = await api().get<ShopeeConnection>('/admin/shopee-connection')
  }

  return { status, load }
})
