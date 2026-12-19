<script setup lang="ts">
import { computed } from 'vue'
import { NButton, NCard, NDropdown, NTag, NText } from 'naive-ui'
import type { Device } from '../stores/devices'
import { timeAgo } from '../lib/time'
import { actionLabel, actionsFor, deviceName, deviceStatusLabel, presence, scanInputLabel, switchState, updateTokenText, commandStates, type DeviceAction } from '../lib/devices'
import { t } from '../i18n'

/** One device with its status line, the waiting switch and its actions (T8.6, V2_UX §2.8). */
const props = defineProps<{ device: Device; now: Date; me?: string | null }>()
const emit = defineEmits<{ action: [DeviceAction] }>()

const name = computed(() => deviceName(props.device))
const statusType = computed(() =>
  props.device.status === 'active' ? 'success' : props.device.status === 'revoked' ? 'error' : 'warning',
)
const here = computed(() => presence(props.device))
const input = computed(() => scanInputLabel(props.device))
const actions = computed(() => actionsFor(props.device))
const sw = computed(() => switchState(props.device, props.now, props.me ?? null))
const swType = computed(() => (sw.value?.kind === 'collected' ? 'success' : sw.value?.kind === 'waiting' ? 'info' : 'warning'))
</script>

<template>
  <NCard size="small" :title="name">
    <template #header-extra>
      <NTag v-if="input" size="small" :bordered="false" data-test="scan-input" style="margin-right: calc(4px * var(--oc-scale, 1))">{{ input }}</NTag>
      <NTag :type="statusType" size="small">{{ deviceStatusLabel(device.status) }}</NTag>
      <NDropdown v-if="actions.menu.length" trigger="click" :options="actions.menu" @select="(key: DeviceAction) => emit('action', key)">
        <NButton size="small" quaternary :aria-label="t('device.actions')" style="margin-left: calc(4px * var(--oc-scale, 1))">⋯</NButton>
      </NDropdown>
    </template>
    <div class="rows">
      <NText :type="here.kind === 'online' ? 'success' : here.kind === 'reachable' ? 'info' : 'default'" :depth="here.kind === 'offline' ? 3 : undefined">
        {{ here.text }}
      </NText>
      <NText v-if="sw" :type="swType" data-test="switch-state">{{ sw.text }}</NText>
      <NText
        v-for="c in commandStates(device, now)"
        :key="c.text"
        :type="c.kind === 'done' ? 'success' : c.kind === 'waiting' ? 'info' : 'warning'"
        data-test="command-state"
      >
        {{ c.text }}
      </NText>
      <NText v-if="device.status === 'revoked'" depth="3">{{ t('device.revokedNote') }}</NText>
      <NText v-if="updateTokenText(device)" depth="3" data-test="update-token">{{ updateTokenText(device) }}</NText>
      <NText depth="3">
        {{ t('device.build', { code: device.app_version_code ?? '—' }) }} ·
        {{ t('device.seen', { ago: timeAgo(device.last_seen_at, now) }) }}
      </NText>
    </div>
    <template v-if="actions.primary || sw?.kind === 'expired'" #action>
      <NButton v-if="sw?.kind === 'expired' && !device.assignment" block secondary @click="emit('action', 'switch')">{{ t('common.tryAgain') }}</NButton>
      <NButton
        v-else-if="actions.primary"
        block
        :type="actions.primary === 'cancel' ? 'default' : 'primary'"
        :secondary="actions.primary !== 'cancel'"
        @click="emit('action', actions.primary)"
      >
        {{ actionLabel(actions.primary) }}
      </NButton>
    </template>
  </NCard>
</template>

<style scoped>
.rows {
  display: grid;
  gap: calc(4px * var(--oc-scale, 1));
}
</style>
