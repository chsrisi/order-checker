<script setup lang="ts">
import { computed } from 'vue'
import { useWorkerColor } from '../lib/useWorkerColor'

/** A worker's colour as a small dot before their name (T15.1, WC3). Nothing for no name. */
const props = defineProps<{ name: string | null | undefined }>()
const color = useWorkerColor()
const c = computed(() => color(props.name))
</script>

<template>
  <span v-if="c" class="worker-dot" :style="{ background: c }" aria-hidden="true" />
</template>

<style scoped>
.worker-dot {
  display: inline-block;
  width: 8px;
  height: 8px;
  border-radius: 50%;
  margin-right: 5px;
  vertical-align: 0.05em;
  flex: none;
}
</style>
