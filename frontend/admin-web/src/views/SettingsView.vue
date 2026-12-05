<script setup lang="ts">
import { NButton, NCard, NTag, NText, useMessage } from 'naive-ui'
import { useShopeeIp } from '../stores/shopeeIp'
import { formatShort } from '../lib/time'
import { t } from '../i18n'

/**
 * Settings (V2_UX §2.6): the server IP as Shopee last saw it, for every console account
 * (DEV_SCOPE_DELTA DQ5, DQ15). The Shopee tokens moved to Dev → Shopee (T11.4).
 */
const ip = useShopeeIp()
void ip.load()
const message = useMessage()

async function copyIp() {
  try {
    await navigator.clipboard.writeText(ip.status?.ip ?? '')
    message.success(t('settings.ipCopied'))
  } catch {
    message.error(t('settings.copyFailed'))
  }
}
</script>

<template>
  <div class="page">
    <NCard :title="t('settings.title')">
      <div class="ip" data-test="shopee-ip">
        <NText depth="3">{{ t('settings.ipLabel') }}</NText>
        <NText strong code>{{ ip.status?.ip ?? t('settings.ipUnknown') }}</NText>
        <NButton size="tiny" quaternary :disabled="!ip.status?.ip" @click="copyIp">{{ t('settings.copy') }}</NButton>
        <NTag v-if="ip.refused" type="warning" size="small" round>
          {{ t('settings.ipRefused', { since: formatShort(ip.status?.undeclared_since) }) }}
        </NTag>
        <NTag v-else-if="ip.status?.ip" type="success" size="small" round>{{ t('settings.ipAccepted') }}</NTag>
        <NText depth="3" style="font-size: 12px">
          {{ t('settings.ipNote') }}
        </NText>
      </div>
    </NCard>
  </div>
</template>

<style scoped>
.page {
  max-width: 760px;
}
.ip {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 10px;
  align-items: center;
  margin: 4px 0 4px;
}
</style>
