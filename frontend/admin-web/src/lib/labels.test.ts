import { describe, expect, it } from 'vitest'
import { applySavedNotes, buildJob, defaultLayout, layoutsFor, presetsFor, problemList, rowImage, settingsJson, totalLabels, typedFields, type Entry, type JobState, type LabelConfig } from './labels'
import { EDITABLE_FIELDS, changedFields } from './itemEdit'

const config = {
  types: [
    { kind: 'item', name: 'Item', payload: '{sku}', presets: { plain: '{sku}', access: '{sku}*{qty}*{uom}***' }, odd: 'blank' },
    { kind: 'carton', name: 'Carton', payload: '{sku}', presets: { plain: '{sku}' }, odd: 'blank' },
    { kind: 'location', name: 'Location', payload: '{location}', presets: {}, odd: 'blank' },
  ],
  layouts: [
    { id: 'item_small', name: 'Item', kind: 'item', stock: 'small', elements: [] },
    { id: 'item_big', name: 'Item big', kind: 'item', stock: 'big', elements: [] },
    { id: 'carton_small', name: 'Carton small', kind: 'carton', stock: 'small', elements: [] },
    { id: 'carton_big', name: 'Carton', kind: 'carton', stock: 'big', elements: [] },
    { id: 'location_big', name: 'Loc big', kind: 'location', stock: 'big', elements: [] },
  ],
  stocks: [],
  fields: {},
  printing: 'off',
} as unknown as LabelConfig

const entry = (subject: string, count = 1, values: Record<string, string> = {}): Entry => ({ key: subject, subject, caption: null, count, values })
const state = (over: Partial<JobState> = {}): JobState => ({
  kind: 'item',
  layout: 'item_small',
  payload: null,
  entries: [],
  numberCartons: false,
  layoutOverride: null,
  stockOverride: null,
  ...over,
})

describe('labels (T22.5)', () => {
  it('offers the layouts of a kind and prefers small for items, big for cartons (D6)', () => {
    expect(layoutsFor(config, 'item').map((l) => l.id)).toEqual(['item_small', 'item_big'])
    expect(defaultLayout(config, 'item')).toBe('item_small')
    expect(defaultLayout(config, 'carton')).toBe('carton_big')
    expect(defaultLayout(config, 'location')).toBe('location_big') // no small one: the first
    expect(defaultLayout(null, 'item')).toBe('')
  })

  it('lists the presets of a kind (D22: the Access format is one)', () => {
    expect(presetsFor(config, 'item')).toEqual([
      { name: 'plain', format: '{sku}' },
      { name: 'access', format: '{sku}*{qty}*{uom}***' },
    ])
    expect(presetsFor(config, 'location')).toEqual([])
  })

  it('builds an item job; empty typed values mean the item’s own', () => {
    const job = buildJob(state({ entries: [entry('A01_009', 3, { qty: '30', desc: '  ' })], payload: 'access' }))
    expect(job).toEqual({
      kind: 'item',
      layout: 'item_small',
      payload: 'access',
      layout_override: null,
      stock_override: null,
      items: [{ sku: 'A01_009', count: 3, values: { qty: '30' } }],
      locations: [],
    })
  })

  it('numbers cartons one label each, "carton n of m" (D4)', () => {
    const job = buildJob(state({ kind: 'carton', layout: 'carton_big', numberCartons: true, entries: [entry('G07_023', 3, { batch: 'B1' })] }))
    expect(job.items).toEqual([1, 2, 3].map((n) => ({ sku: 'G07_023', count: 1, values: { batch: 'B1', carton_no: String(n), carton_total: '3' } })))
    // Without numbering, or for item labels, one line with its count.
    expect(buildJob(state({ kind: 'carton', entries: [entry('G07_023', 3)] })).items).toHaveLength(1)
    expect(buildJob(state({ numberCartons: true, entries: [entry('A', 3)] })).items).toHaveLength(1)
  })

  it('builds a location job', () => {
    const job = buildJob(state({ kind: 'location', layout: 'location_big', entries: [entry('203', 2)] }))
    expect(job.locations).toEqual([{ location: '203', count: 2, values: {} }])
    expect(job.items).toEqual([])
  })

  it('counts labels and offers the values to type per kind', () => {
    expect(totalLabels([entry('a', 2), entry('b', 5)])).toBe(7)
    expect(typedFields('item')).toEqual(['desc', 'qty', 'note'])
    expect(typedFields('carton')).toEqual(['desc', 'qty', 'note'])
    expect(typedFields('location')).toEqual(['note'])
  })

  it('lists problems once each', () => {
    const r = { subject: 'G07_023', errors: ['unknown SKU'], warnings: ['desc: text cut'] }
    expect(problemList([r, r])).toEqual([
      { type: 'error', text: 'G07_023: unknown SKU' },
      { type: 'warning', text: 'G07_023: desc: text cut' },
    ])
  })

  it('downloads the edited settings as JSON', () => {
    expect(JSON.parse(settingsJson(null, null))).toEqual({ layout: null, stock: null })
  })
})

describe('item editing (T22.6)', () => {
  const item = { desc_label: 'CH41+TUTUP', item_name: 'CH41', uom: 'Pcs', category: null, qty_per_pack: 25, qty_per_box: '1000', whole_uom: null, whole_deno: null }

  it('edits the eight label fields and the label note only (D20, D41)', () => {
    expect([...EDITABLE_FIELDS]).toEqual(['desc_label', 'item_name', 'uom', 'category', 'qty_per_pack', 'qty_per_box', 'whole_uom', 'whole_deno', 'label_note'])
  })

  it('sends only what changed, trimmed; an emptied field clears', () => {
    expect(changedFields(item, { ...item })).toEqual({})
    expect(changedFields(item, { ...item, desc_label: '  CH41  tutup ', qty_per_pack: 30, uom: '' })).toEqual({
      desc_label: 'CH41 tutup',
      qty_per_pack: 30,
      uom: null,
    })
    expect(changedFields(item, { ...item, category: '   ' })).toEqual({})
  })
})

describe('rowImage', () => {
  const svg = '<svg xmlns="http://www.w3.org/2000/svg" width="103mm"><rect class="oc-label-outline" stroke="none"/><text>A &amp; B</text></svg>'
  it('is an SVG data URL holding the row as it came', () => {
    const url = rowImage(svg)
    expect(url.startsWith('data:image/svg+xml;charset=utf-8,')).toBe(true)
    expect(decodeURIComponent(url.split(',')[1] ?? '')).toBe(svg)
  })
  it('adds the outline style right after the opening tag when asked', () => {
    const body = decodeURIComponent(rowImage(svg, true).split(',')[1] ?? '')
    expect(body).toMatch(/^<svg [^>]*><style>\.oc-label-outline\{stroke:#999\}/)
    expect(body).toContain('<text>A &amp; B</text>')
  })
})


describe('the saved label note (D41)', () => {
  const line = (): Entry => ({ key: 'k', subject: 'A01_009', caption: null, count: 1, values: {} })
  const says = (saved_note: string | null) => [{ subject: 'A01_009', warnings: [], errors: [], saved_note }]
  const sent = (e: Entry) =>
    buildJob({ kind: 'item', layout: 'item_small', payload: null, entries: [e], numberCartons: false, layoutOverride: null, stockOverride: null }).items![0]!.values

  it('fills the box, follows an edit of the item, and can be cleared for one print', () => {
    const e = line()
    applySavedNotes([e], says('+tutup'))
    expect(sent(e)).toEqual({ note: '+tutup' })
    applySavedNotes([e], says('+tutup hitam'))
    expect(e.values.note).toBe('+tutup hitam')
    e.values.note = ''
    applySavedNotes([e], says('+tutup hitam'))
    expect(sent(e)).toEqual({ note: '' })
  })

  it('never replaces a note typed on the page', () => {
    const e = { ...line(), values: { note: 'promo' } }
    applySavedNotes([e], says('+tutup'))
    expect(sent(e)).toEqual({ note: 'promo' })
    expect(sent(line())).toEqual({})
  })
})
