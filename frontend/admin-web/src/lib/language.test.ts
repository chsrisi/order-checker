import { afterEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '../api/http'
import { currentLanguage, setLanguage } from '../i18n'

const calls: string[] = []
let reply: (body: { language: string }) => unknown = (body) => ({ username: 'admin', scope: 'admin', language: body.language })
vi.mock('../api', () => ({
  api: () => ({
    put: async (path: string, body: { language: string }) => {
      calls.push(`PUT ${path} ${JSON.stringify(body)}`)
      return reply(body)
    },
  }),
}))
const { saveMyLanguage } = await import('./language')

describe('saveMyLanguage (T10.9)', () => {
  afterEach(() => {
    calls.length = 0
    setLanguage('en')
    reply = (body) => ({ username: 'admin', scope: 'admin', language: body.language })
  })

  it('saves to the account, then switches', async () => {
    setLanguage('en')
    await saveMyLanguage('id')
    expect(calls).toEqual(['PUT /admin/me/language {"language":"id"}'])
    expect(currentLanguage()).toBe('id')
  })

  it('keeps the language when the save fails (P-42)', async () => {
    setLanguage('en')
    reply = () => {
      throw new ApiError(503, 'down')
    }
    await expect(saveMyLanguage('id')).rejects.toBeInstanceOf(ApiError)
    expect(currentLanguage()).toBe('en')
  })

  it('sends nothing when the language is already on', async () => {
    setLanguage('en')
    await saveMyLanguage('en')
    expect(calls).toEqual([])
  })

  it('keeps nothing in the browser (LQ20)', async () => {
    localStorage.clear()
    await saveMyLanguage('id')
    expect(localStorage.length).toBe(0)
  })
})
