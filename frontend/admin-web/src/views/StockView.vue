<script setup lang="ts">
import { computed, h, ref, watch } from 'vue'
import {
  NButton,
  NDataTable,
  NDrawer,
  NDrawerContent,
  NEmpty,
  NInput,
  NSelect,
  NSpin,
  NTabPane,
  NTabs,
  NTag,
  NText,
  useMessage,
  useThemeVars,
  type DataTableColumns,
} from 'naive-ui'
import FinderMap from '../components/stock/FinderMap.vue'
import ItemCard from '../components/stock/ItemCard.vue'
import LocationItems from '../components/stock/LocationItems.vue'
import StockChanges from '../components/stock/StockChanges.vue'
import UnrecordedParts from '../components/stock/UnrecordedParts.vue'
import { api, type Schemas } from '../api'
import { withQuery } from '../api/http'
import { saveBlob } from '../lib/download'
import { allLocations, filterStock, itemsAt, matchLocation, type ItemStock } from '../lib/stock'
import { drawableFloors, sameLocation } from '../lib/floorMap'
import { useIsMobile } from '../lib/useIsMobile'
import { useFillHeight } from '../lib/useFillHeight'
import { useOrders } from '../stores/orders'
import { useStock } from '../stores/stock'
import { useLayout } from '../stores/layout'
import { useFinderTray } from '../stores/finderTray'
import { displayLocation, labelOf, locationFromInput, type LayoutRegion } from '../lib/locations'
import { t } from '../i18n'
import { errorText } from '../lib/errors'

/**
 * Stock & finder (T7.13, V2_UX §2.11): the live stock table and every stock change, with one
 * item card for both. Admins look; they don't change stock (A8, D7).
 */
const stock = useStock()
stock.start()
const layout = useLayout()
void layout.ensure() // labels (T13.7) and the map
const tray = useFinderTray()
void tray.loadMeta()
const show = (l: string) => displayLocation(l, layout.index)
useOrders().start() // "needed by" on the item card
const mobile = useIsMobile()
const message = useMessage()

const tab = ref<'stock' | 'unrecorded' | 'changes'>('stock')
const query = ref('')
const zero = ref(false)
const noLocation = ref(false)
/** The location filter (several for a cluster); linked to a location selection, see below. */
const filterLocations = ref<string[]>([])
/** The title of that location selection (a cluster's label), to come back to it after an item. */
const filterTitle = ref<string | undefined>()
const locations = computed(() => allLocations(stock.rows).map((l) => ({ label: show(l), value: l })))

/** The map shows when the server's switch is on and a layout with a drawing is installed (P-264). */
const mapOn = computed(() => tray.mapEnabled && !!layout.layout && drawableFloors(layout.layout).length > 0)

const selection = computed(() => tray.selection)
const selectedSku = computed(() => (selection.value?.kind === 'item' ? selection.value.sku : null))
const barcode = computed(() => (selection.value?.kind === 'item' ? (selection.value.barcode ?? null) : null))
const selected = computed<ItemStock | null>(() => {
  const sku = selectedSku.value
  if (!sku) return null
  // An item with no stock rows still opens, with no locations.
  return stock.items.find((i) => i.sku === sku) ?? { sku, name: null, locations: [], total: 0 }
})
const changesSku = ref<string | null>(null)

const shown = computed(() =>
  filterStock(stock.items, { q: query.value, zero: zero.value, noLocation: noLocation.value, locations: filterLocations.value }, (l) => labelOf(l, layout.index)),
)

// Matches of the search that the location filter or the chips hide: the count line says so, or a
// hidden item would read as "not in stock".
const unfiltered = computed(() => filterStock(stock.items, { q: query.value, zero: false, noLocation: false, locations: [] }, (l) => labelOf(l, layout.index)))
const elsewhere = computed(() => (query.value.trim() ? unfiltered.value.length - shown.value.length : 0))
/** Lifts the filters and keeps the search. */
function showElsewhere() {
  zero.value = false
  noLocation.value = false
  onFilterLocations([])
}

// A scanned or typed barcode finds its item through the server (supplier barcodes aren't in the
// snapshot); only when the text matches nothing locally.
const barcodeHit = ref<{ sku: string; name: string | null } | null>(null)
let lookupTimer: ReturnType<typeof setTimeout> | undefined
watch(query, (text) => {
  barcodeHit.value = null
  clearTimeout(lookupTimer)
  const q = text.trim()
  if (q.length < 4 || unfiltered.value.length) return
  lookupTimer = setTimeout(async () => {
    try {
      const found = await api().get<Schemas['WarehouseItemResponse'][]>(withQuery('/items/find', { query: q }))
      const hit = found.length === 1 ? found[0] : undefined
      if (q === query.value.trim() && hit) barcodeHit.value = { sku: hit.sku, name: hit.item_name ?? null }
    } catch {
      // no barcode answer
    }
  }, 300)
})

function open(sku: string, viaBarcode: string | null = null) {
  tray.select({ kind: 'item', sku, barcode: viaBarcode })
}
/**
 * The sidebar's ✕ (also the drawer and the phone panel). An item opened from a table filtered by
 * location goes back to that location's list; a location selection is cleared together with
 * its filter (one linked state, CONSOLE_FINDER_TRAY_DELTA round 5).
 */
function close() {
  if (selection.value?.kind === 'item' && filterLocations.value.length) {
    selectLocations(filterLocations.value, filterTitle.value)
    return
  }
  clearLocations()
}
function allChanges(sku: string) {
  changesSku.value = sku
  tab.value = 'changes'
}

// What the sidebar lists for a location selection, and what the map highlights (P-266).
const locationLines = computed(() => (selection.value?.kind === 'location' ? itemsAt(stock.rows, selection.value.locations) : []))
const planLocations = computed(() => {
  const s = selection.value
  if (s?.kind === 'item') return (selected.value?.locations ?? []).filter((l) => l.location && l.qty !== 0).map((l) => ({ location: l.location!, qty: l.qty }))
  if (s?.kind === 'location') return s.locations.map((location) => ({ location, qty: 0 }))
  return []
})
/**
 * A location selection and the toolbar's location filter are one state (delta round 5): a
 * cluster click, the bin row and the dropdown set both; the ✕, the same cluster again or the
 * filter's own × clear both. Opening an item keeps the filter.
 */
function selectLocations(locations: string[], title?: string) {
  // The recorded spelling, so the dropdown shows the chosen locations as its tags.
  const recorded = [...new Set(locations.map((l) => matchLocation(stock.rows, l) ?? l))]
  filterLocations.value = recorded
  filterTitle.value = title
  if (!recorded.length) {
    tray.select(null)
    return
  }
  tray.select({ kind: 'location', locations: recorded, title: title ?? recorded.map((l) => displayLocation(l, layout.index)).join(', ') })
}
function clearLocations() {
  filterLocations.value = []
  tray.select(null)
}
const sameLocations = (a: string[], b: string[]) => a.length === b.length && a.every((l) => b.some((m) => sameLocation(l, m)))
function selectCluster(region: LayoutRegion) {
  const locations = region.locations ?? []
  if (!locations.length) return
  const s = selection.value
  if (s?.kind === 'location' && sameLocations(s.locations, locations.map((l) => matchLocation(stock.rows, l) ?? l))) {
    clearLocations() // the same cluster again deselects
    return
  }
  selectLocations(locations, region.label ?? region.name ?? undefined)
}
/** The dropdown, by hand: the map highlights what it holds; emptied (its ×), both clear. */
function onFilterLocations(next: string[] | null) {
  const locations = next ?? []
  if (!locations.length) {
    filterLocations.value = []
    if (selection.value?.kind === 'location') tray.select(null)
    return
  }
  selectLocations(locations)
}

// Bin lookup (P-83): a search that is a location on record adds a row that opens its items.
const bin = computed(() => {
  const q = query.value.trim()
  if (!q) return null
  const location = matchLocation(stock.rows, locationFromInput(q, layout.index))
  return location ? { location, n: itemsAt(stock.rows, [location]).length } : null
})
/** Same as a cluster click; the search text is cleared so the filter alone applies. */
function openBin(location: string) {
  query.value = ''
  selectLocations([location])
}

// Desktop Stock tab: the page fills the window and never scrolls as a whole. The tabs, the
// toolbar and the table header stay put, the table body scrolls with its pagination pinned
// below, and the open map takes 30 % of the window height under it.
const fill = computed(() => !mobile.value && tab.value === 'stock')
const pageEl = ref<HTMLElement | null>(null)
const fillHeight = useFillHeight(pageEl, fill)
const theme = useThemeVars()
const pageStyle = computed(() => ({
  '--oc-page-bg': theme.value.bodyColor,
  ...(fill.value && fillHeight.value ? { height: `${fillHeight.value}px` } : {}),
}))

// The phone's tray is a bottom panel for the Stock tab; the other tabs keep the drawer.
const panelMode = computed(() => mobile.value && tab.value === 'stock')
const panelLarge = ref(false)
watch(panelLarge, (large) => large && tray.collapseForPanel())
watch(() => tray.selection, (s) => !s && (panelLarge.value = false))
watch(() => tray.open, (o) => o && panelLarge.value && tray.collapseForPanel()) // a new pick under the large panel

async function exportCsv() {
  try {
    const { blob, name } = await api().file('/admin/export/stocks')
    saveBlob(blob, name ?? 'stocks.csv')
  } catch (e) {
    message.error(t('outbound.exportFailed', { error: errorText(e) }))
  }
}

const columns = computed<DataTableColumns<ItemStock>>(() => [
  { title: t('stock.col.sku'), key: 'sku', width: 140 },
  { title: t('stock.col.name'), key: 'name', ellipsis: { tooltip: true }, render: (r) => r.name ?? h(NText, { depth: 3 }, () => t('order.unknownItem')) },
  {
    title: t('stock.col.location'),
    key: 'location',
    render: (r) => r.locations.map((l) => (l.location ? show(l.location) : t('stock.noLocationLabel'))).join(', ') || '—',
  },
  { title: t('stock.col.qty'), key: 'total', width: 80, align: 'right', render: (r) => (r.total <= 0 ? h(NText, { type: 'warning' }, () => `${r.total}`) : `${r.total}`) },
])
const rowProps = (row: ItemStock) => ({ style: 'cursor: pointer', onClick: () => open(row.sku) })
const rowClass = (row: ItemStock) => (row.sku === selectedSku.value ? 'row-selected' : '')
</script>

<template>
  <div
    ref="pageEl"
    :class="['page', { split: !mobile && selection, panel: panelMode && selection, fill }]"
    :style="pageStyle"
    data-testid="stock-page"
  >
    <div class="left">
    <div class="main">
      <NTabs v-model:value="tab" type="line" animated>
        <NTabPane name="stock" :tab="t('stock.tab.stock')">
          <div class="toolbar" data-testid="stock-toolbar">
            <NInput v-model:value="query" clearable :placeholder="t('stock.search')" :style="{ width: mobile ? '100%' : '300px' }" />
            <NButton size="small" :type="zero ? 'primary' : 'default'" :secondary="zero" @click="zero = !zero">
              {{ zero ? '✓ ' : '' }}{{ t('stock.zero') }}
            </NButton>
            <NButton size="small" :type="noLocation ? 'primary' : 'default'" :secondary="noLocation" @click="noLocation = !noLocation">
              {{ noLocation ? '✓ ' : '' }}{{ t('stock.noLocationLabel') }}
            </NButton>
            <NSelect
              :value="filterLocations"
              :options="locations"
              multiple
              clearable
              filterable
              :max-tag-count="1"
              size="small"
              :placeholder="t('stock.col.location')"
              style="width: 220px"
              data-testid="location-filter"
              @update:value="onFilterLocations"
            />
            <NButton size="small" @click="exportCsv">{{ t('outbound.export') }}</NButton>
            <!-- On a phone in the sticky toolbar: the count line can be under the map and the panel. -->
            <div v-if="mobile && elsewhere" class="elsewhere-row" data-testid="elsewhere">
              {{ t('stock.elsewhere', { n: elsewhere }) }} ·
              <NButton text type="primary" data-testid="show-elsewhere" @click="showElsewhere">{{ t('stock.showAll') }}</NButton>
            </div>
          </div>
          <FinderMap
            v-if="mobile && mapOn && layout.layout"
            :layout="layout.layout"
            :open="tray.open"
            :locations="planLocations"
            :mobile="mobile"
            @toggle="tray.toggle()"
            @cluster="selectCluster"
          />
          <div>
            <NText depth="3">{{ t('stock.count', { shown: shown.length, total: stock.items.length }) }}</NText>
            <span v-if="!mobile && elsewhere" data-testid="elsewhere">
              · {{ t('stock.elsewhere', { n: elsewhere }) }} ·
              <NButton text type="primary" data-testid="show-elsewhere" @click="showElsewhere">{{ t('stock.showAll') }}</NButton>
            </span>
          </div>
          <div v-if="barcodeHit" class="barcode">
            {{ t('stock.barcodeMatch') }}
            <NButton text type="primary" @click="open(barcodeHit.sku, query.trim())">{{ barcodeHit.sku }}</NButton>
            {{ barcodeHit.name ?? '' }}
          </div>
          <div v-if="bin" class="barcode">
            <NButton text type="primary" data-testid="bin-row" @click="openBin(bin.location)">{{ t('finder.bin', { location: show(bin.location), n: bin.n }) }}</NButton>
          </div>
          <NSpin :show="!stock.loaded" class="table-area">
            <template v-if="mobile">
              <NEmpty v-if="stock.loaded && !shown.length" :description="t('stock.noMatch')" />
              <div v-for="item in shown" :key="item.sku" class="mcard" @click="open(item.sku)">
                <div class="mrow">
                  <strong>{{ item.sku }}</strong>
                  <NTag size="small" :type="item.total <= 0 ? 'warning' : 'default'" :bordered="false">{{ item.total }}</NTag>
                </div>
                <NText>{{ item.name ?? t('order.unknownItem') }}</NText>
                <NText depth="3">{{ item.locations.map((l) => (l.location ? show(l.location) : t('stock.noLocationLabel'))).join(', ') }}</NText>
              </div>
            </template>
            <NDataTable
              v-else
              :columns="columns"
              :data="shown"
              :row-key="(r: ItemStock) => r.sku"
              :row-props="rowProps"
              :row-class-name="rowClass"
              :pagination="{ pageSize: 50 }"
              :flex-height="fill"
              :style="fill ? { height: '100%' } : undefined"
              size="small"
              data-testid="stock-table"
            />
          </NSpin>
        </NTabPane>
        <NTabPane name="unrecorded" :tab="t('stock.tab.unrecorded')" display-directive="if">
          <UnrecordedParts @open-item="(s) => open(s)" />
        </NTabPane>
        <NTabPane name="changes" :tab="t('stock.tab.changes')">
          <StockChanges :sku="changesSku" @open-item="(s) => open(s)" />
        </NTabPane>
      </NTabs>
    </div>
    <FinderMap
      v-if="!mobile && mapOn && tab === 'stock' && layout.layout"
      :layout="layout.layout"
      :open="tray.open"
      :locations="planLocations"
      :mobile="mobile"
      :fill="fill"
      @toggle="tray.toggle()"
      @cluster="selectCluster"
    />
    </div>
    <aside v-if="!mobile && selection" class="side" data-testid="tray-side">
      <ItemCard v-if="selected" :item="selected" :barcode="barcode" @close="close" @all-changes="allChanges" />
      <LocationItems v-else-if="selection.kind === 'location'" :title="selection.title" :lines="locationLines" @close="close" @open="(s) => open(s)" />
    </aside>
    <div v-if="panelMode && selection" :class="['tray-panel', { large: panelLarge }]" data-testid="tray-panel" role="region">
      <div class="tray-panel-bar">
        <NButton size="tiny" quaternary data-testid="panel-size" @click="panelLarge = !panelLarge">{{ panelLarge ? t('finder.panel.collapse') : t('finder.panel.expand') }}</NButton>
      </div>
      <ItemCard v-if="selected" :item="selected" :barcode="barcode" @close="close" @all-changes="(s) => { close(); allChanges(s) }" />
      <LocationItems v-else-if="selection.kind === 'location'" :title="selection.title" :lines="locationLines" @close="close" @open="(s) => open(s)" />
    </div>
    <NDrawer v-if="mobile && !panelMode" :show="!!selected" width="100%" placement="right" @update:show="(v: boolean) => !v && close()">
      <NDrawerContent v-if="selected" body-content-style="padding: 16px">
        <ItemCard :item="selected" :barcode="barcode" @close="close" @all-changes="(s) => { close(); allChanges(s) }" />
      </NDrawerContent>
    </NDrawer>
  </div>
</template>

<style scoped>
.left {
  min-width: 0;
}
/* Desktop Stock tab (fill): only the table body scrolls; see `fill` in the script. */
.page.fill {
  overflow: hidden;
}
.page.fill .left {
  display: flex;
  flex-direction: column;
  height: 100%;
  min-height: 0;
}
.page.fill .main {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
}
.page.fill .main :deep(.n-tabs) {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
}
.page.fill .main :deep(.n-tabs-pane-wrapper) {
  flex: 1;
  min-height: 0;
}
.page.fill .main :deep(.n-tab-pane) {
  height: 100%;
  box-sizing: border-box;
  display: flex;
  flex-direction: column;
}
.page.fill .table-area {
  flex: 1;
  min-height: 0;
}
.page.fill .table-area :deep(.n-spin-content) {
  height: 100%;
}
.page.fill.split {
  align-items: stretch;
}
.page.fill .side {
  position: static;
  height: 100%;
  max-height: none;
  box-sizing: border-box;
}
/* Phone: the toolbar sticks under the app bar while the cards scroll. The animated tabs clip
   their panes with `overflow: hidden`, which would make the wrapper the sticky's scroller;
   `clip` clips the same without that. */
.page:not(.fill) .main :deep(.n-tabs-pane-wrapper) {
  overflow: clip;
}
/* Phone: the toolbar sticks under the app bar while the cards scroll. */
.page:not(.fill) .toolbar {
  position: sticky;
  /* The shell pads the content by 12 px on a phone (AppShell), and sticky stops at the
     padding: reach over it so no card shows between the app bar and the toolbar. */
  top: -12px;
  z-index: 5;
  padding: 18px 0 6px;
  margin-top: -12px;
  background: var(--oc-page-bg);
}
/* Room under the cards for the bottom panel. Not `.panel`: that is the panel's own class, and
   the page would turn into a fixed box over the app bar (T17.5 defect, fixed 2026-12-07). */
.page.panel {
  padding-bottom: 52vh;
}
.tray-panel {
  position: fixed;
  left: 0;
  right: 0;
  bottom: 0;
  height: 50vh;
  overflow: auto;
  padding: 4px 16px 16px;
  background: var(--n-color, var(--card-color, #fff));
  border-top: 1px solid var(--n-border-color, rgba(128, 128, 128, 0.4));
  box-shadow: 0 -4px 12px rgba(0, 0, 0, 0.15);
  z-index: 20;
}
.tray-panel.large {
  height: 80vh;
}
.tray-panel-bar {
  display: flex;
  justify-content: flex-end;
}
:deep(.row-selected td) {
  background: var(--n-merged-td-color-hover, rgba(128, 128, 128, 0.15)) !important;
}
.page.split {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 320px;
  gap: 20px;
}
.toolbar {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
  margin-bottom: 8px;
}
.elsewhere-row {
  flex-basis: 100%;
}
.barcode {
  margin: 6px 0;
}
.side {
  position: sticky;
  top: 0;
  align-self: start;
  max-height: 100vh;
  overflow: auto;
  border-left: 1px solid var(--n-border-color, rgba(128, 128, 128, 0.25));
  padding-left: 16px;
}
.mcard {
  padding: 10px 0;
  border-bottom: 1px solid var(--n-border-color, rgba(128, 128, 128, 0.2));
  display: flex;
  flex-direction: column;
  gap: 2px;
  cursor: pointer;
}
.mrow {
  display: flex;
  justify-content: space-between;
}
</style>
