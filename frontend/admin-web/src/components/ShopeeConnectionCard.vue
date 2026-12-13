<script setup lang="ts">
import { storeToRefs } from 'pinia'
import { computed, onMounted, ref, watch } from 'vue'
import { NButton, NCollapse, NCollapseItem, NForm, NFormItem, NInput, NSpace, NText, useMessage } from 'naive-ui'
import { useRouter } from 'vue-router'
import MarketplaceConnectionCard, { type StatusRow } from './MarketplaceConnectionCard.vue'
import { shopeeAuthLink, useShopeeConfig } from '../stores/shopeeConfig'
import { useShopeeConnection } from '../stores/shopeeConnection'
import { leftText } from '../lib/connectionTime'
import { redirectParams, type RedirectParams } from '../lib/redirectAddress'
import { errorText } from '../lib/errors'
import { t } from '../i18n'

/**
 * Dev → Marketplaces, Shopee (T11.4, DEV_SCOPE_DELTA DQ5-DQ6), in the layout every marketplace
 * shares (`MarketplaceConnectionCard`). *Authorize on Shopee* opens the signed link; Shopee sends
 * the browser back here with `code` and `shop_id` ([arrived]), or that address is pasted.
 * Connect exchanges the code for new tokens. The status (shop, authorization from GetShopInfo,
 * the tokens' time left) loads without the unlock and shows no token. Below, the tokens by hand, as before: shown, changed
 * or replaced only inside the unlock window (A9); edits survive an expired window.
 */
const props = defineProps<{ arrived?: RedirectParams | null }>()

const config = useShopeeConfig()
// The template reads the unlock through refs (vue-tsc mistypes store members inside this card).
const { unlocked, values, expired } = storeToRefs(config)
const message = useMessage()
const router = useRouter()

const address = ref('')
const shopId = ref(props.arrived?.shopId ?? '')
const linking = ref(false)
const connecting = ref(false)
const cardEl = ref<{ $el?: HTMLElement } | null>(null)
const shopee = useShopeeConnection()
const loadError = ref<string | null>(null)
const s = computed(() => shopee.status)
const ending = computed(() => (s.value?.authorization_days_left ?? 99) < 14)
// Shopee's refresh token lasts 30 days and every refresh renews it: short means the sync stalled.
const refreshShort = computed(() => (s.value?.refresh_days_left ?? 99) < 7)

const tag = computed(() => {
  const v = s.value
  if (!v) return null
  if (v.reauth_required) return { text: t('devShopee.reauthTag'), type: 'error' as const }
  return v.connected
    ? { text: t('devMarketplaces.connected'), type: ending.value || refreshShort.value ? ('warning' as const) : ('success' as const) }
    : { text: t('devMarketplaces.notConnected'), type: 'error' as const }
})
const rows = computed<StatusRow[]>(() => {
  const v = s.value
  if (!v?.connected) return []
  const where = [v.shop_id, v.shop_region].filter(Boolean).join(', ')
  return [
    { label: t('devMarketplaces.shop'), value: `${v.shop_name || '—'}${where ? ` (${where})` : ''}` },
    { label: t('devMarketplaces.authorization'), value: leftText(v.authorization_days_left), warn: ending.value, note: ending.value ? t('devMarketplaces.renewSoon') : undefined },
    { label: t('devMarketplaces.refreshToken'), value: leftText(v.refresh_days_left), warn: refreshShort.value, note: t('devShopee.refreshNote') },
    { label: t('devMarketplaces.accessToken'), value: leftText(v.access_days_left), note: t('devMarketplaces.autoRenew') },
  ]
})
const warning = computed(() => {
  if (loadError.value) return loadError.value
  if (s.value && !s.value.configured) return t('devShopee.notConfigured')
  if (s.value?.reauth_required) return t('devShopee.reauth')
  return null
})

async function loadStatus() {
  try {
    await shopee.load()
    loadError.value = null
  } catch (e) {
    loadError.value = errorText(e)
  }
}

const pasted = computed(() => redirectParams(address.value))
const params = computed(() => pasted.value ?? props.arrived ?? null)
// A pasted address brings its shop with it.
watch(pasted, (p) => {
  if (p?.shopId) shopId.value = p.shopId
})
const shopIdValid = computed(() => !shopId.value.trim() || /^\d+$/.test(shopId.value.trim()))

onMounted(() => {
  if (props.arrived) cardEl.value?.$el?.scrollIntoView?.({ block: 'start' })
  void loadStatus()
})

async function authorize() {
  linking.value = true
  try {
    const back = new URL(router.resolve({ name: 'devMarketplaces' }).href, window.location.origin).toString()
    // Same tab: Shopee sends the owner back here with the code (a pop-up after an await is
    // often blocked).
    window.location.assign(await shopeeAuthLink(back))
  } catch (e) {
    message.error(errorText(e))
    linking.value = false
  }
}

async function connect() {
  const p = params.value
  if (!p || !shopIdValid.value) return
  connecting.value = true
  try {
    const shop = shopId.value.trim()
    await config.exchange(p.code, shop ? Number(shop) : null)
    address.value = ''
    message.success(t('devShopee.exchanged'))
    void loadStatus()
  } catch (e) {
    if (!config.expired) message.error(errorText(e))
  } finally {
    connecting.value = false
  }
}

// The tokens by hand: filled from the server the first time values arrive; later edits are kept.
const accessToken = ref('')
const refreshToken = ref('')
const saving = ref(false)
watch(
  () => config.values,
  (v, old) => {
    if (v && !old) {
      accessToken.value = v.access_token
      refreshToken.value = v.refresh_token
    } else if (!v && !config.expired) {
      accessToken.value = refreshToken.value = ''
    }
  },
  { immediate: true },
)
const changed = computed(() => !!config.values && (accessToken.value.trim() !== config.values.access_token || refreshToken.value.trim() !== config.values.refresh_token))
const canSave = computed(() => changed.value && !!accessToken.value.trim() && !!refreshToken.value.trim())

async function save() {
  saving.value = true
  try {
    await config.save(accessToken.value.trim(), refreshToken.value.trim())
    message.success(t('settings.saved'))
    void loadStatus()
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
</script>

<template>
  <MarketplaceConnectionCard
    id="shopee"
    ref="cardEl"
    v-model:address="address"
    v-model:shop-id="shopId"
    :title="t('devShopee.title')"
    :tag="tag"
    :rows="rows"
    :warning="warning"
    :intro="t('devShopee.intro')"
    :authorize-label="t('devShopee.authorize')"
    :linking="linking"
    :arrived-text="arrived && !pasted ? t('devShopee.arrived') : null"
    :address-label="t('devShopee.address')"
    address-hint="https://…?code=…&shop_id=…"
    :address-invalid="!!address.trim() && !pasted"
    :shop-id-label="t('devMarketplaces.shopId')"
    :shop-id-hint="t('devShopee.shopIdDefault')"
    :unlocked="unlocked"
    :note="t('devShopee.codeNote')"
    :can-connect="!!params && shopIdValid"
    :connecting="connecting"
    @authorize="authorize"
    @connect="connect"
  >
    <template #extra>
      <NCollapse class="tokens" :default-expanded-names="expired && values ? ['tokens'] : []">
        <NCollapseItem :title="t('devShopee.tokensTitle')" name="tokens" data-test="shopee-tokens">
          <NText depth="3" tag="p" class="intro">{{ t('settings.intro') }}</NText>
          <NForm v-if="values" :disabled="!unlocked" @submit.prevent="save">
            <NFormItem :label="t('settings.accessToken')">
              <NInput v-model:value="accessToken" type="password" show-password-on="click" :input-props="{ autocomplete: 'off', spellcheck: false }" />
            </NFormItem>
            <NFormItem :label="t('settings.refreshToken')">
              <NInput v-model:value="refreshToken" type="password" show-password-on="click" :input-props="{ autocomplete: 'off', spellcheck: false }" />
            </NFormItem>
            <NSpace justify="space-between" align="center">
              <NText depth="3" class="note">{{ t('settings.saveNote') }}</NText>
              <NSpace>
                <NButton :disabled="!changed" @click="revert">{{ t('settings.undo') }}</NButton>
                <NButton type="primary" attr-type="submit" :loading="saving" :disabled="!canSave || !unlocked">{{ t('settings.save') }}</NButton>
              </NSpace>
            </NSpace>
          </NForm>
          <NText v-else depth="3" class="note">{{ t('devMarketplaces.unlockFirst') }}</NText>
        </NCollapseItem>
      </NCollapse>
    </template>
  </MarketplaceConnectionCard>
</template>

<style scoped>
.tokens {
  margin-top: calc(16px * var(--oc-scale, 1));
}
.intro {
  margin-top: 0;
}
.note {
  font-size: var(--oc-font-note, 13px);
}
</style>
