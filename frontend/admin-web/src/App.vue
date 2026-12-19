<script setup lang="ts">
import { computed, watchEffect } from 'vue'
import { darkTheme, lightTheme, dateEnUS, dateIdID, enUS, idID, NConfigProvider, NGlobalStyle, NMessageProvider, NDialogProvider } from 'naive-ui'
import AppShell from './components/AppShell.vue'
import { useSession } from './stores/session'
import { useTheme } from './lib/theme'
import { useSize } from './lib/size'
import { cssTokens, naiveOverrides } from './lib/tokens'
import { useLanguage } from './i18n'

const { resolved } = useTheme()
const theme = computed(() => (resolved.value === 'dark' ? darkTheme : null))
// The page background and native controls (scrollbars, date inputs) follow the choice too.
watchEffect(() => {
  document.documentElement.dataset.theme = resolved.value
  document.documentElement.style.colorScheme = resolved.value
  // Naive's status colours as CSS variables, for our own borders and marks (CODE_RULES §2.4).
  const common = resolved.value === 'dark' ? darkTheme.common : lightTheme.common
  for (const [name, value] of Object.entries({ '--oc-primary': common.primaryColor, '--oc-warning': common.warningColor, '--oc-error': common.errorColor, '--oc-success': common.successColor }))
    document.documentElement.style.setProperty(name, value)
})
// Size (T19.4, P-293): Naive's sizes and our CSS variables at the chosen factor.
const { factor } = useSize()
const overrides = computed(() => naiveOverrides(factor.value))
watchEffect(() => {
  for (const [name, value] of Object.entries(cssTokens(factor.value))) document.documentElement.style.setProperty(name, value)
})
const session = useSession()
// Naive UI's own texts (date pickers, empty lists, pagination) and <html lang> follow the language.
const { lang } = useLanguage()
const locale = computed(() => (lang.value === 'id' ? idID : enUS))
const dateLocale = computed(() => (lang.value === 'id' ? dateIdID : dateEnUS))
watchEffect(() => {
  document.documentElement.lang = lang.value
})
</script>

<template>
  <NConfigProvider :theme="theme" :theme-overrides="overrides" :locale="locale" :date-locale="dateLocale" abstract>
    <NGlobalStyle />
    <NMessageProvider>
      <NDialogProvider>
        <AppShell v-if="session.status === 'loggedIn'"><RouterView /></AppShell>
        <RouterView v-else />
      </NDialogProvider>
    </NMessageProvider>
  </NConfigProvider>
</template>

<style>
/* The console's style tokens and shared classes (docs/CODE_RULES.md §2.4). Sizes come from
   lib/tokens.ts (set on <html> at the chosen size); these lines and fills are the same in both
   themes, the status colours (--oc-primary, --oc-warning, --oc-error, --oc-success) follow it. */
:root {
  --oc-line: rgba(128, 128, 128, 0.25); /* borders of cards, sections, inputs we draw */
  --oc-line-soft: rgba(128, 128, 128, 0.15); /* row dividers inside a list */
  --oc-line-strong: rgba(128, 128, 128, 0.4); /* dashed placeholders and group dividers */
  --oc-fill: rgba(128, 128, 128, 0.08); /* hover, unclaimed, neutral chips */
}
/* A heading inside a page (h3) and inside a card or tray (h4). */
.oc-h3 {
  font-size: var(--oc-title);
  font-weight: 500;
  margin: 0 0 calc(8px * var(--oc-scale, 1));
}
.oc-h4 {
  font-size: var(--oc-font-note);
  font-weight: 600;
  margin: 0 0 calc(6px * var(--oc-scale, 1));
}
/* A list's loading spinner and its empty state. */
.oc-loading {
  display: block;
  margin: calc(32px * var(--oc-scale, 1)) auto;
}
.oc-empty {
  margin: calc(24px * var(--oc-scale, 1)) 0;
}
html,
body,
#app {
  margin: 0;
  height: 100%;
}
/* One-line banners (T19.5): the Shopee IP banner and the Orders alerts take one text line,
   not Naive's 13 px padding around it. */
.n-alert.oc-strip {
  --n-padding: calc(5px * var(--oc-scale, 1)) calc(13px * var(--oc-scale, 1)) !important;
  --n-icon-margin: calc(5px * var(--oc-scale, 1)) calc(8px * var(--oc-scale, 1)) 0 calc(12px * var(--oc-scale, 1)) !important;
  --n-close-margin: calc(6px * var(--oc-scale, 1)) calc(12px * var(--oc-scale, 1)) 0 0 !important;
}
/* SNs, tracking numbers and scanned labels: monospace, broken anywhere only when a line overflows. */
.oc-mono {
  font-family: ui-monospace, monospace;
  overflow-wrap: anywhere;
}
</style>
