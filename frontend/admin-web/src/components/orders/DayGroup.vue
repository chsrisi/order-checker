<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { NButton, NSpin, NTag, NText } from 'naive-ui'
import HighlightText from './HighlightText.vue'
import MarketplaceMark from './MarketplaceMark.vue'
import { api, type Schemas } from '../../api'
import { formatDay, formatShort } from '../../lib/time'
import { dayPairs, matchingPairs } from '../../lib/history'
import { pickupCode, statusLabel, type Order } from '../../lib/orders'
import { t } from '../../i18n'
import { errorText } from '../../lib/errors'
import WorkerDot from '../WorkerDot.vue'

/**
 * One business day in History (V2_ORDERS_DELTA C2): each order of the day next to the scans of
 * that day, whenever they were closed, then the scans that matched no order. An order with no
 * scan (left unscanned, or closed without one) is flagged: operations scan every order. A row
 * opens the order's drawer. While searching it opens by itself and shows
 * only the matching pairs; collapsing it is remembered until the query changes.
 */
const props = defineProps<{ day: Schemas['AdminDayResponse']; q?: string }>()
const emit = defineEmits<{ open: [order: Order] }>()

const manual = ref<boolean | null>(null)
const showAll = ref(false)
watch(
  () => props.q,
  () => {
    manual.value = null
    showAll.value = false
  },
)
const open = computed(() => manual.value ?? !!props.q)

const detail = ref<Schemas['AdminDayDetailResponse'] | null>(null)
const loading = ref(false)
const error = ref<string | null>(null)
let generation = 0

async function load() {
  const mine = ++generation
  loading.value = true
  error.value = null
  try {
    const found = await api().get<Schemas['AdminDayDetailResponse']>(`/admin/history/days/${props.day.day}`)
    if (mine === generation) detail.value = found
  } catch (e) {
    if (mine === generation) error.value = errorText(e)
  } finally {
    if (mine === generation) loading.value = false
  }
}
// A past day can still grow (R4.2): load when opened, and again when its counts change.
watch(
  [open, () => `${props.day.outbound}/${props.day.orders_done}`],
  ([isOpen, counts], [, before]) => {
    if (isOpen && (!detail.value || counts !== before)) void load()
  },
  { immediate: true },
)

const all = computed(() => dayPairs(detail.value?.orders ?? [], detail.value?.scans ?? []))
const matching = computed(() => matchingPairs(all.value, props.q ?? ''))
const shown = computed(() => (props.q && !showAll.value ? matching.value : all.value))
const matches = computed(() => matching.value.rows.length + matching.value.strays.length)
const more = computed(() => all.value.rows.length + all.value.strays.length - matches.value)
</script>

<template>
  <div class="day">
    <button class="head" type="button" :aria-expanded="open" @click="manual = !open">
      <span class="when">{{ open ? '▾' : '▸' }} {{ formatDay(day.day) }}</span>
      <span class="counts">
        <NText>{{ t('day.scans', { n: day.outbound, count: day.outbound }) }}</NText>
        <NText depth="3">{{ t('day.ordersDone', { n: day.orders_done, count: day.orders_done }) }}</NText>
        <NTag v-if="day.orders_unscanned" size="small" type="warning" :bordered="false" data-test="day-unscanned">{{ t('day.unscanned', { n: day.orders_unscanned, count: day.orders_unscanned }) }}</NTag>
      </span>
      <span class="tags"><NTag v-for="tag in day.tags" :key="tag" size="small" round><HighlightText :text="tag" :q="q" /></NTag></span>
      <NTag v-if="q && detail && !loading" size="small" type="success" :bordered="false">{{ t('day.matches', { n: matches, count: matches }) }}</NTag>
    </button>
    <div v-if="open" class="body">
      <NSpin v-if="loading && !detail" size="small" />
      <NText v-else-if="error" type="error">{{ error }}</NText>
      <template v-else>
        <div class="pair head-row"><span>{{ t('day.col.order') }}</span><span>{{ t('day.col.scan') }}</span></div>
        <div
          v-for="r in shown.rows"
          :key="r.order.order_sn"
          class="pair order"
          role="button"
          tabindex="0"
          :aria-label="t('history.order.open', { sn: r.order.order_sn })"
          data-test="day-order-row"
          @click="emit('open', r.order)"
          @keyup.enter="emit('open', r.order)"
        >
          <div>
            <span class="oc-mono"><HighlightText :text="r.order.order_sn" :q="q" /></span>
            <NText v-if="pickupCode(r.order)" type="error"> · <HighlightText :text="pickupCode(r.order)" :q="q" /></NText>
            <MarketplaceMark :platform="r.order.platform" class="row-mark" />
            <NTag v-if="!r.scans.length" size="small" type="warning" :bordered="false" class="row-mark" data-test="not-scanned">{{ t('day.notScanned') }}</NTag>
            <NText depth="3" class="meta" tag="div">
              <HighlightText :text="r.order.shipping_carrier ?? '—'" :q="q" /> · <WorkerDot :name="r.order.owner_user" /><HighlightText :text="r.order.owner_user ?? t('history.unclaimed')" :q="q" /> ·
              <HighlightText :text="r.order.recipient_address?.name ?? '—'" :q="q" />
            </NText>
          </div>
          <div>
            <div v-for="s in r.scans" :key="s.id" class="scan">
              <span class="oc-mono"><HighlightText :text="s.content" :q="q" /></span>
              <NTag v-for="tag in s.tags" :key="tag" size="small" round style="margin-left: calc(6px * var(--oc-scale, 1))"><HighlightText :text="tag" :q="q" /></NTag>
              <NText depth="3" class="meta" tag="div"><WorkerDot :name="s.owner_user" /><HighlightText :text="s.owner_user ?? '—'" :q="q" />{{ t('history.scannedClosed', { scanned: formatShort(s.created_at), closed: formatShort(s.closed_at) }) }}</NText>
            </div>
            <template v-if="!r.scans.length">
              <NText v-if="r.order.done" depth="3" class="meta">{{ t('day.noScan', { at: formatShort(r.order.done_at) }) }}</NText>
              <NText v-else depth="3" class="meta" data-test="left-unscanned">{{ t('day.leftUnscanned', { status: statusLabel(r.order.status), date: formatShort(r.order.ship_by) }) }}</NText>
            </template>
          </div>
        </div>
        <template v-if="shown.strays.length">
          <NText strong class="sub" tag="div">
            {{ t('day.strays', { n: shown.strays.length }) }}
          </NText>
          <div v-for="s in shown.strays" :key="s.id" class="pair">
            <NText depth="3">{{ t('day.noOrder') }}</NText>
            <div class="scan">
              <span class="oc-mono"><HighlightText :text="s.content" :q="q" /></span>
              <NTag v-for="tag in s.tags" :key="tag" size="small" round style="margin-left: calc(6px * var(--oc-scale, 1))"><HighlightText :text="tag" :q="q" /></NTag>
              <NText depth="3" class="meta" tag="div"><WorkerDot :name="s.owner_user" /><HighlightText :text="s.owner_user ?? '—'" :q="q" />{{ t('history.scannedClosed', { scanned: formatShort(s.created_at), closed: formatShort(s.closed_at) }) }}</NText>
            </div>
          </div>
        </template>
        <NText v-if="!shown.rows.length && !shown.strays.length" depth="3">{{ t('day.none') }}</NText>
        <NButton v-if="q && (more > 0 || showAll)" size="small" text type="primary" style="margin-top: calc(6px * var(--oc-scale, 1))" @click="showAll = !showAll">
          {{ showAll ? t('day.onlyMatching') : t('day.showAll', { n: more }) }}
        </NButton>
      </template>
    </div>
  </div>
</template>

<style scoped>
.row-mark {
  margin-left: calc(6px * var(--oc-scale, 1));
}
.day {
  border: 1px solid var(--oc-line);
  border-radius: 6px;
  margin-bottom: calc(8px * var(--oc-scale, 1));
}
.head {
  all: unset;
  box-sizing: border-box;
  width: 100%;
  display: flex;
  flex-wrap: wrap;
  gap: calc(6px * var(--oc-scale, 1)) calc(14px * var(--oc-scale, 1));
  align-items: center;
  padding: calc(10px * var(--oc-scale, 1)) calc(12px * var(--oc-scale, 1));
  cursor: pointer;
}
.when {
  font-weight: 600;
  min-width: calc(140px * var(--oc-scale, 1));
}
.counts {
  display: inline-flex;
  gap: calc(6px * var(--oc-scale, 1));
}
.tags {
  display: inline-flex;
  flex-wrap: wrap;
  gap: calc(4px * var(--oc-scale, 1));
}
.body {
  border-top: 1px solid var(--oc-line);
  padding: calc(10px * var(--oc-scale, 1)) calc(12px * var(--oc-scale, 1));
}
.pair {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: calc(4px * var(--oc-scale, 1)) calc(16px * var(--oc-scale, 1));
  padding: calc(6px * var(--oc-scale, 1)) 0;
  border-bottom: 1px solid var(--oc-line-soft);
  font-size: var(--oc-font-note);
}
.order {
  cursor: pointer;
}
.order:hover,
.order:focus-visible {
  background: var(--oc-fill);
}
.head-row {
  font-weight: 600;
  opacity: 0.7;
}
.scan + .scan {
  margin-top: calc(4px * var(--oc-scale, 1));
}
.sub {
  margin: calc(10px * var(--oc-scale, 1)) 0 calc(4px * var(--oc-scale, 1));
}
.meta {
  font-size: var(--oc-font-note);
}
@media (max-width: 599px) {
  .pair {
    grid-template-columns: 1fr;
  }
  .head-row {
    display: none;
  }
}
</style>
