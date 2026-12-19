<script setup lang="ts">
import { ref, watch } from 'vue'
import { NAlert, NButton, NInput, NModal, NSpace, NText } from 'naive-ui'
import type { Device } from '../stores/devices'
import { deviceName } from '../lib/devices'
import { t } from '../i18n'
import { errorText } from '../lib/errors'

/** Rename… (T8.6, V2_UX §2.8 open point 2): the name the console shows, e.g. "MT67-2". */
const props = defineProps<{ device: Device | null; submit: (label: string) => Promise<void> }>()
const emit = defineEmits<{ close: [] }>()
const label = ref('')
const busy = ref(false)
const error = ref<string | null>(null)

watch(
  () => props.device,
  (d) => {
    label.value = d?.label ?? ''
    error.value = null
  },
)

async function onSubmit() {
  if (busy.value || label.value.trim().length > 40) return
  busy.value = true
  try {
    await props.submit(label.value)
    emit('close')
  } catch (e) {
    error.value = errorText(e)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <NModal
    :show="device !== null"
    preset="card"
    :title="device ? t('device.rename.title', { name: deviceName(device) }) : ''"
    style="width: min(400px, calc(100vw - calc(32px * var(--oc-scale, 1))))"
    @update:show="(open: boolean) => !open && emit('close')"
  >
    <NInput v-model:value="label" :placeholder="t('device.rename.placeholder')" :maxlength="40" show-count autofocus @keyup.enter="onSubmit" />
    <NText depth="3" tag="p" style="margin: calc(8px * var(--oc-scale, 1)) 0 0">
      {{ t('device.rename.note', { model: device?.model ?? '—', id: device?.id.slice(0, 8) ?? '' }) }}
    </NText>
    <NAlert v-if="error" type="error" style="margin-top: calc(12px * var(--oc-scale, 1))">{{ error }}</NAlert>
    <template #footer>
      <NSpace justify="end">
        <NButton @click="emit('close')">{{ t('common.cancel') }}</NButton>
        <NButton type="primary" :loading="busy" @click="onSubmit">{{ t('common.save') }}</NButton>
      </NSpace>
    </template>
  </NModal>
</template>
