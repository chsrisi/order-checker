<script setup lang="ts">
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import { NAlert, NButton, NText } from 'naive-ui'
import type { Alert } from '../lib/overview'
import { t } from '../i18n'

/** *Needs you now* (step 20): most urgent first, each with *Open*; one quiet line when nothing does. */
const props = defineProps<{ alerts: Alert[] }>()
const router = useRouter()
const sorted = computed(() => [...props.alerts].sort((a, b) => a.rank - b.rank))

function go(a: Alert) {
  a.before?.()
  void router.push(a.to)
}
</script>

<template>
  <section class="block" data-test="overview-alerts">
    <h3>{{ t('overview.needsYou') }}</h3>
    <NText v-if="!sorted.length" depth="3" data-test="overview-calm">{{ t('overview.nothing') }}</NText>
    <NAlert v-for="a in sorted" :key="a.key" :type="a.type" class="oc-strip alert" :data-test="`alert-${a.key}`">
      <div class="alert-row">
        <span>{{ a.text }}</span>
        <NButton size="tiny" secondary @click="go(a)">{{ t('common.open') }}</NButton>
      </div>
    </NAlert>
  </section>
</template>

<style scoped>
.block {
  margin-bottom: calc(20px * var(--oc-scale, 1));
}
.block h3 {
  margin: 0 0 calc(8px * var(--oc-scale, 1));
  font-size: var(--oc-title, 16px);
  font-weight: 500;
}
.alert {
  margin-bottom: calc(6px * var(--oc-scale, 1));
}
.alert-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: calc(8px * var(--oc-scale, 1));
}
</style>
