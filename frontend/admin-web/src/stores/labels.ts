import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { api, type Schemas } from '../api'
import { errorText } from '../lib/errors'
import {
  applySavedNotes,
  buildJob,
  copy,
  defaultLayout,
  entryKey,
  totalLabels,
  type Entry,
  type LabelConfig,
  type LabelKind,
  type LabelLayout,
  type LabelPreview,
  type LabelStock,
} from '../lib/labels'

export type LabelLocation = Schemas['LabelLocation']
export type LabelQueue = Schemas['LabelQueue']
export type PrintResult = Schemas['LabelPrintResponse']
export type MapPrintResult = Schemas['MapPrintResponse']
export type MapWall = Schemas['MapPrintRequest']['wall']

/**
 * Warehouse → Labels (IMPLEMENTATION_PLAN T22.5): the job being built, its preview, and the
 * output. Edited layout and stock copies stay in this page; the server never saves them (P-305).
 */
export const useLabels = defineStore('labels', () => {
  const config = ref<LabelConfig | null>(null)
  const locations = ref<LabelLocation[]>([])
  const queues = ref<LabelQueue[]>([])
  const error = ref<string | null>(null)

  const kind = ref<LabelKind>('item')
  const layout = ref('')
  const payload = ref<string | null>(null)
  const entries = ref<Entry[]>([])
  const numberCartons = ref(false)
  const layoutOverride = ref<LabelLayout | null>(null)
  const stockOverride = ref<LabelStock | null>(null)

  const preview = ref<LabelPreview | null>(null)
  const previewError = ref<string | null>(null)
  const previewing = ref(false)
  const busy = ref(false)
  let sequence = 0

  const currentLayout = computed<LabelLayout | null>(
    () => layoutOverride.value ?? config.value?.layouts.find((l) => l.id === layout.value) ?? null,
  )
  const currentStock = computed<LabelStock | null>(() => {
    if (stockOverride.value) return stockOverride.value
    const id = currentLayout.value?.stock
    return config.value?.stocks.find((s) => s.id === id) ?? null
  })
  const total = computed(() => totalLabels(entries.value))
  const job = computed(() =>
    buildJob({
      kind: kind.value,
      layout: layout.value,
      payload: payload.value,
      entries: entries.value,
      numberCartons: numberCartons.value,
      layoutOverride: layoutOverride.value,
      stockOverride: stockOverride.value,
    }),
  )

  async function load() {
    error.value = null
    try {
      const [cfg, locs] = await Promise.all([
        api().get<LabelConfig>('/admin/labels/config'),
        api().get<LabelLocation[]>('/admin/labels/locations'),
      ])
      config.value = cfg
      locations.value = locs
      if (!layout.value) layout.value = defaultLayout(cfg, kind.value)
      if (cfg.printing === 'cups') await loadQueues()
    } catch (e) {
      error.value = errorText(e)
    }
  }

  async function loadQueues() {
    try {
      queues.value = await api().get<LabelQueue[]>('/admin/labels/queues')
    } catch {
      queues.value = []
    }
  }

  function setKind(next: LabelKind) {
    if (next === kind.value) return
    kind.value = next
    entries.value = []
    payload.value = null
    resetSettings()
    layout.value = defaultLayout(config.value, next)
    preview.value = null
  }

  function setLayout(id: string) {
    layout.value = id
    resetSettings()
  }

  function add(subject: string, caption: string | null = null, count = 1) {
    const existing = entries.value.find((e) => e.subject === subject)
    if (existing) {
      existing.count += count
      return
    }
    entries.value.push({ key: entryKey(), subject, caption, count, values: {} })
  }

  function remove(key: string) {
    entries.value = entries.value.filter((e) => e.key !== key)
  }

  function clear() {
    entries.value = []
    preview.value = null
  }

  /** Start editing copies of the layout and its stock (the settings panel). */
  function editSettings() {
    if (!layoutOverride.value && currentLayout.value) layoutOverride.value = copy(currentLayout.value)
    if (!stockOverride.value && currentStock.value) stockOverride.value = copy(currentStock.value)
  }

  function resetSettings() {
    layoutOverride.value = null
    stockOverride.value = null
  }

  async function refreshPreview() {
    const mine = ++sequence
    if (!entries.value.length || !layout.value) {
      preview.value = null
      previewError.value = null
      return
    }
    previewing.value = true
    try {
      const result = await api().post<LabelPreview>('/admin/labels/preview', job.value)
      if (mine !== sequence) return
      preview.value = result
      if (kind.value !== 'location') applySavedNotes(entries.value, result.results)
      previewError.value = null
    } catch (e) {
      if (mine !== sequence) return
      previewError.value = errorText(e)
    } finally {
      if (mine === sequence) previewing.value = false
    }
  }

  async function download(format: 'pdf' | 'zpl'): Promise<{ blob: Blob; name: string }> {
    const response = await api().send('POST', '/admin/labels/render', { ...job.value, format })
    const disposition = response.headers.get('Content-Disposition') ?? ''
    const name = /filename="?([^";]+)"?/i.exec(disposition)?.[1] ?? `labels.${format}`
    return { blob: await response.blob(), name }
  }

  async function print(copies: number): Promise<PrintResult> {
    busy.value = true
    try {
      const result = await api().post<PrintResult>('/admin/labels/print', { ...job.value, copies })
      if (config.value?.printing === 'cups') void loadQueues()
      return result
    } finally {
      busy.value = false
    }
  }

  /** The A4 warehouse map (D36): the Epson prints it, whatever the job on this page is. */
  async function printMap(wall: MapWall, copies: number): Promise<MapPrintResult> {
    const result = await api().post<MapPrintResult>('/admin/labels/map/print', { wall, copies })
    if (config.value?.printing === 'cups') void loadQueues()
    return result
  }

  async function downloadMap(): Promise<{ blob: Blob; name: string }> {
    const response = await api().send('GET', '/admin/labels/map')
    return { blob: await response.blob(), name: 'denah-gudang-a4.pdf' }
  }

  return {
    config,
    locations,
    queues,
    error,
    kind,
    layout,
    payload,
    entries,
    numberCartons,
    layoutOverride,
    stockOverride,
    preview,
    previewError,
    previewing,
    busy,
    currentLayout,
    currentStock,
    total,
    job,
    load,
    loadQueues,
    setKind,
    setLayout,
    add,
    remove,
    clear,
    editSettings,
    resetSettings,
    refreshPreview,
    download,
    print,
    printMap,
    downloadMap,
  }
})
