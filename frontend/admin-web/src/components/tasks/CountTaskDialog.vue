<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { NAlert, NButton, NForm, NFormItem, NInput, NModal, NSelect, NSpace, NText } from 'naive-ui'
import ItemPicker from './ItemPicker.vue'
import WorkerSelect from './WorkerSelect.vue'
import { binsOf, countBody, countProblem, type CountForm } from '../../lib/tasks'
import type { Schemas } from '../../api'
import { t } from '../../i18n'
import { errorText } from '../../lib/errors'
import { useLayout } from '../../stores/layout'
import { displayLocation, displayLocations } from '../../lib/locations'

/** New count task (V2_UX §2.12): item, the bin in `multi` mode, the worker. Blind for the worker. */
const props = defineProps<{ show: boolean; mode: 'single' | 'multi'; submit: (body: unknown) => Promise<void> }>()
const emit = defineEmits<{ 'update:show': [boolean] }>()

const form = ref<CountForm>({ sku: null, worker: null, location: null, note: '' })
const item = ref<Schemas['WarehouseItemResponse'] | null>(null)
const touched = ref(false)
const busy = ref(false)
const error = ref<string | null>(null)

watch(
  () => props.show,
  (open) => {
    if (!open) return
    form.value = { sku: null, worker: null, location: null, note: '' }
    item.value = null
    touched.value = false
    error.value = null
  },
)

const layout = useLayout()
void layout.ensure()
const bins = computed(() => binsOf(item.value?.location).map((b) => ({ label: displayLocation(b, layout.index), value: b })))
const problem = computed(() => countProblem(form.value, props.mode))

function onPick(picked: Schemas['WarehouseItemResponse'] | null) {
  item.value = picked
  const only = binsOf(picked?.location)
  form.value.location = only.length === 1 ? only[0]! : null
}

async function onSubmit() {
  touched.value = true
  if (problem.value) return
  busy.value = true
  error.value = null
  try {
    await props.submit(countBody(form.value, props.mode))
    emit('update:show', false)
  } catch (e) {
    error.value = errorText(e)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <NModal :show="show" preset="card" :title="t('countTask.title')" style="width: min(480px, calc(100vw - calc(32px * var(--oc-scale, 1))))" @update:show="emit('update:show', $event)">
    <NForm @submit.prevent="onSubmit">
      <NText depth="3" tag="p" style="margin: 0 0 calc(12px * var(--oc-scale, 1))">
        {{ t('countTask.intro') }}
      </NText>
      <NFormItem :label="t('countTask.item')">
        <ItemPicker v-model:value="form.sku" @pick="onPick" />
      </NFormItem>
      <NFormItem v-if="mode === 'multi'" :label="t('countTask.bin')">
        <NSelect
          v-model:value="form.location"
          :options="bins"
          filterable
          tag
          :disabled="!form.sku"
          :placeholder="t('countTask.binPlaceholder')"
        />
      </NFormItem>
      <NFormItem v-else :label="t('countTask.location')">
        <NText :depth="item?.location ? 1 : 3">{{ form.sku ? (item?.location ? displayLocations(item.location, layout.index) : t('task.detail.noLocation')) : t('countTask.chooseFirst') }}</NText>
      </NFormItem>
      <NFormItem :label="t('countTask.worker')">
        <WorkerSelect v-model:value="form.worker" />
      </NFormItem>
      <NFormItem :label="t('countTask.note')">
        <NInput v-model:value="form.note" maxlength="500" :placeholder="t('countTask.notePlaceholder')" />
      </NFormItem>
      <NAlert v-if="touched && problem" type="warning" :show-icon="false" style="margin-bottom: calc(12px * var(--oc-scale, 1))">{{ problem }}</NAlert>
      <NAlert v-if="error" type="error" style="margin-bottom: calc(12px * var(--oc-scale, 1))">{{ error }}</NAlert>
      <NSpace justify="end">
        <NButton @click="emit('update:show', false)">{{ t('common.cancel') }}</NButton>
        <NButton type="primary" attr-type="submit" :loading="busy">{{ t('countTask.create') }}</NButton>
      </NSpace>
    </NForm>
  </NModal>
</template>
