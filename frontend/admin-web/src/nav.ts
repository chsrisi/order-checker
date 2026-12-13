import { t, type Key } from './i18n'
import type { Permission } from './stores/account'

/**
 * The console's navigation (V2_DELTA D7/D8): one definition for the desktop sidebar and the
 * mobile drawer. `ready: false` pages are placeholders until their rebuild round (V2_UX §2.3).
 */
export interface NavPage {
  name: string
  path: string
  labelKey: Key
  /** [labelKey] in the current language. */
  readonly label: string
  ready: boolean
  /** Where the page lives in the classic (Flutter) admin meanwhile. */
  classic?: string
  /** Shown only with this permission (T11.2); otherwise every console account sees it. */
  perm?: Permission
  /** The app's overview (step 20, P-294): first in its group, where the app's tile leads. */
  overview?: boolean
}

/**
 * The apps in the top bar's switcher (T19.7, docs/prototypes/title-bar): every group belongs to
 * one; the Dashboard and pages outside the groups (Server) to all of them (`all`).
 */
export type AppKey = 'oc' | 'wms' | 'crm' | 'admin'
export const appKeys: AppKey[] = ['oc', 'wms', 'crm', 'admin']

export interface NavGroup {
  key: string
  app: AppKey
  labelKey: Key
  readonly label: string
  pages: NavPage[]
}

const page = (name: string, path: string, labelKey: Key, perm?: Permission): NavPage => ({
  name,
  path,
  labelKey,
  perm,
  ready: true,
  get label() {
    return t(labelKey)
  },
})
// (assigned, not spread: a spread would freeze the label in today's language)
const overview = (app: string): NavPage =>
  Object.assign(page(`overview${app[0]!.toUpperCase()}${app.slice(1)}`, `/overview/${app}`, 'nav.overview'), { overview: true })
const group = (key: string, app: AppKey, labelKey: Key, pages: NavPage[]): NavGroup => ({
  key,
  app,
  labelKey,
  pages,
  get label() {
    return t(labelKey)
  },
})

export const dashboard: NavPage = page('dashboard', '/', 'nav.dashboard')

export const groups: NavGroup[] = [
  group('administration', 'admin', 'nav.administration', [
    overview('admin'),
    page('workers', '/workers', 'nav.workers'),
    page('devices', '/devices', 'nav.devices'),
    page('settings', '/settings', 'nav.settings', 'shopee.ip'),
  ]),
  group('operations', 'oc', 'nav.operations', [overview('oc'), page('orders', '/orders', 'nav.orders'), page('tasks', '/tasks', 'nav.tasks')]),
  group('warehouse', 'wms', 'nav.warehouse', [
    overview('wms'),
    page('stock', '/warehouse', 'nav.stock'),
    page('import', '/warehouse/import', 'nav.import', 'warehouse.import'),
  ]),
  // CRM: parked, no release planned yet (T19.7); its overview says so (step 20, delta Q6).
  group('crm', 'crm', 'nav.crm', [overview('crm')]),
  // Dev only (T11.3); layout accepted 2026-12-05 (DEV_SCOPE_DELTA DQ14).
  group('dev', 'admin', 'nav.dev', [
    page('accounts', '/dev/accounts', 'nav.accounts', 'admins.manage'),
    page('devMarketplaces', '/dev/marketplaces', 'nav.devMarketplaces', 'shopee.credentials'),
    page('logs', '/dev/logs', 'nav.logs', 'logs.read'),
    page('audit', '/dev/audit', 'nav.audit', 'audit.read'),
  ]),
]

export const allPages: NavPage[] = [dashboard, ...groups.flatMap((g) => g.pages)]

/** The groups with the pages [can] allows; empty groups are left out (T11.2). */
export function visibleGroups(can: (perm: Permission) => boolean): NavGroup[] {
  return groups
    .map((g) => ({ ...g, pages: g.pages.filter((p) => !p.perm || can(p.perm)) }))
    .filter((g) => g.pages.length > 0)
}

/** The app a page belongs to; `all` for the Dashboard and pages outside the groups. */
export function appOf(pageName: string): AppKey | 'all' {
  return groups.find((g) => g.pages.some((p) => p.name === pageName))?.app ?? 'all'
}

/** Where an app's tile leads: its overview (first in its group, P-296), else its first page the
 * account may open; null if none. */
export function appHome(app: AppKey, can: (perm: Permission) => boolean): NavPage | null {
  return visibleGroups(can).find((g) => g.app === app)?.pages[0] ?? null
}

/** The pages an app's overview lists: its own group's other pages the account may open (Admin:
 * Administration only, delta Q7). */
export function overviewPages(app: AppKey, can: (perm: Permission) => boolean): NavPage[] {
  const g = visibleGroups(can).find((x) => x.app === app && x.pages.some((p) => p.overview))
  return g ? g.pages.filter((p) => !p.overview) : []
}
