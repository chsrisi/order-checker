<script setup lang="ts">
import { computed, ref } from 'vue'
import { NButton, NCard, NInputNumber, NRadioButton, NRadioGroup, NSpace, NText, useMessage } from 'naive-ui'
import { useLabels, type MapWall } from '../../stores/labels'
import { saveBlob } from '../../lib/download'
import { errorText } from '../../lib/errors'
import { t } from '../../i18n'

/** The A4 warehouse map (LABEL_PRINTING_DELTA D36): prints on the Epson, never on a Zebra. */
const store = useLabels()
const message = useMessage()
const WALLS: MapWall[] = ['both', 'left', 'right']
const wall = ref<MapWall>('both')
const copies = ref(1)
const busy = ref(false)
const printing = computed(() => store.config?.printing ?? 'off')

async function run(action: () => Promise<void>) {
  busy.value = true
  try {
    await action()
  } catch (e) {
    message.error(errorText(e))
  } finally {
    busy.value = false
  }
}
const print = () =>
  run(async () => {
    const r = await store.printMap(wall.value, copies.value)
    message.success(t(r.mode === 'dry_run' ? 'labels.map.printedDry' : 'labels.map.printed', { n: r.pages, job: r.job_id }))
  })
const download = () =>
  run(async () => {
    const { blob, name } = await store.downloadMap()
    saveBlob(blob, name)
  })
</script>

<template>
  <NCard size="small" :title="t('labels.map.title')" data-testid="warehouse-map-card">
    <NText depth="3" tag="p" style="margin-top: 0">{{ t('labels.map.note') }}</NText>
    <NSpace align="center" wrap>
      <NRadioGroup v-model:value="wall" size="small">
        <NRadioButton v-for="w in WALLS" :key="w" :value="w">{{ t(`labels.map.${w}` as never) }}</NRadioButton>
      </NRadioGroup>
      <NInputNumber v-model:value="copies" :min="1" :max="20" size="small" class="copies">
        <template #suffix>{{ t('labels.copies') }}</template>
      </NInputNumber>
      <NButton type="primary" :disabled="printing === 'off' || !copies" :loading="busy" data-testid="map-print" @click="print">{{ t('labels.print') }}</NButton>
      <NButton :disabled="busy" data-testid="map-download" @click="download">{{ t('labels.downloadPdf') }}</NButton>
    </NSpace>
  </NCard>
</template>

<style scoped>
.copies {
  width: calc(170px * var(--oc-scale, 1));
}
</style>
