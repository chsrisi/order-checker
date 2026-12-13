<script setup lang="ts">
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import { NText, useThemeVars } from 'naive-ui'
import OverviewAlerts from './OverviewAlerts.vue'
import { overviewPages, type AppKey } from '../nav'
import { useAccount } from '../stores/account'
import type { Alert, Figure } from '../lib/overview'
import { t, type Key } from '../i18n'

/**
 * An app's overview (step 20, P-295): one frame for all four. **Needs you now** (each alert with
 * a button to where it is fixed; one quiet line when nothing does), **Numbers** (each a link),
 * anything app-specific (the default slot: Admin's device grid, WMS's parts to record), then
 * **Pages**: the group's pages with one line on what each is for. The `top` slot sits above it
 * all (Admin: the login requests to approve).
 */
const props = defineProps<{ app: AppKey; alerts?: Alert[]; figures?: Figure[]; note?: string }>()
const router = useRouter()
const account = useAccount()
const pages = computed(() => overviewPages(props.app, account.can))
const vars = useThemeVars()
const colors = computed(() => ({ '--ov-border': vars.value.borderColor, '--ov-primary': vars.value.primaryColor, '--ov-warn': vars.value.warningColor }))

function go(target: { to: string; before?: () => void }) {
  target.before?.()
  void router.push(target.to)
}
</script>

<template>
  <div class="overview" :style="colors" :data-test="`overview-${app}`">
    <slot name="top" />
    <NText v-if="note" depth="2" tag="p" class="note" data-test="overview-note">{{ note }}</NText>

    <OverviewAlerts v-if="alerts" :alerts="alerts" />

    <section v-if="figures?.length" class="block" data-test="overview-figures">
      <h3>{{ t('overview.numbers') }}</h3>
      <div class="figures">
        <button v-for="f in figures" :key="f.key" type="button" class="figure" :class="{ warn: f.warn }" :data-test="`figure-${f.key}`" @click="go(f)">
          <span class="value">{{ f.value }}</span>
          <span class="label">{{ f.label }}</span>
        </button>
      </div>
    </section>

    <slot />

    <section v-if="pages.length" class="block" data-test="overview-pages">
      <h3>{{ t('overview.pages') }}</h3>
      <ul class="pages">
        <li v-for="p in pages" :key="p.name">
          <RouterLink :to="p.path" class="page-link">{{ p.label }}</RouterLink>
          <NText depth="3">{{ t(`overview.page.${p.name}` as Key) }}</NText>
        </li>
      </ul>
    </section>
  </div>
</template>

<style scoped>
.overview {
  max-width: calc(1100px * var(--oc-scale, 1));
}
.note {
  margin-top: 0;
}
.block {
  margin-bottom: calc(20px * var(--oc-scale, 1));
}
.block h3 {
  margin: 0 0 calc(8px * var(--oc-scale, 1));
  font-size: var(--oc-title, 16px);
  font-weight: 500;
}
.figures {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(calc(150px * var(--oc-scale, 1)), 1fr));
  gap: calc(8px * var(--oc-scale, 1));
}
.figure {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: calc(2px * var(--oc-scale, 1));
  padding: calc(10px * var(--oc-scale, 1)) calc(12px * var(--oc-scale, 1));
  border: 1px solid var(--ov-border);
  border-radius: 6px;
  background: transparent;
  color: inherit;
  font: inherit;
  text-align: left;
  cursor: pointer;
}
.figure:hover {
  border-color: var(--ov-primary);
}
.figure .value {
  font-size: calc(22px * var(--oc-scale, 1));
  font-weight: 600;
  line-height: 1.2;
}
.figure.warn .value {
  color: var(--ov-warn);
}
.figure .label {
  font-size: var(--oc-font-small, 12px);
  opacity: 0.75;
}
.pages {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  gap: calc(6px * var(--oc-scale, 1));
}
.pages li {
  display: flex;
  flex-wrap: wrap;
  gap: 0 calc(10px * var(--oc-scale, 1));
}
.page-link {
  color: var(--ov-primary);
  text-decoration: none;
  font-weight: 500;
  min-width: calc(120px * var(--oc-scale, 1));
}
</style>
