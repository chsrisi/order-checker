import type { Schemas } from '../api'

/**
 * The Labels page's pure parts (IMPLEMENTATION_PLAN T22.5; LABEL_PRINTING_DELTA): what a job
 * looks like on the wire, carton numbering, and the layouts and presets a label kind offers.
 */
export type LabelKind = 'item' | 'carton' | 'location'
export type LabelConfig = Schemas['LabelConfigResponse']
export type LabelLayout = Schemas['LabelLayout']
export type LabelStock = Schemas['LabelStock']
export type LabelElement = LabelLayout['elements'][number]
export type LabelJob = Schemas['LabelJob']
export type LabelPreview = Schemas['LabelPreviewResponse']

export const KINDS: LabelKind[] = ['item', 'carton', 'location']
export const MAX_LABELS = 1000

/** One line of the job: an item by SKU or a location, how many labels, values typed for it. */
export interface Entry {
  key: string
  subject: string
  caption: string | null
  count: number
  values: Record<string, string>
  /** The item's own note (D41), once the server has said; it starts as the typed value. */
  savedNote?: string
}

/** Fills the Note box with the item's saved note, and follows a change of it unless another note was
 *  typed. Cleared or changed there, it applies to this print only. */
export function applySavedNotes(entries: Entry[], results: LabelPreview['results']) {
  const saved = new Map(results.map((r) => [r.subject, r.saved_note ?? '']))
  for (const e of entries) {
    const note = saved.get(e.subject)
    if (note === undefined || note === e.savedNote) continue
    if ((e.values.note ?? '') === (e.savedNote ?? '')) e.values.note = note
    e.savedNote = note
  }
}

export interface JobState {
  kind: LabelKind
  layout: string
  payload: string | null
  entries: Entry[]
  numberCartons: boolean
  layoutOverride: LabelLayout | null
  stockOverride: LabelStock | null
}

export function layoutsFor(config: LabelConfig | null, kind: LabelKind): LabelLayout[] {
  return (config?.layouts ?? []).filter((l) => l.kind === kind)
}

/** The default layout of a kind: the first on the preferred stock (small for items and
 *  locations, big for cartons, LABEL_PRINTING_DELTA D6), else the first. */
export function defaultLayout(config: LabelConfig | null, kind: LabelKind): string {
  const list = layoutsFor(config, kind)
  const stock = kind === 'carton' ? 'big' : 'small'
  return (list.find((l) => l.stock === stock) ?? list[0])?.id ?? ''
}

/** The payload choices: the type's presets by name. */
export function presetsFor(config: LabelConfig | null, kind: LabelKind): Array<{ name: string; format: string }> {
  const type = config?.types.find((t) => t.kind === kind)
  return Object.entries(type?.presets ?? {}).map(([name, format]) => ({ name, format }))
}

export function totalLabels(entries: Entry[]): number {
  return entries.reduce((n, e) => n + e.count, 0)
}

/** Values without empty strings (an empty field on the page means "the item's own value"). */
function cleanValues(values: Record<string, string>): Record<string, string> {
  return Object.fromEntries(Object.entries(values).filter(([, v]) => v.trim() !== ''))
}

/** An item's values; a saved note that was cleared is sent empty, or the server would print it. */
function itemValues(e: Entry): Record<string, string> {
  const values = cleanValues(e.values)
  return e.savedNote && !values.note ? { ...values, note: '' } : values
}

/** Carton labels numbered "carton n of m": one label per carton, each with its number. */
function cartonLines(e: Entry): Array<{ count: number; values: Record<string, string> }> {
  const values = itemValues(e)
  return Array.from({ length: e.count }, (_, i) => ({
    count: 1,
    values: { ...values, carton_no: String(i + 1), carton_total: String(e.count) },
  }))
}

/** The request body for preview, render and print. */
export function buildJob(state: JobState): LabelJob {
  const base = {
    kind: state.kind,
    layout: state.layout,
    payload: state.payload,
    layout_override: state.layoutOverride,
    stock_override: state.stockOverride,
  }
  if (state.kind === 'location') {
    return {
      ...base,
      items: [],
      locations: state.entries.map((e) => ({ location: e.subject, count: e.count, values: cleanValues(e.values) })),
    }
  }
  const items = state.entries.flatMap((e) =>
    state.kind === 'carton' && state.numberCartons
      ? cartonLines(e).map((l) => ({ sku: e.subject, ...l }))
      : [{ sku: e.subject, count: e.count, values: itemValues(e) }],
  )
  return { ...base, items, locations: [] }
}

/** The per-entry values the page offers to type, by kind (the rest come from the item). */
export function typedFields(kind: LabelKind): string[] {
  if (kind === 'location') return ['note']
  // The carton's date is the print date, filled by the server (delta D28).
  if (kind === 'carton') return ['desc', 'qty', 'note']
  return ['desc', 'qty', 'note']
}

/** A deep copy, for editing a layout or stock without touching the loaded configuration. */
export function copy<T>(value: T): T {
  return JSON.parse(JSON.stringify(value)) as T
}

/** The JSON a maintainer commits to `backend/src/labels/` after adjusting a layout (P-305). */
export function settingsJson(layout: LabelLayout | null, stock: LabelStock | null): string {
  return JSON.stringify({ layout, stock }, null, 2) + '\n'
}

let counter = 0
export function entryKey(): string {
  counter += 1
  return `e${counter}`
}

/** The preview's errors and warnings, one line each, without repeats (carton numbering sends
 *  one entry per carton, so the same message comes back several times). */
export function problemList(
  results: Array<{ subject: string; errors: string[]; warnings: string[] }>,
): Array<{ type: 'error' | 'warning'; text: string }> {
  const out: Array<{ type: 'error' | 'warning'; text: string }> = []
  const seen = new Set<string>()
  const push = (type: 'error' | 'warning', text: string) => {
    if (seen.has(type + text)) return
    seen.add(type + text)
    out.push({ type, text })
  }
  for (const r of results) {
    for (const e of r.errors) push('error', `${r.subject}: ${e}`)
    for (const w of r.warnings) push('warning', `${r.subject}: ${w}`)
  }
  return out
}

/**
 * A server-drawn preview row as an image URL. Shown as `<img>`, never as markup in the page, so
 * nothing inside it can run (semgrep avoid-v-html). Outlines are drawn with `stroke="none"`;
 * `outlines` adds a style that shows them (label edges grey, elements blue).
 */
export function rowImage(svg: string, outlines = false): string {
  const style = outlines
    ? '<style>.oc-label-outline{stroke:#999}.oc-element-outline{stroke:#2080f0}</style>'
    : ''
  const body = style ? svg.replace(/(<svg\b[^>]*>)/, `$1${style}`) : svg
  return `data:image/svg+xml;charset=utf-8,${encodeURIComponent(body)}`
}
