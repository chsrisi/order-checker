import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { api, type Schemas } from '../api'

/** What the sidebar, the map and the table follow (P-266). */
export type TraySelection =
  | { kind: 'item'; sku: string; barcode?: string | null }
  /** A cluster or a bin: the locations to list (all of a cluster's) and a title for the sidebar. */
  | { kind: 'location'; locations: string[]; title: string }

/**
 * The console Finder tray's state (T17.4, P-264, P-265, delta Q2): the selection, whether the
 * map is open, and the server's map switch. Selecting expands the map; the head collapses it;
 * a manual collapse sticks for the session (selecting then only updates the head's text) and
 * opening it by hand re-arms the default. Kept in memory, not `localStorage`.
 */
export const useFinderTray = defineStore('finderTray', () => {
  const selection = ref<TraySelection | null>(null)
  const open = ref(false)
  const manuallyCollapsed = ref(false)
  /** `features.warehouse_map` from the public `/meta`; false until known or when it fails. */
  const mapEnabled = ref(false)
  let metaLoaded = false

  async function loadMeta() {
    if (metaLoaded) return
    metaLoaded = true
    try {
      const meta = await api().get<Schemas['MetaResponse']>('/meta')
      mapEnabled.value = !!(meta.features as Record<string, boolean> | undefined)?.warehouse_map
    } catch {
      metaLoaded = false // try again next time the page opens; no map meanwhile
    }
  }

  function select(next: TraySelection | null) {
    selection.value = next
    if (next && !manuallyCollapsed.value) open.value = true
  }

  /** The head: toggles the map by hand. */
  function toggle() {
    open.value = !open.value
    manuallyCollapsed.value = !open.value
  }

  /** The bottom panel at 80 % hides the map (P-267); not a manual choice. */
  function collapseForPanel() {
    open.value = false
  }

  const hasSelection = computed(() => selection.value !== null)
  return { selection, open, manuallyCollapsed, mapEnabled, hasSelection, loadMeta, select, toggle, collapseForPanel }
})
