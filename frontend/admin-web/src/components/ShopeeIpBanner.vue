<script setup lang="ts">
import { NAlert, NButton, NText, useMessage } from 'naive-ui'
import { useShopeeIp } from '../stores/shopeeIp'
import { formatShort } from '../lib/time'
import { t } from '../i18n'

/** Shown while Shopee refuses the server's IP (T11.1, DEV_SCOPE_DELTA DQ5, DQ16). */
const ip = useShopeeIp()
const message = useMessage()

async function copy() {
  try {
    await navigator.clipboard.writeText(ip.status?.ip ?? '')
    message.success(t('settings.ipCopied'))
  } catch {
    message.error(t('settings.copyFailed'))
  }
}
</script>

<template>
  <NAlert v-if="ip.banner" type="warning" closable class="shopee-ip" :title="t('shopeeIp.title')" data-test="shopee-ip-banner" @close="ip.dismiss()">
    {{ t('shopeeIp.body', { since: formatShort(ip.status?.undeclared_since) }) }}
    <div class="row">
      <NText strong code>{{ ip.status?.ip }}</NText>
      <NButton size="tiny" secondary @click="copy">{{ t('settings.copy') }}</NButton>
    </div>
  </NAlert>
</template>

<style scoped>
.shopee-ip {
  margin-bottom: 16px;
}
.row {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 6px;
  flex-wrap: wrap;
}
</style>
