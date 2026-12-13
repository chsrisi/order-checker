<script setup lang="ts">
import { computed, onBeforeUnmount, ref } from "vue";
import { NAlert, NButton, NCard, NForm, NFormItem, NInput, NTag, NText } from "naive-ui";
import { useRoute, useRouter } from "vue-router";
import { secondsLeft, useShopeeConfig } from "../stores/shopeeConfig";
import ShopeeConnectionCard from "../components/ShopeeConnectionCard.vue";
import TikTokConnectionCard from "../components/TikTokConnectionCard.vue";
import { redirectParams, redirectSource, type RedirectParams } from "../lib/redirectAddress";
import { t } from "../i18n";
import { errorText } from "../lib/errors";

/**
 * Dev → Marketplaces (was Dev → Shopee): the marketplace connections, dev only, under one unlock
 * (re-entering the password, A9). Every marketplace is one card in the same layout
 * (`MarketplaceConnectionCard`): Shopee, TikTok Shop / Tokopedia. A marketplace's authorization
 * redirect that comes back to this page fills the right card: TikTok's carries our `state`,
 * Shopee's `shop_id`. Either can also be pasted as the whole address. Nothing is sent before
 * Connect.
 */
const config = useShopeeConfig();
const route = useRoute();
const router = useRouter();

const arrivedQuery = new URLSearchParams(
  Object.entries(route.query).filter((e): e is [string, string] => typeof e[1] === "string"),
).toString();
const arrived: RedirectParams | null = redirectParams(arrivedQuery ? `?${arrivedQuery}` : "");
const tiktokArrived = arrived && redirectSource(arrived) === "tiktok" ? arrived : null;
const shopeeArrived = arrived && redirectSource(arrived) === "shopee" ? arrived : null;
// The code is single-use: keep it out of the address bar and history once read.
if (route.query.code) void router.replace({ query: {} });

const password = ref("");
const unlocking = ref(false);
const unlockError = ref<string | null>(null);
const now = ref(Date.now());

const timer = setInterval(() => {
  now.value = Date.now();
  if (config.unlocked && secondsLeft(config.expiresAt, now.value) === 0) config.expire();
}, 1000);
onBeforeUnmount(() => {
  clearInterval(timer);
  void config.lock();
});

const left = computed(() => secondsLeft(config.expiresAt, now.value));

async function unlock() {
  if (!password.value) return;
  unlocking.value = true;
  unlockError.value = null;
  try {
    await config.unlock(password.value);
    password.value = "";
  } catch (e) {
    unlockError.value =
      e instanceof Error && e.message.startsWith("401") ? t("settings.wrongPassword") : errorText(e);
  } finally {
    unlocking.value = false;
  }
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
        <NButton v-if="config.unlocked" size="small" @click="config.lock()">{{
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
      <ShopeeConnectionCard :arrived="shopeeArrived" />
      <TikTokConnectionCard :arrived="tiktokArrived" />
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
.columns > * {
  min-width: 0;
}
</style>
