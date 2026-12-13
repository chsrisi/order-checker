<script setup lang="ts">
import { computed } from 'vue'
import { NText } from 'naive-ui'
import OverviewPage from '../components/OverviewPage.vue'
import { useWmsSignals, WMS_TOP } from '../lib/overview'
import { t } from '../i18n'

/** WMS's overview (step 20, T20.3): the parts that sell without a location first, then numbers. */
const { alerts, figures, unrecorded } = useWmsSignals()
const top = computed(() => (unrecorded.coverage?.unrecorded ?? []).slice(0, WMS_TOP))
</script>

<template>
  <OverviewPage app="wms" :alerts="alerts" :figures="figures">
    <section v-if="top.length" class="block" data-test="wms-top">
      <h3>{{ t('overview.wms.topTitle') }}</h3>
      <ul class="parts">
        <li v-for="p in top" :key="p.sku">
          <NText code>{{ p.sku }}</NText>
          <span class="name">{{ p.item_name ?? '' }}</span>
          <NText depth="3">{{ t('overview.wms.unlocated', { count: p.unlocated_qty }) }}</NText>
        </li>
      </ul>
    </section>
  </OverviewPage>
</template>

<style scoped>
.block {
  margin-bottom: calc(20px * var(--oc-scale, 1));
}
.block h3 {
  margin: 0 0 calc(8px * var(--oc-scale, 1));
  font-size: var(--oc-title, 16px);
  font-weight: 500;
}
.parts {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  gap: calc(4px * var(--oc-scale, 1));
}
.parts li {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 0 calc(8px * var(--oc-scale, 1));
}
.name {
  flex: 1;
  min-width: 0;
}
</style>
