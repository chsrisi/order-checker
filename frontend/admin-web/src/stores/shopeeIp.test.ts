import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { nextTick, reactive } from 'vue'

let push: (data: unknown[]) => void = () => {}
const fresh = () => reactive({ state: 'offline', on: (_: string, fn: typeof push) => (push = fn) })
let live = fresh()
const calls: string[] = []
let answer: unknown = { ip: null, undeclared_since: null, last_seen_at: null }
vi.mock('./live', () => ({ useLive: () => live }))
vi.mock('../api', () => ({
  api: () => ({
    get: async (path: string) => {
      calls.push(`GET ${path}`)
      if (answer instanceof Error) throw answer
      return answer
    },
  }),
}))
const { useShopeeIp } = await import('./shopeeIp')

const refused = { ip: '203.0.113.7', undeclared_since: '2026-12-04T01:00:00Z', last_seen_at: '2026-12-04T01:05:00Z' }

describe('Shopee IP status (T11.1)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    calls.length = 0
    live = fresh()
    sessionStorage.clear()
    answer = { ip: null, undeclared_since: null, last_seen_at: null }
  })

  it('loads the status from the admin endpoint', async () => {
    answer = refused
    const ip = useShopeeIp()
    await ip.load()
    expect(calls).toEqual(['GET /admin/shopee-config/ip'])
    expect(ip.refused).toBe(true)
    expect(ip.banner).toBe(true)
  })

  it('shows and hides the banner from shopee_ip_update frames', () => {
    const ip = useShopeeIp()
    push([refused])
    expect(ip.banner).toBe(true)
    push([{ ...refused, undeclared_since: null }])
    expect(ip.banner).toBe(false)
    expect(ip.status?.ip).toBe('203.0.113.7') // kept as "last seen"
  })

  it('dismissing hides this refusal for the tab, a new one shows again', () => {
    const ip = useShopeeIp()
    push([refused])
    ip.dismiss()
    expect(ip.banner).toBe(false)
    expect(ip.refused).toBe(true)

    setActivePinia(createPinia()) // a reload in the same tab
    const again = useShopeeIp()
    push([refused])
    expect(again.banner).toBe(false)

    push([{ ...refused, undeclared_since: '2026-12-05T01:00:00Z' }])
    expect(again.banner).toBe(true)
  })

  it('a failed load keeps the last value', async () => {
    const ip = useShopeeIp()
    push([refused])
    answer = new Error('offline')
    await ip.load()
    expect(ip.banner).toBe(true)
  })

  it('reloads on a reconnect after the first load', async () => {
    const ip = useShopeeIp()
    await ip.load()
    live.state = 'connected'
    await nextTick()
    expect(calls).toEqual(['GET /admin/shopee-config/ip', 'GET /admin/shopee-config/ip'])
  })
})
