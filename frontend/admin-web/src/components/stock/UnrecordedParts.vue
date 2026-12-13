<script setup lang="ts">
import { computed, h, onMounted } from 'vue'
import { NAlert, NButton, NDataTable, NEmpty, NSpin, NText, type DataTableColumns } from 'naive-ui'
import FrozenPage from '../FrozenPage.vue'
import { COVERAGE_DAYS, formatShare, unrecordedCsv, useUnrecorded, type UnrecordedPart } from '../../stores/unrecorded'
import { currentLanguage, t } from '../../i18n'
import { errorText } from '../../lib/errors'
import { saveBlob } from '../../lib/download'
import { useIsMobile } from '../../lib/useIsMobile'

/**
 * Parts to record (T13.2, V2_STOCK_DELTA MQ9, MQ14): the parts the last 90 days of orders needed
 * that have no stock at a location, most ordered first, with the coverage they measure.
 */
const emit = defineEmits<{ openItem: [sku: string] }>()
const list = useUnrecorded()
const mobile = useIsMobile()
onMounted(() => void list.load())

const parts = computed(() => list.coverage?.unrecorded ?? [])
const summary = computed(() => {
  const c = list.coverage
  if (!c || list.share == null) return null
  return t('stock.unrecorded.coverage', { located: c.located, sold: c.sold, days: c.days, pct: formatShare(list.share, currentLanguage()) })
})

function exportCsv() {
  saveBlob(new Blob([unrecordedCsv(parts.value)], { type: 'text/csv' }), `parts-to-record-${COVERAGE_DAYS}d.csv`)
}

const columns = computed<DataTableColumns<UnrecordedPart>>(() => [
  { title: t('stock.col.sku'), key: 'sku', width: 140 },
  { title: t('stock.col.name'), key: 'item_name', ellipsis: { tooltip: true }, render: (r) => r.item_name ?? h(NText, { depth: 3 }, () => t('order.unknownItem')) },
  { title: t('stock.unrecorded.lines'), key: 'lines', width: 120, align: 'right' },
  { title: t('stock.unrecorded.unlocated'), key: 'unlocated_qty', width: 150, align: 'right', render: (r) => (r.unlocated_qty ? `${r.unlocated_qty}` : '—') },
])
const rowProps = (row: UnrecordedPart) => ({ style: 'cursor: pointer', onClick: () => emit('openItem', row.sku) })
</script>

<template>
  <FrozenPage nested data-testid="unrecorded-page">
    <template #header>
      <div class="toolbar">
        <NText v-if="summary" strong>{{ summary }}</NText>
        <NButton size="small" :disabled="!parts.length" @click="exportCsv">{{ t('outbound.export') }}</NButton>
      </div>
      <NAlert v-if="list.error" type="error" :show-icon="false" class="hint">{{ t('stock.unrecorded.loadFailed', { error: errorText(list.error) }) }}</NAlert>
    </template>
    <NText depth="3" class="hint">{{ t('stock.unrecorded.hint') }}</NText>
    <NSpin :show="list.loading && !list.coverage" class="frozen-grow">
      <NEmpty v-if="list.coverage && !parts.length" :description="t('stock.unrecorded.none')" />
      <template v-else-if="mobile">
        <div v-for="p in parts" :key="p.sku" class="mcard" @click="emit('openItem', p.sku)">
          <div class="mrow">
            <strong>{{ p.sku }}</strong>
            <NText depth="3">{{ t('stock.unrecorded.lines') }}: {{ p.lines }}</NText>
          </div>
          <NText>{{ p.item_name ?? t('order.unknownItem') }}</NText>
        </div>
      </template>
      <NDataTable
        v-else
        class="frozen-grow"
        flex-height
        :columns="columns"
        :data="parts"
        :row-key="(r: UnrecordedPart) => r.sku"
        :row-props="rowProps"
        :pagination="{ pageSize: 50 }"
        size="small"
        data-testid="unrecorded-table"
      />
    </NSpin>
  </FrozenPage>
</template>

<style scoped>
.toolbar {
  display: flex;
  flex-wrap: wrap;
  gap: calc(8px * var(--oc-scale, 1)) calc(16px * var(--oc-scale, 1));
  align-items: center;
  justify-content: space-between;
  margin-bottom: calc(4px * var(--oc-scale, 1));
}
.hint {
  display: block;
  margin-bottom: calc(8px * var(--oc-scale, 1));
}
.mcard {
  padding: calc(10px * var(--oc-scale, 1)) 0;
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
