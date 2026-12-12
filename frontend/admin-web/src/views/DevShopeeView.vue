<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { NAlert, NButton, NCard, NForm, NFormItem, NInput, NInputNumber, NSpace, NTag, NText, useMessage } from 'naive-ui'
import { useRoute, useRouter } from 'vue-router'
import { secondsLeft, shopeeAuthLink, useShopeeConfig } from '../stores/shopeeConfig'
import { t } from '../i18n'
import { errorText } from '../lib/errors'

/**
 * Dev → Shopee (T11.4, DEV_SCOPE_DELTA DQ5-DQ6): the Shopee tokens, dev only. They are shown,
 * changed or replaced from an authorization code only inside a short unlock window after
 * re-entering the password (A9). Edits survive an expired window: the password is asked again
 * in place, not in a dialog that drops them. Shopee's authorization redirect comes back to this
 * page with `?code=…&shop_id=…`, which fills the code field (it is still sent only on Exchange).
 */
const config = useShopeeConfig()
const message = useMessage()
const route = useRoute()
const router = useRouter()

const code = ref(typeof route.query.code === 'string' ? route.query.code : '')
const shopId = ref<number | null>(typeof route.query.shop_id === 'string' && /^\d+$/.test(route.query.shop_id) ? Number(route.query.shop_id) : null)
// The code is single-use: keep it out of the address bar and history once read.
if (route.query.code) void router.replace({ query: {} })
const exchanging = ref(false)
const linking = ref(false)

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

async function openAuthLink() {
  linking.value = true
  try {
    const back = new URL(router.resolve({ name: 'devShopee' }).href, window.location.origin).toString()
    // Same tab: Shopee sends the owner back here with the code (a pop-up after an await is
    // often blocked).
    window.location.assign(await shopeeAuthLink(back))
  } catch (e) {
    message.error(errorText(e))
    linking.value = false
  }
}

async function exchange() {
  exchanging.value = true
  try {
    await config.exchange(code.value.trim(), shopId.value)
    code.value = ''
    message.success(t('devShopee.exchanged'))
  } catch (e) {
    if (!config.expired) message.error(errorText(e))
  } finally {
    exchanging.value = false
  }
}

async function lockNow() {
  await config.lock()
  accessToken.value = refreshToken.value = ''
}

</script>

<template>
  <div class="page">
    <NCard :title="t('nav.devShopee')">
      <template #header-extra>
        <NTag v-if="config.unlocked" type="warning" round size="small">{{ t('settings.unlocked', { n: left }) }}</NTag>
        <NTag v-else round size="small">{{ t('settings.locked') }}</NTag>
      </template>

      <NText depth="3" tag="p" style="margin-top: 0">
        {{ t('settings.intro') }}
      </NText>

      <!-- Locked, or the window ran out while editing: ask for the password in place. -->
      <NForm v-if="!config.unlocked" class="unlock" @submit.prevent="unlock">
        <NAlert v-if="config.expired && config.values" type="warning" style="margin-bottom: calc(12px * var(--oc-scale, 1))">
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
            <NText depth="3" style="font-size: calc(13px * var(--oc-scale, 1))">{{ t('settings.saveNote') }}</NText>
            <NSpace>
              <NButton :disabled="!changed" @click="revert">{{ t('settings.undo') }}</NButton>
              <NButton v-if="config.unlocked" @click="lockNow">{{ t('settings.lockNow') }}</NButton>
              <NButton type="primary" attr-type="submit" :loading="saving" :disabled="!canSave || !config.unlocked">{{ t('settings.save') }}</NButton>
            </NSpace>
          </NSpace>
        </NForm>
      </template>
    </NCard>

    <NCard :title="t('devShopee.codeTitle')" style="margin-top: calc(16px * var(--oc-scale, 1))">
      <NText depth="3" tag="p" style="margin-top: 0">{{ t('devShopee.codeIntro') }}</NText>
      <NButton :loading="linking" style="margin-bottom: calc(12px * var(--oc-scale, 1))" @click="openAuthLink">{{ t('devShopee.authorize') }}</NButton>
      <NForm :disabled="!config.unlocked" @submit.prevent="exchange">
        <NFormItem :label="t('devShopee.code')">
          <NInput v-model:value="code" :input-props="{ autocomplete: 'off', spellcheck: false }" />
        </NFormItem>
        <NFormItem :label="t('devShopee.shopId')">
          <NInputNumber v-model:value="shopId" :min="1" :show-button="false" clearable :placeholder="t('devShopee.shopIdDefault')" />
        </NFormItem>
        <NSpace justify="space-between" align="center">
          <NText depth="3" style="font-size: calc(13px * var(--oc-scale, 1))">{{ config.unlocked ? t('devShopee.exchangeNote') : t('devShopee.unlockFirst') }}</NText>
          <NButton type="primary" attr-type="submit" :loading="exchanging" :disabled="!code.trim() || !config.unlocked">{{ t('devShopee.exchange') }}</NButton>
        </NSpace>
      </NForm>
    </NCard>
  </div>
</template>

<style scoped>
.page {
  max-width: calc(760px * var(--oc-scale, 1));
}
.unlock {
  max-width: calc(360px * var(--oc-scale, 1));
}
</style>
