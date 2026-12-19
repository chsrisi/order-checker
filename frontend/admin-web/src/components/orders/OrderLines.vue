<script setup lang="ts">
import { NTag, NText } from 'naive-ui'
import { LINE_STATE_TAG, skuLabel, type SkuLine } from '../../lib/orders'
import { displayLocations } from '../../lib/locations'
import { useLayout } from '../../stores/layout'

/**
 * An order's lines, item by item: name, SKU and location, and picked / required. The ongoing
 * order card (OrderCard) and History's order tray (HistoryOrderDrawer) both list them so.
 */
defineProps<{ lines: SkuLine[] }>()
const layout = useLayout()
void layout.ensure()
</script>

<template>
  <div v-for="line in lines" :key="line.sku" class="sku" data-test="order-line">
    <div class="sku-text">
      <div>{{ line.name }}</div>
      <NText depth="3" class="small">{{ skuLabel(line.sku) }}<template v-if="line.location"> · {{ displayLocations(line.location, layout.index) }}</template></NText>
    </div>
    <NTag size="small" :type="LINE_STATE_TAG[line.state]" :bordered="false" data-test="order-line-qty">{{ line.picked }} / {{ line.required }}</NTag>
  </div>
</template>

<style scoped>
.sku {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: calc(8px * var(--oc-scale, 1));
  padding: calc(4px * var(--oc-scale, 1)) 0;
}
.sku-text {
  min-width: 0;
  overflow-wrap: anywhere;
}
.small {
  font-size: var(--oc-font-note);
}
</style>
