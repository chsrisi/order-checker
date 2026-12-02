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
  <div class="toolbar">
    <NText strong style="font-size: 16px">{{ t('outbound.title') }}</NText>
    <NButton size="small" :loading="exporting" @click="exportCsv">{{ t('outbound.export') }}</NButton>
  </div>
  <div class="tags">
    <NTag :checked="board.tag === null" checkable @update:checked="board.tag = null">{{ t('outbound.allTags') }}</NTag>
    <NTag v-for="tag in board.tags" :key="tag" checkable :checked="board.tag === tag" @update:checked="(on: boolean) => (board.tag = on ? tag : null)">{{ tag }}</NTag>
  </div>
  <NAlert v-if="data.lastClose" type="success" closable style="margin-bottom: 8px" @close="data.lastClose = null">
    {{ t('outbound.lastClose', { scans: data.lastClose.outbound, orders: data.lastClose.orders_done })
    }}{{ data.lastClose.unknown ? t('outbound.lastCloseUnknown', { n: data.lastClose.unknown }) : '' }}.
  </NAlert>
  <div class="select-row">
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
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  min-height: 34px;
}
.tags {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin: 10px 0 8px;
}
.select-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 4px 2px 8px;
  font-size: 13px;
}
</style>
