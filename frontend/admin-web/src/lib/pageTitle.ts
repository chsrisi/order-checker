import { ref, watchEffect } from 'vue'
import type { Router } from 'vue-router'
import { api, type Schemas } from '../api'
import { t, type Key } from '../i18n'
import { appOf } from '../nav'

export const BASE_TITLE = 'Bakingholic Console'

/**
 * The browser title (T19.7): the Dashboard (and anything without a page, like the login) is
 * "Bakingholic Console"; another page is "[page] · [its app]" ("Orders · Order Checker"), or
 * "[page] · Bakingholic Console" outside the apps (Server). Anything but a production server gets
 * a "(dev)" suffix.
 */
export function pageTitle(appEnv: string | null | undefined, page?: { label: string; category: string | null } | null): string {
  const base = !page ? BASE_TITLE : `${page.label} · ${page.category ?? BASE_TITLE}`
  return appEnv && appEnv !== 'production' ? `${base} (dev)` : base
}

const appEnv = ref<string | null>(null)

/** Reads the server's environment (public /meta). On failure the title stays without "(dev)". */
export async function loadAppEnv(): Promise<void> {
  try {
    appEnv.value = (await api().get<Schemas['MetaResponse']>('/meta')).app_env
  } catch {
    // Server unreachable: no suffix.
  }
}

/** Keeps `document.title` on the current page, its app and the language. */
export function followPageTitle(router: Router): void {
  watchEffect(() => {
    const route = router.currentRoute.value
    const name = String(route.name ?? '')
    const titleKey = route.meta.titleKey as Key | undefined
    const app = appOf(name)
    const page = !titleKey || name === 'dashboard' ? null : { label: t(titleKey), category: app === 'all' ? null : t(`app.${app}` as Key) }
    document.title = pageTitle(appEnv.value, page)
  })
}
