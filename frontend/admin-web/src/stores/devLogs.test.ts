import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'

const calls: string[] = []
let pages: Array<{ entries: unknown[]; next: string | null }> = []
vi.mock('../api', () => ({
  api: () => ({
    get: async (path: string) => {
      calls.push(path)
      return pages.shift() ?? { entries: [], next: null }
    },
  }),
}))
const { logQuery, useDevLogs } = await import('./devLogs')

describe('dev logs (T11.5)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    calls.length = 0
  })

  it('sends only the filters that are set', () => {
    expect(logQuery({ level: null, logger: ' ', q: '', requestId: '' })).toBe('limit=200')
    expect(logQuery({ level: 'ERROR', logger: 'backend.services', q: 'boom', requestId: 'r1' }, '12:34')).toBe(
      'limit=200&level=ERROR&logger=backend.services&q=boom&request_id=r1&before=12%3A34',
    )
  })

  it('loads the newest page, then older ones from the cursor', async () => {
    pages = [
      { entries: [{ cursor: '1:20', message: 'b' }], next: '1:20' },
      { entries: [{ cursor: '1:0', message: 'a' }], next: null },
    ]
    const logs = useDevLogs()
    await logs.load()
    await logs.load(true)
    expect(calls).toEqual(['/admin/dev/logs?limit=200', '/admin/dev/logs?limit=200&before=1%3A20'])
    expect(logs.entries.map((e) => e.message)).toEqual(['b', 'a'])
    expect(logs.next).toBeNull()
  })
})
