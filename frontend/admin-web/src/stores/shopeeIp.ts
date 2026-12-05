import { defineStore } from 'pinia'
import { computed, ref, watch } from 'vue'
import { api, type Schemas } from '../api'
import { useLive } from './live'

export type ShopeeIp = Schemas['ShopeeIpStatus']

const DISMISS_KEY = 'oc.console.shopeeIpDismissed'

function readDismissed(): string | null {
  try {
    return sessionStorage.getItem(DISMISS_KEY)
  } catch {
    return null
  }
}

/**
 * The server's IP as Shopee last saw it (T11.1, DEV_SCOPE_DELTA R1-R2, P-46). Loaded at start
 * and on every socket (re)connect; `shopee_ip_update` frames carry it on a change. While Shopee
 * refuses the IP (`undeclared_since` set) the shell shows a banner; dismissing hides it for this
 * tab and this refusal only, so a new one shows again.
 */
export const useShopeeIp = defineStore('shopeeIp', () => {
  const status = ref<ShopeeIp | null>(null)
  const dismissed = ref<string | null>(readDismissed())
  const live = useLive()

  live.on('shopee_ip_update', (data) => {
    const [value] = data as ShopeeIp[]
    if (value) status.value = value
  })
  watch(
    () => live.state,
    (state) => {
      if (state === 'connected' && status.value) void load()
    },
  )

  async function load() {
    try {
      status.value = await api().get<ShopeeIp>('/admin/shopee-config/ip')
    } catch {
      // keeps the last known value; the banner is a hint, not a blocker
    }
  }

  const refused = computed(() => !!status.value?.undeclared_since)
  const banner = computed(() => refused.value && dismissed.value !== status.value?.undeclared_since)

  function dismiss() {
    const since = status.value?.undeclared_since
    if (!since) return
    dismissed.value = since
    try {
      sessionStorage.setItem(DISMISS_KEY, since)
    } catch {
      // private mode: dismissed for this page only
    }
  }

  return { status, refused, banner, load, dismiss }
})
