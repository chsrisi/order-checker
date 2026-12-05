import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'

const calls: string[] = []
let answer: unknown
vi.mock('../api', () => ({
  api: () => ({
    get: async (path: string) => {
      calls.push(path)
      if (answer instanceof Error) throw answer
      return answer
    },
  }),
}))
const { formatShare, unrecordedCsv, useUnrecorded } = await import('./unrecorded')

const coverage = {
  days: 90,
  sold: 355,
  located: 30,
  unrecorded: [
    { sku: 'P3', item_name: 'Tepung, 1 kg', lines: 12, unlocated_qty: 0 },
    { sku: 'GHOST', item_name: null, lines: 1, unlocated_qty: 2 },
  ],
}

describe('parts to record (T13.2)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    calls.length = 0
    answer = coverage
  })

  it('loads the 90-day coverage from the admin endpoint', async () => {
    const list = useUnrecorded()
    expect(list.share).toBeNull()
    await list.load()
    expect(calls).toEqual(['/admin/stock/unrecorded?days=90'])
    expect(list.share).toBeCloseTo(30 / 355)
    expect(list.coverage?.unrecorded.map((p) => p.sku)).toEqual(['P3', 'GHOST'])
  })

  it('keeps the last answer when a reload fails', async () => {
    const list = useUnrecorded()
    await list.load()
    answer = new Error('offline')
    await list.load()
    expect(list.error).toBeInstanceOf(Error)
    expect(list.coverage?.sold).toBe(355)
    answer = coverage
    await list.load()
    expect(list.error).toBeNull()
  })

  it('has no share when nothing sold', async () => {
    answer = { days: 90, sold: 0, located: 0, unrecorded: [] }
    const list = useUnrecorded()
    await list.load()
    expect(list.share).toBeNull()
  })

  it('exports CSV with quoted names', () => {
    expect(unrecordedCsv(coverage.unrecorded)).toBe('sku,item_name,order_lines,unlocated_qty\r\nP3,"Tepung, 1 kg",12,0\r\nGHOST,,1,2\r\n')
  })

  it('formats the share per language', () => {
    expect(formatShare(30 / 355, 'en')).toBe('8.5%')
    expect(formatShare(30 / 355, 'id')).toBe('8,5%')
  })
})
