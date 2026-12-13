import { beforeEach, describe, expect, it, vi } from 'vitest'
import { nextTick } from 'vue'
import { createPinia, setActivePinia } from 'pinia'
import type { Order, Outbound } from '../lib/orders'

vi.mock('../api', () => ({ api: () => ({}) }))
vi.mock('./live', () => ({ useLive: () => ({ on: () => {}, snapshot: () => {}, request: () => {} }) }))

const { useOrders } = await import('./orders')
const { useOrdersBoard } = await import('./ordersBoard')

const scan = (id: number): Outbound => ({ id, content: `L${id}`, tags: [], owner_user: 'eko', created_at: '2026-11-24T08:00:00Z', closed: false })

describe('orders board close review', () => {
  beforeEach(() => setActivePinia(createPinia()))

  it('keeps the reviewed scans when the selection vanishes under the dialog (F7)', async () => {
    const data = useOrders()
    const board = useOrdersBoard()
    data.scans = [scan(1), scan(2), scan(3)]
    await nextTick()
    board.toggleScan(1)
    board.openReview()

    data.scans = [scan(2), scan(3)] // scan 1 was closed elsewhere
    await nextTick()

    // The live scope has fallen back to every open scan; the review must not follow it.
    expect(board.toClose.map((s) => s.id)).toEqual([2, 3])
    expect(board.review?.scans.map((s) => s.id)).toEqual([1])
    expect(board.review?.scope).toBe('selected')
  })
})

const order = (sn: string, extra: Partial<Order> = {}): Order => ({ order_sn: sn, platform: 'shopee', ship_by: '2026-11-25T00:00:00Z', status: 'READY_TO_SHIP', done: false, after_cutoff: false, ...extra })

describe('orders board jump to an order (T15.2)', () => {
  beforeEach(() => {
    localStorage.clear()
    setActivePinia(createPinia())
  })

  it('reports an order that is not ongoing (OJ3)', () => {
    const board = useOrdersBoard()
    useOrders().orders = [order('A')]
    expect(board.reveal('B')).toEqual({ found: false, cleared: false })
    expect(board.focus).toBeNull()
  })

  it('leaves filters alone when the order is already shown', () => {
    const board = useOrdersBoard()
    useOrders().orders = [order('A', { shipping_carrier: 'SPX' }), order('B', { shipping_carrier: 'JNE' })]
    board.courier = 'SPX'
    expect(board.reveal('A')).toEqual({ found: true, cleared: false })
    expect(board.courier).toBe('SPX')
    expect(board.focus).toBe('A')
  })

  it('clears only the filters that hide the order (OJ1)', () => {
    const board = useOrdersBoard()
    const data = useOrders()
    data.orders = [order('A', { shipping_carrier: 'SPX' }), order('B', { shipping_carrier: 'JNE' })]
    data.ticked = new Set(['B'])
    board.courier = 'SPX'
    board.hideDone = true
    board.category = 'regular'
    board.query = 'zzz'
    expect(board.reveal('B')).toEqual({ found: true, cleared: true })
    expect(board.courier).toBeNull()
    expect(board.hideDone).toBe(false)
    expect(board.query).toBe('')
    expect(board.category).toBe('regular') // JNE is a regular courier: this filter did not hide it
    expect(board.filtered.map((o) => o.order_sn)).toContain('B')
  })

  it('opens the collapsed status group and the collapsed card', () => {
    const board = useOrdersBoard()
    const data = useOrders()
    const b = order('B', { status: 'PROCESSED' })
    data.orders = [order('A'), b]
    data.ticked = new Set(['B']) // ticked cards start collapsed
    board.toggleGroup('PROCESSED')
    expect(board.isOpen(b)).toBe(false)
    board.reveal('B')
    expect(board.collapsed.has('PROCESSED')).toBe(false)
    expect(board.isOpen(b)).toBe(true)
  })

  it('drops the tag chip in paired rows when none of its scans carries the tag', () => {
    const board = useOrdersBoard()
    const data = useOrders()
    board.mobile = false
    data.orders = [order('A')]
    board.tag = 'Morning'
    expect(board.reveal('A').cleared).toBe(true)
    expect(board.tag).toBeNull()
  })

  it('keeps the tag chip on the mobile tabs, where it filters scans only', () => {
    const board = useOrdersBoard()
    useOrders().orders = [order('A')]
    board.mobile = true
    board.tag = 'Morning'
    expect(board.reveal('A').cleared).toBe(false)
    expect(board.tag).toBe('Morning')
  })
})

describe('orders board marketplace filter (T18.9)', () => {
  beforeEach(() => setActivePinia(createPinia()))

  it('lists the marketplaces, filters by one, and a jump clears it when it hides the order', () => {
    const data = useOrders()
    const board = useOrdersBoard()
    data.orders = [order('S1'), order('579000000000000001', { platform: 'tokopedia' }), order('579000000000000002', { platform: 'tiktok_shop' })]
    expect(board.platforms).toEqual(['shopee', 'tiktok_shop', 'tokopedia'])
    board.platform = 'tokopedia'
    expect(board.filtered.map((o) => o.order_sn)).toEqual(['579000000000000001'])
    expect(board.filtersActive).toBe(true)
    expect(board.reveal('S1')).toEqual({ found: true, cleared: true })
    expect(board.platform).toBeNull()
    board.platform = 'shopee'
    board.clearFilters()
    expect(board.platform).toBeNull()
  })
})
