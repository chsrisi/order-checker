<script setup lang="ts">
import { computed, h, ref } from 'vue'
import { NAlert, NButton, NCard, NDataTable, NSpace, NTag, NText, useDialog, useMessage, type DataTableColumns } from 'naive-ui'
import PasswordDialog from '../components/PasswordDialog.vue'
import { useDevAccounts, type ConsoleAccount } from '../stores/devAccounts'
import { useSession } from '../stores/session'
import { languageName, t, type Lang } from '../i18n'
import { errorText } from '../lib/errors'

/**
 * Dev → Accounts (T11.3): the console accounts. A dev creates, resets and removes **admin**
 * accounts here; dev accounts come only from `scripts.create_account` on the server (DQ2), so
 * their rows have no actions. The server refuses anything else anyway.
 */
const accounts = useDevAccounts()
const session = useSession()
const dialog = useDialog()
const message = useMessage()
void accounts.load()

const MIN = 12
const creating = ref(false)
const resetting = ref<string | null>(null)

async function create(username: string, password: string) {
  await accounts.create(username, password)
  message.success(t('dev.accounts.created', { username }))
}

async function reset(_: string, password: string) {
  const name = resetting.value!
  await accounts.resetPassword(name, password)
  message.success(t('dev.accounts.reset', { name }))
}

function confirmRemove(name: string) {
  dialog.error({
    title: t('dev.accounts.remove.title', { name }),
    content: t('dev.accounts.remove.content'),
    positiveText: t('dev.accounts.remove.confirm'),
    negativeText: t('common.cancel'),
    onPositiveClick: async () => {
      try {
        await accounts.remove(name)
        message.success(t('dev.accounts.removed', { name }))
      } catch (e) {
        message.error(errorText(e))
      }
    },
  })
}

// Actions only on admin rows other than yourself: the server's rule, shown, not decided, here.
const actionable = (a: ConsoleAccount) => a.scope === 'admin' && a.username !== session.username

const columns = computed<DataTableColumns<ConsoleAccount>>(() => [
  { title: t('dev.accounts.col.username'), key: 'username' },
  {
    title: t('dev.accounts.col.role'),
    key: 'scope',
    render: (a) => h(NTag, { size: 'small', round: true, type: a.scope === 'dev' ? 'warning' : 'default' }, { default: () => a.scope }),
  },
  { title: t('dev.accounts.col.language'), key: 'language', render: (a) => languageName(a.language as Lang) },
  {
    title: t('common.actions'),
    key: 'actions',
    render: (a) =>
      actionable(a)
        ? h(NSpace, { size: 'small' }, () => [
            h(NButton, { size: 'small', onClick: () => (resetting.value = a.username) }, { default: () => t('dev.accounts.resetPassword') }),
            h(NButton, { size: 'small', type: 'error', ghost: true, onClick: () => confirmRemove(a.username) }, { default: () => t('dev.accounts.remove.confirm') }),
          ])
        : null,
  },
])
</script>

<template>
  <NCard :title="t('nav.accounts')">
    <template #header-extra>
      <NButton type="primary" size="small" @click="creating = true">{{ t('dev.accounts.new') }}</NButton>
    </template>
    <NText depth="3" tag="p" style="margin-top: 0">{{ t('dev.accounts.intro') }}</NText>
    <NAlert v-if="accounts.error" type="error" style="margin-bottom: 12px">{{ accounts.error }}</NAlert>
    <NDataTable :columns="columns" :data="accounts.list" :bordered="false" :row-key="(a: ConsoleAccount) => a.username" />

    <PasswordDialog
      v-model:show="creating"
      :title="t('dev.accounts.new')"
      :confirm-label="t('worker.create')"
      ask-username
      :min-length="MIN"
      :note="t('dev.accounts.newNote', { n: MIN })"
      :submit="create"
    />
    <PasswordDialog
      :show="resetting !== null"
      :title="t('dev.accounts.resetTitle', { name: resetting ?? '' })"
      :confirm-label="t('dev.accounts.resetPassword')"
      :min-length="MIN"
      :note="t('dev.accounts.resetNote')"
      :submit="reset"
      @update:show="(v: boolean) => !v && (resetting = null)"
    />
  </NCard>
</template>
