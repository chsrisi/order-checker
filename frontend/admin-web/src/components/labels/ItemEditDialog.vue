<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { NAlert, NButton, NForm, NFormItem, NInput, NInputNumber, NModal, NSpace, NTag, NText, useMessage } from 'naive-ui'
import { api, type Schemas } from '../../api'
import { errorText } from '../../lib/errors'
import { EDITABLE_FIELDS, changedFields, type EditableField } from '../../lib/itemEdit'
import { t } from '../../i18n'

/**
 * Edit an item's label fields (IMPLEMENTATION_PLAN T22.6; LABEL_PRINTING_DELTA D16, D20, D23):
 * only existing items, only the eight fields the labels print and the default label note (D41). A saved field belongs to the
 * console: the workbook import keeps it until it is handed back here.
 */
type Item = Schemas['ItemDetail']
const props = defineProps<{ sku: string | null }>()
const emit = defineEmits<{ close: []; saved: [item: Item] }>()
const message = useMessage()

const item = ref<Item | null>(null)
const form = ref<Record<EditableField, string | number | null>>(Object.fromEntries(EDITABLE_FIELDS.map((f) => [f, null])) as Record<EditableField, string | number | null>)
const error = ref<string | null>(null)
const saving = ref(false)

const numeric = new Set<EditableField>(['qty_per_pack', 'whole_deno'])

function fill(it: Item) {
  item.value = it
  for (const f of EDITABLE_FIELDS) form.value[f] = it[f] ?? null
}

watch(
  () => props.sku,
  async (sku) => {
    item.value = null
    error.value = null
    if (!sku) return
    try {
      fill(await api().get<Item>(`/admin/items/${encodeURIComponent(sku)}`))
    } catch (e) {
      error.value = errorText(e)
    }
  },
  { immediate: true },
)

const changes = computed(() => (item.value ? changedFields(item.value, form.value) : {}))
const owned = computed(() => new Set(item.value?.console_fields ?? []))

async function save() {
  if (!item.value) return
  saving.value = true
  try {
    const saved = await api().patch<Item>(`/admin/items/${encodeURIComponent(item.value.sku)}`, changes.value)
    fill(saved)
    message.success(t('itemEdit.saved', { sku: saved.sku }))
    emit('saved', saved)
    emit('close')
  } catch (e) {
    error.value = errorText(e)
  } finally {
    saving.value = false
  }
}

async function handBack(field: EditableField) {
  if (!item.value) return
  try {
    fill(await api().delete<Item>(`/admin/items/${encodeURIComponent(item.value.sku)}/console-fields/${field}`))
    message.success(t('itemEdit.handedBack', { field: t(`itemEdit.field.${field}` as never) }))
  } catch (e) {
    error.value = errorText(e)
  }
}
</script>

<template>
  <NModal :show="sku !== null" preset="card" :title="t('itemEdit.title', { sku: sku ?? '' })" class="item-edit" @update:show="(v: boolean) => !v && emit('close')">
    <NText depth="3" tag="p" style="margin-top: 0">{{ t('itemEdit.note') }}</NText>
    <NAlert v-if="error" type="error" :show-icon="false" style="margin-bottom: calc(8px * var(--oc-scale, 1))">{{ error }}</NAlert>
    <NForm v-if="item" label-placement="top" size="small" data-testid="item-edit-form">
      <NFormItem v-for="f in EDITABLE_FIELDS" :key="f" :label="t(`itemEdit.field.${f}` as never)">
        <div class="field">
          <NInputNumber v-if="numeric.has(f)" v-model:value="form[f] as number | null" :min="0" clearable class="input" />
          <NInput v-else v-model:value="form[f] as string | null" clearable class="input" />
          <template v-if="owned.has(f)">
            <NTag size="small" type="info">{{ t('itemEdit.owned') }}</NTag>
            <NButton size="tiny" quaternary @click="handBack(f)">{{ t('itemEdit.handBack') }}</NButton>
          </template>
        </div>
      </NFormItem>
    </NForm>
    <template #footer>
      <NSpace justify="end">
        <NButton @click="emit('close')">{{ t('common.cancel') }}</NButton>
        <NButton type="primary" :disabled="!Object.keys(changes).length" :loading="saving" @click="save">{{ t('itemEdit.save') }}</NButton>
      </NSpace>
    </template>
  </NModal>
</template>

<style scoped>
.field {
  display: flex;
  align-items: center;
  gap: calc(6px * var(--oc-scale, 1));
  width: 100%;
  flex-wrap: wrap;
}
.input {
  flex: 1;
  min-width: calc(160px * var(--oc-scale, 1));
}
:global(.item-edit) {
  width: min(calc(560px * var(--oc-scale, 1)), 95vw);
}
</style>
