<script setup lang="ts">
import { NButton, NDrawer, NDrawerContent, useThemeVars } from 'naive-ui'
import { useIsMobile } from '../lib/useIsMobile'
import { t } from '../i18n'

/**
 * The console's tray (docs/UX.md §1.1, mobile trays): one item, location or order opened from a
 * list. A view draws inside it; the tray owns the title row and the ✕.
 *
 * - Phone (below 768 px): it covers everything under the app bar, which stays visible; no
 *   strip of the page, its toolbar or its search shows. No larger/smaller switch.
 * - Desktop: a drawer on the right, `width` wide.
 *
 * Slots: `title` (the title row, beside the ✕) and the default slot (the view).
 */
withDefaults(defineProps<{ show: boolean; width?: number }>(), { width: 520 })
const emit = defineEmits<{ close: [] }>()
const mobile = useIsMobile()
const theme = useThemeVars()
</script>

<template>
  <div v-if="mobile && show" class="oc-tray" role="region" data-test="tray" :style="{ top: 'var(--oc-bar-h)', background: theme.bodyColor }">
    <div class="oc-tray-head">
      <div class="oc-tray-title"><slot name="title" /></div>
      <NButton quaternary size="small" :aria-label="t('common.close')" data-test="tray-close" @click="emit('close')">✕</NButton>
    </div>
    <div class="oc-tray-body"><slot /></div>
  </div>
  <NDrawer v-else-if="!mobile" :show="show" :width="width" placement="right" @update:show="(v: boolean) => !v && emit('close')">
    <NDrawerContent closable body-content-style="padding: calc(12px * var(--oc-scale, 1)) calc(16px * var(--oc-scale, 1))" data-test="tray">
      <template #header><div class="oc-tray-title"><slot name="title" /></div></template>
      <slot />
    </NDrawerContent>
  </NDrawer>
</template>

<style scoped>
/* Under the app bar (AppShell keeps it at the top; only the content scrolls), over the rest;
   `top` is the bar's height (inline, see the template). */
.oc-tray {
  position: fixed;
  left: 0;
  right: 0;
  bottom: 0;
  z-index: 1000;
  display: flex;
  flex-direction: column;
}
.oc-tray-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: calc(8px * var(--oc-scale, 1));
  padding: calc(10px * var(--oc-scale, 1)) calc(12px * var(--oc-scale, 1)) calc(8px * var(--oc-scale, 1)) calc(16px * var(--oc-scale, 1));
  border-bottom: 1px solid var(--oc-line);
}
/* One title style for every tray, phone and desktop (CODE_RULES §2.4). */
.oc-tray-title {
  min-width: 0;
  overflow-wrap: anywhere;
  font-size: var(--oc-title);
  font-weight: 600;
}
.oc-tray-body {
  flex: 1;
  min-height: 0;
  overflow: auto;
  overscroll-behavior: contain;
  padding: calc(12px * var(--oc-scale, 1)) calc(16px * var(--oc-scale, 1));
  padding-bottom: max(calc(16px * var(--oc-scale, 1)), env(safe-area-inset-bottom));
}
</style>
