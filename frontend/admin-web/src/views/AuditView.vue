<script setup lang="ts">
import { computed, h } from 'vue'
import { NAlert, NButton, NCard, NDataTable, NTag, NText, type DataTableColumns } from 'naive-ui'
import FrozenPage from '../components/FrozenPage.vue'
import { useDevAccounts, type AuditEntry } from '../stores/devAccounts'
import { formatShort } from '../lib/time'
import { t } from '../i18n'
import { useIsMobile } from '../lib/useIsMobile'

/** Dev → Audit (T11.3, DQ13): maintenance actions, newest first. */
const store = useDevAccounts()
const mobile = useIsMobile()
void store.loadAudit()

const resultTag = (r: AuditEntry) =>
  h(NTag, { size: 'small', round: true, type: r.ok ? 'success' : 'error' }, { default: () => (r.ok ? t('dev.audit.ok') : (r.result ?? t('dev.audit.failed'))) })

const columns = computed<DataTableColumns<AuditEntry>>(() => [
  { title: t('dev.audit.col.at'), key: 'at', render: (r) => formatShort(r.at) },
  { title: t('dev.audit.col.actor'), key: 'actor' },
  { title: t('dev.audit.col.action'), key: 'action', render: (r) => h(NText, { code: true }, { default: () => r.action }) },
  { title: t('dev.audit.col.target'), key: 'target', render: (r) => r.target ?? '' },
  { title: t('dev.audit.col.result'), key: 'ok', render: resultTag },
])
</script>

<template>
  <FrozenPage>
    <template #header>
      <div class="title-row">
        <NText strong class="title">{{ t('nav.audit') }}</NText>
        <NButton size="small" @click="store.loadAudit()">{{ t('dev.audit.refresh') }}</NButton>
      </div>
      <NAlert v-if="store.auditError" type="error" style="margin-bottom: 12px">{{ store.auditError }}</NAlert>
    </template>
    <!-- Mobile: one card per entry (the table squeezed its columns to a letter wide). -->
    <div v-if="mobile" class="cards">
      <NCard v-for="r in store.audit" :key="r.id" size="small" embedded>
        <div class="card-head">
          <NText code class="wrap">{{ r.action }}</NText>
          <component :is="() => resultTag(r)" />
        </div>
        <NText tag="div" class="wrap" style="margin-top: 4px">{{ r.actor }}<template v-if="r.target"> → {{ r.target }}</template></NText>
        <NText depth="3" tag="div">{{ formatShort(r.at) }}</NText>
      </NCard>
    </div>
    <NDataTable v-else class="frozen-grow" flex-height :columns="columns" :data="store.audit" :bordered="false" :row-key="(r: AuditEntry) => r.id" data-testid="audit-table" />
    <template v-if="!store.auditEnd && store.audit.length" #footer>
      <NButton data-testid="audit-more" @click="store.loadAudit(true)">{{ t('changes.more') }}</NButton>
    </template>
  </FrozenPage>
</template>

<style scoped>
.title-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 8px;
}
.title {
  font-size: 18px;
}
.cards {
  display: grid;
  gap: 8px;
}
.card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.wrap {
  overflow-wrap: anywhere;
}
</style>
