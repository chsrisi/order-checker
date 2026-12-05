<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { NAlert, NRadioButton, NRadioGroup, NTabPane, NTabs, useMessage, useThemeVars } from 'naive-ui'
import OngoingOrders from '../components/orders/OngoingOrders.vue'
import OutboundScans from '../components/orders/OutboundScans.vue'
import OrderHistory from '../components/orders/OrderHistory.vue'
import PairedBoard from '../components/orders/PairedBoard.vue'
import { useOrders } from '../stores/orders'
import { useOrdersBoard, type Layout } from '../stores/ordersBoard'
import { useIsMobile } from '../lib/useIsMobile'
import { findJumpTarget, JUMP_HIGHLIGHT_MS, prefersReducedMotion } from '../lib/orderJump'
import { t } from '../i18n'

/**
 * Orders (V2_UX §2.5, V2_ORDERS_SPEC round 4). Desktop: paired rows, each order beside the
 * scans that pack it (Q47); the two separate lists stay behind a switch, deprecated. Mobile:
 * Orders and Outbound are tabs of their own.
 */
const orders = useOrders()
orders.start()
const board = useOrdersBoard()
const mobile = useIsMobile()
const tab = ref('ongoing')
// `?find=<order or label>` (links from Stock & finder): History with that search.
const route = useRoute()
const find = ref<string | null>(null)
watch(
  () => route.query.find,
  (value) => {
    if (typeof value !== 'string' || !value) return
    find.value = value
    tab.value = 'history'
  },
  { immediate: true },
)
watch(
  mobile,
  (isMobile) => {
    board.mobile = isMobile
    // The Outbound tab exists only on mobile; on desktop it is part of Ongoing.
    if (!isMobile && tab.value === 'outbound') tab.value = 'ongoing'
  },
  { immediate: true },
)
// `?sn=<order>` (links from Tasks, T15.2): Ongoing, scrolled to that order and highlighted. Not
// ongoing (picked meanwhile, closed): History with that search (OJ3).
const router = useRouter()
const message = useMessage()
const themeVars = useThemeVars()
const jumpColor = computed(() => ({ '--oc-jump': themeVars.value.primaryColor }))
let jumpTimer: ReturnType<typeof setTimeout> | undefined
async function jumpTo(sn: string) {
  const rest = { ...route.query }
  delete rest.sn
  void router.replace({ query: rest })
  const shown = board.reveal(sn)
  if (!shown.found) {
    find.value = sn
    tab.value = 'history'
    message.info(t('orders.jump.notOngoing', { sn }))
    return
  }
  tab.value = 'ongoing'
  if (shown.cleared) message.info(t('orders.jump.filtersCleared', { sn }))
  const target = await findJumpTarget(sn)
  target?.scrollIntoView({ block: 'center', behavior: prefersReducedMotion() ? 'auto' : 'smooth' })
  clearTimeout(jumpTimer)
  jumpTimer = setTimeout(() => {
    if (board.focus === sn) board.focus = null
  }, JUMP_HIGHLIGHT_MS)
}
watch(
  [() => route.query.sn, () => orders.loaded.orders],
  ([sn, loaded]) => {
    if (typeof sn === 'string' && sn && loaded) void jumpTo(sn)
  },
  { immediate: true },
)
</script>

<template>
  <NTabs v-model:value="tab" type="line" animated :style="jumpColor">
    <template v-if="!mobile" #suffix>
      <NRadioGroup v-if="tab === 'ongoing'" :value="board.layout" size="small" @update:value="(v: Layout) => board.setLayout(v)">
        <NRadioButton value="paired">{{ t('orders.layout.paired') }}</NRadioButton>
        <NRadioButton value="split">{{ t('orders.layout.split') }}</NRadioButton>
      </NRadioGroup>
    </template>
    <template v-if="mobile">
      <NTabPane name="ongoing" :tab="t('orders.tab.orders')"><OngoingOrders /></NTabPane>
      <NTabPane name="outbound" :tab="t('orders.tab.outbound', { n: orders.scans.length })"><OutboundScans /></NTabPane>
    </template>
    <NTabPane v-else name="ongoing" :tab="t('orders.tab.ongoing')">
      <PairedBoard v-if="board.layout === 'paired'" />
      <template v-else>
        <NAlert type="warning" :show-icon="false" style="margin-bottom: 10px">
          {{ t('orders.splitDeprecated') }}
        </NAlert>
        <div class="split">
          <OngoingOrders class="col" />
          <OutboundScans class="col" />
        </div>
      </template>
    </NTabPane>
    <NTabPane name="history" :tab="t('orders.tab.history')"><OrderHistory :find="find" /></NTabPane>
  </NTabs>
</template>

<style>
/* The order a link jumped to (T15.2, OJ2): an outline that fades out. */
.oc-jump {
  outline: 2px solid var(--oc-jump);
  outline-offset: 2px;
  animation: oc-jump-fade 1.6s ease-in 0.4s forwards;
}
@keyframes oc-jump-fade {
  to {
    outline-color: transparent;
  }
}
@media (prefers-reduced-motion: reduce) {
  .oc-jump {
    animation: none;
  }
}
</style>

<style scoped>
.split {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: 20px;
  align-items: start;
}
.col {
  min-width: 0;
  max-height: calc(100vh - 200px);
  overflow-y: auto;
  padding-right: 4px;
}
</style>
