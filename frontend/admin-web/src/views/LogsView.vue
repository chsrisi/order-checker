<script setup lang="ts">
import { computed, h, onBeforeUnmount, ref, watch } from 'vue'
import { NAlert, NButton, NCard, NCode, NDataTable, NInput, NSelect, NSpace, NSwitch, NTag, NText, type DataTableColumns } from 'naive-ui'
import FrozenPage from '../components/FrozenPage.vue'
import { useDevLogs, type LogEntry } from '../stores/devLogs'
import { formatShort } from '../lib/time'
import { t } from '../i18n'
import { useIsMobile } from '../lib/useIsMobile'

/**
 * Dev → Logs (T11.5): `backend.log` and its rotated copies, newest first, masked by the server
 * (P-54). Filters apply on Search; "Auto-refresh" reloads the newest page every 10 s (DQ11).
 */
const logs = useDevLogs()
void logs.load()
const mobile = useIsMobile()
/** Mobile: the cards opened to their full JSON line (the table's expand column). */
const open = ref(new Set<string>())
function toggle(cursor: string) {
  const next = new Set(open.value)
  if (!next.delete(cursor)) next.add(cursor)
  open.value = next
}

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
  <FrozenPage>
    <template #header>
      <div class="filters" :class="{ stacked: mobile }">
        <NSelect v-model:value="logs.filters.level" :options="levels" clearable :placeholder="t('devLogs.level')" style="width: calc(140px * var(--oc-scale, 1))" />
        <NInput v-model:value="logs.filters.logger" :placeholder="t('devLogs.logger')" style="width: calc(200px * var(--oc-scale, 1))" clearable />
        <NInput v-model:value="logs.filters.q" :placeholder="t('devLogs.text')" style="width: calc(200px * var(--oc-scale, 1))" clearable @keyup.enter="logs.load()" />
        <NInput v-model:value="logs.filters.requestId" :placeholder="t('devLogs.requestId')" style="width: calc(160px * var(--oc-scale, 1))" clearable />
        <NButton type="primary" :loading="logs.loading" @click="logs.load()">{{ t('devLogs.search') }}</NButton>
        <NSpace align="center" :size="6">
          <NSwitch v-model:value="auto" size="small" />
          <NText depth="3">{{ t('devLogs.auto') }}</NText>
        </NSpace>
      </div>
      <NAlert v-if="logs.error" type="error" style="margin-bottom: calc(12px * var(--oc-scale, 1))">{{ logs.error }}</NAlert>
    </template>
    <NText depth="3" tag="p" style="margin-top: 0">{{ t('devLogs.note') }}</NText>
    <!-- Mobile: one card per line, the message wrapped; tap a card for the full line. -->
    <div v-if="mobile" class="cards">
      <NCard v-for="r in logs.entries" :key="r.cursor" size="small" embedded class="log" @click="toggle(r.cursor)">
        <div class="card-head">
          <NText depth="3">{{ r.timestamp ? formatShort(r.timestamp) : '' }}</NText>
          <NTag v-if="r.level" size="small" :type="tagType(r.level)">{{ r.level }}</NTag>
        </div>
        <NText v-if="r.logger" depth="3" tag="div" class="wrap logger">{{ r.logger }}</NText>
        <NText tag="div" class="wrap">{{ r.message }}</NText>
        <NCode v-if="open.has(r.cursor)" :code="JSON.stringify(r, null, 2)" language="json" word-wrap style="margin-top: calc(8px * var(--oc-scale, 1))" @click.stop />
      </NCard>
    </div>
    <NDataTable v-else class="frozen-grow" flex-height :columns="columns" :data="logs.entries" :bordered="false" size="small" :row-key="(r: LogEntry) => r.cursor" data-testid="logs-table" />
    <template v-if="logs.next" #footer>
      <NButton :loading="logs.loading" data-testid="logs-older" @click="logs.load(true)">{{ t('devLogs.older') }}</NButton>
    </template>
  </FrozenPage>
</template>

<style scoped>
.cards {
  display: grid;
  gap: calc(8px * var(--oc-scale, 1));
}
.card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: calc(8px * var(--oc-scale, 1));
}
.filters {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: calc(8px * var(--oc-scale, 1)) calc(12px * var(--oc-scale, 1));
  margin-bottom: calc(12px * var(--oc-scale, 1));
}
/* Phone: the filters full width, one per line. */
.filters.stacked > :not(.n-button):not(.n-space) {
  width: 100% !important;
}
.log {
  cursor: pointer;
}
.logger {
  font-size: calc(12px * var(--oc-scale, 1));
}
.wrap {
  overflow-wrap: anywhere;
}
</style>
