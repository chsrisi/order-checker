<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { NAlert, NCard, NDescriptions, NDescriptionsItem, NSpace } from 'naive-ui'
import { api, type Schemas } from '../api'
import { useLive } from '../stores/live'
import { t } from '../i18n'
import { errorText } from '../lib/errors'
import { CONSOLE_VERSION } from '../lib/version'

const live = useLive()
const meta = ref<Schemas['MetaResponse'] | null>(null)
const error = ref<string | null>(null)

onMounted(async () => {
  try {
    meta.value = await api().get<Schemas['MetaResponse']>('/meta')
  } catch (e) {
    error.value = errorText(e)
  }
})
</script>

<template>
  <NSpace vertical size="large" style="max-width: calc(720px * var(--oc-scale, 1))">
    <NAlert type="info" :title="t('nav.server')">
      {{ t('server.intro') }}
    </NAlert>
    <NCard :title="t('nav.server')">
      <NAlert v-if="error" type="error">{{ error }}</NAlert>
      <NDescriptions v-else-if="meta" :column="1" label-placement="left">
        <NDescriptionsItem :label="t('server.version')">{{ meta.server_version }}</NDescriptionsItem>
        <NDescriptionsItem :label="t('server.consoleVersion')">{{ CONSOLE_VERSION }}</NDescriptionsItem>
        <NDescriptionsItem :label="t('server.environment')">{{ meta.app_env }}</NDescriptionsItem>
        <NDescriptionsItem :label="t('server.stockLocations')">{{ meta.stock_location_mode }}</NDescriptionsItem>
        <NDescriptionsItem :label="t('server.contracts')">{{ meta.client_contract.min }}–{{ meta.client_contract.max }}</NDescriptionsItem>
        <NDescriptionsItem :label="t('server.live')">{{ live.state }}</NDescriptionsItem>
      </NDescriptions>
    </NCard>
  </NSpace>
</template>
