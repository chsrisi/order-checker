<script setup lang="ts">
import { computed } from 'vue'
import { NButton, NEmpty, NSpin } from 'naive-ui'
import FrozenPage from '../FrozenPage.vue'
import OrderCard from './OrderCard.vue'
import GroupToggle from './GroupToggle.vue'
import PackedDivider from './PackedDivider.vue'
import OrderFilters from './OrderFilters.vue'
import SyncActions from './SyncActions.vue'
import { useOrders } from '../../stores/orders'
import { useOrdersBoard } from '../../stores/ordersBoard'
import { groupByStatus, statusLabel } from '../../lib/orders'
import { t } from '../../i18n'

/** The order list on its own: mobile's Orders tab. */
const store = useOrders()
const board = useOrdersBoard()
const groups = computed(() => groupByStatus(board.filtered, store.packed))
const packedCount = (list: { order_sn: string }[]) => list.filter((o) => store.packed.has(o.order_sn)).length
const isPacked = (o: { order_sn: string } | undefined) => !!o && store.packed.has(o.order_sn)
const firstPacked = (list: { order_sn: string }[], i: number) => isPacked(list[i]) && !isPacked(list[i - 1])
</script>

<template>
  <FrozenPage nested data-testid="ongoing-page">
    <template #header>
      <!-- the tab says Orders: no title row (T19.5) -->
      <OrderFilters>
        <template #actions><SyncActions /></template>
      </OrderFilters>
    </template>

    <NSpin v-if="!store.loaded.orders" class="oc-loading" />
    <NEmpty v-else-if="store.orders.length === 0" class="oc-empty" :description="t('orders.noOngoing')" />
    <NEmpty v-else-if="board.filtered.length === 0" class="oc-empty" :description="t('orders.noMatch')">
      <template #extra><NButton size="small" @click="board.clearFilters()">{{ t('orders.clearFilters') }}</NButton></template>
    </NEmpty>
    <div v-else class="list">
      <section v-for="g in groups" :key="g.status">
        <GroupToggle :label="statusLabel(g.status)" :count="g.orders.length" :collapsed="board.collapsed.has(g.status)" @toggle="board.toggleGroup(g.status)" />
        <template v-if="!board.collapsed.has(g.status)">
          <template v-for="(o, i) in g.orders" :key="o.order_sn">
            <PackedDivider v-if="firstPacked(g.orders, i)" :count="packedCount(g.orders)" />
            <OrderCard
              :order="o"
              :picks="store.picks"
              :packed="store.packed.has(o.order_sn)"
              :partly="board.partly.has(o.order_sn)"
              :ticked="store.ticked.has(o.order_sn)"
              :scans="store.scans"
              show-scans
              @toggle-tick="store.toggleTick(o.order_sn)"
            />
          </template>
        </template>
      </section>
    </div>
  </FrozenPage>
</template>

<style scoped>
</style>
