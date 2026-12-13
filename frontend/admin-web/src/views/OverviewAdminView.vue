<script setup lang="ts">
import { computed } from 'vue'
import { NEmpty, NGrid, NGridItem, NAlert, NText } from 'naive-ui'
import OverviewPage from '../components/OverviewPage.vue'
import LoginRequests from '../components/LoginRequests.vue'
import DeviceCard from '../components/DeviceCard.vue'
import SwitchWorkerDialog from '../components/SwitchWorkerDialog.vue'
import RenameDeviceDialog from '../components/RenameDeviceDialog.vue'
import DeviceSettingsDialog from '../components/DeviceSettingsDialog.vue'
import { useAdminSignals } from '../lib/overview'
import { useDevices } from '../stores/devices'
import { useWorkers } from '../stores/workers'
import { useSession } from '../stores/session'
import { usePolling } from '../lib/usePolling'
import { useNow } from '../lib/useNow'
import { useDeviceActions } from '../lib/useDeviceActions'
import { t } from '../i18n'

/**
 * Admin's overview (step 20, T20.2; the Administration group only, delta Q7): login requests to
 * approve, alerts and numbers, and the device grid that was on the Dashboard (with its actions).
 */
const { alerts, figures } = useAdminSignals()
const devices = useDevices()
const workers = useWorkers()
const session = useSession()
const now = useNow()
const { act, switching, renaming, configuring, submitSwitch, submitRename, submitConfig } = useDeviceActions()
usePolling(() => devices.load(), 30_000) // fallback; devices_update is the live path

// Revoked scanners never come back (W7): they stay on the Devices page only.
const shown = computed(() => devices.list.filter((d) => d.status !== 'revoked'))
const online = computed(() => shown.value.filter((d) => d.online).length)
</script>

<template>
  <OverviewPage app="admin" :alerts="alerts" :figures="figures">
    <template #top>
      <LoginRequests />
    </template>
    <section class="block" data-test="device-grid">
      <h3>{{ t('nav.devices') }}</h3>
      <NText depth="3">{{ t('dashboard.online', { online, total: shown.length }) }}</NText>
      <NAlert v-if="devices.error" type="error" style="margin-top: calc(12px * var(--oc-scale, 1))">{{ devices.error }}</NAlert>
      <NEmpty v-else-if="devices.loadedAt && shown.length === 0" :description="t('dashboard.noDevices')" style="margin: calc(24px * var(--oc-scale, 1)) 0" />
      <NGrid v-else cols="1 s:2 m:3 l:4" responsive="screen" :x-gap="12" :y-gap="12" style="margin-top: calc(12px * var(--oc-scale, 1))">
        <NGridItem v-for="device in shown" :key="device.id">
          <DeviceCard :device="device" :now="now" :me="session.username" @action="(key) => act(key, device)" />
        </NGridItem>
      </NGrid>
    </section>
    <SwitchWorkerDialog :device="switching" :devices="devices.list" :workers="workers.list" :submit="submitSwitch" @close="switching = null" />
    <RenameDeviceDialog :device="renaming" :submit="submitRename" @close="renaming = null" />
    <DeviceSettingsDialog :device="configuring" :submit="submitConfig" @close="configuring = null" />
  </OverviewPage>
</template>

<style scoped>
.block {
  margin-bottom: calc(20px * var(--oc-scale, 1));
}
.block h3 {
  margin: 0 0 calc(4px * var(--oc-scale, 1));
  font-size: var(--oc-title, 16px);
  font-weight: 500;
}
</style>
