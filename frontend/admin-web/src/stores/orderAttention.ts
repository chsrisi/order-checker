import { defineStore } from 'pinia'
import { computed, ref, watch } from 'vue'
import { api, type Schemas } from '../api'
import { useLive } from './live'
import { marketplaceName } from '../lib/orders'
import { formatShort } from '../lib/time'
import { t } from '../i18n'

export type OrderAttention = Schemas['OrderAttentionResponse']
export type OrderIssue = Schemas['OrderIssueResponse']
export type UnmappedLine = Schemas['UnmappedLineResponse']
export type MarketplaceWarning = Schemas['MarketplaceWarningResponse']

/** At most one reload per this many ms while order frames keep arriving. */
export const RELOAD_GAP_MS = 10_000

/**
 * Orders that need somebody (T18.8, P-279, LQ2, CD3): open sync issues and order lines that
 * resolve to no item, for every console account; the connection warnings only for devs (the
 * server leaves them out for others). Loaded when the Orders page opens, again after order
 * frames (at most every 10 s) and on every reconnect.
 */
export const useOrderAttention = defineStore('orderAttention', () => {
  const data = ref<OrderAttention | null>(null)
  const open = ref(false)
  const live = useLive()
  let started = false
  let last = 0
  let pending: ReturnType<typeof setTimeout> | undefined

  async function load() {
    last = Date.now()
    try {
      data.value = await api().get<OrderAttention>('/admin/order-issues')
    } catch {
      // keeps the last answer; this is a hint, not a blocker
    }
  }

  function soon() {
    if (pending) return
    const wait = Math.max(0, last + RELOAD_GAP_MS - Date.now())
    pending = setTimeout(() => {
      pending = undefined
      void load()
    }, wait)
  }

  function start() {
    if (started) return
    started = true
    live.on('orders_update', soon)
    watch(
      () => live.state,
      (state) => {
        if (state === 'connected') soon()
      },
    )
    void load()
  }

  const issues = computed(() => data.value?.issues ?? [])
  const unmapped = computed(() => data.value?.unmapped ?? [])
  const warnings = computed(() => data.value?.warnings ?? [])
  /** Distinct orders, for the banner: one order may have an issue and several lines. */
  const orderCount = computed(() => new Set([...issues.value, ...unmapped.value].map((x) => x.order_sn)).size)
  const any = computed(() => issues.value.length + unmapped.value.length > 0)

  return { data, open, issues, unmapped, warnings, orderCount, any, load, start }
})

/** How people know the marketplaces (the stored platform, or the connection). */
export function platformName(platform: string | null | undefined, source?: string): string {
  if (!platform && source === 'tiktok') return 'TikTok Shop / Tokopedia'
  return marketplaceName(platform ?? source)
}

/** A connection warning in words (the Orders banner and the overviews). */
export function warningText(w: MarketplaceWarning): string {
  return t(`attention.warning.${w.code}` as never, {
    days: w.days ?? '',
    count: w.days ?? 0,
    since: w.since ? formatShort(w.since) : '–',
  })
}
