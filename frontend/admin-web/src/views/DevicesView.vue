<script setup lang="ts">
import { computed, h, ref } from 'vue'
import { NAlert, NButton, NDataTable, NDropdown, NEmpty, NSpace, NTag, NText, type DataTableColumns } from 'naive-ui'
import { useDevices, type Device } from '../stores/devices'
import { useWorkers } from '../stores/workers'
import { useSession } from '../stores/session'
import { usePolling } from '../lib/usePolling'
import { useNow } from '../lib/useNow'
import { timeAgo } from '../lib/time'
import { actionLabel, actionsFor, deviceName, deviceStatusLabel, presence, scanInputLabel, switchState, updateTokenText, commandStates, type DeviceAction } from '../lib/devices'
import { useDeviceActions } from '../lib/useDeviceActions'
import FrozenPage from '../components/FrozenPage.vue'
import DeviceCard from '../components/DeviceCard.vue'
import SwitchWorkerDialog from '../components/SwitchWorkerDialog.vue'
import RenameDeviceDialog from '../components/RenameDeviceDialog.vue'
import DeviceSettingsDialog from '../components/DeviceSettingsDialog.vue'
import EnrollDeviceDialog from '../components/EnrollDeviceDialog.vue'
import { useIsMobile } from '../lib/useIsMobile'
import { t } from '../i18n'

const devices = useDevices()
const workers = useWorkers()
const session = useSession()
const mobile = useIsMobile()
const now = useNow()
const { act, switching, renaming, configuring, submitSwitch, submitRename, submitConfig } = useDeviceActions()
usePolling(() => devices.load(), 30_000) // fallback; devices_update is the live path

const showRevoked = ref(false)
const enrolling = ref(false)
const revokedCount = computed(() => devices.list.filter((d) => d.status === 'revoked').length)
const rows = computed(() => devices.list.filter((d) => showRevoked.value || d.status !== 'revoked'))

function statusCell(d: Device) {
  const here = presence(d)
  const sw = switchState(d, now.value, session.username)
  return h('div', { style: 'display:grid;gap:2px' }, [
    h(NText, { type: here.kind === 'online' ? 'success' : here.kind === 'reachable' ? 'info' : 'default', depth: here.kind === 'offline' ? 3 : undefined }, () => here.text),
    sw ? h(NText, { type: sw.kind === 'collected' ? 'success' : sw.kind === 'waiting' ? 'info' : 'warning' }, () => sw.text) : null,
    ...commandStates(d, now.value).map((c) =>
      h(NText, { type: c.kind === 'done' ? 'success' : c.kind === 'waiting' ? 'info' : 'warning', 'data-test': 'command-state' }, () => c.text),
    ),
  ])
}

function actionsCell(d: Device) {
  const a = actionsFor(d)
  const sw = switchState(d, now.value, session.username)
  const primary: DeviceAction | null = sw?.kind === 'expired' && !d.assignment ? 'switch' : a.primary
  return h(NSpace, { justify: 'end', size: 4, wrap: false }, () => [
    primary
      ? h(
          NButton,
          { size: 'small', type: primary === 'cancel' ? 'default' : 'primary', secondary: primary !== 'cancel', onClick: () => act(primary, d) },
          () => (sw?.kind === 'expired' && primary === 'switch' ? t('common.tryAgain') : actionLabel(primary)),
        )
      : h(NText, { depth: 3 }, () => (d.status === 'revoked' ? t('devices.revoked') : '')),
    a.menu.length
      ? h(NDropdown, { trigger: 'click', options: a.menu, onSelect: (key: DeviceAction) => act(key, d) }, () =>
          h(NButton, { size: 'small', quaternary: true, 'aria-label': t('device.actions') }, () => '⋯'),
        )
      : null,
  ])
}

const columns = computed<DataTableColumns<Device>>(() => [
  {
    title: t('devices.col.device'),
    key: 'name',
    render: (d) => {
      const input = scanInputLabel(d)
      return h('div', [
        h(NText, { strong: true }, () => deviceName(d)),
        input ? h(NTag, { size: 'small', bordered: false, style: 'margin-left:6px', 'data-test': 'scan-input' }, () => input) : null,
        h('br'),
        h(NText, { depth: 3, code: true }, () => d.id.slice(0, 8)),
      ])
    },
  },
  { title: t('devices.col.status'), key: 'presence', render: statusCell },
  {
    title: t('devices.col.trust'),
    key: 'status',
    render: (d) => {
      const token = updateTokenText(d)
      return h('div', [
        h(NTag, { size: 'small', type: d.status === 'active' ? 'success' : d.status === 'revoked' ? 'error' : 'warning' }, () => deviceStatusLabel(d.status)),
        token ? h('div', [h(NText, { depth: 3, 'data-test': 'update-token' }, () => token)]) : null,
      ])
    },
  },
  { title: t('devices.col.app'), key: 'app_version_code', render: (d) => (d.app_version_code != null ? t('device.build', { code: d.app_version_code }) : '—') },
  { title: t('devices.col.android'), key: 'android_version', render: (d) => d.android_version ?? '—' },
  { title: t('devices.col.seen'), key: 'last_seen_at', render: (d) => timeAgo(d.last_seen_at, now.value) },
  { title: '', key: 'actions', align: 'right', render: actionsCell },
])
</script>

<template>
  <FrozenPage style="max-width: calc(1100px * var(--oc-scale, 1))">
    <template #header>
      <NSpace justify="space-between" align="center">
        <NText depth="3">
          {{ t('devices.intro') }}
        </NText>
        <NButton type="primary" data-test="enroll" @click="enrolling = true">{{ t('device.enroll.button') }}</NButton>
      </NSpace>
      <NAlert v-if="devices.error" type="error" style="margin-top: calc(12px * var(--oc-scale, 1))">{{ devices.error }}</NAlert>
    </template>
    <NEmpty v-if="!devices.error && devices.loadedAt && rows.length === 0" :description="t('dashboard.noDevices')" style="margin: calc(24px * var(--oc-scale, 1)) 0" />
    <div v-else-if="!devices.error && mobile" style="display: grid; gap: calc(12px * var(--oc-scale, 1)); margin-top: calc(12px * var(--oc-scale, 1))">
      <DeviceCard v-for="d in rows" :key="d.id" :device="d" :now="now" :me="session.username" @action="(key) => act(key, d)" />
    </div>
    <NDataTable v-else-if="!devices.error" class="frozen-grow" flex-height :columns="columns" :data="rows" :bordered="false" :row-key="(d: Device) => d.id" style="margin-top: calc(12px * var(--oc-scale, 1))" data-testid="devices-table" />
    <template v-if="revokedCount" #footer>
      <NButton text @click="showRevoked = !showRevoked">
        {{ showRevoked ? t('devices.hideRevoked') : t('devices.showRevoked', { n: revokedCount }) }}
      </NButton>
    </template>

    <SwitchWorkerDialog :device="switching" :devices="devices.list" :workers="workers.list" :submit="submitSwitch" @close="switching = null" />
    <RenameDeviceDialog :device="renaming" :submit="submitRename" @close="renaming = null" />
    <DeviceSettingsDialog :device="configuring" :submit="submitConfig" @close="configuring = null" />
    <EnrollDeviceDialog :show="enrolling" @close="enrolling = false" />
  </FrozenPage>
</template>
