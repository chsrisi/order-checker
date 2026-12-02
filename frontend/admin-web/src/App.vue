<script setup lang="ts">
import { computed, watchEffect } from 'vue'
import { darkTheme, dateEnUS, dateIdID, enUS, idID, NConfigProvider, NGlobalStyle, NMessageProvider, NDialogProvider } from 'naive-ui'
import AppShell from './components/AppShell.vue'
import { useSession } from './stores/session'
import { useTheme } from './lib/theme'
import { useLanguage } from './i18n'

const { resolved } = useTheme()
const theme = computed(() => (resolved.value === 'dark' ? darkTheme : null))
// The page background and native controls (scrollbars, date inputs) follow the choice too.
watchEffect(() => {
  document.documentElement.dataset.theme = resolved.value
  document.documentElement.style.colorScheme = resolved.value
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
  <NConfigProvider :theme="theme" :locale="locale" :date-locale="dateLocale" abstract>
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
</style>
