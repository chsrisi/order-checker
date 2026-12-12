<script setup lang="ts">
import { computed, h, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import {
  NButton,
  NDrawer,
  NDrawerContent,
  NDropdown,
  NLayout,
  NLayoutContent,
  NLayoutHeader,
  NLayoutSider,
  NMenu,
  NTag,
  NText,
  useMessage,
  type MenuOption,
} from 'naive-ui'
import { errorText } from '../lib/errors'
import { saveMyLanguage } from '../lib/language'
import { useSession } from '../stores/session'
import { useLive } from '../stores/live'
import { useLoginRequests } from '../stores/loginRequests'
import { useShopeeIp } from '../stores/shopeeIp'
import { useAccount } from '../stores/account'
import ShopeeIpBanner from './ShopeeIpBanner.vue'
import { usePolling } from '../lib/usePolling'
import { dashboard, visibleGroups, type NavPage } from '../nav'
import { useIsMobile } from '../lib/useIsMobile'
import { themeModes, useTheme, type ThemeMode } from '../lib/theme'
import { languages, t, useLanguage, type Key, type Lang } from '../i18n'
import { CONSOLE_VERSION } from '../lib/version'

const session = useSession()
const live = useLive()
const requests = useLoginRequests()
usePolling(() => requests.load(), 15_000)
usePolling(() => requests.tick(), 1_000)
const account = useAccount()
const shopeeIp = useShopeeIp()
watch(
  () => account.can('shopee.ip'),
  (can) => {
    if (can) void shopeeIp.load()
  },
  { immediate: true },
)
const route = useRoute()
const router = useRouter()
const mobile = useIsMobile()
const drawer = ref(false)
const message = useMessage()

const item = (page: NavPage): MenuOption => ({
  key: page.name,
  label: () => h(RouterLink, { to: page.path }, { default: () => page.label }),
})
// Group labels are render functions too, so the menu follows a language change.
// Pages needing a permission the account lacks are left out (T11.2).
const menu = computed<MenuOption[]>(() => [
  item(dashboard),
  ...visibleGroups(account.can).map((g) => ({ type: 'group' as const, key: g.key, label: () => g.label, children: g.pages.map(item) })),
])
const active = computed(() => String(route.name ?? 'dashboard'))
const title = computed(() => t((route.meta.titleKey as Key | undefined) ?? 'shell.console'))
watch(() => route.fullPath, () => (drawer.value = false))

const liveTag = computed(() =>
  live.state === 'connected'
    ? { type: 'success' as const, text: t('shell.live') }
    : live.state === 'connecting'
      ? { type: 'warning' as const, text: t('shell.connecting') }
      : { type: 'error' as const, text: t('shell.offline') },
)
const theme = useTheme()
const language = useLanguage()
const accountMenu = computed(() => [
  { key: 'about', label: t('shell.serverInfo') },
  {
    key: 'theme',
    label: t('shell.theme'),
    children: themeModes.map((m) => ({ key: `theme:${m.key}`, label: `${theme.mode.value === m.key ? '✓ ' : ''}${t(m.labelKey)}` })),
  },
  {
    key: 'language',
    label: t('shell.language'),
    children: languages.map((l) => ({ key: `lang:${l.key}`, label: `${language.lang.value === l.key ? '✓ ' : ''}${l.label}` })),
  },
  { key: 'classic', label: t('shell.classic') },
  { key: 'logout', label: t('shell.logout') },
])
async function onAccount(key: string) {
  if (key.startsWith('theme:')) theme.setMode(key.slice('theme:'.length) as ThemeMode)
  else if (key.startsWith('lang:')) {
    // Saved to the account; on failure the language stays as it was (P-42).
    try {
      await saveMyLanguage(key.slice('lang:'.length) as Lang)
    } catch (e) {
      message.error(errorText(e))
    }
  }
  else if (key === 'about') await router.push({ name: 'about' })
  else if (key === 'classic') window.location.href = '/'
  else {
    await session.logout()
    await router.push({ name: 'login' })
  }
}
</script>

<template>
  <NLayout style="height: 100%">
    <NLayoutHeader bordered class="header">
      <div class="header-left">
        <NButton v-if="mobile" quaternary size="small" :aria-label="t('shell.menu')" @click="drawer = true">☰</NButton>
        <NText strong>{{ mobile ? title : t('shell.appTitle') }}</NText>
      </div>
      <div class="header-right">
        <NButton v-if="requests.open.length" size="small" type="warning" @click="router.push({ name: 'dashboard' })">
          {{ t('shell.loginRequests', { n: requests.open.length, count: requests.open.length }) }}
        </NButton>
        <NTag :type="liveTag.type" size="small" round>{{ liveTag.text }}</NTag>
        <NDropdown :options="accountMenu" trigger="click" @select="onAccount">
          <NButton size="small" quaternary>{{ session.username }} ▾</NButton>
        </NDropdown>
      </div>
    </NLayoutHeader>
    <NLayout has-sider class="body">
      <NLayoutSider v-if="!mobile" bordered :width="210" content-style="display: flex; flex-direction: column; min-height: 100%">
        <NMenu class="nav-menu" :options="menu" :value="active" />
        <NText depth="3" class="version" data-test="console-version">{{ t('shell.version', { version: CONSOLE_VERSION }) }}</NText>
      </NLayoutSider>
      <NLayoutContent :content-style="{ padding: mobile ? '12px' : '20px' }">
        <ShopeeIpBanner v-if="account.can('shopee.ip')" />
        <slot />
      </NLayoutContent>
    </NLayout>
    <NDrawer v-model:show="drawer" placement="left" :width="260">
      <NDrawerContent title="Order Checker" body-content-style="padding: 0; display: flex; flex-direction: column; min-height: 100%">
        <NMenu class="nav-menu" :options="menu" :value="active" />
        <NText depth="3" class="version" data-test="console-version">{{ t('shell.version', { version: CONSOLE_VERSION }) }}</NText>
      </NDrawerContent>
    </NDrawer>
  </NLayout>
</template>

<style scoped>
.header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 8px 12px;
  height: 48px;
  box-sizing: border-box;
}
.header-left,
.header-right {
  display: flex;
  align-items: center;
  gap: 8px;
}
.body {
  height: calc(100% - 48px);
}
/* The sidebar is a flex column so the version sits at the bottom. The menu must not shrink to
   the space above it: it clips its own items (overflow hidden) and the sidebar never scrolls
   (T19.1, spec §3.2). */
.nav-menu {
  flex-shrink: 0;
}
.version {
  margin-top: auto;
  padding: 12px 20px;
  font-size: 12px;
}
</style>
