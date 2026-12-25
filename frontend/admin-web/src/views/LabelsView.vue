<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import {
  NAlert,
  NButton,
  NCard,
  NCollapse,
  NCollapseItem,
  NEmpty,
  NInput,
  NInputNumber,
  NModal,
  NSelect,
  NSpace,
  NSwitch,
  NTab,
  NTabs,
  NTag,
  NText,
  useMessage,
  type SelectOption,
} from 'naive-ui'
import FrozenPage from '../components/FrozenPage.vue'
import LabelEntries from '../components/labels/LabelEntries.vue'
import LabelSettings from '../components/labels/LabelSettings.vue'
import WarehouseMapCard from '../components/labels/WarehouseMapCard.vue'
import ItemEditDialog from '../components/labels/ItemEditDialog.vue'
import { api, type Schemas } from '../api'
import { useLabels } from '../stores/labels'
import { useAccount } from '../stores/account'
import { useIsMobile } from '../lib/useIsMobile'
import { KINDS, MAX_LABELS, layoutsFor, presetsFor, problemList, rowImage, type LabelKind } from '../lib/labels'
import { saveBlob } from '../lib/download'
import { errorText } from '../lib/errors'
import { t } from '../i18n'

/**
 * Warehouse → Labels (IMPLEMENTATION_PLAN T22.5; LABEL_PRINTING_DELTA): item, carton and
 * location labels. The kind is a tab. Top: the preview (drawn by the server at true size, so it
 * shows what prints) and the output (print, PDF, ZPL, the printing state), within reach while the
 * list grows. Below: adding items (search) or locations, the job's lines in a full-width table,
 * and the closed label settings (layout, code content, element positions), rarely needed.
 */
const store = useLabels()
const account = useAccount()
const mobile = useIsMobile()
const message = useMessage()
void store.load()

const canEditItems = computed(() => account.can('warehouse.import'))
const editing = ref<string | null>(null)

// ---- kind, layout, code -------------------------------------------------------------------
const layoutOptions = computed<SelectOption[]>(() =>
  layoutsFor(store.config, store.kind).map((l) => ({ label: l.name, value: l.id })),
)
const CUSTOM = '__custom__'
const payloadChoice = ref<string | null>(null)
const customPayload = ref('')
const payloadOptions = computed<SelectOption[]>(() => [
  ...presetsFor(store.config, store.kind).map((p) => ({ label: `${t(`labels.preset.${p.name}` as never)} · ${p.format}`, value: p.name })),
  { label: t('labels.preset.custom'), value: CUSTOM },
])
watch([payloadChoice, customPayload], ([choice, custom]) => {
  store.payload = choice === CUSTOM ? custom.trim() || null : choice
})
watch(
  () => store.kind,
  () => {
    payloadChoice.value = null
    customPayload.value = ''
  },
)

// ---- adding items and locations ---------------------------------------------------------
type Found = Schemas['WarehouseItemResponse']
const itemOptions = ref<SelectOption[]>([])
const searching = ref(false)
let searchTimer: ReturnType<typeof setTimeout> | undefined
function search(query: string) {
  clearTimeout(searchTimer)
  if (!query.trim()) {
    itemOptions.value = []
    return
  }
  searchTimer = setTimeout(async () => {
    searching.value = true
    try {
      const found = await api().get<Found[]>(`/items/find?query=${encodeURIComponent(query.trim())}`)
      itemOptions.value = found.map((i) => ({ label: `${i.sku} · ${i.item_name ?? ''}`, value: i.sku, caption: i.item_name ?? null }))
    } catch (e) {
      message.error(errorText(e))
    } finally {
      searching.value = false
    }
  }, 250)
}
function addItem(sku: string | null) {
  if (!sku) return
  const option = itemOptions.value.find((o) => o.value === sku)
  store.add(sku, (option?.caption as string | null) ?? null)
}

const locationOptions = computed<SelectOption[]>(() =>
  store.locations.map((l) => ({ label: l.cluster ? `${l.location} · ${l.cluster}` : l.location, value: l.location })),
)
const clusterOptions = computed<SelectOption[]>(() =>
  [...new Set(store.locations.map((l) => l.cluster).filter((c): c is string => !!c))].sort().map((c) => ({ label: c, value: c })),
)
function addLocation(location: string | null) {
  if (!location) return
  store.add(location, store.locations.find((l) => l.location === location)?.cluster ?? null)
}
function addCluster(cluster: string | null) {
  if (!cluster) return
  for (const l of store.locations.filter((x) => x.cluster === cluster)) store.add(l.location, l.cluster ?? null)
}
function addAllLocations() {
  for (const l of store.locations) store.add(l.location, l.cluster ?? null)
}

// ---- preview -------------------------------------------------------------------------------
let previewTimer: ReturnType<typeof setTimeout> | undefined
watch(
  () => store.job,
  () => {
    clearTimeout(previewTimer)
    previewTimer = setTimeout(() => void store.refreshPreview(), 300)
  },
  { deep: true },
)
onBeforeUnmount(() => {
  clearTimeout(previewTimer)
  clearTimeout(searchTimer)
})

const outlines = ref(false)
const images = computed(() => (store.preview?.rows ?? []).map((row) => rowImage(row, outlines.value)))
const problems = computed(() => problemList(store.preview?.results ?? []))
const tooMany = computed(() => store.total > MAX_LABELS)

// ---- output --------------------------------------------------------------------------------
const copies = ref(1)
const printing = computed(() => store.config?.printing ?? 'off')
const canOutput = computed(() => !!store.preview?.ok && !store.previewing && !tooMany.value)
const zpl = ref<string | null>(null)

async function doPrint() {
  try {
    const result = await store.print(copies.value)
    message.success(t(result.mode === 'dry_run' ? 'labels.printedDry' : 'labels.printed', { n: result.labels, job: result.job_id }))
  } catch (e) {
    message.error(errorText(e))
  }
}
async function downloadPdf() {
  try {
    const { blob, name } = await store.download('pdf')
    saveBlob(blob, name)
  } catch (e) {
    message.error(errorText(e))
  }
}
async function showZpl() {
  try {
    zpl.value = await (await store.download('zpl')).blob.text()
  } catch (e) {
    message.error(errorText(e))
  }
}

const kindLabel = (k: LabelKind) => t(`labels.kind.${k}` as never)
</script>

<template>
  <FrozenPage class="page">
    <template #header>
      <NTabs :value="store.kind" type="line" size="small" class="kinds" data-testid="label-kinds" @update:value="(k: LabelKind) => store.setKind(k)">
        <NTab v-for="k in KINDS" :key="k" :name="k">{{ kindLabel(k) }}</NTab>
      </NTabs>
      <NAlert v-if="store.error" type="error" style="margin-top: calc(8px * var(--oc-scale, 1))">{{ store.error }}</NAlert>
    </template>

    <div class="body">
      <div :class="['top', { mobile }]">
        <NCard size="small" :title="t('labels.preview')">
          <template #header-extra>
            <div class="switch">
              <NSwitch v-model:value="outlines" size="small" />
              <NText depth="3">{{ t('labels.outlines') }}</NText>
            </div>
          </template>
          <NAlert v-if="tooMany" type="error" :show-icon="false">{{ t('labels.tooMany', { max: MAX_LABELS }) }}</NAlert>
          <NAlert v-if="store.previewError" type="error" :show-icon="false">{{ store.previewError }}</NAlert>
          <NAlert v-for="(p, i) in problems" :key="i" :type="p.type" :show-icon="false" class="problem">{{ p.text }}</NAlert>
          <NText v-if="!store.preview" depth="3">{{ t('labels.previewEmpty') }}</NText>
          <div v-else class="sheet" data-testid="label-preview">
            <NText depth="3" class="size">
              {{ t('labels.size', { w: store.preview.label_w, h: store.preview.label_h, columns: store.preview.columns, n: store.preview.labels }) }}
            </NText>
            <!-- Server-drawn SVG rows as images: true size on the desktop, the width on a phone. -->
            <img v-for="(src, i) in images" :key="i" :src="src" class="row" alt="" :style="mobile ? {} : { width: `${store.preview.row_w}mm` }" />
          </div>
        </NCard>

        <NCard size="small" class="output">
          <template #header>
            <span class="output-title">
              {{ t('labels.output') }}
              <NTag :type="printing === 'cups' ? 'success' : printing === 'dry_run' ? 'warning' : 'default'" size="small" round data-testid="label-printing-state">
                {{ t(`labels.printing.${printing}` as never) }}
              </NTag>
            </span>
          </template>
          <NSpace align="center" wrap>
            <NInputNumber v-model:value="copies" :min="1" :max="50" size="small" class="copies">
              <template #suffix>{{ t('labels.copies') }}</template>
            </NInputNumber>
            <NButton type="primary" :disabled="!canOutput || printing === 'off'" :loading="store.busy" data-testid="label-print" @click="doPrint">{{ t('labels.print') }}</NButton>
            <NButton :disabled="!canOutput" @click="downloadPdf">{{ t('labels.downloadPdf') }}</NButton>
            <NButton :disabled="!canOutput" quaternary @click="showZpl">{{ t('labels.showZpl') }}</NButton>
          </NSpace>
          <NText v-if="printing === 'off'" depth="3" tag="p">{{ t('labels.printingOffNote') }}</NText>
          <div v-if="store.queues.length" class="queues">
            <NTag v-for="q in store.queues" :key="q.queue" size="small" :type="q.state === 'idle' ? 'success' : q.state === 'disabled' ? 'error' : 'default'" :title="q.detail">
              {{ q.queue }}: {{ t(`labels.queue.${q.state}` as never) }}
            </NTag>
          </div>
        </NCard>
      </div>

      <NCard size="small" :title="t('labels.add')">
        <div :class="['add', { mobile }]">
          <template v-if="store.kind !== 'location'">
            <NSelect
              :value="null"
              :options="itemOptions"
              :loading="searching"
              filterable
              remote
              clearable
              class="search"
              :placeholder="t('labels.searchItem')"
              data-testid="label-item-search"
              @search="search"
              @update:value="addItem"
            />
            <div v-if="store.kind === 'carton'" class="switch">
              <NSwitch v-model:value="store.numberCartons" size="small" />
              <NText>{{ t('labels.numberCartons') }}</NText>
            </div>
          </template>
          <template v-else>
            <NSelect :value="null" :options="locationOptions" filterable clearable class="search" :placeholder="t('labels.pickLocation')" @update:value="addLocation" />
            <NSelect :value="null" :options="clusterOptions" clearable class="cluster" :placeholder="t('labels.pickCluster')" @update:value="addCluster" />
            <NButton :disabled="!store.locations.length" @click="addAllLocations">{{ t('labels.allLocations', { n: store.locations.length }) }}</NButton>
          </template>
        </div>
      </NCard>

      <WarehouseMapCard v-if="store.kind === 'location'" />

      <NEmpty v-if="!store.entries.length" :description="t(store.kind === 'location' ? 'labels.emptyLocations' : 'labels.emptyItems')" class="empty" />
      <template v-else>
        <div class="entries-head">
          <NText depth="3">{{ t('labels.total', { n: store.total }) }}</NText>
          <NButton size="small" quaternary @click="store.clear()">{{ t('labels.clear') }}</NButton>
        </div>
        <LabelEntries :entries="store.entries" :kind="store.kind" :mobile="mobile" :can-edit="canEditItems" @remove="store.remove" @edit="(sku: string) => (editing = sku)" />
      </template>

      <NCollapse v-if="store.currentLayout" class="settings">
        <NCollapseItem :title="t('labels.settings.title')" name="settings">
          <div class="toolbar">
            <NSelect :value="store.layout" :options="layoutOptions" size="small" class="layout" :placeholder="t('labels.layout')" @update:value="(id: string) => store.setLayout(id)" />
            <NSelect v-model:value="payloadChoice" :options="payloadOptions" size="small" class="payload" clearable :placeholder="t('labels.payloadDefault')" />
            <NInput v-if="payloadChoice === CUSTOM" v-model:value="customPayload" size="small" class="payload" placeholder="{sku}" />
          </div>
          <LabelSettings />
        </NCollapseItem>
      </NCollapse>
    </div>

    <NModal :show="zpl !== null" preset="card" :title="t('labels.showZpl')" class="zpl-modal" @update:show="(v: boolean) => !v && (zpl = null)">
      <NText depth="3" tag="p" style="margin-top: 0">{{ t('labels.zplNote') }}</NText>
      <pre class="zpl">{{ zpl }}</pre>
    </NModal>
    <ItemEditDialog :sku="editing" @close="editing = null" @saved="store.refreshPreview()" />
  </FrozenPage>
</template>

<style scoped>
.page {
  max-width: calc(1400px * var(--oc-scale, 1));
}
.toolbar {
  display: flex;
  flex-wrap: wrap;
  gap: calc(8px * var(--oc-scale, 1));
  align-items: center;
  margin-bottom: calc(10px * var(--oc-scale, 1));
}
.output-title {
  display: inline-flex;
  align-items: center;
  gap: calc(8px * var(--oc-scale, 1));
}
.layout {
  width: calc(240px * var(--oc-scale, 1));
}
.payload {
  width: calc(260px * var(--oc-scale, 1));
}
.body {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: calc(12px * var(--oc-scale, 1));
  padding-top: calc(12px * var(--oc-scale, 1));
}
/* Preview and output side by side on the desktop, the output a narrow column. */
.top {
  display: grid;
  grid-template-columns: minmax(0, 1fr) calc(320px * var(--oc-scale, 1));
  gap: calc(12px * var(--oc-scale, 1));
  align-items: start;
}
.top.mobile {
  grid-template-columns: minmax(0, 1fr);
}
.add {
  display: flex;
  flex-wrap: wrap;
  gap: calc(8px * var(--oc-scale, 1));
  align-items: center;
}
.add .search {
  flex: 1 1 calc(320px * var(--oc-scale, 1));
  max-width: calc(560px * var(--oc-scale, 1));
}
.add.mobile .search {
  max-width: none;
}
.cluster {
  width: calc(220px * var(--oc-scale, 1));
}
.add.mobile .cluster {
  flex: 1 1 auto;
}
.entries-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.switch {
  display: flex;
  align-items: center;
  gap: calc(6px * var(--oc-scale, 1));
}
.empty {
  margin: calc(16px * var(--oc-scale, 1)) 0;
}
.problem {
  margin-bottom: calc(6px * var(--oc-scale, 1));
}
/* A long job scrolls inside the preview, so Add and the list stay close below it. */
.sheet {
  display: grid;
  gap: calc(6px * var(--oc-scale, 1));
  max-height: 45vh;
  overflow: auto;
}
.size {
  font-size: var(--oc-font-small);
}
/* True size on the desktop (the row's width in mm); the phone fits the width. */
.row {
  display: block;
  max-width: 100%;
  height: auto;
  background: #fff; /* oc-allow-colour: label stock is white in both themes */
  box-shadow: 0 0 0 1px var(--oc-line);
}
.copies {
  width: calc(170px * var(--oc-scale, 1));
}
.queues {
  display: flex;
  flex-wrap: wrap;
  gap: calc(6px * var(--oc-scale, 1));
  margin-top: calc(8px * var(--oc-scale, 1));
}
.zpl {
  max-height: 60vh;
  overflow: auto;
  font-size: var(--oc-font-small);
  white-space: pre-wrap;
  word-break: break-all;
}
:global(.zpl-modal) {
  width: min(calc(720px * var(--oc-scale, 1)), 95vw);
}
</style>
