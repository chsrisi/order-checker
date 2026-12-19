<script setup lang="ts">
import { computed, watchEffect } from 'vue'
import { darkTheme, dateEnUS, dateIdID, enUS, idID, NConfigProvider, NGlobalStyle, NMessageProvider, NDialogProvider } from 'naive-ui'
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
