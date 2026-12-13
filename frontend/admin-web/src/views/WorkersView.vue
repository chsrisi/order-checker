<script setup lang="ts">
import WorkerDot from '../components/WorkerDot.vue'
import { computed, h, ref } from 'vue'
import {
  NAlert,
  NButton,
  NCard,
  NDataTable,
  NDropdown,
  NEmpty,
  NInput,
  NSpace,
  NTag,
  NText,
  useDialog,
  useMessage,
  type DataTableColumns,
} from 'naive-ui'
import FrozenPage from '../components/FrozenPage.vue'
import PasswordDialog from '../components/PasswordDialog.vue'
import { useWorkers, type Worker } from '../stores/workers'
import { useDevices } from '../stores/devices'
import { usePolling } from '../lib/usePolling'
import { useIsMobile } from '../lib/useIsMobile'
import { deviceName, devicesOf } from '../lib/workers'
import { languageName, languages, t, type Lang } from '../i18n'
import { errorText } from '../lib/errors'

const workers = useWorkers()
const devices = useDevices()
const mobile = useIsMobile()
const dialog = useDialog()
const message = useMessage()

void workers.load()
usePolling(() => devices.load(), 30_000)

const search = ref('')
const rows = computed(() => {
  const q = search.value.trim().toLowerCase()
  return [...workers.list]
    .filter((w) => !q || w.username.toLowerCase().includes(q))
    .sort((a, b) => a.username.localeCompare(b.username))
})

const creating = ref(false)
const resetting = ref<string | null>(null)

async function create(username: string, password: string) {
  await workers.create(username, password)
  message.success(t('worker.created', { username }))
}

async function reset(_: string, password: string) {
  const name = resetting.value!
  await workers.resetPassword(name, password)
  message.success(t('worker.passwordChanged', { name }))
}

function confirmLogout(name: string) {
  dialog.warning({
    title: t('worker.logout.title', { name }),
    content: t('worker.logout.content'),
    positiveText: t('worker.logout.confirm'),
    negativeText: t('common.cancel'),
    onPositiveClick: async () => {
      try {
        await workers.logoutEverywhere(name)
        message.success(t('worker.logout.done', { name }))
      } catch (e) {
        message.error(errorText(e))
      }
    },
  })
}

function confirmDelete(name: string) {
  dialog.error({
    title: t('worker.delete.title', { name }),
    content: () =>
      h('div', [
        h('p', { style: 'margin-top:0' }, t('worker.delete.intro')),
        h('ul', { style: 'padding-left:20px;margin:0' }, [
          h('li', t('worker.delete.picks')),
          h('li', t('worker.delete.scans')),
          h('li', t('worker.delete.orders')),
          h('li', t('worker.delete.sessions')),
        ]),
        h('p', { style: 'margin-bottom:0' }, t('worker.delete.instead')),
      ]),
    positiveText: t('worker.delete.confirm'),
    negativeText: t('common.cancel'),
    onPositiveClick: async () => {
      try {
        await workers.remove(name)
        message.success(t('worker.deleted', { name }))
      } catch (e) {
        message.error(errorText(e))
      }
    },
  })
}

const menu = computed(() => [
  { label: t('worker.menu.reset'), key: 'reset' },
  { label: t('worker.menu.logout'), key: 'logout' },
  { type: 'divider', key: 'd' },
  { label: t('worker.menu.delete'), key: 'delete' },
])

function onAction(key: string, name: string) {
  if (key === 'reset') resetting.value = name
  else if (key === 'logout') confirmLogout(name)
  else if (key === 'delete') confirmDelete(name)
}

// The worker's language (T10.9, LQ18): saved to their account, shown at their next login (LQ19).
async function changeLanguage(name: string, language: Lang) {
  try {
    await workers.setLanguage(name, language)
    message.success(t('worker.language.done', { name, language: languageName(language) }))
  } catch (e) {
    message.error(errorText(e))
  }
}

function languagePicker(w: Worker) {
  const options = languages.map((l) => ({ key: l.key, label: `${w.language === l.key ? '✓ ' : ''}${l.label}` }))
  return h(
    NDropdown,
    { trigger: 'click', options, onSelect: (key: Lang) => key !== w.language && changeLanguage(w.username, key) },
    () => h(NButton, { size: 'small', quaternary: true, 'aria-label': t('worker.col.language') }, () => `${languageName(w.language)} ▾`),
  )
}

function deviceTags(name: string) {
  const list = devicesOf(name, devices.list)
  if (!list.length) return h(NText, { depth: 3 }, () => t('worker.notSignedIn'))
  return h(NSpace, { size: 6 }, () =>
    list.map((d) =>
      h(NTag, { size: 'small', round: true, type: d.online ? 'success' : 'default' }, () => t(d.online ? 'worker.deviceOnline' : 'worker.deviceOffline', { device: deviceName(d) })),
    ),
  )
}

const columns = computed<DataTableColumns<Worker>>(() => [
  { title: t('worker.col.worker'), key: 'username', render: (w) => h(NText, { strong: true }, () => [h(WorkerDot, { name: w.username }), w.username]) },
  { title: t('worker.col.devices'), key: 'devices', render: (w) => deviceTags(w.username) },
  { title: t('worker.col.language'), key: 'language', render: (w) => languagePicker(w) },
  {
    title: '',
    key: 'actions',
    align: 'right',
    render: (w) =>
      h(NSpace, { justify: 'end', size: 8 }, () => [
        h(NButton, { size: 'small', onClick: () => (resetting.value = w.username) }, () => t('worker.resetPassword')),
        h(NButton, { size: 'small', onClick: () => confirmLogout(w.username) }, () => t('worker.logout.confirm')),
        h(NButton, { size: 'small', type: 'error', secondary: true, onClick: () => confirmDelete(w.username) }, () => t('worker.delete')),
      ]),
  },
])
</script>

<template>
  <FrozenPage class="page">
    <template #header>
      <div class="toolbar">
        <NInput v-model:value="search" :placeholder="t('device.switchDialog.search')" clearable style="max-width: calc(280px * var(--oc-scale, 1))" />
        <NButton type="primary" @click="creating = true">{{ t('worker.new') }}</NButton>
      </div>
      <NAlert v-if="workers.error" type="error" style="margin-top: calc(8px * var(--oc-scale, 1))">{{ workers.error }}</NAlert>
    </template>
    <NText depth="3" tag="p" style="margin: calc(8px * var(--oc-scale, 1)) 0 calc(12px * var(--oc-scale, 1))">
      {{ t('worker.intro') }} {{ t('worker.language.note') }}
    </NText>

    <NEmpty v-if="!workers.error && workers.loaded && rows.length === 0" :description="t(search ? 'device.switchDialog.noMatch' : 'device.switchDialog.noWorkers')" style="margin: calc(24px * var(--oc-scale, 1)) 0">
      <template v-if="!search" #extra><NButton @click="creating = true">{{ t('worker.createFirst') }}</NButton></template>
    </NEmpty>
    <div v-else-if="!workers.error && mobile" class="cards">
      <NCard v-for="w in rows" :key="w.username" size="small">
        <div class="card-head">
          <NText strong><WorkerDot :name="w.username" />{{ w.username }}</NText>
          <NDropdown trigger="click" :options="menu" @select="(key: string) => onAction(key, w.username)">
            <NButton size="small" quaternary :aria-label="t('common.actions')">⋯</NButton>
          </NDropdown>
        </div>
        <div style="margin-top: calc(8px * var(--oc-scale, 1))"><component :is="() => deviceTags(w.username)" /></div>
        <div class="card-language">
          <NText depth="3">{{ t('worker.col.language') }}</NText>
          <component :is="() => languagePicker(w)" />
        </div>
      </NCard>
    </div>
    <NDataTable v-else-if="!workers.error" class="frozen-grow" flex-height :columns="columns" :data="rows" :bordered="false" :row-key="(w: Worker) => w.username" data-testid="workers-table" />

    <PasswordDialog v-model:show="creating" :title="t('worker.new')" :confirm-label="t('worker.create')" ask-username :submit="create" />
    <PasswordDialog
      :show="resetting !== null"
      :title="t('worker.newPasswordFor', { name: resetting ?? '' })"
      :confirm-label="t('worker.changePassword')"
      :note="t('worker.resetNote')"
      :submit="reset"
      @update:show="(open: boolean) => !open && (resetting = null)"
    />
  </FrozenPage>
</template>

<style scoped>
.page {
  max-width: calc(1100px * var(--oc-scale, 1));
}
.toolbar {
  display: flex;
  gap: calc(12px * var(--oc-scale, 1));
  justify-content: space-between;
  flex-wrap: wrap;
}
.cards {
  display: grid;
  gap: calc(12px * var(--oc-scale, 1));
}
.card-language {
  display: flex;
  align-items: center;
  gap: calc(8px * var(--oc-scale, 1));
  margin-top: calc(4px * var(--oc-scale, 1));
}
.card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
</style>
