<script setup lang="ts">
import { computed, ref } from 'vue'
import { NButton, useMessage } from 'naive-ui'
import CloseDialog from './CloseDialog.vue'
import { useOrders, type CloseResult } from '../../stores/orders'
import { useOrdersBoard } from '../../stores/ordersBoard'
import { t } from '../../i18n'

/** The red close button; its label names the scope (Q41), and it opens the review. */
const data = useOrders()
const board = useOrdersBoard()
const message = useMessage()
const closing = ref(false)

function open() {
  board.openReview()
  closing.value = true
}

const label = computed(() => {
  const n = board.toClose.length
  const close = t('common.close')
  if (board.selected.size) return t('close.selected', { close, n })
  return board.tag ? t('close.allTag', { close, n, tag: board.tag }) : t('close.all', { close, n })
})

function onClosed(result: CloseResult) {
  board.clearSelection()
  message.success(t('close.done', { scans: result.outbound, orders: result.orders_done }))
}
</script>

<template>
  <NButton type="error" block :disabled="board.toClose.length === 0" @click="open">{{ label }}</NButton>
  <CloseDialog
    v-if="board.review"
    v-model:show="closing"
    :scans="board.review.scans"
    :orders="data.orders"
    :scope="board.review.scope"
    :hidden="board.review.hidden"
    :tags-of="(s) => board.tagsOf(s).tags"
    :close="data.close"
    @closed="onClosed"
  />
</template>
