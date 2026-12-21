import { afterEach, describe, expect, it, vi } from 'vitest'

/** T24.5: "Open routers" (UNIFIED_LOGIN_SPEC F5). */
const calls: { method: string; path: string }[] = []
const answer: unknown = { code: 'abc/def+', expires_in: 60, url: 'https://routers.example/sso' }
let fail: Error | null = null
vi.mock('../api', () => ({
  api: () => ({
    get: async (path: string) => {
      calls.push({ method: 'GET', path })
      if (fail) throw fail
      return { available: true }
    },
    post: async (path: string) => {
      calls.push({ method: 'POST', path })
      if (fail) throw fail
      return answer
    },
  }),
}))

const { handoffAddress, openRouters, routersAvailable } = await import('./routersHandoff')

afterEach(() => {
  calls.length = 0
  fail = null
})

function fakeTab() {
  return { opener: {} as unknown, location: { href: 'about:blank' }, close: vi.fn() }
}

describe('routers handoff', () => {
  it('puts the code in the fragment, encoded', () => {
    expect(handoffAddress({ code: 'a b/c', expires_in: 60, url: 'https://r.example/sso' })).toBe(
      'https://r.example/sso#code=a%20b%2Fc',
    )
  })

  it('asks the server whether to offer it, and says no when it cannot', async () => {
    expect(await routersAvailable()).toBe(true)
    expect(calls).toEqual([{ method: 'GET', path: '/auth/handoff' }])
    fail = new Error('down')
    expect(await routersAvailable()).toBe(false)
  })

  it('opens the tab before the request, cuts its opener, then navigates it', async () => {
    const tab = fakeTab()
    const open = vi.fn(() => {
      expect(calls).toEqual([]) // opened before any request (pop-up blockers)
      return tab as unknown as Window
    })
    await openRouters(open)
    expect(open).toHaveBeenCalledWith('', '_blank')
    expect(calls).toEqual([{ method: 'POST', path: '/auth/handoff' }])
    expect(tab.opener).toBeNull()
    expect(tab.location.href).toBe('https://routers.example/sso#code=abc%2Fdef%2B')
  })

  it('closes the tab and throws when the server refuses', async () => {
    const tab = fakeTab()
    fail = new Error('403')
    await expect(openRouters(() => tab as unknown as Window)).rejects.toThrow('403')
    expect(tab.close).toHaveBeenCalled()
    expect(tab.location.href).toBe('about:blank')
  })

  it('falls back to a noopener tab when the blank tab was blocked', async () => {
    const open = vi.fn<(url: string, target: string, features?: string) => Window | null>(() => null)
    await openRouters(open)
    expect(open).toHaveBeenLastCalledWith('https://routers.example/sso#code=abc%2Fdef%2B', '_blank', 'noopener,noreferrer')
  })
})
