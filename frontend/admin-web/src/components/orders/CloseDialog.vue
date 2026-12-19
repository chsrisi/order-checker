<script setup lang="ts">
import { computed, ref } from 'vue'
import { NAlert, NButton, NModal, NSpace, NTable, NText } from 'naive-ui'
import { countByTag, livePackages, ordersClosedBy, packageCoverage, scansFor, strayScans, type Order, type Outbound } from '../../lib/orders'
import type { CloseResult } from '../../stores/orders'
import { t } from '../../i18n'
import { errorText } from '../../lib/errors'

/**
 * Review before a period close (Delta 9, Q41): what is closed, per tag, and its effect, with
 * warnings for split orders not fully in the close, stray scans, and scans not on screen
 * (V2_ORDERS_SPEC §9.2).
 */
const props = defineProps<{
  show: boolean
  scans: Outbound[]
  orders: Order[]
  scope: string
  /** Scans in this close that filters or collapsed groups keep off screen. */
  hidden?: number
  /** A scan's tags as shown (Q45: a borrowed courier counts). */
  tagsOf?: (s: Outbound) => string[]
  close: (contents: string[]) => Promise<CloseResult>
}>()
const emit = defineEmits<{ 'update:show': [boolean]; closed: [CloseResult] }>()

const busy = ref(false)
const error = ref<string | null>(null)
const tags = computed(() => countByTag(props.scans, props.tagsOf))
const ordersDone = computed(() => ordersClosedBy(props.orders, props.scans))
const labels = computed(() => [...new Set(props.scans.map((s) => s.content))])
const partial = computed(() =>
  props.orders
    .filter((o) => livePackages(o).length > 1 && scansFor(o, props.scans).length > 0)
    .map((o) => ({ sn: o.order_sn, c: packageCoverage(o, props.scans) }))
    .filter((x) => x.c.scanned < x.c.total),
)
const strays = computed(() => strayScans(props.orders, props.scans).length)
// The board names the scope "selected", "open" or a quoted tag (ordersBoard.scope).
const scopeText = computed(() =>
  props.scope === 'selected' ? t('close.scope.selected') : props.scope === 'open' ? t('close.scope.open') : props.scope,
)
const escapeHtml = (s: string) => s.replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]!)
const summary = computed(
  () =>
    `${t('close.summary.scans', { n: props.scans.length, count: props.scans.length, scope: escapeHtml(scopeText.value) })} ` +
    t('close.summary.orders', { n: ordersDone.value, count: ordersDone.value }),
)

async function confirm() {
  busy.value = true
  error.value = null
  try {
    const result = await props.close(labels.value)
    emit('closed', result)
    emit('update:show', false)
  } catch (e) {
    error.value = errorText(e)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <NModal
    :show="show"
    preset="card"
    :title="t('close.title')"
    style="width: min(480px, calc(100vw - calc(32px * var(--oc-scale, 1))))"
    @update:show="emit('update:show', $event)"
    @after-leave="error = null"
  >
    <!-- Our own text with <strong>; the scope (a tag) is escaped (escapeHtml). -->
    <!-- nosemgrep: javascript.vue.security.audit.xss.templates.avoid-v-html.avoid-v-html -->
    <NText tag="p" style="margin-top: 0"><span v-html="summary" /></NText><!-- eslint-disable-line vue/no-v-html -- escaped, see above -->
    <NAlert v-for="p in partial" :key="p.sn" type="warning" :show-icon="false" style="margin-bottom: calc(8px * var(--oc-scale, 1))">
      <span class="oc-mono">{{ p.sn }}</span>{{ t('close.partial', { scanned: p.c.scanned, total: p.c.total }) }}
    </NAlert>
    <NAlert v-if="strays" type="warning" :show-icon="false" style="margin-bottom: calc(8px * var(--oc-scale, 1))">
      {{ t('close.strays', { n: strays, count: strays }) }}
    </NAlert>
    <NAlert v-if="hidden" type="warning" :show-icon="false" style="margin-bottom: calc(8px * var(--oc-scale, 1))">
      {{ t('close.hidden', { n: hidden, count: hidden }) }}
    </NAlert>
    <NTable size="small" :bordered="false" :single-line="false">
      <thead>
        <tr><th>{{ t('close.col.tag') }}</th><th style="text-align: right">{{ t('close.col.scans') }}</th></tr>
      </thead>
      <tbody>
        <tr v-for="row in tags" :key="row.tag">
          <td>{{ row.tag }}</td>
          <td style="text-align: right">{{ row.count }}</td>
        </tr>
      </tbody>
    </NTable>
    <NText depth="3" tag="p">{{ t('close.note') }}</NText>
    <NAlert v-if="error" type="error" style="margin-bottom: calc(12px * var(--oc-scale, 1))">{{ error }}</NAlert>
    <NSpace justify="end">
      <NButton @click="emit('update:show', false)">{{ t('common.cancel') }}</NButton>
      <NButton type="error" :loading="busy" :disabled="scans.length === 0" @click="confirm">{{ t('close.confirm', { n: scans.length, count: scans.length }) }}</NButton>
    </NSpace>
  </NModal>
</template>

<style scoped>
</style>
