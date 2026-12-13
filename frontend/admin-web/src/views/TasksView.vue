<script setup lang="ts">
import { computed, h, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import {
  NAlert,
  NButton,
  NCard,
  NCollapse,
  NCollapseItem,
  NDataTable,
  NDrawer,
  NDrawerContent,
  NDropdown,
  NEmpty,
  NSelect,
  NTag,
  NText,
  useMessage,
  useThemeVars,
  type DataTableColumns,
} from 'naive-ui'
import FrozenPage from '../components/FrozenPage.vue'
import CountTaskDialog from '../components/tasks/CountTaskDialog.vue'
import PickTaskDialog from '../components/tasks/PickTaskDialog.vue'
import TaskDetail from '../components/tasks/TaskDetail.vue'
import WorkerSelect from '../components/tasks/WorkerSelect.vue'
import { useTasks } from '../stores/tasks'
import { useIsMobile } from '../lib/useIsMobile'
import { timeAgo, formatShort } from '../lib/time'
import { t } from '../i18n'
import {
  describe,
  groupByWorker,
  isDefaultView,
  orderTaskLabel,
  recentlyClosed,
  statusOf,
  statusOptions,
  typeOptions,
  type OrderTask,
  type Task,
  type TaskStatus,
  type TaskType,
} from '../lib/tasks'
import { errorText } from '../lib/errors'
import WorkerDot from '../components/WorkerDot.vue'
import { orderJumpLink } from '../lib/orderJump'

const tasks = useTasks()
const mobile = useIsMobile()
const message = useMessage()
const theme = useThemeVars()
const route = useRoute()
const router = useRouter()

// `?status=blocked` (the Dashboard card) preselects a filter.
const initial = typeof route.query.status === 'string' ? (route.query.status.split(',') as TaskStatus[]) : []
void tasks.setFilters({ worker: null, type: null, statuses: initial })
void tasks.load()
// `?task=<id>` (links from Stock & finder → Changes): open that task's detail.
watch(
  () => route.query.task,
  (value) => {
    const id = typeof value === 'string' ? Number(value) : NaN
    if (Number.isInteger(id) && id > 0) void tasks.openDetail(id).catch((e) => message.error(errorText(e)))
  },
  { immediate: true },
)

const worker = ref<string | null>(null)
const type = ref<TaskType | null>(null)
const statuses = ref<TaskStatus[]>(initial)
watch([worker, type, statuses], () => {
  void tasks.setFilters({ worker: worker.value, type: type.value, statuses: statuses.value })
  void router.replace({ query: statuses.value.length ? { status: statuses.value.join(',') } : {} })
})

const defaultView = computed(() => isDefaultView(tasks.filters))
const orders = computed(() => (type.value === 'count' ? [] : tasks.orderTasks.filter((o) => !worker.value || o.owner_user === worker.value)))
const groups = computed(() => (defaultView.value ? groupByWorker(tasks.list, orders.value) : []))
const closed = computed(() => (defaultView.value ? recentlyClosed(tasks.list) : []))

const creating = ref<'count' | 'pick' | null>(null)
const newMenu = computed(() => [
  { label: t('tasks.new.count'), key: 'count' },
  { label: t('tasks.new.pick'), key: 'pick' },
])
async function createWith(kind: 'count' | 'pick', body: unknown) {
  const task = kind === 'count' ? await tasks.createCount(body) : await tasks.createPick(body)
  message.success(t('tasks.created', { id: task.id, worker: task.assigned_to ?? '—' }))
}

function open(task: Task) {
  void tasks.openDetail(task.id).catch((e) => message.error(errorText(e)))
}

const statusTag = (task: Task) => {
  const s = statusOf(task)
  return h(NTag, { type: s.tone, size: 'small', round: true }, () => s.label)
}

// Column titles call t(), and the templates read these inside render, so they follow the language.
const taskColumns = (withWorker: boolean): DataTableColumns<Task> => [
  { title: t('tasks.col.task'), key: 'what', render: (task) => h('a', { class: 'link', onClick: () => open(task) }, describe(task)) },
  ...(withWorker
    ? [{ title: t('tasks.col.worker'), key: 'assigned_to', render: (task: Task) => task.assigned_to ?? h(NText, { type: 'warning' }, () => t('tasks.unassigned')) }]
    : []),
  { title: t('tasks.col.status'), key: 'status', render: statusTag },
  { title: t('tasks.col.created'), key: 'created_at', render: (task) => timeAgo(task.created_at) },
]
const closedColumns = computed<DataTableColumns<Task>>(() => [
  { title: t('tasks.col.task'), key: 'what', render: (task) => h('a', { class: 'link', onClick: () => open(task) }, describe(task)) },
  { title: t('tasks.col.worker'), key: 'assigned_name', render: (task) => task.assigned_name ?? '—' },
  { title: t('tasks.col.status'), key: 'status', render: statusTag },
  { title: t('tasks.col.closed'), key: 'closed_at', render: (task) => formatShort(task.closed_at) },
])
const orderColumns = computed<DataTableColumns<OrderTask>>(() => [
  { title: t('tasks.col.order'), key: 'order_sn', render: (o) => h(RouterLink, { to: orderJumpLink(o.order_sn), class: 'link' }, () => o.order_sn) },
  { title: t('tasks.col.progress'), key: 'state', render: (o) => h(NTag, { size: 'small', round: true, type: o.state === 'extra' ? 'error' : 'info' }, () => orderTaskLabel(o)) },
  { title: t('tasks.col.shipBy'), key: 'ship_by', render: (o) => formatShort(o.ship_by) },
])
</script>

<template>
  <FrozenPage class="page">
    <template #header>
      <div class="toolbar">
        <div class="filters">
          <WorkerSelect v-model:value="worker" :placeholder="t('tasks.allWorkers')" clearable style="width: calc(170px * var(--oc-scale, 1))" />
          <NSelect v-model:value="type" :options="typeOptions()" :placeholder="t('tasks.allTypes')" clearable style="width: calc(130px * var(--oc-scale, 1))" />
          <NSelect v-model:value="statuses" :options="statusOptions()" multiple :placeholder="t('tasks.defaultStatuses')" clearable style="min-width: calc(170px * var(--oc-scale, 1)); max-width: calc(320px * var(--oc-scale, 1))" />
        </div>
        <NDropdown trigger="click" :options="newMenu" @select="(key: 'count' | 'pick') => (creating = key)">
          <NButton type="primary">{{ t('tasks.newTask') }}</NButton>
        </NDropdown>
      </div>
      <NAlert v-if="tasks.error" type="error" style="margin-top: calc(8px * var(--oc-scale, 1))">{{ tasks.error }}</NAlert>
    </template>
    <NText depth="3" tag="p" style="margin: calc(8px * var(--oc-scale, 1)) 0 calc(12px * var(--oc-scale, 1))">
      {{ t('tasks.intro') }}
    </NText>

    <template v-if="defaultView">
      <NEmpty v-if="tasks.loaded && !groups.length && !closed.length" :description="t('tasks.nobody')" style="margin: calc(24px * var(--oc-scale, 1)) 0">
        <template #extra>
          <NButton @click="creating = 'count'">{{ t('tasks.createCount') }}</NButton>
        </template>
      </NEmpty>
      <section v-for="g in groups" :key="g.worker ?? '—'" class="group" :class="{ unassigned: g.worker === null }" :style="g.worker === null ? { borderLeftColor: theme.warningColor } : undefined">
        <div class="group-head">
          <NText strong><WorkerDot :name="g.worker" />{{ g.worker ?? t('tasks.unassigned') }}</NText>
          <NText depth="3">
            {{ t('tasks.groupTasks', { n: g.open.length, count: g.open.length }) }}{{ t('tasks.groupOrders', { n: g.orders.length, count: g.orders.length }) }}
          </NText>
        </div>
        <NText v-if="g.worker === null" type="warning" tag="p" style="margin: 0 0 calc(8px * var(--oc-scale, 1))">
          {{ t('tasks.deletedWorker') }}
        </NText>
        <template v-if="mobile">
          <NCard v-for="task in g.open" :key="task.id" size="small" class="card" hoverable @click="open(task)">
            <div>{{ describe(task) }}</div>
            <div class="card-foot"><component :is="() => statusTag(task)" /><NText depth="3">{{ timeAgo(task.created_at) }}</NText></div>
          </NCard>
          <RouterLink v-for="o in g.orders" :key="o.order_sn" :to="orderJumpLink(o.order_sn)" class="card-link">
            <NCard size="small" class="card order" hoverable>
              <div>{{ o.order_sn }}</div>
              <div class="card-foot"><NText depth="3">{{ orderTaskLabel(o) }}</NText><NText depth="3">{{ t('tasks.shipBy', { date: formatShort(o.ship_by) }) }}</NText></div>
            </NCard>
          </RouterLink>
        </template>
        <template v-else>
          <NDataTable v-if="g.open.length" class="frozen-sticky-th" :columns="taskColumns(false)" :data="g.open" size="small" :bordered="false" :row-key="(task: Task) => task.id" />
          <NDataTable v-if="g.orders.length" :columns="orderColumns" :data="g.orders" size="small" :bordered="false" :row-key="(o: OrderTask) => o.order_sn" class="orders frozen-sticky-th" />
        </template>
      </section>
      <NCollapse v-if="closed.length" style="margin-top: calc(16px * var(--oc-scale, 1))">
        <NCollapseItem :title="t('tasks.recentlyClosed', { n: closed.length })" name="closed">
          <NDataTable :class="{ 'frozen-sticky-th': !mobile }" :columns="closedColumns" :data="closed" size="small" :bordered="false" :row-key="(task: Task) => task.id" :scroll-x="mobile ? 560 : undefined" />
        </NCollapseItem>
      </NCollapse>
    </template>
    <template v-else>
      <NEmpty v-if="!tasks.list.length" :description="t('tasks.noMatch')" style="margin: calc(24px * var(--oc-scale, 1)) 0" />
      <!-- Phone: cards, as in the grouped view (a sideways-scrolling table can't keep its header row). -->
      <template v-else-if="mobile">
        <NCard v-for="task in tasks.list" :key="task.id" size="small" class="card" hoverable data-testid="task-card" @click="open(task)">
          <div>{{ describe(task) }}</div>
          <div class="card-foot">
            <component :is="() => statusTag(task)" />
            <NText :type="task.assigned_to ? undefined : 'warning'" depth="3">{{ task.assigned_to ?? t('tasks.unassigned') }} · {{ timeAgo(task.created_at) }}</NText>
          </div>
        </NCard>
      </template>
      <NDataTable
        v-else
        class="frozen-grow"
        flex-height
        :columns="taskColumns(true)"
        :data="tasks.list"
        size="small"
        :bordered="false"
        :row-key="(task: Task) => task.id"
        data-testid="tasks-table"
      />
    </template>

    <NDrawer :show="tasks.detail !== null" :width="mobile ? '100%' : 520" placement="right" @update:show="(v: boolean) => !v && tasks.closeDetail()">
      <NDrawerContent :title="tasks.detail ? describe(tasks.detail) : ''" closable>
        <TaskDetail v-if="tasks.detail" :task="tasks.detail" />
      </NDrawerContent>
    </NDrawer>

    <CountTaskDialog :show="creating === 'count'" :mode="tasks.mode" :submit="(b) => createWith('count', b)" @update:show="(v: boolean) => !v && (creating = null)" />
    <PickTaskDialog :show="creating === 'pick'" :submit="(b) => createWith('pick', b)" @update:show="(v: boolean) => !v && (creating = null)" />
  </FrozenPage>
</template>

<style scoped>
.page {
  max-width: calc(1100px * var(--oc-scale, 1));
}
.toolbar {
  display: flex;
  gap: calc(12px * var(--oc-scale, 1));
  justify-content: space-between;
  flex-wrap: wrap;
}
.filters {
  display: flex;
  gap: calc(8px * var(--oc-scale, 1));
  flex-wrap: wrap;
}
.group {
  margin-top: calc(16px * var(--oc-scale, 1));
}
.group-head {
  display: flex;
  gap: calc(12px * var(--oc-scale, 1));
  align-items: baseline;
  margin-bottom: calc(6px * var(--oc-scale, 1));
}
.unassigned {
  padding: calc(8px * var(--oc-scale, 1)) calc(12px * var(--oc-scale, 1));
  border-left: 3px solid;
}
.card {
  margin-bottom: calc(8px * var(--oc-scale, 1));
  cursor: pointer;
}
.card.order {
  opacity: 0.85;
}
.card-link {
  display: block;
  color: inherit;
  text-decoration: none;
}
.card-foot {
  display: flex;
  justify-content: space-between;
  margin-top: calc(6px * var(--oc-scale, 1));
}
.orders {
  margin-top: calc(4px * var(--oc-scale, 1));
}
/* Desktop: the list scrolls under the frozen toolbar; a worker's heading sticks to its top and
   the group's table header row just below it (FrozenPage, `frozen-sticky-th`). */
.page.fill .group-head {
  position: sticky;
  top: 0;
  z-index: 3;
  height: calc(32px * var(--oc-scale, 1));
  box-sizing: border-box;
  margin-bottom: 0;
  padding: calc(4px * var(--oc-scale, 1)) 0;
  background: var(--oc-page-bg);
}
.page.fill .group :deep(.n-data-table-th) {
  top: calc(32px * var(--oc-scale, 1));
}
:deep(.link) {
  cursor: pointer;
  text-decoration: underline;
  text-underline-offset: 2px;
}
</style>
