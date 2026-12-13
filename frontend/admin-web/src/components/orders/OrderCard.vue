<script setup lang="ts">
import { computed } from 'vue'
import { NCheckbox, NTag, NText, NTooltip } from 'naive-ui'
import MarketplaceMark from './MarketplaceMark.vue'
import { isInstant, isLate, livePackages, showsAfterCutoff, timeLeft, orderStateLabel, packageCoverage, pickupCode, progress, scansFor, skuLabel, type Order, type Outbound, type PickEntry } from '../../lib/orders'
import { formatClock, formatShort } from '../../lib/time'
import { useOrderDayCutoff } from '../../lib/orderDay'
import { useMinuteClock } from '../../lib/minuteClock'
import { useOrdersBoard } from '../../stores/ordersBoard'
import ClaimActions from './ClaimActions.vue'
import WorkerDot from '../WorkerDot.vue'
import { useWorkerColor } from '../../lib/useWorkerColor'
import { cardLineStyle } from '../../lib/workerColor'
import { useLayout } from '../../stores/layout'
import { displayLocations } from '../../lib/locations'
import { t } from '../../i18n'

/**
 * One ongoing order (V2_UX §2.5, V2_ORDERS_SPEC §9.1/§13). Open by default; packed and
 * hand-ticked cards start collapsed. With [showScans] the card lists its outbound scans (mobile
 * only); paired rows show them beside it instead.
 */
const props = defineProps<{
  order: Order
  picks: PickEntry[]
  packed: boolean
  ticked: boolean
  partly?: boolean
  /** All open scans (for package coverage). */
  scans?: Outbound[]
  /** List this order's scans inside the card (mobile). */
  showScans?: boolean
}>()
const emit = defineEmits<{ toggleTick: [] }>()

const board = useOrdersBoard()
const workerColor = useWorkerColor()
const ownerLine = computed(() => cardLineStyle(workerColor(props.order.owner_user)))
// Paired rows carry the jump mark and highlight themselves (T15.2).
const jumpHere = computed(() => !board.paired && board.focus === props.order.order_sn)
const layout = useLayout()
void layout.ensure()
const open = computed(() => board.isOpen(props.order))
const p = computed(() => progress(props.order, props.picks))
const code = computed(() => pickupCode(props.order))
const done = computed(() => props.packed || props.ticked)
const now = useMinuteClock()
const late = computed(() => isLate(props.order, now.value))
const left = computed(() => timeLeft(props.order.ship_by, now.value))
const nextDay = computed(() => showsAfterCutoff(props.order, now.value))
const instant = computed(() => isInstant(props.order))
const coverage = computed(() => (props.partly && props.scans ? packageCoverage(props.order, props.scans) : null))
const mine = computed(() => (props.showScans && props.scans ? scansFor(props.order, props.scans) : []))
const packages = computed(() => livePackages(props.order))
// *Our order created* (T19.3): when it became processable, else when we first saw it.
const created = computed(() => props.order.ready_at ?? props.order.first_seen_at ?? null)
const cutoff = useOrderDayCutoff()
const notes = computed(() => (props.order.info ?? []).map((i) => i.note).filter(Boolean))

const stateType = { not_started: 'default', partial: 'warning', done: 'success', extra: 'error' } as const
const lineType = { none: 'default', partial: 'warning', done: 'success', over: 'error' } as const
</script>

<template>
  <div class="card" :class="{ done, unclaimed: !order.owner_user, 'oc-jump': jumpHere }" :style="ownerLine" :data-jump="board.paired ? undefined : order.order_sn">
    <div class="head" role="button" tabindex="0" :aria-expanded="open" @click="board.toggleOpen(order)" @keyup.enter="board.toggleOpen(order)">
      <div class="tick" @click.stop>
        <NTooltip v-if="packed">
          <template #trigger><NCheckbox :checked="true" disabled :aria-label="t('order.packed')" /></template>
          {{ t('order.packedTip') }}
        </NTooltip>
        <NCheckbox v-else :checked="ticked" :aria-label="t('order.tickByHand')" @update:checked="emit('toggleTick')" />
      </div>
      <div class="main">
        <!-- T19.3: [sn] Created HH:MM · ship by [date] ([left])            [pickup code] -->
        <div class="line1">
          <NText strong class="sn">{{ order.order_sn }}</NText>
          <span class="times">
            <NText v-if="created" depth="3" data-test="order-created">{{ t('order.created', { when: formatClock(created, now) }) }}</NText>
            <NText depth="3" data-test="ship-by">
              {{ created ? '· ' : '' }}{{ t('order.shipBy', { date: formatShort(order.ship_by, now) }) }}<template v-if="left"> ({{ t(`order.left.${left.unit}`, { count: left.count }) }})</template>
            </NText>
            <NTag v-if="late" size="small" type="error" :bordered="false" :title="t('order.lateTip')">{{ t('order.late') }}</NTag>
          </span>
          <NText v-if="code" type="error" strong class="code">{{ code }}</NText>
        </div>
        <!-- [marketplace][instant][state][packed…][came in after 17:00] [operator] · [courier] -->
        <div class="line2">
          <MarketplaceMark :platform="order.platform" />
          <NTag v-if="instant" size="small" type="warning" :bordered="false" data-test="instant">{{ t('order.instant') }}</NTag>
          <NTag size="small" :type="stateType[p.state]" :bordered="false">{{ t('order.skuProgress', { state: orderStateLabel(p.state), done: p.touchedSkus, total: p.requiredSkus }) }}</NTag>
          <NTag v-if="packed" size="small" type="success" round>{{ t('order.packed') }}</NTag>
          <NTag v-else-if="partly" size="small" type="warning" round>
            {{ t('order.partlyPacked') }}<template v-if="coverage">{{ t('order.packages', { scanned: coverage.scanned, total: coverage.total }) }}</template>
          </NTag>
          <NTag v-if="ticked && !packed" size="small" round>{{ t('order.ticked') }}</NTag>
          <NTag v-if="nextDay" size="small" type="info" :bordered="false" :title="t('order.afterCutoffTip')" data-test="after-cutoff">
            {{ t('order.afterCutoff', { time: cutoff }) }}
          </NTag>
          <NText depth="3"><WorkerDot :name="order.owner_user" />{{ order.owner_user ?? t('order.unclaimed') }}</NText>
          <NText v-if="order.shipping_carrier || order.delivery_option" depth="3">· {{ [order.shipping_carrier, order.delivery_option].filter(Boolean).join(' · ') }}</NText>
        </div>
        <NText v-if="order.recipient_address" depth="3" class="recipient">
          {{ order.recipient_address.name ?? '—' }} ({{ order.recipient_address.city ?? '—' }})
        </NText>
      </div>
      <span class="chevron" :class="{ open }">›</span>
    </div>
    <div v-if="open" class="lines">
      <div v-for="line in p.lines" :key="line.sku" class="sku">
        <div>
          <div>{{ line.name }}</div>
          <NText depth="3">{{ skuLabel(line.sku) }}<template v-if="line.location"> · {{ displayLocations(line.location, layout.index) }}</template></NText>
        </div>
        <NTag size="small" :type="lineType[line.state]" :bordered="false">{{ line.picked }} / {{ line.required }}</NTag>
      </div>
      <ClaimActions v-if="order.owner_user" :order="order" :picks="picks" />
      <NText v-if="packages.length > 1" depth="3" class="block">{{ t('order.split', { n: packages.length }) }}</NText>
      <NText v-if="notes.length" depth="3" class="block">{{ t('order.note', { notes: notes.join(' · ') }) }}</NText>
      <NText v-if="mine.length" depth="3" class="block">
        {{ t('order.outboundScans') }}
        <template v-for="(s, i) in mine" :key="s.id"
          ><template v-if="i">, </template><span class="mono">{{ s.content }}</span> ({{ s.owner_user ?? '—' }} · {{ formatShort(s.created_at) }})</template
        >
      </NText>
    </div>
  </div>
</template>

<style scoped>
.card {
  border: 1px solid var(--n-border-color, rgba(128, 128, 128, 0.25));
  border-radius: 6px;
  margin-bottom: 8px;
}
.card.unclaimed {
  background: rgba(128, 128, 128, 0.08);
}
.card.done .sn {
  text-decoration: line-through;
}
.head {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 10px 12px;
  cursor: pointer;
}
.tick {
  padding-top: 2px;
}
.main {
  flex: 1;
  min-width: 0;
}
.line1 {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.line1 .code {
  margin-left: auto;
}
.times {
  display: inline-flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0 6px;
}
/* phone: number and pickup code on top, the times on their own row (no dangling "·") */
@media (max-width: 767px) {
  .line1 .code {
    order: 1;
  }
  .times {
    order: 2;
    flex-basis: 100%;
  }
}

.line2 {
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
  align-items: center;
  margin-top: 4px;
  font-size: calc(13px * var(--oc-scale, 1));
}
.recipient {
  display: block;
  font-size: calc(13px * var(--oc-scale, 1));
  margin-top: 2px;
}
.chevron {
  font-size: calc(20px * var(--oc-scale, 1));
  line-height: 1;
  transition: transform 0.15s;
  opacity: 0.6;
}
.chevron.open {
  transform: rotate(90deg);
}
.lines {
  border-top: 1px solid var(--n-border-color, rgba(128, 128, 128, 0.25));
  padding: 8px 12px 10px 44px;
}
.block {
  display: block;
  font-size: calc(13px * var(--oc-scale, 1));
  margin-top: 4px;
}
.mono {
  font-family: ui-monospace, monospace;
}
.sku {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  padding: 4px 0;
}
</style>
