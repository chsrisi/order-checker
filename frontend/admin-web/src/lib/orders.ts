import type { Schemas } from '../api'
import { parseUtc } from './time'
import { t as tr, type Key } from '../i18n'

/**
 * Order rules for the console's Orders page (V2_UX §2.4), kept as plain functions so they are
 * tested. Progress follows v1 `orders_view.dart` and the Android client's `OrderLogic.kt`.
 */
export type Order = Schemas['ShopeeOrderResponse']
export type Outbound = Schemas['OutboundResponse']

/** A `pick_item_entries_update` row (not part of the admin OpenAPI; v1 WS frame). */
export interface PickEntry {
  id: number
  sku: string
  qty: number
  order_sn?: string | null
  timestamp: string
  owner_user: string
  item_name?: string | null
}

export const UNKNOWN_SKU = 'unknown'
/**
 * The line key of a BOM line. A no-SKU line (a custom item) is keyed by its name, so two
 * different custom items stay two lines (BOM_RESOLUTION_TEST_REVIEW Q5). Picks never carry such
 * a key: a pick always resolves to a catalog SKU.
 */
const bomSku = (sku: string, name?: string | null) => sku || `${UNKNOWN_SKU}:${name ?? ''}`
const isNoSku = (key: string) => key === UNKNOWN_SKU || key.startsWith(`${UNKNOWN_SKU}:`)
/** What the UI shows for a line key: "No SKU" for a custom item, else the SKU. */
export const skuLabel = (key: string) => (isNoSku(key) ? tr('order.noSku') : key)

export type LineState = 'none' | 'partial' | 'done' | 'over'
export type OrderState = 'not_started' | 'partial' | 'done' | 'extra'

export interface SkuLine {
  sku: string
  name: string
  location: string | null
  required: number
  picked: number
  state: LineState
}

export interface Progress {
  lines: SkuLine[]
  /** Required SKUs picked exactly. */
  doneSkus: number
  /** Required SKUs with any pick entry (R4.3: the count the console shows). */
  touchedSkus: number
  requiredSkus: number
  state: OrderState
}

/** The tag colour of an order's picking state and of one line's picked / required. */
export const ORDER_STATE_TAG = { not_started: 'default', partial: 'warning', done: 'success', extra: 'error' } as const satisfies Record<OrderState, string>
export const LINE_STATE_TAG = { none: 'default', partial: 'warning', done: 'success', over: 'error' } as const satisfies Record<LineState, string>

function lineState(picked: number, required: number): LineState {
  if (picked === 0) return 'none'
  if (picked < required) return 'partial'
  return picked === required ? 'done' : 'over'
}

/**
 * Picking progress (V2_ORDERS_DELTA R4.3): *Not started* = no pick entry for the order;
 * *Picked* = every required SKU exact; *Extra items* = a SKU picked that the order lacks
 * (wins); otherwise *Picking*. BOM lines that share a SKU are one requirement (F2): the server
 * sums per (sku, name, location), so one SKU can arrive on several lines. No-SKU lines are the
 * exception: one requirement per name (review Q5).
 */
export function progress(order: Order, picks: PickEntry[]): Progress {
  const bom = new Map<string, { quantity: number; name: string | null; location: string | null }>()
  for (const b of order.item_list ?? []) {
    const sku = bomSku(b.component_sku, b.component_name)
    const prev = bom.get(sku)
    if (prev) prev.quantity += b.quantity
    else bom.set(sku, { quantity: b.quantity, name: b.component_name || null, location: b.location || null })
  }
  const mine = picks.filter((p) => p.order_sn === order.order_sn)
  const skus = new Set<string>([...bom.keys(), ...mine.map((p) => p.sku)])
  const lines = [...skus].map((sku): SkuLine => {
    const req = bom.get(sku)
    const picked = mine.filter((p) => p.sku === sku).reduce((n, p) => n + p.qty, 0)
    const required = req?.quantity ?? 0
    const name = req?.name || mine.find((p) => p.sku === sku && p.item_name)?.item_name || tr('order.unknownItem')
    return { sku, name, location: req?.location ?? null, required, picked, state: lineState(picked, required) }
  })
  const required = lines.filter((l) => l.required > 0)
  const doneSkus = required.filter((l) => l.picked === l.required).length
  const touchedSkus = required.filter((l) => l.picked > 0).length
  let state: OrderState
  if (lines.some((l) => l.required === 0)) state = 'extra'
  else if (mine.length === 0) state = 'not_started'
  else if (doneSkus === required.length) state = 'done'
  else state = 'partial'
  return { lines, doneSkus, touchedSkus, requiredSkus: required.length, state }
}

const ORDER_STATE_KEYS = {
  not_started: 'order.state.notStarted',
  partial: 'order.state.partial',
  done: 'order.state.done',
  extra: 'order.state.extra',
} as const satisfies Record<OrderState, Key>

export function orderStateLabel(state: OrderState): string {
  return tr(ORDER_STATE_KEYS[state])
}

/**
 * The parcels to pack: the packages Shopee still returns that are not invalid or cancelled
 * (`live`, from the server). A re-arranged shipment leaves a dead package beside the live one,
 * which is not a split. A server without the flag counts every package.
 */
export function livePackages(order: Order): NonNullable<Order['info']> {
  return (order.info ?? []).filter((i) => i.live !== false)
}

export function pickupCode(order: Order): string | null {
  return order.info?.find((i) => i.pickup_code)?.pickup_code ?? null
}

/** A label as matched everywhere: trimmed, then exact (Q57; the server close does the same). */
export const normLabel = (label: string | null | undefined) => (label ?? '').trim()

/** Order SN and tracking numbers, normalised, as an outbound scan carries them. */
function labelsOf(order: Order): string[] {
  return [order.order_sn, ...(order.info ?? []).map((i) => i.tracking_number ?? '')].map(normLabel).filter(Boolean)
}

/** Label (SN or tracking number, normalised) → order SN, to show which order a scan packs. */
export function labelIndex(orders: Order[]): Map<string, string> {
  const index = new Map<string, string>()
  for (const o of orders) for (const l of labelsOf(o)) index.set(l, o.order_sn)
  return index
}

export function orderForScan(index: Map<string, string>, scan: Outbound): string | null {
  return index.get(normLabel(scan.content)) ?? null
}

/** Label → every order it matches (one label can match two orders, SPEC E5). */
export function ordersByLabel(orders: Order[]): Map<string, Order[]> {
  const index = new Map<string, Order[]>()
  for (const o of orders) for (const l of new Set(labelsOf(o))) index.set(l, [...(index.get(l) ?? []), o])
  return index
}

/** Open scans whose label is this order's SN or one of its tracking numbers. */
export function scansFor(order: Order, scans: Outbound[]): Outbound[] {
  const labels = new Set(labelsOf(order))
  return scans.filter((s) => labels.has(normLabel(s.content)))
}

/** Scans that match no ongoing order (not synced yet, a return, a typo; SPEC §2.1). */
export function strayScans(orders: Order[], scans: Outbound[]): Outbound[] {
  const all = new Set(orders.flatMap(labelsOf))
  return scans.filter((s) => !all.has(normLabel(s.content)))
}

export interface PackageCoverage {
  /** The order SN itself was scanned (it can't say which package). */
  bySn: boolean
  /** Packages whose own tracking number was scanned. */
  scanned: number
  total: number
}

export function packageCoverage(order: Order, scans: Outbound[]): PackageCoverage {
  const scanned = new Set(scans.map((s) => normLabel(s.content)))
  const info = livePackages(order)
  return {
    bySn: scanned.has(normLabel(order.order_sn)),
    scanned: info.filter((i) => i.tracking_number && scanned.has(normLabel(i.tracking_number))).length,
    total: info.length,
  }
}

export type PackState = 'none' | 'partial' | 'packed'

/**
 * R4.1: an order is packed when one of its labels was scanned, except a split order (2+
 * packages), which is packed only when every package's tracking number was scanned; before
 * that it is *partly packed*. An SN scan alone never completes a split order.
 */
export function packState(order: Order, scans: Outbound[]): PackState {
  const scanned = new Set(scans.map((s) => normLabel(s.content)))
  if (!labelsOf(order).some((l) => scanned.has(l))) return 'none'
  if (livePackages(order).length < 2) return 'packed'
  const c = packageCoverage(order, scans)
  return c.scanned < c.total ? 'partial' : 'packed'
}

/** Order SNs that count as packed (R4.1). */
export function packedOrders(orders: Order[], scans: Outbound[]): Set<string> {
  return new Set(orders.filter((o) => packState(o, scans) === 'packed').map((o) => o.order_sn))
}

/** Order SNs that are partly packed split orders (R4.1). */
export function partlyPackedOrders(orders: Order[], scans: Outbound[]): Set<string> {
  return new Set(orders.filter((o) => packState(o, scans) === 'partial').map((o) => o.order_sn))
}

/**
 * How many ongoing orders a close of these scans would mark done (preview; the server
 * decides). The server completes every order matching a closed label, partly packed or not.
 */
export function ordersClosedBy(orders: Order[], scans: Outbound[]): number {
  return orders.filter((o) => scansFor(o, scans).length > 0).length
}

/**
 * Q45: a scan with no tags at all borrows its paired order's courier, so the courier chip
 * and *Close all "courier"* include it. Stored tags never change.
 */
export function effectiveTags(scan: Outbound, index: Map<string, Order[]>): { tags: string[]; fromOrder: boolean } {
  if (scan.tags?.length) return { tags: scan.tags, fromOrder: false }
  const courier = index.get(normLabel(scan.content))?.find((o) => o.shipping_carrier)?.shipping_carrier
  return courier ? { tags: [courier], fromOrder: true } : { tags: [], fromOrder: false }
}

/** F4: late = ship-by passed while the order is still ongoing. */
export function isLate(order: Order, now: Date = new Date()): boolean {
  return parseUtc(order.ship_by).getTime() < now.getTime()
}

/** What is left before [shipBy]: whole days, else whole hours, else minutes; null once passed. */
export function timeLeft(shipBy: string, now: Date = new Date()): { unit: 'days' | 'hours' | 'minutes'; count: number } | null {
  const ms = parseUtc(shipBy).getTime() - now.getTime()
  if (ms < 0) return null
  const minutes = Math.floor(ms / 60_000)
  if (minutes >= 24 * 60) return { unit: 'days', count: Math.floor(minutes / (24 * 60)) }
  if (minutes >= 60) return { unit: 'hours', count: Math.floor(minutes / 60) }
  return { unit: 'minutes', count: minutes }
}

/** The day [a] falls on, in the browser's zone (the console runs on the business clock). */
function sameDay(a: Date, b: Date): boolean {
  return a.getFullYear() === b.getFullYear() && a.getMonth() === b.getMonth() && a.getDate() === b.getDate()
}

/**
 * The *Came in after 17:00* chip (T19.3): the order became processable after the day's cut-off
 * (`after_cutoff`), and that day is still today. From the next day it is that day's work like
 * any other, so the chip goes.
 */
export function showsAfterCutoff(order: Order, now: Date = new Date()): boolean {
  const when = order.ready_at ?? order.first_seen_at
  return !!order.after_cutoff && !!when && sameDay(parseUtc(when), now)
}

export type Category = 'all' | 'instant' | 'regular'

function soundsUrgent(text: string | null | undefined): boolean {
  const words = (text ?? '').toLowerCase().replace(/[-_]+/g, ' ').replace(/\s+/g, ' ')
  return words.includes('instant') || words.includes('same day') || words.includes('sameday')
}

/**
 * "Instant / same day": the delivery option says so (Tokopedia, TikTok Shop: "Instant", "Same
 * day economy", "Same-day delivery", "Same Day 8 hours"), else the courier name does (Shopee:
 * "SPX Instant", "Anteraja Sameday"). Hyphens count as spaces (T18.9, MARKETPLACE_DELTA
 * round 8). Shopee orders have no delivery option, so they are classified as before.
 */
export function isInstant(order: Order): boolean {
  return soundsUrgent(order.delivery_option) || soundsUrgent(order.shipping_carrier)
}

/** The marketplaces people know, by the order's `platform`; anything else as it came. */
export const MARKETPLACE_NAMES: Record<string, string> = { shopee: 'Shopee', tokopedia: 'Tokopedia', tiktok_shop: 'TikTok Shop' }

export function marketplaceName(platform: string | null | undefined): string {
  return MARKETPLACE_NAMES[platform ?? ''] ?? platform ?? ''
}

export interface OrderFilter {
  category: Category
  courier: string | null
  /** Where the buyer ordered (`platform`); null = every marketplace. */
  platform?: string | null
  hideDone: boolean
  query: string
}

export function matchesFilter(
  order: Order,
  f: OrderFilter,
  ctx: { packed: Set<string>; ticked: Set<string>; picks: PickEntry[] },
): boolean {
  if (f.category === 'instant' && !isInstant(order)) return false
  if (f.category === 'regular' && isInstant(order)) return false
  if (f.courier && order.shipping_carrier !== f.courier) return false
  if (f.platform && order.platform !== f.platform) return false
  if (f.hideDone && (ctx.packed.has(order.order_sn) || ctx.ticked.has(order.order_sn))) return false
  const q = f.query.trim().toLowerCase()
  if (!q) return true
  const haystack = [
    order.order_sn,
    pickupCode(order) ?? '',
    order.owner_user ?? '',
    order.recipient_address?.name ?? '',
    ...(order.info ?? []).map((i) => i.tracking_number ?? ''),
    ...(order.item_list ?? []).flatMap((b) => [b.component_sku, b.component_name ?? '']),
    ...ctx.picks.filter((p) => p.order_sn === order.order_sn).flatMap((p) => [p.sku, p.item_name ?? '']),
  ]
  return haystack.some((text) => text.toLowerCase().includes(q))
}

/** v1 grouping: Ready to ship, then Processed (Retry ship counts as Processed), then the rest. */
export function statusGroup(order: Order): string {
  return order.status === 'RETRY_SHIP' ? 'PROCESSED' : order.status
}

const groupOrder = ['READY_TO_SHIP', 'PROCESSED']

/**
 * v1 grouping: Ready to ship, then Processed (Retry ship counts as Processed), then the rest.
 * Inside a group, packed orders go last (R3), then the soonest ship-by first.
 */
export function groupByStatus(orders: Order[], packed: Set<string> = new Set()): Array<{ status: string; orders: Order[] }> {
  const groups = new Map<string, Order[]>()
  for (const o of orders) {
    const key = statusGroup(o)
    groups.set(key, [...(groups.get(key) ?? []), o])
  }
  const rank = (s: string) => (groupOrder.includes(s) ? groupOrder.indexOf(s) : groupOrder.length)
  const sunk = (o: Order) => (packed.has(o.order_sn) ? 1 : 0)
  return [...groups.entries()]
    .sort(([a], [b]) => rank(a) - rank(b) || a.localeCompare(b))
    .map(([status, list]) => ({
      status,
      orders: [...list].sort((a, b) => sunk(a) - sunk(b) || a.ship_by.localeCompare(b.ship_by) || a.order_sn.localeCompare(b.order_sn)),
    }))
}

/** Left the shop, a return included: History holds these, closed or not (backend `LEFT_ORDER_STATUSES`). */
export const LEFT_STATUSES: readonly string[] = ['SHIPPED', 'TO_CONFIRM_RECEIVE', 'COMPLETED', 'TO_RETURN']

/** The Shopee statuses with an agreed label (V2_LOCALIZATION_DELTA LQ6, LQ10). */
export const KNOWN_STATUSES = [
  'READY_TO_SHIP',
  'PROCESSED',
  'SHIPPED',
  'COMPLETED',
  'CANCELLED',
  'UNPAID',
  'RETRY_SHIP',
  'TO_CONFIRM_RECEIVE',
  'IN_CANCEL',
  'TO_RETURN',
] as const

/** A Shopee status in words; a status not in the table is title-cased as it came ("New Status"). */
export function statusLabel(status: string): string {
  if ((KNOWN_STATUSES as readonly string[]).includes(status)) return tr(`order.status.${status as (typeof KNOWN_STATUSES)[number]}`)
  return status
    .toLowerCase()
    .split('_')
    .map((w) => w.charAt(0).toUpperCase() + w.slice(1))
    .join(' ')
}

/**
 * Scan counts per tag for the close review; untagged scans count under "No tag". [tagsOf]
 * lets the review count a borrowed courier (Q45, see [effectiveTags]).
 */
export function countByTag(scans: Outbound[], tagsOf: (s: Outbound) => string[] = (s) => s.tags ?? []): Array<{ tag: string; count: number }> {
  const counts = new Map<string, number>()
  for (const s of scans) {
    const own = tagsOf(s)
    for (const t of own.length ? own : [tr('order.noTag')]) counts.set(t, (counts.get(t) ?? 0) + 1)
  }
  return [...counts.entries()].sort(([a], [b]) => a.localeCompare(b)).map(([tag, count]) => ({ tag, count }))
}

export type SyncResult = Schemas['OrderSyncResponse']

/**
 * What *Sync orders* says (T19.1, P-288): one line per connection, and how bad it is. Shopee
 * failing is an error; only TikTok Shop / Tokopedia failing is a warning.
 */
export function syncMessage(r: SyncResult): { type: 'success' | 'warning' | 'error'; text: string } {
  const shopee = r.shopee === 'ok' ? tr('orders.sync.shopee.ok') : tr('orders.sync.shopee.failed', { error: shopeeError(r.shopee_error) })
  const tiktok = tr(`orders.sync.tiktok.${r.tiktok}` as Key)
  const type = r.shopee !== 'ok' ? 'error' : r.tiktok === 'failed' ? 'warning' : 'success'
  return { type, text: `${shopee} · ${tiktok}` }
}

function shopeeError(code: string | null | undefined): string {
  return code === 'shopee_reauth_required' ? tr('error.shopee_reauth_required') : tr('error.shopee_fetch_failed')
}
