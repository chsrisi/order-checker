<script setup lang="ts">
import { NButton, NEmpty, NSpin, NTag, NText } from 'naive-ui'
import CloseAction from './CloseAction.vue'
import OrderCard from './OrderCard.vue'
import GroupToggle from './GroupToggle.vue'
import PackedDivider from './PackedDivider.vue'
import OrderFilters from './OrderFilters.vue'
import ScanRow from './ScanRow.vue'
import ScanToolbar from './ScanToolbar.vue'
import SyncActions from './SyncActions.vue'
import { useOrders } from '../../stores/orders'
import { STRAY_GROUP, useOrdersBoard } from '../../stores/ordersBoard'
import { livePackages, normLabel, packageCoverage, progress, statusLabel, type Order, type Outbound } from '../../lib/orders'
import { t } from '../../i18n'

/**
 * Desktop paired rows (V2_ORDERS_SPEC §9.2, Q47): each ongoing order beside the open scans
 * that pack it, in one shared scroll. Scans that match no ongoing order come first.
 */
const store = useOrders()
const board = useOrdersBoard()

const isPacked = (x: { order: Order } | undefined) => !!x && store.packed.has(x.order.order_sn)
const firstPacked = (items: { order: Order }[], i: number) => isPacked(items[i]) && !isPacked(items[i - 1])
const packedCount = (items: { order: Order }[]) => items.filter((x) => store.packed.has(x.order.order_sn)).length

/** Notes above a slot's scans: split coverage, both barcodes (E13), duplicates (E2). */
function slotNotes(order: Order, scans: Outbound[]) {
  const notes: Array<{ text: string; warn: boolean }> = []
  if (livePackages(order).length > 1) {
    const c = packageCoverage(order, store.scans)
    if (c.scanned < c.total)
      notes.push({ text: t('paired.packagesScanned', { scanned: c.scanned, total: c.total }) + (c.bySn ? t('paired.snScanned') : ''), warn: true })
  }
  const labels = scans.map((s) => normLabel(s.content))
  const unique = new Set(labels)
  const sn = normLabel(order.order_sn)
  if (unique.has(sn) && [...unique].some((l) => l !== sn)) notes.push({ text: t('paired.both'), warn: false })
  if (labels.length !== unique.size) notes.push({ text: t('paired.duplicate'), warn: true })
  return notes
}

function emptySlot(order: Order): { text: string; wait: boolean } {
  if (board.tag) return { text: t('paired.noTagScan', { tag: board.tag }), wait: false }
  if (store.ticked.has(order.order_sn)) return { text: t('paired.tickedNoScan'), wait: false }
  if (progress(order, store.picks).state === 'done') return { text: t('paired.waiting'), wait: true }
  return { text: t('paired.notScanned'), wait: false }
}
</script>

<template>
  <div class="paired">
    <div class="phead">
      <OrderFilters>
        <template #lead><NText strong class="title">{{ t('orders.ongoingTitle') }}</NText></template>
        <template #actions><SyncActions /></template>
      </OrderFilters>
      <div><ScanToolbar /></div>
    </div>

    <div class="pbody">
      <NSpin v-if="!store.loaded.orders || !store.loaded.scans" class="oc-loading" />
      <template v-else>
        <template v-if="board.strays.length">
          <GroupToggle warn :label="t('paired.strayGroup')" :count="board.strays.length" :collapsed="board.collapsed.has(STRAY_GROUP)" @toggle="board.toggleGroup(STRAY_GROUP)" />
          <template v-if="!board.collapsed.has(STRAY_GROUP)">
            <div v-for="s in board.strays" :key="s.id" class="prow">
              <div class="slot empty stray">
                {{ t('paired.strayNote') }}
              </div>
              <div><ScanRow :scan="s" /></div>
            </div>
          </template>
        </template>

        <section v-for="g in board.rows" :key="g.status">
          <GroupToggle :label="statusLabel(g.status)" :count="g.items.length" :collapsed="board.collapsed.has(g.status)" @toggle="board.toggleGroup(g.status)" />
          <template v-if="!board.collapsed.has(g.status)">
            <template v-for="(x, i) in g.items" :key="x.order.order_sn">
              <PackedDivider v-if="firstPacked(g.items, i)" :count="packedCount(g.items)" />
              <div class="prow" :class="{ 'oc-jump': board.focus === x.order.order_sn }" :data-jump="x.order.order_sn">
                <OrderCard
                  :order="x.order"
                  :picks="store.picks"
                  :packed="store.packed.has(x.order.order_sn)"
                  :partly="board.partly.has(x.order.order_sn)"
                  :ticked="store.ticked.has(x.order.order_sn)"
                  :scans="store.scans"
                  @toggle-tick="store.toggleTick(x.order.order_sn)"
                />
                <div v-if="x.scans.length" class="slot">
                  <div v-if="slotNotes(x.order, x.scans).length" class="notes">
                    <NTag v-for="n in slotNotes(x.order, x.scans)" :key="n.text" size="small" :type="n.warn ? 'warning' : 'default'" :bordered="false">{{ n.text }}</NTag>
                  </div>
                  <ScanRow v-for="s in x.scans" :key="s.id" :scan="s" />
                </div>
                <div v-else class="slot empty" :class="{ wait: emptySlot(x.order).wait }">{{ emptySlot(x.order).text }}</div>
              </div>
            </template>
          </template>
        </section>

        <NEmpty v-if="!board.strays.length && !board.rows.length" class="oc-empty" :description="t(store.orders.length || store.scans.length ? 'paired.nothingMatches' : 'paired.empty')">
          <template v-if="board.filtersActive" #extra><NButton size="small" @click="board.clearFilters()">{{ t('orders.clearFilters') }}</NButton></template>
        </NEmpty>
      </template>
    </div>

    <div class="pfoot">
      <NText depth="3" class="note">
        {{ t('paired.footStrays', { n: board.strays.length, count: board.strays.length }) }}{{ t('paired.footWaiting', { n: board.waiting }) }}
      </NText>
      <div>
        <NText v-if="board.hiddenInClose" depth="3" class="note" tag="div">
          {{ t('paired.hidden', { n: board.hiddenInClose, count: board.hiddenInClose }) }}
        </NText>
        <CloseAction />
      </div>
    </div>
  </div>
</template>

<style scoped>
/* Fills the Orders tab pane, which ends at the bottom of the window (FrozenPage in OrdersView),
   so a banner above it (Shopee IP, attention) shortens the board instead of pushing its foot
   off the screen. */
.paired {
  display: flex;
  flex-direction: column;
  flex: 1;
  min-height: 0;
}
.phead,
.prow,
.pfoot {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: 0 calc(20px * var(--oc-scale, 1));
}
.phead {
  align-items: start;
  border-bottom: 1px solid var(--oc-line);
}
.title {
  font-size: var(--oc-title);
  white-space: nowrap;
}
.pbody {
  flex: 1;
  overflow-y: auto;
  padding: calc(4px * var(--oc-scale, 1)) calc(4px * var(--oc-scale, 1)) calc(4px * var(--oc-scale, 1)) 0;
  overflow-anchor: auto; /* live frames above the viewport must not move what you look at (E9) */
}
.prow {
  align-items: start;
  border-radius: 6px;
}
/* r4: hovering a row highlights the card, its scans and the empty slot (C4) */
.prow:hover :deep(.card),
.prow:hover :deep(.scan),
.prow:hover .slot.empty {
  border-color: var(--oc-primary);
}
.prow:hover :deep(.scan.on) {
  border-color: var(--oc-error);
}
.slot.empty {
  border: 1px dashed var(--oc-line-strong);
  border-radius: 6px;
  padding: calc(10px * var(--oc-scale, 1)) calc(12px * var(--oc-scale, 1));
  font-size: var(--oc-font-note);
  opacity: 0.75;
  margin-bottom: calc(8px * var(--oc-scale, 1));
}
.slot.empty.wait {
  border-color: var(--oc-warning);
  background: color-mix(in srgb, var(--oc-warning) 10%, transparent);
  opacity: 1;
}
.slot.stray {
  border-color: var(--oc-warning);
}
.notes {
  display: flex;
  flex-wrap: wrap;
  gap: calc(4px * var(--oc-scale, 1));
  margin-bottom: calc(6px * var(--oc-scale, 1));
}
.pfoot {
  align-items: end;
  padding-top: calc(10px * var(--oc-scale, 1));
  border-top: 1px solid var(--oc-line);
}
.note {
  display: block;
  font-size: var(--oc-font-note);
  margin-bottom: calc(6px * var(--oc-scale, 1));
}
</style>
