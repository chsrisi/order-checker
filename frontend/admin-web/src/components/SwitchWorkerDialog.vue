<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { NAlert, NButton, NEmpty, NInput, NModal, NRadio, NRadioGroup, NSpace, NTag, NText } from 'naive-ui'
import type { Device } from '../stores/devices'
import type { Worker } from '../stores/workers'
import { deviceName, directAllowed, pickerRows, switchSummary, type SwitchMode } from '../lib/devices'
import { t } from '../i18n'
import { errorText } from '../lib/errors'

/** Switch worker… (T8.6, V2_UX §2.8): search, mark who is where, choose the mode, say what happens. */
const props = defineProps<{
  device: Device | null
  devices: Device[]
  workers: Worker[]
  submit: (username: string, mode: SwitchMode) => Promise<void>
}>()
const emit = defineEmits<{ close: [] }>()

const query = ref('')
const picked = ref<string | null>(null)
const mode = ref<SwitchMode>('direct')
const busy = ref(false)
const error = ref<string | null>(null)
const search = ref<InstanceType<typeof NInput> | null>(null)

watch(
  () => props.device,
  async (d) => {
    if (!d) return
    query.value = ''
    picked.value = null
    error.value = null
    mode.value = directAllowed(d) ? 'direct' : 'preselect'
    await nextTick()
    search.value?.focus()
  },
)

const rows = computed(() => (props.device ? pickerRows(props.workers, props.devices, props.device, query.value) : []))
const summary = computed(() => (props.device ? switchSummary(props.device, picked.value, mode.value) : ''))

async function onSubmit() {
  if (!picked.value || busy.value) return
  busy.value = true
  error.value = null
  try {
    await props.submit(picked.value, mode.value)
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
    :title="device ? t('device.switchDialog.title', { name: deviceName(device) }) : ''"
    style="width: min(440px, calc(100vw - 32px))"
    @update:show="(open: boolean) => !open && emit('close')"
  >
    <template v-if="device">
      <NInput ref="search" v-model:value="query" :placeholder="t('device.switchDialog.search')" clearable />
      <div class="list" role="listbox" :aria-label="t('nav.workers')">
        <NEmpty v-if="rows.length === 0" :description="t(query ? 'device.switchDialog.noMatch' : 'device.switchDialog.noWorkers')" size="small" style="margin: calc(12px * var(--oc-scale, 1)) 0" />
        <button
          v-for="r in rows"
          :key="r.username"
          type="button"
          role="option"
          :aria-selected="picked === r.username"
          :class="['row', { selected: picked === r.username }]"
          @click="picked = r.username"
        >
          <span>{{ picked === r.username ? '●' : '○' }} {{ r.username }}</span>
          <span class="tags">
            <NTag v-if="r.here" size="small" round>{{ t('device.switchDialog.here') }}</NTag>
            <NTag v-for="e in r.elsewhere" :key="e" size="small" round type="info">{{ t('device.switchDialog.elsewhere', { device: e }) }}</NTag>
          </span>
        </button>
      </div>
      <NRadioGroup v-model:value="mode" style="margin-top: calc(12px * var(--oc-scale, 1))">
        <NSpace vertical :size="4">
          <NRadio value="direct" :disabled="!directAllowed(device)">{{ t('device.switchDialog.direct') }}</NRadio>
          <NText v-if="!directAllowed(device)" depth="3" style="margin-left: calc(24px * var(--oc-scale, 1))">{{ t('device.switchDialog.approveFirst') }}</NText>
          <NRadio value="preselect">{{ t('device.switchDialog.preselect') }}</NRadio>
        </NSpace>
      </NRadioGroup>
      <NText tag="p" style="margin: calc(12px * var(--oc-scale, 1)) 0 0" data-test="summary">{{ summary }}</NText>
      <NAlert v-if="error" type="error" style="margin-top: calc(12px * var(--oc-scale, 1))">{{ error }}</NAlert>
    </template>
    <template #footer>
      <NSpace justify="end">
        <NButton @click="emit('close')">{{ t('common.cancel') }}</NButton>
        <NButton type="primary" :disabled="!picked" :loading="busy" @click="onSubmit">{{ t('device.switchDialog.submit') }}</NButton>
      </NSpace>
    </template>
  </NModal>
</template>

<style scoped>
.list {
  margin-top: calc(8px * var(--oc-scale, 1));
  max-height: calc(260px * var(--oc-scale, 1));
  overflow-y: auto;
  border: 1px solid var(--n-border-color, rgba(128, 128, 128, 0.3));
  border-radius: 4px;
}
.row {
  display: flex;
  width: 100%;
  justify-content: space-between;
  align-items: center;
  gap: calc(8px * var(--oc-scale, 1));
  padding: calc(8px * var(--oc-scale, 1)) calc(10px * var(--oc-scale, 1));
  background: none;
  border: none;
  color: inherit;
  font: inherit;
  text-align: left;
  cursor: pointer;
}
.row:hover,
.row.selected {
  background: rgba(128, 128, 128, 0.12);
}
.tags {
  display: flex;
  gap: calc(4px * var(--oc-scale, 1));
  flex-wrap: wrap;
  justify-content: flex-end;
}
</style>
