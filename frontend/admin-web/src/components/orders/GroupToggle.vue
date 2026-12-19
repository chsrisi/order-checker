<script setup lang="ts">
import { NText } from 'naive-ui'

/** A status group's head on the Orders boards (OngoingOrders, PairedBoard): ▸/▾, the label and the count; a click folds it. */
defineProps<{ label: string; count: number; collapsed: boolean; warn?: boolean }>()
const emit = defineEmits<{ toggle: [] }>()
</script>

<template>
  <button class="group" :class="{ warn }" type="button" :aria-expanded="!collapsed" @click="emit('toggle')">
    <span>{{ collapsed ? '▸' : '▾' }} {{ label }}</span>
    <NText depth="3">{{ count }}</NText>
  </button>
</template>

<style scoped>
.group {
  all: unset;
  box-sizing: border-box;
  width: 100%;
  display: flex;
  justify-content: space-between;
  padding: calc(8px * var(--oc-scale, 1)) calc(4px * var(--oc-scale, 1));
  font-weight: 600;
  cursor: pointer;
}
.group.warn {
  color: var(--oc-warning);
}
</style>
