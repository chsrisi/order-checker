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
    expect(root.querySelector('[data-test="order-created"]')?.textContent).toContain('Created 14:05')
    expect(root.querySelector('[data-test="after-cutoff"]')).toBeNull()
  })

  it('falls back to first seen, with the date when not today', async () => {
    const seen = '2026-11-03T03:20:00Z'
    const root = await card({ ...base, first_seen_at: seen })
    expect(root.querySelector('[data-test="order-created"]')?.textContent).toContain(`Created ${formatClock(seen)}`)
    expect(formatClock(seen)).toMatch(/Nov/)
  })

  it('nothing when the order has no times (stored before T19.3, not yet synced again)', async () => {
    const root = await card(base)
    expect(root.querySelector('[data-test="order-created"]')).toBeNull()
  })

  it("tags an order that came in after today's cut-off, with the server's cut-off", async () => {
    const ready = new Date()
    ready.setHours(17, 29, 0, 0)
    const root = await card({ ...base, ready_at: ready.toISOString(), after_cutoff: true })
    expect(root.querySelector('[data-test="after-cutoff"]')?.textContent?.trim()).toBe('Came in after 16:30')
  })

  it('drops the tag on the next day: the order is then that day\'s work', async () => {
    const yesterday = new Date(Date.now() - 24 * 3600_000)
    yesterday.setHours(17, 29, 0, 0)
    const root = await card({ ...base, ready_at: yesterday.toISOString(), after_cutoff: true })
    expect(root.querySelector('[data-test="after-cutoff"]')).toBeNull()
    expect(root.querySelector('[data-test="order-created"]')).not.toBeNull()
  })

  it('first line: number, created, ship by and what is left', async () => {
    const shipBy = new Date(Date.now() + 2 * 24 * 3600_000 + 3600_000).toISOString()
    const root = await card({ ...base, ship_by: shipBy, first_seen_at: new Date().toISOString() })
    expect(root.querySelector('.line1 .sn')!.textContent).toBe('261212PDNA8H4T')
    const parts = [...root.querySelectorAll<HTMLElement>('.line1 .times > *')].map((e) => e.textContent!.trim())
    expect(parts[0]).toMatch(/^Created \d\d:\d\d$/)
    expect(parts[1]).toMatch(/^· ship by .* \(2 days\)$/)
    // the operator and the courier are on the second line, after the chips
    expect(root.querySelector('.line2')!.textContent).toContain('Unclaimed')
  })
})

describe('timeLeft', async () => {
  const { timeLeft } = await import('../../lib/orders')
  const now = new Date('2026-12-12T08:00:00Z')
  it('days, else hours, else minutes; nothing once passed', () => {
    expect(timeLeft('2026-12-14T09:00:00Z', now)).toEqual({ unit: 'days', count: 2 })
    expect(timeLeft('2026-12-13T07:59:00Z', now)).toEqual({ unit: 'hours', count: 23 })
    expect(timeLeft('2026-12-12T08:40:30Z', now)).toEqual({ unit: 'minutes', count: 40 })
    expect(timeLeft('2026-12-12T07:59:00Z', now)).toBeNull()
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
