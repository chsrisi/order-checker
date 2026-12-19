/**
 * Location ids and readable labels (T13.7, V2_STOCK_DELTA round 9, MQ11, P-89, P-90). The id
 * (`203`) is what is stored and sent; the label (*L2 Cluster 1*) comes from the warehouse layout
 * (`GET /v2/layout`). The same rules as the server's `domain/layout_data.py` and the app's.
 */

/** The part of `GET /v2/layout` the labels need (the route is v2-only, so not in the admin schema). */
export interface LayoutRegion {
  id: string
  kind: string
  name?: string | null
  locations?: string[]
  label?: string | null
  /** Where the name is drawn, in drawing units (the map only). */
  labelAt?: number[] | null
  /** Runs `[row, firstCol, lastCol]`, 1-based (the map only). */
  cells?: number[][]
}
/** Column and row edges in drawing units: column c spans `colX[c-1]..colX[c]` (T17.2, the map only). */
export interface LayoutGrid {
  colX: number[]
  rowY: number[]
}
export interface LayoutFloor {
  index: number
  name: string
  regions: LayoutRegion[]
  grid?: LayoutGrid
  /** Lines under cell `[row, col]` and right of `[col, row]` (the map only). */
  outlines?: { below: number[][]; right: number[][] }
}
export interface Layout {
  version: number
  locationRule: 'exact' | 'prefix'
  floors: LayoutFloor[]
}

/** Labels and locations compare trimmed, spaces collapsed, case ignored. */
export const norm = (text: string) => text.trim().split(/\s+/).join(' ').toLowerCase()

interface Entry {
  key: string
  location: string
  label: string
  /** The cluster's first location: what its label stands for when typed. */
  first: string
}

export interface LabelIndex {
  rule: 'exact' | 'prefix'
  /** Longest location first, so `prefix` finds the closest cluster. */
  entries: Entry[]
}

export function labelIndex(layout: Layout | null | undefined): LabelIndex | null {
  if (!layout) return null
  const entries: Entry[] = []
  for (const floor of layout.floors)
    for (const r of floor.regions)
      if (r.kind === 'cluster' && r.label)
        for (const location of r.locations ?? []) entries.push({ key: norm(location), location, label: r.label, first: r.locations![0]! })
  entries.sort((a, b) => b.key.length - a.key.length)
  return { rule: layout.locationRule === 'prefix' ? 'prefix' : 'exact', entries }
}

function entryFor(index: LabelIndex | null, location: string): Entry | undefined {
  if (!index || !location.trim()) return undefined
  const key = norm(location)
  return index.entries.find((e) => key === e.key || (index.rule === 'prefix' && key.startsWith(e.key)))
}

/** The label of a location, or null (no layout, unknown location). */
export function labelOf(location: string | null | undefined, index: LabelIndex | null): string | null {
  return location ? (entryFor(index, location)?.label ?? null) : null
}

/** "L2 Cluster 1 · 203" while people learn the names (MQ11b); the id alone when unlabelled. */
export function displayLocation(location: string, index: LabelIndex | null): string {
  const label = labelOf(location, index)
  return label ? `${label} · ${location}` : location
}

/** The app's joined form ("203, 210", the order line and finder `location`) shown per part. */
export function displayLocations(joined: string, index: LabelIndex | null): string {
  return joined
    .split(',')
    .map((part) => part.trim())
    .filter(Boolean)
    .map((part) => displayLocation(part, index))
    .join(', ')
}

/**
 * Typed text to a location id (MQ11c): an id wins, then a label (its cluster's first
 * location), else the text as typed. Without a layout the text passes through.
 */
export function locationFromInput(text: string, index: LabelIndex | null): string {
  const typed = text.trim()
  if (!index || !typed) return typed
  const key = norm(typed)
  const byId = index.entries.find((e) => e.key === key)
  if (byId) return byId.location
  const byLabel = index.entries.find((e) => norm(e.label) === key)
  return byLabel ? byLabel.first : typed
}
