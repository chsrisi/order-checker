<script setup lang="ts">
import { ref } from 'vue'
import { NAlert, NButton, NText, useMessage } from 'naive-ui'
import { useShopeeIp } from '../stores/shopeeIp'
import { formatShort } from '../lib/time'
import { t } from '../i18n'

/** Shown while Shopee refuses the server's IP (T11.1, DEV_SCOPE_DELTA DQ5, DQ16). */
const ip = useShopeeIp()
const message = useMessage()
/** One line by default (T19.4): the title, the IP and Copy; the explanation on demand. */
const details = ref(false)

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
  <NAlert v-if="ip.banner" type="warning" closable class="shopee-ip oc-strip" data-test="shopee-ip-banner" @close="ip.dismiss()">
    <div class="row">
      <NText strong>{{ t('shopeeIp.title') }}</NText>
      <NText strong code>{{ ip.status?.ip }}</NText>
      <NButton size="tiny" secondary @click="copy">{{ t('settings.copy') }}</NButton>
      <NButton size="tiny" text type="primary" data-test="shopee-ip-details" @click="details = !details">{{ details ? t('attention.hide') : t('shell.details') }}</NButton>
    </div>
    <div v-if="details" class="body" data-test="shopee-ip-body">{{ t('shopeeIp.body', { since: formatShort(ip.status?.undeclared_since) }) }}</div>
  </NAlert>
</template>

<style scoped>
.shopee-ip {
  margin-bottom: calc(8px * var(--oc-scale, 1));
}
.row {
  display: flex;
  align-items: center;
  gap: calc(8px * var(--oc-scale, 1));
  flex-wrap: wrap;
}
.body {
  margin-top: calc(4px * var(--oc-scale, 1));
}
</style>
