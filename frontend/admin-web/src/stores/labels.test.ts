import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'

const calls: Array<[string, string, unknown]> = []
const answers = new Map<string, unknown>()
function answer(method: string, path: string) {
  const value = answers.get(`${method} ${path}`)
  if (value instanceof Error) throw value
  return value
}
vi.mock('../api', () => ({
  api: () => ({
    get: async (path: string) => {
      calls.push(['GET', path, undefined])
      return answer('GET', path)
    },
    post: async (path: string, body: unknown) => {
      calls.push(['POST', path, body])
      return answer('POST', path)
    },
    send: async (method: string, path: string, body: unknown) => {
      calls.push([method, path, body])
      return new Response('^XA^XZ', { headers: { 'Content-Disposition': 'attachment; filename="labels-item-item_small.zpl"' } })
    },
  }),
}))
const { useLabels } = await import('./labels')

const config = {
  types: [{ kind: 'item', name: 'Item', payload: '{sku}', presets: { access: '{sku}*{qty}*{uom}***' }, odd: 'blank' }],
  layouts: [
    { id: 'item_small', name: 'Item', kind: 'item', stock: 'small', elements: [{ kind: 'text', id: 'desc', x: 1, y: 1, w: 30, size: 4, format: '{desc}', enabled: true }] },
    { id: 'carton_big', name: 'Carton', kind: 'carton', stock: 'big', elements: [] },
  ],
  stocks: [
    { id: 'small', name: 'Small', label_w: 48, label_h: 25, columns: 2, column_gap: 4, left_offset: 0, media: 'thermal_transfer', queue: 'labels_small' },
    { id: 'big', name: 'Big', label_w: 100, label_h: 150, columns: 1, column_gap: 0, left_offset: 0, media: 'direct_thermal', queue: 'labels_big' },
  ],
  fields: {},
  printing: 'cups',
}
const preview = { rows: ['<svg/>'], row_w: 100, label_w: 48, label_h: 25, columns: 2, column_gap: 4, left_offset: 0, labels: 1, results: [], payload: '{sku}', ok: true }

describe('labels store (T22.5)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    calls.length = 0
    answers.clear()
    answers.set('GET /admin/labels/config', config)
    answers.set('GET /admin/labels/locations', [{ location: '203', cluster: 'L2 Cluster 1', skus: 3 }])
    answers.set('GET /admin/labels/queues', [{ stock: 'small', queue: 'labels_small', state: 'idle', detail: '' }])
    answers.set('POST /admin/labels/preview', preview)
    answers.set('POST /admin/labels/print', { mode: 'cups', job_id: 'labels_small-1', labels: 2 })
  })

  it('loads the configuration, locations and, when printing, the queues', async () => {
    const store = useLabels()
    await store.load()
    expect(store.layout).toBe('item_small')
    expect(store.locations).toHaveLength(1)
    expect(store.queues[0]?.state).toBe('idle')
    expect(store.currentStock?.id).toBe('small')
  })

  it('adds an item once and counts up when added again', async () => {
    const store = useLabels()
    store.add('A01_009', 'CH41')
    store.add('A01_009', 'CH41', 2)
    expect(store.entries).toHaveLength(1)
    expect(store.entries[0]?.count).toBe(3)
    expect(store.total).toBe(3)
    store.remove(store.entries[0]!.key)
    expect(store.entries).toEqual([])
  })

  it('previews only with something to draw, and keeps the newest answer', async () => {
    const store = useLabels()
    await store.load()
    await store.refreshPreview()
    expect(calls.filter(([, p]) => p === '/admin/labels/preview')).toHaveLength(0)
    store.add('A01_009')
    await store.refreshPreview()
    expect(store.preview?.ok).toBe(true)
    expect(calls.at(-1)?.[2]).toMatchObject({ kind: 'item', layout: 'item_small', items: [{ sku: 'A01_009', count: 1 }] })
  })

  it('shows a preview error instead of a stale preview', async () => {
    const store = useLabels()
    await store.load()
    store.add('A01_009')
    answers.set('POST /admin/labels/preview', new Error('labels_bad_request'))
    await store.refreshPreview()
    expect(store.previewError).toBe('labels_bad_request')
  })

  it('edits copies of the layout and stock, sent with the job, and resets them', async () => {
    const store = useLabels()
    await store.load()
    store.editSettings()
    store.layoutOverride!.elements[0]!.enabled = false
    store.stockOverride!.left_offset = 1.5
    expect(config.layouts[0]!.elements[0]!.enabled).toBe(true) // the loaded config is untouched
    expect(store.job.layout_override?.elements[0]?.enabled).toBe(false)
    expect(store.job.stock_override?.left_offset).toBe(1.5)
    store.resetSettings()
    expect(store.job.layout_override).toBeNull()
  })

  it('switching kind starts over with that kind’s default layout', async () => {
    const store = useLabels()
    await store.load()
    store.add('A01_009')
    store.payload = 'access'
    store.setKind('carton')
    expect(store.entries).toEqual([])
    expect(store.payload).toBeNull()
    expect(store.layout).toBe('carton_big')
  })

  it('prints with copies and downloads with the server’s file name', async () => {
    const store = useLabels()
    await store.load()
    store.add('A01_009', null, 2)
    const result = await store.print(3)
    expect(result.job_id).toBe('labels_small-1')
    expect(calls.find(([, p]) => p === '/admin/labels/print')?.[2]).toMatchObject({ copies: 3, items: [{ sku: 'A01_009', count: 2 }] })
    const file = await store.download('zpl')
    expect(file.name).toBe('labels-item-item_small.zpl')
    expect(calls.at(-1)?.[2]).toMatchObject({ format: 'zpl' })
  })
})
