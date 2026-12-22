<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import { NAlert, NButton, NDatePicker, NEmpty, NInput, NSelect, NSpin, NTag, NText } from 'naive-ui'
import FrozenPage from '../FrozenPage.vue'
import { withQuery } from '../../api/http'
import { usePaged } from '../../lib/usePaged'
import { formatShort } from '../../lib/time'
import { changeText, defaultSince, describeChange, reasonOptions, type StockChange } from '../../lib/stock'
import { useIsMobile } from '../../lib/useIsMobile'
import { useLayout } from '../../stores/layout'
import { displayLocation } from '../../lib/locations'
import { t } from '../../i18n'

/**
 * Every stock change, newest first, from the stock log (V2_UX §2.11, S8): "where did the stock
 * go". Server-side paged and filtered; the last 7 days by default (F6).
 */
const props = defineProps<{ sku?: string | null }>()
const emit = defineEmits<{ openItem: [sku: string] }>()
const mobile = useIsMobile()
const layout = useLayout()
void layout.ensure()
const show = (l: string) => displayLocation(l, layout.index)

const range = ref<[number, number] | null>([defaultSince(), Date.now()])
const sku = ref(props.sku ?? '')
const worker = ref('')
const reasons = ref<string[]>([])
watch(
  () => props.sku,
  (value) => (sku.value = value ?? ''),
)

function path(offset: number) {
  const base = withQuery('/admin/stock-changes', {
    sku: sku.value.trim() || null,
    actor: worker.value.trim() || null,
    from: range.value ? new Date(range.value[0]).toISOString() : null,
    // The picker's end day is inclusive: up to its last millisecond.
    to: range.value ? new Date(endOfDay(range.value[1])).toISOString() : null,
    limit: 100,
    offset,
  })
  const extra = reasons.value.map((r) => `reason=${encodeURIComponent(r)}`).join('&')
  return extra ? `${base}${base.includes('?') ? '&' : '?'}${extra}` : base
}
function endOfDay(ms: number) {
  const d = new Date(ms)
  d.setHours(23, 59, 59, 999)
  return d.getTime()
}

const changes = usePaged<StockChange>(path)
let timer: ReturnType<typeof setTimeout> | undefined
watch([sku, worker], () => {
  clearTimeout(timer)
  timer = setTimeout(() => changes.reload(), 300)
})
watch([range, reasons], () => changes.reload(), { immediate: true })

const isLegacy = (c: StockChange) => c.reason == null
const summary = computed(() => t('changes.summary', { n: changes.total.value, count: changes.total.value }))
</script>

<template>
  <FrozenPage nested class="changes" data-testid="changes-page">
    <template #header>
      <div class="filters">
        <NDatePicker v-model:value="range" type="daterange" clearable size="small" :style="{ width: mobile ? '100%' : 'calc(260px * var(--oc-scale, 1))' }" />
        <NInput v-model:value="sku" size="small" clearable :placeholder="t('changes.item')" :style="{ width: mobile ? '100%' : 'calc(160px * var(--oc-scale, 1))' }" />
        <NInput v-model:value="worker" size="small" clearable :placeholder="t('changes.worker')" :style="{ width: mobile ? '100%' : 'calc(140px * var(--oc-scale, 1))' }" />
        <NSelect
          v-model:value="reasons"
          multiple
          clearable
          size="small"
          :options="reasonOptions()"
          :placeholder="t('changes.anyReason')"
          :style="{ width: mobile ? '100%' : 'calc(260px * var(--oc-scale, 1))' }"
        />
      </div>
      <NText depth="3" tag="div" class="summary">{{ summary }}{{ range ? '' : t('changes.allTime') }}</NText>
      <NAlert v-if="changes.error.value" type="error" :show-icon="false">{{ changes.error.value }}</NAlert>
    </template>
    <NSpin :show="changes.loading.value && !changes.items.value.length">
      <NEmpty v-if="!changes.items.value.length && !changes.loading.value" :description="t('changes.noMatch')" />
      <div v-for="c in changes.items.value" :key="c.id" class="row">
        <div class="when">
          <NText depth="3">{{ formatShort(c.timestamp) }}</NText>
          <NText depth="3">{{ c.actor ?? '—' }}</NText>
        </div>
        <div class="what">
          <template v-if="c.sku">
            <NButton text type="primary" @click="emit('openItem', c.sku!)">{{ c.sku }}</NButton>
            <NText depth="3" class="name">{{ c.item_name ?? '' }}</NText>
          </template>
          <div>
            <NTag v-if="isLegacy(c)" size="tiny" :bordered="false">{{ t('changes.older') }}</NTag>
            <template v-else>
              {{ describeChange(c, show) }}:
            </template>
            {{ changeText(c) }}
            <RouterLink v-if="c.order_sn" :to="{ name: 'orders', query: { find: c.order_sn } }" class="link">{{ t('changes.openOrder') }}</RouterLink>
            <RouterLink v-else-if="c.task_id != null" :to="{ name: 'tasks', query: { task: String(c.task_id) } }" class="link">
              {{ t('changes.openTask') }}
            </RouterLink>
          </div>
        </div>
      </div>
    </NSpin>
    <template v-if="changes.items.value.length < changes.total.value" #footer>
      <NButton :loading="changes.loading.value" data-testid="changes-more" @click="changes.more()">
        {{ t('changes.more') }}
      </NButton>
    </template>
  </FrozenPage>
</template>

<style scoped>
.filters {
  display: flex;
  flex-wrap: wrap;
  gap: calc(8px * var(--oc-scale, 1));
  margin-bottom: calc(8px * var(--oc-scale, 1));
}
.summary {
  margin-bottom: calc(4px * var(--oc-scale, 1));
}
.row {
  display: grid;
  grid-template-columns: calc(150px * var(--oc-scale, 1)) minmax(0, 1fr);
  gap: calc(12px * var(--oc-scale, 1));
  padding: calc(8px * var(--oc-scale, 1)) 0;
  border-bottom: 1px solid var(--oc-line);
}
.when {
  display: flex;
  flex-direction: column;
  font-size: var(--oc-font-note);
}
.name {
  margin-left: calc(8px * var(--oc-scale, 1));
}
.link {
  margin-left: calc(8px * var(--oc-scale, 1));
  font-size: var(--oc-font-note);
}
@media (max-width: 767px) {
  .row {
    grid-template-columns: 1fr;
    gap: calc(2px * var(--oc-scale, 1));
  }
  .when {
    flex-direction: row;
    gap: calc(8px * var(--oc-scale, 1));
  }
}
</style>
