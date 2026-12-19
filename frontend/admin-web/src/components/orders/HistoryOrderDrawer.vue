<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { NAlert, NSpin, NTag, NText } from 'naive-ui'
import MarketplaceMark from './MarketplaceMark.vue'
import OrderLines from './OrderLines.vue'
import TrayPanel from '../TrayPanel.vue'
import WorkerDot from '../WorkerDot.vue'
import { api } from '../../api'
import { errorText } from '../../lib/errors'
import { formatShort } from '../../lib/time'
import { ORDER_STATE_TAG, orderStateLabel, pickupCode, progress, statusLabel, type Order, type PickEntry } from '../../lib/orders'
import { t } from '../../i18n'

/**
 * One order of History, opened from its row in a day: what it held, item by item, against what
 * was picked (scanned) for it (`GET /admin/orders/{sn}/picks`), its packages and its times.
 * Drawn on the console's tray (components/TrayPanel.vue): a side drawer on desktop, everything under
 * the app bar on a phone.
 */
const props = defineProps<{ order: Order | null }>()
const emit = defineEmits<{ close: [] }>()

const picks = ref<PickEntry[]>([])
const loading = ref(false)
const error = ref<string | null>(null)
let generation = 0

watch(
  () => props.order?.order_sn,
  async (sn) => {
    const mine = ++generation
    picks.value = []
    error.value = null
    if (!sn) return
    loading.value = true
    try {
      const found = await api().get<PickEntry[]>(`/admin/orders/${encodeURIComponent(sn)}/picks`)
      if (mine === generation) picks.value = found
    } catch (e) {
      if (mine === generation) error.value = errorText(e)
    } finally {
      if (mine === generation) loading.value = false
    }
  },
  { immediate: true },
)

const p = computed(() => (props.order ? progress(props.order, picks.value) : null))
const code = computed(() => (props.order ? pickupCode(props.order) : null))
const created = computed(() => props.order?.ready_at ?? props.order?.first_seen_at ?? null)
const notes = computed(() => (props.order?.info ?? []).map((i) => i.note).filter(Boolean))
</script>

<template>
  <TrayPanel :show="!!order" @close="emit('close')">
    <template #title>
      <template v-if="order">
        <span class="oc-mono">{{ order.order_sn }}</span>
        <NText v-if="code" type="error" strong class="code">{{ code }}</NText>
      </template>
    </template>
    <div v-if="order" data-test="history-order-drawer">
      <div class="tags">
        <MarketplaceMark :platform="order.platform" />
        <NTag size="small" :bordered="false" :type="order.done ? 'success' : 'info'" data-test="drawer-status">{{ statusLabel(order.status) }}</NTag>
        <NTag v-if="p" size="small" :type="ORDER_STATE_TAG[p.state]" :bordered="false">{{ t('order.skuProgress', { state: orderStateLabel(p.state), done: p.touchedSkus, total: p.requiredSkus }) }}</NTag>
      </div>
      <div class="meta">
        <NText depth="3"><WorkerDot :name="order.owner_user" />{{ order.owner_user ?? t('history.unclaimed') }}</NText>
        <NText v-if="order.shipping_carrier || order.delivery_option" depth="3"> · {{ [order.shipping_carrier, order.delivery_option].filter(Boolean).join(' · ') }}</NText>
      </div>
      <NText v-if="order.recipient_address" depth="3" class="block">{{ order.recipient_address.name ?? '—' }} ({{ order.recipient_address.city ?? '—' }})</NText>
      <NText depth="3" class="block" data-test="drawer-times">
        <template v-if="created">{{ t('order.created', { when: formatShort(created) }) }} · </template>{{ t('order.shipBy', { date: formatShort(order.ship_by) }) }} ·
        {{ order.done ? t('history.closedAt', { at: formatShort(order.done_at) }) : t('history.order.notClosed') }}
      </NText>

      <h4 class="oc-h4 section">
        {{ t('history.order.items') }}<NText depth="3" class="hint">{{ t('history.order.pickedOfRequired') }}</NText>
      </h4>
      <NAlert v-if="error" type="error" :show-icon="false">{{ error }}</NAlert>
      <NSpin v-else-if="loading" size="small" />
      <template v-else-if="p">
        <NText v-if="!p.lines.length" depth="3" class="block">{{ t('history.order.noItems') }}</NText>
        <OrderLines :lines="p.lines" />
        <NText v-if="p.lines.length && !picks.length" depth="3" class="block">{{ t('history.order.noPicks') }}</NText>
      </template>

      <template v-if="order.info?.length">
        <h4 class="oc-h4 section">{{ t('history.order.packages') }}</h4>
        <div v-for="pkg in order.info" :key="pkg.id" class="pkg" :class="{ gone: pkg.live === false }">
          <span class="oc-mono">{{ pkg.tracking_number ?? '—' }}</span>
          <NText depth="3" class="small">
            {{ pkg.logistics_status ?? '' }}<template v-if="pkg.live === false"> · {{ t('history.order.replaced') }}</template>
          </NText>
        </div>
      </template>
      <NText v-if="notes.length" depth="3" class="block">{{ t('order.note', { notes: notes.join(' · ') }) }}</NText>
    </div>
  </TrayPanel>
</template>

<style scoped>
.code {
  margin-left: calc(10px * var(--oc-scale, 1));
}
.tags {
  display: flex;
  flex-wrap: wrap;
  gap: calc(6px * var(--oc-scale, 1));
  align-items: center;
}
.meta {
  margin-top: calc(6px * var(--oc-scale, 1));
  font-size: var(--oc-font-note);
}
.block {
  display: block;
  font-size: var(--oc-font-note);
  margin-top: calc(4px * var(--oc-scale, 1));
}
.section {
  margin: calc(16px * var(--oc-scale, 1)) 0 calc(4px * var(--oc-scale, 1));
  display: flex;
  justify-content: space-between;
  gap: calc(8px * var(--oc-scale, 1));
}
.hint {
  font-weight: normal;
}
.small {
  font-size: var(--oc-font-note);
}
.pkg {
  display: flex;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: calc(2px * var(--oc-scale, 1)) calc(8px * var(--oc-scale, 1));
  padding: calc(4px * var(--oc-scale, 1)) 0;
}
.pkg.gone .oc-mono {
  text-decoration: line-through;
  opacity: 0.6;
}
</style>
