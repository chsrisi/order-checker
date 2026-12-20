<script setup lang="ts">
import { computed, h } from 'vue'
import { NButton, NCard, NDataTable, NInput, NInputNumber, NText, type DataTableColumns } from 'naive-ui'
import { typedFields, type Entry, type LabelKind } from '../../lib/labels'
import { t } from '../../i18n'

/**
 * The job's lines (T22.5): one per item or location, its label count and the values typed for
 * it (empty = the item's own). A table on the desktop, cards on a phone (UX.md §1.3).
 */
const props = defineProps<{ entries: Entry[]; kind: LabelKind; mobile: boolean; canEdit: boolean }>()
const emit = defineEmits<{ remove: [key: string]; edit: [sku: string] }>()

const fields = computed(() => typedFields(props.kind))
const fieldLabel = (f: string) => t(`labels.field.${f}` as never)

function valueInput(e: Entry, f: string) {
  return h(NInput, {
    size: 'small',
    value: e.values[f] ?? '',
    placeholder: fieldLabel(f),
    clearable: true,
    'onUpdate:value': (v: string) => (e.values[f] = v ?? ''),
  })
}

function countInput(e: Entry) {
  return h(NInputNumber, {
    size: 'small',
    value: e.count,
    min: 1,
    max: 500,
    style: 'width: calc(96px * var(--oc-scale, 1))',
    'onUpdate:value': (v: number | null) => (e.count = Math.max(1, Math.min(500, v ?? 1))),
  })
}

function actions(e: Entry) {
  return h('div', { class: 'entry-actions' }, [
    props.kind !== 'location' && props.canEdit
      ? h(NButton, { size: 'small', quaternary: true, onClick: () => emit('edit', e.subject) }, () => t('labels.editItem'))
      : null,
    h(NButton, { size: 'small', quaternary: true, type: 'error', onClick: () => emit('remove', e.key) }, () => t('labels.remove')),
  ])
}

const columns = computed<DataTableColumns<Entry>>(() => [
  {
    title: props.kind === 'location' ? t('labels.col.location') : t('labels.col.item'),
    key: 'subject',
    minWidth: 160,
    render: (e) => h('div', [h(NText, { strong: true }, () => e.subject), e.caption ? h('div', { class: 'caption' }, e.caption) : null]),
  },
  { title: t('labels.col.count'), key: 'count', width: 120, render: countInput },
  ...fields.value.map((f) => ({ title: fieldLabel(f), key: `v_${f}`, minWidth: 120, render: (e: Entry) => valueInput(e, f) })),
  { title: '', key: 'actions', align: 'right' as const, width: 170, render: actions },
])
</script>

<template>
  <div v-if="mobile" class="cards" data-testid="label-entry-cards">
    <NCard v-for="e in entries" :key="e.key" size="small">
      <div class="card-head">
        <div>
          <NText strong>{{ e.subject }}</NText>
          <div v-if="e.caption" class="caption">{{ e.caption }}</div>
        </div>
        <component :is="() => countInput(e)" />
      </div>
      <div class="card-values">
        <component :is="() => valueInput(e, f)" v-for="f in fields" :key="f" />
      </div>
      <component :is="() => actions(e)" />
    </NCard>
  </div>
  <NDataTable
    v-else
    :columns="columns"
    :data="entries"
    :bordered="false"
    size="small"
    :row-key="(e: Entry) => e.key"
    :scroll-x="700"
    data-testid="label-entries"
  />
</template>

<style scoped>
.cards {
  display: grid;
  gap: calc(10px * var(--oc-scale, 1));
}
.card-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: calc(8px * var(--oc-scale, 1));
}
.card-values {
  display: grid;
  gap: calc(6px * var(--oc-scale, 1));
  margin: calc(8px * var(--oc-scale, 1)) 0;
}
.caption {
  font-size: var(--oc-font-small);
  opacity: 0.7;
}
:deep(.entry-actions) {
  display: flex;
  justify-content: flex-end;
  gap: calc(4px * var(--oc-scale, 1));
}
</style>
