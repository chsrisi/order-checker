import { norm, type Layout, type LayoutFloor, type LayoutRegion } from './locations'

/**
 * The map's logic (T17.2, P-270), without a DOM: which cluster a location is on, which floors an
 * item's stock touches, and which region is under a point. The same rules as the app's
 * `WarehouseLayout.kt` and the server's `domain/layout_data.py`: `exact` (equal) or `prefix` (the
 * longest location value the stock location starts with); locations compare trimmed, spaces
 * collapsed, case ignored.
 */

/** A floor with everything the drawing needs (a layout without a grid draws no map). */
export interface MapFloor extends LayoutFloor {
  grid: NonNullable<LayoutFloor['grid']>
  outlines: NonNullable<LayoutFloor['outlines']>
}

export interface ClusterHit {
  floor: MapFloor
  region: LayoutRegion
}

/** A floor that can be drawn. */
export function isDrawable(floor: LayoutFloor): floor is MapFloor {
  return !!floor.grid && floor.grid.colX.length > 1 && floor.grid.rowY.length > 1 && !!floor.outlines
}

export function drawableFloors(layout: Layout | null | undefined): MapFloor[] {
  return (layout?.floors ?? []).filter(isDrawable)
}

export function isCluster(region: LayoutRegion): boolean {
  return region.kind === 'cluster'
}

/** The cluster of a stock location, or null (no layout, no match). */
export function clusterFor(layout: Layout | null | undefined, location: string | null | undefined): ClusterHit | null {
  if (!layout || !location || !location.trim()) return null
  const key = norm(location)
  const prefix = layout.locationRule === 'prefix'
  let best: { len: number; hit: ClusterHit } | null = null
  for (const floor of drawableFloors(layout))
    for (const region of floor.regions)
      if (isCluster(region))
        for (const l of region.locations ?? []) {
          const k = norm(l)
          if (key === k || (prefix && key.startsWith(k))) if (!best || k.length > best.len) best = { len: k.length, hit: { floor, region } }
        }
  return best?.hit ?? null
}

export interface PlanLocation {
  location: string
  qty: number
}

export interface MapPlan {
  /** Floors with a highlighted cluster, most stock first, with how many locations each. */
  floors: Array<{ floor: MapFloor; locations: number; qty: number }>
  /** Cluster ids to highlight, on any floor (region ids are unique across floors). */
  highlighted: Set<string>
  /** Locations that are on no cluster (*not on the map*). */
  notOnMap: string[]
}

export function mapPlan(layout: Layout | null | undefined, locations: PlanLocation[]): MapPlan {
  const byFloor = new Map<number, { floor: MapFloor; locations: number; qty: number }>()
  const highlighted = new Set<string>()
  const notOnMap: string[] = []
  for (const l of locations) {
    const hit = clusterFor(layout, l.location)
    if (!hit) {
      notOnMap.push(l.location)
      continue
    }
    highlighted.add(hit.region.id)
    const entry = byFloor.get(hit.floor.index) ?? { floor: hit.floor, locations: 0, qty: 0 }
    entry.locations += 1
    entry.qty += l.qty
    byFloor.set(hit.floor.index, entry)
  }
  const floors = [...byFloor.values()].sort((a, b) => b.qty - a.qty || a.floor.index - b.floor.index)
  return { floors, highlighted, notOnMap }
}

/** The 1-based `[row, col]` under drawing coordinates, or null outside the grid. */
export function cellAt(floor: MapFloor, x: number, y: number): [number, number] | null {
  const col = floor.grid.colX.findIndex((v) => v > x)
  const row = floor.grid.rowY.findIndex((v) => v > y)
  if (col < 1 || row < 1) return null
  return [row, col]
}

export function regionContains(region: LayoutRegion, row: number, col: number): boolean {
  return (region.cells ?? []).some(([r, c0, c1]) => r === row && col >= c0! && col <= c1!)
}

/** The region under a point: a cluster or landmark before the floor. */
export function regionAt(floor: MapFloor, x: number, y: number): LayoutRegion | null {
  const cell = cellAt(floor, x, y)
  if (!cell) return null
  const found = floor.regions.filter((r) => regionContains(r, cell[0], cell[1]))
  return found.sort((a, b) => Number(a.kind === 'floor') - Number(b.kind === 'floor'))[0] ?? null
}

/** The width of a region in drawing units, from its leftmost to its rightmost cell. */
export function regionWidth(floor: MapFloor, region: LayoutRegion): number {
  const cells = region.cells ?? []
  if (!cells.length) return 0
  const left = Math.min(...cells.map((c) => c[1]!))
  const right = Math.max(...cells.map((c) => c[2]!))
  return floor.grid.colX[right]! - floor.grid.colX[left - 1]!
}

/** Two locations are the same when they compare equal after trimming, collapsing spaces, ignoring case. */
export function sameLocation(a: string | null | undefined, b: string | null | undefined): boolean {
  return !!a && !!b && norm(a) === norm(b)
}

/**
 * Screen pixels per drawing unit for a view of [viewW] × [viewH] drawing units shown in a box of
 * [boxW] × [boxH] pixels with `preserveAspectRatio="xMidYMid meet"` (the SVG default): the
 * tighter side decides. A box without a height yet (not laid out) uses the width.
 */
export function fitScale(boxW: number, boxH: number, viewW: number, viewH: number): number {
  const byWidth = boxW / viewW
  return boxH > 0 ? Math.min(byWidth, boxH / viewH) : byWidth
}

/**
 * A point in the box ([x], [y] pixels from its top left) as drawing coordinates, for a view
 * starting at [view].x / [view].y and [view].w × [view].h units, letterboxed and centred as the
 * browser draws it.
 */
export function boxToDrawing(
  x: number,
  y: number,
  boxW: number,
  boxH: number,
  view: { x: number; y: number; w: number; h: number },
): { x: number; y: number } {
  const s = fitScale(boxW, boxH, view.w, view.h)
  const offX = (boxW - view.w * s) / 2
  const offY = (boxH - view.h * s) / 2
  return { x: view.x + (x - offX) / s, y: view.y + (y - offY) / s }
}
