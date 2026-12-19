<script setup lang="ts">
import { computed, h, ref, watch } from 'vue'
import {
  NAlert,
  NButton,
  NDataTable,
  NDescriptions,
  NDescriptionsItem,
  NModal,
  NRadio,
  NRadioGroup,
  NSpace,
  NTag,
  NText,
  useDialog,
  useMessage,
  useThemeVars,
  type DataTableColumns,
} from 'naive-ui'
import WorkerSelect from './WorkerSelect.vue'
import { countResult, entered, leaves, statusOf, type TaskDetail } from '../../lib/tasks'
import { formatShort } from '../../lib/time'
import { useTasks } from '../../stores/tasks'
import { useLayout } from '../../stores/layout'
import { displayLocation } from '../../lib/locations'
import { t } from '../../i18n'
import { errorText } from '../../lib/errors'

/** A task's lines, picks, stock log and the admin actions its state allows (V2_UX §2.12). */
const props = defineProps<{ task: TaskDetail }>()

const tasks = useTasks()
const layout = useLayout()
void layout.ensure()
const show = (l: string | null | undefined) => (l ? displayLocation(l, layout.index) : null)
const dialog = useDialog()
const message = useMessage()
const theme = useThemeVars()

const status = computed(() => statusOf(props.task))
const actionable = computed(() => props.task.status === 'open' || props.task.status === 'blocked')
const picked = computed(() => leaves(props.task).filter((l) => (l.picked ?? 0) > 0))
const result = computed(() => countResult(props.task))

const reassignTo = ref<string | null>(null)
watch(
  () => props.task.id,
  () => (reassignTo.value = null),
)

async function run(action: () => Promise<unknown>, done: string) {
  try {
    await action()
    message.success(done)
  } catch (e) {
    message.error(errorText(e))
  }
}

function reassign() {
  const to = reassignTo.value
  if (!to) return
  void run(() => tasks.reassign(props.task.id, to), t('task.done.given', { worker: to }))
}

// Cancel: asks what happens to picked stock, defaulting to returning it (T9).
const cancelling = ref(false)
const returnStock = ref(true)
function askCancel() {
  if (!picked.value.length) {
    dialog.warning({
      title: t('task.cancel.title'),
      content: t('task.cancel.nothing'),
      positiveText: t('task.cancel.confirm'),
      negativeText: t('task.cancel.keep'),
      onPositiveClick: () => run(() => tasks.cancel(props.task.id, true), t('task.done.cancelled')),
    })
    return
  }
  returnStock.value = true
  cancelling.value = true
}
async function confirmCancel() {
  cancelling.value = false
  await run(() => tasks.cancel(props.task.id, returnStock.value), t(returnStock.value ? 'task.done.cancelledReturned' : 'task.done.cancelledKept'))
}

function askClose() {
  dialog.info({
    title: t('task.closePicked.title'),
    content: () =>
      h('div', [
        h('p', { style: 'margin-top:0' }, t('task.closePicked.intro')),
        h(
          'ul',
          { style: 'padding-left:20px;margin:0' },
          picked.value.length ? picked.value.map((l) => h('li', t('task.closePicked.line', { picked: l.picked ?? 0, qty: l.qty ?? 0, sku: l.sku, name: l.item_name ?? '' })))
            : [h('li', t('task.closePicked.nothing'))],
        ),
      ]),
    positiveText: t('task.closePicked.confirm'),
    negativeText: t('common.cancel'),
    onPositiveClick: () => run(() => tasks.closeAsPicked(props.task.id), t('task.done.closedPicked')),
  })
}

type Row = TaskDetail['lines'][number]
const lineColumns = computed<DataTableColumns<Row>>(() => [
  { title: t('task.col.item'), key: 'sku', render: (l) => h('span', [h(NText, { strong: true }, () => l.sku), ` ${l.item_name ?? ''}`]) },
  { title: t('task.col.required'), key: 'qty', align: 'right' },
  {
    title: t('task.col.picked'),
    key: 'picked',
    align: 'right',
    render: (l) => h(NText, { type: (l.picked ?? 0) === l.qty ? 'success' : (l.picked ?? 0) > (l.qty ?? 0) ? 'error' : undefined }, () => String(l.picked ?? 0)),
  },
])

type LogRow = TaskDetail['stock_log'][number]
const logColumns = computed<DataTableColumns<LogRow>>(() => [
  { title: t('task.col.when'), key: 'timestamp', render: (r) => formatShort(r.timestamp) },
  { title: t('task.col.change'), key: 'delta', align: 'right', render: (r) => (r.delta ?? 0) > 0 ? `+${r.delta}` : String(r.delta ?? 0) },
  { title: t('task.col.item'), key: 'sku' },
  { title: t('task.col.where'), key: 'location', render: (r) => show(r.location) ?? '—' },
  { title: t('task.col.why'), key: 'reason' },
  { title: t('task.col.by'), key: 'actor' },
])
</script>

<template>
  <div class="detail">
    <NSpace align="center" :size="8">
      <NTag :type="status.tone" round>{{ status.label }}</NTag>
      <NText depth="3">#{{ task.id }} · {{ t(task.type === 'count' ? 'task.type.count' : 'task.type.pick') }}</NText>
    </NSpace>

    <NDescriptions :column="1" label-placement="left" size="small" style="margin-top: calc(12px * var(--oc-scale, 1))">
      <NDescriptionsItem :label="t('task.detail.worker')">
        <NText v-if="task.assigned_to">{{ task.assigned_to }}</NText>
        <NText v-else type="warning">{{ t('task.detail.unassignedWas', { name: task.assigned_name ?? '—' }) }}</NText>
      </NDescriptionsItem>
      <NDescriptionsItem v-if="task.reference" :label="t('task.detail.reference')">{{ task.reference }}</NDescriptionsItem>
      <NDescriptionsItem v-if="task.note" :label="t('task.detail.note')">{{ task.note }}</NDescriptionsItem>
      <NDescriptionsItem :label="t('task.detail.created')">{{ t('task.detail.atBy', { at: formatShort(task.created_at), who: task.created_by }) }}</NDescriptionsItem>
      <NDescriptionsItem v-if="task.closed_at" :label="t('task.detail.closed')">{{ t('task.detail.atBy', { at: formatShort(task.closed_at), who: task.closed_by ?? '—' }) }}</NDescriptionsItem>
    </NDescriptions>

    <template v-if="task.type === 'count'">
      <NDescriptions :column="1" label-placement="left" size="small" style="margin-top: calc(8px * var(--oc-scale, 1))">
        <NDescriptionsItem :label="t('task.col.item')">{{ task.lines[0]?.sku }} {{ task.lines[0]?.item_name }}</NDescriptionsItem>
        <NDescriptionsItem :label="t('task.col.where')">{{ show(task.lines[0]?.location) ?? show(task.current_location) ?? t('task.detail.noLocation') }}</NDescriptionsItem>
      </NDescriptions>
      <NAlert v-if="result" :type="task.difference === 0 ? 'success' : 'warning'" :show-icon="false" style="margin-top: calc(12px * var(--oc-scale, 1))">
        <NText strong>{{ result }}</NText>
      </NAlert>
    </template>
    <template v-else>
      <NText v-if="entered(task).some((l) => !leaves(task).some((leaf) => leaf.sku === l.sku))" depth="3" tag="p" style="margin: calc(12px * var(--oc-scale, 1)) 0 calc(4px * var(--oc-scale, 1))">
        {{ t('task.detail.asEntered') }} <span v-for="l in entered(task)" :key="l.id">{{ l.qty }} × {{ l.sku }} {{ l.item_name }}; </span>
      </NText>
      <NDataTable :columns="lineColumns" :data="leaves(task)" size="small" :bordered="false" style="margin-top: calc(8px * var(--oc-scale, 1))" />
    </template>

    <template v-if="actionable">
      <div class="actions" :style="{ borderTopColor: theme.dividerColor }">
        <NSpace :size="8" align="center">
          <WorkerSelect v-model:value="reassignTo" :placeholder="t('task.detail.giveTo')" style="width: calc(180px * var(--oc-scale, 1))" />
          <NButton :disabled="!reassignTo" @click="reassign">{{ t('task.detail.reassign') }}</NButton>
        </NSpace>
        <NSpace :size="8">
          <NButton v-if="task.type === 'pick' && task.status === 'blocked'" type="primary" @click="askClose">{{ t('task.closePicked.confirm') }}</NButton>
          <NButton type="error" secondary @click="askCancel">{{ t('task.cancel.confirm') }}</NButton>
        </NSpace>
      </div>
    </template>

    <NText tag="h4" style="margin: calc(20px * var(--oc-scale, 1)) 0 calc(8px * var(--oc-scale, 1)); display: block">{{ t('task.detail.stockChanges') }}</NText>
    <NText v-if="!task.stock_log.length" depth="3">{{ t('task.detail.noneYet') }}</NText>
    <NDataTable v-else :columns="logColumns" :data="task.stock_log" size="small" :bordered="false" :scroll-x="560" />

    <NModal :show="cancelling" preset="card" :title="t('task.cancel.title')" style="width: min(440px, calc(100vw - calc(32px * var(--oc-scale, 1))))" @update:show="cancelling = $event">
      <NText tag="p" style="margin-top: 0">{{ t('task.detail.pickedAsk') }}</NText>
      <NRadioGroup v-model:value="returnStock">
        <NSpace vertical>
          <NRadio :value="true">{{ t('task.detail.returnStock') }}</NRadio>
          <NRadio :value="false">{{ t('task.detail.keepDeducted') }}</NRadio>
        </NSpace>
      </NRadioGroup>
      <NText depth="3" tag="p">{{ t('task.detail.logged') }}</NText>
      <NSpace justify="end">
        <NButton @click="cancelling = false">{{ t('task.detail.keepTask') }}</NButton>
        <NButton type="error" @click="confirmCancel">{{ t('task.cancel.confirm') }}</NButton>
      </NSpace>
    </NModal>
  </div>
</template>

<style scoped>
.actions {
  display: flex;
  flex-wrap: wrap;
  gap: calc(12px * var(--oc-scale, 1));
  justify-content: space-between;
  margin-top: calc(16px * var(--oc-scale, 1));
  padding-top: calc(12px * var(--oc-scale, 1));
  border-top: 1px solid;
}
</style>
