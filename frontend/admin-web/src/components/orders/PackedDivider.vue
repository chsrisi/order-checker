<script setup lang="ts">
import { t } from '../../i18n'

/** The line above a group's packed orders on the Orders boards: "packed · n". */
defineProps<{ count: number }>()
</script>

<template>
  <div class="divider"><span>{{ t('orders.packedDivider', { n: count }) }}</span></div>
</template>

<style scoped>
.divider {
  display: flex;
  align-items: center;
  gap: calc(8px * var(--oc-scale, 1));
  margin: calc(10px * var(--oc-scale, 1)) 0 calc(8px * var(--oc-scale, 1));
  font-size: var(--oc-font-small);
  opacity: 0.7;
}
.divider::before,
.divider::after {
  content: '';
  flex: 1;
  border-top: 1px dashed var(--oc-line-strong);
}
</style>
