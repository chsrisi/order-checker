import type { Schemas } from '../api'
import type { Order } from './orders'
import { t as tr } from '../i18n'
import { norm } from './locations'

/** A row of the live `stocks_update` frame, one per item and location (WS payloads are not in
 * the OpenAPI export; backend `StockResponse`). */
export interface StockRow {
  id: number
  sku: string
  stock: number
  location?: string | null
  item_name?: string | null
}
export type StockChange = Schemas['StockChangeResponse']

export interface ItemStock {
  sku: string
  name: string | null
  locations: Array<{ location: string | null; qty: number }>
  total: number
}

/** Groups the snapshot by item; locations in location order, unlocated last (V2_UX §2.11). */
export function stockByItem(rows: StockRow[]): ItemStock[] {
  const bySku = new Map<string, ItemStock>()
  for (const row of rows) {
    const item = bySku.get(row.sku) ?? { sku: row.sku, name: row.item_name ?? null, locations: [], total: 0 }
    item.locations.push({ location: row.location ?? null, qty: row.stock })
    item.total += row.stock
    item.name ??= row.item_name ?? null
    bySku.set(row.sku, item)
  }
  for (const item of bySku.values()) {
    item.locations.sort((a, b) => (a.location === null ? 1 : b.location === null ? -1 : a.location.localeCompare(b.location)))
  }
  return [...bySku.values()].sort((a, b) => a.sku.localeCompare(b.sku))
}

export interface StockFilter {
  q: string
  zero: boolean
  noLocation: boolean
  /** Items with stock rows at any of these (none: no filter); compared like the map's locations. */
  locations: string[]
}

/**
 * Search over SKU, name, location and its label (case-insensitive) plus the filter chips. The
 * text matches as typed in any of them, or word by word in the name, in any order.
 */
export function filterStock(items: ItemStock[], f: StockFilter, labelOf: (location: string) => string | null = () => null): ItemStock[] {
  const q = f.q.trim().toLowerCase()
  const words = q.split(/\s+/)
  const at = new Set(f.locations.map(norm))
  return items.filter((item) => {
    if (f.zero && item.total > 0) return false
    if (f.noLocation && !item.locations.some((l) => l.location === null)) return false
    if (at.size && !item.locations.some((l) => l.location !== null && at.has(norm(l.location)))) return false
    if (!q) return true
    const name = (item.name ?? '').toLowerCase()
    return (
      item.sku.toLowerCase().includes(q) ||
      name.includes(q) ||
      words.every((w) => name.includes(w)) ||
      item.locations.some((l) => (l.location ?? '').toLowerCase().includes(q) || (l.location ? (labelOf(l.location) ?? '').toLowerCase().includes(q) : false))
    )
  })
}

/** Every location on record, for the location picker. */
export function allLocations(rows: StockRow[]): string[] {
  return [...new Set(rows.map((r) => r.location).filter((l): l is string => !!l))].sort((a, b) => a.localeCompare(b))
}

export interface Need {
  order_sn: string
  qty: number
}

/** Ongoing orders whose components include [sku], with the quantity each needs. */
export function ordersNeeding(sku: string, orders: Order[]): Need[] {
  const needs: Need[] = []
  for (const order of orders) {
    const qty = (order.item_list ?? [])
      .filter((line) => line.component_sku.toLowerCase() === sku.toLowerCase())
      .reduce((sum, line) => sum + line.quantity, 0)
    if (qty > 0) needs.push({ order_sn: order.order_sn, qty })
  }
  return needs
}

/** The reasons a change can have, in words, for the Changes filter. */
const REASON_VALUES = [
  'adjust_add',
  'adjust_set',
  'transfer_out',
  'transfer_in',
  'pick',
  'pick_restore',
  'pick_shortfall',
  'mode_merge',
  'cutover_clear',
  'migration_merge',
  'task_cancel_keep',
  'drop_empty',
] as const
type Reason = (typeof REASON_VALUES)[number]
const isReason = (value: string | null | undefined): value is Reason => (REASON_VALUES as readonly string[]).includes(value ?? '')

/** The reasons, in the current language, for the Changes filter. */
export function reasonOptions(): Array<{ value: string; label: string }> {
  return REASON_VALUES.map((value) => ({ value, label: tr(`stock.reason.${value}`) }))
}

/** One change as a sentence part: "picked for order 2611…", "moved to 203", "older entry". */
export function reasonText(c: StockChange, show: (location: string) => string = (l) => l): string {
  // A pick belongs to an order or to a task (T9), never both.
  const ref = c.order_sn ? tr('stock.ref.order', { sn: c.order_sn }) : c.task_id != null ? tr('stock.ref.task', { id: c.task_id }) : ''
  const here = c.location ? show(c.location) : tr('stock.noLocation')
  switch (c.reason) {
    case 'adjust_add':
      return tr('stock.change.received')
    case 'adjust_set':
      return c.task_id != null ? tr('stock.change.countedForTask', { id: c.task_id }) : tr('stock.change.counted')
    case 'task_cancel_keep':
      return c.task_id != null ? tr('stock.change.keptOnTask', { id: c.task_id }) : tr('stock.change.keptOnCancelled')
    case 'transfer_out':
      return c.ref_id ? tr('stock.change.movedFromTo', { from: here, to: show(c.ref_id) }) : tr('stock.change.movedOut')
    case 'transfer_in':
      return c.ref_id ? tr('stock.change.movedFromTo', { from: show(c.ref_id), to: here }) : tr('stock.change.movedIn')
    case 'pick':
      return ref ? tr('stock.change.pickedFor', { ref }) : tr('stock.change.picked')
    case 'pick_restore':
      return ref ? tr('stock.change.returnedFrom', { ref }) : tr('stock.change.returned')
    case 'pick_shortfall':
      return ref ? tr('stock.change.shortFor', { ref }) : tr('stock.change.short')
    case null:
    case undefined:
      return tr('stock.change.older')
    default:
      return isReason(c.reason) ? tr(`stock.reason.${c.reason}`).toLowerCase() : c.reason
  }
}

/** The reason with where it happened: "counted at 201", "moved from 201 to 203". */
export function describeChange(c: StockChange, show: (location: string) => string = (l) => l): string {
  const text = reasonText(c, show)
  const isMove = (c.reason === 'transfer_out' || c.reason === 'transfer_in') && !!c.ref_id
  return c.location && !isMove ? tr('stock.change.at', { text, location: show(c.location) }) : text
}

/** "40 → 36 (−4)", or the legacy message for rows without the structured fields (F7). */
export function changeText(c: StockChange): string {
  if (c.before == null || c.after == null) return c.message
  const delta = c.after - c.before
  const signed = delta > 0 ? `+${delta}` : delta < 0 ? `−${-delta}` : '±0'
  return `${c.before} → ${c.after} (${signed})`
}

/** The start of the default Changes range: 7 days ago (F6). */
export function defaultSince(now: Date = new Date()): number {
  return now.getTime() - 7 * 24 * 3600 * 1000
}

/**
 * Bin lookup (P-83): the location on record that [query] names exactly (trimmed, spaces
 * collapsed, case ignored), in its recorded spelling; null when no stock row has it.
 */
export function matchLocation(rows: StockRow[], query: string): string | null {
  const q = norm(query)
  if (!q) return null
  return rows.find((r) => r.location && norm(r.location) === q)?.location ?? null
}

export interface LocationLine {
  sku: string
  name: string | null
  qty: number
}

/** What is kept at these locations: one line per item, by SKU; rows at 0 left out. */
export function itemsAt(rows: StockRow[], locations: string[]): LocationLine[] {
  const wanted = new Set(locations.map(norm))
  const bySku = new Map<string, LocationLine>()
  for (const r of rows) {
    if (r.stock === 0 || !r.location || !wanted.has(norm(r.location))) continue
    const key = r.sku.toUpperCase()
    const line = bySku.get(key) ?? { sku: r.sku, name: r.item_name ?? null, qty: 0 }
    line.qty += r.stock
    line.name ??= r.item_name ?? null
    bySku.set(key, line)
  }
  return [...bySku.values()].sort((a, b) => a.sku.localeCompare(b.sku))
}
