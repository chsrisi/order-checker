<script setup lang="ts">
import { NButton, NInput, NRadioButton, NRadioGroup, NSelect, NSwitch, NText } from 'naive-ui'
import { useOrders } from '../../stores/orders'
import { useOrdersBoard } from '../../stores/ordersBoard'
import { marketplaceName } from '../../lib/orders'
import { t } from '../../i18n'

/**
 * The order head on two rows (T19.5, spec option C): the title (slot `lead`), search, type
 * chips and the actions (slot `actions`: *Sync orders*); then couriers, marketplace, the toggle and
 * the count line. Both rows wrap on a narrow screen.
 */
const data = useOrders()
const board = useOrdersBoard()
</script>

<template>
  <div class="ohead" data-test="order-head">
    <div class="row" data-test="order-head-row1">
      <slot name="lead" />
      <NInput v-model:value="board.query" size="small" class="search" :placeholder="t('orders.filter.search')" clearable />
      <NRadioGroup v-model:value="board.category" size="small">
        <NRadioButton value="all">{{ t('orders.filter.all') }}</NRadioButton>
        <NRadioButton value="instant">{{ t('orders.filter.instant') }}</NRadioButton>
        <NRadioButton value="regular">{{ t('orders.filter.regular') }}</NRadioButton>
      </NRadioGroup>
      <slot name="actions" />
    </div>
    <div class="row" data-test="order-head-row2">
      <NSelect
        v-model:value="board.courier"
        size="small"
        class="pick"
        :options="board.couriers.map((c) => ({ label: c, value: c }))"
        :placeholder="t('orders.filter.allCouriers')"
        clearable
      />
      <NSelect
        v-if="board.platforms.length > 1 || board.platform"
        v-model:value="board.platform"
        size="small"
        class="pick"
        :options="board.platforms.map((p) => ({ label: marketplaceName(p), value: p }))"
        :placeholder="t('orders.filter.allMarketplaces')"
        clearable
        data-test="orders-marketplace"
      />
      <label class="switch"><NSwitch v-model:value="board.hideDone" size="small" /> {{ t('orders.filter.hideDone') }}</label>
      <NButton v-if="board.filtersActive" size="small" text type="primary" @click="board.clearFilters()">{{ t('orders.clearFilters') }}</NButton>
      <NText depth="3" class="count" data-test="order-count">
        {{ t('orders.count', { shown: board.filtered.length, total: data.orders.length, packed: data.packed.size })
        }}{{ board.partly.size ? t('orders.count.partly', { n: board.partly.size }) : '' }}{{ t('orders.count.ticked', { n: data.ticked.size }) }}
      </NText>
    </div>
  </div>
</template>

<style scoped>
.ohead {
  display: flex;
  flex-direction: column;
  gap: calc(6px * var(--oc-scale, 1));
  padding-bottom: calc(6px * var(--oc-scale, 1));
}
.row {
  display: flex;
  flex-wrap: wrap;
  gap: calc(6px * var(--oc-scale, 1)) calc(8px * var(--oc-scale, 1));
  align-items: center;
}
.search {
  flex: 1 1 calc(160px * var(--oc-scale, 1));
  min-width: 0;
}
.pick {
  width: calc(170px * var(--oc-scale, 1));
}
.switch {
  display: inline-flex;
  gap: calc(6px * var(--oc-scale, 1));
  align-items: center;
  font-size: var(--oc-font-note);
  cursor: pointer;
}
.count {
  margin-left: auto;
  font-size: var(--oc-font-note);
}
</style>
