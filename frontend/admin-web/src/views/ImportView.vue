<script setup lang="ts">
import { computed, ref } from 'vue'
import {
  NAlert, NButton, NCard, NDataTable, NInput, NRadioButton, NRadioGroup, NSelect, NSpace, NTag, NText, NUpload,
  type DataTableColumns, type UploadFileInfo,
} from 'naive-ui'
import { IMPORT_TARGETS, canApply, useDevImport, type ImportMode, type ImportTarget } from '../stores/devImport'
import { t } from '../i18n'

/**
 * Warehouse → Import (T11.6; admins and devs, DQ19): upload a workbook = a dry run (nothing written); Apply then applies that
 * same upload. Target names stay as the server knows them: a seed outside development asks
 * for one typed back (DQ9).
 */
const store = useDevImport()
const files = ref<UploadFileInfo[]>([])
const target = ref<ImportTarget>('items')
const mode = ref<ImportMode>('update')
const confirm = ref('')

const targets = IMPORT_TARGETS.map((value) => ({ label: value, value }))
const file = computed(() => files.value[0]?.file ?? null)

function dryRun() {
  if (!file.value) return
  confirm.value = ''
  void store.upload(file.value, target.value, mode.value)
}

type Row = { table: string; read: number; skipped: number; inserted: number; updated: number; deleted: number }
const rows = computed<Row[]>(() =>
  Object.entries(store.report?.tables ?? {}).map(([table, c]) => ({ table, ...c })),
)
const columns = computed<DataTableColumns<Row>>(() => [
  { title: t('devImport.col.table'), key: 'table' },
  ...(['read', 'skipped', 'inserted', 'updated', 'deleted'] as const).map((key) => ({
    title: t(`devImport.col.${key}`),
    key,
    width: 100,
  })),
])

const issues = computed(() => [
  ...(store.report?.errors ?? []).map((i) => ({ ...i, kind: 'error' as const })),
  ...(store.report?.warnings ?? []).map((i) => ({ ...i, kind: 'warning' as const })),
])
const issueText = (code: string, count: number, part: string | null | undefined) =>
  t(`devImport.issue.${code}` as never, { count, part: part ?? '' })

const needsConfirm = computed(() => !!store.report?.confirm_required)
const applyReady = computed(
  () => canApply(store.report) && (!needsConfirm.value || confirm.value.trim() === store.report?.target),
)
</script>

<template>
  <NSpace vertical :size="16">
    <NCard :title="t('nav.import')">
      <NText depth="3" tag="p" style="margin-top: 0">{{ t('devImport.note') }}</NText>
      <NSpace vertical>
        <NUpload v-model:file-list="files" :default-upload="false" :max="1" accept=".xlsx">
          <NButton>{{ t('devImport.choose') }}</NButton>
        </NUpload>
        <NSpace align="center" wrap>
          <NSelect v-model:value="target" :options="targets" style="width: calc(200px * var(--oc-scale, 1))" />
          <NRadioGroup v-model:value="mode">
            <NRadioButton value="update">{{ t('devImport.mode.update') }}</NRadioButton>
            <NRadioButton value="seed">{{ t('devImport.mode.seed') }}</NRadioButton>
          </NRadioGroup>
          <NButton type="primary" :disabled="!file" :loading="store.busy" @click="dryRun">{{ t('devImport.dryRun') }}</NButton>
        </NSpace>
        <NText v-if="mode === 'seed'" type="warning">{{ t('devImport.seedNote') }}</NText>
      </NSpace>
    </NCard>

    <NAlert v-if="store.error" type="error">{{ store.error }}</NAlert>

    <NCard v-if="store.report" :title="t(store.report.applied ? 'devImport.applied' : 'devImport.dryRunResult', { target: store.report.target, mode: store.report.mode })">
      <NSpace vertical :size="12">
        <NText v-if="Object.keys(store.report.sheets).length" depth="3">
          {{ t('devImport.sheets') }}
          <span v-for="(sheet, part) in store.report.sheets" :key="part"> <code>{{ part }}</code> ← “{{ sheet }}”</span>
        </NText>
        <NDataTable v-if="rows.length" :columns="columns" :data="rows" :bordered="false" size="small" :scroll-x="600" />
        <NAlert v-for="(issue, n) in issues" :key="n" :type="issue.kind" :show-icon="false">
          {{ issueText(issue.code, issue.count, issue.part) }}
          <NSpace v-if="issue.values.length" :size="4" style="margin-top: calc(6px * var(--oc-scale, 1))">
            <NTag v-for="value in issue.values" :key="value" size="small">{{ value }}</NTag>
            <NText v-if="issue.count > issue.values.length" depth="3">{{ t('devImport.more', { count: issue.count - issue.values.length }) }}</NText>
          </NSpace>
        </NAlert>
        <NAlert v-if="store.report.errors.length" type="error">{{ t('devImport.blocked') }}</NAlert>
        <NSpace v-if="canApply(store.report)" align="center">
          <NInput v-if="needsConfirm" v-model:value="confirm" :placeholder="t('devImport.confirm', { target: store.report.target })" style="width: calc(260px * var(--oc-scale, 1))" />
          <NButton :type="store.report.mode === 'seed' ? 'error' : 'warning'" :disabled="!applyReady" :loading="store.busy" @click="store.apply(needsConfirm ? confirm.trim() : undefined)">
            {{ t('devImport.apply') }}
          </NButton>
        </NSpace>
      </NSpace>
    </NCard>
  </NSpace>
</template>
