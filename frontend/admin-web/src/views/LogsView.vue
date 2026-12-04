<script setup lang="ts">
import { computed, h, onBeforeUnmount, ref, watch } from 'vue'
import { NAlert, NButton, NCard, NCode, NDataTable, NInput, NSelect, NSpace, NSwitch, NTag, NText, type DataTableColumns } from 'naive-ui'
import { useDevLogs, type LogEntry } from '../stores/devLogs'
import { formatShort } from '../lib/time'
import { t } from '../i18n'

/**
 * Dev → Logs (T11.5): `backend.log` and its rotated copies, newest first, masked by the server
 * (P-54). Filters apply on Search; "Auto-refresh" reloads the newest page every 10 s (DQ11).
 */
const logs = useDevLogs()
void logs.load()

const levels = ['DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL'].map((v) => ({ label: v, value: v }))
const auto = ref(false)
let timer: ReturnType<typeof setInterval> | null = null
watch(auto, (on) => {
  if (timer) clearInterval(timer)
  timer = on ? setInterval(() => void logs.load(), 10_000) : null
})
onBeforeUnmount(() => timer && clearInterval(timer))

const tagType = (level?: string | null) =>
  level === 'ERROR' || level === 'CRITICAL' ? 'error' : level === 'WARNING' ? 'warning' : level === 'DEBUG' ? 'default' : 'info'

const columns = computed<DataTableColumns<LogEntry>>(() => [
  {
    type: 'expand',
    renderExpand: (row) => h(NCode, { code: JSON.stringify(row, null, 2), language: 'json', wordWrap: true }),
  },
  { title: t('devLogs.col.time'), key: 'timestamp', width: 130, render: (r) => (r.timestamp ? formatShort(r.timestamp) : '') },
  { title: t('devLogs.col.level'), key: 'level', width: 100, render: (r) => (r.level ? h(NTag, { size: 'small', type: tagType(r.level) }, { default: () => r.level }) : '') },
  { title: t('devLogs.col.logger'), key: 'logger', width: 220, ellipsis: { tooltip: true } },
  { title: t('devLogs.col.message'), key: 'message', ellipsis: { tooltip: true } },
])
</script>

<template>
  <NCard :title="t('nav.logs')">
    <NSpace style="margin-bottom: 12px" align="center" wrap>
      <NSelect v-model:value="logs.filters.level" :options="levels" clearable :placeholder="t('devLogs.level')" style="width: 140px" />
      <NInput v-model:value="logs.filters.logger" :placeholder="t('devLogs.logger')" style="width: 200px" clearable />
      <NInput v-model:value="logs.filters.q" :placeholder="t('devLogs.text')" style="width: 200px" clearable @keyup.enter="logs.load()" />
      <NInput v-model:value="logs.filters.requestId" :placeholder="t('devLogs.requestId')" style="width: 160px" clearable />
      <NButton type="primary" :loading="logs.loading" @click="logs.load()">{{ t('devLogs.search') }}</NButton>
      <NSpace align="center" :size="6">
        <NSwitch v-model:value="auto" size="small" />
        <NText depth="3">{{ t('devLogs.auto') }}</NText>
      </NSpace>
    </NSpace>
    <NText depth="3" tag="p" style="margin-top: 0">{{ t('devLogs.note') }}</NText>
    <NAlert v-if="logs.error" type="error" style="margin-bottom: 12px">{{ logs.error }}</NAlert>
    <NDataTable :columns="columns" :data="logs.entries" :bordered="false" size="small" :row-key="(r: LogEntry) => r.cursor" />
    <NButton v-if="logs.next" style="margin-top: 12px" :loading="logs.loading" @click="logs.load(true)">{{ t('devLogs.older') }}</NButton>
  </NCard>
</template>
