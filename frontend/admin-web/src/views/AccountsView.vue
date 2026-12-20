<script setup lang="ts">
import { computed, h, ref } from 'vue'
import { NAlert, NButton, NCard, NDataTable, NSpace, NTag, NText, useDialog, useMessage, type DataTableColumns } from 'naive-ui'
import FrozenPage from '../components/FrozenPage.vue'
import PasswordDialog from '../components/PasswordDialog.vue'
import { useDevAccounts, type ConsoleAccount } from '../stores/devAccounts'
import { useSession } from '../stores/session'
import { useIsMobile } from '../lib/useIsMobile'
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
const mobile = useIsMobile()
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

const roleTag = (a: ConsoleAccount) => h(NTag, { size: 'small', round: true, type: a.scope === 'dev' ? 'warning' : 'default' }, { default: () => a.scope })
const actions = (a: ConsoleAccount) =>
  actionable(a)
    ? h(NSpace, { size: 'small' }, () => [
        h(NButton, { size: 'small', onClick: () => (resetting.value = a.username) }, { default: () => t('dev.accounts.resetPassword') }),
        h(NButton, { size: 'small', type: 'error', ghost: true, onClick: () => confirmRemove(a.username) }, { default: () => t('dev.accounts.remove.confirm') }),
      ])
    : null

const columns = computed<DataTableColumns<ConsoleAccount>>(() => [
  { title: t('dev.accounts.col.username'), key: 'username' },
  { title: t('dev.accounts.col.role'), key: 'scope', render: roleTag },
  { title: t('dev.accounts.col.language'), key: 'language', render: (a) => languageName(a.language as Lang) },
  { title: t('common.actions'), key: 'actions', render: actions },
])
</script>

<template>
  <FrozenPage>
    <template #header>
      <div class="title-row">
        <NButton type="primary" size="small" @click="creating = true">{{ t('dev.accounts.new') }}</NButton>
      </div>
      <NAlert v-if="accounts.error" type="error" style="margin-bottom: calc(12px * var(--oc-scale, 1))">{{ accounts.error }}</NAlert>
    </template>
    <NText depth="3" tag="p" style="margin-top: 0">{{ t('dev.accounts.intro') }}</NText>
    <!-- Mobile: one card per account (the table squeezed its columns to a letter wide). -->
    <div v-if="mobile" class="cards">
      <NCard v-for="a in accounts.list" :key="a.username" size="small" embedded>
        <div class="card-head">
          <NText strong class="wrap">{{ a.username }}</NText>
          <component :is="() => roleTag(a)" />
        </div>
        <NText depth="3" tag="div" style="margin-top: calc(4px * var(--oc-scale, 1))">{{ languageName(a.language as Lang) }}</NText>
        <div v-if="actionable(a)" style="margin-top: calc(8px * var(--oc-scale, 1))"><component :is="() => actions(a)" /></div>
      </NCard>
    </div>
    <NDataTable v-else class="frozen-grow" flex-height :columns="columns" :data="accounts.list" :bordered="false" :row-key="(a: ConsoleAccount) => a.username" data-testid="accounts-table" />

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
  </FrozenPage>
</template>

<style scoped>
.title-row {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: calc(8px * var(--oc-scale, 1));
  margin-bottom: calc(8px * var(--oc-scale, 1));
}
.cards {
  display: grid;
  gap: calc(8px * var(--oc-scale, 1));
}
.card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: calc(8px * var(--oc-scale, 1));
}
.wrap {
  overflow-wrap: anywhere;
}
</style>
