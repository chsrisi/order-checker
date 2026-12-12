<script setup lang="ts">
import { NAlert, NButton, NCollapseTransition, NTag, NText } from 'naive-ui'
import { useOrderAttention, platformName, type MarketplaceWarning } from '../../stores/orderAttention'
import { formatShort } from '../../lib/time'
import { t } from '../../i18n'

/**
 * Above the Orders page (T18.8): the connection warnings (devs only: the server sends none to
 * others), then one banner for every console account while an order can't go ahead as it is,
 * with the list behind "Show". Cards at every width, so the phone layout is the same list.
 */
const attention = useOrderAttention()
attention.start()

function warningText(w: MarketplaceWarning): string {
  return t(`attention.warning.${w.code}` as never, {
    days: w.days ?? '',
    count: w.days ?? 0,
    since: w.since ? formatShort(w.since) : '–',
  })
}
</script>

<template>
  <div class="attention" data-test="order-attention">
    <NAlert v-for="w in attention.warnings" :key="w.code" type="error" class="warning oc-strip" :data-test="`attention-warning-${w.code}`">
      {{ warningText(w) }}
    </NAlert>

    <!-- one line (T19.4): the title leads the summary instead of a row of its own -->
    <NAlert v-if="attention.any" type="warning" class="oc-strip" data-test="attention-banner">
      <div class="summary">
        <span>
          <strong>{{ t('attention.title') }}:</strong>
          {{ t('attention.summary', { count: attention.orderCount }) }}
          <template v-if="attention.issues.length"> · {{ t('attention.issueCount', { count: attention.issues.length }) }}</template>
          <template v-if="attention.unmapped.length"> · {{ t('attention.unmappedCount', { count: attention.unmapped.length }) }}</template>
        </span>
        <NButton size="tiny" secondary data-test="attention-toggle" @click="attention.open = !attention.open">
          {{ attention.open ? t('attention.hide') : t('attention.show') }}
        </NButton>
      </div>
    </NAlert>

    <NCollapseTransition :show="attention.open && attention.any">
      <section v-if="attention.issues.length" class="group">
        <h3>{{ t('attention.issues') }}</h3>
        <p class="hint">{{ t('attention.issuesHint') }}</p>
        <div class="cards">
          <article v-for="i in attention.issues" :key="`${i.source}:${i.order_sn}:${i.reason}`" class="card" data-test="attention-issue">
            <div class="head">
              <NText code class="sn">{{ i.order_sn }}</NText>
              <NTag size="small" :bordered="false">{{ platformName(i.platform, i.source) }}</NTag>
            </div>
            <div class="reason">{{ t(`attention.reason.${i.reason}` as never, { detail: i.detail ?? '–' }) }}</div>
            <div v-if="!i.stored" class="muted">{{ t('attention.notStored') }}</div>
            <div class="muted">{{ t('attention.since', { when: formatShort(i.first_seen) }) }}</div>
          </article>
        </div>
      </section>
      <section v-if="attention.unmapped.length" class="group">
        <h3>{{ t('attention.unmapped') }}</h3>
        <p class="hint">{{ t('attention.unmappedHint') }}</p>
        <div class="cards">
          <article v-for="(u, n) in attention.unmapped" :key="`${u.order_sn}:${n}`" class="card" data-test="attention-unmapped">
            <div class="head">
              <NText code class="sn">{{ u.order_sn }}</NText>
              <NTag size="small" :bordered="false">{{ platformName(u.platform) }}</NTag>
            </div>
            <div class="reason">{{ u.name || '–' }} × {{ u.quantity }}</div>
            <div class="muted">
              {{ t('attention.sku', { sku: u.sku || '–' }) }} · {{ t('attention.listing', { id: u.listing_id || '–' }) }}
            </div>
          </article>
        </div>
      </section>
    </NCollapseTransition>
  </div>
</template>

<style scoped>
.attention {
  display: flex;
  flex-direction: column;
  gap: calc(6px * var(--oc-scale, 1));
  margin-bottom: calc(8px * var(--oc-scale, 1));
}
.attention:empty {
  display: none;
}
.summary {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  flex-wrap: wrap;
}
.group h3 {
  margin: 8px 0 2px;
  font-size: calc(15px * var(--oc-scale, 1));
}
.hint {
  margin: 0 0 8px;
  opacity: 0.75;
  font-size: calc(13px * var(--oc-scale, 1));
}
.cards {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(260px, 1fr));
  gap: 8px;
}
.card {
  border: 1px solid var(--n-border-color, rgba(128, 128, 128, 0.3));
  border-radius: 6px;
  padding: 8px 10px;
  min-width: 0;
}
.head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  flex-wrap: wrap;
}
.sn {
  overflow-wrap: anywhere;
}
.reason {
  margin-top: 4px;
  overflow-wrap: anywhere;
}
.muted {
  font-size: calc(12px * var(--oc-scale, 1));
  opacity: 0.7;
  overflow-wrap: anywhere;
}
</style>
