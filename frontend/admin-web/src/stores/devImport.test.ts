import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'

const calls: Array<[string, unknown]> = []
let answers: unknown[] = []
vi.mock('../api', () => ({
  api: () => ({
    post: async (path: string, body: unknown) => {
      calls.push([path, body])
      const next = answers.shift()
      if (next instanceof Error) throw next
      return next
    },
  }),
}))
const { canApply, useDevImport } = await import('./devImport')

const report = (over: Record<string, unknown> = {}) => ({
  import_id: 'abcdef0123456789',
  target: 'items',
  mode: 'update',
  applied: false,
  confirm_required: false,
  sheets: {},
  tables: {},
  errors: [],
  warnings: [],
  ...over,
})

describe('dev import (T11.6)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    calls.length = 0
  })

  it('offers Apply only for a clean dry run the server kept', () => {
    expect(canApply(report() as never)).toBe(true)
    expect(canApply(report({ errors: [{ code: 'unknown_sku', part: 'stocks', count: 1, values: ['X'] }] }) as never)).toBe(false)
    expect(canApply(report({ import_id: null }) as never)).toBe(false)
    expect(canApply(report({ applied: true }) as never)).toBe(false)
    expect(canApply(null)).toBe(false)
  })

  it('uploads the form, then applies that import with the typed confirmation', async () => {
    answers = [report({ mode: 'seed', confirm_required: true }), report({ applied: true, import_id: null })]
    const store = useDevImport()
    await store.upload(new File(['x'], 'master.xlsx'), 'items', 'seed')
    const [path, body] = calls[0]!
    const form = body as FormData
    expect(path).toBe('/admin/dev/imports')
    expect([form.get('target'), form.get('mode'), (form.get('file') as File).name]).toEqual(['items', 'seed', 'master.xlsx'])
    await store.apply('items')
    expect(calls[1]).toEqual(['/admin/dev/imports/abcdef0123456789/apply', { confirm: 'items' }])
    expect(store.report?.applied).toBe(true)
  })

  it('keeps the error text when the server refuses', async () => {
    answers = [new Error('boom')]
    const store = useDevImport()
    await store.upload(new File(['x'], 'a.xlsx'), 'items', 'update')
    expect(store.error).toBe('boom')
    expect(store.report).toBeNull()
  })
})
