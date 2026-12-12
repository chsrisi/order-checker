import { afterEach, describe, expect, it, vi } from 'vitest'
import { createApp, defineComponent, h, nextTick, type App } from 'vue'
import { createPinia, setActivePinia } from 'pinia'
import { NDialogProvider, NMessageProvider } from 'naive-ui'
import type { Order } from '../../lib/orders'
import { formatClock } from '../../lib/time'

/**
 * T19.3: the card says when the order became processable (*Our order created*), the time alone
 * when it is today, and tags an order ready after the day's cut-off with that cut-off.
 */
vi.mock('../../api', () => ({
  api: () => ({ get: async (path: string) => (path === '/meta' ? { order_day_cutoff: '16:30' } : []), post: async () => ({}) }),
}))

let app: App | undefined
let host: HTMLElement | undefined
afterEach(() => {
  app?.unmount()
  host?.remove()
})
const settle = async () => {
  for (let i = 0; i < 4; i++) await new Promise((r) => setTimeout(r, 0))
  await nextTick()
}

const base: Order = { order_sn: '261212PDNA8H4T', platform: 'shopee', ship_by: '2026-12-14T01:45:00Z', status: 'READY_TO_SHIP', done: false, after_cutoff: false }

async function card(order: Order) {
  setActivePinia(createPinia())
  const OrderCard = (await import('./OrderCard.vue')).default
  host = document.createElement('div')
  document.body.append(host)
  app = createApp(
    defineComponent({ render: () => h(NMessageProvider, () => h(NDialogProvider, () => h(OrderCard, { order, picks: [], packed: false, ticked: false }))) }),
  )
  app.use(createPinia()).mount(host)
  await settle()
  return host
}

describe('order card: our order created', () => {
  it('shows the ready time, the time alone when today', async () => {
    const ready = new Date()
    ready.setHours(14, 5, 0, 0)
    const root = await card({ ...base, ready_at: ready.toISOString(), first_seen_at: new Date(ready.getTime() + 60_000).toISOString() })
    expect(root.querySelector('[data-test="order-created"]')?.textContent).toContain('Our order created 14:05')
    expect(root.querySelector('[data-test="after-cutoff"]')).toBeNull()
  })

  it('falls back to first seen, with the date when not today', async () => {
    const seen = '2026-11-03T03:20:00Z'
    const root = await card({ ...base, first_seen_at: seen })
    expect(root.querySelector('[data-test="order-created"]')?.textContent).toContain(`Our order created ${formatClock(seen)}`)
    expect(formatClock(seen)).toMatch(/Nov/)
  })

  it('nothing when the order has no times (stored before T19.3, not yet synced again)', async () => {
    const root = await card(base)
    expect(root.querySelector('[data-test="order-created"]')).toBeNull()
  })

  it("tags an order past the cut-off with the server's cut-off", async () => {
    const root = await card({ ...base, ready_at: '2026-12-12T10:29:59Z', after_cutoff: true })
    expect(root.querySelector('[data-test="after-cutoff"]')?.textContent?.trim()).toBe('After 16:30')
  })
})

describe('formatClock', () => {
  it('is HH:MM today and the short date otherwise', () => {
    const now = new Date(2026, 11, 12, 20, 0)
    expect(formatClock(new Date(2026, 11, 12, 9, 7).toISOString(), now)).toBe('09:07')
    expect(formatClock(new Date(2026, 11, 11, 18, 20).toISOString(), now, 'en')).toBe('11 Dec 18:20')
    expect(formatClock(null, now)).toBe('—')
  })
})
