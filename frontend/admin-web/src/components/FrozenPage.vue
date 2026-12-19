<script setup lang="ts">
import { computed, ref } from 'vue'
import { useThemeVars } from 'naive-ui'
import { useFillHeight } from '../lib/useFillHeight'
import { useIsMobile } from '../lib/useIsMobile'

/**
 * A console page with a list (docs/UX.md §1.3, "frozen lists"): the header (title, toolbar,
 * filters, notes) and the footer (pagination, *Load more*) stay put and only the list scrolls.
 *
 * - **Desktop:** the page ends at the bottom of the window (`useFillHeight`, so a banner above it,
 *   such as the Shopee IP warning, is taken off) and the body scrolls inside. A table in the body
 *   gets `flex-height` and the class `frozen-grow`: it then keeps its own header row and
 *   pagination and scrolls only its rows. Several tables in one body: their header rows stick to
 *   the top of the body (`frozen-sticky-th`).
 * - **Phone:** the page scrolls as a whole; the header sticks under the app bar and the footer to
 *   the bottom of the screen.
 *
 * `nested`: the page is a tab inside a page that already fills the window (Stock & finder,
 * Orders); on the desktop it takes its parent's height instead of measuring the window.
 */
const props = defineProps<{ nested?: boolean }>()
const mobile = useIsMobile()
const fill = computed(() => !mobile.value)
const root = ref<HTMLElement | null>(null)
const measured = useFillHeight(
  root,
  computed(() => fill.value && !props.nested),
)
const theme = useThemeVars()
const style = computed(() => ({
  '--oc-page-bg': theme.value.bodyColor,
  ...(fill.value && !props.nested && measured.value ? { height: `${measured.value}px` } : {}),
}))
defineExpose({ fill })
</script>

<template>
  <div ref="root" :class="['frozen-page', fill ? 'fill' : 'sticky', { nested }]" :style="style" data-testid="frozen-page">
    <div v-if="$slots.header" class="frozen-head" data-testid="frozen-head"><slot name="header" /></div>
    <div class="frozen-body" data-testid="frozen-body"><slot /></div>
    <div v-if="$slots.footer" class="frozen-foot" data-testid="frozen-foot"><slot name="footer" /></div>
  </div>
</template>

<!-- Not scoped: these rules style what the views put in the slots (tables, tabs). -->
<style>
/* ---- desktop: fill the window, scroll inside ---- */
.frozen-page.fill {
  display: flex;
  flex-direction: column;
  overflow: hidden;
  min-height: 0;
}
.frozen-page.fill.nested {
  flex: 1;
  height: 100%;
}
.frozen-page.fill > .frozen-head,
.frozen-page.fill > .frozen-foot {
  flex: none;
}
.frozen-page.fill > .frozen-foot {
  padding-top: calc(8px * var(--oc-scale, 1));
}
.frozen-page.fill > .frozen-body {
  flex: 1;
  min-height: 0;
  overflow: auto;
  display: flex;
  flex-direction: column;
}
/* The body's own content keeps its height; only `frozen-grow` stretches (a flex-height table,
   or the spinner around one), so the table's rows scroll and its header row stays. */
.frozen-page.fill > .frozen-body > * {
  flex: none;
}
.frozen-page.fill > .frozen-body > .frozen-grow,
.frozen-page.fill .frozen-grow.n-data-table {
  flex: 1 1 0;
  min-height: 0;
}
.frozen-page.fill .frozen-grow > .n-spin-content {
  height: 100%;
  display: flex;
  flex-direction: column;
}
/* Several tables in one scrolling body (Tasks by worker): each header row sticks to the top of
   the body. The table's sideways scroller would otherwise be the sticky's scroll box. */
.frozen-page.fill .frozen-sticky-th .n-data-table-base-table-body,
.frozen-page.fill .frozen-sticky-th .n-scrollbar,
.frozen-page.fill .frozen-sticky-th .n-scrollbar-container {
  overflow: visible !important;
}
.frozen-page.fill .frozen-sticky-th .n-data-table-th {
  position: sticky;
  top: 0;
  z-index: 2;
}
/* Tabs in a filling page (Stock & finder, Orders): the tab bar stays, the pane fills the rest. */
.frozen-page.fill .frozen-tabs.n-tabs,
.frozen-page.fill .frozen-tabs .n-tabs {
  flex: 1 1 0;
  min-height: 0;
  display: flex;
  flex-direction: column;
}
/* The tab bar of a list page is slim (T19.5): 6 px around the tab text, and on the desktop below
   the bar. (On a phone the sticky head reaches up over the pane's top padding, so that stays.) */
.frozen-tabs.n-tabs,
.frozen-tabs .n-tabs {
  --n-tab-padding: calc(6px * var(--oc-scale, 1)) 0 !important;
}
.frozen-page.fill .frozen-tabs.n-tabs,
.frozen-page.fill .frozen-tabs .n-tabs {
  --n-pane-padding-top: calc(6px * var(--oc-scale, 1)) !important;
}
.frozen-page.fill .frozen-tabs .n-tabs-pane-wrapper {
  flex: 1;
  min-height: 0;
}
.frozen-page.fill .frozen-tabs .n-tab-pane {
  height: 100%;
  box-sizing: border-box;
  display: flex;
  flex-direction: column;
}

/* ---- phone: the page scrolls, header and footer stick ---- */
.frozen-page.sticky > .frozen-head {
  position: sticky;
  /* The shell pads the content by 12 px on a phone (AppShell), and sticky stops at the padding:
     reach over it so no row shows between the app bar and the header. */
  top: calc(-1 * var(--oc-pad-phone, 12px));
  z-index: 5;
  margin-top: calc(-1 * var(--oc-pad-phone, 12px));
  padding: var(--oc-pad-phone, 12px) 0 6px;
  background: var(--oc-page-bg);
}
.frozen-page.sticky > .frozen-foot {
  position: sticky;
  bottom: calc(-1 * var(--oc-pad-phone, 12px));
  z-index: 5;
  margin-bottom: calc(-1 * var(--oc-pad-phone, 12px));
  padding: 8px 0 var(--oc-pad-phone, 12px);
  background: var(--oc-page-bg);
}
/* A nested page in tabs: the animated tabs clip their panes with `overflow: hidden`, which
   would make the pane wrapper the sticky's scroller; `clip` clips the same without that. */
.n-tabs-pane-wrapper:has(.frozen-page.sticky) {
  overflow: clip;
}
</style>
