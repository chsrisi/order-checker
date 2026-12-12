<script setup lang="ts">
import { NButton, NInput, NRadioButton, NRadioGroup, NSelect, NSwitch, NText } from 'naive-ui'
import { useOrders } from '../../stores/orders'
import { useOrdersBoard } from '../../stores/ordersBoard'
import { marketplaceName } from '../../lib/orders'
import { t } from '../../i18n'

/** The inline order filters (A3) and the count line. */
const data = useOrders()
const board = useOrdersBoard()
</script>

<template>
  <div class="filters">
    <NInput v-model:value="board.query" size="small" :placeholder="t('orders.filter.search')" clearable />
    <NRadioGroup v-model:value="board.category" size="small">
      <NRadioButton value="all">{{ t('orders.filter.all') }}</NRadioButton>
      <NRadioButton value="instant">{{ t('orders.filter.instant') }}</NRadioButton>
      <NRadioButton value="regular">{{ t('orders.filter.regular') }}</NRadioButton>
    </NRadioGroup>
    <NSelect
      v-model:value="board.courier"
      size="small"
      :options="board.couriers.map((c) => ({ label: c, value: c }))"
      :placeholder="t('orders.filter.allCouriers')"
      clearable
      style="width: 180px"
    />
    <NSelect
      v-if="board.platforms.length > 1 || board.platform"
      v-model:value="board.platform"
      size="small"
      :options="board.platforms.map((p) => ({ label: marketplaceName(p), value: p }))"
      :placeholder="t('orders.filter.allMarketplaces')"
      clearable
      style="width: 170px"
      data-test="orders-marketplace"
    />
    <label class="switch"><NSwitch v-model:value="board.hideDone" size="small" /> {{ t('orders.filter.hideDone') }}</label>
    <NButton v-if="board.filtersActive" size="small" text type="primary" @click="board.clearFilters()">{{ t('orders.clearFilters') }}</NButton>
  </div>
  <NText depth="3" class="count">
    {{ t('orders.count', { shown: board.filtered.length, total: data.orders.length, packed: data.packed.size })
    }}{{ board.partly.size ? t('orders.count.partly', { n: board.partly.size }) : '' }}{{ t('orders.count.ticked', { n: data.ticked.size }) }}
  </NText>
</template>

<style scoped>
.filters {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
  margin: 10px 0 6px;
}
.filters > :first-child {
  flex: 1 1 220px;
}
.switch {
  display: inline-flex;
  gap: 6px;
  align-items: center;
  font-size: 13px;
  cursor: pointer;
}
.count {
  display: block;
  font-size: 13px;
  margin-bottom: 8px;
}
</style>
