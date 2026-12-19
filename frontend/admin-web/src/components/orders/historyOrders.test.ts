import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createApp, defineComponent, h, nextTick, type App } from 'vue'
import { createPinia } from 'pinia'
import type { Order, PickEntry } from '../../lib/orders'

/**
 * History by day: every order that left is on its day, one with no scan is flagged, and a row
 * opens a drawer with the order's items against what was picked for it.
 */
const closed: Order = {
  order_sn: '261210CLOSED01',
  platform: 'shopee',
  ship_by: '2026-12-10T05:00:00Z',
  status: 'PROCESSED',
  done: true,
  done_at: '2026-12-10T09:00:00Z',
  after_cutoff: false,
  item_list: [{ component_sku: 'SKU-A', component_name: 'Anchor', quantity: 2 }],
}
const shipped: Order = {
  order_sn: '261211SHIPPED1',
  platform: 'tiktok_shop',
  ship_by: '2026-12-11T05:00:00Z',
  status: 'SHIPPED',
  done: false,
  after_cutoff: false,
  owner_user: 'op',
  item_list: [
    { component_sku: 'SKU-A', component_name: 'Anchor', quantity: 2 },
    { component_sku: 'SKU-B', component_name: 'Bolt', quantity: 1 },
  ],
  info: [{ id: 1, tracking_number: 'TRK-1', logistics_status: 'IN_TRANSIT', live: true }],
}
const DAY = '2026-12-10'
const scan = { id: 7, content: closed.order_sn, owner_user: 'op', tags: [], created_at: '2026-12-10T08:00:00Z', closed: true, closed_at: '2026-12-10T09:00:00Z' }
const picks: PickEntry[] = [
  { id: 1, sku: 'SKU-A', qty: 2, order_sn: shipped.order_sn, timestamp: '2026-12-11T02:00:00Z', owner_user: 'op', item_name: 'Anchor' },
]
const asked: string[] = []

vi.mock('../../api', () => ({
  api: () => ({
    get: async (path: string) => {
      asked.push(path)
      if (path.startsWith('/admin/orders/')) return picks
      if (path === `/admin/history/days/${DAY}`) return { day: DAY, orders: [shipped, closed], scans: [scan] }
      if (path.startsWith('/admin/lookup')) return path.includes(shipped.order_sn) ? { orders: [shipped], scans: [], day: DAY } : { orders: [], scans: [], day: null }
      return []
    },
    page: async (path: string) =>
      path.startsWith('/admin/history/days')
        ? { items: [{ day: DAY, outbound: 1, orders_done: 2, orders_unscanned: 1, tags: [] }], total: 1 }
        : { items: [], total: 0 },
    post: async () => ({}),
  }),
}))

let app: App | undefined
let host: HTMLElement | undefined
beforeEach(() => {
  asked.length = 0
  vi.stubGlobal('matchMedia', (q: string) => ({ matches: false, media: q, addEventListener: () => {}, removeEventListener: () => {} }))
})
afterEach(() => {
  app?.unmount()
  host?.remove()
  vi.unstubAllGlobals()
})
const settle = async () => {
  for (let i = 0; i < 6; i++) await new Promise((r) => setTimeout(r, 0))
  await nextTick()
}

async function mountHistory(find?: string) {
  const OrderHistory = (await import('./OrderHistory.vue')).default
  host = document.createElement('div')
  document.body.append(host)
  app = createApp(defineComponent({ render: () => h(OrderHistory, { find }) }))
  app.use(createPinia()).mount(host)
  await settle()
  // Open the day.
  ;(host.querySelector('.day .head') as HTMLElement).click()
  await settle()
  return host
}

describe('history by day', () => {
  it('has only the By day view', async () => {
    const root = await mountHistory()
    expect([...root.querySelectorAll('input[type="radio"]')].map((r) => (r as HTMLInputElement).value)).toEqual(['days'])
  })

  it('lists an order that left unscanned, flagged, next to the scanned one', async () => {
    const root = await mountHistory()
    expect(root.querySelector('[data-test="day-unscanned"]')?.textContent).toContain('1 not scanned')
    const rows = [...root.querySelectorAll('[data-test="day-order-row"]')] as [Element, Element]
    expect(rows).toHaveLength(2)
    expect(rows[0].querySelector('[data-test="not-scanned"]')).not.toBeNull()
    expect(rows[0].querySelector('[data-test="left-unscanned"]')?.textContent).toContain('Shipped')
    expect(rows[1].querySelector('[data-test="not-scanned"]')).toBeNull()
  })

  it('a row opens the drawer with picked / ordered per item', async () => {
    const root = await mountHistory()
    ;(root.querySelector('[data-test="day-order-row"]') as HTMLElement).click()
    await settle()
    expect(asked).toContain(`/admin/orders/${shipped.order_sn}/picks`)
    const drawer = document.querySelector('[data-test="history-order-drawer"]') as HTMLElement
    // the order number is the tray's title (components/TrayPanel.vue)
    expect(document.querySelector('[data-test="tray"]')?.textContent).toContain(shipped.order_sn)
    expect(drawer.textContent).toContain('not closed')
    expect(drawer.textContent).toContain('TRK-1')
    const lines = [...drawer.querySelectorAll('[data-test="order-line"]')].map((l) => [
      l.textContent?.includes('Anchor') ? 'Anchor' : 'Bolt',
      l.querySelector('[data-test="order-line-qty"]')?.textContent?.trim(),
    ])
    expect(lines).toEqual([
      ['Anchor', '2 / 2'],
      ['Bolt', '0 / 1'],
    ])
  })

  it('a search from a link answers "did it leave?" too', async () => {
    const root = await mountHistory(shipped.order_sn)
    expect(root.querySelector('.answer')?.textContent).toContain(`${shipped.order_sn} has left: Shipped`)
  })
})
