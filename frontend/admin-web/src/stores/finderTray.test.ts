import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'

let meta: () => unknown
vi.mock('../api', () => ({ api: () => ({ get: async () => meta() }) }))
const { useFinderTray } = await import('./finderTray')

describe('finder tray store (T17.4, delta Q2)', () => {
  beforeEach(() => setActivePinia(createPinia()))

  it('starts collapsed with nothing selected; selecting opens the map', () => {
    const tray = useFinderTray()
    expect(tray.open).toBe(false)
    tray.select({ kind: 'item', sku: 'A' })
    expect(tray.open).toBe(true)
    expect(tray.selection).toEqual({ kind: 'item', sku: 'A' })
  })
  it('the head collapses it; a manual collapse sticks across selections', () => {
    const tray = useFinderTray()
    tray.select({ kind: 'item', sku: 'A' })
    tray.toggle()
    expect(tray.open).toBe(false)
    tray.select({ kind: 'item', sku: 'B' })
    expect(tray.open).toBe(false)
    expect(tray.selection).toMatchObject({ sku: 'B' })
  })
  it('opening by hand re-arms the default', () => {
    const tray = useFinderTray()
    tray.toggle() // open by hand
    tray.toggle() // collapse by hand
    tray.toggle() // open by hand again
    tray.select(null)
    tray.toggle()
    tray.toggle()
    expect(tray.manuallyCollapsed).toBe(false)
    tray.select({ kind: 'location', locations: ['203'], title: '203' })
    expect(tray.open).toBe(true)
  })
  it('the panel collapse is not a manual choice', () => {
    const tray = useFinderTray()
    tray.select({ kind: 'item', sku: 'A' })
    tray.collapseForPanel()
    expect(tray.open).toBe(false)
    expect(tray.manuallyCollapsed).toBe(false)
    tray.select({ kind: 'item', sku: 'B' })
    expect(tray.open).toBe(true)
  })
  it('the map switch comes from /meta; a failure leaves it off and retries later', async () => {
    const tray = useFinderTray()
    meta = () => { throw new Error('offline') }
    await tray.loadMeta()
    expect(tray.mapEnabled).toBe(false)
    meta = () => ({ features: { warehouse_map: true } })
    await tray.loadMeta()
    expect(tray.mapEnabled).toBe(true)
  })
})
