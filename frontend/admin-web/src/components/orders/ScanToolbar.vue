<script setup lang="ts">
import { ref } from 'vue'
import { NAlert, NButton, NCheckbox, NTag, NText, useMessage } from 'naive-ui'
import { useOrders } from '../../stores/orders'
import { useOrdersBoard } from '../../stores/ordersBoard'
import { api } from '../../api'
import { saveBlob } from '../../lib/download'
import { t } from '../../i18n'
import { errorText } from '../../lib/errors'

/** Outbound header: Export CSV, tag chips (Q45: courier borrowed from the order), last close, select all shown. */
const data = useOrders()
const board = useOrdersBoard()
const message = useMessage()
const exporting = ref(false)

async function exportCsv() {
  exporting.value = true
  try {
    const { blob, name } = await api().file('/admin/export/scans')
    saveBlob(blob, name ?? 'outbound_scans.csv')
  } catch (e) {
    message.error(t('outbound.exportFailed', { error: errorText(e) }))
  } finally {
    exporting.value = false
  }
}
</script>

<template>
  <!-- two rows like the order head (T19.5): title, tags, Export; then select all and the count -->
  <div class="toolbar" data-test="scan-head-row1">
    <NText strong class="title">{{ t('outbound.title') }}</NText>
    <div class="tags">
      <NTag size="small" :checked="board.tag === null" checkable @update:checked="board.tag = null">{{ t('outbound.allTags') }}</NTag>
      <NTag v-for="tag in board.tags" :key="tag" size="small" checkable :checked="board.tag === tag" @update:checked="(on: boolean) => (board.tag = on ? tag : null)">{{ tag }}</NTag>
    </div>
    <NButton size="small" :loading="exporting" @click="exportCsv">{{ t('outbound.export') }}</NButton>
  </div>
  <NAlert v-if="data.lastClose" type="success" closable style="margin-bottom: calc(6px * var(--oc-scale, 1))" @close="data.lastClose = null">
    {{ t('outbound.lastClose', { scans: data.lastClose.outbound, orders: data.lastClose.orders_done })
    }}{{ data.lastClose.unknown ? t('outbound.lastCloseUnknown', { n: data.lastClose.unknown }) : '' }}.
  </NAlert>
  <div class="select-row" data-test="scan-head-row2">
    <NCheckbox
      :checked="board.allShownSelected"
      :indeterminate="board.selected.size > 0 && !board.allShownSelected"
      :disabled="!board.shown.length"
      @update:checked="board.toggleAllShown()"
    >
      {{ board.selected.size ? t('outbound.selected', { n: board.selected.size }) : t('outbound.selectAll') }}
    </NCheckbox>
    <NText depth="3">{{ t('outbound.shownOf', { shown: board.shown.length, total: data.scans.length }) }}</NText>
  </div>
</template>

<style scoped>
.toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: calc(6px * var(--oc-scale, 1)) calc(8px * var(--oc-scale, 1));
  margin-bottom: calc(6px * var(--oc-scale, 1));
}
.title {
  font-size: var(--oc-title);
  white-space: nowrap;
}
.tags {
  display: flex;
  flex-wrap: wrap;
  gap: calc(6px * var(--oc-scale, 1));
  flex: 1;
  min-width: 0;
}
.select-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  min-height: calc(28px * var(--oc-scale, 1));
  padding: 0 2px calc(6px * var(--oc-scale, 1));
  font-size: var(--oc-font-note);
}
</style>
