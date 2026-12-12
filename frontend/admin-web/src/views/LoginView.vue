<script setup lang="ts">
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { NAlert, NButton, NCard, NForm, NFormItem, NInput } from 'naive-ui'
import { ApiError } from '../api/http'
import { errorText } from '../lib/errors'
import { useSession } from '../stores/session'
import { t } from '../i18n'

const session = useSession()
const router = useRouter()
const route = useRoute()
const username = ref('')
const password = ref('')
const busy = ref(false)
const error = ref<string | null>(null)

async function submit() {
  if (!username.value.trim() || !password.value) return
  busy.value = true
  error.value = null
  try {
    await session.login(username.value, password.value)
    const next = typeof route.query.next === 'string' && route.query.next.startsWith('/') ? route.query.next : '/'
    await router.replace(next)
  } catch (e) {
    error.value =
      e instanceof ApiError
        ? e.status === 401
          ? t('login.wrong')
          : e.status === 429
            ? t('login.tooMany')
            : errorText(e)
        : t('login.unreachable')
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <div style="display: flex; justify-content: center; align-items: center; min-height: 100%; padding: calc(16px * var(--oc-scale, 1)); box-sizing: border-box">
    <NCard :title="t('shell.appTitle')" style="max-width: calc(380px * var(--oc-scale, 1))">
      <NAlert v-if="session.notice" type="warning" style="margin-bottom: calc(12px * var(--oc-scale, 1))">{{ session.notice }}</NAlert>
      <NAlert v-if="error" type="error" style="margin-bottom: calc(12px * var(--oc-scale, 1))">{{ error }}</NAlert>
      <NForm @submit.prevent="submit">
        <NFormItem :label="t('login.username')">
          <NInput v-model:value="username" placeholder="" autofocus :input-props="{ autocomplete: 'username' }" />
        </NFormItem>
        <NFormItem :label="t('login.password')">
          <NInput
            v-model:value="password"
            type="password"
            placeholder=""
            show-password-on="click"
            :input-props="{ autocomplete: 'current-password' }"
            @keyup.enter="submit"
          />
        </NFormItem>
        <NButton type="primary" block attr-type="submit" :loading="busy">{{ t('login.submit') }}</NButton>
      </NForm>
    </NCard>
  </div>
</template>
