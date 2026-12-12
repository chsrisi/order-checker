<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { NAlert, NButton, NDatePicker, NEmpty, NInput, NRadioButton, NRadioGroup, NSelect, NSpin, NTag, NText } from 'naive-ui'
import FrozenPage from '../FrozenPage.vue'
import DayGroup from './DayGroup.vue'
import HighlightText from './HighlightText.vue'
import MarketplaceMark from './MarketplaceMark.vue'
import { api, type Schemas } from '../../api'
import { withQuery } from '../../api/http'
import { usePaged } from '../../lib/usePaged'
import { dayOf, formatDay, formatShort } from '../../lib/time'
import { MARKETPLACE_NAMES, packState, pickupCode, statusLabel, type Order, type Outbound } from '../../lib/orders'
import { useOrders } from '../../stores/orders'
import { t } from '../../i18n'

/**
 * History (Delta 9; V2_ORDERS_SPEC §13.3–13.4): by day, completed orders, or closed scans.
 * One search for all three views runs on the server (Q49) within a range of business days; a scan
 * belongs to the day it was made (V2_ORDERS_DELTA Q53).
 * An exact SN, tracking number or label also gets a direct "did it leave?" answer.
 */
type View = 'days' | 'orders' | 'scans'
const MIN_SEARCH = 2
/** A search to run on open, e.g. an order linked from Stock & finder. */
const props = defineProps<{ find?: string | null }>()

const live = useOrders()
const view = ref<View>('days')
const range = ref<[number, number] | null>(null)
const query = ref('')
// Orders view only (T18.9): scans and days have no marketplace.
const platform = ref<string | null>(null)
const platformOptions = Object.entries(MARKETPLACE_NAMES).map(([value, label]) => ({ value, label }))
const applied = ref('')
const input = ref<InstanceType<typeof NInput> | null>(null)

/** The substring search starts at 2 characters; the exact lookup works at any length. */
const q = computed(() => (applied.value.length >= MIN_SEARCH ? applied.value : ''))
const params = (offset: number, limit: number, ranged = true) => ({
  day_from: ranged && range.value ? dayOf(range.value[0]) : null,
  day_to: ranged && range.value ? dayOf(range.value[1]) : null,
  q: q.value || null,
  limit,
  offset,
})
const paths = {
  days: '/admin/history/days',
  orders: '/admin/history/orders',
  scans: '/admin/history/outbound',
}

const days = usePaged<Schemas['AdminDayResponse']>((o) => withQuery(paths.days, params(o, q.value ? 20 : 50)))
const orderParams = (offset: number, limit: number, ranged = true) => ({ ...params(offset, limit, ranged), platform: platform.value })
const orders = usePaged<Order>((o) => withQuery(paths.orders, orderParams(o, 100)))
const scans = usePaged<Outbound>((o) => withQuery(paths.scans, params(o, 100)))
const current = computed(() => ({ days, orders, scans })[view.value])

// How many matches the date range hides (only while searching inside a range).
const outside = ref(0)
async function countOutside() {
  outside.value = 0
  if (!q.value || !range.value) return
  const v = view.value
  try {
    const all = await api().page(withQuery(paths[v], v === 'orders' ? orderParams(0, 1, false) : params(0, 1, false)))
    if (v === view.value) outside.value = Math.max(0, all.total - current.value.total.value)
  } catch {
    // the count line just leaves it out
  }
}

let timer: ReturnType<typeof setTimeout> | undefined
watch(query, (text) => {
  clearTimeout(timer)
  timer = setTimeout(() => (applied.value = text.trim()), 300)
})
function applyNow() {
  clearTimeout(timer)
  applied.value = query.value.trim()
}
function clearSearch() {
  query.value = ''
  applyNow()
}
watch(
  () => props.find,
  (text) => {
    if (!text) return
    query.value = text
    applyNow()
  },
  { immediate: true },
)
watch(
  [view, range, q, platform],
  async () => {
    await current.value.reload()
    await countOutside()
  },
  { immediate: true },
)

// ---- exact-match answer ----
type Lookup = Schemas['AdminLookupResponse']
const lookup = ref<Lookup | null>(null)
watch(applied, async (label) => {
  lookup.value = null
  if (!label) return
  try {
    const found = await api().get<Lookup>(withQuery('/admin/lookup', { label }))
    if (label === applied.value) lookup.value = found
  } catch {
    // no answer line
  }
})

interface Answer {
  done: boolean
  text: string
  day?: string | null
}
const answer = computed<Answer | null>(() => {
  const found = lookup.value
  if (!found) return null
  const order = found.orders[0]
  if (order) {
    const courier = order.shipping_carrier ?? '—'
    if (order.done && order.done_at)
      return {
        done: true,
        day: found.day,
        text: t('history.orderLeft', {
          sn: order.order_sn,
          on: found.day ? t('history.onDay', { day: formatDay(found.day) }) : '',
          closed: formatShort(order.done_at),
          courier,
          who: order.owner_user ?? t('history.nobody'),
        }),
      }
    const ongoing = live.orders.find((o) => o.order_sn === order.order_sn)
    if (!ongoing) return { done: false, text: t('history.notLeftHere', { sn: order.order_sn, status: statusLabel(order.status) }) }
    const st = packState(ongoing, live.scans)
    const how = t(st === 'packed' ? 'history.how.packed' : st === 'partial' ? 'history.how.partial' : 'history.how.none')
    return { done: false, text: t('history.notLeftYet', { sn: order.order_sn, how, courier, shipBy: formatShort(order.ship_by) }) }
  }
  const scan = found.scans[0]
  if (!scan) return null
  if (!scan.closed)
    return {
      done: false,
      text: t('history.scanOpen', { label: scan.content, at: formatShort(scan.created_at), who: scan.owner_user }),
    }
  return {
    done: true,
    day: found.day,
    text: t('history.scanLeft', {
      label: scan.content,
      on: found.day ? t('history.onDay', { day: formatDay(found.day) }) : '',
      who: scan.owner_user,
      closed: formatShort(scan.closed_at),
    }),
  }
})
const showDayButton = computed(() => !!answer.value?.day && (view.value !== 'days' || !!range.value))
function showThisDay() {
  view.value = 'days'
  range.value = null
}

// ---- keyboard: "/" focuses the search, Esc in it clears ----
function onKey(e: KeyboardEvent) {
  const tag = (document.activeElement?.tagName ?? '').toUpperCase()
  if (e.key === '/' && !['INPUT', 'TEXTAREA', 'SELECT'].includes(tag)) {
    e.preventDefault()
    input.value?.focus()
  }
}
onMounted(() => window.addEventListener('keydown', onKey))
onBeforeUnmount(() => window.removeEventListener('keydown', onKey))

function lastSevenDays() {
  const today = Date.now()
  range.value = [today - 6 * 86_400_000, today]
}

const countText = computed(() => {
  const n = current.value.total.value
  return t(`history.noun.${view.value}`, { n, count: n })
})
</script>

<template>
  <FrozenPage nested data-testid="history-page">
    <template #header>
      <NInput
        ref="input"
        v-model:value="query"
        clearable
        class="search"
        :placeholder="t('history.search')"
        :aria-label="t('history.searchLabel')"
        :input-props="{ spellcheck: false, autocomplete: 'off' }"
        @keydown.enter="applyNow"
        @keydown.esc="clearSearch"
        @clear="clearSearch"
      />
      <div class="filters">
        <NRadioGroup v-model:value="view" size="small">
          <NRadioButton value="days">{{ t('history.view.days') }}</NRadioButton>
          <NRadioButton value="orders">{{ t('history.view.orders') }}</NRadioButton>
          <NRadioButton value="scans">{{ t('history.view.scans') }}</NRadioButton>
        </NRadioGroup>
        <NDatePicker v-model:value="range" type="daterange" size="small" clearable :start-placeholder="t('history.from')" :end-placeholder="t('history.to')" style="max-width: 280px" />
        <NButton size="small" text type="primary" @click="lastSevenDays">{{ t('history.last7') }}</NButton>
        <NButton v-if="range" size="small" text type="primary" @click="range = null">{{ t('history.allDates') }}</NButton>
        <NSelect
          v-if="view === 'orders'"
          v-model:value="platform"
          size="small"
          :options="platformOptions"
          :placeholder="t('orders.filter.allMarketplaces')"
          clearable
          style="width: 180px"
          data-test="history-marketplace"
        />
      </div>

      <NAlert v-if="answer" :type="answer.done ? 'success' : 'info'" :show-icon="false" class="answer">
        <div class="answer-row">
          <span>{{ answer.text }}</span>
          <NButton v-if="showDayButton" size="small" @click="showThisDay">{{ t('history.showDay') }}</NButton>
        </div>
      </NAlert>

      <NText depth="3" class="count">
        {{ countText }}<template v-if="q">{{ t('history.withMatch') }}</template><template v-if="range">{{ t('history.inRange') }}</template>
        <template v-if="outside">
          {{ t('history.outside', { n: outside }) }}<NButton size="tiny" text type="primary" @click="range = null">{{ t('history.searchAll') }}</NButton>
        </template>
        <template v-if="applied && !q">{{ t('history.minChars', { n: MIN_SEARCH }) }}</template>
        <template v-if="q">{{ t('history.buyerNote') }}</template>
      </NText>
    </template>

    <NAlert v-if="current.error.value" type="error">{{ current.error.value }}</NAlert>
    <NSpin v-else-if="current.loading.value && !current.items.value.length" style="display: block; margin: 32px auto" />
    <NEmpty v-else-if="!current.items.value.length" :description="q ? t('history.noMatch', { q: applied }) : t('history.nothingClosed')" style="margin: 24px 0" />

    <template v-else-if="view === 'days'">
      <DayGroup v-for="d in days.items.value" :key="d.day" :day="d" :q="q" />
    </template>
    <template v-else-if="view === 'orders'">
      <div v-for="o in orders.items.value" :key="o.order_sn" class="row">
        <div>
          <span class="mono"><HighlightText :text="o.order_sn" :q="q" /></span>
          <NText v-if="pickupCode(o)" type="error"> · <HighlightText :text="pickupCode(o)" :q="q" /></NText>
          <MarketplaceMark :platform="o.platform" class="row-mark" />
          <NText depth="3" class="meta" tag="div">
            <HighlightText :text="o.shipping_carrier ?? '—'" :q="q" /> · <HighlightText :text="o.owner_user ?? t('history.unclaimed')" :q="q" /> ·
            <HighlightText :text="o.recipient_address?.name ?? '—'" :q="q" />
          </NText>
        </div>
        <NText depth="3">{{ t('history.closedAt', { at: formatShort(o.done_at) }) }}</NText>
      </div>
    </template>
    <template v-else>
      <div v-for="s in scans.items.value" :key="s.id" class="row">
        <div>
          <span class="mono"><HighlightText :text="s.content" :q="q" /></span>
          <NTag v-for="tag in s.tags" :key="tag" size="small" round style="margin-left: 6px"><HighlightText :text="tag" :q="q" /></NTag>
        </div>
        <NText depth="3"><HighlightText :text="s.owner_user ?? '—'" :q="q" />{{ t('history.scannedClosed', { scanned: formatShort(s.created_at), closed: formatShort(s.closed_at) }) }}</NText>
      </div>
    </template>

    <template v-if="current.items.value.length < current.total.value" #footer>
      <div style="text-align: center">
        <NButton :loading="current.loading.value" data-testid="history-more" @click="current.more()">{{ t('history.more', { n: current.total.value - current.items.value.length }) }}</NButton>
      </div>
    </template>
  </FrozenPage>
</template>

<style scoped>
.row-mark {
  margin-left: 6px;
}
.search {
  margin-bottom: 10px;
}
.filters {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
  margin-bottom: 8px;
}
.answer {
  margin-bottom: 8px;
}
.answer-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.count {
  display: block;
  font-size: calc(13px * var(--oc-scale, 1));
  margin-bottom: 8px;
}
.row {
  display: flex;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 4px 12px;
  padding: 8px 4px;
  border-bottom: 1px solid var(--n-border-color, rgba(128, 128, 128, 0.2));
  font-size: calc(14px * var(--oc-scale, 1));
}
.meta {
  font-size: calc(12px * var(--oc-scale, 1));
}
.mono {
  font-family: ui-monospace, monospace;
  word-break: break-all;
}
</style>
