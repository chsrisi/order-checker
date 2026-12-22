import { createRouter, createWebHistory, type RouteRecordRaw } from 'vue-router'
import { useSession } from '../stores/session'
import { useAccount, type Permission } from '../stores/account'
import { allPages } from '../nav'

const views: Record<string, () => Promise<unknown>> = {
  dashboard: () => import('../views/DashboardView.vue'),
  overviewOc: () => import('../views/OverviewOcView.vue'),
  overviewWms: () => import('../views/OverviewWmsView.vue'),
  overviewCrm: () => import('../views/OverviewCrmView.vue'),
  overviewAdmin: () => import('../views/OverviewAdminView.vue'),
  devices: () => import('../views/DevicesView.vue'),
  workers: () => import('../views/WorkersView.vue'),
  orders: () => import('../views/OrdersView.vue'),
  settings: () => import('../views/SettingsView.vue'),
  stock: () => import('../views/StockView.vue'),
  tasks: () => import('../views/TasksView.vue'),
  accounts: () => import('../views/AccountsView.vue'),
  devMarketplaces: () => import('../views/DevMarketplacesView.vue'),
  audit: () => import('../views/AuditView.vue'),
  logs: () => import('../views/LogsView.vue'),
  import: () => import('../views/ImportView.vue'),
  labels: () => import('../views/LabelsView.vue'),
}

const pageRoutes: RouteRecordRaw[] = allPages.map((page) => ({
  path: page.path,
  name: page.name,
  component: views[page.name] ?? (() => import('../views/PlaceholderView.vue')),
  meta: { titleKey: page.labelKey, perm: page.perm },
}))

export const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes: [
    { path: '/login', name: 'login', component: () => import('../views/LoginView.vue'), meta: { public: true } },
    { path: '/about', name: 'about', component: () => import('../views/HomeView.vue'), meta: { titleKey: 'nav.server' } },
    ...pageRoutes,
    // Tasks moved from Warehouse to Operations; old links keep working.
    { path: '/warehouse/tasks', redirect: (to) => ({ name: 'tasks', query: to.query }) },
    // Dev → Shopee became Dev → Marketplaces: old links and Shopee redirects keep their code.
    { path: '/dev/shopee', redirect: (to) => ({ name: 'devMarketplaces', query: to.query }) },
    { path: '/:rest(.*)*', redirect: '/' },
  ],
})

router.beforeEach((to) => {
  const session = useSession()
  if (!to.meta.public && session.status !== 'loggedIn') return { name: 'login', query: { next: to.fullPath } }
  if (to.name === 'login' && session.status === 'loggedIn') return { name: 'dashboard' }
  // A page needing a permission the account lacks (T11.2); unknown until loaded, then enforced.
  const account = useAccount()
  const perm = to.meta.perm as Permission | undefined
  if (perm && account.loaded && !account.can(perm)) return { name: 'dashboard' }
  return true
})
