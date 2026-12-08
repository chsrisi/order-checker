import { describe, expect, it } from 'vitest'
import type { Layout } from './locations'
import { boxToDrawing, cellAt, clusterFor, drawableFloors, fitScale, mapPlan, regionAt, regionWidth } from './floorMap'

const grid = { colX: [0, 10, 20, 30, 40], rowY: [0, 10, 20, 30] }
const outlines = { below: [], right: [] }
const layout = (rule: 'exact' | 'prefix'): Layout => ({
  version: 2,
  locationRule: rule,
  floors: [
    {
      index: 1,
      name: 'L1',
      grid,
      outlines,
      regions: [
        { id: 'L1-floor', kind: 'floor', cells: [[1, 1, 4], [2, 1, 4], [3, 1, 4]] },
        { id: 'L1-a', kind: 'cluster', name: 'A', label: 'L1 Cluster 1', locations: ['101'], cells: [[1, 1, 2]], labelAt: [10, 5] },
        { id: 'L1-lift', kind: 'lift', name: 'Lift', cells: [[3, 4, 4]] },
      ],
    },
    {
      index: 2,
      name: 'L2',
      grid,
      outlines,
      regions: [
        { id: 'L2-b', kind: 'cluster', name: 'B', label: 'L2 Cluster 1', locations: ['2', '20'], cells: [[1, 1, 1]] },
        { id: 'L2-c', kind: 'cluster', name: 'C', label: 'L2 Cluster 2', locations: ['203'], cells: [[2, 1, 1]] },
      ],
    },
  ],
})

describe('clusterFor (P-270)', () => {
  it('matches exactly, ignoring case and spaces, and not a partial value', () => {
    expect(clusterFor(layout('exact'), ' 101 ')?.region.id).toBe('L1-a')
    expect(clusterFor(layout('exact'), '1011')).toBeNull()
    expect(clusterFor(layout('exact'), '10')).toBeNull()
  })
  it('prefix: the longest location value the stock location starts with', () => {
    expect(clusterFor(layout('prefix'), '203-A')?.region.id).toBe('L2-c')
    expect(clusterFor(layout('prefix'), '20-B')?.region.id).toBe('L2-b') // "20" beats "2"
    expect(clusterFor(layout('prefix'), '9')).toBeNull()
  })
  it('no layout, no location, or a blank one is no cluster; a layout without a grid draws nothing', () => {
    expect(clusterFor(null, '101')).toBeNull()
    expect(clusterFor(layout('exact'), null)).toBeNull()
    expect(clusterFor(layout('exact'), '  ')).toBeNull()
    const bare: Layout = { version: 2, locationRule: 'exact', floors: [{ index: 1, name: 'L1', regions: [{ id: 'x', kind: 'cluster', locations: ['1'] }] }] }
    expect(drawableFloors(bare)).toEqual([])
    expect(clusterFor(bare, '1')).toBeNull()
  })
})

describe('mapPlan', () => {
  it('orders floors by stock, counts locations and lists what is on no cluster', () => {
    const plan = mapPlan(layout('exact'), [
      { location: '101', qty: 3 },
      { location: '203', qty: 10 },
      { location: '2', qty: 1 },
      { location: '999', qty: 5 },
    ])
    expect(plan.floors.map((f) => [f.floor.index, f.locations, f.qty])).toEqual([[2, 2, 11], [1, 1, 3]])
    expect([...plan.highlighted].sort()).toEqual(['L1-a', 'L2-b', 'L2-c'])
    expect(plan.notOnMap).toEqual(['999'])
  })
  it('ties go to the lower floor', () => {
    const plan = mapPlan(layout('exact'), [{ location: '203', qty: 2 }, { location: '101', qty: 2 }])
    expect(plan.floors.map((f) => f.floor.index)).toEqual([1, 2])
  })
  it('nothing located: no floors', () => {
    expect(mapPlan(layout('exact'), []).floors).toEqual([])
    expect(mapPlan(null, [{ location: '1', qty: 1 }]).notOnMap).toEqual(['1'])
  })
})

describe('regionAt', () => {
  const floor = drawableFloors(layout('exact'))[0]!
  it('finds the cell by its edges, the right edge belonging to the next cell', () => {
    expect(cellAt(floor, 5, 5)).toEqual([1, 1])
    expect(cellAt(floor, 10, 5)).toEqual([1, 2])
    expect(cellAt(floor, 39.9, 29.9)).toEqual([3, 4])
    expect(cellAt(floor, 40, 5)).toBeNull()
    expect(cellAt(floor, -1, 5)).toBeNull()
  })
  it('a cluster or landmark wins over the floor under it', () => {
    expect(regionAt(floor, 15, 5)?.id).toBe('L1-a') // the end of a run
    expect(regionAt(floor, 25, 5)?.id).toBe('L1-floor') // just past the run
    expect(regionAt(floor, 35, 25)?.id).toBe('L1-lift')
  })
  it('a region spans its leftmost to rightmost cell', () => {
    expect(regionWidth(floor, floor.regions[1]!)).toBe(20)
  })
})

describe('letterboxed map (desktop map at 25 % of the window)', () => {
  // A floor 1365 × 360 units, as Lantai 1, in a box flatter than it: the height decides.
  const view = { x: 0, y: 0, w: 1365, h: 360 }
  it('takes the tighter side as the scale', () => {
    expect(fitScale(1000, 100, 1365, 360)).toBeCloseTo(100 / 360) // height-bound
    expect(fitScale(1000, 1000, 1365, 360)).toBeCloseTo(1000 / 1365) // width-bound
    expect(fitScale(1000, 0, 1365, 360)).toBeCloseTo(1000 / 1365) // not laid out yet
  })
  it('maps a pixel to the drawing past the empty bands', () => {
    const s = 100 / 360
    const band = (1000 - 1365 * s) / 2 // empty left and right
    const centre = boxToDrawing(500, 50, 1000, 100, view) // the centre stays the centre
    expect(centre.x).toBeCloseTo(682.5)
    expect(centre.y).toBeCloseTo(180)
    const left = boxToDrawing(band, 0, 1000, 100, view)
    expect(left.x).toBeCloseTo(0)
    expect(left.y).toBeCloseTo(0)
    // Without the letterbox the same pixel would read as about 238 units in, not 0.
    expect((band / 1000) * 1365).toBeGreaterThan(200)
  })
  it('follows the zoomed view', () => {
    const zoomed = { x: 100, y: 50, w: 1365 / 2, h: 180 }
    const p = boxToDrawing(500, 50, 1000, 100, zoomed)
    expect(p.x).toBeCloseTo(100 + 1365 / 4)
    expect(p.y).toBeCloseTo(140)
  })
})
