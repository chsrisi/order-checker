import { afterEach, describe, expect, it, vi } from 'vitest'
import { createApp, defineComponent, h, nextTick, type App, type Component } from 'vue'
import { createPinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { NDialogProvider, NMessageProvider } from 'naive-ui'

/**
 * Frozen lists (docs/UX.md §1.3): on every console page with a list, the page's header, its
 * footer and the table's header row stay in place and only the rows scroll. The Stock tab came
 * first (#74, stockView.test.ts); these are the other pages and tabs.
 *
 * Desktop: the page is a filling FrozenPage, its table a flex-height table in the scrolling body
 * (Naive then keeps the header row and scrolls only the rows), *Load more* in the frozen footer.
 * Phone: cards, the header sticks.
 */
const tasks = [1, 2, 3].map((id) => ({
  id,
  type: 'count',
  status: 'open',
  assigned_to: id === 3 ? 'eko' : 'ani',
  assigned_name: id === 3 ? 'eko' : 'ani',
  created_at: '2026-12-12T08:00:00Z',
  created_by: 'admin',
  in_progress: false,
  lines: [{ sku: `S${id}`, location: '101', qty: 1 }],
}))
const answers: Record<string, unknown> = {
  '/admin/users': [{ username: 'ani', scope: 'worker', language: 'id' }],
  '/admin/devices': [
    { id: 'd1', status: 'active', online: true, reachable: false, has_update_token: true, enrolled_at: '2026-12-01T00:00:00Z', commands: [] },
    { id: 'd2', status: 'revoked', online: false, reachable: false, has_update_token: false, enrolled_at: '2026-12-01T00:00:00Z', commands: [] },
  ],
  '/admin/dev/accounts': [{ username: 'boss', scope: 'admin', language: 'id' }],
  '/admin/dev/logs': { entries: [{ cursor: 'c1', message: 'hello', level: 'INFO', timestamp: '2026-12-12T08:00:00Z' }], next: 'c2' },
  '/admin/tasks': tasks,
  '/admin/order-tasks': [],
  '/meta': { features: {} },
  '/admin/order-issues': { issues: [], unmapped: [], warnings: [] },
  '/admin/lookup': { orders: [], scans: [], day: null },
  '/admin/tasks/1': { ...tasks[0], stock_log: [], recorded_before: null, difference: null },
}
vi.mock('../api', () => ({
  api: () => ({
    get: async (path: string) => {
      if (path.startsWith('/admin/dev/audit'))
        return Array.from({ length: 50 }, (_, i) => ({ id: i + 1, at: '2026-12-12T08:00:00Z', actor: 'dev', action: 'x', ok: true }))
      return answers[path.split('?')[0]!] ?? []
    },
    page: async (path: string) =>
      path.startsWith('/admin/history/days') ? { items: [{ day: '2026-12-11', orders_done: 1, outbound: 1, tags: [] }], total: 9 } : { items: [], total: 0 },
    post: async () => ({ token: 't' }),
  }),
}))

let host: HTMLElement | undefined
let app: App | undefined
afterEach(() => {
  app?.unmount()
  host?.remove()
})

function width(mobile: boolean) {
  window.matchMedia = ((query: string) => ({ matches: mobile, media: query, addEventListener() {}, removeEventListener() {} })) as unknown as typeof window.matchMedia
}
const settle = async () => {
  for (let i = 0; i < 6; i++) await new Promise((r) => setTimeout(r, 0))
  await nextTick()
}

async function mount(view: Component, path = '/') {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', component: { render: () => null } },
      { path: '/tasks', name: 'tasks', component: { render: () => null } },
      { path: '/orders', name: 'orders', component: { render: () => null } },
    ],
  })
  await router.push(path)
  host = document.createElement('div')
  document.body.append(host)
  app = createApp(defineComponent({ render: () => h(NMessageProvider, () => h(NDialogProvider, () => h(view))) }))
  app.use(createPinia()).use(router).mount(host)
  await settle()
  return host
}

const page = (root: HTMLElement) => root.querySelector<HTMLElement>('[data-testid="frozen-page"]')!
/** The table sits in the scrolling body and keeps its own header row (flex-height). */
function expectFrozenTable(root: HTMLElement, testid: string) {
  const table = root.querySelector<HTMLElement>(`[data-testid="${testid}"]`)!
  expect(table, testid).not.toBeNull()
  expect(table.closest('.frozen-body')).not.toBeNull()
  expect(table.className).toContain('n-data-table--flex-height')
  expect(table.className).toContain('frozen-grow')
}

describe('frozen lists, desktop', () => {
  it.each([
    ['Workers', () => import('./WorkersView.vue'), 'workers-table'],
    ['Devices', () => import('./DevicesView.vue'), 'devices-table'],
    ['Accounts', () => import('./AccountsView.vue'), 'accounts-table'],
    ['Audit', () => import('./AuditView.vue'), 'audit-table'],
    ['Logs', () => import('./LogsView.vue'), 'logs-table'],
  ])('%s: the page fills the window, the table scrolls its rows under a fixed header row', async (_, load, testid) => {
    width(false)
    const root = await mount((await load()).default)
    expect(page(root).classList.contains('fill')).toBe(true)
    expect(page(root).querySelector(':scope > .frozen-head')).not.toBeNull()
    expectFrozenTable(root, testid)
  })

  it('Audit, Logs and Devices: Load more / Older / Show revoked sit in the frozen footer', async () => {
    width(false)
    const audit = await mount((await import('./AuditView.vue')).default)
    expect(audit.querySelector('.frozen-foot [data-testid="audit-more"]')).not.toBeNull()
    app!.unmount()
    host!.remove()
    const logs = await mount((await import('./LogsView.vue')).default)
    expect(logs.querySelector('.frozen-foot [data-testid="logs-older"]')).not.toBeNull()
    app!.unmount()
    host!.remove()
    const devices = await mount((await import('./DevicesView.vue')).default)
    expect(devices.querySelector('.frozen-foot')?.textContent).toContain('revoked')
  })

  it('Tasks, filtered: one flex-height table under the frozen filters', async () => {
    width(false)
    const root = await mount((await import('./TasksView.vue')).default, '/tasks?status=open')
    expect(page(root).classList.contains('fill')).toBe(true)
    expect(page(root).querySelector('.frozen-head .filters')).not.toBeNull()
    expectFrozenTable(root, 'tasks-table')
  })

  it('Tasks, by worker: every group table keeps its header row on top while its rows scroll', async () => {
    width(false)
    const root = await mount((await import('./TasksView.vue')).default, '/tasks')
    const tables = [...root.querySelectorAll<HTMLElement>('.group .n-data-table')]
    expect(tables.length).toBe(2) // ani, eko
    for (const table of tables) {
      expect(table.className).toContain('frozen-sticky-th')
      expect(table.closest('.frozen-body')).not.toBeNull()
    }
  })

  it('Orders: the page fills the window; History freezes its search and filters and keeps Load more in view', async () => {
    width(false)
    const root = await mount((await import('./OrdersView.vue')).default, '/orders?find=SPX1')
    expect(root.querySelector('[data-testid="orders-page"]')!.classList.contains('fill')).toBe(true)
    // the attention banner is in the frozen header, so it shortens the page instead of pushing it down
    expect(root.querySelector('[data-testid="orders-page"] > .frozen-head [data-test="order-attention"]')).not.toBeNull()
    const history = root.querySelector<HTMLElement>('[data-testid="history-page"]')!
    expect(history.classList.contains('nested')).toBe(true)
    expect(history.querySelector(':scope > .frozen-head .search')).not.toBeNull()
    expect(history.querySelector(':scope > .frozen-foot [data-testid="history-more"]')).not.toBeNull()
  })
})

describe('frozen lists, phone', () => {
  it('Workers: cards, the toolbar sticks', async () => {
    width(true)
    const root = await mount((await import('./WorkersView.vue')).default)
    expect(page(root).classList.contains('sticky')).toBe(true)
    expect(root.querySelector('.frozen-head .toolbar')).not.toBeNull()
    expect(root.querySelector('.n-data-table')).toBeNull()
  })

  it('Tasks, filtered: cards, not a sideways table whose header row would scroll away', async () => {
    width(true)
    const root = await mount((await import('./TasksView.vue')).default, '/tasks?status=open')
    expect(root.querySelectorAll('[data-testid="task-card"]').length).toBe(3)
    expect(root.querySelector('[data-testid="tasks-table"]')).toBeNull()
  })

  it("Tasks: a task opens in the console's tray, under the app bar (docs/UX.md §1.1)", async () => {
    width(true)
    const root = await mount((await import('./TasksView.vue')).default, '/tasks?status=open')
    root.querySelector<HTMLElement>('[data-testid="task-card"]')!.click()
    await settle()
    const tray = document.querySelector<HTMLElement>('[data-test="tray"]')!
    expect(tray, 'tray').not.toBeNull()
    expect(tray.style.top).toBe('var(--oc-bar-h)')
    expect(tray.querySelectorAll('[data-test="tray-close"]').length).toBe(1)
    // Not the full-width drawer, which covered the app bar too.
    expect(document.querySelector('.n-drawer')).toBeNull()
    tray.querySelector<HTMLElement>('[data-test="tray-close"]')!.click()
    await settle()
    expect(document.querySelector('[data-test="tray"]')).toBeNull()
  })

  it('Orders: the attention banner scrolls away; History has its header sticky', async () => {
    width(true)
    const root = await mount((await import('./OrdersView.vue')).default, '/orders?find=SPX1')
    const orders = root.querySelector<HTMLElement>('[data-testid="orders-page"]')!
    expect(orders.querySelector(':scope > .frozen-head')).toBeNull()
    expect(orders.querySelector(':scope > .frozen-body [data-test="order-attention"]')).not.toBeNull()
    expect(root.querySelector('[data-testid="history-page"]')!.classList.contains('sticky')).toBe(true)
  })
})

describe('Orders head on two rows (T19.5)', () => {
  it('desktop: title, search, type chips and Sync orders, then couriers, toggle and counts; the scans column the same', async () => {
    width(false)
    const root = await mount((await import('./OrdersView.vue')).default, '/orders')
    const head = root.querySelector<HTMLElement>('.phead')!
    const row1 = head.querySelector<HTMLElement>('[data-test="order-head-row1"]')!
    const row2 = head.querySelector<HTMLElement>('[data-test="order-head-row2"]')!
    expect(row1.textContent).toContain('Ongoing orders')
    expect(row1.querySelector('input')).not.toBeNull()
    expect(row1.textContent).toContain('Instant / same day')
    expect(row1.textContent).toContain('Sync orders')
    expect(row2.textContent).toContain('Hide packed & ticked')
    expect(row2.querySelector('[data-test="order-count"]')).not.toBeNull()
    // nothing else stacked under the two rows
    expect(head.querySelectorAll('[data-test="order-head"] > *').length).toBe(2)
    const scans1 = head.querySelector<HTMLElement>('[data-test="scan-head-row1"]')!
    expect(scans1.textContent).toContain('Outbound scans')
    expect(scans1.textContent).toContain('Export CSV')
    expect(head.querySelector('[data-test="scan-head-row2"]')).not.toBeNull()
  })

  it('phone: no title row (the tab names it); Sync orders sits in the first row', async () => {
    width(true)
    const root = await mount((await import('./OrdersView.vue')).default, '/orders')
    const row1 = root.querySelector<HTMLElement>('[data-testid="ongoing-page"] [data-test="order-head-row1"]')!
    expect(row1.textContent).toContain('Sync orders')
    expect(root.querySelector('[data-testid="ongoing-page"]')!.textContent).not.toContain('Ongoing orders')
  })
})
