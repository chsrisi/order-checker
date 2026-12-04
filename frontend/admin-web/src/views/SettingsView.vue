<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { NAlert, NButton, NCard, NForm, NFormItem, NInput, NSpace, NTag, NText, useMessage } from 'naive-ui'
import { secondsLeft, useShopeeConfig } from '../stores/shopeeConfig'
import { useShopeeIp } from '../stores/shopeeIp'
import { useAccount } from '../stores/account'
import { formatShort } from '../lib/time'
import { t } from '../i18n'
import { errorText } from '../lib/errors'

/**
 * Settings (V2_UX §2.6): the Shopee connection. Tokens are shown and changed only inside a
 * short unlock window after re-entering the admin password (A9). Edits survive an expired
 * window: the password is asked again in place, not in a dialog that drops them.
 */
const config = useShopeeConfig()
const ip = useShopeeIp()
const account = useAccount()
void ip.load()
const message = useMessage()

const password = ref('')
const unlocking = ref(false)
const unlockError = ref<string | null>(null)
const accessToken = ref('')
const refreshToken = ref('')
const saving = ref(false)
const now = ref(Date.now())

const timer = setInterval(() => {
  now.value = Date.now()
  if (config.unlocked && secondsLeft(config.expiresAt, now.value) === 0) config.expire()
}, 1000)
onBeforeUnmount(() => {
  clearInterval(timer)
  void config.lock()
})

// Fill the form from the server the first time values arrive; later edits are kept.
watch(
  () => config.values,
  (v, old) => {
    if (v && !old) {
      accessToken.value = v.access_token
      refreshToken.value = v.refresh_token
    }
  },
  { immediate: true },
)

const left = computed(() => secondsLeft(config.expiresAt, now.value))
const changed = computed(
  () => !!config.values && (accessToken.value.trim() !== config.values.access_token || refreshToken.value.trim() !== config.values.refresh_token),
)
const canSave = computed(() => changed.value && !!accessToken.value.trim() && !!refreshToken.value.trim())

async function unlock() {
  if (!password.value) return
  unlocking.value = true
  unlockError.value = null
  try {
    await config.unlock(password.value)
    password.value = ''
  } catch (e) {
    unlockError.value = e instanceof Error && e.message.startsWith('401') ? t('settings.wrongPassword') : errorText(e)
  } finally {
    unlocking.value = false
  }
}

async function save() {
  saving.value = true
  try {
    await config.save(accessToken.value.trim(), refreshToken.value.trim())
    message.success(t('settings.saved'))
  } catch (e) {
    if (!config.expired) message.error(errorText(e))
  } finally {
    saving.value = false
  }
}

function revert() {
  if (!config.values) return
  accessToken.value = config.values.access_token
  refreshToken.value = config.values.refresh_token
}

async function lockNow() {
  await config.lock()
  accessToken.value = refreshToken.value = ''
}

async function copyIp() {
  try {
    await navigator.clipboard.writeText(ip.status?.ip ?? '')
    message.success(t('settings.ipCopied'))
  } catch {
    message.error(t('settings.copyFailed'))
  }
}
</script>

<template>
  <div class="page">
    <NCard :title="t('settings.title')">
      <template v-if="account.can('shopee.credentials')" #header-extra>
        <NTag v-if="config.unlocked" type="warning" round size="small">{{ t('settings.unlocked', { n: left }) }}</NTag>
        <NTag v-else round size="small">{{ t('settings.locked') }}</NTag>
      </template>

      <!-- Not a credential: shown without the unlock (DEV_SCOPE_DELTA DQ15). -->
      <div class="ip" data-test="shopee-ip">
        <NText depth="3">{{ t('settings.ipLabel') }}</NText>
        <NText strong code>{{ ip.status?.ip ?? t('settings.ipUnknown') }}</NText>
        <NButton size="tiny" quaternary :disabled="!ip.status?.ip" @click="copyIp">{{ t('settings.copy') }}</NButton>
        <NTag v-if="ip.refused" type="warning" size="small" round>
          {{ t('settings.ipRefused', { since: formatShort(ip.status?.undeclared_since) }) }}
        </NTag>
        <NTag v-else-if="ip.status?.ip" type="success" size="small" round>{{ t('settings.ipAccepted') }}</NTag>
        <NText depth="3" style="font-size: 12px">
          {{ t('settings.ipNote') }}
        </NText>
      </div>

      <!-- The tokens: only with shopee.credentials (admins today, devs only from T11.4). -->
      <template v-if="account.can('shopee.credentials')">
        <NText depth="3" tag="p" style="margin-top: 0">
          {{ t('settings.intro') }}
        </NText>

        <!-- Locked, or the window ran out while editing: ask for the password in place. -->
        <NForm v-if="!config.unlocked" class="unlock" @submit.prevent="unlock">
          <NAlert v-if="config.expired && config.values" type="warning" style="margin-bottom: 12px">
            {{ t('settings.windowEnded') }}
          </NAlert>
          <NFormItem :label="t('settings.adminPassword')" :validation-status="unlockError ? 'error' : undefined" :feedback="unlockError ?? ''">
            <NInput v-model:value="password" type="password" show-password-on="click" :input-props="{ autocomplete: 'current-password' }" />
          </NFormItem>
          <NButton type="primary" attr-type="submit" :loading="unlocking" :disabled="!password">{{ t('settings.unlock') }}</NButton>
        </NForm>

        <template v-if="config.values">
          <NForm :disabled="!config.unlocked" @submit.prevent="save">
            <NFormItem :label="t('settings.accessToken')">
              <NInput v-model:value="accessToken" type="password" show-password-on="click" :input-props="{ autocomplete: 'off', spellcheck: false }" />
            </NFormItem>
            <NFormItem :label="t('settings.refreshToken')">
              <NInput v-model:value="refreshToken" type="password" show-password-on="click" :input-props="{ autocomplete: 'off', spellcheck: false }" />
            </NFormItem>
            <NSpace justify="space-between" align="center">
              <NText depth="3" style="font-size: 13px">{{ t('settings.saveNote') }}</NText>
              <NSpace>
                <NButton :disabled="!changed" @click="revert">{{ t('settings.undo') }}</NButton>
                <NButton v-if="config.unlocked" @click="lockNow">{{ t('settings.lockNow') }}</NButton>
                <NButton type="primary" attr-type="submit" :loading="saving" :disabled="!canSave || !config.unlocked">{{ t('settings.save') }}</NButton>
              </NSpace>
            </NSpace>
          </NForm>
        </template>
      </template>
    </NCard>
  </div>
</template>

<style scoped>
.page {
  max-width: 760px;
}
.unlock {
  max-width: 360px;
}
.ip {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 10px;
  align-items: center;
  margin: 4px 0 16px;
}
</style>
