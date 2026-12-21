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
  useThemeVars,
  type MenuOption,
} from 'naive-ui'
import AppIcon from './AppIcon.vue'
import { APP_COLORS } from '../lib/appColors'
import { errorText } from '../lib/errors'
import { saveMyLanguage } from '../lib/language'
import { useSession } from '../stores/session'
import { useLive } from '../stores/live'
import { useLoginRequests } from '../stores/loginRequests'
import { useShopeeIp } from '../stores/shopeeIp'
import { useAccount } from '../stores/account'
import ShopeeIpBanner from './ShopeeIpBanner.vue'
import { usePolling } from '../lib/usePolling'
import { appHome, appKeys, appOf, dashboard, visibleGroups, type AppKey, type NavPage } from '../nav'
import { useIsMobile } from '../lib/useIsMobile'
import { themeModes, useTheme, type ThemeMode } from '../lib/theme'
import { sizeMenuOptions, useSize, type SizeMode } from '../lib/size'
import { tokenPx } from '../lib/tokens'
import { languages, t, useLanguage, type Key, type Lang } from '../i18n'
import { CONSOLE_VERSION } from '../lib/version'
import { openRouters, routersAvailable } from '../lib/routersHandoff'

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

// The app switcher (T19.7, docs/prototypes/title-bar): the page's app is lit with its name and
// a strip in its colour under the bar; the others shrink to grey tiles. The Dashboard (and Server)
// belong to every app: all lit, no strip. A tile leads to its app's first page.
const app = computed(() => appOf(String(route.name ?? 'dashboard')))
const lit = (k: AppKey) => app.value === 'all' || app.value === k
const home = (k: AppKey) => appHome(k, account.can)
const appName = (k: AppKey) => t(`app.${k}` as Key)
const appShort = (k: AppKey) => t(`app.short.${k}` as Key)
const theme = useTheme()
const themeVars = useThemeVars()
const appStyle = computed(() => {
  const c = APP_COLORS[theme.resolved.value]
  return {
    '--app-oc': c.oc,
    '--app-wms': c.wms,
    '--app-crm': c.crm,
    '--app-admin': c.admin,
    '--app-off': c.off,
    '--app-color': app.value === 'all' ? 'transparent' : c[app.value],
    '--app-text': themeVars.value.textColor1,
    '--app-text-3': themeVars.value.textColor3,
  }
})

const liveTag = computed(() =>
  live.state === 'connected'
    ? { type: 'success' as const, text: t('shell.live') }
    : live.state === 'connecting'
      ? { type: 'warning' as const, text: t('shell.connecting') }
      : { type: 'error' as const, text: t('shell.offline') },
)
const size = useSize()
const siderWidth = computed(() => tokenPx('sideWidth', size.factor.value))
const language = useLanguage()
// "Open routers" (T24.5): only when the server says this account may and routers is configured.
const routers = ref(false)
void routersAvailable().then((ok) => (routers.value = ok))
const accountMenu = computed(() => [
  ...(routers.value ? [{ key: 'routers', label: t('shell.openRouters') }] : []),
  { key: 'about', label: t('shell.serverInfo') },
  {
    key: 'theme',
    label: t('shell.theme'),
    children: themeModes.map((m) => ({ key: `theme:${m.key}`, label: `${theme.mode.value === m.key ? '✓ ' : ''}${t(m.labelKey)}` })),
  },
  {
    key: 'size',
    label: t('shell.size'),
    children: sizeMenuOptions(size.size.value),
  },
  {
    key: 'language',
    label: t('shell.language'),
    children: languages.map((l) => ({ key: `lang:${l.key}`, label: `${language.lang.value === l.key ? '✓ ' : ''}${l.label}` })),
  },
  { key: 'logout', label: t('shell.logout') },
])
async function onAccount(key: string) {
  if (key.startsWith('theme:')) theme.setMode(key.slice('theme:'.length) as ThemeMode)
  else if (key.startsWith('size:')) size.setSize(Number(key.slice('size:'.length)) as SizeMode)
  else if (key.startsWith('lang:')) {
    // Saved to the account; on failure the language stays as it was (P-42).
    try {
      await saveMyLanguage(key.slice('lang:'.length) as Lang)
    } catch (e) {
      message.error(errorText(e))
    }
  }
  else if (key === 'routers') {
    try {
      await openRouters()
    } catch (e) {
      message.error(errorText(e))
    }
  }
  else if (key === 'about') await router.push({ name: 'about' })
  else {
    await session.logout()
    await router.push({ name: 'login' })
  }
}
</script>

<template>
  <NLayout style="height: 100%">
    <NLayoutHeader bordered class="header" :data-app="app === 'all' ? undefined : app" :style="appStyle">
      <div class="header-left">
        <NButton v-if="mobile" quaternary size="small" :aria-label="t('shell.menu')" @click="drawer = true">☰</NButton>
        <!-- phone: "Orders ( [tile] OC )"; nothing in brackets on the Dashboard -->
        <span v-if="mobile" class="phone-title">
          <NText strong data-test="page-title">{{ title }}</NText>
          <span v-if="app !== 'all'" class="crumb" :class="app" data-test="app-crumb">
            <span class="paren">(</span><AppIcon :app="app" /><span>{{ appShort(app) }}</span><span class="paren">)</span>
          </span>
        </span>
        <!-- desktop: the app switcher; the page title is centred (pages have no title row, T19.4) -->
        <nav v-else class="brand" data-test="app-switcher" :aria-label="t('shell.apps')">
          <template v-for="(k, i) in appKeys" :key="k">
            <span v-if="i" class="slash" aria-hidden="true" />
            <RouterLink v-if="home(k)" :to="home(k)!.path" class="app" :class="[k, { on: lit(k) }]" :title="appName(k)" :data-test="`app-${k}`">
              <AppIcon :app="k" /><span class="label">{{ appName(k) }}</span>
            </RouterLink>
            <span v-else class="app" :class="[k, { on: lit(k) }]" :title="appName(k)" :data-test="`app-${k}`">
              <AppIcon :app="k" /><span class="label">{{ appName(k) }}</span>
            </span>
          </template>
        </nav>
      </div>
      <NText v-if="!mobile" strong class="bar-center" :class="{ crowded: app === 'all' }" data-test="page-title">{{ title }}</NText>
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
      <NLayoutSider v-if="!mobile" bordered :width="siderWidth" content-style="display: flex; flex-direction: column; min-height: 100%">
        <NMenu class="nav-menu" :options="menu" :value="active" />
        <NText depth="3" class="version" data-test="console-version">{{ t('shell.version', { version: CONSOLE_VERSION }) }}</NText>
      </NLayoutSider>
      <NLayoutContent :content-style="{ padding: mobile ? 'var(--oc-pad-phone)' : 'var(--oc-pad)' }">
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
  position: relative;
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 0 var(--oc-gap);
  height: var(--oc-bar-h);
  box-sizing: border-box;
  --strip: calc(3px * var(--oc-scale, 1));
  transition:
    border-color 0.15s,
    box-shadow 0.15s;
}
/* The strip in the app's colour: the border plus an inset shadow, so the bar keeps its height. */
.header[data-app] {
  border-bottom-color: var(--app-color) !important;
  box-shadow: inset 0 calc(1px - var(--strip)) 0 var(--app-color);
}
.bar-center {
  position: absolute;
  left: 50%;
  top: 50%;
  transform: translate(-50%, -50%);
  white-space: nowrap;
  pointer-events: none;
}
/* On the Dashboard every app shows its name; a narrow desktop has no room left in the middle. */
@media (max-width: 999px) {
  .bar-center.crowded {
    visibility: hidden;
  }
}

/* The app switcher. Lora only here and in the phone crumb (the app names). */
.brand {
  display: flex;
  align-items: center;
}
.app {
  display: flex;
  align-items: center;
  font-family: 'Lora', Georgia, serif;
  font-size: var(--oc-title);
  font-weight: 600;
  letter-spacing: 0.005em;
  color: var(--app-text-3);
  text-decoration: none;
  transition: color 0.15s;
}
.app .app-icon {
  width: calc(22px * var(--oc-scale, 1));
  height: calc(22px * var(--oc-scale, 1));
  flex: none;
  color: var(--app-off);
  transition: color 0.15s;
}
/* not lit: the name folds away to the tile */
.app .label {
  display: inline-block;
  max-width: 0;
  margin-left: 0;
  overflow: hidden;
  white-space: nowrap;
  opacity: 0;
  transition:
    max-width 0.22s ease,
    margin-left 0.22s ease,
    opacity 0.15s;
}
.app.on {
  color: var(--app-text);
}
.app.on .label {
  max-width: 12em;
  margin-left: calc(8px * var(--oc-scale, 1));
  opacity: 1;
}
.app.oc.on .app-icon,
.crumb.oc .app-icon {
  color: var(--app-oc);
}
.app.wms.on .app-icon,
.crumb.wms .app-icon {
  color: var(--app-wms);
}
.app.crm.on .app-icon,
.crumb.crm .app-icon {
  color: var(--app-crm);
}
.app.admin.on .app-icon,
.crumb.admin .app-icon {
  color: var(--app-admin);
}
a.app:hover .app-icon {
  filter: brightness(1.08);
}
.slash {
  width: 1.25px;
  height: calc(28px * var(--oc-scale, 1));
  margin: 0 calc(10px * var(--oc-scale, 1));
  background: var(--app-text-3);
  opacity: 0.45;
  border-radius: 1px;
  transform: rotate(20deg);
}

/* phone: the page, then its app in brackets */
.phone-title {
  display: inline-flex;
  align-items: center;
  gap: calc(8px * var(--oc-scale, 1));
  white-space: nowrap;
  min-width: 0;
}
.crumb {
  display: inline-flex;
  align-items: center;
  gap: calc(5px * var(--oc-scale, 1));
  font-family: 'Lora', Georgia, serif;
  font-weight: 600;
  color: var(--app-text-3);
}
.crumb .paren {
  font-weight: 400;
  opacity: 0.7;
}
.crumb .app-icon {
  width: calc(18px * var(--oc-scale, 1));
  height: calc(18px * var(--oc-scale, 1));
}
.header-left,
.header-right {
  display: flex;
  align-items: center;
  gap: calc(8px * var(--oc-scale, 1));
}
.body {
  height: calc(100% - var(--oc-bar-h));
}
/* The sidebar is a flex column so the version sits at the bottom. The menu must not shrink to
   the space above it: it clips its own items (overflow hidden) and the sidebar never scrolls
   (T19.1, spec §3.2). */
.nav-menu {
  flex-shrink: 0;
}
.version {
  margin-top: auto;
  padding: var(--oc-gap) var(--oc-pad);
  font-size: var(--oc-font-small);
}
</style>
