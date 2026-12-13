<script setup lang="ts">
import { NButton, NCard, NForm, NFormItem, NInput, NSpace, NTag, NText } from 'naive-ui'
import { t } from '../i18n'

export interface StatusRow {
  label: string
  value: string
  /** Quieter text after the value, after a dot. */
  note?: string
  warn?: boolean
}

/**
 * Dev → Marketplaces: the one layout every marketplace connection uses, so Shopee and TikTok
 * Shop / Tokopedia read the same way, top to bottom: title and state tag, what is connected
 * (`rows`), problems, how to connect, *Authorize*, then the form (the address the
 * marketplace sent you to, the shop, `fields` for anything extra) and *Connect*. Below it, the
 * `extra` slot (Shopee: the tokens by hand). The card owns no data: each marketplace's card
 * fills it and handles `authorize` and `connect`.
 */
defineProps<{
  /** data-test prefix: `<id>-card`, `<id>-authorize`, `<id>-address`, `<id>-arrived`, `<id>-connect`. */
  id: string
  title: string
  /** What is connected, as label/value rows; empty when nothing is (or nothing is known). */
  rows?: StatusRow[]
  tag?: { text: string; type: 'success' | 'warning' | 'error' | 'default' } | null
  warning?: string | null
  intro: string
  authorizeLabel: string
  authorizeDisabled?: boolean
  linking?: boolean
  /** Shown when the page arrived with this marketplace's redirect and nothing is pasted. */
  arrivedText?: string | null
  addressLabel: string
  addressHint: string
  /** The pasted address has no code in it. */
  addressInvalid?: boolean
  shopIdLabel: string
  shopIdHint: string
  unlocked: boolean
  note: string
  canConnect: boolean
  connecting?: boolean
}>()
const address = defineModel<string>('address', { required: true })
const shopId = defineModel<string>('shopId', { required: true })
const emit = defineEmits<{ authorize: []; connect: [] }>()
</script>

<template>
  <NCard :title="title" :data-test="`${id}-card`">
    <template #header-extra>
      <NTag v-if="tag" :type="tag.type" round size="small">{{ tag.text }}</NTag>
    </template>

    <dl v-if="rows?.length" class="status" :data-test="`${id}-status`">
      <template v-for="row in rows" :key="row.label">
        <dt>{{ row.label }}</dt>
        <dd>
          <NText :type="row.warn ? 'warning' : undefined">{{ row.value }}</NText>
          <NText v-if="row.note" depth="3"> · {{ row.note }}</NText>
        </dd>
      </template>
    </dl>
    <NText v-if="warning" type="warning" tag="p">{{ warning }}</NText>

    <NText depth="3" tag="p" class="intro">{{ intro }}</NText>
    <NButton :loading="linking" :disabled="!unlocked || authorizeDisabled" class="authorize" :data-test="`${id}-authorize`" @click="emit('authorize')">
      {{ authorizeLabel }}
    </NButton>

    <NForm :disabled="!unlocked" @submit.prevent="emit('connect')">
      <NText v-if="arrivedText" type="success" tag="p" :data-test="`${id}-arrived`">{{ arrivedText }}</NText>
      <NFormItem :label="addressLabel" :feedback="addressInvalid ? t('devMarketplaces.noCode') : ''" :validation-status="addressInvalid ? 'error' : undefined">
        <NInput v-model:value="address" type="password" show-password-on="click" :placeholder="addressHint" :input-props="{ autocomplete: 'off', spellcheck: false }" :data-test="`${id}-address`" />
      </NFormItem>
      <NFormItem :label="shopIdLabel">
        <NInput v-model:value="shopId" :placeholder="shopIdHint" :input-props="{ autocomplete: 'off', inputmode: 'numeric' }" :data-test="`${id}-shop`" />
      </NFormItem>
      <slot name="fields" />
      <NSpace justify="space-between" align="center">
        <NText depth="3" class="note">{{ unlocked ? note : t('devMarketplaces.unlockFirst') }}</NText>
        <NButton type="primary" attr-type="submit" :loading="connecting" :disabled="!canConnect || !unlocked" :data-test="`${id}-connect`">{{ t('devMarketplaces.connect') }}</NButton>
      </NSpace>
    </NForm>

    <slot name="extra" />
  </NCard>
</template>

<style scoped>
.intro {
  margin-top: 0;
}
.authorize {
  margin-bottom: calc(12px * var(--oc-scale, 1));
}
.note {
  font-size: var(--oc-font-note, 13px);
}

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
</style>
