<script setup lang="ts">
import { computed } from 'vue'
import { NButton, NDropdown, useDialog, useMessage } from 'naive-ui'
import { useOrders } from '../../stores/orders'
import { t } from '../../i18n'
import { errorText } from '../../lib/errors'

/** *Sync Shopee*, and *Reset sync state…* behind ⋯ with an explanation (A2). */
const store = useOrders()
const dialog = useDialog()
const message = useMessage()

async function sync() {
  try {
    await store.sync()
    message.success(t('orders.sync.done'))
  } catch (e) {
    message.error(t('orders.sync.failed', { error: errorText(e) }))
  }
}

const more = computed(() => [{ label: t('orders.sync.resetMenu'), key: 'reset' }])

function confirmReset() {
  dialog.warning({
    title: t('orders.sync.resetTitle'),
    content: t('orders.sync.resetContent'),
    positiveText: t('orders.sync.resetConfirm'),
    negativeText: t('common.cancel'),
    onPositiveClick: async () => {
      try {
        await store.resetSync()
        message.success(t('orders.sync.resetDone'))
      } catch (e) {
        message.error(errorText(e))
      }
    },
  })
}
</script>

<template>
  <div class="actions">
    <NButton type="primary" :loading="store.syncing" @click="sync">{{ t('orders.sync.button') }}</NButton>
    <NDropdown trigger="click" :options="more" @select="confirmReset">
      <NButton quaternary :aria-label="t('common.more')">⋯</NButton>
    </NDropdown>
  </div>
</template>

<style scoped>
.actions {
  display: flex;
  gap: 4px;
}
</style>
