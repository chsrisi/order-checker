<script setup lang="ts">
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import { NButton, NText, useThemeVars } from 'naive-ui'
import LoginRequests from '../components/LoginRequests.vue'
import OverviewAlerts from '../components/OverviewAlerts.vue'
import AppIcon from '../components/AppIcon.vue'
import { useAdminSignals, useOcSignals, useWmsSignals, type Figure } from '../lib/overview'
import { useNow } from '../lib/useNow'
import { appHome, appKeys, type AppKey } from '../nav'
import { useAccount } from '../stores/account'
import { APP_COLORS } from '../lib/appColors'
import { useTheme } from '../lib/theme'
import { t, type Key } from '../i18n'

/**
 * The Dashboard (step 20, T20.4, CONSOLE_ONBOARDING_SPEC §3.3): the cross-app view. Login
 * requests to approve, then what needs somebody now in every app (most urgent first), then one
 * card per app with its main numbers and *Open* to its overview. The device grid moved to Admin's
 * overview; the *Go to* shortcuts gave way to the cards.
 */
const router = useRouter()
const account = useAccount()
const now = useNow(30_000)
const oc = useOcSignals(now)
const wms = useWmsSignals()
const admin = useAdminSignals()

const alerts = computed(() => [...oc.alerts.value, ...wms.alerts.value, ...admin.alerts.value])
/** Each card's numbers: the first few of its overview's. */
const CARD_FIGURES: Record<Exclude<AppKey, 'crm'>, string[]> = { oc: ['ongoing', 'dueToday', 'late'], wms: ['coverage', 'toRecord'], admin: ['online', 'workers'] }
const figuresOf: Record<Exclude<AppKey, 'crm'>, () => Figure[]> = { oc: () => oc.figures.value, wms: () => wms.figures.value, admin: () => admin.figures.value }
const cards = computed(() =>
  appKeys
    .map((app) => ({
      app,
      home: appHome(app, account.can),
      figures: app === 'crm' ? [] : figuresOf[app]().filter((f) => CARD_FIGURES[app].includes(f.key)),
    }))
    .filter((c) => c.home),
)
const theme = useTheme()
const vars = useThemeVars()
const colors = computed(() => ({ '--ov-border': vars.value.borderColor, '--ov-warn': vars.value.warningColor }))
</script>

<template>
  <div class="page" :style="colors">
    <LoginRequests />
    <OverviewAlerts :alerts="alerts" />

    <div class="cards">
      <section v-for="c in cards" :key="c.app" class="card" :data-test="`app-card-${c.app}`">
        <header class="head">
          <AppIcon :app="c.app" class="icon" :style="{ color: APP_COLORS[theme.resolved.value][c.app] }" />
          <span class="name">{{ t(`app.${c.app}` as Key) }}</span>
        </header>
        <NText v-if="c.app === 'crm'" depth="3" class="parked">{{ t('overview.crm.parked') }}</NText>
        <dl v-else class="nums">
          <div v-for="f in c.figures" :key="f.key" class="num" :class="{ warn: f.warn }">
            <dt>{{ f.label }}</dt>
            <dd>{{ f.value }}</dd>
          </div>
        </dl>
        <NButton size="small" secondary class="open" :data-test="`app-card-open-${c.app}`" @click="router.push(c.home!.path)">{{ t('overview.open') }}</NButton>
      </section>
    </div>
  </div>
</template>

<style scoped>
.page {
  max-width: calc(1100px * var(--oc-scale, 1));
}
.cards {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(calc(230px * var(--oc-scale, 1)), 1fr));
  gap: calc(12px * var(--oc-scale, 1));
}
.card {
  display: flex;
  flex-direction: column;
  gap: calc(8px * var(--oc-scale, 1));
  padding: calc(12px * var(--oc-scale, 1));
  border: 1px solid var(--ov-border);
  border-radius: 6px;
}
.head {
  display: flex;
  align-items: center;
  gap: calc(8px * var(--oc-scale, 1));
}
.icon {
  width: calc(22px * var(--oc-scale, 1));
  height: calc(22px * var(--oc-scale, 1));
}
.name {
  font-family: 'Lora', Georgia, serif;
  font-weight: 600;
  font-size: calc(16px * var(--oc-scale, 1));
}
.nums {
  display: flex;
  flex-wrap: wrap;
  gap: calc(4px * var(--oc-scale, 1)) calc(16px * var(--oc-scale, 1));
  margin: 0;
}
.num dt {
  font-size: var(--oc-font-small, 12px);
  opacity: 0.75;
}
.num dd {
  margin: 0;
  font-size: calc(20px * var(--oc-scale, 1));
  font-weight: 600;
}
.num.warn dd {
  color: var(--ov-warn);
}
.parked {
  flex: 1;
}
.open {
  align-self: flex-start;
  margin-top: auto;
}
</style>
