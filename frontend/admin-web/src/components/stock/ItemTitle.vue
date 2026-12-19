<script setup lang="ts">
import { NText } from 'naive-ui'
import { t } from '../../i18n'

/** An item's title: SKU, name and the barcode it was found by. The item card's head and the phone tray's title row. */
defineProps<{ sku: string; name?: string | null; barcode?: string | null }>()
</script>

<template>
  <div>
    <div class="sku">{{ sku }}</div>
    <NText>{{ name ?? t('order.unknownItem') }}</NText>
    <div v-if="barcode"><NText depth="3">{{ t('item.barcode', { code: barcode }) }}</NText></div>
  </div>
</template>

<style scoped>
.sku {
  font-weight: 600;
  font-size: calc(16px * var(--oc-scale, 1));
}
</style>
