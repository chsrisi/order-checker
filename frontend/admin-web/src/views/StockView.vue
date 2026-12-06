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
import { drawableFloors } from '../lib/floorMap'
import { useIsMobile } from '../lib/useIsMobile'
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
const location = ref<string | null>(null)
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
  filterStock(stock.items, { q: query.value, zero: zero.value, noLocation: noLocation.value, location: location.value }, (l) => labelOf(l, layout.index)),
)

// A scanned or typed barcode finds its item through the server (supplier barcodes aren't in the
// snapshot); only when the text matches nothing locally.
const barcodeHit = ref<{ sku: string; name: string | null } | null>(null)
let lookupTimer: ReturnType<typeof setTimeout> | undefined
watch(query, (text) => {
  barcodeHit.value = null
  clearTimeout(lookupTimer)
  const q = text.trim()
  if (q.length < 4 || shown.value.length) return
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
function close() {
  tray.select(null)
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
function selectCluster(region: LayoutRegion) {
  const locations = region.locations ?? []
  if (!locations.length) return
  tray.select({ kind: 'location', locations, title: region.label ?? region.name ?? locations[0]! })
}

// Bin lookup (P-83): a search that is a location on record adds a row that opens its items.
const bin = computed(() => {
  const q = query.value.trim()
  if (!q) return null
  const location = matchLocation(stock.rows, locationFromInput(q, layout.index))
  return location ? { location, n: itemsAt(stock.rows, [location]).length } : null
})
function openBin(location: string) {
  tray.select({ kind: 'location', locations: [location], title: displayLocation(location, layout.index) })
}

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
  <div :class="['page', { split: !mobile && selection, panel: panelMode && selection }]">
    <div class="left">
    <div :class="['main', { bounded: !mobile && mapOn && tab === 'stock' && tray.open }]">
      <NTabs v-model:value="tab" type="line" animated>
        <NTabPane name="stock" :tab="t('stock.tab.stock')">
          <div class="toolbar">
            <NInput v-model:value="query" clearable :placeholder="t('stock.search')" :style="{ width: mobile ? '100%' : '300px' }" />
            <NButton size="small" :type="zero ? 'primary' : 'default'" :secondary="zero" @click="zero = !zero">
              {{ zero ? '✓ ' : '' }}{{ t('stock.zero') }}
            </NButton>
            <NButton size="small" :type="noLocation ? 'primary' : 'default'" :secondary="noLocation" @click="noLocation = !noLocation">
              {{ noLocation ? '✓ ' : '' }}{{ t('stock.noLocationLabel') }}
            </NButton>
            <NSelect v-model:value="location" :options="locations" clearable filterable size="small" :placeholder="t('stock.col.location')" style="width: 200px" />
            <NButton size="small" @click="exportCsv">{{ t('outbound.export') }}</NButton>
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
          <NText depth="3">{{ t('stock.count', { shown: shown.length, total: stock.items.length }) }}</NText>
          <div v-if="barcodeHit" class="barcode">
            {{ t('stock.barcodeMatch') }}
            <NButton text type="primary" @click="open(barcodeHit.sku, query.trim())">{{ barcodeHit.sku }}</NButton>
            {{ barcodeHit.name ?? '' }}
          </div>
          <div v-if="bin" class="barcode">
            <NButton text type="primary" data-testid="bin-row" @click="openBin(bin.location)">{{ t('finder.bin', { location: show(bin.location), n: bin.n }) }}</NButton>
          </div>
          <NSpin :show="!stock.loaded">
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
              size="small"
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
      @toggle="tray.toggle()"
      @cluster="selectCluster"
    />
    </div>
    <aside v-if="!mobile && selection" class="side" data-testid="tray-side">
      <ItemCard v-if="selected" :item="selected" :barcode="barcode" @close="close" @all-changes="allChanges" />
      <LocationItems v-else-if="selection.kind === 'location'" :title="selection.title" :lines="locationLines" @close="close" @open="(s) => open(s)" />
    </aside>
    <div v-if="panelMode && selection" :class="['panel', { large: panelLarge }]" data-testid="tray-panel" role="region">
      <div class="panel-bar">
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
.main.bounded {
  max-height: 45vh;
  overflow: auto;
}
.page.panel {
  padding-bottom: 52vh;
}
.panel {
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
.panel.large {
  height: 80vh;
}
.panel-bar {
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
