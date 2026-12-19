<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { NAlert, NButton, NModal, NSpace, NSpin, NText } from 'naive-ui'
import { useDevices, type Device } from '../stores/devices'
import { deviceName, formatLeft } from '../lib/devices'
import { groupCode, qrSvg } from '../lib/qr'
import { parseUtc } from '../lib/time'
import { t } from '../i18n'
import { errorText } from '../lib/errors'

/**
 * Enroll a device (T8.3, V2_DEVICE_CONTROL_DELTA DC3–DC5): a one-time code as a QR and as text.
 * The scanner reads it in its hidden settings ("Enroll by QR") or the code is typed there. The
 * dialog notices the new device from the live device list and says so.
 */
const props = defineProps<{ show: boolean }>()
const emit = defineEmits<{ close: [] }>()
const devices = useDevices()

const code = ref<{ code: string; qr_text: string; address: string; expires_at: string } | null>(null)
const error = ref<string | null>(null)
const loading = ref(false)
const now = ref(Date.now())
const before = ref(new Map<string, string>())
let timer: ReturnType<typeof setInterval> | undefined

const svg = computed(() => (code.value ? qrSvg(code.value.qr_text) : ''))
const secondsLeft = computed(() => (code.value ? (parseUtc(code.value.expires_at).getTime() - now.value) / 1000 : 0))
const enrolled = computed<Device | null>(
  () => devices.list.find((d) => d.status === 'active' && before.value.get(d.id) !== 'active') ?? null,
)

async function fresh() {
  loading.value = true
  error.value = null
  before.value = new Map(devices.list.map((d) => [d.id, d.status]))
  try {
    code.value = await devices.enrollmentCode()
  } catch (e) {
    code.value = null
    error.value = errorText(e)
  } finally {
    loading.value = false
  }
}

watch(
  () => props.show,
  (open) => {
    clearInterval(timer)
    if (!open) return
    code.value = null
    void fresh()
    timer = setInterval(() => (now.value = Date.now()), 1000)
  },
  { immediate: true },
)
onBeforeUnmount(() => clearInterval(timer))
</script>

<template>
  <NModal
    :show="show"
    preset="card"
    :title="t('device.enroll.title')"
    style="width: min(420px, calc(100vw - calc(32px * var(--oc-scale, 1))))"
    @update:show="(open: boolean) => !open && emit('close')"
  >
    <NAlert v-if="enrolled" type="success" data-test="enrolled">
      {{ t('device.enroll.done', { name: deviceName(enrolled) }) }}
    </NAlert>
    <NAlert v-else-if="error" type="error">{{ error }}</NAlert>
    <NSpin v-else-if="loading" class="oc-loading" />
    <div v-else-if="code" style="display: grid; justify-items: center; gap: calc(8px * var(--oc-scale, 1))">
      <NText depth="3">{{ t('device.enroll.intro') }}</NText>
      <!-- bwip-js output: paths only, no text from outside (lib/qr.ts) -->
      <div v-if="secondsLeft > 0" class="qr" data-test="qr" v-html="svg" /><!-- eslint-disable-line vue/no-v-html -- bwip-js SVG, see above -->
      <NText strong class="oc-mono" style="font-size: var(--oc-display); letter-spacing: calc(2px * var(--oc-scale, 1))" data-test="code">{{ groupCode(code.code) }}</NText>
      <NText v-if="secondsLeft > 0" depth="3">{{ t('device.enroll.left', { left: formatLeft(secondsLeft), address: code.address }) }}</NText>
      <NText v-else type="warning">{{ t('device.enroll.expired') }}</NText>
    </div>
    <template #footer>
      <NSpace justify="end">
        <NButton v-if="!enrolled && code && secondsLeft <= 0" @click="fresh">{{ t('device.enroll.newCode') }}</NButton>
        <NButton type="primary" @click="emit('close')">{{ t('common.close') }}</NButton>
      </NSpace>
    </template>
  </NModal>
</template>

<style scoped>
.qr :deep(svg) {
  width: calc(240px * var(--oc-scale, 1));
  height: calc(240px * var(--oc-scale, 1));
  background: #fff; /* oc-allow-colour: a QR code needs a white quiet zone in either theme */
}
</style>
