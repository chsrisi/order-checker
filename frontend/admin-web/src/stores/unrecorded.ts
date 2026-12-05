import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { api, type Schemas } from '../api'
import { withQuery } from '../api/http'

export type Coverage = Schemas['LocationCoverageResponse']
export type UnrecordedPart = Schemas['UnrecordedPartResponse']

/** Days of orders that make up "what sells" (P-80). */
export const COVERAGE_DAYS = 90

/**
 * The parts that sell without a location (T13.2, V2_STOCK_DELTA MQ14): the to-do list for
 * recording rounds, with the coverage it measures (MQ9). Loaded when the tab opens; a reload
 * keeps the last answer on screen.
 */
export const useUnrecorded = defineStore('unrecorded', () => {
  const coverage = ref<Coverage | null>(null)
  const loading = ref(false)
  const error = ref<unknown>(null)

  async function load() {
    loading.value = true
    try {
      coverage.value = await api().get<Coverage>(withQuery('/admin/stock/unrecorded', { days: COVERAGE_DAYS }))
      error.value = null
    } catch (e) {
      error.value = e
    } finally {
      loading.value = false
    }
  }

  /** Located share as a fraction (0–1); null before the first load or with nothing sold. */
  const share = computed(() => (coverage.value && coverage.value.sold ? coverage.value.located / coverage.value.sold : null))

  return { coverage, loading, error, share, load }
})

/** The list as CSV (SKU, name, order lines, quantity without a location). */
export function unrecordedCsv(parts: UnrecordedPart[]): string {
  const cell = (v: string | number | null | undefined) => {
    const s = v == null ? '' : String(v)
    return /[",\n\r]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s
  }
  const rows = [['sku', 'item_name', 'order_lines', 'unlocated_qty'], ...parts.map((p) => [p.sku, p.item_name, p.lines, p.unlocated_qty])]
  return rows.map((r) => r.map(cell).join(',')).join('\r\n') + '\r\n'
}

/** "8.5 %" / "8,5 %" in the console's language. */
export function formatShare(share: number, lang: 'id' | 'en'): string {
  return new Intl.NumberFormat(lang === 'id' ? 'id-ID' : 'en-GB', { style: 'percent', maximumFractionDigits: 1 }).format(share)
}
