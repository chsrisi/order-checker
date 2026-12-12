<script setup lang="ts">
import { computed } from 'vue'
import { NEmpty, NSpin } from 'naive-ui'
import FrozenPage from '../FrozenPage.vue'
import CloseAction from './CloseAction.vue'
import ScanRow from './ScanRow.vue'
import ScanToolbar from './ScanToolbar.vue'
import { useOrders } from '../../stores/orders'
import { useOrdersBoard } from '../../stores/ordersBoard'
import { labelIndex, orderForScan } from '../../lib/orders'
import { t } from '../../i18n'

/** The scan list on its own, newest first: mobile's Outbound tab. */
const store = useOrders()
const board = useOrdersBoard()
const index = computed(() => labelIndex(store.orders))
</script>

<template>
  <FrozenPage nested data-testid="outbound-page">
    <template #header><ScanToolbar /></template>
    <NSpin v-if="!store.loaded.scans" style="display: block; margin: 32px auto" />
    <NEmpty v-else-if="board.shown.length === 0" :description="t('outbound.noOpen')" style="margin: 24px 0" />
    <div v-else class="list">
      <ScanRow v-for="s in board.shown" :key="s.id" :scan="s" :packs="orderForScan(index, s)" />
    </div>
    <template #footer><CloseAction /></template>
  </FrozenPage>
</template>
