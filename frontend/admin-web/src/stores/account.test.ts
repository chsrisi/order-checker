import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'

const calls: string[] = []
let answer: unknown = null
vi.mock('../api', () => ({
  api: () => ({
    get: async (path: string) => {
      calls.push(`GET ${path}`)
      if (answer instanceof Error) throw answer
      return answer
    },
  }),
}))
const { useAccount } = await import('./account')
const { visibleGroups } = await import('../nav')

describe('account permissions (T11.2, P-49)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    calls.length = 0
    answer = { username: 'boss', scope: 'admin', language: 'id', permissions: ['console', 'shopee.ip'] }
  })

  it('loads them from /admin/me', async () => {
    const account = useAccount()
    expect(account.can('shopee.ip')).toBe(false) // nothing assumed before loading
    await account.load()
    expect(calls).toEqual(['GET /admin/me'])
    expect(account.loaded).toBe(true)
    expect(account.can('shopee.ip')).toBe(true)
    expect(account.can('shopee.credentials')).toBe(false)
  })

  it('a failed load keeps what it had; clear forgets', async () => {
    const account = useAccount()
    await account.load()
    answer = new Error('offline')
    await account.load()
    expect(account.can('console')).toBe(true)
    account.clear()
    expect(account.loaded).toBe(false)
    expect(account.can('console')).toBe(false)
  })

  it('the menu leaves out pages the account may not open', () => {
    const names = (can: (p: string) => boolean) => visibleGroups(can).flatMap((g) => g.pages.map((p) => p.name))
    expect(names(() => true)).toContain('settings')
    expect(names(() => false)).not.toContain('settings')
    expect(names(() => false)).toContain('workers') // no permission needed beyond console
  })
})
