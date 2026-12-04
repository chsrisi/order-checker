import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'

const calls: string[] = []
const live = { on: () => () => {}, snapshot: () => {} }
vi.mock('./live', () => ({ useLive: () => live }))
vi.mock('../api', () => ({
  api: () => ({
    post: async (path: string, body?: unknown) => {
      calls.push(`POST ${path}${body === undefined ? '' : ' ' + JSON.stringify(body)}`)
      return { order_sn: '260101A', owner_user: null, previous_owner: 'ana' }
    },
  }),
}))
const { useOrders } = await import('./orders')

describe('orders store: claims (T12.4)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    calls.length = 0
  })

  it('releases and reassigns with the admin endpoints, the SN as one path segment', async () => {
    const orders = useOrders()
    await orders.release('260101A')
    await orders.reassign('260101 B/1', 'bo')
    expect(calls).toEqual([
      'POST /admin/shopee/orders/260101A/release',
      'POST /admin/shopee/orders/260101%20B%2F1/reassign {"username":"bo"}',
    ])
  })
})
