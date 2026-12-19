<script setup lang="ts">
import { ref, watch } from 'vue'
import { NAlert, NButton, NForm, NFormItem, NInput, NModal, NRadioButton, NRadioGroup, NSpace, NText } from 'naive-ui'
import type { Device } from '../stores/devices'
import { configBody, configForm, deviceName, type ConfigForm, type DeviceConfigBody } from '../lib/devices'
import { t } from '../i18n'
import { errorText } from '../lib/errors'

/** Device settings… (T8.5, P-73): what the server pushes to this device. Empty means "not pushed". */
const props = defineProps<{ device: Device | null; submit: (body: DeviceConfigBody) => Promise<void> }>()
const emit = defineEmits<{ close: [] }>()
const form = ref<ConfigForm>({ primary: '', fallback: '', scanInput: 'default', scanSuffix: 'default', map: 'default' })
const busy = ref(false)
const error = ref<string | null>(null)

watch(
  () => props.device,
  (d) => {
    if (d) form.value = configForm(d)
    error.value = null
  },
)

async function onSubmit() {
  if (busy.value) return
  const result = configBody(form.value)
  if ('error' in result) {
    error.value = t(result.error)
    return
  }
  busy.value = true
  try {
    await props.submit(result.body)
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
    :title="device ? t('device.settings.title', { name: deviceName(device) }) : ''"
    style="width: min(480px, calc(100vw - calc(32px * var(--oc-scale, 1))))"
    @update:show="(open: boolean) => !open && emit('close')"
  >
    <NText depth="3" tag="p" style="margin: 0 0 calc(12px * var(--oc-scale, 1))">{{ t('device.settings.intro') }}</NText>
    <NForm label-placement="top" @submit.prevent="onSubmit">
      <NFormItem :label="t('device.settings.primary')">
        <NInput v-model:value="form.primary" placeholder="https://api.example.com" data-test="primary" />
      </NFormItem>
      <NFormItem :label="t('device.settings.fallback')">
        <NInput v-model:value="form.fallback" placeholder="http://192.168.1.50:8000" data-test="fallback" />
      </NFormItem>
      <NText depth="3" tag="p" style="margin: calc(-8px * var(--oc-scale, 1)) 0 calc(12px * var(--oc-scale, 1))">{{ t('device.settings.profileNote') }}</NText>
      <NFormItem :label="t('device.settings.scanInput')">
        <NRadioGroup v-model:value="form.scanInput">
          <NRadioButton value="default">{{ t('device.settings.deviceDecides') }}</NRadioButton>
          <NRadioButton value="wedge">{{ t('device.settings.wedge') }}</NRadioButton>
          <NRadioButton value="camera" data-test="scan-input-camera">{{ t('device.settings.camera') }}</NRadioButton>
        </NRadioGroup>
      </NFormItem>
      <NText v-if="form.scanInput === 'camera'" depth="3" tag="p" data-test="camera-note" style="margin: calc(-8px * var(--oc-scale, 1)) 0 calc(12px * var(--oc-scale, 1))">{{ t('device.settings.cameraNote') }}</NText>
      <NFormItem :label="t('device.settings.scanSuffix')">
        <NRadioGroup v-model:value="form.scanSuffix">
          <NRadioButton value="default">{{ t('device.settings.deviceDecides') }}</NRadioButton>
          <NRadioButton value="enter">Enter</NRadioButton>
          <NRadioButton value="tab">Tab</NRadioButton>
        </NRadioGroup>
      </NFormItem>
      <NFormItem :label="t('device.settings.map')">
        <NRadioGroup v-model:value="form.map" data-test="map">
          <NRadioButton value="default">{{ t('device.settings.deviceDecides') }}</NRadioButton>
          <NRadioButton value="on">{{ t('device.settings.mapOn') }}</NRadioButton>
          <NRadioButton value="off">{{ t('device.settings.mapOff') }}</NRadioButton>
        </NRadioGroup>
      </NFormItem>
      <NText depth="3" tag="p" style="margin: calc(-8px * var(--oc-scale, 1)) 0 calc(12px * var(--oc-scale, 1))">{{ t('device.settings.mapNote') }}</NText>
    </NForm>
    <NAlert v-if="error" type="error">{{ error }}</NAlert>
    <template #footer>
      <NSpace justify="end">
        <NButton @click="emit('close')">{{ t('common.cancel') }}</NButton>
        <NButton type="primary" :loading="busy" data-test="save-settings" @click="onSubmit">{{ t('common.save') }}</NButton>
      </NSpace>
    </template>
  </NModal>
</template>
