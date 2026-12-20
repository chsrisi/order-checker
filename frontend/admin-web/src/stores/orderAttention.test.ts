import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createApp, defineComponent, h, nextTick, reactive } from 'vue'
import { createPinia, setActivePinia } from 'pinia'

let frame: (data: unknown[]) => void = () => {}
const live = reactive({ state: 'offline', on: (_: string, fn: typeof frame) => (frame = fn) })
const calls: string[] = []
let answer: unknown = { issues: [], unmapped: [], warnings: [] }
vi.mock('./live', () => ({ useLive: () => live }))
vi.mock('../api', () => ({
  api: () => ({
    get: async (path: string) => {
      calls.push(path)
      return answer
    },
  }),
}))
const { useOrderAttention, platformName, RELOAD_GAP_MS } = await import('./orderAttention')
const { default: OrderAttention } = await import('../components/orders/OrderAttention.vue')

const issue = {
  source: 'tiktok',
  order_sn: '579000000000000001',
  reason: 'unknown_status',
  detail: 'PARTIALLY_SHIPPING',
  first_seen: '2026-12-12T03:00:00Z',
  last_seen: '2026-12-12T03:05:00Z',
  platform: 'tokopedia',
  stored: true,
}
const line = {
  order_sn: '579000000000000001',
  platform: 'tokopedia',
  listing_id: '1729582718312380001',
  sku: null,
  name: 'Kue · Big',
  quantity: 2,
}

describe('orders that need attention (T18.8)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    calls.length = 0
    answer = { issues: [], unmapped: [], warnings: [] }
    vi.useFakeTimers()
  })
  afterEach(() => vi.useRealTimers())

  it('loads at start and counts distinct orders', async () => {
    answer = { issues: [issue], unmapped: [line, { ...line, order_sn: '261212SHOPEE01', platform: 'shopee' }], warnings: [] }
    const a = useOrderAttention()
    a.start()
    await vi.runAllTimersAsync()
    expect(calls).toEqual(['/admin/order-issues'])
    expect(a.any).toBe(true)
    expect(a.orderCount).toBe(2)
  })

  it('reloads after order frames, at most every 10 s', async () => {
    const a = useOrderAttention()
    a.start()
    await vi.runAllTimersAsync()
    calls.length = 0
    frame([])
    frame([])
    frame([])
    await vi.advanceTimersByTimeAsync(RELOAD_GAP_MS)
    expect(calls).toEqual(['/admin/order-issues'])
  })

  it('names the marketplaces', () => {
    expect(platformName('tokopedia')).toBe('Tokopedia')
    expect(platformName(null, 'tiktok')).toBe('TikTok Shop / Tokopedia')
    expect(platformName('TIKTOK_SHOP_APP')).toBe('TIKTOK_SHOP_APP')
  })
})

describe('the banner and list', () => {
  let host: HTMLElement | null = null
  afterEach(() => host?.remove())

  async function mount() {
    host = document.createElement('div')
    document.body.append(host)
    createApp(defineComponent({ render: () => h(OrderAttention) }))
      .use(createPinia())
      .mount(host)
    for (let i = 0; i < 5; i++) await nextTick()
    await new Promise((r) => setTimeout(r))
    return host
  }

  it('shows nothing when all is well', async () => {
    answer = { issues: [], unmapped: [], warnings: [] }
    const el = await mount()
    expect(el.querySelector('[data-test="attention-banner"]')).toBeNull()
  })

  it('shows the banner, then the list with the long id as text', async () => {
    answer = { issues: [issue], unmapped: [line], warnings: [] }
    const el = await mount()
    expect(el.querySelector('[data-test="attention-banner"]')?.textContent).toContain('1 order')
    ;(el.querySelector('[data-test="attention-toggle"]') as HTMLButtonElement).click()
    for (let i = 0; i < 3; i++) await nextTick()
    expect(el.querySelector('[data-test="attention-issue"]')?.textContent).toContain('PARTIALLY_SHIPPING')
    expect(el.querySelector('[data-test="attention-unmapped"]')?.textContent).toContain('1729582718312380001')
  })

  it('shows a dev warning', async () => {
    answer = { issues: [], unmapped: [], warnings: [{ code: 'no_tokopedia_orders', days: 3, since: '2026-12-08T05:00:00Z' }] }
    const el = await mount()
    expect(el.querySelector('[data-test="attention-warning-no_tokopedia_orders"]')?.textContent).toContain('3 days')
    expect(el.querySelector('[data-test="attention-banner"]')).toBeNull()
  })
})
