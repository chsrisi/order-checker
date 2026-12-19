<script setup lang="ts">
import { NButton, NEmpty, NText } from 'naive-ui'
import type { LocationLine } from '../../lib/stock'
import { t } from '../../i18n'

/** What is stored at a location or in a cluster (T17.4, delta Q5): the sidebar for a map tap or a bin lookup. */
/** `bare`: inside a tray, which draws the title and the ✕ itself. */
defineProps<{ title: string; lines: LocationLine[]; bare?: boolean }>()
const emit = defineEmits<{ close: []; open: [sku: string] }>()
</script>

<template>
  <div class="loc">
    <div v-if="!bare" class="head">
      <div>
        <div class="title">{{ t('finder.location.title', { title }) }}</div>
      </div>
      <NButton quaternary size="small" :aria-label="t('common.close')" @click="emit('close')">✕</NButton>
    </div>
    <h4>{{ t('finder.location.items') }}</h4>
    <NEmpty v-if="!lines.length" :description="t('finder.location.empty')" size="small" />
    <button v-for="l in lines" :key="l.sku" class="line" type="button" @click="emit('open', l.sku)">
      <span class="what"><strong>{{ l.sku }}</strong><NText depth="3">{{ l.name ?? t('order.unknownItem') }}</NText></span>
      <strong>{{ l.qty }}</strong>
    </button>
  </div>
</template>

<style scoped>
.loc {
  display: flex;
  flex-direction: column;
  gap: calc(8px * var(--oc-scale, 1));
}
.head {
  display: flex;
  justify-content: space-between;
  gap: calc(8px * var(--oc-scale, 1));
}
.title {
  font-weight: 600;
  font-size: calc(16px * var(--oc-scale, 1));
}
h4 {
  margin: 0;
  font-size: calc(13px * var(--oc-scale, 1));
  font-weight: 600;
}
.line {
  all: unset;
  box-sizing: border-box;
  display: flex;
  justify-content: space-between;
  gap: calc(8px * var(--oc-scale, 1));
  padding: calc(6px * var(--oc-scale, 1)) 0;
  border-bottom: 1px solid var(--n-border-color, rgba(128, 128, 128, 0.2));
  cursor: pointer;
}
.line:focus-visible {
  outline: 2px solid currentColor;
}
.what {
  display: flex;
  flex-direction: column;
  min-width: 0;
}
</style>
