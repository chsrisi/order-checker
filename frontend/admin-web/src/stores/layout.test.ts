import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { ApiError } from '../api/http'

const sent: Array<Record<string, string>> = []
let answer: () => Response | Error
vi.mock('../api', () => ({
  api: () => ({
    send: async (_m: string, _p: string, _b: unknown, headers: Record<string, string>) => {
      sent.push(headers)
      const a = answer()
      if (a instanceof Error) throw a
      return a
    },
  }),
}))
const { useLayout } = await import('./layout')

const body = { version: 2, locationRule: 'exact', floors: [{ index: 2, name: 'L2', regions: [{ id: 'L2-203', kind: 'cluster', locations: ['203'], label: 'L2 Cluster 1' }] }] }
const ok = (etag: string) => () => new Response(JSON.stringify(body), { headers: { ETag: etag, 'Content-Type': 'application/json' } })

describe('layout store (T13.7)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    sent.length = 0
  })

  it('loads once, then revalidates with the ETag and keeps it on 304', async () => {
    answer = ok('"v1"')
    const store = useLayout()
    await store.ensure(0)
    expect(store.index?.entries[0]?.label).toBe('L2 Cluster 1')
    expect(sent).toEqual([{}])

    await store.ensure(Date.now()) // fresh: no request
    expect(sent.length).toBe(1)

    answer = () => new ApiError(304, 'Not Modified')
    await store.ensure(Date.now() + 10 * 60_000)
    expect(sent[1]).toEqual({ 'If-None-Match': '"v1"' })
    expect(store.layout?.version).toBe(2)
  })

  it('without a layout the console shows ids', async () => {
    answer = () => new ApiError(404, 'No warehouse layout installed', 'layout_missing')
    const store = useLayout()
    await store.ensure()
    expect(store.index).toBeNull()
  })
})
