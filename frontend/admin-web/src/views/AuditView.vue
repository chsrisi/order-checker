<script setup lang="ts">
import { computed, h } from 'vue'
import { NAlert, NButton, NCard, NDataTable, NTag, NText, type DataTableColumns } from 'naive-ui'
import { useDevAccounts, type AuditEntry } from '../stores/devAccounts'
import { formatShort } from '../lib/time'
import { t } from '../i18n'

/** Dev → Audit (T11.3, DQ13): maintenance actions, newest first. */
const store = useDevAccounts()
void store.loadAudit()

const columns = computed<DataTableColumns<AuditEntry>>(() => [
  { title: t('dev.audit.col.at'), key: 'at', render: (r) => formatShort(r.at) },
  { title: t('dev.audit.col.actor'), key: 'actor' },
  { title: t('dev.audit.col.action'), key: 'action', render: (r) => h(NText, { code: true }, { default: () => r.action }) },
  { title: t('dev.audit.col.target'), key: 'target', render: (r) => r.target ?? '' },
  {
    title: t('dev.audit.col.result'),
    key: 'ok',
    render: (r) =>
      h(NTag, { size: 'small', round: true, type: r.ok ? 'success' : 'error' }, { default: () => (r.ok ? t('dev.audit.ok') : (r.result ?? t('dev.audit.failed'))) }),
  },
])
</script>

<template>
  <NCard :title="t('nav.audit')">
    <template #header-extra>
      <NButton size="small" @click="store.loadAudit()">{{ t('dev.audit.refresh') }}</NButton>
    </template>
    <NAlert v-if="store.auditError" type="error" style="margin-bottom: 12px">{{ store.auditError }}</NAlert>
    <NDataTable :columns="columns" :data="store.audit" :bordered="false" :row-key="(r: AuditEntry) => r.id" />
    <NButton v-if="!store.auditEnd && store.audit.length" style="margin-top: 12px" @click="store.loadAudit(true)">{{ t('changes.more') }}</NButton>
  </NCard>
</template>
