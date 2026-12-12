<script setup lang="ts">
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import { NAlert, NButton, NEmpty, NGrid, NGridItem, NH2, NText } from 'naive-ui'
import { useTasks } from '../stores/tasks'
import LoginRequests from '../components/LoginRequests.vue'
import DeviceCard from '../components/DeviceCard.vue'
import SwitchWorkerDialog from '../components/SwitchWorkerDialog.vue'
import RenameDeviceDialog from '../components/RenameDeviceDialog.vue'
import DeviceSettingsDialog from '../components/DeviceSettingsDialog.vue'
import { useDevices } from '../stores/devices'
import { useWorkers } from '../stores/workers'
import { useSession } from '../stores/session'
import { usePolling } from '../lib/usePolling'
import { useNow } from '../lib/useNow'
import { useDeviceActions } from '../lib/useDeviceActions'
import { t, type Key } from '../i18n'

const devices = useDevices()
const workers = useWorkers()
const session = useSession()
const router = useRouter()
const now = useNow()
const { act, switching, renaming, configuring, submitSwitch, submitRename, submitConfig } = useDeviceActions()
usePolling(() => devices.load(), 30_000) // fallback; devices_update is the live path

// Blocked tasks wait for an admin (V2_UX §2.12, UX-T2); the count follows `tasks_update`.
const tasks = useTasks()
void tasks.load()

// Revoked scanners never come back (W7): they stay on the Devices page only.
const shown = computed(() => devices.list.filter((d) => d.status !== 'revoked'))
const online = computed(() => shown.value.filter((d) => d.online).length)
// Shortcuts only for now (V2_DELTA Q36); dashboard actions are a later iteration.
const shortcuts: Array<{ labelKey: Key; to: string }> = [
  { labelKey: 'nav.workers', to: '/workers' },
  { labelKey: 'nav.devices', to: '/devices' },
  { labelKey: 'nav.orders', to: '/orders' },
  { labelKey: 'nav.tasks', to: '/tasks' },
  { labelKey: 'nav.warehouse', to: '/warehouse' },
]
</script>

<template>
  <div class="page">
    <LoginRequests />
    <NAlert v-if="tasks.blockedCount" type="warning" :title="t('dashboard.blockedTitle', { n: tasks.blockedCount })" style="margin-bottom: calc(16px * var(--oc-scale, 1))">
      {{ t('dashboard.blockedText', { n: tasks.blockedCount, count: tasks.blockedCount }) }}
      <NButton size="small" style="margin-left: calc(8px * var(--oc-scale, 1))" @click="router.push('/tasks?status=blocked')">{{ t('common.open') }}</NButton>
    </NAlert>
    <NH2 style="margin: 0 0 calc(4px * var(--oc-scale, 1))">{{ t('nav.devices') }}</NH2>
    <NText depth="3">{{ t('dashboard.online', { online, total: shown.length }) }}</NText>
    <NAlert v-if="devices.error" type="error" style="margin-top: calc(12px * var(--oc-scale, 1))">{{ devices.error }}</NAlert>
    <NEmpty v-else-if="devices.loadedAt && shown.length === 0" :description="t('dashboard.noDevices')" style="margin: calc(24px * var(--oc-scale, 1)) 0" />
    <NGrid v-else cols="1 s:2 m:3 l:4" responsive="screen" :x-gap="12" :y-gap="12" style="margin-top: calc(12px * var(--oc-scale, 1))">
      <NGridItem v-for="device in shown" :key="device.id">
        <DeviceCard :device="device" :now="now" :me="session.username" @action="(key) => act(key, device)" />
      </NGridItem>
    </NGrid>
    <SwitchWorkerDialog :device="switching" :devices="devices.list" :workers="workers.list" :submit="submitSwitch" @close="switching = null" />
    <RenameDeviceDialog :device="renaming" :submit="submitRename" @close="renaming = null" />
    <DeviceSettingsDialog :device="configuring" :submit="submitConfig" @close="configuring = null" />

    <NH2 style="margin: calc(24px * var(--oc-scale, 1)) 0 calc(12px * var(--oc-scale, 1))">{{ t('dashboard.goTo') }}</NH2>
    <NGrid cols="2 m:4" responsive="screen" :x-gap="12" :y-gap="12">
      <NGridItem v-for="s in shortcuts" :key="s.to">
        <NButton block size="large" secondary @click="router.push(s.to)">{{ t(s.labelKey) }}</NButton>
      </NGridItem>
    </NGrid>
  </div>
</template>

<style scoped>
.page {
  max-width: calc(1100px * var(--oc-scale, 1));
}
</style>
