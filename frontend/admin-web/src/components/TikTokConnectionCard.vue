<script setup lang="ts">
import { storeToRefs } from 'pinia'
import { computed, onMounted, ref } from 'vue'
import { NCheckbox, useMessage } from 'naive-ui'
import MarketplaceConnectionCard, { type StatusRow } from './MarketplaceConnectionCard.vue'
import { useShopeeConfig } from '../stores/shopeeConfig'
import { useTikTokConnection } from '../stores/tiktokConnection'
import { redirectParams, type RedirectParams } from '../lib/redirectAddress'
import { errorText } from '../lib/errors'
import { t } from '../i18n'

/**
 * Dev → Marketplaces, TikTok Shop / Tokopedia: the console's form of `scripts.tiktok_connect`,
 * in the layout every marketplace shares (`MarketplaceConnectionCard`). *Authorize on TikTok*
 * opens our link (one-time `state`); TikTok sends the browser to the app's Redirect URL. When
 * that is this page, its `code` and `state` arrive as [arrived]; otherwise the whole address is
 * pasted. Connect needs the unlock; the status never does and shows no token.
 */
const props = defineProps<{ arrived?: RedirectParams | null }>()

const config = useShopeeConfig()
// The template reads the unlock through refs (vue-tsc mistypes store members inside this card).
const { unlocked } = storeToRefs(config)
const tiktok = useTikTokConnection()
const message = useMessage()

const address = ref('')
const shopId = ref('')
const devShop = ref(false)
const linking = ref(false)
const connecting = ref(false)
const loadError = ref<string | null>(null)
const cardEl = ref<{ $el?: HTMLElement } | null>(null)

const pasted = computed(() => redirectParams(address.value))
// What Connect sends: a pasted address wins over what the page arrived with.
const params = computed(() => pasted.value ?? props.arrived ?? null)
const s = computed(() => tiktok.status)
const ending = computed(() => (s.value?.authorization_days_left ?? 99) < 14)

const tag = computed(() => {
  if (!s.value) return null
  return s.value.connected
    ? { text: t('devMarketplaces.connected'), type: ending.value ? ('warning' as const) : ('success' as const) }
    : { text: t('devMarketplaces.notConnected'), type: 'error' as const }
})
const rows = computed<StatusRow[]>(() => {
  const v = s.value
  if (!v?.connected) return []
  const days = (n: number | null | undefined) => t('devMarketplaces.daysLeft', { n: n ?? '—' })
  const where = [v.shop_id, v.shop_region].filter(Boolean).join(', ')
  return [
    { label: t('devMarketplaces.shop'), value: `${v.shop_name || '—'}${where ? ` (${where})` : ''}` },
    { label: t('devMarketplaces.authorization'), value: days(v.authorization_days_left), warn: ending.value, note: ending.value ? t('devTiktok.renewSoon') : undefined },
    { label: t('devMarketplaces.accessToken'), value: days(v.access_days_left), note: t('devTiktok.autoRenew') },
  ]
})
const warning = computed(() => {
  if (loadError.value) return loadError.value
  if (s.value && !s.value.configured) return t('devTiktok.notConfigured')
  if (s.value && !s.value.service_id_set) return t('devTiktok.noServiceId')
  return null
})

onMounted(async () => {
  // Back from TikTok with a code: show this card (it is last on a phone).
  if (props.arrived) cardEl.value?.$el?.scrollIntoView?.({ block: 'start' })
  try {
    await tiktok.load()
  } catch (e) {
    loadError.value = errorText(e)
  }
})

async function authorize() {
  linking.value = true
  try {
    // Same tab, like Shopee: a pop-up after an await is often blocked.
    window.location.assign(await tiktok.authLink())
  } catch (e) {
    if (!config.expired) message.error(errorText(e))
    linking.value = false
  }
}

async function connect() {
  const p = params.value
  if (!p) return
  connecting.value = true
  try {
    await tiktok.connect({ code: p.code, state: p.state, shop_id: shopId.value.trim() || null, dev_shop: devShop.value })
    address.value = ''
    message.success(t('devTiktok.connected', { shop: s.value?.shop_name || s.value?.shop_id || '' }))
  } catch (e) {
    if (!config.expired) message.error(errorText(e))
  } finally {
    connecting.value = false
  }
}
</script>

<template>
  <MarketplaceConnectionCard
    id="tiktok"
    ref="cardEl"
    v-model:address="address"
    v-model:shop-id="shopId"
    :title="t('devTiktok.title')"
    :tag="tag"
    :rows="rows"
    :warning="warning"
    :intro="t('devTiktok.intro')"
    :authorize-label="t('devTiktok.authorize')"
    :authorize-disabled="!s?.service_id_set"
    :linking="linking"
    :arrived-text="arrived && !pasted ? t('devTiktok.arrived') : null"
    :address-label="t('devTiktok.address')"
    address-hint="https://…?code=…&state=…"
    :address-invalid="!!address.trim() && !pasted"
    :shop-id-label="t('devMarketplaces.shopId')"
    :shop-id-hint="t('devTiktok.shopIdHint')"
    :unlocked="unlocked"
    :note="t('devTiktok.codeNote')"
    :can-connect="!!params"
    :connecting="connecting"
    @authorize="authorize"
    @connect="connect"
  >
    <template #fields>
      <NCheckbox v-model:checked="devShop" class="dev-shop">{{ t('devTiktok.devShop') }}</NCheckbox>
    </template>
  </MarketplaceConnectionCard>
</template>

<style scoped>
.dev-shop {
  margin-bottom: calc(12px * var(--oc-scale, 1));
}
</style>
