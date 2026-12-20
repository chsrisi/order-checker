import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createApp, defineComponent, h, nextTick, type App } from 'vue'
import { createPinia, type Pinia } from 'pinia'
import { NDialogProvider, NMessageProvider } from 'naive-ui'
import { ApiError } from '../api/http'

/**
 * The console Finder tray (T17.4, T17.5, delta Q1–Q5): the page at both widths, the head that
 * opens the map, the selection that drives the sidebar / panel and the highlight, and the
 * fallbacks without a layout or with the server's switch off.
 */
const grid = { colX: [0, 10, 20, 30], rowY: [0, 10, 20] }
const layoutBody = {
  version: 2,
  locationRule: 'exact',
  floors: [
    {
      index: 1, name: 'Lantai 1', grid, outlines: { below: [], right: [] },
      regions: [
        { id: 'L1-floor', kind: 'floor', cells: [[1, 1, 3], [2, 1, 3]] },
        { id: 'L1-a', kind: 'cluster', name: 'A', label: 'L1 Cluster 1', locations: ['101'], cells: [[1, 1, 1]], labelAt: [5, 5] },
      ],
    },
    {
      index: 2, name: 'Lantai 2', grid, outlines: { below: [], right: [] },
      regions: [
        { id: 'L2-floor', kind: 'floor', cells: [[1, 1, 3], [2, 1, 3]] },
        { id: 'L2-b', kind: 'cluster', name: 'B', label: 'L2 Cluster 1', locations: ['203'], cells: [[1, 2, 2]], labelAt: [15, 5] },
      ],
    },
  ],
}
let mapFlag = true
let layoutAnswer: () => Response | Error = () => new Response(JSON.stringify(layoutBody), { headers: { ETag: '"1"' } })
vi.mock('../api', () => ({
  api: () => ({
    get: async (path: string) => (path === '/meta' ? { features: { warehouse_map: mapFlag } } : []),
    page: async () => ({ items: [], total: 0 }),
    send: async () => {
      const answer = layoutAnswer()
      if (answer instanceof Error) throw answer
      return answer
    },
    post: async () => ({ token: 't' }),
    file: async () => ({ blob: new Blob(), name: 'x' }),
  }),
}))

const rows = [
  { id: 1, sku: 'A1', stock: 4, location: '101', item_name: 'Alpha' },
  { id: 2, sku: 'A1', stock: 6, location: '203', item_name: 'Alpha' },
  { id: 3, sku: 'B1', stock: 2, location: '203', item_name: 'Beta' },
  { id: 4, sku: 'C1', stock: 1, location: null, item_name: 'Gamma' },
]

let host: HTMLElement
let app: App
let pinia: Pinia
function width(mobile: boolean) {
  window.matchMedia = ((query: string) => ({ matches: mobile, media: query, addEventListener() {}, removeEventListener() {} })) as unknown as typeof window.matchMedia
}
async function mount() {
  const { useStock } = await import('../stores/stock')
  const view = (await import('./StockView.vue')).default
  pinia = createPinia()
  host = document.createElement('div')
  document.body.append(host)
  app = createApp(defineComponent({ render: () => h(NMessageProvider, () => h(NDialogProvider, () => h(view))) }))
  app.use(pinia)
  useStock(pinia).rows = rows
  useStock(pinia).loaded = true
  app.mount(host)
  await settle()
}
const settle = async () => {
  for (let i = 0; i < 6; i++) await new Promise((r) => setTimeout(r, 0))
  await nextTick()
}
const q = (sel: string) => host.querySelector<HTMLElement>(sel)

beforeEach(() => {
  mapFlag = true
  layoutAnswer = () => new Response(JSON.stringify(layoutBody), { headers: { ETag: '"1"' } })
})
afterEach(() => {
  app.unmount()
  host.remove()
})

describe('Stock & finder tray, desktop', () => {
  beforeEach(() => width(false))

  it('shows the head collapsed with no map; clicking it opens the map with a floor chip row', async () => {
    await mount()
    expect(q('[data-testid="map-head"]')).not.toBeNull()
    expect(q('[data-testid="floor-map"]')).toBeNull()
    q('[data-testid="map-head"]')!.click()
    await settle()
    expect(q('[data-testid="floor-map"]')).not.toBeNull()
    expect(q('[data-testid="tray-side"]')).toBeNull()
  })

  it('selecting an item opens the map on its floor, highlights its cluster and fills the sidebar', async () => {
    await mount()
    const { useFinderTray } = await import('../stores/finderTray')
    useFinderTray(pinia).select({ kind: 'item', sku: 'A1' })
    await settle()
    expect(q('[data-testid="tray-side"]')!.textContent).toContain('A1')
    // Most stock is on Lantai 2 (203): the map starts there, with chips for both floors.
    expect(q('[data-testid="floor-map"]')!.getAttribute('aria-label')).toContain('Lantai 2')
    expect(q('[data-testid="map-floor-1"]')).not.toBeNull()
    expect(q('[data-region="L2-b"]')!.getAttribute('aria-pressed')).toBe('true')
    expect(q('[data-testid="map-head"]')!.getAttribute('aria-expanded')).toBe('true')
  })

  it('a cluster tap lists the items stored there in the sidebar', async () => {
    await mount()
    const { useFinderTray } = await import('../stores/finderTray')
    useFinderTray(pinia).toggle() // open by hand, nothing selected
    await settle()
    q('[data-region="L1-a"]')!.dispatchEvent(new MouseEvent('click', { bubbles: true }))
    await settle()
    expect(useFinderTray(pinia).selection).toMatchObject({ kind: 'location', locations: ['101'] })
    expect(q('[data-testid="tray-side"]')!.textContent).toContain('A1')
    expect(q('[data-testid="tray-side"]')!.textContent).not.toContain('B1')
  })

  it('a search that is a location adds a bin row that opens its items', async () => {
    await mount()
    const input = host.querySelector<HTMLInputElement>('input')!
    input.value = '203'
    input.dispatchEvent(new Event('input', { bubbles: true }))
    await settle()
    const row = q('[data-testid="bin-row"]')!
    expect(row.textContent).toContain('203')
    expect(row.textContent).toContain('2') // two items
    row.click()
    await settle()
    const side = q('[data-testid="tray-side"]')!.textContent!
    expect(side).toContain('A1')
    expect(side).toContain('B1')
  })

  it('an item on no cluster says it is not on the map', async () => {
    await mount()
    const { useFinderTray } = await import('../stores/finderTray')
    const { useStock } = await import('../stores/stock')
    useStock(pinia).rows = [...rows, { id: 5, sku: 'Z9', stock: 3, location: '999', item_name: 'Zed' }]
    useFinderTray(pinia).select({ kind: 'item', sku: 'Z9' })
    await settle()
    expect(q('[data-testid="not-on-map"]')!.textContent).toContain('999')
  })

  it('a manual collapse sticks while the head text names the selection', async () => {
    await mount()
    const { useFinderTray } = await import('../stores/finderTray')
    const tray = useFinderTray(pinia)
    tray.select({ kind: 'item', sku: 'A1' })
    await settle()
    q('[data-testid="map-head"]')!.click()
    await settle()
    tray.select({ kind: 'item', sku: 'B1' })
    await settle()
    expect(q('[data-testid="floor-map"]')).toBeNull()
    expect(q('[data-testid="map-head"]')!.textContent).toContain('L2 Cluster 1')
  })
})

describe('Stock & finder tray, map interaction', () => {
  beforeEach(() => width(false))

  const svg = () => q('[data-testid="floor-map"]')!
  const wheel = (ctrlKey: boolean) => {
    const e = new WheelEvent('wheel', { bubbles: true, cancelable: true, deltaY: -100, ctrlKey })
    svg().dispatchEvent(e)
    return e
  }

  it('a live stock frame keeps the floor the user picked', async () => {
    await mount()
    const { useFinderTray } = await import('../stores/finderTray')
    const { useStock } = await import('../stores/stock')
    useFinderTray(pinia).select({ kind: 'item', sku: 'A1' })
    await settle()
    q('[data-testid="map-floor-1"]')!.click()
    await settle()
    expect(svg().getAttribute('aria-label')).toContain('Lantai 1')
    useStock(pinia).rows = rows.map((r) => ({ ...r })) // a stocks_update frame, same data
    await settle()
    expect(svg().getAttribute('aria-label')).toContain('Lantai 1')
    useFinderTray(pinia).select({ kind: 'item', sku: 'B1' }) // a new selection starts on its own floor
    await settle()
    expect(svg().getAttribute('aria-label')).toContain('Lantai 2')
  })

  it('at 1× the page scrolls over the map; zoomed in, the map takes the gestures', async () => {
    await mount()
    const { useFinderTray } = await import('../stores/finderTray')
    useFinderTray(pinia).toggle()
    await settle()
    expect(svg().style.touchAction).toBe('pan-y')
    expect(wheel(false).defaultPrevented).toBe(false) // plain wheel at 1×: the page scrolls
    expect(wheel(true).defaultPrevented).toBe(true) // Ctrl + wheel zooms
    await settle()
    expect(svg().style.touchAction).toBe('none')
    expect(wheel(false).defaultPrevented).toBe(true) // zoomed in: the wheel zooms
  })

  it('two fingers pinch-zoom the map, also at 1×', async () => {
    await mount()
    const { useFinderTray } = await import('../stores/finderTray')
    const tray = useFinderTray(pinia)
    tray.toggle()
    await settle()
    const finger = (type: string, pointerId: number, x: number) => {
      const e = new MouseEvent(type, { bubbles: true, clientX: x, clientY: 50 })
      Object.defineProperty(e, 'pointerId', { value: pointerId })
      svg().dispatchEvent(e)
    }
    expect(svg().getAttribute('viewBox')).toBe('0 0 30 20')
    finger('pointerdown', 1, 100)
    finger('pointerdown', 2, 200)
    finger('pointermove', 2, 300) // the fingers spread to twice the distance
    await settle()
    expect(svg().getAttribute('viewBox')!.split(' ').slice(2)).toEqual(['15', '10']) // 2×
    expect(svg().style.touchAction).toBe('none')
    finger('pointerup', 2, 300)
    finger('pointerup', 1, 100)
    // the next ordinary tap still selects
    const cluster = q('[data-region="L1-a"]')!
    finger('pointerdown', 3, 10)
    finger('pointerup', 3, 10)
    cluster.dispatchEvent(new MouseEvent('click', { bubbles: true }))
    await settle()
    expect(tray.selection).toMatchObject({ kind: 'location', locations: ['101'] })
  })
})

describe('Stock & finder page layout', () => {
  it('desktop Stock tab: the page fills the window, the table scrolls inside, the open map is a fixed strip', async () => {
    width(false)
    await mount()
    const { useFinderTray } = await import('../stores/finderTray')
    useFinderTray(pinia).select({ kind: 'item', sku: 'A1' })
    await settle()
    expect(q('[data-testid="stock-page"]')!.className).toContain('fill')
    // the table keeps its header and pagination while its body scrolls
    expect(q('[data-testid="stock-table"]')!.className).toContain('n-data-table--flex-height')
    expect(q('[data-testid="finder-map"]')!.className).toContain('fill')
  })

  it('desktop, the other tabs: the page still fills the window and each tab freezes its own header', async () => {
    width(false)
    await mount()
    for (const [label, testid, head] of [
      ['To record', 'unrecorded-page', '.toolbar'],
      ['Changes', 'changes-page', '.filters'],
    ] as const) {
      ;[...host.querySelectorAll<HTMLElement>('.n-tabs-tab')].find((t) => t.textContent?.includes(label))!.click()
      await settle()
      expect(q('[data-testid="stock-page"]')!.className).toContain('fill')
      const tab = q(`[data-testid="${testid}"]`)!
      expect(tab.classList.contains('fill') && tab.classList.contains('nested')).toBe(true)
      expect(tab.querySelector(`:scope > .frozen-head ${head}`)).not.toBeNull()
    }
  })

  it('phone: no fill, the toolbar is the sticky one', async () => {
    width(true)
    await mount()
    expect(q('[data-testid="stock-page"]')!.className).not.toContain('fill')
    expect(q('[data-testid="stock-toolbar"]')).not.toBeNull()
    expect(q('[data-testid="finder-map"]')!.className).not.toContain('fill')
    // the tray's own class must not also land on the page (a panel class once made the page a fixed box)
    const { useFinderTray } = await import('../stores/finderTray')
    useFinderTray(pinia).select({ kind: 'item', sku: 'A1' })
    await settle()
    const page = q('[data-testid="stock-page"]')!.classList
    for (const cls of q('[data-test="tray"]')!.classList) expect(page.contains(cls)).toBe(false)
  })
})

describe('Stock & finder: a location selection is the location filter (delta round 5)', () => {
  beforeEach(() => width(false))

  const count = () => [...host.querySelectorAll('.n-text')].map((e) => e.textContent ?? '').find((x) => /\d+ (dari|of) \d+/.test(x))
  const sideClose = () => q('[data-testid="tray-side"] button')!
  const cluster = (id: string) => q(`[data-region="${id}"]`)!.dispatchEvent(new MouseEvent('click', { bubbles: true }))

  it('a cluster click filters the table; the same cluster again clears both', async () => {
    await mount()
    const { useFinderTray } = await import('../stores/finderTray')
    const tray = useFinderTray(pinia)
    tray.toggle()
    await settle()
    expect(count()).toMatch(/^3 /)
    cluster('L1-a')
    await settle()
    expect(tray.selection).toMatchObject({ kind: 'location', locations: ['101'] })
    expect(count()).toMatch(/^1 /) // only A1 is stored at 101
    expect(q('[data-testid="location-filter"]')!.textContent).toContain('101')
    cluster('L1-a')
    await settle()
    expect(tray.selection).toBeNull()
    expect(count()).toMatch(/^3 /)
  })

  it('clearing the selection stays on the floor that was showing', async () => {
    await mount()
    const { useFinderTray } = await import('../stores/finderTray')
    const tray = useFinderTray(pinia)
    tray.toggle()
    await settle()
    q('[data-testid="floor-map"]') // opened on Lantai 1 (nothing selected)
    ;[...host.querySelectorAll('button')].find((b) => b.textContent?.trim() === 'Lantai 2')!.click()
    await settle()
    cluster('L2-b') // 203, on Lantai 2
    await settle()
    expect(q('[data-testid="floor-map"]')!.getAttribute('aria-label')).toContain('Lantai 2')
    cluster('L2-b') // the same cluster again clears the selection and the filter
    await settle()
    expect(tray.selection).toBeNull()
    expect(q('[data-testid="floor-map"]')!.getAttribute('aria-label')).toContain('Lantai 2')
  })

  it('an item opened from the filtered table keeps the filter; its ✕ goes back to the location, the next ✕ clears both', async () => {
    await mount()
    const { useFinderTray } = await import('../stores/finderTray')
    const tray = useFinderTray(pinia)
    tray.toggle()
    await settle()
    cluster('L1-a')
    await settle()
    q('[data-testid="stock-table"] tbody tr')!.click()
    await settle()
    expect(tray.selection).toMatchObject({ kind: 'item', sku: 'A1' })
    expect(count()).toMatch(/^1 /)
    sideClose().click()
    await settle()
    expect(tray.selection).toMatchObject({ kind: 'location', locations: ['101'], title: 'L1 Cluster 1' })
    sideClose().click()
    await settle()
    expect(tray.selection).toBeNull()
    expect(count()).toMatch(/^3 /)
  })

  it('the bin row selects the location like a cluster: filter set, search cleared', async () => {
    await mount()
    const input = host.querySelector<HTMLInputElement>('[data-testid="stock-toolbar"] input')!
    input.value = '203'
    input.dispatchEvent(new Event('input', { bubbles: true }))
    await settle()
    q('[data-testid="bin-row"]')!.click()
    await settle()
    expect(input.value).toBe('')
    expect(count()).toMatch(/^2 /) // A1 and B1 at 203
    expect(q('[data-testid="location-filter"]')!.textContent).toContain('203')
  })
})

describe('Stock & finder: matches hidden by the filters', () => {
  beforeEach(() => width(false))
  const search = async (text: string) => {
    const input = host.querySelector<HTMLInputElement>('[data-testid="stock-toolbar"] input')!
    input.value = text
    input.dispatchEvent(new Event('input', { bubbles: true }))
    await settle()
  }
  const shownSkus = () => [...host.querySelectorAll('[data-testid="stock-table"] tbody tr td:first-child')].map((td) => td.textContent)

  it('counts them beside the result; Show all lifts the filters and keeps the search', async () => {
    await mount()
    const { useFinderTray } = await import('../stores/finderTray')
    const tray = useFinderTray(pinia)
    tray.toggle()
    await settle()
    q('[data-region="L1-a"]')!.dispatchEvent(new MouseEvent('click', { bubbles: true })) // 101: A1 only
    await settle()
    expect(q('[data-testid="elsewhere"]')).toBeNull() // no search: the filter is all there is
    await search('beta')
    expect(shownSkus()).not.toContain('B1')
    expect(q('[data-testid="elsewhere"]')!.textContent).toContain('1')
    q('[data-testid="show-elsewhere"]')!.click()
    await settle()
    expect(shownSkus()).toEqual(['B1'])
    expect(tray.selection).toBeNull()
    expect(q('[data-testid="elsewhere"]')).toBeNull()
  })

  it('also says so when some matches show, for the chips too', async () => {
    await mount()
    ;[...q('[data-testid="stock-toolbar"]')!.querySelectorAll('button')].find((b) => /Tanpa lokasi|No location/.test(b.textContent ?? ''))!.click()
    await search('a') // Alpha and Beta have locations, Gamma has none
    expect(shownSkus()).toEqual(['C1'])
    expect(q('[data-testid="elsewhere"]')!.textContent).toContain('2')
    q('[data-testid="show-elsewhere"]')!.click()
    await settle()
    expect(shownSkus()).toEqual(['A1', 'B1', 'C1'])
  })

  it('phone: in the sticky toolbar, since the map and the bottom panel can cover the count line', async () => {
    width(true)
    await mount()
    ;[...q('[data-testid="stock-toolbar"]')!.querySelectorAll('button')].find((b) => /Tanpa lokasi|No location/.test(b.textContent ?? ''))!.click()
    await search('beta')
    expect(host.querySelectorAll('[data-testid="elsewhere"]')).toHaveLength(1)
    q('[data-testid="stock-toolbar"] [data-testid="show-elsewhere"]')!.click()
    await settle()
    expect([...host.querySelectorAll('.mcard strong')].map((e) => e.textContent)).toEqual(['B1'])
  })

  it('no line when the filters hide nothing', async () => {
    await mount()
    await search('alpha')
    expect(shownSkus()).toEqual(['A1'])
    expect(q('[data-testid="elsewhere"]')).toBeNull()
  })
})

describe('Stock & finder tray, fallbacks', () => {
  beforeEach(() => width(false))

  it('the server switch off: no head and no map, the sidebar still works', async () => {
    mapFlag = false
    await mount()
    expect(q('[data-testid="map-head"]')).toBeNull()
    const { useFinderTray } = await import('../stores/finderTray')
    useFinderTray(pinia).select({ kind: 'item', sku: 'A1' })
    await settle()
    expect(q('[data-testid="floor-map"]')).toBeNull()
    expect(q('[data-testid="tray-side"]')).not.toBeNull()
  })

  it('no layout installed: no head', async () => {
    layoutAnswer = () => new ApiError(404, 'No warehouse layout installed', 'layout_missing')
    await mount()
    expect(q('[data-testid="map-head"]')).toBeNull()
  })

  it('a layout without a drawing (labels only) draws no map', async () => {
    layoutAnswer = () => new Response(JSON.stringify({ version: 2, locationRule: 'exact', floors: [{ index: 1, name: 'L1', regions: [{ id: 'x', kind: 'cluster', locations: ['101'], label: 'L1 Cluster 1' }] }] }))
    await mount()
    expect(q('[data-testid="map-head"]')).toBeNull()
  })
})

describe('Stock & finder tray, phone', () => {
  beforeEach(() => width(true))

  it('no tray: the map is pinned with the toolbar above the cards', async () => {
    await mount()
    const pin = q('[data-testid="stock-pin"]')!
    expect(pin.querySelector('[data-testid="stock-toolbar"]')).not.toBeNull()
    expect(pin.querySelector('[data-testid="map-head"]')).not.toBeNull()
    expect(q('[data-testid="tray-side"]')).toBeNull()
  })

  it('an item opens the tray under the app bar: its title and ✕, then the map under the locations', async () => {
    await mount()
    const { useFinderTray } = await import('../stores/finderTray')
    useFinderTray(pinia).select({ kind: 'item', sku: 'A1' })
    await settle()
    const tray = q('[data-test="tray"]')!
    expect(q('[data-testid="tray-side"]')).toBeNull()
    // the tray draws the title; the card inside it has no head of its own (one ✕)
    expect(tray.querySelector('.oc-tray-head')!.textContent).toContain('A1')
    expect(tray.querySelectorAll('button[aria-label]').length).toBeGreaterThan(0)
    expect([...tray.querySelectorAll('button')].filter((b) => b.textContent?.trim() === '✕')).toHaveLength(1)
    // one map, inside the tray, right under the location lines (before *Needed by*)
    expect(host.querySelectorAll('[data-testid="finder-map"]')).toHaveLength(1)
    const card = tray.querySelector('.oc-tray-body')!.firstElementChild!
    const map = tray.querySelector('[data-testid="finder-map"]')!
    const sections = [...card.querySelectorAll(':scope > section:not([data-testid="finder-map"])')]
    const after = (a: Node, b: Node) => !!(a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING)
    expect(after(sections[0]!, map)).toBe(true) // the locations
    expect(after(map, sections[1]!)).toBe(true) // needed by
    expect(tray.querySelector('[data-testid="floor-map"]')).not.toBeNull()
    // no size switch
    expect(tray.textContent).not.toMatch(/Larger|Perbesar/)
    // its ✕ closes it and the pinned map comes back
    ;(tray.querySelector('[data-test="tray-close"]') as HTMLElement).click()
    await settle()
    expect(q('[data-test="tray"]')).toBeNull()
    expect(q('[data-testid="stock-pin"] [data-testid="map-head"]')).not.toBeNull()
  })

  it('an item opened from another tab uses the same tray', async () => {
    await mount()
    const { useFinderTray } = await import('../stores/finderTray')
    ;[...host.querySelectorAll<HTMLElement>('.n-tabs-tab')].find((e) => /Changes|Perubahan/.test(e.textContent ?? ''))!.click()
    await settle()
    useFinderTray(pinia).select({ kind: 'item', sku: 'A1' })
    await settle()
    expect(q('[data-test="tray"]')).not.toBeNull()
    expect(document.querySelector('.n-drawer')).toBeNull()
  })
})
