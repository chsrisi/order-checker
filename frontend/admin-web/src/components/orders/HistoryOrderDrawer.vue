<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { NAlert, NDrawer, NDrawerContent, NSpin, NTag, NText } from 'naive-ui'
import MarketplaceMark from './MarketplaceMark.vue'
import WorkerDot from '../WorkerDot.vue'
import { api } from '../../api'
import { errorText } from '../../lib/errors'
import { formatShort } from '../../lib/time'
import { orderStateLabel, pickupCode, progress, skuLabel, statusLabel, type Order, type PickEntry } from '../../lib/orders'
import { displayLocations } from '../../lib/locations'
import { useIsMobile } from '../../lib/useIsMobile'
import { useLayout } from '../../stores/layout'
import { t } from '../../i18n'

/**
 * One order of History, opened from its row in a day: what it held, item by item, against what
 * was picked (scanned) for it (`GET /admin/orders/{sn}/picks`), its packages and its times.
 * A side drawer on desktop, full width on a phone.
 */
const props = defineProps<{ order: Order | null }>()
const emit = defineEmits<{ close: [] }>()

const mobile = useIsMobile()
const layout = useLayout()
void layout.ensure()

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
const stateType = { not_started: 'default', partial: 'warning', done: 'success', extra: 'error' } as const
const lineType = { none: 'default', partial: 'warning', done: 'success', over: 'error' } as const
</script>

<template>
  <NDrawer :show="!!order" :width="mobile ? '100%' : 520" placement="right" @update:show="(v: boolean) => !v && emit('close')">
    <NDrawerContent v-if="order" closable body-content-style="padding: 12px 16px" data-test="history-order-drawer">
      <template #header>
        <span class="mono">{{ order.order_sn }}</span>
        <NText v-if="code" type="error" strong class="code">{{ code }}</NText>
      </template>

      <div class="tags">
        <MarketplaceMark :platform="order.platform" />
        <NTag size="small" :bordered="false" :type="order.done ? 'success' : 'info'" data-test="drawer-status">{{ statusLabel(order.status) }}</NTag>
        <NTag v-if="p" size="small" :type="stateType[p.state]" :bordered="false">{{ t('order.skuProgress', { state: orderStateLabel(p.state), done: p.touchedSkus, total: p.requiredSkus }) }}</NTag>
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

      <h4 class="section">
        {{ t('history.order.items') }}<NText depth="3" class="hint">{{ t('history.order.pickedOfRequired') }}</NText>
      </h4>
      <NAlert v-if="error" type="error" :show-icon="false">{{ error }}</NAlert>
      <NSpin v-else-if="loading" size="small" />
      <template v-else-if="p">
        <NText v-if="!p.lines.length" depth="3" class="block">{{ t('history.order.noItems') }}</NText>
        <div v-for="line in p.lines" :key="line.sku" class="sku" data-test="drawer-line">
          <div class="sku-text">
            <div>{{ line.name }}</div>
            <NText depth="3" class="small">{{ skuLabel(line.sku) }}<template v-if="line.location"> · {{ displayLocations(line.location, layout.index) }}</template></NText>
          </div>
          <NTag size="small" :type="lineType[line.state]" :bordered="false" data-test="drawer-qty">{{ line.picked }} / {{ line.required }}</NTag>
        </div>
        <NText v-if="p.lines.length && !picks.length" depth="3" class="block">{{ t('history.order.noPicks') }}</NText>
      </template>

      <template v-if="order.info?.length">
        <h4 class="section">{{ t('history.order.packages') }}</h4>
        <div v-for="pkg in order.info" :key="pkg.id" class="pkg" :class="{ gone: pkg.live === false }">
          <span class="mono">{{ pkg.tracking_number ?? '—' }}</span>
          <NText depth="3" class="small">
            {{ pkg.logistics_status ?? '' }}<template v-if="pkg.live === false"> · {{ t('history.order.replaced') }}</template>
          </NText>
        </div>
      </template>
      <NText v-if="notes.length" depth="3" class="block">{{ t('order.note', { notes: notes.join(' · ') }) }}</NText>
    </NDrawerContent>
  </NDrawer>
</template>

<style scoped>
.code {
  margin-left: 10px;
}
.tags {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  align-items: center;
}
.meta {
  margin-top: 6px;
  font-size: calc(13px * var(--oc-scale, 1));
}
.block {
  display: block;
  font-size: calc(13px * var(--oc-scale, 1));
  margin-top: 4px;
}
.section {
  margin: 16px 0 4px;
  font-size: calc(14px * var(--oc-scale, 1));
  display: flex;
  justify-content: space-between;
  gap: 8px;
}
.hint {
  font-weight: normal;
  font-size: calc(12px * var(--oc-scale, 1));
}
.sku {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  padding: 6px 0;
  border-bottom: 1px solid var(--n-border-color, rgba(128, 128, 128, 0.15));
}
.sku-text {
  min-width: 0;
  overflow-wrap: anywhere;
}
.small {
  font-size: calc(12px * var(--oc-scale, 1));
}
.pkg {
  display: flex;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 2px 8px;
  padding: 4px 0;
}
.pkg.gone .mono {
  text-decoration: line-through;
  opacity: 0.6;
}
.mono {
  font-family: ui-monospace, monospace;
  word-break: break-all;
}
</style>
