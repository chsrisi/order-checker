import { t, type Key } from './i18n'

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
}

export interface NavGroup {
  key: string
  labelKey: Key
  readonly label: string
  pages: NavPage[]
}

const page = (name: string, path: string, labelKey: Key): NavPage => ({
  name,
  path,
  labelKey,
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
    page('settings', '/settings', 'nav.settings'),
  ]),
  group('operations', 'nav.operations', [page('orders', '/orders', 'nav.orders'), page('tasks', '/tasks', 'nav.tasks')]),
  group('warehouse', 'nav.warehouse', [page('stock', '/warehouse', 'nav.stock')]),
]

export const allPages: NavPage[] = [dashboard, ...groups.flatMap((g) => g.pages)]
