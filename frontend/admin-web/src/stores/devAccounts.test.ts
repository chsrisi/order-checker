import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'

const calls: string[] = []
let pages: unknown[][] = []
const accounts = [
  { username: 'boss', scope: 'admin', language: 'id' },
  { username: 'maint', scope: 'dev', language: 'en' },
]
vi.mock('../api', () => ({
  api: () => ({
    get: async (path: string) => {
      calls.push(`GET ${path}`)
      return path.startsWith('/admin/dev/audit') ? (pages.shift() ?? []) : accounts
    },
    post: async (path: string, body: unknown) => {
      calls.push(`POST ${path} ${JSON.stringify(body)}`)
      return {}
    },
    delete: async (path: string) => {
      calls.push(`DELETE ${path}`)
    },
  }),
}))
const { useDevAccounts } = await import('./devAccounts')
const { passwordProblem } = await import('../lib/workers')

const rows = (from: number, n: number) => Array.from({ length: n }, (_, i) => ({ id: from - i, action: 'x', actor: 'cli', ok: true, at: '2026-12-04T00:00:00Z' }))

describe('dev accounts (T11.3)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    calls.length = 0
    pages = []
  })

  it('creates an admin and reloads, resets, removes', async () => {
    const store = useDevAccounts()
    await store.create('cara', 'a-long-enough-password')
    await store.resetPassword('boss', 'another-long-password')
    await store.remove('boss')
    expect(calls).toEqual([
      'POST /admin/dev/accounts {"username":"cara","password":"a-long-enough-password"}',
      'GET /admin/dev/accounts',
      'POST /admin/dev/accounts/boss/password {"password":"another-long-password"}',
      'DELETE /admin/dev/accounts/boss',
    ])
    expect(store.list.map((a) => a.username)).toEqual(['maint'])
  })

  it('pages the audit log back from the last row', async () => {
    pages = [rows(120, 50), rows(70, 3)]
    const store = useDevAccounts()
    await store.loadAudit()
    expect(store.auditEnd).toBe(false)
    await store.loadAudit(true)
    expect(calls).toEqual(['GET /admin/dev/audit?limit=50', 'GET /admin/dev/audit?limit=50&before=71'])
    expect(store.audit).toHaveLength(53)
    expect(store.auditEnd).toBe(true)
  })

  it('console passwords need the minimum length before sending', () => {
    expect(passwordProblem('short', 'short', 12)).toBe('At least 12 characters')
    expect(passwordProblem('a-long-enough-pw', 'a-long-enough-pw', 12)).toBeNull()
    expect(passwordProblem('x', 'x')).toBeNull() // workers: no minimum (unchanged)
  })
})
