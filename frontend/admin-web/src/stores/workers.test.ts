import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'

const calls: string[] = []
const listing = [
  { username: 'ana', scope: 'client', language: 'id' },
  { username: 'bo', scope: 'client', language: 'id' },
  { username: 'root', scope: 'admin', language: 'en' },
]
const live = { on: () => () => {}, snapshot: () => {} }
vi.mock('./live', () => ({ useLive: () => live }))
vi.mock('../api', () => ({
  api: () => ({
    get: async (path: string) => {
      calls.push(`GET ${path}`)
      return listing
    },
    put: async (path: string, body: { language: string }) => {
      calls.push(`PUT ${path} ${JSON.stringify(body)}`)
      return { username: decodeURIComponent(path.split('/')[3] ?? ''), scope: 'client', language: body.language }
    },
  }),
}))
const { useWorkers } = await import('./workers')

describe('workers store', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    calls.length = 0
  })

  it("sets a worker's language with the admin endpoint and shows it on the row (T10.9, LQ18)", async () => {
    const workers = useWorkers()
    await workers.load()
    expect(workers.list.map((w) => w.username)).toEqual(['ana', 'bo'])
    await workers.setLanguage('bo', 'en')
    expect(calls).toEqual(['GET /admin/users', 'PUT /admin/users/bo/language {"language":"en"}'])
    expect(workers.list.map((w) => [w.username, w.language])).toEqual([
      ['ana', 'id'],
      ['bo', 'en'],
    ])
  })
})
