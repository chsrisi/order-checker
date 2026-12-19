<script setup lang="ts">
import { computed, ref } from 'vue'
import { NButton, NSpace, useDialog, useMessage } from 'naive-ui'
import WorkerSelect from '../tasks/WorkerSelect.vue'
import { useOrders } from '../../stores/orders'
import { errorText } from '../../lib/errors'
import type { Order, PickEntry } from '../../lib/orders'
import { t } from '../../i18n'

/**
 * Release or reassign a claimed order (T12.4, P-68). Reassign moves the order with its picks;
 * release is only offered without picks, since a pick must have an owner.
 */
const props = defineProps<{ order: Order; picks: PickEntry[] }>()
const store = useOrders()
const dialog = useDialog()
const message = useMessage()
const to = ref<string | null>(null)
const hasPicks = computed(() => props.picks.some((p) => p.order_sn === props.order.order_sn && p.qty > 0))

async function run(action: () => Promise<unknown>, done: string) {
  try {
    await action()
    message.success(done)
  } catch (e) {
    message.error(errorText(e))
  }
}

function reassign() {
  const worker = to.value
  if (!worker || worker === props.order.owner_user) return
  void run(() => store.reassign(props.order.order_sn, worker), t('order.claim.given', { worker }))
  to.value = null
}

function release() {
  const holder = props.order.owner_user ?? ''
  dialog.warning({
    title: t('order.claim.releaseTitle', { order: props.order.order_sn }),
    content: t('order.claim.releaseText', { worker: holder }),
    positiveText: t('order.claim.release'),
    negativeText: t('common.cancel'),
    onPositiveClick: () => run(() => store.release(props.order.order_sn), t('order.claim.released')),
  })
}
</script>

<template>
  <NSpace :size="8" align="center" class="claim" @click.stop>
    <WorkerSelect v-model:value="to" :placeholder="t('order.claim.giveTo')" style="width: calc(180px * var(--oc-scale, 1))" />
    <NButton size="small" :disabled="!to || to === order.owner_user" @click="reassign">{{ t('order.claim.reassign') }}</NButton>
    <NButton size="small" :disabled="hasPicks" :title="hasPicks ? t('order.claim.releaseHasPicks') : undefined" @click="release">
      {{ t('order.claim.release') }}
    </NButton>
  </NSpace>
</template>

<style scoped>
.claim {
  padding-top: calc(8px * var(--oc-scale, 1));
}
</style>
