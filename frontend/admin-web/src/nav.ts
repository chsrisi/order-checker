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
}

export interface NavGroup {
  key: string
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
const group = (key: string, labelKey: Key, pages: NavPage[]): NavGroup => ({
  key,
  labelKey,
  pages,
  get label() {
    return t(labelKey)
  },
})

export const dashboard: NavPage = page('dashboard', '/', 'nav.dashboard')

export const groups: NavGroup[] = [
  group('administration', 'nav.administration', [
    page('workers', '/workers', 'nav.workers'),
    page('devices', '/devices', 'nav.devices'),
    page('settings', '/settings', 'nav.settings', 'shopee.ip'),
  ]),
  group('operations', 'nav.operations', [page('orders', '/orders', 'nav.orders'), page('tasks', '/tasks', 'nav.tasks')]),
  group('warehouse', 'nav.warehouse', [
    page('stock', '/warehouse', 'nav.stock'),
    page('import', '/warehouse/import', 'nav.import', 'warehouse.import'),
  ]),
  // Dev only (T11.3); layout accepted 2026-12-05 (DEV_SCOPE_DELTA DQ14).
  group('dev', 'nav.dev', [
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
