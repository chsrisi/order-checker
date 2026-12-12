<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from "vue";
import {
  NAlert,
  NButton,
  NCard,
  NForm,
  NFormItem,
  NInput,
  NInputNumber,
  NSpace,
  NTag,
  NText,
  useMessage,
} from "naive-ui";
import { useRoute, useRouter } from "vue-router";
import {
  secondsLeft,
  shopeeAuthLink,
  useShopeeConfig,
} from "../stores/shopeeConfig";
import TikTokConnectionCard from "../components/TikTokConnectionCard.vue";
import {
  redirectParams,
  redirectSource,
  type RedirectParams,
} from "../lib/redirectAddress";
import { t } from "../i18n";
import { errorText } from "../lib/errors";

/**
 * Dev → Marketplaces (was Dev → Shopee): the marketplace connections, dev only, under one unlock.
 * Shopee (T11.4, DEV_SCOPE_DELTA DQ5-DQ6): the Shopee tokens. They are shown,
 * changed or replaced from an authorization code only inside a short unlock window after
 * re-entering the password (A9). Edits survive an expired window: the password is asked again
 * in place, not in a dialog that drops them. A marketplace's authorization redirect that comes
 * back to this page fills the right form: TikTok's carries our `state`, Shopee's `shop_id`.
 * Either can also be pasted as the whole address. Nothing is sent before Exchange / Connect.
 * TikTok Shop / Tokopedia: `TikTokConnectionCard`.
 */
const config = useShopeeConfig();
const message = useMessage();
const route = useRoute();
const router = useRouter();

const arrivedQuery = new URLSearchParams(
  Object.entries(route.query).filter(
    (e): e is [string, string] => typeof e[1] === "string",
  ),
).toString();
const arrived: RedirectParams | null = redirectParams(
  arrivedQuery ? `?${arrivedQuery}` : "",
);
const tiktokArrived =
  arrived && redirectSource(arrived) === "tiktok" ? arrived : null;
const shopeeArrived =
  arrived && redirectSource(arrived) === "shopee" ? arrived : null;
const numericShop = (value: string | null | undefined) =>
  value && /^\d+$/.test(value) ? Number(value) : null;
const code = ref(shopeeArrived?.code ?? "");
const shopId = ref<number | null>(numericShop(shopeeArrived?.shopId));
// The code is single-use: keep it out of the address bar and history once read.
if (route.query.code) void router.replace({ query: {} });
// Shopee: the whole redirect address may be pasted instead; it fills the code and shop.
const shopeeAddress = ref("");
const shopeePasted = computed(() => redirectParams(shopeeAddress.value));
watch(shopeePasted, (p) => {
  if (!p) return;
  code.value = p.code;
  if (p.shopId) shopId.value = numericShop(p.shopId);
});
const exchanging = ref(false);
const linking = ref(false);

const password = ref("");
const unlocking = ref(false);
const unlockError = ref<string | null>(null);
const accessToken = ref("");
const refreshToken = ref("");
const saving = ref(false);
const now = ref(Date.now());

const timer = setInterval(() => {
  now.value = Date.now();
  if (config.unlocked && secondsLeft(config.expiresAt, now.value) === 0)
    config.expire();
}, 1000);
onBeforeUnmount(() => {
  clearInterval(timer);
  void config.lock();
});

// Fill the form from the server the first time values arrive; later edits are kept.
watch(
  () => config.values,
  (v, old) => {
    if (v && !old) {
      accessToken.value = v.access_token;
      refreshToken.value = v.refresh_token;
    }
  },
  { immediate: true },
);

const left = computed(() => secondsLeft(config.expiresAt, now.value));
const changed = computed(
  () =>
    !!config.values &&
    (accessToken.value.trim() !== config.values.access_token ||
      refreshToken.value.trim() !== config.values.refresh_token),
);
const canSave = computed(
  () =>
    changed.value && !!accessToken.value.trim() && !!refreshToken.value.trim(),
);

async function unlock() {
  if (!password.value) return;
  unlocking.value = true;
  unlockError.value = null;
  try {
    await config.unlock(password.value);
    password.value = "";
  } catch (e) {
    unlockError.value =
      e instanceof Error && e.message.startsWith("401")
        ? t("settings.wrongPassword")
        : errorText(e);
  } finally {
    unlocking.value = false;
  }
}

async function save() {
  saving.value = true;
  try {
    await config.save(accessToken.value.trim(), refreshToken.value.trim());
    message.success(t("settings.saved"));
  } catch (e) {
    if (!config.expired) message.error(errorText(e));
  } finally {
    saving.value = false;
  }
}

function revert() {
  if (!config.values) return;
  accessToken.value = config.values.access_token;
  refreshToken.value = config.values.refresh_token;
}

async function openAuthLink() {
  linking.value = true;
  try {
    const back = new URL(
      router.resolve({ name: "devMarketplaces" }).href,
      window.location.origin,
    ).toString();
    // Same tab: Shopee sends the owner back here with the code (a pop-up after an await is
    // often blocked).
    window.location.assign(await shopeeAuthLink(back));
  } catch (e) {
    message.error(errorText(e));
    linking.value = false;
  }
}

async function exchange() {
  exchanging.value = true;
  try {
    await config.exchange(code.value.trim(), shopId.value);
    code.value = "";
    shopeeAddress.value = "";
    message.success(t("devShopee.exchanged"));
  } catch (e) {
    if (!config.expired) message.error(errorText(e));
  } finally {
    exchanging.value = false;
  }
}

async function lockNow() {
  await config.lock();
  accessToken.value = refreshToken.value = "";
}
</script>

<template>
  <div class="page">
    <!-- One unlock for both connections, above them (Dev → Marketplaces). -->
    <NCard size="small" class="unlock-card" data-test="unlock-card">
      <div class="unlock-row">
        <NText strong>{{ t("devMarketplaces.unlockTitle") }}</NText>
        <NTag v-if="config.unlocked" type="warning" round size="small">{{
          t("settings.unlocked", { n: left })
        }}</NTag>
        <NTag v-else round size="small">{{ t("settings.locked") }}</NTag>
        <NButton v-if="config.unlocked" size="small" @click="lockNow">{{
          t("settings.lockNow")
        }}</NButton>
      </div>
      <!-- Locked, or the window ran out while editing: ask for the password in place. -->
      <NForm v-if="!config.unlocked" class="unlock" @submit.prevent="unlock">
        <NAlert
          v-if="config.expired && config.values"
          type="warning"
          style="margin-bottom: calc(12px * var(--oc-scale, 1))"
        >
          {{ t("settings.windowEnded") }}
        </NAlert>
        <NFormItem
          :label="t('settings.adminPassword')"
          :validation-status="unlockError ? 'error' : undefined"
          :feedback="unlockError ?? ''"
        >
          <NInput
            v-model:value="password"
            type="password"
            show-password-on="click"
            :input-props="{ autocomplete: 'current-password' }"
          />
        </NFormItem>
        <NButton
          type="primary"
          attr-type="submit"
          :loading="unlocking"
          :disabled="!password"
          >{{ t("settings.unlock") }}</NButton
        >
      </NForm>
    </NCard>

    <div class="columns">
      <div class="column">
        <NCard :title="t('devShopee.title')">
          <NText depth="3" tag="p" style="margin-top: 0">
            {{ t("settings.intro") }}
          </NText>

          <template v-if="config.values">
            <NForm :disabled="!config.unlocked" @submit.prevent="save">
              <NFormItem :label="t('settings.accessToken')">
                <NInput
                  v-model:value="accessToken"
                  type="password"
                  show-password-on="click"
                  :input-props="{ autocomplete: 'off', spellcheck: false }"
                />
              </NFormItem>
              <NFormItem :label="t('settings.refreshToken')">
                <NInput
                  v-model:value="refreshToken"
                  type="password"
                  show-password-on="click"
                  :input-props="{ autocomplete: 'off', spellcheck: false }"
                />
              </NFormItem>
              <NSpace justify="space-between" align="center">
                <NText
                  depth="3"
                  style="font-size: calc(13px * var(--oc-scale, 1))"
                  >{{ t("settings.saveNote") }}</NText
                >
                <NSpace>
                  <NButton :disabled="!changed" @click="revert">{{
                    t("settings.undo")
                  }}</NButton>
                  <NButton
                    type="primary"
                    attr-type="submit"
                    :loading="saving"
                    :disabled="!canSave || !config.unlocked"
                    >{{ t("settings.save") }}</NButton
                  >
                </NSpace>
              </NSpace>
            </NForm>
          </template>
        </NCard>

        <NCard :title="t('devShopee.codeTitle')">
          <NText depth="3" tag="p" style="margin-top: 0">{{
            t("devShopee.codeIntro")
          }}</NText>
          <NButton
            :loading="linking"
            style="margin-bottom: calc(12px * var(--oc-scale, 1))"
            @click="openAuthLink"
            >{{ t("devShopee.authorize") }}</NButton
          >
          <NForm :disabled="!config.unlocked" @submit.prevent="exchange">
            <NFormItem
              :label="t('devShopee.address')"
              :feedback="
                shopeeAddress.trim() && !shopeePasted
                  ? t('devTiktok.noCode')
                  : ''
              "
              :validation-status="
                shopeeAddress.trim() && !shopeePasted ? 'error' : undefined
              "
            >
              <NInput
                v-model:value="shopeeAddress"
                type="password"
                show-password-on="click"
                :placeholder="t('devShopee.addressHint')"
                :input-props="{ autocomplete: 'off', spellcheck: false }"
                data-test="shopee-address"
              />
            </NFormItem>
            <NFormItem :label="t('devShopee.code')">
              <NInput
                v-model:value="code"
                :input-props="{ autocomplete: 'off', spellcheck: false }"
              />
            </NFormItem>
            <NFormItem :label="t('devShopee.shopId')">
              <NInputNumber
                v-model:value="shopId"
                :min="1"
                :show-button="false"
                clearable
                :placeholder="t('devShopee.shopIdDefault')"
              />
            </NFormItem>
            <NSpace justify="space-between" align="center">
              <NText
                depth="3"
                style="font-size: calc(13px * var(--oc-scale, 1))"
                >{{
                  config.unlocked
                    ? t("devShopee.exchangeNote")
                    : t("devShopee.unlockFirst")
                }}</NText
              >
              <NButton
                type="primary"
                attr-type="submit"
                :loading="exchanging"
                :disabled="!code.trim() || !config.unlocked"
                >{{ t("devShopee.exchange") }}</NButton
              >
            </NSpace>
          </NForm>
        </NCard>
      </div>
      <div class="column">
        <TikTokConnectionCard :arrived="tiktokArrived" />
      </div>
    </div>
  </div>
</template>

<style scoped>
.page {
  max-width: calc(1400px * var(--oc-scale, 1));
}
.unlock-card {
  margin-bottom: calc(16px * var(--oc-scale, 1));
}
.unlock-row {
  display: flex;
  align-items: center;
  gap: calc(8px * var(--oc-scale, 1));
  flex-wrap: wrap;
  margin-bottom: calc(8px * var(--oc-scale, 1));
}
.unlock {
  max-width: calc(360px * var(--oc-scale, 1));
}
/* Shopee and TikTok side by side when there is room, stacked on a phone. */
.columns {
  display: grid;
  grid-template-columns: repeat(
    auto-fit,
    minmax(calc(460px * var(--oc-scale, 1)), 1fr)
  );
  gap: calc(16px * var(--oc-scale, 1));
  align-items: start;
}
.column {
  display: flex;
  flex-direction: column;
  gap: calc(16px * var(--oc-scale, 1));
  min-width: 0;
}
</style>
