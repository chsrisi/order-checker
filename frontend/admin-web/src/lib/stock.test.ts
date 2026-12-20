import { describe, expect, it } from 'vitest'
import { changeText, defaultSince, describeChange, filterStock, itemsAt, matchLocation, ordersNeeding, reasonText, stockByItem, type StockChange, type StockFilter, type StockRow } from './stock'
import type { Order } from './orders'

const rows: StockRow[] = [
  { id: 1, sku: 'SKU-B', stock: 3, location: '203', item_name: 'Coaster' },
  { id: 2, sku: 'SKU-A', stock: 5, location: null, item_name: 'Mug' },
  { id: 3, sku: 'SKU-A', stock: 40, location: '201', item_name: 'Mug' },
  { id: 4, sku: 'SKU-C', stock: 0, location: '305', item_name: null },
]

const change = (over: Partial<StockChange>): StockChange => ({
  id: 1,
  timestamp: '2026-11-27T07:00:00Z',
  message: 'm',
  ...over,
})

describe('stock by item', () => {
  it('groups locations per item, located first, with a total', () => {
    const items = stockByItem(rows)
    expect(items.map((i) => i.sku)).toEqual(['SKU-A', 'SKU-B', 'SKU-C'])
    expect(items[0]).toEqual({
      sku: 'SKU-A',
      name: 'Mug',
      total: 45,
      locations: [
        { location: '201', qty: 40 },
        { location: null, qty: 5 },
      ],
    })
  })
})

describe('stock filter', () => {
  const items = stockByItem(rows)
  const none: StockFilter = { q: '', zero: false, noLocation: false, locations: [] }
  const skus = (f: Partial<typeof none>) => filterStock(items, { ...none, ...f }).map((i) => i.sku)

  it('searches SKU, name and location', () => {
    expect(skus({ q: 'mug' })).toEqual(['SKU-A'])
    expect(skus({ q: '20' })).toEqual(['SKU-A', 'SKU-B'])
    expect(skus({ q: ' sku-c ' })).toEqual(['SKU-C'])
  })

  it('finds a name by its words in any order, all of them needed', () => {
    const named = stockByItem([
      { id: 1, sku: 'T1', stock: 1, location: '203', item_name: 'Tepung Segitiga Biru 1kg' },
      { id: 2, sku: 'T2', stock: 1, location: '204', item_name: 'Tepung Cakra Kembar' },
    ])
    const found = (q: string) => filterStock(named, { ...none, q }).map((i) => i.sku)
    expect(found('biru  tepung')).toEqual(['T1'])
    expect(found('tepung')).toEqual(['T1', 'T2'])
    expect(found('tepung merah')).toEqual([])
    // Only the name is split: words are not mixed between the name, SKU and location.
    expect(found('cakra 204')).toEqual([])
  })

  it('applies the chips', () => {
    expect(skus({ zero: true })).toEqual(['SKU-C'])
    expect(skus({ noLocation: true })).toEqual(['SKU-A'])
    expect(skus({ locations: ['203'] })).toEqual(['SKU-B'])
    expect(skus({ locations: ['203', '201'] })).toEqual(['SKU-A', 'SKU-B']) // any of them (a cluster)
    expect(skus({ locations: [' 203 '] })).toEqual(['SKU-B']) // compared like the map's locations
  })
})

describe('orders needing an item', () => {
  it('sums each ongoing order’s component lines', () => {
    const orders = [
      { order_sn: 'O1', item_list: [{ component_sku: 'sku-a', quantity: 2 }, { component_sku: 'SKU-A', quantity: 1 }] },
      { order_sn: 'O2', item_list: [{ component_sku: 'SKU-B', quantity: 1 }] },
    ] as unknown as Order[]
    expect(ordersNeeding('SKU-A', orders)).toEqual([{ order_sn: 'O1', qty: 3 }])
  })
})

describe('change wording', () => {
  it('names the reason, with its order or location', () => {
    expect(reasonText(change({ reason: 'pick', order_sn: '2611ABC' }))).toBe('picked for order 2611ABC')
    expect(reasonText(change({ reason: 'pick_restore', order_sn: '2611ABC' }))).toBe('returned from order 2611ABC')
    expect(reasonText(change({ reason: 'pick' }))).toBe('picked')
    expect(reasonText(change({ reason: 'transfer_out', location: '201', ref_id: '203' }))).toBe('moved from 201 to 203')
    expect(reasonText(change({ reason: 'transfer_in', location: '203', ref_id: '201' }))).toBe('moved from 201 to 203')
    expect(reasonText(change({ reason: 'adjust_set', ref_type: 'task', ref_id: '7', task_id: 7 }))).toBe('counted for task #7')
    expect(reasonText(change({ reason: 'pick', task_id: 9 }))).toBe('picked for task #9')
    expect(reasonText(change({ reason: 'pick_restore', task_id: 9 }))).toBe('returned from task #9')
    expect(reasonText(change({ reason: 'task_cancel_keep', task_id: 9 }))).toBe('kept on cancelled task #9')
    expect(reasonText(change({ reason: 'mode_merge' }))).toBe('merged (single location)')
    expect(reasonText(change({ reason: null }))).toBe('older entry')
  })

  it('adds the place, once', () => {
    expect(describeChange(change({ reason: 'adjust_set', location: '201' }))).toBe('counted at 201')
    expect(describeChange(change({ reason: 'transfer_out', location: '201', ref_id: '203' }))).toBe('moved from 201 to 203')
    expect(describeChange(change({ reason: 'adjust_add' }))).toBe('received')
  })

  it('shows before → after, or the legacy message (F7)', () => {
    expect(changeText(change({ before: 40, after: 36 }))).toBe('40 → 36 (−4)')
    expect(changeText(change({ before: 0, after: 3 }))).toBe('0 → 3 (+3)')
    expect(changeText(change({ before: 3, after: 3 }))).toBe('3 → 3 (±0)')
    expect(changeText(change({ message: 'Stock set by eko' }))).toBe('Stock set by eko')
  })

  it('starts the range 7 days back (F6)', () => {
    expect(defaultSince(new Date('2026-11-27T12:00:00Z'))).toBe(new Date('2026-11-20T12:00:00Z').getTime())
  })
})

describe('location labels in stock (T13.7)', () => {
  const show = (l: string) => (l === '203' ? 'L2 Cluster 1 · 203' : l)
  const labelOf = (l: string) => (l === '203' ? 'L2 Cluster 1' : null)

  it('finds an item by its location label', () => {
    const items = stockByItem(rows)
    const none: StockFilter = { q: '', zero: false, noLocation: false, locations: [] }
    expect(filterStock(items, { ...none, q: 'cluster 1' }, labelOf).map((i) => i.sku)).toEqual(['SKU-B'])
    expect(filterStock(items, { ...none, q: 'cluster 1' }).map((i) => i.sku)).toEqual([]) // no layout
  })

  it('names locations by label in the change text', () => {
    expect(describeChange(change({ reason: 'adjust_set', location: '203' }), show)).toBe('counted at L2 Cluster 1 · 203')
    expect(reasonText(change({ reason: 'transfer_out', location: '201', ref_id: '203' }), show)).toBe('moved from 201 to L2 Cluster 1 · 203')
    expect(describeChange(change({ reason: 'adjust_set', location: '203' }))).toBe('counted at 203')
  })
})

describe('bin lookup and items at a location (T17.4, P-83)', () => {
  const rows = [
    { id: 1, sku: 'A', stock: 3, location: '203', item_name: 'Alpha' },
    { id: 2, sku: 'a', stock: 2, location: ' 203 ' },
    { id: 3, sku: 'B', stock: 0, location: '203' },
    { id: 4, sku: 'C', stock: 5, location: '210', item_name: 'Charlie' },
    { id: 5, sku: 'D', stock: 1, location: null },
  ]
  it('matchLocation names a location on record exactly, in its recorded spelling', () => {
    expect(matchLocation(rows, ' 203 ')).toBe('203')
    expect(matchLocation(rows, '20')).toBeNull()
    expect(matchLocation(rows, '')).toBeNull()
  })
  it('itemsAt sums per SKU across spellings, leaves rows at 0 out and takes several locations', () => {
    expect(itemsAt(rows, ['203'])).toEqual([{ sku: 'A', name: 'Alpha', qty: 5 }])
    expect(itemsAt(rows, ['203', '210']).map((l) => l.sku)).toEqual(['A', 'C'])
    expect(itemsAt(rows, ['999'])).toEqual([])
  })
})
