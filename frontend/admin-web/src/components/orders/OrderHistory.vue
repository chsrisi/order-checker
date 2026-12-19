<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { NAlert, NButton, NDatePicker, NEmpty, NInput, NRadioButton, NRadioGroup, NSpin, NText } from 'naive-ui'
import FrozenPage from '../FrozenPage.vue'
import DayGroup from './DayGroup.vue'
import HistoryOrderDrawer from './HistoryOrderDrawer.vue'
import { api, type Schemas } from '../../api'
import { withQuery } from '../../api/http'
import { usePaged } from '../../lib/usePaged'
import { dayOf, formatDay, formatShort } from '../../lib/time'
import { LEFT_STATUSES, packState, statusLabel, type Order } from '../../lib/orders'
import { useOrders } from '../../stores/orders'
import { t } from '../../i18n'

/**
 * History (Delta 9; V2_ORDERS_SPEC §13.3–13.4), by business day: the closed scans made that day
 * (V2_ORDERS_DELTA Q53) and every order that left, scanned or not (an order with no scan is
 * flagged: operations scan every order). An order row opens its drawer (items against what was
 * picked). The search runs on the server (Q49) within a range of business days.
 * An exact SN, tracking number or label also gets a direct "did it leave?" answer.
 */
const MIN_SEARCH = 2
/** A search to run on open, e.g. an order linked from Stock & finder. */
const props = defineProps<{ find?: string | null }>()

const live = useOrders()
// One view left; the chip stays as the page's label.
const view = ref('days')
const range = ref<[number, number] | null>(null)
const query = ref('')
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
const DAYS = '/admin/history/days'
const days = usePaged<Schemas['AdminDayResponse']>((o) => withQuery(DAYS, params(o, q.value ? 20 : 50)))
const opened = ref<Order | null>(null)

// How many matches the date range hides (only while searching inside a range).
const outside = ref(0)
async function countOutside() {
  outside.value = 0
  if (!q.value || !range.value) return
  try {
    const all = await api().page(withQuery(DAYS, params(0, 1, false)))
    outside.value = Math.max(0, all.total - days.total.value)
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
  [range, q],
  async () => {
    await days.reload()
    await countOutside()
  },
  { immediate: true },
)

// ---- exact-match answer ----
type Lookup = Schemas['AdminLookupResponse']
const lookup = ref<Lookup | null>(null)
// Immediate: a search from a link (`find`) is applied before this watcher exists.
watch(
  applied,
  async (label) => {
    lookup.value = null
    if (!label) return
    try {
      const found = await api().get<Lookup>(withQuery('/admin/lookup', { label }))
      if (label === applied.value) lookup.value = found
    } catch {
      // no answer line
    }
  },
  { immediate: true },
)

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
    if (LEFT_STATUSES.includes(order.status))
      return {
        done: true,
        day: found.day,
        text: t('history.orderShipped', { sn: order.order_sn, status: statusLabel(order.status), courier, who: order.owner_user ?? t('history.nobody') }),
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
const showDayButton = computed(() => !!answer.value?.day && !!range.value)
function showThisDay() {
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
  const n = days.total.value
  return t('history.noun.days', { n, count: n })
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
        </NRadioGroup>
        <NDatePicker v-model:value="range" type="daterange" size="small" clearable :start-placeholder="t('history.from')" :end-placeholder="t('history.to')" style="max-width: calc(280px * var(--oc-scale, 1))" />
        <NButton size="small" text type="primary" @click="lastSevenDays">{{ t('history.last7') }}</NButton>
        <NButton v-if="range" size="small" text type="primary" @click="range = null">{{ t('history.allDates') }}</NButton>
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

    <NAlert v-if="days.error.value" type="error">{{ days.error.value }}</NAlert>
    <NSpin v-else-if="days.loading.value && !days.items.value.length" class="oc-loading" />
    <NEmpty v-else-if="!days.items.value.length" class="oc-empty" :description="q ? t('history.noMatch', { q: applied }) : t('history.nothingClosed')" />
    <template v-else>
      <DayGroup v-for="d in days.items.value" :key="d.day" :day="d" :q="q" @open="(o) => (opened = o)" />
    </template>

    <template v-if="days.items.value.length < days.total.value" #footer>
      <div style="text-align: center">
        <NButton :loading="days.loading.value" data-testid="history-more" @click="days.more()">{{ t('history.more', { n: days.total.value - days.items.value.length }) }}</NButton>
      </div>
    </template>
  </FrozenPage>
  <HistoryOrderDrawer :order="opened" @close="opened = null" />
</template>

<style scoped>
.search {
  margin-bottom: calc(10px * var(--oc-scale, 1));
}
.filters {
  display: flex;
  flex-wrap: wrap;
  gap: calc(8px * var(--oc-scale, 1));
  align-items: center;
  margin-bottom: calc(8px * var(--oc-scale, 1));
}
.answer {
  margin-bottom: calc(8px * var(--oc-scale, 1));
}
.answer-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: calc(8px * var(--oc-scale, 1));
  flex-wrap: wrap;
}
.count {
  display: block;
  font-size: var(--oc-font-note);
  margin-bottom: calc(8px * var(--oc-scale, 1));
}
</style>
