import { computed, type ComputedRef, type Ref } from 'vue'
import { t } from '../i18n'
import { useAccount } from '../stores/account'
import { useDevices } from '../stores/devices'
import { useOrderAttention, warningText } from '../stores/orderAttention'
import { useOrders } from '../stores/orders'
import { useOrdersBoard } from '../stores/ordersBoard'
import { useShopeeIp } from '../stores/shopeeIp'
import { useStock } from '../stores/stock'
import { useTasks } from '../stores/tasks'
import { useUnrecorded } from '../stores/unrecorded'
import { useWorkers } from '../stores/workers'
import { isInstant, isLate, progress, showsAfterCutoff, type Order, type PickEntry } from './orders'
import { parseUtc } from './time'
import type { AppKey } from '../nav'

/**
 * What each app's overview and the Dashboard show (step 20, CONSOLE_ONBOARDING_SPEC §3, P-295):
 * the alerts that need somebody now and the app's numbers, from the stores the pages already use
 * (live frames keep them current). One composable per app; the overview page shows all of an
 * app's, the Dashboard every app's alerts and each app's first numbers.
 */

/** Something that needs somebody now; lower `rank` is more urgent (the Dashboard's order). */
export interface Alert {
  key: string
  rank: number
  type: 'error' | 'warning' | 'info'
  text: string
  /** The button: where it is fixed. */
  to: string
  /** Set before going there (a filter the page keeps in its store). */
  before?: () => void
}

export interface Figure {
  key: string
  label: string
  value: string
  warn?: boolean
  to: string
  before?: () => void
}

export interface AppSignals {
  app: AppKey
  alerts: ComputedRef<Alert[]>
  figures: ComputedRef<Figure[]>
}

/** Same calendar day in the browser's zone (the console runs on the business clock, P-297). */
function sameDay(a: Date, b: Date): boolean {
  return a.getFullYear() === b.getFullYear() && a.getMonth() === b.getMonth() && a.getDate() === b.getDate()
}

/** P-297: late = ship-by passed while ongoing; due today = ship-by later today. */
export function orderCounts(orders: Order[], packed: Set<string>, picks: PickEntry[], now: Date) {
  const open = orders.filter((o) => !packed.has(o.order_sn))
  return {
    ongoing: orders.length,
    late: open.filter((o) => isLate(o, now)).length,
    dueToday: open.filter((o) => !isLate(o, now) && sameDay(parseUtc(o.ship_by), now)).length,
    instant: orders.filter(isInstant).length,
    afterCutoff: orders.filter((o) => showsAfterCutoff(o, now)).length,
    picking: open.filter((o) => progress(o, picks).state === 'partial').length,
    packed: packed.size,
  }
}

/** Order Checker (Operations). */
export function useOcSignals(now: Ref<Date>): AppSignals {
  const orders = useOrders()
  const attention = useOrderAttention()
  const tasks = useTasks()
  const board = useOrdersBoard()
  orders.start()
  attention.start()
  void tasks.load()

  const counts = computed(() => orderCounts(orders.orders, orders.packed, orders.picks, now.value))
  const alerts = computed<Alert[]>(() => {
    const out: Alert[] = attention.warnings.map((w) => ({ key: `warning-${w.code}`, rank: 1, type: 'error' as const, text: warningText(w), to: '/orders' }))
    const blocked = tasks.blockedCount
    if (blocked) out.push({ key: 'blocked', rank: 2, type: 'warning', text: t('dashboard.blockedTitle', { n: blocked }), to: '/tasks?status=blocked' })
    if (attention.any) out.push({ key: 'attention', rank: 3, type: 'warning', text: t('overview.oc.attention', { count: attention.orderCount }), to: '/orders' })
    if (counts.value.late) out.push({ key: 'late', rank: 4, type: 'warning', text: t('overview.oc.late', { count: counts.value.late }), to: '/orders' })
    return out
  })
  const all = () => board.clearFilters()
  const figures = computed<Figure[]>(() => {
    const c = counts.value
    return [
      { key: 'ongoing', label: t('overview.oc.ongoing'), value: String(c.ongoing), to: '/orders', before: all },
      { key: 'dueToday', label: t('overview.oc.dueToday'), value: String(c.dueToday), to: '/orders', before: all },
      { key: 'late', label: t('overview.oc.lateLabel'), value: String(c.late), warn: c.late > 0, to: '/orders', before: all },
      {
        key: 'instant',
        label: t('overview.oc.instant'),
        value: String(c.instant),
        to: '/orders',
        before: () => {
          board.clearFilters()
          board.category = 'instant'
        },
      },
      { key: 'afterCutoff', label: t('overview.oc.afterCutoff'), value: String(c.afterCutoff), to: '/orders', before: all },
      { key: 'picking', label: t('overview.oc.picking'), value: String(c.picking), to: '/orders', before: all },
      { key: 'packed', label: t('overview.oc.packed'), value: String(c.packed), to: '/orders', before: all },
    ]
  })
  return { app: 'oc', alerts, figures }
}

/** Admin (the Administration group only, delta Q7). */
export function useAdminSignals(): AppSignals {
  const devices = useDevices()
  const workers = useWorkers()
  const ip = useShopeeIp()
  const account = useAccount()
  void devices.load()
  void workers.load()

  const shown = computed(() => devices.list.filter((d) => d.status !== 'revoked'))
  const alerts = computed<Alert[]>(() => {
    const out: Alert[] = []
    const pending = shown.value.filter((d) => d.status === 'pending').length
    if (account.can('shopee.ip') && ip.refused) out.push({ key: 'ip', rank: 1, type: 'error', text: t('overview.admin.ipRefused', { ip: ip.status?.ip ?? '—' }), to: '/settings' })
    if (pending) out.push({ key: 'pendingDevices', rank: 2, type: 'warning', text: t('overview.admin.pendingDevices', { count: pending }), to: '/devices' })
    return out
  })
  const figures = computed<Figure[]>(() => [
    {
      key: 'online',
      label: t('overview.admin.devicesOnline'),
      value: t('overview.ofTotal', { n: shown.value.filter((d) => d.online).length, total: shown.value.length }),
      to: '/devices',
    },
    { key: 'workers', label: t('overview.admin.workers'), value: String(workers.list.length), to: '/workers' },
  ])
  return { app: 'admin', alerts, figures }
}

/** How many parts that sell have no location yet, listed first in WMS's overview. */
export const WMS_TOP = 5

/** WMS (Warehouse). */
export function useWmsSignals(): AppSignals & { unrecorded: ReturnType<typeof useUnrecorded> } {
  const stock = useStock()
  const unrecorded = useUnrecorded()
  stock.start()
  if (!unrecorded.coverage && !unrecorded.loading) void unrecorded.load()

  const toRecord = '/warehouse?tab=unrecorded'
  const alerts = computed<Alert[]>(() => {
    const n = unrecorded.coverage?.unrecorded.length ?? 0
    return n ? [{ key: 'unrecorded', rank: 5, type: 'info', text: t('overview.wms.unrecorded', { count: n }), to: toRecord }] : []
  })
  const figures = computed<Figure[]>(() => [
    {
      key: 'coverage',
      label: t('overview.wms.coverage'),
      value: unrecorded.share === null ? '—' : `${Math.round(unrecorded.share * 100)} %`,
      to: toRecord,
    },
    { key: 'toRecord', label: t('overview.wms.toRecord'), value: String(unrecorded.coverage?.unrecorded.length ?? '—'), to: toRecord },
    { key: 'items', label: t('overview.wms.items'), value: String(stock.items.filter((i) => i.total > 0).length), to: '/warehouse' },
  ])
  return { app: 'wms', alerts, figures, unrecorded }
}
