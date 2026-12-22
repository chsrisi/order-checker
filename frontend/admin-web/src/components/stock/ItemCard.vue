<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import { NButton, NEmpty, NSpin, NText } from 'naive-ui'
import { withQuery } from '../../api/http'
import { usePaged } from '../../lib/usePaged'
import { formatShort } from '../../lib/time'
import { changeText, describeChange, ordersNeeding, type ItemStock, type StockChange } from '../../lib/stock'
import { useOrders } from '../../stores/orders'
import { useLayout } from '../../stores/layout'
import { useAccount } from '../../stores/account'
import ItemEditDialog from '../labels/ItemEditDialog.vue'
import { displayLocation } from '../../lib/locations'
import ItemTitle from './ItemTitle.vue'
import { t } from '../../i18n'

/**
 * One item (V2_UX §2.11): locations with quantities, the ongoing orders that need it, and its
 * last changes. The same content as the scanner's Finder card (T6.15d).
 */
/** `bare`: inside a tray, which draws the title (SKU, name, barcode) and the ✕ itself. */
const props = defineProps<{ item: ItemStock; barcode?: string | null; bare?: boolean }>()
const emit = defineEmits<{ close: []; allChanges: [sku: string] }>()
const orders = useOrders()
const account = useAccount()
// T22.6: the item's label fields, for admins who may change item data (`warehouse.import`).
const editing = ref<string | null>(null)
const layout = useLayout()
const show = (l: string) => displayLocation(l, layout.index)
const needs = computed(() => ordersNeeding(props.item.sku, orders.orders))
const changes = usePaged<StockChange>((offset) =>
  withQuery('/admin/stock-changes', { sku: props.item.sku, limit: 5, offset }),
)
watch(() => props.item.sku, () => changes.reload(), { immediate: true })
</script>

<template>
  <div class="card">
    <div v-if="!bare" class="head">
      <ItemTitle :sku="item.sku" :name="item.name" :barcode="barcode" />
      <div class="head-actions">
        <NButton v-if="account.can('warehouse.import')" quaternary size="small" data-testid="item-card-edit" @click="editing = item.sku">{{ t('labels.editItem') }}</NButton>
        <NButton quaternary size="small" :aria-label="t('common.close')" @click="emit('close')">✕</NButton>
      </div>
    </div>
    <div v-if="bare && account.can('warehouse.import')" class="bare-actions">
      <NButton size="small" data-testid="item-card-edit" @click="editing = item.sku">{{ t('labels.editItem') }}</NButton>
    </div>
    <ItemEditDialog :sku="editing" @close="editing = null" />

    <section>
      <h4 class="oc-h4">{{ t('item.locations') }}</h4>
      <div v-for="l in item.locations" :key="l.location ?? ''" class="row">
        <span>{{ l.location ? show(l.location) : t('stock.noLocationLabel') }}</span><strong>{{ l.qty }}</strong>
      </div>
      <div class="row total"><span>{{ t('item.total') }}</span><strong>{{ item.total }}</strong></div>
    </section>
    <!-- The phone tray puts the map here, right under the location lines. -->
    <slot name="after-locations" />

    <section>
      <h4 class="oc-h4">{{ t('item.neededBy', { n: needs.length, count: needs.length }) }}</h4>
      <div v-for="n in needs" :key="n.order_sn" class="row">
        <RouterLink :to="{ name: 'orders', query: { find: n.order_sn } }">{{ n.order_sn }}</RouterLink><span>{{ n.qty }}</span>
      </div>
    </section>

    <section>
      <h4 class="oc-h4">{{ t('item.lastChanges') }}</h4>
      <NSpin :show="changes.loading.value">
        <NEmpty v-if="!changes.items.value.length && !changes.loading.value" :description="t('item.noChanges')" size="small" />
        <div v-for="c in changes.items.value" :key="c.id" class="change">
          <NText depth="3">{{ formatShort(c.timestamp) }} · {{ c.actor ?? '—' }}</NText>
          <div>
            {{ describeChange(c, show) }}: {{ changeText(c) }}
          </div>
        </div>
      </NSpin>
      <NButton v-if="changes.total.value > 5" text type="primary" @click="emit('allChanges', item.sku)">
        {{ t('item.seeAll', { n: changes.total.value }) }}
      </NButton>
    </section>
  </div>
</template>

<style scoped>
.card {
  display: flex;
  flex-direction: column;
  gap: calc(14px * var(--oc-scale, 1));
}
.head {
  display: flex;
  justify-content: space-between;
  gap: calc(8px * var(--oc-scale, 1));
}
.row {
  display: flex;
  justify-content: space-between;
  padding: calc(2px * var(--oc-scale, 1)) 0;
}
.total {
  border-top: 1px solid var(--oc-line);
  margin-top: calc(4px * var(--oc-scale, 1));
  padding-top: calc(4px * var(--oc-scale, 1));
}
.change {
  padding: calc(4px * var(--oc-scale, 1)) 0;
  font-size: var(--oc-font-note);
}
.head-actions {
  display: flex;
  align-items: flex-start;
}
.bare-actions {
  display: flex;
  justify-content: flex-end;
}
</style>
