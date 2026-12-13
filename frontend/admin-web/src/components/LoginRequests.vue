<script setup lang="ts">
import { ref } from 'vue'
import { NAlert, NButton, NCard, NGrid, NGridItem, NH2, NText, useMessage } from 'naive-ui'
import { useLoginRequests, type LoginRequest } from '../stores/loginRequests'
import { secondsLeft } from '../lib/loginRequests'
import { timeAgo } from '../lib/time'
import { t } from '../i18n'

const requests = useLoginRequests()
const message = useMessage()
const busy = ref<string | null>(null)

async function decide(r: LoginRequest, what: 'approve' | 'deny') {
  busy.value = r.id
  const problem = await requests.decide(r.id, what)
  busy.value = null
  if (problem) message.error(problem)
  else message.success(t(what === 'approve' ? 'loginRequest.approved' : 'loginRequest.denied', { username: r.username }))
}
</script>

<template>
  <NAlert v-if="requests.error" type="warning" style="margin-bottom: calc(16px * var(--oc-scale, 1))">
    {{ t('loginRequest.errorPrefix', { error: requests.error }) }}
  </NAlert>
  <section v-if="requests.open.length" style="margin-bottom: calc(24px * var(--oc-scale, 1))">
    <NH2 style="margin: 0 0 calc(4px * var(--oc-scale, 1))">{{ t('loginRequest.title') }}</NH2>
    <NText depth="3">{{ t('loginRequest.hint') }}</NText>
    <NGrid cols="1 m:2 l:3" responsive="screen" :x-gap="12" :y-gap="12" style="margin-top: calc(12px * var(--oc-scale, 1))">
      <NGridItem v-for="r in requests.open" :key="r.id">
        <NCard size="small" :title="r.username">
          <template #header-extra><span class="code">{{ r.match_code }}</span></template>
          <div>{{ r.device_name }} · {{ r.device_id.slice(0, 8) }}</div>
          <NText depth="3">
            {{ r.ip_address ?? t('loginRequest.unknownIp') }} · {{ timeAgo(r.created_at, requests.now) }} ·
            {{ t('loginRequest.secondsLeft', { n: secondsLeft(r.expires_at, requests.now) }) }}
          </NText>
          <div class="actions">
            <NButton type="primary" :disabled="busy !== null" @click="decide(r, 'approve')">{{ t('loginRequest.approve') }}</NButton>
            <NButton :disabled="busy !== null" @click="decide(r, 'deny')">{{ t('loginRequest.deny') }}</NButton>
          </div>
        </NCard>
      </NGridItem>
    </NGrid>
  </section>
</template>

<style scoped>
.code {
  font-size: calc(24px * var(--oc-scale, 1));
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}
.actions {
  display: flex;
  gap: calc(8px * var(--oc-scale, 1));
  margin-top: calc(12px * var(--oc-scale, 1));
}
</style>
