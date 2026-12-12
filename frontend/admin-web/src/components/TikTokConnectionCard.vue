<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { NButton, NCard, NCheckbox, NForm, NFormItem, NInput, NSpace, NTag, NText, useMessage } from 'naive-ui'
import { useShopeeConfig } from '../stores/shopeeConfig'
import { useTikTokConnection } from '../stores/tiktokConnection'
import { redirectParams, type RedirectParams } from '../lib/redirectAddress'
import { errorText } from '../lib/errors'
import { t } from '../i18n'

/**
 * Dev → Marketplaces, TikTok Shop / Tokopedia: the console's form of `scripts.tiktok_connect`.
 * *Authorize on TikTok* opens our link (one-time `state`); TikTok sends the browser to the app's
 * Redirect URL. When that is this page, its `code` and `state` arrive as [arrived]; otherwise the
 * whole address is pasted. Connect needs the unlock; the status never does and shows no token.
 */
const props = defineProps<{ arrived?: RedirectParams | null }>()

const config = useShopeeConfig()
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
  <NCard ref="cardEl" :title="t('devTiktok.title')" data-test="tiktok-card">
    <template #header-extra>
      <NTag v-if="s?.connected" :type="ending ? 'warning' : 'success'" round size="small">{{ t('devTiktok.connectedTag') }}</NTag>
      <NTag v-else-if="s" type="error" round size="small">{{ t('devTiktok.notConnected') }}</NTag>
    </template>

    <NText v-if="loadError" type="error" tag="p">{{ loadError }}</NText>
    <template v-else-if="s">
      <dl v-if="s.connected" class="status" data-test="tiktok-status">
        <dt>{{ t('devTiktok.shop') }}</dt>
        <dd>{{ s.shop_name || '—' }} <NText depth="3">({{ s.shop_id }}<template v-if="s.shop_region">, {{ s.shop_region }}</template>)</NText></dd>
        <dt>{{ t('devTiktok.authorization') }}</dt>
        <dd>
          <NText :type="ending ? 'warning' : undefined">{{ t('devTiktok.daysLeft', { n: s.authorization_days_left ?? '—' }) }}</NText>
          <NText v-if="ending" depth="3"> · {{ t('devTiktok.renewSoon') }}</NText>
        </dd>
        <dt>{{ t('devTiktok.accessToken') }}</dt>
        <dd>{{ t('devTiktok.daysLeft', { n: s.access_days_left ?? '—' }) }} <NText depth="3">· {{ t('devTiktok.autoRenew') }}</NText></dd>
      </dl>
      <NText v-if="!s.configured" type="warning" tag="p">{{ t('devTiktok.notConfigured') }}</NText>
      <NText v-else-if="!s.service_id_set" type="warning" tag="p">{{ t('devTiktok.noServiceId') }}</NText>
    </template>

    <NText depth="3" tag="p">{{ t('devTiktok.intro') }}</NText>
    <NButton :loading="linking" :disabled="!config.unlocked || !s?.service_id_set" class="authorize" data-test="tiktok-authorize" @click="authorize">
      {{ t('devTiktok.authorize') }}
    </NButton>

    <NForm :disabled="!config.unlocked" @submit.prevent="connect">
      <NText v-if="arrived && !pasted" type="success" tag="p" data-test="tiktok-arrived">{{ t('devTiktok.arrived') }}</NText>
      <NFormItem :label="t('devTiktok.address')" :feedback="address.trim() && !pasted ? t('devTiktok.noCode') : ''" :validation-status="address.trim() && !pasted ? 'error' : undefined">
        <NInput v-model:value="address" type="password" show-password-on="click" :placeholder="t('devTiktok.addressHint')" :input-props="{ autocomplete: 'off', spellcheck: false }" data-test="tiktok-address" />
      </NFormItem>
      <NFormItem :label="t('devTiktok.shopId')">
        <NInput v-model:value="shopId" :placeholder="t('devTiktok.shopIdHint')" :input-props="{ autocomplete: 'off', inputmode: 'numeric' }" />
      </NFormItem>
      <NCheckbox v-model:checked="devShop" class="dev-shop">{{ t('devTiktok.devShop') }}</NCheckbox>
      <NSpace justify="space-between" align="center">
        <NText depth="3" class="note">{{ config.unlocked ? t('devTiktok.codeNote') : t('devShopee.unlockFirst') }}</NText>
        <NButton type="primary" attr-type="submit" :loading="connecting" :disabled="!params || !config.unlocked" data-test="tiktok-connect">{{ t('devTiktok.connect') }}</NButton>
      </NSpace>
    </NForm>
  </NCard>
</template>

<style scoped>
.status {
  display: grid;
  grid-template-columns: max-content 1fr;
  gap: calc(4px * var(--oc-scale, 1)) calc(12px * var(--oc-scale, 1));
  margin: 0 0 calc(12px * var(--oc-scale, 1));
}
.status dt {
  opacity: 0.7;
}
.status dd {
  margin: 0;
}
.authorize {
  margin-bottom: calc(12px * var(--oc-scale, 1));
}
.dev-shop {
  margin-bottom: calc(12px * var(--oc-scale, 1));
}
.note {
  font-size: var(--oc-font-note, 13px);
}
</style>
