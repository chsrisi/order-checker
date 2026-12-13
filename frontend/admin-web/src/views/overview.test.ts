import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createApp, defineComponent, h, nextTick, type App } from 'vue'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter, type Router } from 'vue-router'
import { NDialogProvider, NMessageProvider } from 'naive-ui'

/**
 * Step 20: the overviews and the new Dashboard (CONSOLE_ONBOARDING_SPEC §3, delta round 1). The
 * stores are fed from a mocked API and a silent live socket; the order store is set directly.
 */
const live = { on: () => () => {}, snapshot: () => {}, request: () => {}, state: 'connected' }
vi.mock('../stores/live', () => ({ useLive: () => live }))

const NOW = new Date(2026, 11, 13, 10, 0) // 10:00 local, the business clock
const iso = (d: Date) => d.toISOString()
const hours = (n: number) => new Date(NOW.getTime() + n * 3_600_000)

const responses: Record<string, unknown> = {}
function reset() {
  Object.assign(responses, {
    '/admin/order-issues': { issues: [], unmapped: [], warnings: [] },
    '/admin/tasks': [],
    '/meta': { app_env: 'production' },
    '/admin/devices': [],
    '/admin/users': [],
    '/admin/login-requests': [],
    '/admin/shopee-config/ip': { ip: null, undeclared_since: null },
    '/admin/stock/unrecorded': { days: 90, sold: 10, located: 8, unrecorded: [] },
  })
}
vi.mock('../api', () => ({
  api: () => ({
    get: async (path: string) => {
      const key = Object.keys(responses).find((k) => path === k || path.startsWith(`${k}?`))
      return key ? structuredClone(responses[key]) : []
    },
    post: async () => ({}),
  }),
}))

const order = (sn: string, shipBy: Date, extra: Record<string, unknown> = {}) => ({ order_sn: sn, ship_by: iso(shipBy), item_list: [], after_cutoff: false, ...extra })
const device = (id: string, status: string, online = true) => ({ id, status, online, reachable: online, enrolled_at: iso(NOW), has_update_token: false, label: id })

let app: App | undefined
let host: HTMLElement | undefined
beforeEach(() => {
  reset()
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(NOW)
})
afterEach(() => {
  app?.unmount()
  host?.remove()
  vi.useRealTimers()
})
const settle = async () => {
  for (let i = 0; i < 6; i++) await new Promise((r) => setTimeout(r, 0))
  await nextTick()
}

async function mount(view: string, setup?: () => Promise<void> | void, perms: string[] = ['console']): Promise<{ root: HTMLElement; router: Router }> {
  const pinia = createPinia()
  setActivePinia(pinia)
  const { useAccount } = await import('../stores/account')
  useAccount().permissions = new Set(perms)
  useAccount().loaded = true
  await setup?.()
  const View = (await import(`./${view}.vue`)).default
  const stub = { render: () => null }
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', name: 'host', component: View },
      { path: '/:rest(.*)*', component: stub },
    ],
  })
  await router.push('/')
  host = document.createElement('div')
  document.body.append(host)
  app = createApp(defineComponent({ render: () => h(NMessageProvider, () => h(NDialogProvider, () => h(View))) }))
  app.use(pinia).use(router).mount(host)
  await settle()
  return { root: host, router }
}
const q = (root: HTMLElement, test: string) => root.querySelector<HTMLElement>(`[data-test="${test}"]`)

describe('order counts (P-297)', () => {
  it('late = ship-by passed while ongoing; due today = later today; packed orders count for neither', async () => {
    const { orderCounts } = await import('../lib/overview')
    const orders = [
      order('A', hours(-1)), // late
      order('B', hours(5)), // due today (15:00)
      order('C', hours(20)), // tomorrow
      order('D', hours(-2)), // past, but packed
    ] as never[]
    const c = orderCounts(orders, new Set(['D']), [], NOW)
    expect([c.ongoing, c.late, c.dueToday, c.packed]).toEqual([4, 1, 1, 1])
  })
})

describe('the overview frame', () => {
  it('Order Checker: nothing to do reads calm; its pages listed with what they are for', async () => {
    const { root } = await mount('OverviewOcView')
    expect(q(root, 'overview-calm')?.textContent).toBe('Nothing needs you right now.')
    const pages = q(root, 'overview-pages')!.textContent!
    expect(pages).toContain('Orders')
    expect(pages).toContain('Tasks')
    expect(q(root, 'figure-ongoing')?.textContent).toContain('0')
  })

  it('Order Checker: a late order and a blocked task show, most urgent first, each with Open', async () => {
    responses['/admin/tasks'] = [{ id: 1, status: 'blocked', title: 'x' }]
    const { root, router } = await mount('OverviewOcView', async () => {
      const { useOrders } = await import('../stores/orders')
      useOrders().orders = [order('A', hours(-1)), order('B', hours(3), { shipping_carrier: 'SPX Instant' })] as never
    })
    const keys = [...root.querySelectorAll('[data-test^="alert-"]')].map((el) => el.getAttribute('data-test'))
    expect(keys).toEqual(['alert-blocked', 'alert-late'])
    expect(q(root, 'figure-late')?.className).toContain('warn')
    q(root, 'alert-blocked')!.querySelector('button')!.click()
    await settle()
    expect(router.currentRoute.value.fullPath).toBe('/tasks?status=blocked')
  })

  it('a number opens its page with the filter set (instant / same day)', async () => {
    const { root, router } = await mount('OverviewOcView')
    q(root, 'figure-instant')!.click()
    await settle()
    const { useOrdersBoard } = await import('../stores/ordersBoard')
    expect(useOrdersBoard().category).toBe('instant')
    expect(router.currentRoute.value.path).toBe('/orders')
  })

  it("Admin: the device grid moved here; a device waiting and Shopee's IP (with the permission)", async () => {
    responses['/admin/devices'] = [device('d1', 'active'), device('d2', 'pending', false)]
    responses['/admin/shopee-config/ip'] = { ip: '203.0.113.7', undeclared_since: iso(NOW) }
    const { root } = await mount(
      'OverviewAdminView',
      async () => {
        const { useShopeeIp } = await import('../stores/shopeeIp')
        await useShopeeIp().load()
      },
      ['console', 'shopee.ip'],
    )
    expect(q(root, 'device-grid')).not.toBeNull()
    const keys = [...root.querySelectorAll('[data-test^="alert-"]')].map((el) => el.getAttribute('data-test'))
    expect(keys).toEqual(['alert-ip', 'alert-pendingDevices'])
    expect(q(root, 'figure-online')?.textContent).toContain('1 of 2')
    // Administration only: no Dev page in its list
    expect(q(root, 'overview-pages')?.textContent).not.toContain('Logs')
  })

  it('WMS: the parts selling without a location first, then coverage', async () => {
    responses['/admin/stock/unrecorded'] = { days: 90, sold: 10, located: 7, unrecorded: [{ sku: 'SKU-1', item_name: 'Cake box', lines: 3, unlocated_qty: 4 }] }
    const { root } = await mount('OverviewWmsView')
    expect(q(root, 'wms-top')?.textContent).toContain('SKU-1')
    expect(q(root, 'figure-coverage')?.textContent).toContain('70 %')
    expect(q(root, 'alert-unrecorded')).not.toBeNull()
  })

  it('CRM: the parked note, no alerts, no numbers', async () => {
    const { root } = await mount('OverviewCrmView')
    expect(q(root, 'overview-note')?.textContent).toContain('CRM is parked')
    expect(q(root, 'overview-alerts')).toBeNull()
    expect(q(root, 'overview-figures')).toBeNull()
  })
})

describe('the Dashboard (T20.4)', () => {
  it("every app's alerts, most urgent first; one card per app opening its overview; no device grid", async () => {
    responses['/admin/tasks'] = [{ id: 1, status: 'blocked', title: 'x' }]
    responses['/admin/devices'] = [device('d2', 'pending', false)]
    const { root, router } = await mount('DashboardView', async () => {
      const { useOrders } = await import('../stores/orders')
      useOrders().orders = [order('A', hours(-1))] as never
    })
    const keys = [...root.querySelectorAll('[data-test^="alert-"]')].map((el) => el.getAttribute('data-test'))
    expect(keys).toEqual(['alert-blocked', 'alert-pendingDevices', 'alert-late'])
    expect(['oc', 'wms', 'crm', 'admin'].map((a) => !!q(root, `app-card-${a}`))).toEqual([true, true, true, true])
    expect(q(root, 'app-card-crm')?.textContent).toContain('parked')
    expect(q(root, 'app-card-oc')?.textContent).toContain('Late')
    expect(q(root, 'device-grid')).toBeNull()
    q(root, 'app-card-open-wms')!.click()
    await settle()
    expect(router.currentRoute.value.path).toBe('/overview/wms')
  })
})
